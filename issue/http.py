import argparse
import json
from dataclasses import asdict
from functools import partial
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit

from close.archive import initialize_report_archive
from close.lookup import get_report
from close.report import close_session
from consent.grants import get_grant, initialize_grant_store, register_grant
from consent.protected import get_protected_withdrawal_status, protected_withdraw_grant
from consent.protected_ops import initialize_protected_withdrawal_store
from consent.scope import match_grants
from consent.status import get_withdrawal_status
from consent.withdrawal_ops import initialize_withdrawal_store
from consent.withdrawals import withdraw_grant
from issue.dispatch import dispatch_ticket
from issue.enqueue import enqueue_ticket, initialize_ticket_store
from issue.receipts import get_ticket_status, initialize_receipt_store, local_ticket_status
from quotes.catalog import get_frozen_quote
from quotes.drafts import make_draft
from quotes.finalize import finalize_quote
from quotes.store import initialize_quote_store, read_interview_segment, seed_interview_sources
from service import (JsonHandler, Problem, database, endpoint, json_request, local_server,
                     query_value, required_text, server_url, validate_link_token)

SAMPLE_FILE = Path(__file__).resolve().parents[1] / 'samples' / 'interviews.json'


class ScreenClient:
    def __init__(self, base_url, link_token):
        parsed = urlsplit(base_url)
        if (parsed.scheme != 'http' or parsed.hostname != '127.0.0.1' or parsed.port is None
                or parsed.username is not None or parsed.path not in ('', '/')
                or parsed.query or parsed.fragment):
            raise ValueError('screen URL must be an HTTP loopback address with a port')
        self.base_url = base_url.rstrip('/')
        self.link_token = validate_link_token(link_token)

    def _request(self, method, path, body=None):
        try:
            status, payload = json_request(self.base_url, method, path, body, token=self.link_token)
        except (OSError, HTTPException, ValueError):
            return None
        if status == 200 and isinstance(payload, dict):
            return payload
        return None

    def intake(self, delivery):
        return self._request('POST', '/internal/intake', delivery)

    def show(self, ticket_id):
        return self._request('POST', '/internal/show', {'ticket_id': ticket_id})

    def ticket_outcome(self, ticket_id):
        return self._request('GET', endpoint('/internal/outcome', ticket_id=ticket_id))

    def withdraw(self, grant_id, operation_id):
        return self._request('POST', '/internal/withdraw', {'grant_id': grant_id, 'operation_id': operation_id})

    def protected_withdraw(self, grant_id, operation_id, orders):
        delivery = {'grant_id': grant_id, 'operation_id': operation_id, 'orders': orders}
        return self._request('POST', '/internal/protected-withdraw', delivery)

    def withdrawal_receipt(self, operation_id):
        return self._request('GET', endpoint('/internal/withdrawal', operation_id=operation_id))


def initialize_issuance(db_path, sample_file=None):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with database(path) as db:
        initialize_quote_store(db)
        initialize_grant_store(db)
        initialize_withdrawal_store(db)
        initialize_protected_withdrawal_store(db)
        initialize_ticket_store(db)
        initialize_receipt_store(db)
        initialize_report_archive(db)
        if sample_file is not None:
            with Path(sample_file).open(encoding='utf-8') as sample:
                seed_interview_sources(db, json.load(sample))


def _response(outcome, *, refusal_is_error=False):
    if outcome['status'] == 'pending':
        return 202, outcome
    if outcome['status'] == 'refused' and refusal_is_error:
        return 409, outcome
    return 200, outcome


class IssuanceHandler(JsonHandler):
    def __init__(self, *args, db_path, screen, **kwargs):
        self.db_path = db_path
        self.screen = screen
        super().__init__(*args, **kwargs)

    def route(self, method, path, query, body):
        with database(self.db_path) as db:
            if method == 'GET':
                return self._read(db, path, query)
            return self._submit(db, path, body)

    def _read(self, db, path, query):
        match path:
            case '/source':
                row = read_interview_segment(db, query_value(query, 'interview_id'),
                                             query_value(query, 'segment_id'))
                if row is None:
                    raise Problem(404, 'unknown_source')
                return 200, dict(row)
            case '/quote':
                return 200, asdict(get_frozen_quote(db, query_value(query, 'quote_id')))
            case '/grant':
                return 200, get_grant(db, query_value(query, 'grant_id'))
            case '/grants':
                quote = get_frozen_quote(db, query_value(query, 'quote_id'))
                return 200, {'quote_id': quote.quote_id, 'grant_ids': list(match_grants(db, quote.quote_id))}
            case '/status':
                return _response(get_ticket_status(db, self.screen, query_value(query, 'ticket_id')))
            case '/withdrawal':
                return _response(get_withdrawal_status(db, self.screen, query_value(query, 'operation_id')))
            case '/protected-withdrawal':
                outcome = get_protected_withdrawal_status(db, query_value(query, 'operation_id'))
                return _response(outcome, refusal_is_error=True)
            case '/report':
                return 200, get_report(db, query_value(query, 'report_id'))
        raise Problem(404, 'unknown_endpoint')

    def _submit(self, db, path, body):
        match path:
            case '/finalize':
                draft = make_draft(body.get('text'), body.get('source'))
                return 201, asdict(finalize_quote(db, draft))
            case '/grant':
                return 200, register_grant(db, body.get('grant_id'), body.get('quote_ids'))
            case '/enqueue':
                ticket = enqueue_ticket(db, body.get('quote_id'), body.get('operation_id'))
                if ticket is None:
                    return 202, {'status': 'pending', 'quote_id': body['quote_id'],
                                 'operation_id': body['operation_id']}
                return _response(local_ticket_status(db, ticket))
            case '/intake' | '/show':
                ticket_id = required_text(body.get('ticket_id'), 'ticket_id')
                showing = path == '/show'
                outcome = dispatch_ticket(db, self.screen, ticket_id, show=showing)
                return _response(outcome, refusal_is_error=showing)
            case '/withdraw':
                outcome = withdraw_grant(db, self.screen, body.get('grant_id'), body.get('operation_id'))
                return _response(outcome)
            case '/protected-withdraw':
                outcome = protected_withdraw_grant(db, self.screen, body.get('grant_id'),
                                                   body.get('operation_id'))
                return _response(outcome, refusal_is_error=True)
            case '/close':
                return _response(close_session(db, self.screen, body.get('session_id')))
        raise Problem(404, 'unknown_endpoint')


def run_issuance(db_path, screen_url, link_token, *, port=8080, sample_file=None, handler=IssuanceHandler):
    screen = ScreenClient(screen_url, link_token)
    initialize_issuance(db_path, sample_file)
    return local_server(port, partial(handler, db_path=db_path, screen=screen))


def main():
    parser = argparse.ArgumentParser(description='Run the oral history issuance service.')
    parser.add_argument('--db', required=True)
    parser.add_argument('--screen', required=True)
    parser.add_argument('--link-token', required=True)
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--sample', action='store_true')
    args = parser.parse_args()
    sample_file = SAMPLE_FILE if args.sample else None
    with run_issuance(args.db, args.screen, args.link_token, port=args.port, sample_file=sample_file) as server:
        print(server_url(server), flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()

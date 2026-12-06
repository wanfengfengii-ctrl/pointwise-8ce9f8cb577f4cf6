import argparse
from functools import partial
from hmac import compare_digest
from pathlib import Path

from display.authorization import apply_withdrawal, initialize_authorization_store, read_withdrawal_receipt
from display.history import initialize_history_store, latest_appearance, list_appearances, read_screen_outcome
from display.intake import DisplayOrder, initialize_intake_store, receive_order
from display.protected import (apply_protected_withdrawal, initialize_screen_protected_store,
                               parse_reported_orders)
from display.show import show_ticket
from service import (JsonHandler, Problem, database, local_server, query_value, required_text,
                     server_url, validate_link_token)


def initialize_display(db_path):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with database(path) as db:
        initialize_intake_store(db)
        initialize_authorization_store(db)
        initialize_history_store(db)
        initialize_screen_protected_store(db)


class DisplayHandler(JsonHandler):
    def __init__(self, *args, db_path, link_token, **kwargs):
        self.db_path = db_path
        self.link_token = link_token.encode('ascii')
        super().__init__(*args, **kwargs)

    def open_db(self):
        return database(self.db_path)

    def route(self, method, path, query, body):
        if path.startswith('/internal/'):
            supplied = self.headers.get('X-Exhibit-Link', '').encode('latin-1')
            if not compare_digest(supplied, self.link_token):
                raise Problem(403, 'untrusted_display_request')
        with self.open_db() as db:
            if method == 'GET':
                return self._read(db, path, query)
            return self._submit(db, path, body)

    def _read(self, db, path, query):
        match path:
            case '/screen':
                return 200, {'appearance': latest_appearance(db)}
            case '/screen/history':
                return 200, {'appearances': list_appearances(db)}
            case '/internal/outcome':
                ticket_id = query_value(query, 'ticket_id')
                outcome = read_screen_outcome(db, ticket_id)
                if outcome is None:
                    raise Problem(404, 'unknown_screen_order', ticket_id=ticket_id)
                return 200, outcome
            case '/internal/withdrawal':
                operation_id = query_value(query, 'operation_id')
                receipt = read_withdrawal_receipt(db, operation_id)
                if receipt is None:
                    raise Problem(404, 'unknown_screen_withdrawal', operation_id=operation_id)
                return 200, receipt
        raise Problem(404, 'unknown_endpoint')

    def _submit(self, db, path, body):
        match path:
            case '/internal/intake':
                order = receive_order(db, DisplayOrder.from_delivery(body))
                return 200, read_screen_outcome(db, order.ticket_id)
            case '/internal/show':
                ticket_id = required_text(body.get('ticket_id'), 'ticket_id')
                return 200, show_ticket(db, ticket_id)
            case '/internal/withdraw':
                grant_id = required_text(body.get('grant_id'), 'grant_id')
                operation_id = required_text(body.get('operation_id'), 'operation_id')
                return 200, apply_withdrawal(db, grant_id, operation_id)
            case '/internal/protected-withdraw':
                grant_id = required_text(body.get('grant_id'), 'grant_id')
                operation_id = required_text(body.get('operation_id'), 'operation_id')
                orders = parse_reported_orders(body.get('orders'))
                return 200, apply_protected_withdrawal(db, grant_id, operation_id, orders)
        raise Problem(404, 'unknown_endpoint')


def run_display(db_path, link_token, *, port=8081, handler=DisplayHandler):
    validate_link_token(link_token)
    initialize_display(db_path)
    return local_server(port, partial(handler, db_path=db_path, link_token=link_token))


def main():
    parser = argparse.ArgumentParser(description='Run the oral history display service.')
    parser.add_argument('--db', required=True)
    parser.add_argument('--link-token', required=True)
    parser.add_argument('--port', type=int, default=8081)
    args = parser.parse_args()
    with run_display(args.db, args.link_token, port=args.port) as server:
        print(server_url(server), flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()

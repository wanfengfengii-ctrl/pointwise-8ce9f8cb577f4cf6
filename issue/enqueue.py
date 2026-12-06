import json
from dataclasses import dataclass

from close.archive import read_report_for_session
from consent.protected_ops import pending_protected_grant
from issue.eligibility import QueueBasis, capture_enqueue_basis
from service import Problem, json_text, required_text, write

SESSION_ID = 'exhibit'


@dataclass(frozen=True)
class Ticket:
    ticket_id: str
    operation_id: str
    session_id: str
    basis: QueueBasis


def initialize_ticket_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS tickets (
            ticket_id TEXT PRIMARY KEY NOT NULL,
            operation_id TEXT NOT NULL UNIQUE,
            session_id TEXT NOT NULL,
            quote_id TEXT NOT NULL,
            candidates_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS tickets_by_session ON tickets (session_id);
    ''')


def _ticket(row):
    basis = QueueBasis(row['quote_id'], tuple(json.loads(row['candidates_json'])))
    return Ticket(row['ticket_id'], row['operation_id'], row['session_id'], basis)


def read_ticket(db, ticket_id):
    row = db.execute('SELECT * FROM tickets WHERE ticket_id = ?', (ticket_id,)).fetchone()
    if row is None:
        raise Problem(404, 'unknown_ticket', ticket_id=ticket_id)
    return _ticket(row)


def list_session_tickets(db, session_id):
    rows = db.execute('SELECT * FROM tickets WHERE session_id = ? ORDER BY rowid', (session_id,))
    return tuple(_ticket(row) for row in rows)


def enqueue_ticket(db, quote_id, operation_id):
    quote_id = required_text(quote_id, 'quote_id')
    operation_id = required_text(operation_id, 'operation_id')
    with write(db):
        previous = db.execute('SELECT * FROM tickets WHERE operation_id = ?', (operation_id,)).fetchone()
        if previous is not None:
            if previous['quote_id'] != quote_id:
                raise Problem(409, 'operation_conflict', operation_id=operation_id)
            return _ticket(previous)
        if read_report_for_session(db, SESSION_ID) is not None:
            raise Problem(409, 'session_closed', session_id=SESSION_ID)
        basis = capture_enqueue_basis(db, quote_id)
        if not basis.candidate_grant_ids:
            raise Problem(422, 'no_eligible_grants', quote_id=quote_id)
        protected = pending_protected_grant(db)
        if protected is not None and all(grant_id == protected
                                         for grant_id in basis.candidate_grant_ids):
            return None
        ticket = Ticket(f'ticket-{operation_id}', operation_id, SESSION_ID, basis)
        db.execute('''
            INSERT INTO tickets (ticket_id, operation_id, session_id, quote_id, candidates_json)
            VALUES (?, ?, ?, ?, ?)
        ''', (ticket.ticket_id, operation_id, ticket.session_id, basis.quote_id,
              json_text(basis.candidate_grant_ids)))
        return ticket

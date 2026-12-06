import json

from issue.enqueue import read_ticket
from service import json_text, write

TERMINAL_STATUSES = frozenset({'shown', 'refused'})


def initialize_receipt_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS ticket_receipts (
            ticket_id TEXT PRIMARY KEY NOT NULL REFERENCES tickets (ticket_id),
            outcome_json TEXT NOT NULL
        )
    ''')


def local_ticket_status(db, ticket):
    row = db.execute('SELECT outcome_json FROM ticket_receipts WHERE ticket_id = ?',
                     (ticket.ticket_id,)).fetchone()
    if row is not None:
        return json.loads(row['outcome_json'])
    return {'ticket_id': ticket.ticket_id, 'quote_id': ticket.basis.quote_id, 'status': 'queued'}


def _verified_outcome(ticket, evidence):
    identity = {'ticket_id': ticket.ticket_id, 'quote_id': ticket.basis.quote_id}
    pending = {**identity, 'status': 'pending'}
    if not isinstance(evidence, dict) or any(evidence.get(key) != value for key, value in identity.items()):
        return pending
    status = evidence.get('status')
    if status == 'accepted':
        return {**identity, 'status': status}
    if status == 'refused' and evidence.get('reason') == 'eligibility_exhausted':
        return {**identity, 'status': status, 'reason': evidence['reason']}
    if status == 'shown':
        sequence = evidence.get('sequence')
        grant_id = evidence.get('grant_id')
        text = evidence.get('text')
        if (type(sequence) is int and sequence > 0 and isinstance(grant_id, str) and grant_id
                and isinstance(text, str) and text):
            return {**identity, 'status': status, 'sequence': sequence, 'grant_id': grant_id, 'text': text}
    return pending


def record_delivery_outcome(db, ticket, evidence):
    result = _verified_outcome(ticket, evidence)
    with write(db):
        current = local_ticket_status(db, ticket)
        if current['status'] in TERMINAL_STATUSES:
            return current
        db.execute('''
            INSERT INTO ticket_receipts (ticket_id, outcome_json) VALUES (?, ?)
            ON CONFLICT(ticket_id) DO UPDATE SET outcome_json = excluded.outcome_json
        ''', (ticket.ticket_id, json_text(result)))
        return result


def get_ticket_status(db, screen, ticket_id):
    ticket = read_ticket(db, ticket_id)
    current = local_ticket_status(db, ticket)
    if current['status'] in TERMINAL_STATUSES:
        return current
    return record_delivery_outcome(db, ticket, screen.ticket_outcome(ticket_id))

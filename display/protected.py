import json
from dataclasses import dataclass

from service import Problem, json_text, required_text, text_list, write


@dataclass(frozen=True)
class ReportedOrder:
    ticket_id: str
    candidate_grant_ids: tuple


def parse_reported_orders(value):
    if not isinstance(value, list):
        raise Problem(400, 'invalid_field', field='orders')
    orders = []
    for item in value:
        if not isinstance(item, dict):
            raise Problem(400, 'invalid_field', field='orders')
        orders.append(ReportedOrder(required_text(item.get('ticket_id'), 'ticket_id'),
                                    text_list(item.get('candidate_grant_ids'),
                                              'candidate_grant_ids')))
    return orders


def initialize_screen_protected_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS screen_protected_withdrawals (
            operation_id TEXT PRIMARY KEY NOT NULL,
            grant_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('confirmed', 'refused')),
            blocking_json TEXT NOT NULL
        )
    ''')


def _outcome(row):
    outcome = {'operation_id': row['operation_id'], 'grant_id': row['grant_id'],
               'status': row['status']}
    if row['status'] == 'refused':
        outcome['blocking_ticket_ids'] = json.loads(row['blocking_json'])
    return outcome


def read_protected_outcome(db, operation_id):
    row = db.execute('''
        SELECT operation_id, grant_id, status, blocking_json FROM screen_protected_withdrawals
        WHERE operation_id = ?
    ''', (operation_id,)).fetchone()
    return None if row is None else _outcome(row)


def _unfinished_screen_orders(db):
    rows = db.execute('''
        SELECT d.ticket_id, d.candidates_json FROM display_orders AS d
        LEFT JOIN screen_outcomes AS o ON o.ticket_id = d.ticket_id
        WHERE o.ticket_id IS NULL
    ''')
    return {row['ticket_id']: tuple(json.loads(row['candidates_json'])) for row in rows}


def apply_protected_withdrawal(db, grant_id, operation_id, reported_orders):
    with write(db):
        existing = read_protected_outcome(db, operation_id)
        if existing is not None:
            if existing['grant_id'] != grant_id:
                raise Problem(409, 'operation_conflict', operation_id=operation_id)
            return existing
        revoked = {row['grant_id'] for row in db.execute('SELECT grant_id FROM screen_revocations')}
        known = {row['ticket_id'] for row in db.execute('SELECT ticket_id FROM display_orders')}
        unfinished = _unfinished_screen_orders(db)
        for order in reported_orders:
            if order.ticket_id not in known:
                unfinished.setdefault(order.ticket_id, order.candidate_grant_ids)
        blocking = sorted(ticket_id for ticket_id, candidates in unfinished.items()
                          if grant_id in candidates
                          and not set(candidates).difference(revoked, {grant_id}))
        if blocking:
            db.execute('''
                INSERT INTO screen_protected_withdrawals
                    (operation_id, grant_id, status, blocking_json)
                VALUES (?, ?, 'refused', ?)
            ''', (operation_id, grant_id, json_text(blocking)))
        else:
            db.execute('''
                INSERT INTO screen_revocations (grant_id) VALUES (?) ON CONFLICT (grant_id) DO NOTHING
            ''', (grant_id,))
            db.execute('''
                INSERT INTO screen_protected_withdrawals
                    (operation_id, grant_id, status, blocking_json)
                VALUES (?, ?, 'confirmed', '[]')
            ''', (operation_id, grant_id))
        return read_protected_outcome(db, operation_id)

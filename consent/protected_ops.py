import json

from consent.withdrawal_ops import has_withdrawal_request
from service import Problem, json_text

TERMINAL_PROTECTED_STATUSES = frozenset({'confirmed', 'refused'})


def initialize_protected_withdrawal_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS protected_withdrawals (
            operation_id TEXT PRIMARY KEY NOT NULL,
            grant_id TEXT NOT NULL REFERENCES grants (grant_id),
            status TEXT NOT NULL CHECK (status IN ('pending', 'confirmed', 'refused')),
            blocking_json TEXT NOT NULL DEFAULT '[]'
        )
    ''')


def _outcome(row):
    outcome = {'operation_id': row['operation_id'], 'grant_id': row['grant_id'],
               'status': row['status']}
    if row['status'] == 'refused':
        outcome['blocking_ticket_ids'] = json.loads(row['blocking_json'])
    return outcome


def read_protected_operation(db, operation_id):
    row = db.execute('''
        SELECT operation_id, grant_id, status, blocking_json FROM protected_withdrawals
        WHERE operation_id = ?
    ''', (operation_id,)).fetchone()
    return None if row is None else _outcome(row)


def record_protected_request(db, operation_id, grant_id):
    previous = read_protected_operation(db, operation_id)
    if previous is not None:
        if previous['grant_id'] != grant_id:
            raise Problem(409, 'operation_conflict', operation_id=operation_id)
        return previous
    if db.execute('SELECT 1 FROM protected_withdrawals LIMIT 1').fetchone() is not None:
        raise Problem(409, 'protected_withdrawal_conflict', operation_id=operation_id)
    if has_withdrawal_request(db, grant_id):
        raise Problem(409, 'protected_withdrawal_conflict', operation_id=operation_id)
    db.execute('''
        INSERT INTO protected_withdrawals (operation_id, grant_id, status) VALUES (?, ?, 'pending')
    ''', (operation_id, grant_id))
    return read_protected_operation(db, operation_id)


def record_protected_result(db, operation_id, status, blocking_ticket_ids=()):
    db.execute('''
        UPDATE protected_withdrawals SET status = ?, blocking_json = ? WHERE operation_id = ?
    ''', (status, json_text(sorted(set(blocking_ticket_ids))), operation_id))
    return read_protected_operation(db, operation_id)


def pending_protected_grant(db):
    row = db.execute('''
        SELECT grant_id FROM protected_withdrawals WHERE status = 'pending' LIMIT 1
    ''').fetchone()
    return None if row is None else row['grant_id']


def confirmed_protected_grant_ids(db):
    rows = db.execute("SELECT grant_id FROM protected_withdrawals WHERE status = 'confirmed'")
    return {row['grant_id'] for row in rows}

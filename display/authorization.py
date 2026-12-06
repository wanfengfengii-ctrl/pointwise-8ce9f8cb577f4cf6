from service import Problem, write


def initialize_authorization_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS screen_revocations (
            grant_id TEXT PRIMARY KEY NOT NULL
        );
        CREATE TABLE IF NOT EXISTS screen_withdrawals (
            operation_id TEXT PRIMARY KEY NOT NULL,
            grant_id TEXT NOT NULL REFERENCES screen_revocations (grant_id)
        );
    ''')


def read_withdrawal_receipt(db, operation_id):
    row = db.execute('SELECT grant_id FROM screen_withdrawals WHERE operation_id = ?',
                     (operation_id,)).fetchone()
    if row is None:
        return None
    return {'operation_id': operation_id, 'grant_id': row['grant_id'], 'status': 'confirmed'}


def apply_withdrawal(db, grant_id, operation_id):
    with write(db):
        receipt = read_withdrawal_receipt(db, operation_id)
        if receipt is not None:
            if receipt['grant_id'] != grant_id:
                raise Problem(409, 'operation_conflict', operation_id=operation_id)
            return receipt
        db.execute('INSERT INTO screen_revocations (grant_id) VALUES (?) ON CONFLICT(grant_id) DO NOTHING',
                   (grant_id,))
        db.execute('INSERT INTO screen_withdrawals (operation_id, grant_id) VALUES (?, ?)',
                   (operation_id, grant_id))
        return read_withdrawal_receipt(db, operation_id)


def eligible_at_display(db, candidate_grant_ids):
    revoked = {row['grant_id'] for row in db.execute('SELECT grant_id FROM screen_revocations')}
    return tuple(sorted(set(candidate_grant_ids).difference(revoked)))

from service import Problem


def initialize_withdrawal_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS withdrawal_operations (
            operation_id TEXT PRIMARY KEY NOT NULL,
            grant_id TEXT NOT NULL REFERENCES grants (grant_id),
            status TEXT NOT NULL CHECK (status IN ('pending', 'confirmed'))
        );
        CREATE INDEX IF NOT EXISTS withdrawals_by_grant ON withdrawal_operations (grant_id);
    ''')


def read_withdrawal_operation(db, operation_id):
    row = db.execute('''
        SELECT operation_id, grant_id, status FROM withdrawal_operations WHERE operation_id = ?
    ''', (operation_id,)).fetchone()
    return dict(row) if row is not None else None


def record_withdrawal_request(db, operation_id, grant_id):
    previous = read_withdrawal_operation(db, operation_id)
    if previous is not None:
        if previous['grant_id'] != grant_id:
            raise Problem(409, 'operation_conflict', operation_id=operation_id)
        return previous
    db.execute('''
        INSERT INTO withdrawal_operations (operation_id, grant_id, status) VALUES (?, ?, 'pending')
    ''', (operation_id, grant_id))
    return read_withdrawal_operation(db, operation_id)


def mark_withdrawal_confirmed(db, operation_id):
    db.execute("UPDATE withdrawal_operations SET status = 'confirmed' WHERE operation_id = ?",
               (operation_id,))
    return read_withdrawal_operation(db, operation_id)


def has_withdrawal_request(db, grant_id):
    row = db.execute('SELECT 1 FROM withdrawal_operations WHERE grant_id = ? LIMIT 1', (grant_id,))
    return row.fetchone() is not None

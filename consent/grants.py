from quotes.catalog import get_frozen_quote
from service import Problem, required_text, text_list, write


def initialize_grant_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS grants (
            grant_id TEXT PRIMARY KEY NOT NULL
        );
        CREATE TABLE IF NOT EXISTS grant_scope (
            grant_id TEXT NOT NULL REFERENCES grants (grant_id),
            quote_id TEXT NOT NULL,
            PRIMARY KEY (grant_id, quote_id)
        );
        CREATE INDEX IF NOT EXISTS scope_by_quote ON grant_scope (quote_id, grant_id);
    ''')


def get_grant(db, grant_id):
    if db.execute('SELECT 1 FROM grants WHERE grant_id = ?', (grant_id,)).fetchone() is None:
        raise Problem(404, 'unknown_grant', grant_id=grant_id)
    rows = db.execute('SELECT quote_id FROM grant_scope WHERE grant_id = ?', (grant_id,))
    return {'grant_id': grant_id, 'quote_ids': sorted(row['quote_id'] for row in rows)}


def register_grant(db, grant_id, quote_ids):
    grant_id = required_text(grant_id, 'grant_id')
    scope = text_list(quote_ids, 'quote_ids')
    with write(db):
        existing = db.execute('SELECT 1 FROM grants WHERE grant_id = ?', (grant_id,)).fetchone()
        if existing:
            record = get_grant(db, grant_id)
            if tuple(record['quote_ids']) != scope:
                raise Problem(409, 'grant_scope_conflict', grant_id=grant_id)
            return record
        for quote_id in scope:
            get_frozen_quote(db, quote_id)
        db.execute('INSERT INTO grants (grant_id) VALUES (?)', (grant_id,))
        db.executemany('INSERT INTO grant_scope (grant_id, quote_id) VALUES (?, ?)',
                       ((grant_id, quote_id) for quote_id in scope))
        return get_grant(db, grant_id)


def list_grants_covering_quote(db, quote_id):
    return tuple(row['grant_id'] for row in db.execute('''
        SELECT grant_id FROM grant_scope WHERE quote_id = ?
    ''', (quote_id,)))


def grant_scopes_overlap(db, first_grant_id, second_grant_id):
    row = db.execute('''
        SELECT 1 FROM grant_scope AS first
        JOIN grant_scope AS second ON second.quote_id = first.quote_id
        WHERE first.grant_id = ? AND second.grant_id = ? LIMIT 1
    ''', (first_grant_id, second_grant_id)).fetchone()
    return row is not None

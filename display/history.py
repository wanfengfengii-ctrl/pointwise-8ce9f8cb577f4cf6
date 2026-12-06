from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Appearance:
    ticket_id: str
    quote_id: str
    text: str
    sequence: int
    grant_id: str

    def outcome(self):
        return {**asdict(self), 'status': 'shown'}


def initialize_history_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS screen_outcomes (
            ticket_id TEXT PRIMARY KEY NOT NULL REFERENCES display_orders (ticket_id),
            status TEXT NOT NULL CHECK (status IN ('shown', 'refused')),
            sequence INTEGER UNIQUE,
            grant_id TEXT,
            CHECK ((status = 'shown' AND sequence IS NOT NULL AND sequence > 0 AND grant_id IS NOT NULL)
                   OR (status = 'refused' AND sequence IS NULL AND grant_id IS NULL))
        )
    ''')


def _appearance(row):
    return Appearance(row['ticket_id'], row['quote_id'], row['text'], row['sequence'], row['grant_id'])


def read_screen_outcome(db, ticket_id):
    row = db.execute('''
        SELECT d.ticket_id, d.quote_id, d.text, o.status, o.sequence, o.grant_id
        FROM display_orders AS d
        LEFT JOIN screen_outcomes AS o ON o.ticket_id = d.ticket_id
        WHERE d.ticket_id = ?
    ''', (ticket_id,)).fetchone()
    if row is None:
        return None
    if row['status'] == 'shown':
        return _appearance(row).outcome()
    identity = {'ticket_id': row['ticket_id'], 'quote_id': row['quote_id']}
    if row['status'] == 'refused':
        return {**identity, 'status': 'refused', 'reason': 'eligibility_exhausted'}
    return {**identity, 'status': 'accepted'}


def record_appearance(db, order, grant_id):
    sequence = db.execute('SELECT COALESCE(MAX(sequence), 0) + 1 FROM screen_outcomes').fetchone()[0]
    db.execute('''
        INSERT INTO screen_outcomes (ticket_id, status, sequence, grant_id) VALUES (?, 'shown', ?, ?)
    ''', (order.ticket_id, sequence, grant_id))
    return Appearance(order.ticket_id, order.quote_id, order.text, sequence, grant_id).outcome()


def record_eligibility_refusal(db, order):
    db.execute("INSERT INTO screen_outcomes (ticket_id, status) VALUES (?, 'refused')", (order.ticket_id,))
    return read_screen_outcome(db, order.ticket_id)


def list_appearances(db):
    rows = db.execute('''
        SELECT d.ticket_id, d.quote_id, d.text, o.sequence, o.grant_id
        FROM screen_outcomes AS o JOIN display_orders AS d ON d.ticket_id = o.ticket_id
        WHERE o.status = 'shown' ORDER BY o.sequence
    ''')
    return [_appearance(row).outcome() for row in rows]


def latest_appearance(db):
    row = db.execute('''
        SELECT d.ticket_id, d.quote_id, d.text, o.sequence, o.grant_id
        FROM screen_outcomes AS o JOIN display_orders AS d ON d.ticket_id = o.ticket_id
        WHERE o.status = 'shown' ORDER BY o.sequence DESC LIMIT 1
    ''').fetchone()
    return None if row is None else _appearance(row).outcome()

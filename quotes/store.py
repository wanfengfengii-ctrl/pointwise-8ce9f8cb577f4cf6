from service import required_text, write


def initialize_quote_store(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS interview_segments (
            interview_id TEXT NOT NULL,
            segment_id TEXT NOT NULL,
            title TEXT NOT NULL,
            text TEXT NOT NULL,
            PRIMARY KEY (interview_id, segment_id)
        );
        CREATE TABLE IF NOT EXISTS frozen_quotes (
            quote_no INTEGER PRIMARY KEY,
            text TEXT NOT NULL,
            interview_id TEXT NOT NULL,
            segment_id TEXT NOT NULL,
            title TEXT NOT NULL,
            segment_text TEXT NOT NULL
        );
    ''')


def seed_interview_sources(db, segments):
    fields = ('interview_id', 'segment_id', 'title', 'text')
    rows = [tuple(required_text(segment.get(field), field) for field in fields)
            for segment in segments]
    with write(db):
        db.executemany('''
            INSERT INTO interview_segments (interview_id, segment_id, title, text)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(interview_id, segment_id) DO NOTHING
        ''', rows)


def read_interview_segment(db, interview_id, segment_id):
    return db.execute('''
        SELECT interview_id, segment_id, title, text FROM interview_segments
        WHERE interview_id = ? AND segment_id = ?
    ''', (interview_id, segment_id)).fetchone()


def insert_frozen_quote(db, draft, source):
    cursor = db.execute('''
        INSERT INTO frozen_quotes (text, interview_id, segment_id, title, segment_text)
        VALUES (?, ?, ?, ?, ?)
    ''', (draft.text, source.interview_id, source.segment_id, source.title, source.segment_text))
    return f'quote-{cursor.lastrowid}'


def read_frozen_quote(db, quote_id):
    if not quote_id.startswith('quote-'):
        return None
    number = quote_id.removeprefix('quote-')
    if not number or len(number) > 19 or not number.isascii() or not number.isdecimal():
        return None
    return db.execute('''
        SELECT text, interview_id, segment_id, title, segment_text FROM frozen_quotes
        WHERE quote_no = ? AND 'quote-' || quote_no = ?
    ''', (number, quote_id)).fetchone()

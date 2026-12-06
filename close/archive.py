import json
from dataclasses import asdict

from service import json_text


def initialize_report_archive(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS fixed_reports (
            report_id TEXT PRIMARY KEY NOT NULL,
            session_id TEXT NOT NULL UNIQUE,
            report_json TEXT NOT NULL
        )
    ''')


def read_report_for_session(db, session_id):
    row = db.execute('SELECT report_json FROM fixed_reports WHERE session_id = ?', (session_id,)).fetchone()
    return None if row is None else json.loads(row['report_json'])


def read_fixed_report(db, report_id):
    row = db.execute('SELECT report_json FROM fixed_reports WHERE report_id = ?', (report_id,)).fetchone()
    return None if row is None else json.loads(row['report_json'])


def save_fixed_report(db, session_id, entries):
    report_id = f'report-{session_id}'
    report = {'status': 'closed', 'session_id': session_id, 'report_id': report_id,
              'entries': [asdict(entry) for entry in entries]}
    db.execute('INSERT INTO fixed_reports (report_id, session_id, report_json) VALUES (?, ?, ?)',
               (report_id, session_id, json_text(report)))
    return report

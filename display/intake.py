import json
from dataclasses import dataclass

from service import Problem, json_text, required_text, text_list, write


@dataclass(frozen=True)
class DisplayOrder:
    ticket_id: str
    quote_id: str
    text: str
    candidate_grant_ids: tuple[str, ...]

    @classmethod
    def from_delivery(cls, delivery):
        return cls(required_text(delivery.get('ticket_id'), 'ticket_id'),
                   required_text(delivery.get('quote_id'), 'quote_id'),
                   required_text(delivery.get('text'), 'text'),
                   text_list(delivery.get('candidate_grant_ids'), 'candidate_grant_ids'))


def initialize_intake_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS display_orders (
            ticket_id TEXT PRIMARY KEY NOT NULL,
            quote_id TEXT NOT NULL,
            text TEXT NOT NULL,
            candidates_json TEXT NOT NULL
        )
    ''')


def read_order(db, ticket_id):
    row = db.execute('SELECT * FROM display_orders WHERE ticket_id = ?', (ticket_id,)).fetchone()
    if row is None:
        return None
    return DisplayOrder(row['ticket_id'], row['quote_id'], row['text'],
                        tuple(json.loads(row['candidates_json'])))


def receive_order(db, order):
    with write(db):
        previous = read_order(db, order.ticket_id)
        if previous is not None:
            if previous != order:
                raise Problem(409, 'order_conflict', ticket_id=order.ticket_id)
            return previous
        db.execute('''
            INSERT INTO display_orders (ticket_id, quote_id, text, candidates_json) VALUES (?, ?, ?, ?)
        ''', (order.ticket_id, order.quote_id, order.text, json_text(order.candidate_grant_ids)))
        return order

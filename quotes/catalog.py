from dataclasses import dataclass

from quotes.sources import VerifiedSource
from quotes.store import read_frozen_quote
from service import Problem


@dataclass(frozen=True)
class FrozenQuote:
    quote_id: str
    text: str
    source: VerifiedSource


def get_frozen_quote(db, quote_id):
    row = read_frozen_quote(db, quote_id)
    if row is None:
        raise Problem(404, 'unknown_quote', quote_id=quote_id)
    source = VerifiedSource(row['interview_id'], row['segment_id'], row['title'], row['segment_text'])
    return FrozenQuote(quote_id, row['text'], source)

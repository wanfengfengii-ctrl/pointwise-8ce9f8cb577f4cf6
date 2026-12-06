from dataclasses import dataclass

from consent.scope import match_grants
from quotes.catalog import get_frozen_quote


@dataclass(frozen=True)
class QueueBasis:
    quote_id: str
    candidate_grant_ids: tuple[str, ...]


def capture_enqueue_basis(db, quote_id):
    quote = get_frozen_quote(db, quote_id)
    candidate_grant_ids = match_grants(db, quote.quote_id)
    return QueueBasis(quote.quote_id, candidate_grant_ids)

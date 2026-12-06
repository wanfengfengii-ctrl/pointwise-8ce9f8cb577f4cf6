from quotes.catalog import FrozenQuote
from quotes.drafts import QuoteDraft
from quotes.sources import verify_source
from quotes.store import insert_frozen_quote
from service import write


def finalize_quote(db, draft: QuoteDraft):
    with write(db):
        source = verify_source(db, draft)
        quote_id = insert_frozen_quote(db, draft, source)
        return FrozenQuote(quote_id, draft.text, source)

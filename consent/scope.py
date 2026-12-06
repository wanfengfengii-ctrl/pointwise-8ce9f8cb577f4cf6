from consent.grants import list_grants_covering_quote
from consent.withdrawal_ops import has_withdrawal_request


def match_grants(db, quote_id):
    grant_ids = list_grants_covering_quote(db, quote_id)
    return tuple(sorted(grant_id for grant_id in grant_ids
                        if not has_withdrawal_request(db, grant_id)))

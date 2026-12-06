from issue.enqueue import read_ticket
from issue.receipts import TERMINAL_STATUSES, local_ticket_status, record_delivery_outcome
from quotes.catalog import get_frozen_quote


def build_delivery(db, ticket):
    quote = get_frozen_quote(db, ticket.basis.quote_id)
    return {
        'ticket_id': ticket.ticket_id,
        'quote_id': quote.quote_id,
        'text': quote.text,
        'candidate_grant_ids': list(ticket.basis.candidate_grant_ids),
    }


def dispatch_ticket(db, screen, ticket_id, *, show):
    ticket = read_ticket(db, ticket_id)
    current = local_ticket_status(db, ticket)
    if current['status'] in TERMINAL_STATUSES:
        return current
    accepted = screen.intake(build_delivery(db, ticket))
    outcome = record_delivery_outcome(db, ticket, accepted)
    if show and outcome['status'] == 'accepted':
        return record_delivery_outcome(db, ticket, screen.show(ticket_id))
    return outcome

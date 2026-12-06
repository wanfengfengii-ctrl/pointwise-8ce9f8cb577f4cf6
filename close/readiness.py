from dataclasses import dataclass

from issue.enqueue import Ticket, list_session_tickets
from issue.receipts import TERMINAL_STATUSES, get_ticket_status


@dataclass(frozen=True)
class CloseReadiness:
    ticket_ids: tuple[str, ...]
    terminals: tuple[tuple[Ticket, dict], ...]
    pending_ticket_ids: tuple[str, ...]


def collect_session_outcomes(db, screen, session_id):
    tickets = list_session_tickets(db, session_id)
    terminals = []
    pending = []
    for ticket in tickets:
        outcome = get_ticket_status(db, screen, ticket.ticket_id)
        if outcome['status'] in TERMINAL_STATUSES:
            terminals.append((ticket, outcome))
        else:
            pending.append(ticket.ticket_id)
    return CloseReadiness(tuple(ticket.ticket_id for ticket in tickets), tuple(terminals), tuple(pending))

from dataclasses import dataclass

from close.readiness import CloseReadiness
from quotes.catalog import get_frozen_quote
from quotes.sources import VerifiedSource
from service import Problem


@dataclass(frozen=True)
class ReportEntry:
    sequence: int
    ticket_id: str
    quote_id: str
    text: str
    source: VerifiedSource
    grant_id: str


class UnreconciledEntry(Exception):
    def __init__(self, ticket_id):
        super().__init__(ticket_id)
        self.ticket_id = ticket_id


def assemble_report_entries(db, readiness: CloseReadiness):
    entries = []
    tickets_by_sequence = {}
    for ticket, outcome in readiness.terminals:
        try:
            quote = get_frozen_quote(db, ticket.basis.quote_id)
        except Problem as error:
            if error.status == 404:
                raise UnreconciledEntry(ticket.ticket_id) from None
            raise
        if outcome['status'] == 'refused':
            continue
        sequence = outcome['sequence']
        if outcome['text'] != quote.text or sequence in tickets_by_sequence:
            raise UnreconciledEntry(ticket.ticket_id)
        tickets_by_sequence[sequence] = ticket.ticket_id
        entries.append(ReportEntry(sequence, ticket.ticket_id, quote.quote_id, quote.text,
                                   quote.source, outcome['grant_id']))
    return tuple(sorted(entries, key=lambda entry: entry.sequence))

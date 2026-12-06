from display.authorization import eligible_at_display
from display.history import read_screen_outcome, record_appearance, record_eligibility_refusal
from display.intake import read_order
from service import Problem, write


def show_ticket(db, ticket_id):
    with write(db):
        current = read_screen_outcome(db, ticket_id)
        if current is None:
            raise Problem(404, 'unknown_screen_order', ticket_id=ticket_id)
        if current['status'] in ('shown', 'refused'):
            return current
        order = read_order(db, ticket_id)
        eligible = eligible_at_display(db, order.candidate_grant_ids)
        if not eligible:
            return record_eligibility_refusal(db, order)
        return record_appearance(db, order, eligible[0])

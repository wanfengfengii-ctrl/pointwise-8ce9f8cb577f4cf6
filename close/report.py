from close.archive import read_report_for_session, save_fixed_report
from close.readiness import collect_session_outcomes
from close.reconcile import UnreconciledEntry, assemble_report_entries
from issue.enqueue import SESSION_ID, list_session_tickets
from service import Problem, required_text, write


def _pending(session_id, ticket_ids):
    return {'status': 'pending', 'session_id': session_id, 'pending_ticket_ids': sorted(set(ticket_ids))}


def close_session(db, screen, session_id):
    session_id = required_text(session_id, 'session_id')
    if session_id != SESSION_ID:
        raise Problem(404, 'unknown_session', session_id=session_id)
    previous = read_report_for_session(db, session_id)
    if previous is not None:
        return previous

    readiness = collect_session_outcomes(db, screen, session_id)
    with write(db):
        previous = read_report_for_session(db, session_id)
        if previous is not None:
            return previous
        current_ids = {ticket.ticket_id for ticket in list_session_tickets(db, session_id)}
        changed = current_ids.symmetric_difference(readiness.ticket_ids)
        if changed or readiness.pending_ticket_ids:
            return _pending(session_id, changed.union(readiness.pending_ticket_ids))
        try:
            entries = assemble_report_entries(db, readiness)
        except UnreconciledEntry as error:
            return _pending(session_id, [error.ticket_id])
        return save_fixed_report(db, session_id, entries)

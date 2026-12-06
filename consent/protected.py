from consent.grants import get_grant
from consent.protected_ops import (TERMINAL_PROTECTED_STATUSES, read_protected_operation,
                                   record_protected_request, record_protected_result)
from issue.enqueue import SESSION_ID, list_session_tickets
from issue.receipts import TERMINAL_STATUSES, local_ticket_status
from service import Problem, required_text, write


def _unfinished_orders_with_grant(db, grant_id):
    orders = []
    for ticket in list_session_tickets(db, SESSION_ID):
        if grant_id not in ticket.basis.candidate_grant_ids:
            continue
        if local_ticket_status(db, ticket)['status'] in TERMINAL_STATUSES:
            continue
        orders.append({'ticket_id': ticket.ticket_id,
                       'candidate_grant_ids': list(ticket.basis.candidate_grant_ids)})
    return orders


def _verified_receipt(operation, receipt):
    if not isinstance(receipt, dict):
        return None
    if (receipt.get('operation_id') != operation['operation_id']
            or receipt.get('grant_id') != operation['grant_id']):
        return None
    status = receipt.get('status')
    if status == 'confirmed':
        return 'confirmed', ()
    if status == 'refused':
        blocking = receipt.get('blocking_ticket_ids')
        if (isinstance(blocking, list) and blocking
                and all(isinstance(item, str) and item for item in blocking)):
            return 'refused', tuple(blocking)
    return None


def record_protected_receipt(db, operation_id, receipt):
    with write(db):
        operation = read_protected_operation(db, operation_id)
        if operation['status'] in TERMINAL_PROTECTED_STATUSES:
            return operation
        verified = _verified_receipt(operation, receipt)
        if verified is None:
            return operation
        status, blocking_ticket_ids = verified
        return record_protected_result(db, operation_id, status, blocking_ticket_ids)


def protected_withdraw_grant(db, screen, grant_id, operation_id):
    grant_id = required_text(grant_id, 'grant_id')
    operation_id = required_text(operation_id, 'operation_id')
    with write(db):
        get_grant(db, grant_id)
        operation = record_protected_request(db, operation_id, grant_id)
    if operation['status'] in TERMINAL_PROTECTED_STATUSES:
        return operation
    orders = _unfinished_orders_with_grant(db, grant_id)
    receipt = screen.protected_withdraw(grant_id, operation_id, orders)
    return record_protected_receipt(db, operation_id, receipt)


def get_protected_withdrawal_status(db, operation_id):
    operation = read_protected_operation(db, operation_id)
    if operation is None:
        raise Problem(404, 'unknown_protected_withdrawal', operation_id=operation_id)
    return operation

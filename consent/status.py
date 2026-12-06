from consent.withdrawal_ops import mark_withdrawal_confirmed, read_withdrawal_operation
from service import Problem, write


def _load_operation(db, operation_id):
    operation = read_withdrawal_operation(db, operation_id)
    if operation is None:
        raise Problem(404, 'unknown_withdrawal', operation_id=operation_id)
    return operation


def record_withdrawal_receipt(db, operation_id, receipt):
    with write(db):
        operation = _load_operation(db, operation_id)
        if operation['status'] == 'confirmed':
            return operation
        if (isinstance(receipt, dict) and receipt.get('status') == 'confirmed'
                and receipt.get('operation_id') == operation_id
                and receipt.get('grant_id') == operation['grant_id']):
            return mark_withdrawal_confirmed(db, operation_id)
        return operation


def get_withdrawal_status(db, screen, operation_id):
    operation = _load_operation(db, operation_id)
    if operation['status'] == 'confirmed':
        return operation
    return record_withdrawal_receipt(db, operation_id, screen.withdrawal_receipt(operation_id))

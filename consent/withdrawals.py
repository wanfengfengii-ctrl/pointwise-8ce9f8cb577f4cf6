from consent.grants import get_grant
from consent.status import record_withdrawal_receipt
from consent.withdrawal_ops import record_withdrawal_request
from service import required_text, write


def withdraw_grant(db, screen, grant_id, operation_id):
    grant_id = required_text(grant_id, 'grant_id')
    operation_id = required_text(operation_id, 'operation_id')
    with write(db):
        get_grant(db, grant_id)
        operation = record_withdrawal_request(db, operation_id, grant_id)
    if operation['status'] == 'confirmed':
        return operation
    receipt = screen.withdraw(grant_id, operation_id)
    return record_withdrawal_receipt(db, operation_id, receipt)

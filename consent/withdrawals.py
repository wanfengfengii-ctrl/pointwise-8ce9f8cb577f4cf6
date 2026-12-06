from consent.grants import get_grant, grant_scopes_overlap
from consent.protected_ops import pending_protected_grant
from consent.status import record_withdrawal_receipt
from consent.withdrawal_ops import read_withdrawal_operation, record_withdrawal_request
from service import required_text, write


def withdraw_grant(db, screen, grant_id, operation_id):
    grant_id = required_text(grant_id, 'grant_id')
    operation_id = required_text(operation_id, 'operation_id')
    with write(db):
        get_grant(db, grant_id)
        if read_withdrawal_operation(db, operation_id) is None:
            protected = pending_protected_grant(db)
            if protected is not None and grant_scopes_overlap(db, protected, grant_id):
                return {'operation_id': operation_id, 'grant_id': grant_id, 'status': 'pending'}
        operation = record_withdrawal_request(db, operation_id, grant_id)
    if operation['status'] == 'confirmed':
        return operation
    receipt = screen.withdraw(grant_id, operation_id)
    return record_withdrawal_receipt(db, operation_id, receipt)

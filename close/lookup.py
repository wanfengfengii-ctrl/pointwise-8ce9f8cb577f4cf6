from close.archive import read_fixed_report
from service import Problem


def get_report(db, report_id):
    report = read_fixed_report(db, report_id)
    if report is None:
        raise Problem(404, 'unknown_report', report_id=report_id)
    return report

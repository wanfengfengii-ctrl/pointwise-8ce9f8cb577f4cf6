from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory

from display.http import run_display
from issue.http import SAMPLE_FILE, run_issuance
from service import endpoint, json_request, json_text, running


def demonstrate(issuer, screen):
    def post(path, status=200, **body):
        code, result = json_request(issuer, 'POST', path, body)
        if code != status:
            raise RuntimeError(f'{path} returned {code}: {result}')
        return result

    texts = ('渡口开始通电', '船班改在清晨出发')
    quotes = [post('/finalize', 201, text=text, source={'interview_id': 'Y01', 'segment_id': segment})
              for segment, text in zip(('p1', 'p2'), texts)]
    first_quote, second_quote = (quote['quote_id'] for quote in quotes)
    post('/grant', grant_id='A', quote_ids=[first_quote, second_quote])
    post('/grant', grant_id='B', quote_ids=[first_quote])
    first_order = post('/enqueue', quote_id=first_quote, operation_id='Q1')['ticket_id']
    old_order = post('/enqueue', quote_id=second_quote, operation_id='Q2')['ticket_id']
    assert post('/intake', ticket_id=first_order)['status'] == 'accepted'
    assert post('/withdraw', grant_id='A', operation_id='withdraw-A')['status'] == 'confirmed'
    post('/grant', grant_id='C', quote_ids=[second_quote])
    first = post('/show', ticket_id=first_order)
    old = post('/show', 409, ticket_id=old_order)
    new_order = post('/enqueue', quote_id=second_quote, operation_id='Q3')['ticket_id']
    new = post('/show', ticket_id=new_order)

    actual = [[first['ticket_id'], first['status'], first['grant_id']],
              [old['ticket_id'], old['status'], old.get('grant_id')],
              [new['ticket_id'], new['status'], new['grant_id']]]
    expected = [['ticket-Q1', 'shown', 'B'], ['ticket-Q2', 'refused', None], ['ticket-Q3', 'shown', 'C']]
    assert actual == expected and 'sequence' not in old
    assert json_request(issuer, 'GET', endpoint('/status', ticket_id=old_order)) == (200, old)
    assert json_request(screen, 'GET', '/screen') == (200, {'appearance': new})
    assert json_request(screen, 'GET', '/screen/history') == (200, {'appearances': [first, new]})

    report = post('/close', session_id='exhibit')
    assert json_request(issuer, 'GET', endpoint('/report', report_id=report['report_id'])) == (200, report)
    downstream_actual = [[entry['sequence'], entry['ticket_id'], entry['grant_id'],
                          entry['source']['segment_id'], entry['text']] for entry in report['entries']]
    downstream_expected = [[1, 'ticket-Q1', 'B', 'p1', '渡口开始通电'],
                           [2, 'ticket-Q3', 'C', 'p2', '船班改在清晨出发']]
    assert downstream_actual == downstream_expected
    return {
        'case_id': 'v5',
        'input': {'Q1': ['A', 'B'], 'Q2': ['A'], 'withdraw': 'A', 'later': 'C', 'Q3': ['C']},
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': ['issue/enqueue.py', 'issue/dispatch.py', 'display/authorization.py',
                       'display/show.py', 'close/reconcile.py'],
        'oracle': '手工从原候选去掉 A。Q1 留 B，Q2 耗尽。C 只进入 Q3。按实际调用顺序列出两次实显。',
    }


def main():
    token = token_hex(24)
    with TemporaryDirectory(prefix='oral-history-demo-') as directory:
        root = Path(directory)
        with running(run_display(root / 'display.sqlite3', token, port=0)) as screen:
            server = run_issuance(root / 'issue.sqlite3', screen, token, port=0, sample_file=SAMPLE_FILE)
            with running(server) as issuer:
                scenario = demonstrate(issuer, screen)
    print('POINTWISE_SCENARIO ' + json_text(scenario))


if __name__ == '__main__':
    main()

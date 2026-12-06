from concurrent.futures import ThreadPoolExecutor

from tests.support import Barrier, ExhibitTestCase


class CloseTests(ExhibitTestCase):
    def test_v7_report_uses_actual_sequence_and_provenance_after_restart(self):
        q1 = self.finalize('渡口开始通电')
        q2 = self.finalize('船班改在清晨出发', segment='p2')
        self.grant('A', q1['quote_id'])
        self.grant('B', q2['quote_id'])
        first = self.enqueue(q1['quote_id'], 'queued-first')
        second = self.enqueue(q2['quote_id'], 'queued-second')
        self.show(second)
        self.show(first)
        self.expect(self.exhibit.post('/withdraw', grant_id='B', operation_id='withdraw-B'))
        report = self.report()
        self.assertEqual(report['entries'], [
            {'sequence': 1, 'ticket_id': second, 'quote_id': q2['quote_id'], 'text': '船班改在清晨出发',
             'source': {'interview_id': 'Y01', 'segment_id': 'p2', 'title': '老渡口的夜灯',
                        'segment_text': '那年夏天，船班改在清晨出发。'}, 'grant_id': 'B'},
            {'sequence': 2, 'ticket_id': first, 'quote_id': q1['quote_id'], 'text': '渡口开始通电',
             'source': {'interview_id': 'Y01', 'segment_id': 'p1', 'title': '老渡口的夜灯',
                        'segment_text': '渡口开始通电那晚，整条堤岸都亮了。'}, 'grant_id': 'A'},
        ])
        self.assertEqual(report['status'], 'closed')
        self.exhibit.restart()
        self.assertEqual(self.expect(self.exhibit.get('/report', report_id=report['report_id'])), report)
        self.assertEqual(self.report(), report)
        self.assertEqual(self.enqueue(q1['quote_id'], 'queued-first'), first)
        error = self.expect(self.exhibit.post('/enqueue', quote_id=q1['quote_id'], operation_id='after-close'), 409)
        self.assertEqual(error['error'], 'session_closed')

    def test_v7_unknown_report_and_empty_session(self):
        self.assertEqual(self.expect(self.exhibit.get('/report', report_id='report-exhibit'), 404)['error'],
                         'unknown_report')
        self.assertEqual(self.report(), {'status': 'closed', 'session_id': 'exhibit',
                                         'report_id': 'report-exhibit', 'entries': []})

    def test_v8_unarrived_or_accepted_ticket_blocks_close(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        ticket = self.enqueue(qid, 'unfinished')
        for admit in (False, True):
            with self.subTest(admit=admit):
                if admit:
                    self.assertEqual(self.expect(self.exhibit.post('/intake', ticket_id=ticket))['status'], 'accepted')
                pending = self.expect(self.exhibit.post('/close', session_id='exhibit'), 202)
                self.assertEqual(pending, {'status': 'pending', 'session_id': 'exhibit',
                                           'pending_ticket_ids': [ticket]})
                self.expect(self.exhibit.get('/report', report_id='report-exhibit'), 404)
        self.assertEqual(self.history(), [])
        self.show(ticket)
        self.assertEqual([entry['ticket_id'] for entry in self.report()['entries']], [ticket])

    def test_v8_resolve_then_close_after_lost_show_and_lookup(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        ticket = self.enqueue(qid, 'lost-at-close')
        self.exhibit.gates.add('drop_reply', 'POST', '/internal/show')
        self.show(ticket, status=202)
        self.assertEqual(len(self.history()), 1)
        actual = self.history()[0]
        self.exhibit.gates.add('drop_reply', 'GET', '/internal/outcome')
        pending = self.expect(self.exhibit.post('/close', session_id='exhibit'), 202)
        self.assertEqual(pending['pending_ticket_ids'], [ticket])
        self.assertNotIn('report_id', pending)
        self.expect(self.exhibit.get('/report', report_id='report-exhibit'), 404)
        self.exhibit.restart()
        report = self.report()
        self.assertEqual(len(report['entries']), 1)
        entry = report['entries'][0]
        self.assertEqual((entry['ticket_id'], entry['sequence'], entry['grant_id']), (ticket, 1, 'A'))
        self.assertEqual(self.expect(self.exhibit.get('/status', ticket_id=ticket)), actual)
        self.assertEqual(self.expect(self.exhibit.get('/report', report_id=report['report_id'])), report)

    def test_close_rechecks_queue_scope_after_screen_lookup(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        first = self.enqueue(qid, 'first')
        self.exhibit.gates.add('drop_reply', 'POST', '/internal/show')
        self.show(first, status=202)
        pause = self.exhibit.gates.add('pause_reply', 'GET', '/internal/outcome', Barrier())
        with ThreadPoolExecutor(max_workers=1) as worker:
            closing = worker.submit(self.exhibit.post, '/close', session_id='exhibit')
            try:
                self.assertTrue(pause.entered.wait(4))
                second = self.enqueue(qid, 'during-close')
            finally:
                pause.release.set()
            result = self.expect(closing.result(timeout=8), 202)
        self.assertEqual(result['pending_ticket_ids'], [second])
        self.expect(self.exhibit.get('/report', report_id='report-exhibit'), 404)
        self.show(second)
        self.assertEqual([entry['ticket_id'] for entry in self.report()['entries']], [first, second])

from tests.support import Barrier, ExhibitTestCase


class ConsentDisplayTests(ExhibitTestCase):
    def test_v5_new_permission_is_only_for_new_orders(self):
        quote = self.finalize('船班改在清晨出发', segment='p2')
        qid = quote['quote_id']
        self.grant('A', qid)
        old = self.enqueue(qid, 'Q2')
        self.expect(self.exhibit.screen('GET', '/internal/outcome', ticket_id=old), 404)
        self.assertEqual(self.expect(self.exhibit.post('/withdraw', grant_id='A', operation_id='w'))['status'],
                         'confirmed')
        self.grant('C', qid)
        refusal = self.show(old, status=409)
        self.assertEqual(refusal, {'ticket_id': old, 'quote_id': qid, 'status': 'refused',
                                   'reason': 'eligibility_exhausted'})
        self.assertEqual(self.history(), [])
        fresh = self.enqueue(qid, 'Q3')
        shown = self.show(fresh)
        self.assertEqual((shown['grant_id'], shown['sequence']), ('C', 1))
        self.assertEqual(self.show(old, status=409), refusal)
        self.assertEqual(self.expect(self.exhibit.get('/status', ticket_id=old)), refusal)
        self.assertEqual(self.history(), [shown])
        self.assertEqual([(entry['ticket_id'], entry['grant_id']) for entry in self.report()['entries']],
                         [(fresh, 'C')])

    def test_v5_surviving_original_and_late_original_share_one_withdrawal(self):
        first = self.finalize('渡口开始通电')['quote_id']
        second = self.finalize('船班改在清晨出发', segment='p2')['quote_id']
        self.grant('A', first, second)
        self.grant('B', first)
        q1 = self.enqueue(first, 'Q1')
        q2 = self.enqueue(second, 'Q2')
        self.assertEqual(self.expect(self.exhibit.post('/intake', ticket_id=q1))['status'], 'accepted')
        self.exhibit.gates.add('before_forward', 'POST', '/internal/intake')
        self.assertEqual(self.expect(self.exhibit.post('/intake', ticket_id=q2), 202)['status'], 'pending')
        self.expect(self.exhibit.screen('GET', '/internal/outcome', ticket_id=q2), 404)
        self.assertEqual(self.expect(self.exhibit.post('/withdraw', grant_id='A', operation_id='w'))['status'],
                         'confirmed')
        self.grant('C', second)
        q1_result = self.show(q1)
        self.assertEqual((q1_result['sequence'], q1_result['grant_id']), (1, 'B'))
        q2_result = self.show(q2, status=409)
        self.assertEqual(q2_result['status'], 'refused')
        self.assertNotIn('sequence', q2_result)
        self.assertEqual(self.expect(self.exhibit.get('/status', ticket_id=q2)), q2_result)
        q3 = self.enqueue(second, 'Q3')
        q3_result = self.show(q3)
        self.assertEqual((q3_result['sequence'], q3_result['grant_id']), (2, 'C'))
        self.assertEqual(self.history(), [q1_result, q3_result])
        self.assertEqual([(entry['ticket_id'], entry['grant_id']) for entry in self.report()['entries']],
                         [(q1, 'B'), (q3, 'C')])

    def test_v6_committed_withdrawal_lost_reply_restart_and_delayed_delivery(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        other = self.finalize('木椅都是邻居一道修的', interview='Y02')['quote_id']
        self.grant('A', qid)
        self.grant('D', other)
        old = self.enqueue(qid, 'held')
        self.exhibit.gates.add('before_forward', 'POST', '/internal/intake')
        self.show(old, status=202)
        self.exhibit.gates.add('drop_reply', 'POST', '/internal/withdraw')
        pending = self.expect(self.exhibit.post('/withdraw', grant_id='A', operation_id='w'), 202)
        self.assertEqual(pending, {'status': 'pending', 'grant_id': 'A', 'operation_id': 'w'})
        self.exhibit.gates.add('before_forward', 'GET', '/internal/withdrawal')
        self.assertEqual(self.expect(self.exhibit.get('/withdrawal', operation_id='w'), 202), pending)
        proof = self.expect(self.exhibit.screen('GET', '/internal/withdrawal', operation_id='w'))
        self.assertEqual(proof, {'status': 'confirmed', 'grant_id': 'A', 'operation_id': 'w'})
        self.expect(self.exhibit.screen('GET', '/internal/outcome', ticket_id=old), 404)
        self.exhibit.restart()
        self.assertEqual(self.expect(self.exhibit.get('/withdrawal', operation_id='w')), proof)
        self.assertEqual(self.expect(self.exhibit.post('/withdraw', grant_id='A', operation_id='w')), proof)
        self.grant('A', qid)
        self.assertEqual(self.expect(self.exhibit.get('/grants', quote_id=qid))['grant_ids'], [])
        self.assertEqual(self.show(old, status=409)['status'], 'refused')
        unrelated = self.show(self.enqueue(other, 'unrelated'))
        self.assertEqual((unrelated['grant_id'], unrelated['sequence']), ('D', 1))
        self.assertEqual(self.history(), [unrelated])

    def test_v6_commit_boundary_after_acceptance_before_screen_commit(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        old = self.enqueue(qid, 'before-withdraw')
        self.expect(self.exhibit.post('/intake', ticket_id=old))
        pause = self.exhibit.gates.add('before_commit', 'POST', '/internal/withdraw', Barrier())
        try:
            pending = self.expect(self.exhibit.post('/withdraw', grant_id='A', operation_id='w'), 202)
            self.assertTrue(pause.entered.wait(5))
            unavailable = self.expect(self.exhibit.screen('GET', '/internal/withdrawal', operation_id='w'), 404)
            self.assertEqual(unavailable['error'], 'unknown_screen_withdrawal')
            self.assertEqual(self.expect(self.exhibit.get('/withdrawal', operation_id='w'), 202), pending)
            no_new = self.expect(self.exhibit.post('/enqueue', quote_id=qid, operation_id='too-late'), 422)
            self.assertEqual(no_new['error'], 'no_eligible_grants')
            self.assertEqual(self.history(), [])
        finally:
            pause.release.set()
        self.assertTrue(pause.finished.wait(5))
        confirmed = self.expect(self.exhibit.get('/withdrawal', operation_id='w'))
        self.assertEqual(confirmed, {'status': 'confirmed', 'grant_id': 'A', 'operation_id': 'w'})
        self.assertEqual(self.show(old, status=409)['status'], 'refused')

    def test_v6_show_before_withdrawal_preserves_original_use(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        old = self.enqueue(qid, 'shown-first')
        self.exhibit.gates.add('drop_reply', 'POST', '/internal/show')
        self.assertEqual(self.show(old, status=202)['status'], 'pending')
        self.assertEqual(len(self.history()), 1)
        actual = self.history()[0]
        self.assertEqual((actual['sequence'], actual['grant_id']), (1, 'A'))
        self.assertEqual(self.expect(self.exhibit.post('/withdraw', grant_id='A', operation_id='w'))['status'],
                         'confirmed')
        self.exhibit.restart()
        self.assertEqual(self.expect(self.exhibit.get('/status', ticket_id=old)), actual)
        self.assertEqual(self.expect(self.exhibit.screen('POST', '/internal/show', {'ticket_id': old})), actual)
        self.assertEqual(self.show(old), actual)
        self.assertEqual(self.history(), [actual])
        entry = self.report()['entries'][0]
        self.assertEqual((entry['ticket_id'], entry['grant_id'], entry['sequence']), (old, 'A', 1))

    def test_withdrawal_operation_conflict_preserves_other_grant(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        self.grant('B', qid)
        self.expect(self.exhibit.post('/withdraw', grant_id='A', operation_id='w'))
        conflict = self.expect(self.exhibit.post('/withdraw', grant_id='B', operation_id='w'), 409)
        self.assertEqual(conflict['error'], 'operation_conflict')
        self.assertEqual(self.expect(self.exhibit.get('/grants', quote_id=qid))['grant_ids'], ['B'])
        self.assertEqual(self.show(self.enqueue(qid, 'B-remains'))['grant_id'], 'B')

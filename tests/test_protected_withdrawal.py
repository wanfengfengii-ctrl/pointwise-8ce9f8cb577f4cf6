from tests.support import ExhibitTestCase


class ProtectedWithdrawalTests(ExhibitTestCase):
    def protected_withdraw(self, grant_id, operation_id='P1', *, status=200):
        return self.expect(self.exhibit.post('/protected-withdraw', grant_id=grant_id,
                                             operation_id=operation_id), status)

    def protected_status(self, operation_id='P1', *, status=200):
        return self.expect(self.exhibit.get('/protected-withdrawal', operation_id=operation_id),
                           status)

    def ordinary_withdraw(self, grant_id, operation_id, *, status=200):
        return self.expect(self.exhibit.post('/withdraw', grant_id=grant_id,
                                             operation_id=operation_id), status)

    def test_in_transit_order_blocks_and_grant_survives(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        ticket = self.enqueue(qid, 'X')
        self.exhibit.gates.add('before_forward', 'POST', '/internal/intake')
        self.assertEqual(self.show(ticket, status=202)['status'], 'pending')
        self.expect(self.exhibit.screen('GET', '/internal/outcome', ticket_id=ticket), 404)
        refused = self.protected_withdraw('A', status=409)
        self.assertEqual(refused, {'operation_id': 'P1', 'grant_id': 'A', 'status': 'refused',
                                   'blocking_ticket_ids': [ticket]})
        self.assertEqual(self.protected_status(status=409), refused)
        self.assertEqual(self.expect(self.exhibit.get('/grants', quote_id=qid))['grant_ids'], ['A'])
        shown = self.show(ticket)
        self.assertEqual((shown['status'], shown['grant_id']), ('shown', 'A'))
        self.assertEqual(self.protected_withdraw('A', status=409), refused)
        follow_up = self.enqueue(qid, 'after-refusal')
        self.assertEqual(self.show(follow_up)['grant_id'], 'A')

    def test_shown_order_with_lost_reply_confirms(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        ticket = self.enqueue(qid, 'X')
        self.exhibit.gates.add('drop_reply', 'POST', '/internal/show')
        self.assertEqual(self.show(ticket, status=202)['status'], 'pending')
        actual, = self.history()
        self.assertEqual((actual['ticket_id'], actual['grant_id']), (ticket, 'A'))
        confirmed = self.protected_withdraw('A')
        self.assertEqual(confirmed, {'operation_id': 'P1', 'grant_id': 'A', 'status': 'confirmed'})
        self.assertEqual(self.protected_status(), confirmed)
        self.assertEqual(self.show(ticket), actual)
        self.assertEqual(self.expect(self.exhibit.get('/grants', quote_id=qid))['grant_ids'], [])
        self.assertEqual(self.expect(self.exhibit.post('/enqueue', quote_id=qid,
                                                       operation_id='too-late'), 422)['error'],
                         'no_eligible_grants')
        entries = self.report()['entries']
        self.assertEqual([(entry['ticket_id'], entry['sequence'], entry['grant_id'])
                          for entry in entries], [(ticket, actual['sequence'], 'A')])

    def test_pending_protected_gates_enqueue_and_new_ordinary_withdrawal(self):
        first = self.finalize('渡口开始通电')['quote_id']
        second = self.finalize('船班改在清晨出发', segment='p2')['quote_id']
        self.grant('A', first, second)
        self.grant('B', first)
        ticket_x = self.enqueue(second, 'X')
        self.exhibit.gates.add('before_forward', 'POST', '/internal/protected-withdraw')
        pending = self.protected_withdraw('A', status=202)
        self.assertEqual(pending, {'operation_id': 'P1', 'grant_id': 'A', 'status': 'pending'})
        ticket_y = self.enqueue(first, 'Y')
        code, held = self.exhibit.post('/enqueue', quote_id=second, operation_id='Z')
        self.assertEqual((code, held['status']), (202, 'pending'))
        self.expect(self.exhibit.get('/status', ticket_id='ticket-Z'), 404)
        code, blocked = self.exhibit.post('/withdraw', grant_id='B', operation_id='wB')
        self.assertEqual((code, blocked), (202, {'operation_id': 'wB', 'grant_id': 'B',
                                                 'status': 'pending'}))
        self.expect(self.exhibit.get('/withdrawal', operation_id='wB'), 404)
        refused = self.protected_withdraw('A', status=409)
        self.assertEqual(refused['blocking_ticket_ids'], [ticket_x])
        self.assertEqual(self.ordinary_withdraw('B', 'wB')['status'], 'confirmed')
        shown = self.show(ticket_y)
        self.assertEqual((shown['status'], shown['grant_id']), ('shown', 'A'))
        ticket_z = self.enqueue(second, 'Z')
        self.assertEqual(self.show(ticket_z)['grant_id'], 'A')

    def test_ordinary_withdrawal_landing_first_blocks_protected(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        self.grant('B', qid)
        ticket = self.enqueue(qid, 'X')
        self.exhibit.gates.add('before_forward', 'POST', '/internal/withdraw')
        self.assertEqual(self.ordinary_withdraw('B', 'wB', status=202)['status'], 'pending')
        self.exhibit.gates.add('before_forward', 'POST', '/internal/protected-withdraw')
        self.assertEqual(self.protected_withdraw('A', status=202)['status'], 'pending')
        self.assertEqual(self.ordinary_withdraw('B', 'wB')['status'], 'confirmed')
        refused = self.protected_withdraw('A', status=409)
        self.assertEqual(refused['blocking_ticket_ids'], [ticket])
        self.assertEqual(self.show(ticket)['grant_id'], 'A')

    def test_protected_adjudicated_first_stands(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        self.grant('B', qid)
        ticket = self.enqueue(qid, 'X')
        self.exhibit.gates.add('before_forward', 'POST', '/internal/withdraw')
        self.assertEqual(self.ordinary_withdraw('B', 'wB', status=202)['status'], 'pending')
        confirmed = self.protected_withdraw('A')
        self.assertEqual(confirmed['status'], 'confirmed')
        self.assertEqual(self.ordinary_withdraw('B', 'wB')['status'], 'confirmed')
        self.assertEqual(self.protected_status(), confirmed)
        self.assertEqual(self.show(ticket, status=409)['status'], 'refused')

    def test_lost_reply_and_restart_continue_by_original_number(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        self.exhibit.gates.add('drop_reply', 'POST', '/internal/protected-withdraw')
        pending = self.protected_withdraw('A', status=202)
        self.assertEqual(pending['status'], 'pending')
        self.assertEqual(self.protected_status(status=202), pending)
        self.exhibit.restart()
        self.assertEqual(self.protected_status(status=202), pending)
        confirmed = self.protected_withdraw('A')
        self.assertEqual(confirmed, {'operation_id': 'P1', 'grant_id': 'A', 'status': 'confirmed'})
        self.assertEqual(self.protected_status(), confirmed)
        self.exhibit.restart()
        self.assertEqual(self.protected_status(), confirmed)

    def test_conflicts_unknowns_and_bad_fields(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        other = self.finalize('木椅都是邻居一道修的', interview='Y02')['quote_id']
        self.grant('A', qid)
        self.grant('B', other)
        confirmed = self.protected_withdraw('A')
        self.assertEqual(confirmed['status'], 'confirmed')
        conflict = self.expect(self.exhibit.post('/protected-withdraw', grant_id='B',
                                                 operation_id='P1'), 409)
        self.assertEqual(conflict['error'], 'operation_conflict')
        self.expect(self.exhibit.post('/protected-withdraw', grant_id='B', operation_id='P2'), 409)
        self.assertEqual(self.protected_withdraw('A'), confirmed)
        self.expect(self.exhibit.post('/protected-withdraw', grant_id='ZZ', operation_id='P9'), 404)
        self.expect(self.exhibit.get('/protected-withdrawal', operation_id='P9'), 404)
        self.expect(self.exhibit.post('/protected-withdraw', grant_id='', operation_id='P8'), 400)
        self.expect(self.exhibit.post('/protected-withdraw', operation_id='P8'), 400)
        self.expect(self.exhibit.get('/protected-withdrawal'), 400)

    def test_ordinary_withdrawal_on_target_grant_conflicts(self):
        qid = self.finalize('渡口开始通电')['quote_id']
        self.grant('A', qid)
        self.ordinary_withdraw('A', 'wA')
        self.expect(self.exhibit.post('/protected-withdraw', grant_id='A', operation_id='P1'), 409)
        self.expect(self.exhibit.get('/protected-withdrawal', operation_id='P1'), 404)

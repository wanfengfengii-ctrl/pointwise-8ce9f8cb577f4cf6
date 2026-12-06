from http.client import RemoteDisconnected

from service import json_request
from tests.support import ExhibitTestCase


class DisplayTests(ExhibitTestCase):
    def test_v3_first_show_and_replay(self):
        self.assertIsNone(self.expect(self.exhibit.screen('GET', '/screen'))['appearance'])
        quote = self.finalize('渡口开始通电')
        self.grant('A', quote['quote_id'])
        ticket = self.enqueue(quote['quote_id'], 'first')
        accepted = self.expect(self.exhibit.post('/intake', ticket_id=ticket))
        self.assertEqual(accepted['status'], 'accepted')
        self.assertEqual(self.history(), [])
        outcome = self.show(ticket)
        self.assertEqual(outcome, {'status': 'shown', 'ticket_id': ticket, 'quote_id': quote['quote_id'],
                                   'text': '渡口开始通电', 'sequence': 1, 'grant_id': 'A'})
        self.assertEqual(self.show(ticket), outcome)
        self.assertEqual(self.expect(self.exhibit.get('/status', ticket_id=ticket)), outcome)
        self.assertEqual(self.expect(self.exhibit.screen('GET', '/screen'))['appearance'], outcome)
        self.assertEqual(self.history(), [outcome])

    def test_v3_enqueue_replay_after_lost_response(self):
        quote = self.finalize('渡口开始通电')
        other = self.finalize('船班改在清晨出发', segment='p2')
        self.grant('A', quote['quote_id'], other['quote_id'])
        self.exhibit.gates.add('issue_reply', 'POST', '/enqueue')
        with self.assertRaises(RemoteDisconnected):
            self.exhibit.post('/enqueue', quote_id=quote['quote_id'], operation_id='same')
        self.exhibit.restart()
        ticket = self.enqueue(quote['quote_id'], 'same')
        self.assertEqual(ticket, 'ticket-same')
        self.assertEqual(self.enqueue(quote['quote_id'], 'same'), ticket)
        clash = self.expect(self.exhibit.post('/enqueue', quote_id=other['quote_id'], operation_id='same'), 409)
        self.assertEqual(clash['error'], 'operation_conflict')
        shown = self.show(ticket)
        self.assertEqual(self.history(), [shown])
        self.assertEqual([entry['ticket_id'] for entry in self.report()['entries']], [ticket])

    def test_v3_lost_show_reply_is_recovered_by_original_number(self):
        quote = self.finalize('渡口开始通电')
        self.grant('A', quote['quote_id'])
        ticket = self.enqueue(quote['quote_id'], 'lost-show')
        self.exhibit.gates.add('drop_reply', 'POST', '/internal/show')
        pending = self.show(ticket, status=202)
        self.assertEqual(pending['status'], 'pending')
        self.assertEqual(len(self.history()), 1)
        actual = self.history()[0]
        self.exhibit.restart()
        self.assertEqual(self.expect(self.exhibit.get('/status', ticket_id=ticket)), actual)
        self.assertEqual(self.show(ticket), actual)
        self.assertEqual((actual['sequence'], actual['grant_id']), (1, 'A'))
        self.assertEqual(self.history(), [actual])

    def test_v3_unknown_ticket_does_not_create_an_order(self):
        error = self.expect(self.exhibit.get('/status', ticket_id='ticket-unknown'), 404)
        self.assertEqual(error['error'], 'unknown_ticket')
        self.expect(self.exhibit.post('/show', ticket_id='ticket-unknown'), 404)
        self.expect(self.exhibit.screen('GET', '/internal/outcome', ticket_id='ticket-unknown'), 404)
        self.assertEqual(self.history(), [])

    def test_v4_no_permission_has_no_ticket_or_show(self):
        quote = self.finalize('渡口开始通电')
        other = self.finalize('船班改在清晨出发', segment='p2')
        self.grant('A', other['quote_id'])
        allowed = self.enqueue(other['quote_id'], 'allowed')
        refused = self.expect(self.exhibit.post('/enqueue', quote_id=quote['quote_id'], operation_id='no-grant'), 422)
        self.assertEqual(refused, {'error': 'no_eligible_grants', 'quote_id': quote['quote_id']})
        self.expect(self.exhibit.get('/status', ticket_id='ticket-no-grant'), 404)
        self.expect(self.exhibit.post('/show', ticket_id='ticket-no-grant'), 404)
        self.expect(self.exhibit.screen('GET', '/internal/outcome', ticket_id='ticket-no-grant'), 404)
        self.assertEqual(self.history(), [])
        shown = self.show(allowed)
        self.assertEqual((shown['grant_id'], shown['sequence']), ('A', 1))
        self.assertEqual([entry['ticket_id'] for entry in self.report()['entries']], [allowed])

    def test_screen_rejects_unsigned_intake_and_conflicting_replay(self):
        quote = self.finalize('渡口开始通电')
        self.grant('A', quote['quote_id'])
        ticket = self.enqueue(quote['quote_id'], 'trusted')
        original = {'ticket_id': ticket, 'quote_id': quote['quote_id'], 'text': quote['text'],
                    'candidate_grant_ids': ['A']}
        response = json_request(self.exhibit.screen_url, 'POST', '/internal/intake', original)
        self.assertEqual(self.expect(response, 403)['error'], 'untrusted_display_request')
        self.expect(self.exhibit.screen('GET', '/internal/outcome', ticket_id=ticket), 404)
        self.expect(self.exhibit.post('/intake', ticket_id=ticket))
        altered = {**original, 'candidate_grant_ids': ['X']}
        conflict = self.expect(self.exhibit.screen('POST', '/internal/intake', altered), 409)
        self.assertEqual(conflict['error'], 'order_conflict')
        self.assertEqual(self.show(ticket)['grant_id'], 'A')

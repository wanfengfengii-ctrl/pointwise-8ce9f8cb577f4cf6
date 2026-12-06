"""Compare V1 withdrawal and screen outcomes over the original HTTP fixture."""
import unittest

from tests.support import ExhibitTestCase


class OrdinaryWithdrawalContext(ExhibitTestCase):
    def setUp(self):
        super().setUp()
        self.quote_id = self.finalize("渡口开始通电")["quote_id"]
        self.grant("A", self.quote_id)

    def withdraw(self, grant_id, *, status=200):
        return self.expect(self.exhibit.post("/withdraw", grant_id=grant_id,
                                             operation_id=f"ordinary-{grant_id}"), status)

    def test_unarrived_order(self):
        ticket = self.enqueue(self.quote_id, "X")
        self.exhibit.gates.add("before_forward", "POST", "/internal/intake")
        self.assertEqual(self.show(ticket, status=202)["status"], "pending")
        self.expect(self.exhibit.screen("GET", "/internal/outcome", ticket_id=ticket), 404)
        self.assertEqual(self.withdraw("A")["status"], "confirmed")
        self.assertEqual(self.show(ticket, status=409)["status"], "refused")
        self.assertEqual(self.history(), [])

    def test_shown_order_with_lost_reply(self):
        ticket = self.enqueue(self.quote_id, "X")
        self.exhibit.gates.add("drop_reply", "POST", "/internal/show")
        self.assertEqual(self.show(ticket, status=202)["status"], "pending")
        actual, = self.history()
        self.assertEqual((actual["ticket_id"], actual["grant_id"]), (ticket, "A"))
        self.assertEqual(self.withdraw("A")["status"], "confirmed")
        self.assertEqual(self.show(ticket), actual)
        entries = self.report()["entries"]
        self.assertEqual([(entry["ticket_id"], entry["sequence"], entry["grant_id"]) for entry in entries],
                         [(ticket, actual["sequence"], "A")])

    def test_prior_withdrawal_still_in_transit(self):
        self.grant("B", self.quote_id)
        ticket = self.enqueue(self.quote_id, "X")
        self.exhibit.gates.add("before_forward", "POST", "/internal/withdraw")
        self.assertEqual(self.withdraw("B", status=202)["status"], "pending")
        available = self.expect(self.exhibit.get("/grants", quote_id=self.quote_id))
        self.assertEqual(available["grant_ids"], ["A"])
        self.assertEqual(self.withdraw("A")["status"], "confirmed")
        actual = self.show(ticket)
        self.assertEqual(actual["grant_id"], "B")
        self.assertEqual(self.withdraw("B")["status"], "confirmed")
        self.assertEqual(self.show(ticket), actual)


if __name__ == "__main__":
    unittest.main(verbosity=2)

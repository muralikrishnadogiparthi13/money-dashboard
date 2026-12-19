"""Offline tests for the money maths. Run: python3 -m unittest discover -s tests"""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tracker  # noqa: E402
from render import inr, lakh  # noqa: E402


class Formatting(unittest.TestCase):
    def test_indian_grouping(self):
        self.assertEqual(inr(1234567), "₹12,34,567")
        self.assertEqual(inr(999), "₹999")
        self.assertEqual(inr(-4500, True), "-₹4,500")
        self.assertEqual(inr(4500, True), "+₹4,500")
        self.assertEqual(inr(None), "–")

    def test_short_form(self):
        self.assertEqual(lakh(2_360_000), "₹23.6L")
        self.assertEqual(lakh(32_500_000), "₹3.25Cr")


class MonthlyRules(unittest.TestCase):
    def test_sip_dates_are_after_start_and_clamped(self):
        got = list(tracker.sip_dates(31, dt.date(2027, 1, 31), dt.date(2027, 4, 30)))
        self.assertEqual(got, [dt.date(2027, 2, 28), dt.date(2027, 3, 28), dt.date(2027, 4, 28)])

    def test_cash_balance_adds_deposits_and_interest(self):
        c = {"balance_inr": 100000, "as_of": "2027-01-01", "rate_pct": 0, "monthly_add_inr": 10000, "add_day": 5}
        value, principal, daily = tracker.cash_balance(c, dt.date(2027, 3, 10))
        self.assertEqual(principal, 130000)  # deposits on 5 Jan, 5 Feb, 5 Mar
        self.assertEqual(value, 130000)
        self.assertEqual(daily, 0)
        c["rate_pct"] = 3.65
        value, _, daily = tracker.cash_balance(c, dt.date(2027, 1, 2))
        self.assertAlmostEqual(value, 100010, places=6)
        self.assertAlmostEqual(daily, 10, places=6)


class Loans(unittest.TestCase):
    loan = {"name": "Test loan", "key": "L", "outstanding_inr": 1_000_000, "as_of": "2027-01-01",
            "rate_pct": 12.0, "payment_inr": 50_000, "payment_day": 5, "interest_day": 10,
            "emi_inr": 20_000, "prepay_test_inr": 100_000}

    def test_paying_more_ends_sooner_and_costs_less(self):
        s = tracker.loan_status(self.loan, dt.date(2027, 1, 1))
        self.assertLess(s["months_left"], 24)
        self.assertGreater(s["emi_interest_left"], s["interest_left"])
        self.assertGreater(s["prepay_interest_saved"], 0)
        self.assertEqual(s["path"][-1][1], 0)

    def test_outstanding_rolls_forward(self):
        # 2 Jan to 11 Jan: pay 50,000 on the 5th, then 1% interest on the 10th.
        s = tracker.loan_status(self.loan, dt.date(2027, 1, 11))
        self.assertAlmostEqual(s["outstanding"], 950_000 * 1.01, places=6)


class Advice(unittest.TestCase):
    def rows(self):
        return [
            {"cls": "Cash", "key": "CASH", "name": "Savings", "value": 100_000, "invested": 100_000, "day_change": 0},
            {"cls": "Indian stocks", "key": "BANK.NS", "name": "Bank", "value": 300_000, "invested": 250_000, "day_change": 0},
            {"cls": "Indian stocks", "key": "LOSS.NS", "name": "Loser", "value": 8_000, "invested": 10_000, "day_change": 0},
        ]

    def test_suggestions(self):
        rows = self.rows()
        s = tracker.summarise(rows)
        plan = {"emergency_fund": {"target_inr": 300_000, "keys": ["CASH"], "monthly_inr": 10_000},
                "themes": {"Banks": ["BANK.NS"]}, "theme_limit_pct": 25,
                "tax_loss_candidates": ["LOSS.NS"],
                "deadlines": [{"due": "2027-01-20", "from": "2027-01-01", "text": "Do the thing."}],
                "open_items": ["Check nominees."]}
        items, urgent = tracker.suggestions(plan, rows, s, dt.date(2027, 1, 10))
        kinds = [i["kind"] for i in items]
        self.assertEqual(urgent, 1)
        for k in ("Deadline", "Emergency fund", "Concentration", "Tax loss", "Open plan item"):
            self.assertIn(k, kinds)
        self.assertIn("-₹2,000", next(i["text"] for i in items if i["kind"] == "Tax loss"))

    def test_summary_pnl_skips_unknown_cost(self):
        rows = self.rows() + [{"cls": "Indian stocks", "key": "X", "name": "X", "value": 50_000, "invested": None, "day_change": 0}]
        s = tracker.summarise(rows, focus_symbol="X")
        self.assertEqual(s["invested"], 360_000)
        self.assertEqual(s["pnl"], 48_000)
        self.assertAlmostEqual(s["focus_pct"], 100 * 50_000 / 458_000)


if __name__ == "__main__":
    unittest.main()

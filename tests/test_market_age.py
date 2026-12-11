import unittest
from datetime import datetime, timezone

from src.buyer.market_age import LONG_ON_MARKET_DAYS, market_age
from src.buyer.property_explanation import explain_property
from src.buyer.smart_lists import BUILTIN_SMART_LISTS, explain_rule_match, matches_rule

NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)


class MarketAgeTest(unittest.TestCase):
    def test_uses_the_portal_publication_date_first(self):
        age = market_age({"source_created_at": "2026-08-01T10:00:00Z", "_first_seen_at": "2026-12-01T00:00:00+00:00"}, NOW)
        self.assertEqual(age, {"days": 131, "basis": "listed", "long": True})

    def test_falls_back_to_when_we_first_saw_it(self):
        age = market_age({"_first_seen_at": "2026-11-01T00:00:00+00:00"}, NOW)
        self.assertEqual(age, {"days": 40, "basis": "tracked", "long": False})

    def test_threshold_and_unknown_dates(self):
        self.assertEqual(LONG_ON_MARKET_DAYS, 90)
        self.assertTrue(market_age({"source_created_at": "2026-09-12"}, NOW)["long"])
        self.assertFalse(market_age({"source_created_at": "2026-09-13"}, NOW)["long"])
        self.assertIsNone(market_age({"source_created_at": "not a date"}, NOW))
        self.assertIsNone(market_age({"source_created_at": "2027-01-01"}, NOW))
        self.assertIsNone(market_age({}, NOW))

    def test_explanation_flags_a_long_listing_without_changing_the_score(self):
        listing = {"_market_age": {"days": 131, "basis": "listed", "long": True}}
        explanation = explain_property(listing, 80, [], {}, factors={"price": 0.9})
        self.assertIn("On the market for 131 days", explanation["summary"])
        self.assertIn("long time on the market", explanation["weaknesses"])
        self.assertIn("Current score: 80/100", explanation["summary"])

    def test_long_on_market_smart_list(self):
        rule = dict(BUILTIN_SMART_LISTS)["Long on market"]
        self.assertTrue(matches_rule({"source_created_at": "2026-08-01"}, rule, now=NOW))
        self.assertFalse(matches_rule({"source_created_at": "2026-11-20"}, rule, now=NOW))
        self.assertFalse(matches_rule({}, rule, now=NOW))
        self.assertIn("on the market for 90+ days", explain_rule_match({}, rule))


if __name__ == "__main__":
    unittest.main()

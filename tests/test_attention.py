import unittest
from datetime import datetime, timedelta, timezone

from src.buyer import attention
from src.buyer.search_config import DEFAULT_HOME_SEARCH

NOW = datetime.now(timezone.utc)


def row(listing_id, hours_old=100, follow_up=None, note="", status=None, **listing):
    return {
        "source": "immoweb", "source_listing_id": listing_id, "first_seen_at": NOW - timedelta(hours=hours_old),
        "next_follow_up_date": follow_up, "note": note, "workflow_status": status,
        "listing": {"postcode": "2000", "property_type": "house", "price": 300000, "surface_area": 100,
                    "bedrooms": 3, "epc_score": "B", **listing},
    }


class FakeStore:
    def __init__(self, rows):
        self.rows = rows

    def latest_listing_brief_rows(self, user_id, transaction):
        return self.rows


class BriefCountsTest(unittest.TestCase):
    def counts(self, rows, alerts=()):
        return attention.brief_counts(FakeStore(rows), 1, "sale", DEFAULT_HOME_SEARCH, list(alerts))

    def test_new_means_first_seen_within_24_hours(self):
        counts = self.counts([row("a", hours_old=2), row("b", hours_old=30)])
        self.assertEqual((counts["active_count"], counts["new_count"]), (2, 1))

    def test_excluded_listings_are_not_counted(self):
        counts = self.counts([row("a", price=900000)])
        self.assertEqual(counts["active_count"], 0)

    def test_review_needs_no_note_and_status_none_or_new(self):
        counts = self.counts([row("a"), row("b", status="New"), row("c", note="seen"), row("d", status="Interested")])
        self.assertEqual(counts["review_count"], 2)

    def test_follow_ups_and_changed_alerts(self):
        alerts = [{"source": "immoweb", "source_listing_id": "a", "kind": "price_reduction"},
                  {"source": "immoweb", "source_listing_id": "b", "kind": "new"}]
        counts = self.counts([row("a", follow_up="2026-01-01"), row("b")], alerts)
        self.assertEqual((counts["follow_up_count"], counts["changed_count"]), (1, 1))


if __name__ == "__main__":
    unittest.main()

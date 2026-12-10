import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from src.buyer import automation
from src.buyer.property_store import PropertyStore
from src.buyer.search_config import DEFAULT_RENT_SEARCH
from tests.postgres_support import PostgresDatabaseTestCase

UTC = timezone.utc


class AutomationDueTest(unittest.TestCase):
    def test_first_run_waits_for_todays_time(self):
        # 06:00 UTC is 07:00 Brussels in winter, before the 08:00 slot.
        self.assertFalse(automation.automation_due(datetime(2026, 12, 10, 6, 0, tzinfo=UTC), None, 1, "08:00"))
        self.assertTrue(automation.automation_due(datetime(2026, 12, 10, 7, 0, tzinfo=UTC), None, 1, "08:00"))

    def test_interval_counts_local_days_from_last_run(self):
        last = datetime(2026, 12, 10, 7, 0, tzinfo=UTC)
        self.assertFalse(automation.automation_due(datetime(2026, 12, 10, 20, 0, tzinfo=UTC), last, 1, "08:00"))
        self.assertTrue(automation.automation_due(datetime(2026, 12, 11, 7, 0, tzinfo=UTC), last, 1, "08:00"))
        self.assertFalse(automation.automation_due(datetime(2026, 12, 11, 20, 0, tzinfo=UTC), last, 2, "08:00"))
        self.assertTrue(automation.automation_due(datetime(2026, 12, 12, 7, 0, tzinfo=UTC), last, 2, "08:00"))

    def test_next_run_is_the_following_slot(self):
        last = datetime(2026, 12, 10, 7, 0, tzinfo=UTC)
        self.assertEqual(automation.next_run_at(datetime(2026, 12, 10, 9, 0, tzinfo=UTC), last, 2, "08:00"),
                         datetime(2026, 12, 12, 7, 0, tzinfo=UTC))
        self.assertEqual(automation.next_run_at(datetime(2026, 12, 10, 5, 0, tzinfo=UTC), None, 1, "08:00"),
                         datetime(2026, 12, 10, 7, 0, tzinfo=UTC))

    def test_validation(self):
        self.assertEqual(automation.validate_automation({"enabled": True, "interval_days": 2, "run_at": "07:30"}), (True, 2, "07:30"))
        for body in ({"interval_days": 3, "run_at": "08:00"}, {"interval_days": 1, "run_at": "8am"}):
            with self.assertRaises(ValueError):
                automation.validate_automation(body)

    def test_message_escapes_and_caps_listings(self):
        listings = [{"address": f"<b>Street {i}</b>", "price": 900 + i, "url": f"https://x.test/{i}"} for i in range(7)]
        text = automation.telegram_message(listings, "rent")
        self.assertIn("7 new rentals", text)
        self.assertIn("&lt;b&gt;Street 0", text)
        self.assertIn("€900/month", text)
        self.assertIn("2 more", text)
        self.assertNotIn("Street 6", text)


class AutomationStoreTest(PostgresDatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.store = PropertyStore(self.runtime_dsn)
        self.alice = self.store.create_user("alice", "example-password")
        self.bob = self.store.create_user("bob", "example-password")

    def tearDown(self):
        self.store.close()

    def _run(self, user_id, listing_ids):
        config = {**DEFAULT_RENT_SEARCH, "postcodes": ["2000"]}
        search_id = self.store.save_search(user_id, "antwerp-rent", "home", config)
        run_id = self.store.start_run(search_id)
        for listing_id in listing_ids:
            self.store.save_listing(run_id, {
                "source": "immoweb", "source_listing_id": listing_id, "transaction_type": "rent",
                "url": f"https://example.test/{listing_id}", "price": 900, "postcode": "2000",
                "property_type": "apartment", "address": f"Street {listing_id}",
            })
        self.store.finish_run(run_id, "ok")
        return run_id

    def test_automation_settings_default_and_persist_per_user_and_workspace(self):
        self.assertFalse(self.store.get_automation(self.alice, "rent")["enabled"])
        self.store.save_automation(self.alice, "rent", True, 2, "07:15")
        self.assertEqual(self.store.get_automation(self.alice, "rent")["interval_days"], 2)
        self.assertFalse(self.store.get_automation(self.alice, "sale")["enabled"])
        self.assertFalse(self.store.get_automation(self.bob, "rent")["enabled"])
        self.assertEqual([item["user_id"] for item in self.store.enabled_automations()], [self.alice])

    def test_only_listings_new_to_the_user_trigger_notifications(self):
        self.store.set_telegram_chat_id(self.alice, "12345")
        first = self._run(self.alice, ["1", "2"])
        with patch.object(automation, "send_telegram", return_value=True) as sent:
            self.assertEqual(automation.notify_run_completed(self.store, self.alice, "rent", first), 2)
            self.assertEqual(sent.call_args.args[0], "12345")
            second = self._run(self.alice, ["1", "2", "3"])
            self.assertEqual(automation.notify_run_completed(self.store, self.alice, "rent", second), 1)
            self.assertEqual(sent.call_count, 2)
        self.assertEqual(len(self.store.get_alerts(self.alice)), 3)

    def test_other_users_do_not_receive_alerts_or_messages(self):
        self.store.set_telegram_chat_id(self.bob, "999999")
        run_id = self._run(self.alice, ["1"])
        bob_run = self._run(self.bob, [])
        with patch.object(automation, "send_telegram", return_value=True) as sent:
            automation.notify_run_completed(self.store, self.alice, "rent", run_id)
            self.assertEqual(automation.notify_run_completed(self.store, self.bob, "rent", bob_run), 0)
            sent.assert_not_called()
        self.assertEqual(self.store.get_alerts(self.bob), [])

    def test_scheduler_queues_due_automations_once(self):
        self.store.save_automation(self.alice, "rent", True, 1, "08:00")
        queued = []
        scheduler = automation.AutomationScheduler(lambda: PropertyStore(self.runtime_dsn), lambda u, t: queued.append((u, t)))
        now = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
        scheduler.run_due(now)
        scheduler.run_due(now)
        self.assertEqual(queued, [(self.alice, "rent")])

    def test_scheduler_retries_when_already_queued(self):
        self.store.save_automation(self.alice, "rent", True, 1, "08:00")
        attempts = []

        def busy(user_id, transaction):
            attempts.append(1)
            raise ValueError("already queued")

        scheduler = automation.AutomationScheduler(lambda: PropertyStore(self.runtime_dsn), busy)
        now = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
        scheduler.run_due(now)
        scheduler.run_due(now)
        self.assertEqual(len(attempts), 2)
        self.assertIsNone(self.store.get_automation(self.alice, "rent")["last_run_at"])


if __name__ == "__main__":
    unittest.main()

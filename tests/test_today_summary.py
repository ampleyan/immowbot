import unittest

from src.buyer.api import _last_run_summary
from src.buyer.property_store import PropertyStore
from src.buyer.search_config import DEFAULT_HOME_SEARCH
from tests.postgres_support import PostgresDatabaseTestCase


class LastRunSummaryTest(PostgresDatabaseTestCase):
    """/api/today returned 500 once a finished run existed: the run time was already text."""

    def setUp(self):
        super().setUp()
        self.store = PropertyStore(self.runtime_dsn)
        self.user_id = self.store.create_user("alice", "example-password")
        self.search_id = self.store.save_search(self.user_id, "home", "home", DEFAULT_HOME_SEARCH)

    def tearDown(self):
        self.store.close()

    def test_finished_run_is_summarised_with_an_iso_time(self):
        run_id = self.store.start_run(self.search_id)
        self.store.finish_run(run_id, "ok")
        summary = _last_run_summary(self.store, self.user_id, "sale", self.search_id, DEFAULT_HOME_SEARCH)
        self.assertEqual(summary["status"], "ok")
        self.assertRegex(summary["finished_at"], r"^\d{4}-\d{2}-\d{2}T")
        self.assertEqual(summary["new_matches"], 0)

    def test_no_run_yet(self):
        self.assertIsNone(_last_run_summary(self.store, self.user_id, "sale", self.search_id, DEFAULT_HOME_SEARCH))


if __name__ == "__main__":
    unittest.main()

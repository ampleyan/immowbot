import threading
import unittest
from unittest.mock import patch

from src.buyer.collector import _LockedStore, _RunTally, parallel_portal_count, run_collection
from src.buyer.property_store import PropertyStore
from src.buyer.search_config import DEFAULT_HOME_SEARCH
from tests.postgres_support import PostgresDatabaseTestCase
from tests.test_collector import _make_raw


class StreamingScraper:
    """Streams listings the way real scrapers do, and proves portals really overlap."""

    def __init__(self, results_by_portal, overlap=None, failing=()):
        self.results = results_by_portal
        self.overlap = overlap
        self.failing = set(failing)
        self.threads = {}

    def scrape_website(self, website, on_listing=None, on_checked=None, **kwargs):
        self.threads[website] = threading.current_thread().name
        if self.overlap:
            self.overlap.wait(timeout=5)
        if website in self.failing:
            raise RuntimeError("portal exploded")
        for raw in self.results.get(website, []):
            on_listing(raw)
            on_checked()
        return []


class ParallelCountTest(unittest.TestCase):
    def test_argument_beats_environment_beats_default(self):
        with patch.dict("os.environ", {"IMMOWBOT_PARALLEL_PORTALS": "3"}):
            self.assertEqual(parallel_portal_count(), 3)
            self.assertEqual(parallel_portal_count(1), 1)
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(parallel_portal_count(), 2)

    def test_nonsense_falls_back_and_zero_means_one(self):
        with patch.dict("os.environ", {"IMMOWBOT_PARALLEL_PORTALS": "many"}):
            self.assertEqual(parallel_portal_count(), 2)
        self.assertEqual(parallel_portal_count(0), 1)


class SharedStateTest(unittest.TestCase):
    def test_tally_adds_up_across_threads(self):
        tally = _RunTally()
        threads = [threading.Thread(target=lambda: [tally.add(checked=1, saved=1) for _ in range(500)]) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(tally.totals(), {"checked": 3000, "saved": 3000, "failed": 0})

    def test_store_calls_never_overlap(self):
        class Store:
            active = 0
            worst = 0
            name = "plain attribute"

            def work(self):
                Store.active += 1
                Store.worst = max(Store.worst, Store.active)
                threading.Event().wait(0.002)
                Store.active -= 1

        locked = _LockedStore(Store())
        threads = [threading.Thread(target=lambda: [locked.work() for _ in range(10)]) for _ in range(5)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(Store.worst, 1)
        self.assertEqual(locked.name, "plain attribute")


class ParallelCollectionTest(PostgresDatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.store = PropertyStore(self.runtime_dsn)
        user_id = self.store.create_user("parallel-test", "example-password")
        self.search_id = self.store.save_search(
            user_id, "home", "home", {**DEFAULT_HOME_SEARCH, "portals": ["immoweb", "zimmo", "realo"], "translate_to_english": False}
        )

    def tearDown(self):
        self.store.close()

    def sources(self, run_id):
        runs = self.store.get_runs_with_sources(self.search_id)
        return next(run["sources"] for run in runs if run["id"] == run_id)

    def results(self):
        return {
            "immoweb": [_make_raw("immoweb", str(i)) for i in range(11)],
            "zimmo": [_make_raw("zimmo", str(i)) for i in range(7)],
            "realo": [_make_raw("realo", str(i)) for i in range(5)],
        }

    def test_portals_overlap_and_every_listing_is_saved_once(self):
        scraper = StreamingScraper(self.results(), overlap=threading.Barrier(3))
        progress = []
        run_id = run_collection(self.store, self.search_id, scraper, on_progress=progress.append, parallel_portals=3)
        self.assertEqual(self.store.get_run(run_id)["status"], "ok")
        self.assertEqual(len(self.store.latest_listings("sale")), 23)
        self.assertEqual(len(set(scraper.threads.values())), 3)
        last = [p for p in progress if "saved" in p][-1]
        self.assertEqual((last["checked"], last["saved"], last["failed"]), (23, 23, 0))
        self.assertEqual({s["source"]: s["count"] for s in self.sources(run_id)}, {"immoweb": 11, "zimmo": 7, "realo": 5})

    def test_one_portal_failing_does_not_stop_the_others(self):
        scraper = StreamingScraper(self.results(), failing={"zimmo"})
        run_id = run_collection(self.store, self.search_id, scraper, parallel_portals=3)
        self.assertEqual(self.store.get_run(run_id)["status"], "partial")
        self.assertEqual(len(self.store.latest_listings("sale")), 16)
        statuses = {s["source"]: s["status"] for s in self.sources(run_id)}
        self.assertEqual(statuses, {"immoweb": "ok", "zimmo": "error", "realo": "ok"})

    def test_a_portal_that_saves_nothing_makes_the_run_partial_in_parallel(self):
        scraper = StreamingScraper({**self.results(), "realo": []})
        run_id = run_collection(self.store, self.search_id, scraper, parallel_portals=2)
        self.assertEqual(self.store.get_run(run_id)["status"], "partial")
        self.assertEqual({s["source"]: s["status"] for s in self.sources(run_id)}["realo"], "empty")

    def test_cancelling_before_a_portal_starts_cancels_the_run(self):
        scraper = StreamingScraper(self.results())
        run_id = run_collection(self.store, self.search_id, scraper, should_cancel=lambda: True, parallel_portals=3)
        self.assertEqual(self.store.get_run(run_id)["status"], "cancelled")
        self.assertEqual(scraper.threads, {})

    def test_one_worker_scrapes_portals_in_order_on_the_calling_thread(self):
        scraper = StreamingScraper(self.results())
        run_collection(self.store, self.search_id, scraper, parallel_portals=1)
        self.assertEqual(set(scraper.threads.values()), {threading.current_thread().name})

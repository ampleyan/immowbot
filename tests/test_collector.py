import unittest
from unittest.mock import patch

from src.buyer.collector import run_collection, run_selected_collection
from src.buyer.property_store import PropertyStore
from src.buyer.search_config import DEFAULT_HOME_SEARCH, DEFAULT_RENT_SEARCH, RENT_SEARCH_NAME
from tests.postgres_support import PostgresDatabaseTestCase


def _make_raw(portal, listing_id, price=300000, epc="B"):
    return {
        "id": listing_id,
        "url": f"https://{portal}.be/listing/{listing_id}",
        "source_website": portal,
        "price": price,
        "postcode": "2000",
        "property_type": "apartment",
        "surface_area": 90,
        "bedrooms": 2,
        "epc_score": epc,
    }


class FakeScraper:
    def __init__(self, results_by_portal):
        self.results = results_by_portal

    def scrape_website(self, website, **kwargs):
        return self.results.get(website, [])


class CollectorTest(PostgresDatabaseTestCase):
    user_id = 1

    def setUp(self):
        super().setUp()
        self.store = PropertyStore(self.runtime_dsn)
        self.user_id = self.store.create_user("collector-test", "example-password")
        self.search_id = self.store.save_search(
            self.user_id,
            "home",
            "home",
            {**DEFAULT_HOME_SEARCH, "portals": ["immoweb", "immoscoop", "zimmo"]},
        )

    def tearDown(self):
        self.store.close()

    def test_successful_collection_saves_listings_and_marks_run_ok(self):
        scraper = FakeScraper({
            "immoweb": [_make_raw("immoweb", "101"), _make_raw("immoweb", "102")],
            "immoscoop": [_make_raw("immoscoop", "201")],
            "zimmo": [_make_raw("zimmo", "301")],
        })
        run_id = run_collection(self.store, self.search_id, scraper)
        run = self.store.get_run(run_id)
        listings = self.store.latest_listings("sale")
        self.assertEqual(run["status"], "ok")
        self.assertEqual(len(listings), 4)

    def test_portal_that_saves_nothing_makes_the_run_partial(self):
        scraper = FakeScraper({
            "immoweb": [_make_raw("immoweb", "101")],
            "immoscoop": [],
            "zimmo": [_make_raw("zimmo", "301")],
        })
        run_id = run_collection(self.store, self.search_id, scraper)
        self.assertEqual(self.store.get_run(run_id)["status"], "partial")
        sources = {s["source"]: s for s in self.store.get_runs_with_sources(self.search_id)[0]["sources"]}
        self.assertEqual(sources["immoscoop"]["status"], "empty")
        self.assertEqual(sources["immoscoop"]["count"], 0)
        self.assertEqual(sources["immoweb"]["status"], "ok")
        self.assertEqual(len(self.store.latest_listings("sale")), 2)

    def test_rental_collection_stores_all_sources_separately_and_ignores_sale_links(self):
        from src.buyer.listing_reader import read_listing_results

        search_id = self.store.save_search(self.user_id, RENT_SEARCH_NAME, "home", DEFAULT_RENT_SEARCH)
        urls = {
            "immoweb": "https://immoweb.be/en/classified/apartment/for-rent/antwerp/2000/1",
            "immoscoop": "https://immoscoop.be/en/for-rent/2000-antwerp/1",
            "zimmo": "https://zimmo.be/nl/antwerpen-2000/te-huur/appartement/ABC12/",
            "realo": "https://realo.be/nl/example-2000-antwerp/148085?l=12345",
            "immovlan": "https://immovlan.be/en/detail/apartment/for-rent/2000/antwerp/ABC12",
        }
        results = {
            portal: [{**_make_raw(portal, "rental", price=1250, epc=None), "url": url}]
            for portal, url in urls.items()
        }
        results["immoweb"].append({
            **_make_raw("immoweb", "sale"),
            "url": "https://immoweb.be/en/classified/apartment/for-sale/antwerp/2000/2",
        })
        run_collection(self.store, search_id, FakeScraper(results))

        self.assertEqual(self.store.latest_listings("sale"), [])
        rentals = read_listing_results(self.store, self.user_id, search_id, transaction_type="rent")
        self.assertEqual({listing["source"] for listing in rentals}, set(urls))
        self.assertTrue(all(not listing["_exclusions"] and not listing["_purchase_estimate"] for listing in rentals))

    def test_rental_filters_apply_to_listings_from_portals(self):
        search_id = self.store.save_search(
            self.user_id, RENT_SEARCH_NAME, "home",
            {**DEFAULT_RENT_SEARCH, "portals": ["immoweb"], "property_types": ["studio"],
             "min_price": 800, "max_price": 1200, "max_surface_area": 60,
             "min_bedrooms": 1, "epc_labels": ["B"]},
        )
        def studio(listing_id, **overrides):
            return {
                **_make_raw("immoweb", listing_id, price=1000),
                "url": f"https://immoweb.be/en/classified/studio/for-rent/antwerp/2000/{listing_id}",
                "property_type": "studio", "surface_area": 55, "bedrooms": 1,
                **overrides,
            }

        matches = [studio("match"), studio("cheap", price=750), studio("large", surface_area=65),
                   studio("house", property_type="house"), studio("no-epc", epc_score=None),
                   studio("no-bedrooms", bedrooms=None)]
        run_id = run_collection(self.store, search_id, FakeScraper({"immoweb": matches}))
        self.assertEqual([item["source_listing_id"] for item in self.store.listings_for_run(run_id)], ["match"])

    def test_one_portal_failure_does_not_stop_others(self):
        class PartialScraper:
            def scrape_website(self, website, **kwargs):
                if website == "immoscoop":
                    raise RuntimeError("network error")
                return [_make_raw(website, "999", price=300000 if website == "immoweb" else 310000)]

        run_id = run_collection(self.store, self.search_id, PartialScraper())
        run = self.store.get_run(run_id)
        listings = self.store.latest_listings("sale")
        self.assertEqual(run["status"], "partial")
        self.assertEqual(len(listings), 2)

    def test_listings_with_missing_required_fields_are_skipped(self):
        bad = {"id": "bad", "url": "https://immoweb.be/bad", "source_website": "immoweb"}
        scraper = FakeScraper({"immoweb": [bad], "immoscoop": [], "zimmo": []})
        run_collection(self.store, self.search_id, scraper)
        self.assertEqual(len(self.store.latest_listings("sale")), 0)

    def test_duplicate_listing_across_runs_creates_one_version(self):
        raw = _make_raw("immoweb", "555")
        scraper = FakeScraper({"immoweb": [raw], "immoscoop": [], "zimmo": []})
        run_collection(self.store, self.search_id, scraper)
        run_collection(self.store, self.search_id, scraper)
        self.assertEqual(self.store.version_count("immoweb", "555"), 1)

    def test_duplicate_listing_in_one_delta_run_is_saved_once(self):
        delta_search_id = self.store.save_search(
            self.user_id,
            "delta-home",
            "home",
            {**DEFAULT_HOME_SEARCH, "portals": ["immoweb"], "scrape_mode": "delta"},
        )
        raw = _make_raw("immoweb", "same-listing")
        scraper = FakeScraper({"immoweb": [raw, dict(raw)], "immoscoop": [], "zimmo": []})

        with patch.object(self.store, "save_listing", wraps=self.store.save_listing) as save_listing:
            run_collection(self.store, delta_search_id, scraper)

        self.assertEqual(save_listing.call_count, 1)
        self.assertEqual(self.store.version_count("immoweb", "same-listing"), 1)

    @patch("src.buyer.collector._translator.translate_property_description")
    def test_collection_stores_refreshed_english_description(self, translate):
        translate.return_value = {"translated": "English description"}
        raw = {**_make_raw("immoweb", "translation"), "description": "Fresh property description", "description_english": "Fresh property description"}
        run_collection(self.store, self.search_id, FakeScraper({"immoweb": [raw], "immoscoop": [], "zimmo": []}))
        saved = self.store.latest_listings("sale")[0]
        self.assertEqual(saved["description_english"], "English description")
        translate.assert_called_once_with("Fresh property description", target_language="en")

    def test_delta_mode_rechecks_known_urls_for_changes(self):
        raw = _make_raw("immoweb", "seen")
        run_collection(self.store, self.search_id, FakeScraper({"immoweb": [raw], "immoscoop": [], "zimmo": []}))
        delta_search_id = self.store.save_search(
            self.user_id,
            "home",
            "home",
            {**DEFAULT_HOME_SEARCH, "portals": ["immoweb"], "scrape_mode": "delta"},
        )

        class Scraper:
            def __init__(self):
                self.existing_properties = set()

        class Manager(FakeScraper):
            def __init__(self):
                super().__init__({"immoweb": [], "immoscoop": [], "zimmo": []})
                self.scraper = Scraper()

            def get_scraper(self, website):
                return self.scraper

        manager = Manager()
        run_collection(self.store, delta_search_id, manager)
        self.assertEqual(manager.scraper.existing_properties, set())

    def test_first_rental_is_readable_while_portal_is_still_scraping(self):
        from src.buyer.listing_reader import read_listing_results

        search_id = self.store.save_search(
            self.user_id, RENT_SEARCH_NAME, "home",
            {**DEFAULT_RENT_SEARCH, "portals": ["immoweb"]},
        )
        store = self.store
        user_id = self.user_id
        runtime_dsn = self.runtime_dsn
        observed = []

        class StreamingScraper:
            def scrape_website(self, website, on_listing, on_checked, **kwargs):
                on_listing({
                    **_make_raw(website, "first", price=1200),
                    "url": "https://immoweb.be/en/classified/apartment/for-rent/antwerp/2000/1",
                })
                on_checked()
                reader = PropertyStore(runtime_dsn)
                try:
                    observed.extend(read_listing_results(reader, user_id, search_id, transaction_type="rent"))
                finally:
                    reader.close()
                return []

        run_collection(store, search_id, StreamingScraper())
        self.assertEqual([listing["source_listing_id"] for listing in observed], ["first"])
        self.assertIsNotNone(observed[0]["_score"])

    def test_collection_persists_listings_after_each_batch_of_five_checks(self):
        class StreamingScraper:
            def scrape_website(self, website, on_listing, on_checked, **kwargs):
                listings = [_make_raw("immoweb", str(index)) for index in range(1, 8)]
                for listing in listings:
                    on_listing(listing)
                    on_checked()
                return listings

        search_id = self.store.save_search(
            self.user_id, "streaming-home", "home", {**DEFAULT_HOME_SEARCH, "portals": ["immoweb"]}
        )
        progress = []

        run_collection(self.store, search_id, StreamingScraper(), on_progress=progress.append)

        self.assertEqual([item["checked"] for item in progress], [0, 5, 7])
        self.assertEqual(progress[0]["portal"], "immoweb")
        self.assertEqual([item["saved"] for item in progress], [0, 5, 7])
        self.assertEqual(len(self.store.latest_listings("sale")), 7)

    def test_collection_cancellation_keeps_the_completed_batch(self):
        class StreamingScraper:
            def scrape_website(self, website, on_listing, on_checked, should_cancel, **kwargs):
                listings = [_make_raw("immoweb", str(index)) for index in range(1, 8)]
                for listing in listings:
                    if should_cancel():
                        break
                    on_listing(listing)
                    on_checked()
                return listings

        search_id = self.store.save_search(
            self.user_id, "cancelled-home", "home", {**DEFAULT_HOME_SEARCH, "portals": ["immoweb"]}
        )
        cancelled = False

        def should_cancel():
            return cancelled

        def on_progress(progress):
            nonlocal cancelled
            if progress["saved"] == 5:
                cancelled = True

        run_id = run_collection(
            self.store,
            search_id,
            StreamingScraper(),
            on_progress=on_progress,
            should_cancel=should_cancel,
        )

        self.assertEqual(self.store.get_run(run_id)["status"], "cancelled")
        self.assertEqual(len(self.store.latest_listings("sale")), 5)

    def test_selected_collection_only_rescrapes_requested_listings(self):
        class SelectedScraper:
            def scrape_selected_listings(self, selections, on_listing, on_checked, should_cancel):
                for selection in selections:
                    raw = _make_raw(selection["source"], selection["source_listing_id"])
                    raw["url"] = selection["url"]
                    on_listing(raw)
                    on_checked()

        selections = [
            {"source": "immoweb", "source_listing_id": "101", "url": "https://immoweb.be/listing/101"},
            {"source": "immoweb", "source_listing_id": "102", "url": "https://immoweb.be/listing/102"},
        ]
        run_id = run_selected_collection(self.store, self.search_id, SelectedScraper(), selections)

        self.assertEqual(self.store.get_run(run_id)["status"], "ok")
        saved = self.store.latest_listings("sale")
        self.assertEqual({listing["source_listing_id"] for listing in saved}, {"101", "102"})


    def test_selected_rescrape_updates_the_listing_and_adds_new_photos(self):
        first = {**_make_raw("immoweb", "101"), "images": ["https://img.test/1.jpg"], "construction_year": 1998}
        run_collection(self.store, self.search_id, FakeScraper({"immoweb": [first]}))

        class SelectedScraper:
            def scrape_selected_listings(self, selections, on_listing, on_checked, should_cancel):
                raw = {**_make_raw("immoweb", "101", price=279000), "url": selections[0]["url"],
                       "images": ["https://img.test/1.jpg", {"url": "https://img.test/2.jpg"}], "construction_year": None}
                on_listing(raw)
                on_checked()

        run_selected_collection(self.store, self.search_id, SelectedScraper(),
                                [{"source": "immoweb", "source_listing_id": "101", "url": "https://immoweb.be/listing/101"}])

        saved = self.store.latest_listings("sale")[0]
        self.assertEqual(saved["price"], 279000)
        self.assertEqual(saved["images"], ["https://img.test/1.jpg", "https://img.test/2.jpg"])
        self.assertEqual(saved["construction_year"], 1998)


if __name__ == "__main__":
    unittest.main()

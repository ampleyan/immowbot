import threading
import time
import unittest
from unittest.mock import patch

from fastapi import HTTPException, Request

from src.buyer import api
from src.buyer.collection_runner import CollectionQueue
from src.buyer.property_store import PropertyStore
from src.buyer.search_config import DEFAULT_HOME_SEARCH
from tests.postgres_support import PostgresDatabaseTestCase


class UserResultsTest(PostgresDatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.store = PropertyStore(self.runtime_dsn)
        self.addCleanup(self.store.close)
        self.alice = self.store.create_user("alice", "login-password")
        self.bob = self.store.create_user("bob", "login-password")
        self.alice_search = self.store.save_search(self.alice, "antwerp-home", "home", DEFAULT_HOME_SEARCH)
        self.bob_search = self.store.save_search(self.bob, "antwerp-home", "home", DEFAULT_HOME_SEARCH)
        patched_store = patch.object(api, "get_store", side_effect=lambda: PropertyStore(self.runtime_dsn))
        patched_store.start()
        self.addCleanup(patched_store.stop)
        patched_state = patch.dict(api._state, {"search_ids": {}})
        patched_state.start()
        self.addCleanup(patched_state.stop)
        self.alice_request = self.request_for("alice")
        self.bob_request = self.request_for("bob")

    @staticmethod
    def request_for(username):
        cookie = f"{api.AUTH_COOKIE}={api._session_token(username)}".encode()
        return Request({"type": "http", "headers": [(b"cookie", cookie)]})

    def save_listing(self, run_id):
        return self.store.save_listing(run_id, {
            "source": "immoweb", "source_listing_id": "only-one",
            "url": "https://example.test/only-one", "transaction_type": "sale",
            "postcode": "2000", "property_type": "apartment", "price": 285000,
            "surface_area": 90, "bedrooms": 2, "epc_score": "B",
        })

    def test_isolates_results_settings_history_and_hiding(self):
        alice_run = self.store.start_run(self.alice_search)
        alice_listing = self.save_listing(alice_run)
        key = ("immoweb", "only-one")
        alice = self.alice_request
        bob = self.bob_request
        api.save_note(alice, *key, {"note": "Alice's private note"})
        alice_list = self.store.create_list(self.alice, "Alice's shortlist")
        self.store.add_to_list(self.alice, alice_list, *key)
        self.assertEqual(api.get_listings(bob), [])
        self.assertEqual(api.get_listings(bob, "rent"), [])
        self.assertEqual(api.get_run_listings(bob, alice_run), [])
        with self.assertRaises(HTTPException) as denied:
            api.get_listing_changes(bob, *key)
        self.assertEqual(denied.exception.status_code, 404)
        with self.assertRaises(HTTPException):
            api.save_note(bob, *key, {"note": "Overwrite"})

        api.update_config(alice, {"max_price": 1234}, "rent")
        self.assertNotEqual(api.get_config(bob, "rent")["max_price"], 1234)
        self.assertNotEqual(api.get_config(alice)["max_price"], 1234)

        bob_run = self.store.start_run(self.bob_search)
        self.assertEqual(self.save_listing(bob_run), alice_listing)
        self.assertEqual(len(api.get_run_listings(bob, bob_run)), 1)
        self.assertEqual(api.get_note(bob, *key)["note"], "")
        api.delete_listing(alice, *key)
        self.assertEqual(api.get_listings(alice), [])
        self.assertEqual(len(api.get_listings(bob)), 1)
        self.assertEqual(api.get_note(alice, *key)["note"], "Alice's private note")
        self.assertEqual(len(api.get_list_items(alice, alice_list)), 1)

    def test_only_admin_can_create_accounts_and_new_user_starts_empty(self):
        self.store.create_user("test-admin", "login-password", is_admin=True)
        admin = self.request_for("test-admin")
        credentials = {"username": "new-user", "password": "initial-password"}
        with self.assertRaises(HTTPException) as denied:
            api.create_user(self.alice_request, credentials)
        self.assertEqual(denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as invalid:
            api.create_user(admin, {**credentials, "password": "short"})
        self.assertEqual(invalid.exception.status_code, 400)
        user = api.create_user(admin, credentials)
        self.assertFalse(user["is_admin"])
        self.assertEqual(self.store.authenticate_user(**credentials)["id"], user["id"])
        with self.assertRaises(HTTPException) as duplicate:
            api.create_user(admin, credentials)
        self.assertEqual(duplicate.exception.status_code, 409)
        self.assertNotIn("password_hash", api.list_users(admin)[-1])
        new_user = self.request_for(credentials["username"])
        self.assertEqual(api.get_listings(new_user), [])
        self.assertEqual(api.get_listings(new_user, "rent"), [])


class SearchQueueTest(unittest.TestCase):
    def test_runs_one_search_at_a_time_and_keeps_cancellation_private(self):
        searches = CollectionQueue()
        release_first = threading.Event()
        first_started = threading.Event()
        second_started = threading.Event()
        started = []

        def start(job, dsn, search_id, selections, transaction):
            def work():
                started.append(job["user_id"])
                if job["user_id"] == 10:
                    first_started.set()
                    release_first.wait(2)
                else:
                    second_started.set()
                job["progress"] = {"status": "ok", "saved": 1}

            thread = threading.Thread(target=work, daemon=True)
            thread.start()
            return thread

        with patch("src.buyer.collection_runner.start_collection_worker", side_effect=start):
            try:
                searches.submit(10, "example", 1, "rent")
                self.assertTrue(first_started.wait(2))
                searches.submit(20, "example", 2, "sale")
                searches.submit(30, "example", 3, "rent")
                self.assertTrue(searches.snapshot(10, "rent")["alive"])
                self.assertEqual(searches.snapshot(20, "sale")["queue_position"], 1)
                self.assertEqual(searches.snapshot(30, "rent")["queue_position"], 2)
                with self.assertRaises(ValueError):
                    searches.submit(10, "example", 1, "rent")
                searches.submit(10, "example", 4, "sale")
                self.assertEqual(searches.snapshot(10, "sale")["queue_position"], 3)
                self.assertTrue(searches.cancel(10, "sale"))
                self.assertTrue(searches.snapshot(10, "rent")["alive"])
                self.assertIsNone(searches.snapshot(40, "rent"))
                self.assertFalse(searches.cancel(40, "rent"))
                self.assertTrue(searches.cancel(30, "rent"))
                self.assertEqual(searches.snapshot(30, "rent")["status"], "cancelled")
                self.assertFalse(second_started.is_set())
            finally:
                release_first.set()
            self.assertTrue(second_started.wait(2))
            deadline = time.monotonic() + 2
            while searches.busy() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertFalse(searches.busy())
            self.assertEqual(started, [10, 20])
            self.assertEqual(searches.snapshot(10, "rent")["transaction"], "rent")
            self.assertEqual(searches.snapshot(20, "sale")["transaction"], "sale")

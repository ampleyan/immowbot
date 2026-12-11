import os
import threading
from concurrent.futures import ThreadPoolExecutor

from src.buyer.property_store import PropertyStore
from src.buyer.listing_filter import passes_hard_filters
from src.antwerp import is_antwerp_postcode
from src.buyer.search_config import RENT_SEARCH_NAME
from urllib.parse import parse_qs, urlsplit
from src.translator import ASSISTANT_RESPONSE_PATTERNS, PropertyTranslator

_translator = PropertyTranslator()

_CANONICAL_FIELDS = frozenset((
    "source", "source_listing_id", "url", "transaction_type",
    "price", "postcode", "property_type", "surface_area", "bedrooms", "epc_score",
))


def _is_rental_url(source, url):
    parts = urlsplit(url)
    if source == "realo":
        return parse_qs(parts.query).get("l", [""])[0].isdigit()
    segments = parts.path.lower().split("/")
    return any(segment in {"for-rent", "te-huur", "a-louer", "à-louer"} for segment in segments)


EMPTY_SOURCE_STATUS = "empty"
EMPTY_SOURCE_MESSAGE = "Finished without saving any listing. The portal may have changed or blocked the scraper."


def _to_canonical(raw, source, transaction_type="sale"):
    listing_id = str(raw.get("id") or "")
    if not listing_id:
        listing_id = raw.get("url", "")
    extra = {k: v for k, v in raw.items() if k not in _CANONICAL_FIELDS and k != "source_website"}
    return {
        "source": source,
        "source_listing_id": listing_id,
        "url": raw.get("url", ""),
        "transaction_type": transaction_type,
        "price": raw.get("price"),
        "postcode": str(raw.get("postcode") or ""),
        "property_type": str(raw.get("property_type") or "").lower(),
        "surface_area": raw.get("surface_area"),
        "bedrooms": raw.get("bedrooms"),
        "epc_score": raw.get("epc_score"),
        **extra,
    }


DUTCH_MARKERS = (
    "slaapkamer", "woonkamer", "badkamer", "verdieping", "instapklaar",
    "gelegen", "beschikt", "woning", "keuken", "bewonen", "tuin",
    "appartement", "slaapkamers", "om zelf te", "te koop",
)

def _needs_translation(listing):
    description = listing.get("description")
    if not description:
        return False
    lang = listing.get("description_language") or ""
    if lang == "en":
        return False
    english = listing.get("description_english") or ""
    if not english or english == description:
        return True
    en_lower = english.lower()
    if any(p in en_lower for p in (
        "here's the translation", "here is the translation", "translation:"
    )):
        return True
    if any(p in en_lower for p in ASSISTANT_RESPONSE_PATTERNS):
        return True
    if any(p in en_lower for p in DUTCH_MARKERS):
        return True
    return False


def translate_listing(store, source, source_listing_id):
    listing = store.get_listing(source, source_listing_id)
    if not listing or not _needs_translation(listing):
        return False
    result = _translator.translate_property_description(listing["description"], target_language="en")
    english = result.get("translated") or ""
    if not english:
        return False
    store.update_translation(source, source_listing_id, english, result.get("detected_language"))
    return True


def _translate_scraped(store, scraped, on_progress=None):
    for i, (source, source_listing_id) in enumerate(scraped):
        if on_progress:
            on_progress(i, len(scraped), source_listing_id)
        translate_listing(store, source, source_listing_id)
    if on_progress:
        on_progress(len(scraped), len(scraped), "")


DEFAULT_PARALLEL_PORTALS = 2


def parallel_portal_count(requested=None):
    """How many portals scrape at once: the argument, else IMMOWBOT_PARALLEL_PORTALS, else 2."""
    value = requested if requested is not None else os.getenv("IMMOWBOT_PARALLEL_PORTALS")
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return DEFAULT_PARALLEL_PORTALS


class _LockedStore:
    """Portals share one database connection, so each store call (and the transaction inside
    it) runs on its own, never interleaved with another portal's."""

    def __init__(self, store):
        self._store = store
        self._lock = threading.RLock()

    def __getattr__(self, name):
        attribute = getattr(self._store, name)
        if not callable(attribute):
            return attribute

        def locked(*args, **kwargs):
            with self._lock:
                return attribute(*args, **kwargs)
        return locked


class _RunTally:
    """Run-wide totals that every portal adds to."""

    def __init__(self):
        self._lock = threading.Lock()
        self.checked = self.saved = self.failed = 0
        self.scraped = []

    def add(self, checked=0, saved=0, failed=0, scraped=None):
        with self._lock:
            self.checked += checked
            self.saved += saved
            self.failed += failed
            if scraped:
                self.scraped.append(scraped)

    def totals(self):
        with self._lock:
            return {"checked": self.checked, "saved": self.saved, "failed": self.failed}


def run_collection(store, search_id, scraper_manager, on_progress=None, should_cancel=None, batch_size=5, on_translate_progress=None, parallel_portals=None):
    store = _LockedStore(store)
    search = store.get_search(search_id)
    config = search["config"]
    transaction = "rent" if search.get("name") == RENT_SEARCH_NAME else "sale"
    run_id = store.start_run(search_id)

    portals = config.get("portals", [])
    max_pages = config.get("max_pages", 5)
    postal_codes = config.get("postcodes", [])
    max_price = config.get("max_price")
    min_surface = config.get("min_surface_area")
    if transaction == "rent":
        min_surface = min_surface or None
    epc_labels = config.get("epc_labels")
    scrape_mode = config.get("scrape_mode", "all")
    if scrape_mode == "delta":
        max_pages = 5

    batch_size = max(1, int(batch_size))
    tally = _RunTally()

    def report(portal_index, portal, **extra):
        if on_progress:
            on_progress({"phase": "scraping", "portal": portal, "portal_index": portal_index,
                         "portal_total": len(portals), **tally.totals(), **extra})

    def collect_portal(portal_index, portal):
        """Scrape one portal and save what it finds. Returns "ok", "empty", "error" or
        "cancelled". Everything it counts is its own except the shared tally."""
        if should_cancel and should_cancel():
            return "cancelled"

        pending = []
        seen_listing_ids = set()
        saved_for_portal = 0
        streamed = False
        current = {"address": "", "id": ""}
        checked_here = 0

        def flush():
            nonlocal pending, saved_for_portal
            batch, pending = pending, []
            for raw in batch:
                try:
                    if transaction == "rent" and not _is_rental_url(portal, raw.get("url") or ""):
                        continue
                    canonical = _to_canonical(raw, source=portal, transaction_type=transaction)
                    if canonical.get("postcode") and not is_antwerp_postcode(canonical["postcode"]):
                        continue
                    if transaction == "rent" and not passes_hard_filters(canonical, config):
                        continue
                    listing_key = (canonical["source"], canonical["source_listing_id"])
                    if listing_key in seen_listing_ids:
                        continue
                    seen_listing_ids.add(listing_key)
                    description = canonical.get("description")
                    if description:
                        existing = store.get_listing(canonical["source"], canonical["source_listing_id"])
                        if existing and existing.get("description") == description and existing.get("description_english") and not _needs_translation(existing):
                            canonical["description_english"] = existing["description_english"]
                            canonical["description_language"] = existing.get("description_language")
                        else:
                            canonical["description_english"] = ""
                    store.save_listing(run_id, canonical)
                    tally.add(saved=1, scraped=(canonical["source"], str(canonical["source_listing_id"])))
                    saved_for_portal += 1
                except ValueError as e:
                    tally.add(failed=1)
                    print(f"[collector] drop {portal} {raw.get('source_listing_id') or raw.get('id') or '?'}: {e}")
            report(portal_index, portal, current_address=current["address"], current_id=current["id"])

        def on_listing(raw):
            nonlocal streamed
            streamed = True
            pending.append(raw)
            current["address"] = raw.get("address") or raw.get("location") or raw.get("name") or ""
            current["id"] = raw.get("source_listing_id") or raw.get("id") or ""

        def on_checked():
            nonlocal streamed, checked_here
            streamed = True
            checked_here += 1
            tally.add(checked=1)
            if checked_here % batch_size == 0 or (transaction == "rent" and not saved_for_portal and pending):
                flush()

        report(portal_index, portal, current_address="", current_id="", error=None)

        try:
            previous_listings = store.previous_run_listings(search_id, portal) if scrape_mode == "delta" else []
            try:
                scraper = scraper_manager.get_scraper(portal)
                scraper.existing_properties.clear()
                if scrape_mode == "delta":
                    print(f"[collector] {portal}: delta mode, rechecking result listings for changes")
            except (AttributeError, ValueError):
                pass

            rental_options = {"transaction_type": "rent"} if transaction == "rent" else {}
            raw_listings = scraper_manager.scrape_website(
                website=portal,
                max_price=max_price,
                min_surface=min_surface,
                epc_scores=epc_labels,
                postal_codes=postal_codes,
                max_pages=max_pages,
                on_listing=on_listing,
                on_checked=on_checked,
                should_cancel=should_cancel,
                **rental_options,
            )
            if not streamed:
                for raw in raw_listings:
                    on_listing(raw)
                    on_checked()
            if pending:
                flush()
            if should_cancel and should_cancel():
                store.record_source_result(run_id, portal, "cancelled", saved_for_portal)
                return "cancelled"
            if scrape_mode == "delta":
                for previous in previous_listings:
                    source_listing_id = str(previous["source_listing_id"])
                    if (portal, source_listing_id) in seen_listing_ids:
                        continue
                    is_gone = scraper_manager.listing_is_gone(portal, previous["url"])
                    if is_gone is not None:
                        store.set_listing_availability(
                            portal,
                            source_listing_id,
                            "gone" if is_gone else "active",
                        )
            if saved_for_portal == 0:
                # A portal that finishes without saving anything has usually changed its pages or
                # blocked us. Mark the run partial instead of reporting a silent success.
                store.record_source_result(run_id, portal, EMPTY_SOURCE_STATUS, 0, EMPTY_SOURCE_MESSAGE)
                return "empty"
            store.record_source_result(run_id, portal, "ok", saved_for_portal)
            return "ok"
        except Exception as exc:
            tally.add(failed=1)
            store.record_source_result(run_id, portal, "error", saved_for_portal, str(exc))
            report(portal_index, portal, error=str(exc))
            return "error"

    indexed_portals = list(enumerate(portals, 1))
    workers = min(parallel_portal_count(parallel_portals), max(1, len(indexed_portals)))
    if workers == 1:
        outcomes = []
        for portal_index, portal in indexed_portals:
            outcome = collect_portal(portal_index, portal)
            outcomes.append(outcome)
            if outcome == "cancelled":
                break
    else:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="portal") as pool:
            outcomes = list(pool.map(lambda item: collect_portal(*item), indexed_portals))

    cancelled = "cancelled" in outcomes
    overall_ok = all(outcome == "ok" for outcome in outcomes if outcome != "cancelled")

    if cancelled:
        store.finish_run(run_id, "cancelled")
    else:
        if config.get("translate_to_english", True):
            _translate_scraped(store, tally.scraped, on_progress=on_translate_progress)
        store.finish_run(run_id, "ok" if overall_ok else "partial")
    return run_id


def run_selected_collection(store, search_id, scraper_manager, selections, on_progress=None, should_cancel=None, on_translate_progress=None):
    search = store.get_search(search_id)
    config = search["config"]
    transaction = "rent" if search.get("name") == RENT_SEARCH_NAME else "sale"
    run_id = store.start_run(search_id)
    grouped = {}
    for selection in selections:
        grouped.setdefault(selection["source"], []).append(selection)
    checked = 0
    saved_total = 0
    failed_total = 0
    cancelled = False
    overall_ok = True
    scraped_this_run = []

    for source_index, (source, source_selections) in enumerate(grouped.items(), 1):
        saved_for_source = 0
        if on_progress:
            on_progress({"phase": "scraping", "portal": source, "portal_index": source_index, "portal_total": len(grouped), "current_address": "", "current_id": ""})

        def on_listing(raw, current_source=source):
            nonlocal saved_for_source, saved_total
            canonical = _to_canonical(raw, source=current_source, transaction_type=transaction)
            description = canonical.get("description")
            if description:
                existing = store.get_listing(canonical["source"], canonical["source_listing_id"])
                if existing and existing.get("description") == description and not _needs_translation(existing):
                    canonical["description_english"] = existing["description_english"]
                    canonical["description_language"] = existing.get("description_language")
                else:
                    canonical["description_english"] = ""
            store.save_listing(run_id, canonical)
            scraped_this_run.append((canonical["source"], str(canonical["source_listing_id"])))
            saved_for_source += 1
            saved_total += 1
            if on_progress:
                on_progress({"phase": "scraping", "portal": current_source, "portal_index": source_index, "portal_total": len(grouped), "current_address": canonical.get("address") or canonical.get("location") or canonical.get("name") or "", "current_id": canonical.get("source_listing_id") or canonical.get("id") or "", "checked": checked, "saved": saved_total, "failed": failed_total})

        def on_checked(current_source=source):
            nonlocal checked
            checked += 1
            if on_progress:
                on_progress({"phase": "scraping", "portal": current_source, "portal_index": source_index, "portal_total": len(grouped), "checked": checked, "saved": saved_total, "failed": failed_total})

        try:
            scraper_manager.scrape_selected_listings(
                source_selections,
                on_listing=on_listing,
                on_checked=on_checked,
                should_cancel=should_cancel,
            )
            if should_cancel and should_cancel():
                cancelled = True
                store.record_source_result(run_id, source, "cancelled", saved_for_source)
                break
            if saved_for_source == 0:
                overall_ok = False
                store.record_source_result(run_id, source, EMPTY_SOURCE_STATUS, 0, EMPTY_SOURCE_MESSAGE)
            else:
                store.record_source_result(run_id, source, "ok", saved_for_source)
        except Exception as exc:
            overall_ok = False
            failed_total += 1
            store.record_source_result(run_id, source, "error", saved_for_source, str(exc))
            if on_progress:
                on_progress({"phase": "scraping", "portal": source, "portal_index": source_index, "portal_total": len(grouped), "checked": checked, "saved": saved_total, "failed": failed_total, "error": str(exc)})

    if cancelled:
        store.finish_run(run_id, "cancelled")
    else:
        if config.get("translate_to_english", True):
            if on_progress:
                on_progress({"phase": "translation", "checked": checked, "saved": saved_total, "failed": failed_total})
            _translate_scraped(store, scraped_this_run, on_progress=on_translate_progress)
        store.finish_run(run_id, "ok" if overall_ok else "partial")
    if on_progress:
        on_progress({"phase": "completed" if not cancelled else "cancelled", "checked": checked, "saved": saved_total, "failed": failed_total})
    return run_id

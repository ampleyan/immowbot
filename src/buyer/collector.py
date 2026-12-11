from src.buyer.property_store import PropertyStore
from src.buyer.property_scoring import _epc_label
from src.buyer.search_config import RENT_SEARCH_NAME, matches_rental_type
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


def _matches_rental_filters(listing, config):
    if not matches_rental_type(listing["property_type"], config["property_types"]):
        return False
    if listing["postcode"] not in config["postcodes"]:
        return False
    grades = config.get("epc_labels", [])
    grade = _epc_label(str(listing.get("epc_score") or "").strip().upper().removeprefix("BE-"))
    if grades and grade not in grades:
        return False

    for field, minimum, maximum in (
        ("price", "min_price", "max_price"),
        ("bedrooms", "min_bedrooms", None),
        ("surface_area", "min_surface_area", "max_surface_area"),
    ):
        lower = config.get(minimum) or None
        upper = config.get(maximum)
        if lower is None and upper is None:
            continue
        try:
            value = float(listing[field])
        except (TypeError, ValueError):
            return False
        if (lower is not None and value < lower) or (upper is not None and value > upper):
            return False
    total_budget = config.get("max_total_monthly_cost")
    charges = listing.get("monthly_charges")
    if total_budget is not None and charges not in (None, ""):
        try:
            if float(listing.get("price")) + float(charges) > total_budget:
                return False
        except (TypeError, ValueError):
            pass
    return True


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


def run_collection(store, search_id, scraper_manager, on_progress=None, should_cancel=None, batch_size=5, on_translate_progress=None):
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

    overall_ok = True
    cancelled = False
    checked = 0
    saved_total = 0
    failed_total = 0
    batch_size = max(1, int(batch_size))
    scraped_this_run = []

    for portal_index, portal in enumerate(portals, 1):
        if should_cancel and should_cancel():
            cancelled = True
            break

        pending = []
        seen_listing_ids = set()
        saved_for_portal = 0
        streamed = False
        current_address = ""
        current_id = ""

        def flush():
            nonlocal pending, saved_for_portal, saved_total, failed_total
            for raw in pending:
                try:
                    if transaction == "rent" and not _is_rental_url(portal, raw.get("url") or ""):
                        continue
                    canonical = _to_canonical(raw, source=portal, transaction_type=transaction)
                    if transaction == "rent" and not _matches_rental_filters(canonical, config):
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
                    scraped_this_run.append((canonical["source"], str(canonical["source_listing_id"])))
                    saved_for_portal += 1
                    saved_total += 1
                except ValueError as e:
                    failed_total += 1
                    print(f"[collector] drop {portal} {raw.get('source_listing_id') or raw.get('id') or '?'}: {e}")
            pending = []
            if on_progress:
                on_progress({"phase": "scraping", "portal": portal, "portal_index": portal_index, "portal_total": len(portals), "current_address": current_address, "current_id": current_id, "checked": checked, "saved": saved_total, "failed": failed_total})

        def on_listing(raw):
            nonlocal streamed, current_address, current_id
            streamed = True
            pending.append(raw)
            current_address = raw.get("address") or raw.get("location") or raw.get("name") or ""
            current_id = raw.get("source_listing_id") or raw.get("id") or ""

        def on_checked():
            nonlocal checked, streamed
            streamed = True
            checked += 1
            if checked % batch_size == 0 or (transaction == "rent" and not saved_total and pending):
                flush()

        if on_progress:
            on_progress({
                "phase": "scraping", "portal": portal, "portal_index": portal_index,
                "portal_total": len(portals), "current_address": "", "current_id": "", "error": None,
                "checked": checked, "saved": saved_total, "failed": failed_total,
            })

        try:
            previous_listings = store.previous_run_listings(search_id, portal) if scrape_mode == "delta" else []
            try:
                scraper = scraper_manager.get_scraper(portal)
                if scrape_mode == "delta":
                    scraper.existing_properties.clear()
                    print(f"[collector] {portal}: delta mode, rechecking result listings for changes")
                else:
                    scraper.existing_properties.clear()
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
                cancelled = True
                store.record_source_result(run_id, portal, "cancelled", saved_for_portal)
                break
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
            store.record_source_result(run_id, portal, "ok", saved_for_portal)
        except Exception as exc:
            overall_ok = False
            failed_total += 1
            store.record_source_result(run_id, portal, "error", saved_for_portal, str(exc))
            if on_progress:
                on_progress({"phase": "scraping", "portal": portal, "portal_index": portal_index, "portal_total": len(portals), "checked": checked, "saved": saved_total, "failed": failed_total, "error": str(exc)})

    if cancelled:
        store.finish_run(run_id, "cancelled")
    else:
        if config.get("translate_to_english", True):
            _translate_scraped(store, scraped_this_run, on_progress=on_translate_progress)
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

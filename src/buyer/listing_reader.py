import re
from statistics import median

from src.buyer.commute import commute_estimate
from src.buyer.duplicate_detection import duplicate_groups
from src.buyer.market_age import market_age
from src.buyer.property_explanation import explain_property
from src.buyer.property_scoring import calculate_home_score
from src.buyer.purchase_calculator import calculate_purchase_estimate
from src.buyer.property_scoring import COMPLETENESS_FIELDS


PHONE_RE = re.compile(r'(?:\+32|0032|0)\s*\d[\d\s.\-/]{6,12}\d')
EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[a-z]{2,}', re.IGNORECASE)


def extract_contact_from_listing(listing):
    text = ' '.join(filter(None, [
        listing.get('description') or '',
        listing.get('description_english') or '',
        str((listing.get('all_property_details') or {}).get('Description (Original)') or ''),
        str((listing.get('all_property_details') or {}).get('Description (English)') or ''),
    ]))
    phone = PHONE_RE.search(text)
    email = EMAIL_RE.search(text)
    return {
        'phone': re.sub(r'\s+', ' ', phone.group()).strip() if phone else None,
        'email': email.group().strip() if email else None,
    }


def _market_comparisons(listings):
    """Compare each listing with similar current asking listings for this user."""
    duplicate_alternates = set()
    duplicate_members = {}
    for group in duplicate_groups(listings):
        group_keys = {
            (offer.get("source", ""), str(offer.get("source_listing_id", "")))
            for offer in group["offers"]
        }
        duplicate_alternates.update(group_keys - {
            (group["canonical"].get("source", ""), str(group["canonical"].get("source_listing_id", "")))
        })
        for group_key in group_keys:
            duplicate_members[group_key] = group_keys

    results = {}
    for listing in listings:
        key = (listing.get("source", ""), str(listing.get("source_listing_id", "")))
        try:
            price = float(listing.get("price"))
            surface = float(listing.get("surface_area"))
        except (TypeError, ValueError):
            results[key] = {"available": False, "reason": "price or area unavailable", "count": 0}
            continue
        if price <= 0 or surface <= 0:
            results[key] = {"available": False, "reason": "price or area unavailable", "count": 0}
            continue

        subject_bedrooms = listing.get("bedrooms")
        peers = []
        for peer in listings:
            peer_key = (peer.get("source", ""), str(peer.get("source_listing_id", "")))
            if peer_key == key or peer_key in duplicate_members.get(key, set()) or peer_key in duplicate_alternates or peer.get("_availability_status") == "gone":
                continue
            if str(peer.get("postcode") or "") != str(listing.get("postcode") or ""):
                continue
            if str(peer.get("property_type") or "").lower() != str(listing.get("property_type") or "").lower():
                continue
            try:
                peer_price = float(peer.get("price"))
                peer_surface = float(peer.get("surface_area"))
            except (TypeError, ValueError):
                continue
            if peer_price <= 0 or peer_surface <= 0 or not surface * 0.8 <= peer_surface <= surface * 1.2:
                continue
            peer_bedrooms = peer.get("bedrooms")
            if subject_bedrooms is not None and peer_bedrooms is not None:
                try:
                    if abs(float(subject_bedrooms) - float(peer_bedrooms)) > 1:
                        continue
                except (TypeError, ValueError):
                    continue
            peers.append(peer_price / peer_surface)

        subject_per_sqm = price / surface
        if len(peers) < 3:
            results[key] = {
                "available": False,
                "reason": "fewer than three similar listings",
                "count": len(peers),
                "price_per_sqm": round(subject_per_sqm, 2),
            }
            continue
        median_per_sqm = median(peers)
        cheaper_than_peers = sum(value > subject_per_sqm for value in peers)
        equal_to_peers = sum(value == subject_per_sqm for value in peers)
        percentile = 100 * (cheaper_than_peers + 0.5 * equal_to_peers) / len(peers)
        results[key] = {
            "available": True,
            "price_per_sqm": round(subject_per_sqm, 2),
            "median_price_per_sqm": round(median_per_sqm, 2),
            "difference_percent": round((subject_per_sqm / median_per_sqm - 1) * 100, 1) if median_per_sqm else None,
            "score": round(percentile, 1),
            "count": len(peers),
            "basis": "current asking listings in this user's collection",
        }
    return results


def _data_completeness(listing):
    missing = [field for field in COMPLETENESS_FIELDS if listing.get(field) in (None, "")]
    present = len(COMPLETENESS_FIELDS) - len(missing)
    return {"present": present, "total": len(COMPLETENESS_FIELDS), "missing": missing}


def score_listing_context(listings, config, transaction_type="sale", market_pool=None):
    """Add consistent score inputs and breakdowns to listings from one user's inventory."""
    listings = [dict(listing) for listing in listings]
    market_comparisons = _market_comparisons(market_pool if market_pool is not None else listings)
    results = []
    for listing in listings:
        key = (listing.get("source", ""), str(listing.get("source_listing_id", "")))
        listing["_market_comparison"] = market_comparisons.get(key, {"available": False, "count": 0})
        listing["_purchase_estimate"] = calculate_purchase_estimate(listing, config) if transaction_type == "sale" else {}
        listing["_commute"] = commute_estimate(listing, config.get("commute_destinations", []))
        listing["_data_completeness"] = _data_completeness(listing)
        listing["_market_age"] = market_age(listing)
        scored = calculate_home_score(listing, config)
        listing.update({
            "_score": scored["score"],
            "_components": scored["components"],
            "_score_factors": scored["factors"],
            "_score_weights": config.get("score_weights"),
            "_exclusions": scored["exclusions"],
            "_explanation": explain_property(
                listing,
                scored["score"],
                scored["exclusions"],
                listing["_purchase_estimate"],
                listing["_commute"],
                scored["factors"],
            ),
        })
        results.append(listing)
    return results


SHARED_PROPERTY_FIELDS = (
    "description", "surface_area", "bedrooms", "bathrooms", "floor",
    "construction_year", "renovation_year", "building_state", "heating_type",
    "terrace", "garden", "parking", "outdoor_terrace", "outdoor_garden",
    "outdoor_surface", "epc_score", "epc_value", "epc_certificate_number",
    "renovation_obligation", "monthly_charges", "cadastral_income", "p_score",
    "g_score", "solar_panels", "latitude", "longitude",
)


def _missing(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _offer_images(offer):
    images = offer.get("images")
    details = offer.get("all_property_details") or {}
    candidates = [
        offer.get("image_url_1"), offer.get("image_url_2"), offer.get("image_url"),
        *(images if isinstance(images, list) else []),
        *(value for key, value in details.items() if re.fullmatch(r"Image \d+ URL", key, re.I)),
    ]
    return [url for url in candidates if isinstance(url, str) and url.startswith(("http://", "https://"))]


def _enrich_duplicate_offer(offer, donors, translation):
    enriched = dict(offer)
    sources = {}
    for donor in donors:
        for field in SHARED_PROPERTY_FIELDS:
            if _missing(enriched.get(field)) and not _missing(donor.get(field)):
                enriched[field] = donor[field]
                sources[field] = donor.get("source")
    english = (offer.get("description_english") or "").strip()
    if translation and (not english or english == (offer.get("description") or "").strip()):
        enriched["description_english"] = translation["description_english"]
        sources["description_english"] = translation.get("source")
    images = list(dict.fromkeys(url for item in (offer, *donors) for url in _offer_images(item)))
    if images:
        enriched["images"] = images
    if sources:
        enriched["_property_field_sources"] = sources
    return enriched


def read_listing_results(store, user_id, search_id, selected_keys=None, transaction_type="sale"):
    """Load and enrich full or selected Listing results while preserving each payload."""
    config = store.get_search(search_id)['config']
    offers_for_user = store.latest_listings(transaction_type, user_id, include_hidden=True)
    visible = [offer for offer in offers_for_user if not offer.pop('_result_hidden', False)]
    all_listings = visible
    originals = {(offer.get('source'), str(offer.get('source_listing_id', ''))): offer for offer in visible}

    full_read = selected_keys is None
    visible_ids = {id(offer) for offer in visible}
    groups = duplicate_groups(visible + [offer for offer in offers_for_user if id(offer) not in visible_ids])
    duplicate_keys = {}
    merged = {}
    for group_id, group in enumerate(groups):
        offers = sorted(group['offers'], key=lambda offer: (
            sum(not _missing(offer.get(field)) for field in SHARED_PROPERTY_FIELDS),
            len(_offer_images(offer)),
        ), reverse=True)
        visible_count = sum(id(offer) in visible_ids for offer in offers)
        translation = next((
            offer for offer in offers
            if (offer.get('description_english') or '').strip()
            and offer['description_english'].strip() != (offer.get('description') or '').strip()
        ), None)
        for offer in offers:
            key = (offer.get('source'), str(offer.get('source_listing_id', '')))
            if id(offer) not in visible_ids:
                continue
            if visible_count > 1:
                duplicate_keys[key] = group_id
            merged[key] = _enrich_duplicate_offer(offer, [donor for donor in offers if donor is not offer], translation)
    all_listings = [merged.get(key, offer) for key, offer in originals.items()]

    listings = all_listings
    if not full_read:
        selected_keys = set(selected_keys)
        if not selected_keys:
            return []
        listings = [
            listing for listing in all_listings
            if (listing.get('source'), str(listing.get('source_listing_id', ''))) in selected_keys
        ]

    all_notes = store.get_all_notes(user_id)
    listing_keys = [
        (listing.get('source', ''), str(listing.get('source_listing_id', '')))
        for listing in listings
    ]
    list_ids_by_key = store.get_property_list_ids_for_listings(user_id, listing_keys)
    workflows_by_key = store.get_workflows_for_listings(user_id, listing_keys)

    enriched_listings = score_listing_context(listings, config, transaction_type, market_pool=all_listings)
    results = []
    for listing in enriched_listings:
        source = listing.get('source', '')
        source_listing_id = str(listing.get('source_listing_id', ''))
        key = (source, source_listing_id)
        if full_read and (not listing.get('agent_phone') or not listing.get('agent_email')):
            extracted = extract_contact_from_listing(originals[key])
            if not listing.get('agent_phone') and extracted['phone']:
                listing['agent_phone'] = extracted['phone']
            if not listing.get('agent_email') and extracted['email']:
                listing['agent_email'] = extracted['email']

        result = {
            **listing,
            '_list_ids': list(list_ids_by_key.get(key, ())),
            '_note': all_notes.get(key, ''),
            '_workflow': workflows_by_key[key],
        }
        if full_read:
            result['_is_duplicate'] = key in duplicate_keys
            result['_duplicate_group'] = duplicate_keys.get(key)
        results.append({**listing, **result})

    if full_read:
        results.sort(key=lambda item: (item['_score'] is None, -(item['_score'] or 0)))
    return results

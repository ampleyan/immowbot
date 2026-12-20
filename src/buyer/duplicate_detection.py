from collections import defaultdict
from math import hypot
from html import unescape
import re


def _address(listing):
    text = " ".join(str(listing.get(key, "")) for key in ("address", "street", "house_number", "city", "postcode", "location", "name"))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _normalized(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _street_identity(listing):
    """Read either portal's address order while keeping house and unit numbers."""
    for field in ("address", "location", "street", "name"):
        value = str(listing.get(field) or "").strip().casefold()
        value = re.sub(r"\s*\(\d{4}\)(?=,)", "", value)
        value = re.sub(r"(?<=\d)\s*-\s*(?=\d)", "-", value)
        prefix = re.fullmatch(r"([^,\d]+),\s*\d{4},\s*(.+)", value)
        suffix = re.fullmatch(r"(.+),\s*\d{4}\s+([^,\d]+)", value)
        city_before_postcode = re.fullmatch(r"(.+),\s*([^,\d]+),\s*\d{4}", value)
        if prefix:
            city, street = prefix.groups()
        elif suffix:
            street, city = suffix.groups()
        elif city_before_postcode:
            street, city = city_before_postcode.groups()
        else:
            street = value
            city = listing.get("city") or listing.get("municipality")
            if field == "street" and listing.get("house_number") and not re.search(r"\d", street):
                street += f" {listing['house_number']}"
        if city and re.fullmatch(r"[^,]+\s+\d+[a-z]?(?:-\d+[a-z]?)?(?:\s*(?:/|bus\s+|box\s+)\s*\w+)?", street):
            city_key = _normalized(city)
            return ("antwerpen" if city_key == "antwerp" else city_key), " ".join(street.split())
    return None


def _building_key(identity):
    if not identity:
        return None
    city, street = identity
    return city, re.sub(r"(?<=\d)([a-z]?) \d{1,4}$", r"\1", street)


def _unit_matches_floor(first, second, first_key, second_key):
    if not first_key or not second_key or first_key == second_key:
        return False
    if _building_key(first_key) != _building_key(second_key):
        return False
    for identity, other_identity, other in ((first_key, second_key, second), (second_key, first_key, first)):
        building = _building_key(identity)
        if identity != building and other_identity == building:
            unit = identity[1].rsplit(" ", 1)[-1]
            return len(unit) == 3 and str(other.get("floor")) == str(int(unit) // 100)
    return False


def _matching_description(first, second):
    descriptions = [
        _normalized(re.sub(r"<[^>]*>", "", unescape(item.get("description") or "")))
        for item in (first, second)
    ]
    shorter, longer = sorted(descriptions, key=len)
    if len(shorter) < 160:
        return False
    # Portals can prepend different titles to the same agency description.
    chunks = [shorter[start:start + 80] for start in range(0, len(shorter) - 79, 80)]
    shared = sum(chunk in longer for chunk in chunks)
    return shared >= 2 and shared / len(chunks) >= 0.6


def _listing_signature(listing):
    fields = ("price", "surface_area", "bedrooms", "property_type", "postcode")
    values = tuple(listing.get(field) for field in fields)
    if any(value in (None, "") for value in values):
        return None
    return (*values[:3], _normalized(values[3]), _normalized(values[4]))


def _explicit_unit(identity):
    return identity if identity and identity != _building_key(identity) else None


def duplicate_groups(listings):
    groups = []
    used = set()
    normalized = []
    by_address_postcode = defaultdict(list)
    by_street = defaultdict(list)
    by_signature = defaultdict(list)
    signatures = [_listing_signature(listing) for listing in listings]
    street_keys = [_street_identity(listing) for listing in listings]
    for index, listing in enumerate(listings):
        if signatures[index]:
            by_signature[signatures[index]].append(index)
        if street_keys[index]:
            by_street[_building_key(street_keys[index])].append(index)
        address = _address(listing)
        postcode = _normalized(listing.get("postcode"))
        normalized.append((address, postcode))
        if address and postcode:
            by_address_postcode[(address, postcode)].append(index)

    for index, listing in enumerate(listings):
        if index in used:
            continue
        address, postcode = normalized[index]
        matches = [listing]
        matched_indices = [index]
        signals = []
        candidates = set(by_address_postcode.get((address, postcode), ()))
        candidates.update(by_street.get(_building_key(street_keys[index]), ()))
        candidates.update(by_signature.get(signatures[index], ()))
        for other_index in sorted(candidates):
            if other_index <= index or other_index in used:
                continue
            other = listings[other_index]
            other_address, other_postcode = normalized[other_index]
            same_address = bool(address and address == other_address)
            same_postcode = bool(postcode and postcode == other_postcode)
            close_coords = all(value not in (None, "") for value in (listing.get("latitude"), listing.get("longitude"), other.get("latitude"), other.get("longitude"))) and hypot(float(listing["latitude"]) - float(other["latitude"]), float(listing["longitude"]) - float(other["longitude"])) < 0.001
            same_price = listing.get("price") not in (None, "") and other.get("price") not in (None, "") and listing.get("price") == other.get("price")
            same_surface = listing.get("surface_area") and other.get("surface_area") and abs(listing["surface_area"] - other["surface_area"]) <= max(5, listing["surface_area"] * 0.05)
            same_bedrooms = listing.get("bedrooms") not in (None, "") and other.get("bedrooms") not in (None, "") and listing.get("bedrooms") == other.get("bedrooms")
            same_street = bool(street_keys[index] and street_keys[index] == street_keys[other_index])
            unit_match = _unit_matches_floor(listing, other, street_keys[index], street_keys[other_index])
            unit_omitted = (
                street_keys[index] and street_keys[other_index]
                and _building_key(street_keys[index]) == _building_key(street_keys[other_index])
                and ((street_keys[index] == _building_key(street_keys[index]))
                     != (street_keys[other_index] == _building_key(street_keys[other_index])))
            )
            same_signature = signatures[index] is not None and signatures[index] == signatures[other_index]
            missing_address = not street_keys[index] or not street_keys[other_index]
            corroborated = (
                same_signature and (unit_omitted or missing_address)
                and _matching_description(listing, other)
            )
            units = {_explicit_unit(street_keys[i]) for i in [*matched_indices, other_index]} - {None}
            buildings = {_building_key(street_keys[i]) for i in [*matched_indices, other_index]} - {None}
            if len(units) > 1 or len(buildings) > 1:
                continue
            cross_portal_match = (
                (same_street or unit_match or corroborated) and listing.get("source") != other.get("source")
                and _normalized(listing.get("property_type")) == _normalized(other.get("property_type"))
                and same_bedrooms
            )
            matching_details = same_price and same_surface and (
                (same_address and same_postcode) or cross_portal_match
            )
            conflicts = any(
                str(member[field]).casefold() != str(other[field]).casefold()
                for member in matches
                for field in ("floor", "bedrooms", "epc_certificate_number", "transaction_type")
                if member.get(field) not in (None, "") and other.get(field) not in (None, "")
            )
            if matching_details and not conflicts:
                matches.append(other)
                matched_indices.append(other_index)
                used.add(other_index)
                signals.append({"source": other.get("source"), "signals": [name for name, value in (("address", same_address or same_street), ("postcode", same_postcode), ("shared description", corroborated), ("coordinates", close_coords), ("price", same_price), ("surface", same_surface), ("bedrooms", same_bedrooms)) if value]})
        if len(matches) > 1:
            confidence = "high" if any(item["signals"] and ("address" in item["signals"] or len(item["signals"]) >= 3) for item in signals) else "medium"
            groups.append({"canonical": matches[0], "offers": matches, "confidence": confidence, "signals": signals})
        used.add(index)
    return groups

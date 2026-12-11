"""Single owner of "does this listing pass this search config" (Passing vs Excluded listing).

Used at collection time (rent), read time, automation and the brief counts, so
the rules cannot drift between callers.
"""
from src.buyer.search_config import matches_rental_type

def _epc_label(value):
    text = str(value or "").strip().upper()
    return next((label for label in ("A++", "A+", "A", "B", "C", "D", "E", "F", "G") if text.startswith(label)), "")


def _is_project(listing):
    text = " ".join(str(listing.get(key, "")) for key in ("property_type", "building_state", "title", "name")).lower()
    return any(term in text for term in ("project", "new build", "newly built", "nieuwbouw", "neuf"))


def exclusion_reasons(listing, config):
    reasons = []
    rental = listing.get("transaction_type") == "rent"
    required = ["postcode", "property_type", "price"]
    for field, criteria in (("surface_area", "min_surface_area"), ("bedrooms", "min_bedrooms"), ("epc_score", "epc_labels")):
        if not rental or config.get(criteria):
            required.append(field)
    missing = [k for k in required if listing.get(k) in (None, "")]
    if missing:
        reasons.append(f"missing: {', '.join(missing)}")
        return reasons
    if str(listing["postcode"]).strip() not in {str(c).strip() for c in config["postcodes"]}:
        reasons.append(f"postcode {listing['postcode']} not in search")
    type_matches = (matches_rental_type(listing["property_type"], config["property_types"]) if rental
                    else str(listing["property_type"]).lower() in config["property_types"])
    if not type_matches:
        reasons.append(f"type {listing['property_type']} not wanted")
    if rental and config.get("min_price") and listing["price"] < config["min_price"]:
        reasons.append(f"rent €{listing['price']:,.0f} < min €{config['min_price']:,.0f}")
    total_budget = config.get("max_total_monthly_cost") if rental else None
    charges = listing.get("monthly_charges")
    if total_budget is not None and charges not in (None, ""):
        try:
            total_monthly_cost = float(listing["price"]) + float(charges)
            if total_monthly_cost > total_budget:
                reasons.append(f"rent plus reported charges €{total_monthly_cost:,.0f} > total monthly budget €{total_budget:,.0f}")
        except (TypeError, ValueError):
            pass
    if rental and config.get("max_surface_area") is not None:
        area = listing.get("surface_area")
        if area is None or area > config["max_surface_area"]:
            reasons.append(f"living area exceeds {config['max_surface_area']}m² or is missing")
    if config["max_price"] is not None and listing["price"] > config["max_price"]:
        reasons.append(f"price €{listing['price']:,.0f} > max €{config['max_price']:,.0f}")
    if config["min_surface_area"] is not None and (listing.get("surface_area") or 0) < config["min_surface_area"]:
        reasons.append(f"surface {listing['surface_area']}m² < min {config['min_surface_area']}m²")
    if config["min_bedrooms"] is not None and (listing.get("bedrooms") or 0) < config["min_bedrooms"]:
        reasons.append(f"{listing['bedrooms']} beds < min {config['min_bedrooms']}")
    if (not rental or config["epc_labels"]) and _epc_label(listing.get("epc_score")) not in config["epc_labels"]:
        reasons.append(f"EPC {listing['epc_score']} not in wanted labels")
    construction_year = listing.get("construction_year")
    if config.get("min_construction_year") is not None and (construction_year is None or construction_year < config["min_construction_year"]):
        reasons.append(f"built {construction_year} < min {config['min_construction_year']}")
    if config.get("max_construction_year") is not None and (construction_year is None or construction_year > config["max_construction_year"]):
        reasons.append(f"built {construction_year} > max {config['max_construction_year']}")
    if config.get("include_under_option", True) is False and listing.get("under_option"):
        reasons.append("under option")
    if config.get("exclude_tenants") and listing.get("has_tenant"):
        reasons.append("has tenant")
    outdoor = config.get("outdoor_features", [])
    if "terrace" in outdoor and not (listing.get("outdoor_terrace") or listing.get("outdoor_surface")):
        reasons.append("no terrace")
    if "garden" in outdoor and not listing.get("outdoor_garden"):
        reasons.append("no garden")
    if config.get("building_age") == "project" and not _is_project(listing):
        reasons.append("not a new project")
    if config.get("building_age") == "old" and _is_project(listing):
        reasons.append("is a new project")
    return reasons


def passes_hard_filters(listing, config):
    return len(exclusion_reasons(listing, config)) == 0

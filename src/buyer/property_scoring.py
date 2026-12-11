from statistics import median

from src.buyer.search_config import matches_rental_type

EPC_FACTOR = {
    "A++": 1.0,
    "A+": 1.0,
    "A": 1.0,
    "B": 0.85,
    "C": 0.4,
    "D": 0.25,
    "E": 0.15,
    "F": 0.05,
    "G": 0.0,
}
COMPLETENESS_FIELDS = ("price", "postcode", "property_type", "surface_area", "bedrooms", "epc_score", "url")


def _ratio_above_minimum(value, minimum):
    if not minimum:
        return 1.0
    return min(max(value / (minimum * 1.25), 0.0), 1.0)


def _price_headroom(price, maximum):
    if not maximum:
        return 1.0
    return min(max((maximum - price) / maximum, 0.0), 1.0)


def _completeness(listing):
    present = sum(listing.get(key) not in (None, "") for key in COMPLETENESS_FIELDS)
    return present / len(COMPLETENESS_FIELDS)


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

def calculate_home_score(listing, config):
    reasons = exclusion_reasons(listing, config)
    try:
        weights = config["score_weights"]
        factors = {"completeness": _completeness(listing)}
        active_weights = {"completeness": weights["completeness"]}
        if config.get("max_price") is not None:
            factors["price"] = _price_headroom(listing.get("price") or 0, config["max_price"])
            active_weights["price"] = weights["price"]
        if config.get("min_surface_area") is not None:
            factors["surface_area"] = _ratio_above_minimum(listing.get("surface_area") or 0, config["min_surface_area"])
            active_weights["surface_area"] = weights["surface_area"]
        if config.get("min_bedrooms") is not None:
            factors["bedrooms"] = _ratio_above_minimum(listing.get("bedrooms") or 0, config["min_bedrooms"])
            active_weights["bedrooms"] = weights["bedrooms"]
        if config.get("epc_labels"):
            factors["epc"] = EPC_FACTOR.get(_epc_label(listing.get("epc_score")), 0)
            active_weights["epc"] = weights["epc"]

        # Scale the active, configured factors to 100. A missing search
        # preference (such as rent area/bedroom/EPC) earns no free points and
        # does not leave the score artificially capped below 100.
        total_weight = sum(active_weights.values())
        components = {
            key: round(100 * active_weights[key] * factors[key] / total_weight, 2)
            for key in factors
        } if total_weight else {}
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        components = {}
    score = min(100, round(sum(components.values()), 2)) if components else None
    return {"score": score, "components": components, "exclusions": reasons}


def select_rent_comparables(listing, rentals):
    lower_area = listing["surface_area"] * 0.8
    upper_area = listing["surface_area"] * 1.2
    return [
        rental for rental in rentals
        if rental.get("postcode") == listing.get("postcode")
        and rental.get("property_type") == listing.get("property_type")
        and rental.get("surface_area") is not None
        and lower_area <= rental["surface_area"] <= upper_area
        and rental.get("bedrooms") is not None
        and abs(rental["bedrooms"] - listing["bedrooms"]) <= 1
        and rental.get("price", 0) > 0
    ]


def calculate_investment_score(listing, config, rentals):
    if not passes_hard_filters(listing, config):
        return {"score": None, "components": {}, "exclusions": ["hard_filters"]}
    comparables = select_rent_comparables(listing, rentals)
    monthly_rent = median(item["price"] for item in comparables) if comparables else None
    gross_yield = monthly_rent * 12 / listing["price"] * 100 if monthly_rent is not None else None
    components = {
        "yield": round(50 * min(gross_yield / 6, 1), 2) if gross_yield is not None else 0,
        "epc": round(20 * EPC_FACTOR[_epc_label(listing["epc_score"])], 2),
        "price": round(15 * _price_headroom(listing["price"], config["max_price"]), 2),
        "completeness": round(15 * _completeness(listing), 2),
        "comparable_count": len(comparables),
        "median_monthly_rent": monthly_rent,
        "gross_yield_percent": round(gross_yield, 2) if gross_yield is not None else None,
    }
    scored_components = ("yield", "epc", "price", "completeness")
    return {"score": round(sum(components[key] for key in scored_components), 2), "components": components, "exclusions": []}

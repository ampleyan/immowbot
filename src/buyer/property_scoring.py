from statistics import median

from src.buyer.listing_filter import _epc_label, _is_project, exclusion_reasons, passes_hard_filters  # noqa: F401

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


def calculate_home_score(listing, config):
    reasons = exclusion_reasons(listing, config)
    factors = {}
    try:
        weights = config["score_weights"]
        # Data completeness is reported separately from desirability. Missing
        # scraped fields must not directly lower a listing's match score.
        active_weights = {}
        buying = listing.get("transaction_type") != "rent"
        if config.get("max_price") is not None:
            price = listing.get("price")
            factors["price"] = _price_headroom(price, config["max_price"]) if price not in (None, "") else 0
            if buying:
                # A 25% buffer earns full credit on the Buy budget factor.
                factors["price"] = min(1.0, factors["price"] / 0.25)
            active_weights["price"] = weights["price"]
        if config.get("min_surface_area") is not None:
            factors["surface_area"] = _ratio_above_minimum(listing.get("surface_area") or 0, config["min_surface_area"])
            active_weights["surface_area"] = weights["surface_area"]
        if config.get("min_bedrooms") is not None:
            factors["bedrooms"] = _ratio_above_minimum(listing.get("bedrooms") or 0, config["min_bedrooms"])
            if buying and config["min_bedrooms"] > 0:
                factors["bedrooms"] = min(1.0, max(0, listing.get("bedrooms") or 0) / config["min_bedrooms"])
            active_weights["bedrooms"] = weights["bedrooms"]
        if config.get("epc_labels"):
            factors["epc"] = EPC_FACTOR.get(_epc_label(listing.get("epc_score")), 0)
            active_weights["epc"] = weights["epc"]

        comparison = listing.get("_market_comparison") or {}
        if weights.get("market_value", 0) > 0 and comparison.get("available"):
            factors["market_value"] = comparison["score"] / 100
            active_weights["market_value"] = weights["market_value"]

        commute = listing.get("_commute") or {}
        if weights.get("commute", 0) > 0 and commute.get("available"):
            factors["commute"] = commute["score"] / 100
            active_weights["commute"] = weights["commute"]

        purchase = listing.get("_purchase_estimate") or {}
        if weights.get("affordability", 0) > 0 and listing.get("transaction_type") != "rent" and purchase.get("available"):
            required_cash = float(purchase.get("required_cash") or 0)
            available_cash = float(purchase.get("available_cash") or 0)
            factors["affordability"] = min(1.0, available_cash / required_cash) if required_cash > 0 else 1.0
            active_weights["affordability"] = weights["affordability"]

        if weights.get("monthly_total", 0) > 0 and listing.get("transaction_type") == "rent" and config.get("max_total_monthly_cost") is not None and listing.get("monthly_charges") not in (None, ""):
            try:
                monthly_total = float(listing["price"]) + float(listing["monthly_charges"])
            except (TypeError, ValueError):
                monthly_total = None
            if monthly_total is not None:
                factors["monthly_total"] = _price_headroom(monthly_total, config["max_total_monthly_cost"])
                active_weights["monthly_total"] = weights["monthly_total"]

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
    return {"score": score, "components": components, "factors": factors, "exclusions": reasons}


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

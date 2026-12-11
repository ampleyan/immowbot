LABELS = {
    "price": "budget fit",
    "surface_area": "surface",
    "bedrooms": "bedrooms",
    "epc": "energy rating",
    "completeness": "complete details",
    "market_value": "value versus similar asking listings",
    "commute": "distance-based commute fit",
    "affordability": "estimated cash affordability",
    "monthly_total": "rent plus reported charges",
}


def explain_property(listing, score, exclusions, purchase, commute=None, factors=None):
    if exclusions:
        reasons = ", ".join(exclusions)
        return {"summary": "Excluded because it fails: " + reasons + ".", "strengths": [], "weaknesses": [reasons]}
    strengths = []
    weaknesses = []
    for key, ratio in sorted((factors or {}).items(), key=lambda item: item[1], reverse=True):
        label = LABELS.get(key, key)
        if ratio >= 0.7:
            strengths.append(label)
        elif ratio < 0.45:
            weaknesses.append(label)
    age = listing.get("_market_age") or {}
    if age.get("long"):
        weaknesses.append("long time on the market")
    summary = f"Current score: {round(score or 0)}/100."
    if strengths:
        summary += " Strong match on " + ", ".join(strengths[:3]) + "."
    if weaknesses:
        summary += " Weakness: " + ", ".join(weaknesses[:2]) + "."
    if listing.get("transaction_type") != "rent" and purchase and purchase.get("available"):
        shortfall = purchase.get("cash_surplus", 0) < 0
        summary += " Purchase estimate shows a cash " + ("shortfall." if shortfall else "surplus.")
    if age.get("long"):
        since = "listed" if age.get("basis") == "listed" else "tracked by us"
        summary += (
            f" On the market for {age['days']} days ({since}), which is long:"
            " ask the agent why, and there may be room to negotiate."
        )
    comparison = listing.get("_market_comparison") or {}
    if comparison.get("available"):
        direction = "below" if comparison["difference_percent"] < 0 else "above"
        summary += (
            f" Asking price per m² is {abs(comparison['difference_percent']):.1f}% {direction}"
            f" the median of {comparison['count']} similar listings in your collection."
        )
    if listing.get("transaction_type") == "rent":
        charges = listing.get("monthly_charges")
        if charges not in (None, ""):
            try:
                total = float(listing["price"]) + float(charges)
                summary += f" Rent plus reported charges: €{total:,.0f}/month."
            except (TypeError, ValueError):
                summary += " Reported charges are present but could not be totaled."
        else:
            summary += " Monthly charges are not reported, so the full monthly cost is unknown."
    if commute and commute.get("available"):
        summary += " Commute fit is a rough distance-based estimate, not route timing."
    return {"summary": summary, "strengths": strengths[:3], "weaknesses": weaknesses[:3]}

"""How long a Listing has been for sale or rent, and whether that is long."""
from datetime import datetime, timezone

# Belgian homes usually sell within about three months; past that, ask why.
LONG_ON_MARKET_DAYS = 90


def _parse(value):
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def market_age(listing, now=None):
    """Days on the market from the portal's publication date, else from when we first saw it.

    Returns {"days", "basis": "listed" | "tracked", "long"} or None when no usable date exists.
    A "tracked" age is a lower bound: the listing may have been online before we found it.
    """
    now = now or datetime.now(timezone.utc)
    for value, basis in ((listing.get("source_created_at"), "listed"), (listing.get("_first_seen_at"), "tracked")):
        moment = _parse(value)
        if moment is None or moment > now:
            continue
        days = (now - moment).days
        return {"days": days, "basis": basis, "long": days >= LONG_ON_MARKET_DAYS}
    return None

"""What needs attention now: alert derivation and Triage counts.

Pure of HTTP, so /brief, /today and notifications share one definition of
"new" (first seen in the last 24 hours), "changed" and "follow-up".
"""
from datetime import datetime, timezone

from src.buyer.change_tracking import diff_versions
from src.buyer.listing_filter import exclusion_reasons

CHANGE_ALERT_KINDS = ("price_reduction", "photos_added")
NEW_WINDOW_SECONDS = 24 * 60 * 60


def refresh_alerts(store, user_id):
    alerts_since = store.get_alerts_since(user_id)
    if not alerts_since:
        return
    pending_alerts = []
    for change_row in store.sale_alert_changes_since(alerts_since, user_id):
        source = change_row["source"]
        source_listing_id = str(change_row["source_listing_id"])
        first_seen_at = change_row["first_seen_at"]
        if first_seen_at and first_seen_at > alerts_since:
            pending_alerts.append((
                source, source_listing_id, "new",
                "New listing matches your search", change_row["url"],
            ))
        previous_payload = change_row["previous_payload"]
        current_payload = change_row["payload_json"]
        if previous_payload and current_payload:
            for change in diff_versions(previous_payload, current_payload):
                if change["change_type"] in CHANGE_ALERT_KINDS:
                    pending_alerts.append((
                        source, source_listing_id, change["change_type"],
                        "Price reduced" if change["change_type"] == "price_reduction" else "New photos added",
                        change_row["url"],
                    ))
    store.add_alerts(user_id, pending_alerts)


def brief_counts(store, user_id, transaction, config, alert_rows):
    changed_keys = {
        (row["source"], str(row["source_listing_id"]))
        for row in alert_rows
        if row["kind"] in CHANGE_ALERT_KINDS
    }
    counts = {"active_count": 0, "new_count": 0, "changed_count": 0, "follow_up_count": 0, "review_count": 0}
    now = datetime.now(timezone.utc)
    for row in store.latest_listing_brief_rows(user_id, transaction):
        listing = {**row["listing"], "transaction_type": transaction}
        if exclusion_reasons(listing, config):
            continue
        counts["active_count"] += 1
        first_seen = row["first_seen_at"]
        age = (now - first_seen).total_seconds() if first_seen else None
        if age is not None and 0 <= age <= NEW_WINDOW_SECONDS:
            counts["new_count"] += 1
        if row["next_follow_up_date"]:
            counts["follow_up_count"] += 1
        if not str(row["note"] or "").strip() and row["workflow_status"] in (None, "New"):
            counts["review_count"] += 1
        if (row["source"], str(row["source_listing_id"])) in changed_keys:
            counts["changed_count"] += 1
    return counts

"""Scheduled per-user searches and notifications for new matching listings."""
import html
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

from src.buyer.property_scoring import exclusion_reasons
from src.buyer.listing_reader import score_listing_context

TIMEZONE = ZoneInfo("Europe/Brussels")
RUN_AT_PATTERN = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
MAX_LISTED = 5
log = logging.getLogger("immowbot.automation")


def validate_automation(body):
    interval = body.get("interval_days")
    run_at = str(body.get("run_at") or "")
    if interval not in (1, 2):
        raise ValueError("Choose Daily or Every 2 days")
    if not RUN_AT_PATTERN.match(run_at):
        raise ValueError("Time must look like 08:00")
    return bool(body.get("enabled")), interval, run_at


def _next_slot(now, last_run_at, interval_days, run_at):
    local_now = now.astimezone(TIMEZONE)
    hour, minute = map(int, run_at.split(":"))
    if last_run_at is None:
        return local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    last_day = last_run_at.astimezone(TIMEZONE).date() + timedelta(days=interval_days)
    return datetime(last_day.year, last_day.month, last_day.day, hour, minute, tzinfo=TIMEZONE)


def automation_due(now, last_run_at, interval_days, run_at):
    """True when the next scheduled slot has passed. Times are Brussels local time."""
    return now.astimezone(TIMEZONE) >= _next_slot(now, last_run_at, interval_days, run_at)


def next_run_at(now, last_run_at, interval_days, run_at):
    """The next scheduled start. A past value means the run is due and waiting in the queue."""
    return _next_slot(now, last_run_at, interval_days, run_at).astimezone(timezone.utc)


def matching_new_listings(store, user_id, run_id, transaction, config):
    new_listings = store.new_listings_for_run(user_id, run_id)
    market_pool = store.latest_listings(transaction, user_id)
    listings = score_listing_context(new_listings, config, transaction, market_pool=market_pool)
    listings = [item for item in listings if not exclusion_reasons(item, config)]
    listings.sort(key=lambda item: item.get("_score") or 0, reverse=True)
    return listings


def _price(listing, transaction):
    price = listing.get("price")
    if price in (None, ""):
        return "price n/a"
    return f"€{int(price):,}".replace(",", ".") + ("/month" if transaction == "rent" else "")


def telegram_message(listings, transaction, base_url=""):
    label = "rental" if transaction == "rent" else "home"
    plural = "" if len(listings) == 1 else "s"
    lines = [f"<b>{len(listings)} new {label}{plural} match your search</b>"]
    for item in listings[:MAX_LISTED]:
        place = item.get("address") or item.get("city") or item.get("postcode") or item.get("source", "")
        line = f"• {html.escape(str(place))} — {html.escape(_price(item, transaction))}"
        if item.get("url"):
            line += f'\n  <a href="{html.escape(item["url"], quote=True)}">Open listing</a>'
        lines.append(line)
    if len(listings) > MAX_LISTED:
        lines.append(f"…and {len(listings) - MAX_LISTED} more in Immowbot.")
    return "\n".join(lines)


def telegram_configured():
    return bool(os.getenv("TELEGRAM_BOT_TOKEN"))


def send_telegram(chat_id, text):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token or not chat_id:
        return False
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=15,
        )
        return response.ok
    except requests.RequestException:
        # Never log the exception text: it contains the bot URL and token.
        log.warning("Telegram request failed")
        return False


def notify_run_completed(store, user_id, transaction, run_id):
    """Create in-app alerts and send Telegram for listings first seen in this run."""
    run = store.get_run(run_id)
    if not run or run["status"] not in ("ok", "partial"):
        return 0
    search = store.get_search(run["search_id"])
    listings = matching_new_listings(store, user_id, run_id, transaction, search["config"])
    if not listings:
        return 0
    message = "New rental matches your search" if transaction == "rent" else "New listing matches your search"
    store.add_alerts(user_id, [
        (item["source"], item["source_listing_id"], "new", message, item.get("url"))
        for item in listings
    ])
    chat_id = store.get_telegram_chat_id(user_id)
    if chat_id:
        send_telegram(chat_id, telegram_message(listings, transaction))
    return len(listings)


class AutomationScheduler:
    """Checks every minute for due automatic searches and queues them."""

    def __init__(self, get_store, submit, interval_seconds=60):
        self._get_store = get_store
        self._submit = submit
        self._interval = interval_seconds
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        while not self._stop.wait(self._interval):
            try:
                self.run_due()
            except Exception:
                log.exception("Automation check failed")

    def run_due(self, now=None):
        now = now or datetime.now(timezone.utc)
        store = self._get_store()
        try:
            for item in store.enabled_automations():
                if not automation_due(now, item["last_run_at"], item["interval_days"], item["run_at"]):
                    continue
                try:
                    self._submit(item["user_id"], item["transaction_type"])
                except ValueError:
                    continue  # already queued or running; try again next minute
                store.mark_automation_run(item["user_id"], item["transaction_type"], now)
        finally:
            store.close()

import asyncio
import hashlib
import hmac
import io
import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit
from typing import Literal

import psycopg.errors
import requests
from psycopg.conninfo import conninfo_to_dict, make_conninfo

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sse_starlette.sse import EventSourceResponse

from src.buyer.property_scoring import exclusion_reasons
from src.buyer.database import load_database_settings
from src.buyer.property_store import PropertyStore
from src.buyer.runtime_settings import read_runtime_settings, write_runtime_settings
from src.buyer.search_config import (
    DEFAULT_HOME_SEARCH, DEFAULT_RENT_SEARCH, RENT_SEARCH_NAME, normalize_search_config,
)
from src.buyer.smart_lists import BUILTIN_SMART_LISTS, explain_rule_match, matches_rule
from src.buyer.change_tracking import diff_versions
from src.buyer.duplicate_detection import duplicate_groups
from src.buyer.collection_runner import CollectionQueue
from src.buyer.listing_reader import read_listing_results, score_listing_context
from src.buyer import automation

SEARCH_NAME = "antwerp-home"

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

AUTH_SECRET = os.getenv("IMMOWBOT_AUTH_SECRET", "change-me-in-production")
AUTH_COOKIE = "immowbot_session"
INVITE_TOKEN = os.getenv("IMMOWBOT_INVITE_TOKEN", "")
TRUSTED_IPS = set(filter(None, os.getenv("TRUSTED_IPS", "127.0.0.1,::1").split(",")))


def _is_trusted(request):
    return request.client is not None and request.client.host in TRUSTED_IPS


def _session_token(username):
    payload = f"{username}:{int(time.time()) // 86400}"
    signature = hmac.new(AUTH_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{signature}"


def _session_username(token):
    if not token:
        return None
    try:
        username, day, signature = token.split(":", 2)
        payload = f"{username}:{day}"
        expected = hmac.new(AUTH_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if int(day) >= int(time.time()) // 86400 - 1 and hmac.compare_digest(signature, expected):
            return username
        return None
    except (ValueError, TypeError):
        return None


def get_store():
    settings = load_database_settings()
    return PropertyStore(settings.dsn)


def _runtime_jobs_active():
    return _collections.busy() or bool(_state.get("translation"))


def _ollama_configuration(body):
    base_url = str(body.get("base_url") or "").strip().rstrip("/")
    model = str(body.get("model") or "").strip()
    parsed = urlsplit(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(400, "Ollama endpoint must be an HTTP or HTTPS URL without credentials")
    if not model or len(model) > 200:
        raise HTTPException(400, "Ollama model is required")
    return {"base_url": base_url, "model": model}


def _database_form(settings):
    values = conninfo_to_dict(settings.dsn)
    return {
        "mode": settings.mode,
        "host": values.get("host", ""),
        "port": values.get("port", "5432"),
        "dbname": values.get("dbname", ""),
        "user": values.get("user", ""),
        "password_configured": bool(values.get("password")),
        "sslmode": values.get("sslmode", ""),
        "sslrootcert": values.get("sslrootcert", ""),
    }


def _database_configuration(body, current_settings):
    if not isinstance(body, dict):
        raise HTTPException(400, "Database settings must be an object")
    mode = str(body.get("mode") or "").strip()
    if mode not in {"local", "remote"}:
        raise HTTPException(400, "Database mode must be local or remote")
    current_values = conninfo_to_dict(current_settings.dsn)
    values = {}
    for field in ("host", "port", "dbname", "user", "sslmode", "sslrootcert"):
        value = body.get(field)
        if value in (None, ""):
            value = current_values.get(field)
        if value not in (None, ""):
            values[field] = str(value).strip()
    password = body.get("password")
    if password in (None, ""):
        password = current_values.get("password")
    if password:
        values["password"] = str(password)
    if "host" not in values or "dbname" not in values or "user" not in values:
        raise HTTPException(400, "Database host, name, and user are required")
    try:
        port = int(values.get("port", "5432"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Database port must be a number")
    if not 1 <= port <= 65535:
        raise HTTPException(400, "Database port must be between 1 and 65535")
    values["port"] = str(port)
    try:
        candidate = load_database_settings({"DATABASE_MODE": mode, "DATABASE_DSN": make_conninfo(**values)})
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return candidate


def _validate_database_target(settings, username):
    store = None
    try:
        store = PropertyStore(settings.dsn)
        tables = store.connection.execute(
            "SELECT to_regclass('public.users') AS users, to_regclass('public.searches') AS searches, to_regclass('public.listings') AS listings, to_regclass('public.schema_migrations') AS schema_migrations"
        ).fetchone()
        if not all(tables.values()):
            raise HTTPException(400, "Database is missing the Immowbot schema")
        admin = store.get_user_by_username(username)
        if not admin or not admin.get("is_admin"):
            raise HTTPException(400, "Database must contain this admin account")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Could not connect to the database or validate its Immowbot schema")
    finally:
        if store:
            store.close()


def _test_ollama(configuration):
    try:
        response = requests.get(f"{configuration['base_url']}/api/tags", timeout=8)
        response.raise_for_status()
        models = response.json().get("models", [])
    except Exception:
        raise HTTPException(502, "Could not connect to the Ollama endpoint")
    model_names = {str(model.get("name", "")) for model in models if isinstance(model, dict)}
    return {"ok": True, "model_available": configuration["model"] in model_names, "models": sorted(model_names)}


@app.get("/api/settings")
def get_runtime_settings(request: Request):
    _require_admin(request)
    stored = read_runtime_settings()
    ollama = stored.get("ollama") or {}
    database = load_database_settings()
    return {
        "ollama": {
            "base_url": ollama.get("base_url") or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            "model": ollama.get("model") or os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b-instruct-q5_0"),
        },
        "database": _database_form(database),
        "active_jobs": _runtime_jobs_active(),
    }


@app.post("/api/settings/test-ollama")
def test_ollama_settings(request: Request, body: dict):
    _require_admin(request)
    return _test_ollama(_ollama_configuration(body))


@app.post("/api/settings/test-database")
def test_database_settings(request: Request, body: dict):
    user = _require_admin(request)
    candidate = _database_configuration(body, load_database_settings())
    _validate_database_target(candidate, user["username"])
    return {"ok": True}


@app.put("/api/settings")
def update_runtime_settings(request: Request, body: dict):
    user = _require_admin(request)
    if not isinstance(body, dict):
        raise HTTPException(400, "Settings must be an object")
    if _runtime_jobs_active():
        raise HTTPException(409, "Settings cannot be changed while collection or translation is running")
    stored = read_runtime_settings()
    if "ollama" in body:
        if not isinstance(body["ollama"], dict):
            raise HTTPException(400, "Ollama settings must be an object")
        stored["ollama"] = _ollama_configuration(body["ollama"])
    database_changed = False
    if "database" in body:
        current_database = load_database_settings()
        candidate = _database_configuration(body["database"], current_database)
        database_changed = candidate.mode != current_database.mode or conninfo_to_dict(candidate.dsn) != conninfo_to_dict(current_database.dsn)
        if database_changed:
            _validate_database_target(candidate, user["username"])
        stored["database"] = {"mode": candidate.mode, "dsn": candidate.dsn}
    write_runtime_settings(stored)
    return {"ok": True, "database_changed": database_changed}


def _get_current_user(request):
    username = _session_username(request.cookies.get(AUTH_COOKIE))
    if not username and _is_trusted(request):
        username = "ampleyan"
    if not username:
        return None
    store = get_store()
    try:
        return store.get_user_by_username(username)
    finally:
        store.close()


def _require_current_user(request):
    user = _get_current_user(request)
    if not user:
        raise HTTPException(401, "Authentication required")
    return user


def _require_admin(request):
    user = _require_current_user(request)
    if not user["is_admin"]:
        raise HTTPException(403, "Admin access required")
    return user


@app.middleware("http")
async def require_login(request: Request, call_next):
    public = {"/api/auth/login", "/api/auth/login-trusted", "/api/auth/trusted", "/api/auth/me", "/api/health"}
    if request.url.path.startswith("/api/") and request.url.path not in public and not request.url.path.startswith("/api/register/"):
        if not _session_username(request.cookies.get(AUTH_COOKIE)) and not _is_trusted(request):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
    response = await call_next(request)
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        response.headers["Cache-Control"] = "no-store"
    return response


APP_VERSION = os.getenv("APP_VERSION", "")
if not APP_VERSION or APP_VERSION == "dev":
    try:
        with open(os.path.join(os.path.dirname(__file__), "../../VERSION")) as f:
            APP_VERSION = f.read().strip()
    except Exception:
        APP_VERSION = "dev"


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": APP_VERSION, "revision": os.getenv("APP_REVISION") or None}


@app.post("/api/auth/login")
async def login(body: dict):
    username = str(body.get("username") or "")
    password = str(body.get("password") or "")
    store = get_store()
    try:
        user = store.authenticate_user(username, password)
    finally:
        store.close()
    if not user:
        raise HTTPException(401, "Invalid username or password")
    response = JSONResponse({"username": user["username"], "is_admin": bool(user["is_admin"])})
    response.set_cookie(AUTH_COOKIE, _session_token(user["username"]), httponly=True, samesite="lax", secure=False, max_age=172800)
    return response


@app.get("/api/auth/me")
async def auth_me(request: Request):
    user = _get_current_user(request)
    if not user:
        raise HTTPException(401, "Authentication required")
    return {"username": user["username"], "is_admin": bool(user["is_admin"])}


@app.post("/api/auth/logout")
async def logout():
    response = JSONResponse({"ok": True})
    response.delete_cookie(AUTH_COOKIE)
    return response


@app.get("/api/auth/trusted")
async def check_trusted(request: Request):
    return {"trusted": _is_trusted(request)}


@app.post("/api/auth/login-trusted")
async def login_trusted(request: Request):
    if not _is_trusted(request):
        raise HTTPException(403, "Not a trusted IP address")
    store = get_store()
    try:
        user = store.get_user_by_username("ampleyan")
    finally:
        store.close()
    if not user:
        raise HTTPException(404, "User not found")
    response = JSONResponse({"username": user["username"], "is_admin": bool(user["is_admin"])})
    response.set_cookie(AUTH_COOKIE, _session_token(user["username"]), httponly=True, samesite="lax", secure=False, max_age=172800)
    return response


@app.get("/api/register/{token}")
async def check_invite(token: str):
    if not INVITE_TOKEN or not hmac.compare_digest(token, INVITE_TOKEN):
        raise HTTPException(403, "Invalid invite link")
    return {"valid": True}


@app.post("/api/register/{token}")
async def register(token: str, body: dict):
    if not INVITE_TOKEN or not hmac.compare_digest(token, INVITE_TOKEN):
        raise HTTPException(403, "Invalid invite link")
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    if not username or len(username) < 3 or " " in username:
        raise HTTPException(400, "Username must be at least 3 characters with no spaces")
    if len(password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    store = get_store()
    try:
        try:
            user_id = store.create_user(username, password, is_admin=False)
        except Exception:
            raise HTTPException(409, "Username already taken")
        user = store.get_user_by_id(user_id)
    finally:
        store.close()
    response = JSONResponse({"username": user["username"], "is_admin": False})
    response.set_cookie(AUTH_COOKIE, _session_token(user["username"]), httponly=True, samesite="lax", secure=False, max_age=172800)
    return response


_state = {"search_ids": {}, "translation": None}
_collections = CollectionQueue()


def _translation_state(user_id, collection=None):
    standalone = _state.get("translation")
    t = collection or (standalone if standalone and standalone["user_id"] == user_id else None)
    if not t:
        return {"translating": False}
    return {
        "translating": True,
        "translation_done": t["done"],
        "translation_total": t["total"],
        "translation_current": t.get("current", ""),
        "translation_current_address": t.get("current_address", ""),
        "translation_current_score": t.get("current_score"),
    }


def _get_or_init_search_id(store, user_id):
    if user_id in _state["search_ids"]:
        return _state["search_ids"][user_id]
    existing = store.get_search_by_name(user_id, SEARCH_NAME)
    if existing:
        config = {**DEFAULT_HOME_SEARCH, **existing["config"]}
        sid = store.save_search(user_id, SEARCH_NAME, existing["purpose"], config)
    else:
        sid = store.save_search(user_id, SEARCH_NAME, "home", DEFAULT_HOME_SEARCH)
    store.ensure_builtin_smart_lists(user_id, BUILTIN_SMART_LISTS)
    _state["search_ids"][user_id] = sid
    return sid


def _search_id_for_transaction(store, user_id, transaction):
    if transaction == "sale":
        return _get_or_init_search_id(store, user_id)
    existing = store.get_search_by_name(user_id, RENT_SEARCH_NAME)
    if existing:
        return existing["id"]
    return store.save_search(user_id, RENT_SEARCH_NAME, "home", DEFAULT_RENT_SEARCH)


@app.on_event("startup")
def startup():
    store = get_store()
    try:
        for user in store.list_users():
            _get_or_init_search_id(store, user["id"])
    finally:
        store.close()
    if os.getenv("IMMOWBOT_DISABLE_AUTOMATION") != "1":
        automation.AutomationScheduler(get_store, _queue_automatic_search).start()


@app.get("/api/users")
def list_users(request: Request):
    _require_admin(request)
    store = get_store()
    try:
        return store.list_users()
    finally:
        store.close()


@app.post("/api/users")
def create_user(request: Request, body: dict):
    _require_admin(request)
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    is_admin = bool(body.get("is_admin", False))
    if len(username) < 3 or any(char.isspace() for char in username):
        raise HTTPException(400, "Username must be at least 3 characters with no spaces")
    if len(password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    store = get_store()
    try:
        try:
            user_id = store.create_user(username, password, is_admin)
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "username already exists")
        _get_or_init_search_id(store, user_id)
        return {"id": user_id, "username": username, "is_admin": is_admin}
    finally:
        store.close()


@app.put("/api/users/me/password")
def change_password(request: Request, body: dict):
    user = _require_current_user(request)
    current_password = str(body.get("current_password") or "")
    new_password = str(body.get("new_password") or "")
    if len(new_password) < 8:
        raise HTTPException(400, "New password must be at least 8 characters")
    store = get_store()
    try:
        if not store.authenticate_user(user["username"], current_password):
            raise HTTPException(403, "Current password is incorrect")
        store.update_user_password(user["id"], new_password)
        return {"ok": True}
    finally:
        store.close()


@app.delete("/api/users/{target_user_id}")
def delete_user(request: Request, target_user_id: int):
    current = _require_admin(request)
    if current["id"] == target_user_id:
        raise HTTPException(400, "cannot delete your own account")
    store = get_store()
    try:
        store.delete_user(target_user_id)
        _state["search_ids"].pop(target_user_id, None)
        return {"ok": True}
    finally:
        store.close()


@app.get("/api/listings")
def get_listings(request: Request, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        search_id = _search_id_for_transaction(store, user_id, transaction)
        return read_listing_results(store, user_id, search_id, transaction_type=transaction)
    finally:
        store.close()


@app.post("/api/listings/batch")
def get_listings_batch(request: Request, body: dict, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        ids = set()
        for item in (body.get("ids") or []):
            if item.get("source") and item.get("source_listing_id"):
                ids.add((item["source"], str(item["source_listing_id"])))
        if not ids:
            return []
        search_id = _search_id_for_transaction(store, user_id, transaction)
        return read_listing_results(store, user_id, search_id, selected_keys=ids, transaction_type=transaction)
    finally:
        store.close()


@app.get("/api/config")
def get_config(request: Request, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    store = get_store()
    try:
        search_id = _search_id_for_transaction(store, user["id"], transaction)
        return store.get_search(search_id)["config"]
    finally:
        store.close()


@app.put("/api/config")
def update_config(request: Request, body: dict, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        search_id = _search_id_for_transaction(store, user_id, transaction)
        current = store.get_search(search_id)["config"]
        merged = {**current, **body}
        try:
            normalized = normalize_search_config(merged)
            if transaction == "rent" and normalized["max_pages"] > 10:
                raise ValueError("Rent searches allow up to 10 pages per source")
        except (ValueError, TypeError) as exc:
            raise HTTPException(400, str(exc))
        name = RENT_SEARCH_NAME if transaction == "rent" else SEARCH_NAME
        new_id = store.save_search(user_id, name, "home", merged)
        if transaction == "sale":
            _state["search_ids"][user_id] = new_id
        return store.get_search(new_id)["config"]
    finally:
        store.close()


@app.get("/api/runs")
def get_runs(request: Request, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    store = get_store()
    try:
        search_id = _search_id_for_transaction(store, user["id"], transaction)
        return store.get_runs_with_sources(search_id, limit=20)
    finally:
        store.close()


def _collection_progress(user_id, transaction):
    snapshot = _collections.snapshot(user_id, transaction)
    if snapshot is None:
        snapshot = {"alive": False, "queued": False, "phase": "idle", "transaction": transaction}
    translation = _translation_state(user_id, snapshot.pop("translation", None))
    if translation["translating"] and snapshot["alive"]:
        snapshot["phase"] = "translation"
    elif not snapshot["alive"] and not snapshot["queued"] and snapshot.get("status"):
        snapshot["phase"] = {"ok": "completed", "partial": "completed",
                             "cancelled": "cancelled"}.get(snapshot["status"], "error")
    started_at = snapshot.get("started_at")
    if started_at:
        snapshot["elapsed_seconds"] = max(0, round((snapshot.pop("finished_at") or time.time()) - started_at))
    return {**snapshot, **translation}


@app.get("/api/runs/progress")
def get_run_progress(request: Request, transaction: Literal["sale", "rent"] = "sale"):
    return _collection_progress(_require_current_user(request)["id"], transaction)


@app.get("/api/runs/stream")
async def stream_progress(request: Request, transaction: Literal["sale", "rent"] = "sale"):
    user_id = _require_current_user(request)["id"]

    async def generator():
        while True:
            yield {"data": json.dumps(_collection_progress(user_id, transaction))}
            await asyncio.sleep(0.8)

    return EventSourceResponse(generator())


@app.delete("/api/runs/active")
def cancel_run(request: Request, transaction: Literal["sale", "rent"] = "sale"):
    return {"ok": _collections.cancel(_require_current_user(request)["id"], transaction)}


def _queue_search(user_id, search_id, transaction, selections=None, notify=False):
    try:
        return _collections.submit(
            user_id, load_database_settings().dsn, search_id, transaction, selections,
            on_complete=_notify_when_complete if notify else None,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


def _notify_when_complete(job):
    store = get_store()
    try:
        automation.notify_run_completed(store, job["user_id"], job["transaction"], job["run_id"])
    finally:
        store.close()


def _queue_automatic_search(user_id, transaction):
    store = get_store()
    try:
        search_id = _search_id_for_transaction(store, user_id, transaction)
    finally:
        store.close()
    try:
        _queue_search(user_id, search_id, transaction, notify=True)
    except HTTPException as exc:  # already queued or running; the scheduler retries
        raise ValueError(exc.detail) from exc


def _automation_view(item):
    last = item["last_run_at"]
    upcoming = automation.next_run_at(datetime.now(timezone.utc), last, item["interval_days"], item["run_at"]) if item["enabled"] else None
    return {
        "enabled": item["enabled"], "interval_days": item["interval_days"], "run_at": item["run_at"],
        "last_run_at": last.isoformat() if last else None,
        "next_run_at": upcoming.isoformat() if upcoming else None,
    }


@app.get("/api/automation")
def get_automation(request: Request, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    store = get_store()
    try:
        return _automation_view(store.get_automation(user["id"], transaction))
    finally:
        store.close()


@app.put("/api/automation")
def update_automation(request: Request, body: dict, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    try:
        enabled, interval_days, run_at = automation.validate_automation(body)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    store = get_store()
    try:
        store.save_automation(user["id"], transaction, enabled, interval_days, run_at)
        return {"enabled": enabled, "interval_days": interval_days, "run_at": run_at}
    finally:
        store.close()


@app.get("/api/notifications")
def get_notifications(request: Request):
    user = _require_current_user(request)
    store = get_store()
    try:
        return {
            "telegram_available": automation.telegram_configured(),
            "telegram_chat_id": store.get_telegram_chat_id(user["id"]) or "",
        }
    finally:
        store.close()


@app.put("/api/notifications")
def update_notifications(request: Request, body: dict):
    user = _require_current_user(request)
    chat_id = str(body.get("telegram_chat_id") or "").strip()
    if chat_id and not re.fullmatch(r"-?[0-9]{5,20}", chat_id):
        raise HTTPException(400, "Telegram chat ID is a number such as 123456789")
    store = get_store()
    try:
        store.set_telegram_chat_id(user["id"], chat_id)
        return {"telegram_chat_id": chat_id}
    finally:
        store.close()


@app.post("/api/notifications/test")
def test_notifications(request: Request):
    user = _require_current_user(request)
    if not automation.telegram_configured():
        raise HTTPException(400, "Telegram is not configured on this server")
    store = get_store()
    try:
        chat_id = store.get_telegram_chat_id(user["id"])
    finally:
        store.close()
    if not chat_id:
        raise HTTPException(400, "Save your Telegram chat ID first")
    if not automation.send_telegram(chat_id, "Immowbot test: you will get new-match alerts here."):
        raise HTTPException(502, "Telegram rejected the message. Check the chat ID and that you started the bot.")
    return {"ok": True}


@app.post("/api/runs")
def start_run(request: Request, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        search_id = _search_id_for_transaction(store, user_id, transaction)
    finally:
        store.close()

    started_at = _queue_search(user_id, search_id, transaction)
    return {"ok": True, "started_at": started_at, "progress": _collection_progress(user_id, transaction)}


@app.post("/api/runs/selected")
def start_selected_run(request: Request, body: dict, transaction: Literal["sale", "rent"] = "sale"):
    user = _require_current_user(request)
    user_id = user["id"]
    requested = body.get("listings")
    if not isinstance(requested, list) or not requested or len(requested) > 100:
        raise HTTPException(400, "one to one hundred listings are required")
    store = get_store()
    try:
        search_id = _search_id_for_transaction(store, user_id, transaction)
        available = {
            (listing.get("source"), str(listing.get("source_listing_id"))): listing
            for listing in store.latest_listings(transaction, user_id)
        }
        selections = []
        seen = set()
        for item in requested:
            if not isinstance(item, dict):
                continue
            key = (item.get("source"), str(item.get("source_listing_id", "")))
            listing = available.get(key)
            if listing and key not in seen and listing.get("url"):
                selections.append({"source": key[0], "source_listing_id": key[1], "url": listing["url"]})
                seen.add(key)
        if not selections:
            raise HTTPException(400, "no valid stored listings were selected")
    finally:
        store.close()

    started_at = _queue_search(user_id, search_id, transaction, selections)
    return {"ok": True, "started_at": started_at, "selected": len(selections)}


@app.get("/api/runs/{run_id}/listings")
def get_run_listings(request: Request, run_id: int):
    user = _require_current_user(request)
    store = get_store()
    try:
        return store.listings_for_run(run_id, user["id"])
    finally:
        store.close()


@app.get("/api/lists")
def get_lists(request: Request):
    user = _require_current_user(request)
    store = get_store()
    try:
        return store.get_lists(user["id"])
    finally:
        store.close()


@app.post("/api/lists")
def create_list(request: Request, body: dict):
    user = _require_current_user(request)
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "name required")
    store = get_store()
    try:
        list_id = store.create_list(user["id"], name)
        return {"id": list_id, "name": name}
    finally:
        store.close()


@app.delete("/api/lists/{list_id}")
def delete_list(request: Request, list_id: int):
    user = _require_current_user(request)
    store = get_store()
    try:
        store.delete_list(user["id"], list_id)
        return {"ok": True}
    finally:
        store.close()


@app.get("/api/lists/{list_id}/items")
def get_list_items(request: Request, list_id: int):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        list_items = store.get_list_items(user_id, list_id)
        enriched = []
        for transaction in ("sale", "rent"):
            subset = [item for item in list_items if item.get("transaction_type") == transaction]
            if not subset:
                continue
            search_id = _search_id_for_transaction(store, user_id, transaction)
            config = store.get_search(search_id)["config"]
            market_pool = store.latest_listings(transaction, user_id)
            for listing in score_listing_context(subset, config, transaction, market_pool=market_pool):
                workflow = store.get_workflow(user_id, listing.get("source", ""), listing.get("source_listing_id", ""))
                listing["_workflow"] = workflow
                enriched.append(listing)
        return enriched
    finally:
        store.close()


@app.post("/api/lists/{list_id}/items")
def add_to_list(request: Request, list_id: int, body: dict):
    user = _require_current_user(request)
    source = body.get("source", "")
    sid = str(body.get("source_listing_id", ""))
    if not source or not sid:
        raise HTTPException(400, "source and source_listing_id required")
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, sid)
        try:
            store.add_to_list(user["id"], list_id, source, sid)
        except ValueError as exc:
            raise HTTPException(404, str(exc))
        return {"ok": True}
    finally:
        store.close()


@app.delete("/api/lists/{list_id}/items/{source}/{source_listing_id}")
def remove_from_list(request: Request, list_id: int, source: str, source_listing_id: str):
    user = _require_current_user(request)
    store = get_store()
    try:
        try:
            store.remove_from_list(user["id"], list_id, source, source_listing_id)
        except ValueError as exc:
            raise HTTPException(404, str(exc))
        return {"ok": True}
    finally:
        store.close()


def _require_listing_result(store, user_id, source, source_listing_id):
    if not store.has_listing_result(user_id, source, source_listing_id):
        raise HTTPException(404, "Listing not found in your results")


@app.get("/api/notes/{source}/{source_listing_id}")
def get_note(request: Request, source: str, source_listing_id: str):
    user = _require_current_user(request)
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, source_listing_id)
        return {"note": store.get_note(user["id"], source, source_listing_id)}
    finally:
        store.close()


@app.put("/api/notes/{source}/{source_listing_id}")
def save_note(request: Request, source: str, source_listing_id: str, body: dict):
    user = _require_current_user(request)
    note = body.get("note", "")
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, source_listing_id)
        store.save_note(user["id"], source, source_listing_id, note)
        return {"ok": True}
    finally:
        store.close()


TRANSLATE_WORKERS = 5


def _run_parallel_translations(items, get_item_meta, translate_one):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    lock = threading.Lock()
    state = _state["translation"]

    def task(item):
        sid, source, address = get_item_meta(item)
        s = get_store()
        try:
            with lock:
                state["current"] = sid
                state["current_address"] = address
            translate_one(s, source, sid)
            with lock:
                state["done"] += 1
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=TRANSLATE_WORKERS) as pool:
        futures = {pool.submit(task, item): item for item in items}
        for f in as_completed(futures):
            try:
                f.result()
            except Exception as exc:
                print(f"[translate] task failed: {exc}")


@app.post("/api/translate/selected")
def translate_selected(request: Request, body: dict):
    user = _require_current_user(request)
    listings = body.get("listings") or []
    if not listings:
        raise HTTPException(400, "no listings provided")
    if _state.get("translation"):
        raise HTTPException(409, "translation already running")

    store = get_store()
    try:
        for item in listings:
            _require_listing_result(store, user["id"], item.get("source", ""), item.get("source_listing_id", ""))
    finally:
        store.close()

    def _worker():
        from src.buyer.collector import translate_listing
        _state["translation"] = {"user_id": user["id"], "total": len(listings), "done": 0, "current": "", "current_address": "", "current_score": None}
        try:
            def meta(item):
                sid = str(item.get("source_listing_id", ""))
                return sid, item.get("source", ""), sid
            _run_parallel_translations(listings, meta, translate_listing)
        finally:
            _state["translation"] = None

    threading.Thread(target=_worker, daemon=True).start()
    return {"ok": True, "count": len(listings)}


@app.post("/api/translate/stale")
def translate_stale(request: Request):
    user = _require_current_user(request)
    from src.buyer.collector import translate_listing, _needs_translation
    if _state.get("translation"):
        raise HTTPException(409, "translation already running")

    store = get_store()
    try:
        all_listings = store.latest_listings("sale", user["id"]) + store.latest_listings("rent", user["id"])
        stale = [l for l in all_listings if _needs_translation(l)]
    finally:
        store.close()

    if not stale:
        return {"ok": True, "count": 0}

    def _worker():
        _state["translation"] = {"user_id": user["id"], "total": len(stale), "done": 0, "current": "", "current_address": "", "current_score": None}
        try:
            def meta(l):
                sid = str(l.get("source_listing_id", ""))
                address = l.get("address") or l.get("location") or sid
                return sid, l.get("source", ""), address
            _run_parallel_translations(stale, meta, translate_listing)
        finally:
            _state["translation"] = None

    threading.Thread(target=_worker, daemon=True).start()
    return {"ok": True, "count": len(stale)}


@app.get("/api/translate/stale")
def list_stale(request: Request):
    user = _require_current_user(request)
    from src.buyer.collector import _needs_translation
    store = get_store()
    try:
        all_listings = store.latest_listings("sale", user["id"]) + store.latest_listings("rent", user["id"])
        stale = [
            {"source": l.get("source"), "source_listing_id": l.get("source_listing_id"), "url": l.get("url")}
            for l in all_listings if _needs_translation(l)
        ]
    finally:
        store.close()
    return {"count": len(stale), "listings": stale}


@app.get("/api/workflow/{source}/{source_listing_id}")
def get_workflow(request: Request, source: str, source_listing_id: str):
    user = _require_current_user(request)
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, source_listing_id)
        return store.get_workflow(user["id"], source, source_listing_id)
    finally:
        store.close()


@app.put("/api/workflow/{source}/{source_listing_id}")
def save_workflow(request: Request, source: str, source_listing_id: str, body: dict):
    user = _require_current_user(request)
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, source_listing_id)
        try:
            return store.save_workflow(user["id"], source, source_listing_id, body)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    finally:
        store.close()


@app.get("/api/interactions/{source}/{source_listing_id}")
def get_interactions(request: Request, source: str, source_listing_id: str):
    user = _require_current_user(request)
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, source_listing_id)
        return store.get_interactions(user["id"], source, source_listing_id)
    finally:
        store.close()


@app.post("/api/interactions/{source}/{source_listing_id}")
def add_interaction(request: Request, source: str, source_listing_id: str, body: dict):
    user = _require_current_user(request)
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, source_listing_id)
        try:
            return store.add_interaction(user["id"], source, source_listing_id, body.get("kind", ""), body.get("note", ""), body.get("occurred_at"), body.get("next_follow_up_date"))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    finally:
        store.close()


@app.delete("/api/listings/{source}/{source_listing_id}")
def delete_listing(request: Request, source: str, source_listing_id: str):
    user = _require_current_user(request)
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, source_listing_id)
        store.hide_listing_result(user["id"], source, source_listing_id)
        return {"ok": True}
    finally:
        store.close()


@app.get("/api/changes/{source}/{source_listing_id}")
def get_listing_changes(request: Request, source: str, source_listing_id: str):
    user = _require_current_user(request)
    store = get_store()
    try:
        _require_listing_result(store, user["id"], source, source_listing_id)
        history = store.listing_history(source, source_listing_id)
        changes = []
        for index in range(1, len(history)):
            for change in diff_versions(history[index - 1]["payload"], history[index]["payload"]):
                changes.append({**change, "observed_at": history[index]["observed_at"]})
        return {"history": history, "changes": changes}
    finally:
        store.close()


@app.get("/api/duplicates")
def get_duplicates(request: Request):
    user = _require_current_user(request)
    store = get_store()
    try:
        return duplicate_groups(store.latest_listings("sale", user["id"]))
    finally:
        store.close()


@app.post("/api/duplicates/merge")
def merge_duplicates(request: Request, body: dict):
    user = _require_current_user(request)
    keep = body.get("keep") or {}
    remove = body.get("remove") or []
    if not keep.get("source") or not keep.get("source_listing_id") or not isinstance(remove, list):
        raise HTTPException(400, "keep and remove are required")
    keep_key = (str(keep["source"]), str(keep["source_listing_id"]))
    remove_keys = {(str(item.get("source")), str(item.get("source_listing_id"))) for item in remove if item.get("source") and item.get("source_listing_id")}
    if keep_key in remove_keys:
        raise HTTPException(400, "the kept listing cannot also be removed")
    store = get_store()
    try:
        for key in remove_keys | {keep_key}:
            _require_listing_result(store, user["id"], *key)
        for key in remove_keys:
            store.hide_listing_result(user["id"], *key)
        return {"ok": True, "removed": len(remove_keys)}
    finally:
        store.close()


def _refresh_alerts(store, user_id):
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
                if change["change_type"] in ("price_reduction", "photos_added"):
                    pending_alerts.append((
                        source, source_listing_id, change["change_type"],
                        "Price reduced" if change["change_type"] == "price_reduction" else "New photos added",
                        change_row["url"],
                    ))
    store.add_alerts(user_id, pending_alerts)


def _brief_counts(store, user_id, transaction, config, alert_rows):
    changed_keys = {
        (row["source"], str(row["source_listing_id"]))
        for row in alert_rows
        if row["kind"] in ("price_reduction", "photos_added")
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
        if age is not None and 0 <= age <= 24 * 60 * 60:
            counts["new_count"] += 1
        if row["next_follow_up_date"]:
            counts["follow_up_count"] += 1
        if not str(row["note"] or "").strip() and row["workflow_status"] in (None, "New"):
            counts["review_count"] += 1
        if (row["source"], str(row["source_listing_id"])) in changed_keys:
            counts["changed_count"] += 1
    return counts


@app.get("/api/brief")
def get_brief(request: Request):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        search_id = _get_or_init_search_id(store, user_id)
        config = store.get_search(search_id)["config"]
        _refresh_alerts(store, user_id)
        alert_rows = store.get_alert_summary_rows(user_id)
        counts = _brief_counts(store, user_id, "sale", config, alert_rows)
        counts["unread_alert_count"] = sum(row["read_at"] is None for row in alert_rows)
        return counts
    finally:
        store.close()


def _last_run_summary(store, user_id, transaction, search_id, config):
    runs = store.get_runs_with_sources(search_id, limit=1)
    run = runs[0] if runs else None
    if not run or run["status"] not in ("ok", "partial", "cancelled", "error"):
        return None
    new_matches = None
    if run["status"] in ("ok", "partial"):
        new_matches = len(automation.matching_new_listings(store, user_id, run["id"], transaction, config))
    finished = run["completed_at"] or run["started_at"]
    return {"status": run["status"], "finished_at": finished.isoformat() if finished else None, "new_matches": new_matches}


@app.get("/api/today")
def get_today(request: Request):
    """One inbox for both workspaces: counts, unread alerts, and the automatic-search schedule."""
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        _refresh_alerts(store, user_id)
        alert_rows = store.get_alert_summary_rows(user_id)
        workspaces = {}
        for transaction in ("sale", "rent"):
            search_id = _search_id_for_transaction(store, user_id, transaction)
            config = store.get_search(search_id)["config"]
            workspaces[transaction] = {
                **_brief_counts(store, user_id, transaction, config, alert_rows),
                "automation": _automation_view(store.get_automation(user_id, transaction)),
                "last_run": _last_run_summary(store, user_id, transaction, search_id, config),
            }
        return {"unread_alert_count": sum(row["read_at"] is None for row in alert_rows), "workspaces": workspaces}
    finally:
        store.close()


@app.get("/api/alerts")
def get_alerts(request: Request):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        _refresh_alerts(store, user_id)
        return store.get_alerts(user_id)
    finally:
        store.close()


@app.get("/api/alerts/summary")
def get_alert_summary(request: Request):
    user = _require_current_user(request)
    store = get_store()
    try:
        _refresh_alerts(store, user["id"])
        rows = store.get_alert_summary_rows(user["id"])
        return {"unread_alert_count": sum(row["read_at"] is None for row in rows)}
    finally:
        store.close()


@app.post("/api/alerts/{alert_id}/read")
def mark_alert_read(request: Request, alert_id: int):
    user = _require_current_user(request)
    store = get_store()
    try:
        store.mark_alert_read(user["id"], alert_id)
        return {"ok": True}
    finally:
        store.close()


@app.delete("/api/alerts")
def clear_alerts(request: Request):
    user = _require_current_user(request)
    store = get_store()
    try:
        store.clear_alerts(user["id"])
        return {"ok": True}
    finally:
        store.close()


def _smart_listing_results(store, user_id, rule):
    search_id = _get_or_init_search_id(store, user_id)
    config = store.get_search(search_id)["config"]
    needs_rating = rule and rule.get("rating_min") is not None
    listings = store.latest_listings("sale", user_id)
    results = []
    for listing in score_listing_context(listings, config, "sale", market_pool=listings):
        score = listing["_score"]
        purchase = listing["_purchase_estimate"]
        workflow = store.get_workflow(user_id, listing.get("source", ""), listing.get("source_listing_id", "")) if needs_rating else None
        rating = (workflow or {}).get("rating")
        if matches_rule(listing, rule, score, purchase, rating=rating):
            if not needs_rating:
                workflow = store.get_workflow(user_id, listing.get("source", ""), listing.get("source_listing_id", ""))
            results.append({**listing, "_workflow": workflow, "_smart_list_reason": explain_rule_match(listing, rule, score, purchase, rating=rating)})
    return results


@app.get("/api/smart-lists")
def get_smart_lists(request: Request):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        store.ensure_builtin_smart_lists(user_id, BUILTIN_SMART_LISTS)
        result = []
        for item in store.get_smart_lists(user_id):
            matches = _smart_listing_results(store, user_id, item["rule"]) if item["enabled"] else []
            result.append({**item, "item_count": len(matches)})
        return result
    finally:
        store.close()


@app.post("/api/smart-lists")
def create_smart_list(request: Request, body: dict):
    user = _require_current_user(request)
    try:
        name = (body.get("name") or "").strip()
        rule = body.get("rule") or {}
        store = get_store()
        try:
            list_id = store.create_smart_list(user["id"], name, rule)
            return {"id": list_id, "name": name, "rule": rule, "enabled": True, "is_system": False}
        finally:
            store.close()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "smart list name already exists")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.patch("/api/smart-lists/{list_id}")
def update_smart_list(request: Request, list_id: int, body: dict):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        current = next((x for x in store.get_smart_lists(user_id) if x["id"] == list_id), None)
        if current is None:
            raise HTTPException(404, "smart list not found")
        ok = store.update_smart_list(user_id, list_id, body.get("name", current["name"]), body.get("rule", current["rule"]), body.get("enabled", current["enabled"]))
        return {"ok": ok}
    finally:
        store.close()


@app.delete("/api/smart-lists/{list_id}")
def delete_smart_list(request: Request, list_id: int):
    user = _require_current_user(request)
    store = get_store()
    try:
        try:
            if not store.delete_smart_list(user["id"], list_id):
                raise HTTPException(404, "smart list not found")
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return {"ok": True}
    finally:
        store.close()


@app.get("/api/smart-lists/{list_id}/items")
def get_smart_list_items(request: Request, list_id: int):
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        current = next((x for x in store.get_smart_lists(user_id) if x["id"] == list_id), None)
        if current is None:
            raise HTTPException(404, "smart list not found")
        return _smart_listing_results(store, user_id, current["rule"]) if current["enabled"] else []
    finally:
        store.close()


EXPORT_STATUSES = {"Interested", "Contacted", "Visit planned", "Offer"}

@app.get("/api/export/interested")
def export_interested(request: Request):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    user = _require_current_user(request)
    user_id = user["id"]
    store = get_store()
    try:
        search_id = _get_or_init_search_id(store, user_id)
        config = store.get_search(search_id)["config"]
        listings = score_listing_context(store.latest_listings("sale", user_id), config, "sale")
        all_notes = store.get_all_notes(user_id)
        rows = []
        for listing in listings:
            src = listing.get("source", "")
            lid = str(listing.get("source_listing_id", ""))
            workflow = store.get_workflow(user_id, src, lid)
            status = (workflow or {}).get("status", "New")
            if status not in EXPORT_STATUSES:
                continue
            note = all_notes.get((src, lid), "")
            rows.append({
                "status": status,
                "price": listing.get("price"),
                "address": f"{listing.get('street', '')} {listing.get('house_number', '')}".strip(),
                "postcode": listing.get("postcode"),
                "city": listing.get("city"),
                "type": listing.get("property_type", ""),
                "surface_area": listing.get("surface_area"),
                "bedrooms": listing.get("bedrooms"),
                "epc": listing.get("epc_score"),
                "year": listing.get("construction_year"),
                "score": round(listing["_score"]) if listing["_score"] is not None else None,
                "url": listing.get("url", ""),
                "source": src,
                "agent": (workflow or {}).get("agent_name", ""),
                "agent_phone": (workflow or {}).get("agent_phone", ""),
                "agent_email": (workflow or {}).get("agent_email", ""),
                "contact_date": (workflow or {}).get("contact_date", ""),
                "follow_up": (workflow or {}).get("next_follow_up_date", ""),
                "note": note,
            })
        rows.sort(key=lambda r: (r["status"], -(r["score"] or 0)))

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Interested properties"

        headers = ["Status", "Price (€)", "Address", "Postcode", "City", "Type",
                   "Surface (m²)", "Beds", "EPC", "Year", "Score", "Source",
                   "Agent", "Phone", "Email", "Contact date", "Follow-up", "Note", "URL"]
        header_fill = PatternFill("solid", fgColor="E83E8C")
        header_font = Font(bold=True, color="FFFFFF")
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")

        status_colors = {
            "Interested": "FEF9C3",
            "Contacted": "DBEAFE",
            "Visit planned": "D1FAE5",
            "Offer": "EDE9FE",
        }
        for row_idx, r in enumerate(rows, 2):
            values = [r["status"], r["price"], r["address"], r["postcode"], r["city"],
                      r["type"], r["surface_area"], r["bedrooms"], r["epc"], r["year"],
                      r["score"], r["source"], r["agent"], r["agent_phone"],
                      r["agent_email"], r["contact_date"], r["follow_up"], r["note"], r["url"]]
            fill_color = status_colors.get(r["status"])
            for col, val in enumerate(values, 1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                if fill_color:
                    cell.fill = PatternFill("solid", fgColor=fill_color)

        col_widths = [14, 14, 28, 10, 16, 14, 12, 6, 6, 6, 8, 12, 18, 14, 26, 14, 12, 40, 50]
        for col, width in enumerate(col_widths, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = width

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        filename = f"interested_properties_{datetime.now().strftime('%Y%m%d')}.xlsx"
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    finally:
        store.close()


_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))
if os.path.isdir(_dist):
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import FileResponse

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        file_path = os.path.join(_dist, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(_dist, "index.html"))

    app.mount("/assets", StaticFiles(directory=os.path.join(_dist, "assets")), name="assets")

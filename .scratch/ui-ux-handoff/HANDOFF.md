# Handoff to Codex: Immowbot UI/UX pass and automatic search

Repo: `/home/ampleyan/Projects/immoweb` (GitHub `ampleyan/immowbot`, branch `master`). Read `AGENTS.md`/`CLAUDE.md` and `CONTEXT.md` first; use the domain terms there (Listing, Status, Triage, Map view, Marker style, Marker popup).
Production: `https://where.sweatlana.live` (kodisrv home server). Push to `master` triggers `deploy.yml` (ghcr image, then a self-hosted runner on kodisrv deploys). Last pushed commit when this was written: `a44da71`; deploy was still running.

## What was done this session (all pushed)
1. **Automatic searches + notifications** (backend): `migrations/005_search_automation.sql`, `src/buyer/automation.py`, endpoints `/api/automation`, `/api/notifications(+/test)`, `/api/today`. Scheduler thread checks every 60s; per-user Telegram chat ID; token is server env `TELEGRAM_BOT_TOKEN` (GitHub Actions secret, passed in `deploy.yml` and both compose files).
2. **Frontend navigation rework**: header (Home/Buy/Rent, Alerts with badge, Manage, account menu showing the signed-in username), mobile bottom bar, shared `SearchSettingsDialog` (tabs: Filters, Sources, Schedule and alerts), Home became "Today" (`HomeView.vue`), Telegram settings in Manage > Notifications.
3. **Spacing pass**: tokens `--page-pad`, `--space-1..4` at the end of `frontend/src/style.css`; one page title style; compact Listings control stack.
4. **Listings**: Status and Triage merged into one row (`.triage-group` inside `.status-panel`); score ring + band label + on-demand "Why N" breakdown on `PropertyCard.vue`; tablet (721-1100px) card layout stacks description/actions under photo.
5. **Map** (`MapView.vue`): photo-card markers replaced by clustered price pills; "Pills | Cards" toggle (localStorage `map-marker-style`); Cards only when <=12 listings in view, else pills plus "Zoom in to see cards"; cluster cells 64px (pills) / 150px (cards).
6. **Empty states**: Home "Get started" checklist (shown while no listings), quiet line instead of empty alerts banner; Pipeline empty message, 3x2 grid on tablet, status tabs on phone; Saved lists create row tidied.
7. Tests: fixed jsdom `localStorage`/`matchMedia` via `frontend/vitest.setup.ts`; new specs for automation, notifications, settings dialog, Home, map clustering and card mode.

## How to run and verify
```bash
cd frontend
npm run type-check
npx vitest run                                   # expect 79 passed
PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/google-chrome npx playwright test   # expect 12 passed
# backend (no pytest in .venv):
.venv/bin/python -m unittest tests.test_automation
```
Notes: e2e prints a Vue warning from the Rent view when mocks return `[]` for object endpoints; harmless. In the map e2e, the first marker click after a page scroll is swallowed (Leaflet/Playwright), so use a tall viewport.

## Open items (not done)
- **5 Postgres-backed tests in `tests/test_automation.py` have never run**: no test DB. Needs `docker-compose -f docker-compose.test.yml up -d postgres-test` (127.0.0.1:55432, DSN via `POSTGRES_TEST_DSN`, dbname must start `immowbot_test`). Port 55432 on the dev machine is an embedded Postgres from `.venv/postgres` that has no `immowbot_test` role; do not stop or modify it.
- **Verify the deploy**: `curl https://where.sweatlana.live/api/health` should show the newest revision; confirm migration 005 applied and Telegram reports configured (Manage > Notifications > "Send test message" with the user's chat ID).
- **Security follow-up for the user**: a kodisrv SSH password was shared in chat; it should be rotated and key-based login used. The Telegram bot token (`@maklerje_bot`) was also pasted in chat; consider rotating it via BotFather and updating the `TELEGRAM_BOT_TOKEN` GitHub secret.
- Not built: "Connect Telegram" button (link by messaging the bot); only manual chat-ID entry exists.
- Not visually verified on a real iPad; all screenshots were Playwright with mock data (no real photos).
- Candidates: Listings control stack is still tall (stat tiles, show-excluded, search, filters, status/triage, toolbar, map header); Export wraps to its own row at ~1280px; `Search settings` wraps on phone widths; Alerts and Manage pages were only spot-checked.

## Do not
- Run `db-push.sh` without asking. Commit `.env`, tokens or passwords. Open large `*.dump`/`*.xlsx`/`data/buyer.db` files whole.
- Add real credentials to docs; secrets live in GitHub Actions secrets and server env only.

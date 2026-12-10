# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Immowbot is a Python 3.12 property market analysis tool that scrapes Belgian real estate data from multiple Belgian websites including Immoweb.be, Immoscoop.be, and Zimmo.be. It provides comprehensive market analysis including price distributions, location comparisons, EPC energy scores, and property characteristics with LLM-powered description analysis.

## Project Structure

```
immowbot/
├── main.py                 # Main entry point and CLI interface
├── config.py              # Configuration settings
├── requirements.txt       # Python dependencies
├── src/
│   ├── __init__.py
│   ├── base_scraper.py    # Base scraper interface
│   ├── scraper_manager.py # Multi-scraper coordination
│   ├── scrapers/          # Website-specific scrapers
│   │   ├── immoweb_scraper.py    # Immoweb.be scraper
│   │   ├── immoscoop_scraper.py  # Immoscoop.be scraper
│   │   └── zimmo_scraper.py      # Zimmo.be scraper
│   ├── llm_analyzer.py    # Local LLM description analysis
│   ├── analyzer.py        # Property data analysis and statistics
│   └── exporter.py        # Excel/CSV export and visualization
└── .venv/                 # Virtual environment
```

## Development Environment

- Python version: 3.12
- Virtual environment: `.venv`
- Web scraping: Selenium WebDriver with Chrome
- Data analysis: pandas, numpy, matplotlib, seaborn
- Export formats: Excel (openpyxl), CSV
- Code formatter: Black (configured in IDE)

## Common Commands

```bash
# Activate virtual environment
# Windows:
.venv\Scripts\activate
# Unix/Mac:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# List available websites
python main.py --list-websites

# Run basic property analysis (Immoweb by default)
python main.py --max-price 230000 --min-surface 80 --epc-scores "A++,A+,A,B" --pages 5

# Scrape specific website
python main.py --website immoscoop --max-price 230000 --pages 3

# Scrape multiple websites
python main.py --websites immoweb immoscoop zimmo --max-price 230000 --pages 2

# Scrape all available websites
python main.py --website all --max-price 230000 --pages 2

# Filter by postal codes (Antwerp area) with geolocation analysis
python main.py --postal-codes "2060,2050,2140,2020,2018,2000" --max-price 230000 --pages 3 --enable-geo-analysis

# Combine all filters with LLM speed mode
python main.py --website immoweb --max-price 230000 --min-surface 80 --epc-scores "A++,A+,A,B" --postal-codes "BE-2060,BE-2050" --pages 5 --llm-speed-mode

# Scrape from specific search URL (auto-detects website)
python main.py --search-url "https://www.immoweb.be/en/search/..." --pages 3

# Multi-website scraping with no LLM for fastest processing
python main.py --websites immoweb immoscoop --max-price 230000 --pages 3 --disable-llm

# Exclude properties with current tenants (owner-occupied only)
python main.py --max-price 230000 --pages 5 --exclude-tenants

# Format code with Black
black .
```

## Key Components

Two layers: the legacy CLI (`main.py`, `src/analyzer.py`, `src/exporter.py`) and the buyer web app (`src/buyer/`), which is the active product.

- `src/buyer/api.py` - FastAPI `app` (SSE progress, auth); serves built Vue app from `frontend/dist`
- `src/buyer/collector.py`, `collection_runner.py`, `scheduler.py` - listing collection runs (incl. delta search)
- `src/buyer/property_store.py`, `database.py`, `postgres_migrations.py` - storage (Postgres, with SQLite legacy/importer)
- `src/buyer/property_scoring.py`, `smart_lists.py`, `commute.py`, `duplicate_detection.py` - scoring and filtering
- `src/scrapers/` - immoweb, immoscoop, zimmo, immovlan, realo (contract enforced by `tests/test_source_data_contract.py`, `test_portal_registry.py`)
- `frontend/` - Vue 3 + Pinia + Vite + Leaflet
- Domain terms (Listing, Passing/Excluded listing, Delta search, Map view) are defined in `CONTEXT.md`; use them.

## Dev, Test and Release Commands

```bash
# Run the buyer API locally
python -m uvicorn src.buyer.api:app --port 8000
python run_scheduler.py        # background collection scheduler
python run_dashboard.py        # Streamlit dashboard

# Python tests (unittest-style, run with pytest)
python -m pytest tests/test_translator.py -q
# Postgres tests need: docker-compose -f docker-compose.test.yml up -d postgres-test
# (127.0.0.1:55432; DSN override via POSTGRES_TEST_DSN, must be loopback + dbname immowbot_test*)

# Frontend (cd frontend)
npm run dev | npm run test:unit | npm run test:e2e | npm run type-check | npm run lint | npm run format

# Release: ./bump.sh bumps the minor in VERSION, commits and pushes
# (push to master triggers deploy.yml -> ghcr.io image)
```

## Data Fields Extracted

- Price and price per m²
- Location and postcode  
- Surface area (m²)
- EPC energy efficiency score
- Property type (house/apartment)
- Number of bedrooms
- Construction year
- Property URL

## Local Development with Prod DB

Storage is Postgres (`DATABASE_MODE`, `DATABASE_DSN` in `.env`); `data/buyer.db` is legacy SQLite, imported via `scripts/import_sqlite_to_postgres.py`.
Local: `docker-compose -f docker-compose-mac.yml up --build` -> http://localhost:666 (see `LAUNCH.md`). Prod (KODISRV) uses `docker-compose.yml`.
Migrations live in `migrations/NNN_*.sql`; apply with `scripts/migrate_postgres.py`. Keep them idempotent.
The `db-pull.sh` / `db-push.sh` flow below is the old SQLite workflow; do not run `db-push.sh` without asking.

```bash
# Pull prod DB before starting
./db-pull.sh

# Run local container (uses ./data/buyer.db)
docker-compose -f docker-compose-mac.yml up --build

# Push local DB back to prod when done
./db-push.sh
```

Requires KODISRV SMB share mounted at `/Volumes/ampleyan` (connect via Finder → Cmd+K → `smb://ampleyan@KODISRV._smb._tcp.local/ampleyan`).

The DB path can be overridden via `DB_PATH` env var if needed.

## Gotchas

- `AGENTS.md` duplicates much of this file for Codex; keep the two in sync, or point one at the other.
- `.env` and `LAUNCH.md` contain dev tokens/DSNs; never commit real credentials.
- Large data artifacts (`*.dump`, `*.xlsx`, `*.json` snapshots, `data/buyer.db`) sit in the repo root; ignore them and don't open them whole.
- Scraping needs Chromium (`CHROME_BIN`, `CHROMEDRIVER_BIN` in Docker); some portals use `undetected-chromedriver`.

## Technical Notes

- Uses Selenium with headless Chrome for robust web scraping
- Implements respectful scraping with delays between requests
- Handles data cleaning and type conversion for analysis
- Generates comprehensive Excel reports with multiple analysis sheets
- Creates matplotlib visualizations for market trends

## Agent skills

### Issue tracker

Issues and specs live in local markdown under `.scratch/<feature-slug>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, and `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Use the single-context layout: root `CONTEXT.md` and `docs/adr/`. See `docs/agents/domain.md`.

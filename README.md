# PantryBridge

> *Farm-to-pass wholesale, without the clipboard.*

PantryBridge is a B2B marketplace connecting restaurants and wholesale suppliers for catalog discovery, bulk tiered pricing, smart multi-supplier cart checkout, order fulfillment, RFQs and quotes, par lists, messaging, invoicing, and admin analytics.

## Tech Stack

- **Backend**: Python 3.12, FastAPI, Pydantic v2, stdlib `sqlite3` (WAL mode, 25 tables, 62 REST endpoints across 14 route groups)
- **Frontend**: React, Vite, TypeScript, Tailwind CSS (single-origin SPA with 9 local editorial SVG illustrations)
- **Integrations**: Swappable stdlib-only adapters (`integrations/`): `payments`, `email`, `geocoding`, `storage` — deterministic offline sandbox defaults require zero external API keys
- **Testing**: `pytest` unit tests, live FastAPI/SQLite backend tests, and Python Playwright E2E tests

## Quick Start

```bash
./start.sh
```

`start.sh` builds `frontend/dist/` if missing, creates `data/`, seeds the SQLite database when `SEED_DEMO_DATA=true` (default in sandbox mode), and starts a single-origin `uvicorn` server on `http://127.0.0.1:8000` (configurable via `HOST` and `PORT`).

## Sandbox Demo Accounts

Available when `SEED_DEMO_DATA=true` (defined in `backend/seed.py`; override all passwords with `DEMO_SEED_PASSWORD`):

| Role | Name | Email | Password |
| :--- | :--- | :--- | :--- |
| Admin | Elena Vance | `admin@pantrybridge.local` | `PantryAdmin!2026` |
| Restaurant | Solstice Kitchen | `chef@solsticekitchen.local` | `SolsticeChef!2026` |
| Restaurant | Olive & Oak Bistro | `buyer@oliveandoak.local` | `OliveOak!2026` |
| Restaurant | Mariposa Cantina | `orders@mariposa.local` | `Mariposa!2026` |
| Restaurant | Saffron House | `ops@saffronhouse.local` | `Saffron!2026` |
| Supplier (verified) | Valley Crest Farms | `sales@valleycrest.local` | `ValleyCrest!2026` |
| Supplier (verified) | Harborline Seafood | `desk@harborline.local` | `HarborLine!2026` |
| Supplier (verified) | Hearthstone Butcher & Bakery | `orders@hearthstone.local` | `HearthStone!2026` |
| Supplier (verified) | Meadowbrook Dairy & Pantry | `hello@meadowbrook.local` | `MeadowBrook!2026` |
| Supplier (verified) | Apex Kitchen Supply & Roasters | `supply@apexkitchen.local` | `ApexKitchen!2026` |
| Supplier (pending) | Pacific Roots Microgreens | `hello@pacificroots.local` | `PacificRoots!2026` |

## Configuration

Copy `.env.example` to `.env` if you want to customize runtime behavior. Note that neither `start.sh` nor `backend/config.py` auto-loads `.env`, so export variables first:

```bash
set -a && source .env && set +a
./start.sh
```

See [`.env.example`](./.env.example) for all core and optional environment variables.

## Features

1. **Auth, roles & profiles**: `restaurant`, `supplier`, and `admin` roles with `scrypt` password hashing, SHA-256 `HttpOnly` session cookies, RBAC, and `X-Requested-With` CSRF protection.
2. **Supplier catalog & bulk pricing**: Bulk `price_tiers`, MOQ, stock tracking, and active/paused product toggles.
3. **Discovery & storefronts**: Multi-supplier search, keyword/tag/MOQ/verified filters, sorting, and storefronts with distance/ETA estimates.
4. **Smart cart & split checkout**: Atomic `BEGIN IMMEDIATE` per-supplier PO split with `Idempotency-Key` support.
5. **Order lifecycle & reorder**: `pending` → `confirmed` → `preparing` → `shipped` → `delivered` (or `cancelled` with stock restore and invoice void), plus 1-click reorder.
6. **RFQs & quote comparison**: Supplier itemized quotes with bid privacy and atomic PO acceptance that rejects competing quotes.
7. **Par lists**: Recurring prep templates with on-hand delta calculation and 1-click Load to Cart.
8. **Messaging & notifications**: Participant-scoped threads and notifications.
9. **Payments, invoices & webhooks**: Safe HTML/CSV invoice downloads and raw-body HMAC-SHA256 webhook verification with a 300s replay guard.
10. **Reviews**: Verified-order reviews, supplier replies, and transactional rating recomputation.
11. **Admin & analytics**: Verification/suspension moderation, SVG analytics charts, formula-neutralized CSV export, email outbox, and webhook logs.

## Verification & Tests

```bash
# Static checks & frontend build
python3 -m compileall -q backend integrations
(cd frontend && npx tsc --noEmit && npm run build)

# Unit & backend API/DB suites (isolated temp DATA_DIR & ephemeral ports)
pytest tests/unit -q
pytest tests/backend -q

# Playwright E2E suite (serves frontend/dist/ on an isolated port)
python3 -m pytest tests/frontend -v
```

*(If `pytest` is installed in a separate `pipx` venv rather than the active Python environment, invoke `PYTHONPATH="$(pwd):/opt/pipx/venvs/pytest/lib/python3.12/site-packages" python3 -m pytest ...`.)*

## Repository Layout

- `backend/` — FastAPI app, SQLite schema/WAL wrapper, security/auth, services, routers, and deterministic seed data
- `integrations/` — Swappable stdlib adapters for payments, email, geocoding, and storage
- `frontend/` — React + Vite + TypeScript + Tailwind SPA (`frontend/dist/` served by FastAPI)
- `tests/` — `unit/`, `backend/`, and `frontend/` (Playwright E2E) test suites
- `docs/engineering-log/` — Architecture decisions, contract checklist, wave status, and chronological build log

# PantryBridge — Architecture Decision Records (ADRs)

All decisions below are grounded in `/home/antigravity/PROJECT.md` and the read-only environment survey (`/home/antigravity/.agents/teamwork/teamwork_preview_explorer_env_1/handoff.md`, captured `2026-12-24T18:33:35Z`–`2026-12-24T18:33:54Z`).

---

## ADR-001: Tech Stack Selection

- **ID**: `ADR-001`
- **Date**: `2026-12-24`
- **Status**: `ACCEPTED`
- **Impact**: High
- **Related Features**: `F1`–`F13`

### Context
PantryBridge requires a local-first, zero-blocker B2B marketplace supporting relational transactional workflows (multi-supplier PO splits, atomic inventory deductions, RFQ quotes, invoices, HMAC webhooks, messaging, and reviews), a polished editorial web UI, and automated headless E2E UI verification.

Grounded environment facts from `teamwork_preview_explorer_env_1/handoff.md`:
- **Python**: `3.12.16` (`/opt/pyenv/shims/python3`), `pip 26.3`, `uv 0.13.9`, `pytest 9.2.0`, stdlib `sqlite3 3.45.1`.
  - Pre-installed: `fastapi 0.163.2`, `uvicorn 0.54.0`, `pydantic 2.14.3`, `playwright 1.65.2`.
  - Not installed: `flask`, `django`, `sqlalchemy`, `httpx`, `requests`.
- **Node.js**: `v22.23.5`, `npm 12.2.2`, `pnpm 12.21.0`, `yarn 1.22.22`, `bun 1.2.14`, global `eslint 10.15.0`, `prettier 3.10.1`, `jest 30.5.2`, `mocha 12.0.3`.
- **SQLite CLI**: `3.50.6` at `/opt/android-sdk/platform-tools/sqlite3`. `psql` and `redis-cli` are not installed.
- **Browser / E2E**: Python `playwright 1.65.2` with pre-installed browsers in `/opt/ms-playwright` (`chromium-1255`, `chromium_headless_shell-1255`, `ffmpeg-1013`, `firefox-1572`, `webkit-2388`). Node global Playwright is not installed. Host `google-chrome` is `158.0.8127.36` while `chromedriver` is `157.0.8103.78` (one major version behind).
- **Cloud Auth**: `FIREBASE_TOKEN` = `NO`, `GOOGLE_APPLICATION_CREDENTIALS` = `NO`.
- **Resources & Network**: 4 vCPUs, 15 GiB RAM (14 GiB available), 98 GiB disk (85 GiB available); `registry.npmjs.org`, `pypi.org`, and `pub.dev` all return `HTTP/2 200`.

### Decision
Lock the stack to:
- **Backend API**: Python `3.12` + **FastAPI `0.163.2`** + **Uvicorn `0.54.0`** + **Pydantic v2 (`2.14.3`)** + **stdlib `sqlite3` (`3.45.1`)** in **WAL mode** with explicit SQL schema (`backend/schema.py`) and zero ORM dependency.
- **Frontend SPA**: **React + Vite + TypeScript + Tailwind CSS** built on Node.js `v22.23.5`.
- **E2E & Automated Testing**: **pytest `9.2.0`** + **Python Playwright `1.65.2`** using pre-installed `/opt/ms-playwright` browsers.

### Alternatives Considered
1. **Node.js / Express (or Next.js API routes) + SQLite (`better-sqlite3` or `node:sqlite`)**
   - *Pros*: Single language across frontend and backend; Node `v22.23.5`, `pnpm`, `eslint`, `prettier`, `jest`, `mocha` already present globally.
   - *Why not chosen*: Express/Next.js/`better-sqlite3` were not pre-installed, while Python already had `fastapi 0.163.2`, `uvicorn 0.54.0`, `pydantic 2.14.3`, `pytest 9.2.0`, stdlib `sqlite3`, and `playwright 1.65.2` pre-installed. Native `better-sqlite3` addons can also introduce compilation overhead compared to Python's built-in `sqlite3`.
2. **Flask / Django + SQLAlchemy**
   - *Why not chosen*: Neither `flask`, `django`, nor `sqlalchemy` is pre-installed in the environment.
3. **PostgreSQL / Redis (via Docker `29.10.0`)**
   - *Why not chosen*: Adds daemon orchestration, container lifecycle, and setup overhead when `psql`/`redis-cli` are not installed on the host and SQLite WAL cleanly covers local single-node transactional semantics (`BEGIN IMMEDIATE`, foreign keys, unique constraints).
4. **Selenium / ChromeDriver**
   - *Why not chosen*: `chromedriver` (`157.0.8103.78`) lags `google-chrome` (`158.0.8127.36`) by one major version, creating immediate mismatch risk. Python Playwright `1.65.2` uses bundled `/opt/ms-playwright` binaries with zero downloads.
5. **Flutter Web (Dart `3.14.0` / Flutter `3.50.0`)**
   - *Why not chosen*: React + Vite + TypeScript + Tailwind CSS is better suited for a content-dense editorial B2B marketplace web application with standard DOM accessibility and Playwright selector ergonomics.

### Rationale
Leveraging pre-installed `fastapi` + `pydantic` + `uvicorn` + stdlib `sqlite3` + Python `playwright` minimizes dependency installs, provides strict request/response schema validation out of the box, supports deterministic transactional SQLite behavior, and unlocks zero-download headless E2E testing across Chromium/Firefox/WebKit.

### Consequences
- Backend uses stdlib modules + pinned `fastapi`, `uvicorn`, `pydantic` only (note: `httpx`/`requests` are not pre-installed; backend tests and adapters use stdlib `urllib` or FastAPI's compatible test harness as appropriate without unverified extra installs).
- All JSON keys and SQLite columns standardize on `snake_case` and ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`).
- Developer must note that `sqlite3` CLI on `PATH` comes from `/opt/android-sdk/platform-tools/sqlite3` (`3.50.6`) rather than an OS distro package.

---

## ADR-002: Money & Quantity Representation

- **ID**: `ADR-002`
- **Date**: `2026-12-24`
- **Status**: `ACCEPTED`
- **Impact**: High
- **Related Features**: `F2`, `F4`, `F5`, `F6`, `F7`, `F9`, `F11`, `F13`

### Context
B2B wholesale ordering combines bulk price tiers, minimum order quantities (MOQs), free-delivery thresholds, multi-supplier PO splits, tax calculations, invoices, and GMV/AOV analytics. IEEE-754 floating-point arithmetic introduces rounding drift (e.g., `0.1 + 0.2 != 0.3`), causing ledger mismatches between cart previews, purchase orders, invoices, and payment webhook amounts.

### Decision
- **All monetary values** are represented, stored in SQLite, computed, and transmitted over REST JSON as **integer cents** using the `_cents` suffix (e.g., `unit_price_cents`, `subtotal_cents`, `tax_cents`, `delivery_fee_cents`, `total_cents`, `amount_cents`).
- **Wholesale quantities** are represented as **integer wholesale units** (respecting MOQ, stock quantities, par-list quantities, and `max(0, par_qty - on_hand)` reorder deltas).
- **Tax rates** are represented as **integer basis points** (`tax_rate_bps`, where `100 bps = 1%`, e.g., `825 bps = 8.25%`) so tax calculations remain deterministic integer-scaled arithmetic with explicit rounding on the server.
- Formatting to human-readable currency strings (with `tabular-nums`) occurs exclusively in the presentation layer (frontend `src/lib/format.ts` and invoice HTML/CSV rendering).

### Alternatives Considered
1. **Floating-point (`REAL` / JS `number` dollars)**: Rejected due to precision loss and equality comparison bugs during webhook amount verification and invoice reconciliation.
2. **Decimal strings (`"12.50"`)**: Rejected because SQLite lacks a native fixed-point `DECIMAL` storage class and JSON string-math adds parsing boilerplate across Python and TypeScript.

### Rationale
Integer cents + integer wholesale units + integer `tax_rate_bps` guarantee exact equality checks across cart → PO split → invoice → HMAC payment webhook confirmation, with zero floating-point drift in SQLite aggregates (`SUM(...)`) for admin GMV/AOV charts.

### Consequences
- Server is the sole source of truth for totals; clients send product IDs and quantities, never authoritative prices.
- Any division (such as tax from `tax_rate_bps` or AOV) must define consistent integer rounding and be covered by Wave 2 unit tests (`tests/unit/`).

---

## ADR-003: External Integration Adapter Strategy

- **ID**: `ADR-003`
- **Date**: `2026-12-24`
- **Status**: `ACCEPTED`
- **Impact**: High
- **Related Features**: `F3`, `F9`, `F11`, `F12`

### Context
PantryBridge requires four external service boundaries: payments (payment intents + webhooks), transactional email, geocoding/distance ETA estimation, and invoice/document object storage. The workspace has no external API keys, `FIREBASE_TOKEN`, or `GOOGLE_APPLICATION_CREDENTIALS` configured, and must run deterministically out of the box with zero required credentials.

### Decision
Implement a decoupled, swappable adapter package under `integrations/` (owned exclusively by `api-integrator`) built with Python stdlib and exposed via a single factory contract in `integrations/factory.py`:
- `get_integrations(config: IntegrationConfig | None = None) -> IntegrationBundle`

Required adapter interfaces and local sandbox defaults:
1. **`payments` (`integrations/payments.py`)**:
   - `create_payment_intent(invoice_id, amount_cents, currency, metadata) -> PaymentIntentResult`
   - `sign_webhook(raw_body, secret, timestamp=None) -> str`
   - `verify_webhook(raw_body, signature_header, secret, tolerance_seconds=300) -> bool`
   - `build_signed_event(event_type, payment_intent_id, invoice_id, amount_cents, event_id=None) -> tuple[bytes, str]`
   - Exposes `webhook_secret` attribute/helper (sourced from `PAYMENT_WEBHOOK_SECRET` or local sandbox default; never logged raw).
2. **`email` (`integrations/email.py`)**:
   - `send_email(to_email, subject, html_body, text_body, category='general') -> EmailResult`
   - `list_outbox(limit=50) -> list[OutboxMessage]`
   - Default writes messages to the local sandbox outbox under `data/outbox/` so Admin (`F11`) can inspect them.
3. **`geocoding` (`integrations/geocoding.py`)**:
   - `geocode(city, state, postal_code) -> GeoPoint`
   - `distance_miles(a, b) -> float`
   - `estimate_delivery(distance_mi, service_radius_mi, base_lead_days) -> DeliveryEstimate`
   - Deterministic local lookup/calculation powering supplier discovery sorting (`distance`) and ETA display (`F3`).
4. **`storage` (`integrations/storage.py`)**:
   - `save_bytes(key, data, content_type) -> StorageObject`
   - `read_bytes(key) -> bytes`
   - `render_invoice_html(invoice_data) -> str`
   - Local filesystem backend contained under `data/storage/` with safe HTML escaping.

All optional environment variables are documented in `.env.example` with zero real secrets.

### Alternatives Considered
1. **Direct third-party SDKs (Stripe, SendGrid, Google Maps, S3)**
   - *Why not chosen*: Requires live API credentials, extra pip packages, and breaks offline/local execution and deterministic Wave 2 testing.
2. **Stubbed no-op mocks embedded inside routers**
   - *Why not chosen*: Skips real protocol behavior (e.g., HMAC webhook signing/verification, outbox inspection, HTML invoice escaping) and tightly couples business logic to mock code.

### Rationale
Clean adapter boundaries let the sandbox exercise real end-to-end mechanics (including genuine HMAC-SHA256 webhook verification on sandbox payment confirmation) while keeping production provider swaps localized to `integrations/` + environment variables.

### Consequences
- `backend/` imports integrations through `integrations/factory.py` only, never reaching into concrete provider internals.
- Env var names are documented in `.env.example`; real secrets must never be committed or logged (`[REDACTED]`).

---

## ADR-004: Security Architecture

- **ID**: `ADR-004`
- **Date**: `2026-12-24`
- **Status**: `ACCEPTED`
- **Impact**: Critical
- **Related Features**: `F1`, `F4`, `F5`, `F6`, `F8`, `F9`, `F10`, `F11`, `F12`

### Context
A B2B marketplace handles multi-tenant organization data (`restaurant`, `supplier`, `admin`), financial state transitions (POs, invoices, payment webhooks), concurrent inventory mutations, downloadable CSV/HTML exports, and server-side file storage. Controls must be enforced by design from Wave 1 and audited in Wave 3 (`security-auditor`).

### Decision
Enforce the following defense-in-depth baseline across backend, integrations, and frontend:
1. **Password Hashing**: Hash all passwords (including seeded demo accounts when `SEED_DEMO_DATA=true`) using stdlib **`scrypt`** with per-user salt and constant-time verification. Plaintext passwords are never stored or logged.
2. **Opaque Hashed Cookie Sessions**: Issue an `HttpOnly`, `SameSite=Lax`, `Path=/` cookie named **`pb_session`** (`Secure` enabled when `COOKIE_SECURE=1`). Store only the **SHA-256 hash** of the session token in the SQLite `sessions` table so database read exposure cannot immediately hijack active sessions.
3. **CSRF Protection**: Require custom header **`X-Requested-With: PantryBridge`** on all cookie-authenticated mutating requests (`POST`, `PATCH`, `PUT`, `DELETE`). Explicit exemptions are restricted strictly to:
   - `POST /api/webhooks/payments` (authenticated via HMAC signature)
   - `POST /api/auth/login`
   - `POST /api/auth/register`
4. **Role-Based Access Control (RBAC) & Tenant Scoping**: Enforce `restaurant`, `supplier`, and `admin` roles plus ownership checks on every protected route (orders, invoices, RFQs, par lists, message threads, product CRUD, reviews, and admin moderation).
5. **Webhook Authenticity, Replay & Idempotency**:
   - Header format: `X-PantryBridge-Signature: t=<unix_ts>,v1=<hmac_sha256_hex>`.
   - Signature computed over `f"{t}.".encode("utf-8") + raw_body_bytes` using `PAYMENT_WEBHOOK_SECRET`.
   - Enforce **`300s` replay tolerance** on timestamp `t` and constant-time comparison.
   - Enforce idempotent replay protection via **`UNIQUE(event_id)`** in the `webhook_events` table.
   - Sandbox payment confirmation (`POST /api/invoices/{id}/sandbox-confirm`) routes through this **real** HMAC verifier rather than bypassing it.
6. **Atomic Stock Deduction & Idempotent Checkout**:
   - Wrap multi-supplier checkout PO splitting, RFQ quote acceptance, stock deduction, and cancellation stock restoration in SQLite **`BEGIN IMMEDIATE`** write transactions so concurrent buyers cannot oversell inventory.
   - Support **`Idempotency-Key`** backed by `idempotency_keys` on `POST /api/orders/checkout`.
7. **Export & Rendering Safety**:
   - **CSV formula neutralization** on invoice and admin order CSV exports (neutralize leading `=`, `+`, `-`, `@`, tab/CR characters that spreadsheet clients may evaluate as formulas).
   - HTML-escaped server-rendered invoice HTML (`render_invoice_html`) to prevent stored XSS.
8. **Storage Path Containment**:
   - Resolve target paths inside `integrations/storage.py` (and outbox writes) and assert strict containment within the configured root directory (`data/storage/`, `data/outbox/`) to block path traversal.
9. **Structured Error Envelopes**:
   - Return `{"error": {"code": "STRING_CODE", "message": "Human readable", "details": {}}}` on 4xx/5xx responses without leaking stack traces or secrets.

### Alternatives Considered
1. **JWT in `localStorage`**: Rejected due to XSS token-theft exposure and inability to immediately revoke sessions server-side without an extra denylist.
2. **Bypassing HMAC verification for local sandbox payment confirmation**: Rejected because it leaves the real webhook path untested during normal app usage.
3. **Read-then-write SQLite stock checks without `BEGIN IMMEDIATE`**: Rejected due to TOCTOU race conditions causing negative inventory under concurrent requests.

### Rationale
Every control uses Python stdlib primitives (`hashlib.scrypt`, `hashlib.sha256`, `hmac`, `secrets`, `pathlib.Path.resolve`, `sqlite3` `BEGIN IMMEDIATE`)—zero extra dependencies, strong OWASP alignment, and straightforward auditability in Wave 3.

### Consequences
- Implementation and Wave 2/3 verification completed as of `2026-12-25`: Wave 3 Iteration 2 `code_tester_3` (`426/426` + `./start.sh` smoke PASS), `security_auditor_3` (`PASS WITH WARNINGS`: `0` CRIT, `0` HIGH, `1` MED non-blocking), and `auditor_3` (`CLEAN`, 7/7 adversarial probes). Remaining non-blocking security follow-ups are tracked as `SEC-006`–`SEC-009` in [`BUILD_LOG.md`](./BUILD_LOG.md).
- Demo credentials exist only when `SEED_DEMO_DATA=true` and must still pass real `scrypt` verification. No credentials or secrets are ever recorded in logs.

---

## ADR-005: Zero-External-Media Visual System

- **ID**: `ADR-005`
- **Date**: `2026-12-24`
- **Status**: `ACCEPTED`
- **Impact**: Medium
- **Related Features**: `F2`, `F3`, `F11` (all UI surfaces)

### Context
External stock photography CDNs, remote icon packs, and Google Fonts requests can break in offline/sandboxed headless environments, introduce slow LCP/broken image placeholders in Playwright tests, and create external licensing/tracking dependencies.

### Decision
Adopt a self-contained **Editorial Culinary-B2B** visual system shipped entirely inside `frontend/`:
- **Local vector artwork**: Editorial SVG illustrations committed in `frontend/public/illustrations/` (hero + 8 category illustrations) plus `frontend/public/favicon.svg`. Zero external image URLs.
- **Offline-safe font stacks**:
  - Display headings: `'Fraunces', Georgia, serif`
  - Body text: `'Inter', system-ui, sans-serif`
  - Tabular numerals (`tabular-nums`) on all prices, quantities, SKUs, and KPIs.
- **Locked color palette**:
  - Canvas: `#FAF8F4` (Warm Linen) | Surface: `#FFFFFF` | Muted: `#F2EFE8` (Oatmeal) | Border: `#E4DFD5` (Stone)
  - Primary Ink: `#1B241E` | Muted Ink: `#5A655D`
  - Primary Brand: `#1F5C42` (Forest Herb, hover `#174732`) | Accent: `#C45A2C` (Roasted Terracotta) | Gold: `#B8860B` (Harvest Saffron)
- **Data visualization**: In-house SVG time-series and category charts for Admin Analytics (`F11`) without bloated charting CDN bundles.

### Alternatives Considered
1. **Remote stock photos (Unsplash/Pexels URLs)**: Rejected due to broken-image risk, network flakiness during E2E checks, and visual inconsistency.
2. **External Google Fonts stylesheet links only**: Rejected as a hard dependency; fallback serif/sans system stacks keep typography legible offline.

### Rationale
Local editorial SVGs and offline-safe stacks yield crisp, deterministic rendering in Chromium/Firefox/WebKit under Playwright, fast builds, and cohesive culinary-B2B brand identity.

### Consequences
- Wave 2 `frontend-tester` should assert zero broken image loads and zero failed external media requests across pages.

---

## ADR-006: Single-Origin Serving & No-`/tmp` Path Policy

- **ID**: `ADR-006`
- **Date**: `2026-12-24`
- **Status**: `ACCEPTED`
- **Impact**: High
- **Related Features**: `F1`, `F9`, `F11`, `F12`, all E2E flows

### Context
Split-origin local development (`localhost:5173` calling `localhost:8000`) adds CORS complexity, `SameSite` cookie friction, and mismatched CSRF/session behavior between dev and production-like testing. Additionally, writing DBs, screenshots, or temp files into `/tmp` scatters artifacts outside the project workspace and violates sandbox hygiene.

### Decision
- **Single-Origin Serving**: `start.sh` builds the Vite frontend into `frontend/dist/` when needed and runs `uvicorn` on `127.0.0.1:8000`. FastAPI serves both `/api/*` endpoints and the built SPA static assets/fallback from the same origin, ensuring `pb_session` (`HttpOnly`, `SameSite=Lax`, `Path=/`) and `X-Requested-With: PantryBridge` behave identically across API and browser interactions.
- **No-`/tmp` Workspace Path Policy**:
  - Runtime data directory: `/home/antigravity/pantrybridge/data/` (`pantrybridge.db`, `outbox/`, `storage/`, `.session_secret`)
  - Test artifacts directory: `/home/antigravity/pantrybridge/.test_artifacts/` (screenshots, traces, temp test DBs)
  - Never use `/tmp` for builds, databases, screenshots, or scratch files.
  - Both `data/` and `.test_artifacts/` (along with `node_modules/`, `dist/`, `.env`) are excluded via `.gitignore`.

### Alternatives Considered
1. **Dual-server dev proxy with permissive CORS**: Rejected as the default runtime mode because cookies and CSRF policies are cleaner and safer under single-origin serving.
2. **Default OS `/tmp` storage for test DBs/screenshots**: Rejected to maintain strict project containment and reproducible cleanup.

### Rationale
Single-origin serving eliminates cross-origin cookie edge cases and matches real deployment semantics, while workspace-scoped `data/` and `.test_artifacts/` keep every runtime and QA artifact discoverable and isolated.

### Consequences
- Backend SPA fallback must never swallow `/api/*` 404 responses (unknown API paths must still return JSON error envelopes).
- Wave 2 test suites must direct temp SQLite files and Playwright screenshots into `/home/antigravity/pantrybridge/.test_artifacts/`.

---

## ADR-007: External Integration Provider Matrix & Environment Contract

- **ID**: `ADR-007`
- **Date**: `2026-12-24` (recorded `2026-12-25`)
- **Status**: `ACCEPTED`
- **Impact**: High
- **Related Features**: `F3`, `F9`, `F11`, `F12`
- **Source**: `/home/antigravity/.agents/teamwork/api_integrator_1/handoff.md`, `integrations/README.md`, `integrations/factory.py`

### Context
Following `ADR-003`, `api-integrator` implemented concrete stdlib-only adapters and documented live provider swap options and environment variable gates so PantryBridge operates offline in sandbox mode by default while remaining cleanly swappable for production.

### Decision
Wire adapters exclusively through `get_integrations(config: IntegrationConfig | None = None) -> IntegrationBundle`:

| Boundary | Sandbox Default (`SANDBOX_MODE=true`) | Live Adapter Option | Activation Env Gate(s) |
|---|---|---|---|
| `payments` | `MockPaymentAdapter` | `StripePaymentAdapter` (stdlib HTTPS, timeout, idempotency key, retries) | `SANDBOX_MODE=false` + `STRIPE_SECRET_KEY` (+ required `PAYMENT_WEBHOOK_SECRET`) |
| `email` | `SandboxOutboxEmailAdapter` (writes JSON + sanitized CSP HTML to `EMAIL_OUTBOX_DIR`) | `ResendEmailAdapter` (stdlib HTTPS, retries, sanitized HTML via `SEC-003`, masked-email logs) | `SANDBOX_MODE=false` + `RESEND_API_KEY`, optional `RESEND_FROM_EMAIL` |
| `geocoding` | `LocalGeocodingAdapter` (Bay Area/US metro/ZIP table + deterministic SHA-256 fallback) | `NominatimGeocodingAdapter` (1 req/s rate limit, cache, fallback to local) | `ENABLE_LIVE_GEOCODING=true`, optional `NOMINATIM_USER_AGENT` |
| `storage` | `LocalStorageAdapter` (`resolve().is_relative_to(base_dir)` containment) | `S3StorageAdapter` (explicit stub failing loudly until `boto3` + creds configured) | `SANDBOX_MODE=false` + `S3_BUCKET` (stub checks `S3_REGION`, `S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`) |

Additional provider alternatives documented in `integrations/README.md`: Razorpay/Paddle (payments), Brevo (email), Google Maps (geocoding), Cloudflare R2/Supabase Storage (object storage).

### Rationale
Fail-closed live configuration (`IntegrationConfig.from_env()` raises `ValueError` when `SANDBOX_MODE=false` and `PAYMENT_WEBHOOK_SECRET` is missing/blank), CSPRNG `0600` secret persistence (`<DATA_DIR>/.webhook_secret`), and ignoring stray live keys while `SANDBOX_MODE=true` prevent accidental outbound calls or weak defaults.

### Consequences
- All secret values use `field(repr=False)` and placeholders only in `.env.example` (never logged raw; `[REDACTED]`).
- `.env` is **not** auto-loaded by `start.sh` or `backend/config.py` (no `python-dotenv`); undocumented optional runtime vars are tracked under `ISSUE-013`.
- `enable_live_geocoding` operates independently of `sandbox_mode` (defaults to `false`; documented in `tests/unit/test_integrations_factory.py`).

---

## ADR-008: Pytest Import Mode (`pytest.ini`) & Suspension Enforcement Split

- **ID**: `ADR-008`
- **Date**: `2026-12-25`
- **Status**: `ACCEPTED`
- **Impact**: Medium
- **Related Features**: `F1`, `F6`, `F11` (testing ergonomics & moderation policy)
- **Source**: `/home/antigravity/.agents/teamwork/issue_solver_2/handoff.md`, `/home/antigravity/.agents/teamwork/auditor_3/handoff.md`

### Context
1. Because `tests/backend/__init__.py` exists without `tests/__init__.py`, bare `pytest tests/unit` inserted `tests/` ahead of repo root on `sys.path`, shadowing `backend` with `tests/backend` (`ModuleNotFoundError: No module named 'backend.errors'`).
2. During Wave 3 remediation (`SEC-005`), suspending organizations needed immediate enforcement. Supplier session revocation passed all tests cleanly, whereas restaurant session revocation conflicted directly with existing locked contract test `tests/backend/test_09_admin_analytics_perf.py:33-50`, which asserts a suspended restaurant's existing session stays valid to receive `403 ACCOUNT_SUSPENDED` on checkout and recovers after re-verification.

### Decision
1. Add root [`pytest.ini`](../../pytest.ini) containing solely:
   ```ini
   [pytest]
   addopts = --import-mode=importlib
   ```
   (43 bytes; zero hidden ignore/suppression flags, verified by `auditor_3`).
2. Revoke `sessions` rows immediately on **supplier** suspension in `backend/routers/admin.py` (`update_supplier_verification`) and enforce `ACCOUNT_SUSPENDED` / `SUPPLIER_UNVERIFIED` across RFQ endpoints (`create_rfq`, `submit_quote`, `accept_quote`). Leave **restaurant** `sessions` intact on suspension during this release to preserve `tests/backend/test_09_admin_analytics_perf.py:33-50`, enforcing `ACCOUNT_SUSPENDED` directly on mutating action endpoints (`checkout`, `create_rfq`, `accept_quote`).

### Alternatives Considered
- Removing `tests/backend/__init__.py`: avoided to respect `tests/` immutability during Wave 3 remediation.
- Modifying `test_09_admin_analytics_perf.py` during Wave 3 remediation: explicitly forbidden under Gate immutability rules.

### Consequences
- Bare `pytest tests/unit` and `pytest tests/backend` now pass without passing `--import-mode=importlib` manually.
- Restaurant session revocation remains tracked as `SEC-007` (`DEFERRED`) and suspended supplier re-login in `auth.py` is tracked as `SEC-006` (`OPEN`).

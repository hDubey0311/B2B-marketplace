# PantryBridge — Chronological Build Log

> **Redaction Policy**: Never record raw secrets, passwords, API keys, webhook secrets, session tokens, private keys, connection strings, or PII. Always use `[REDACTED]`.
> **Factual Integrity**: Record only verified facts from repo files, diffs, command outputs, and agent handoffs.

---

## 2026-12-24 — M0: Environment & Toolchain Survey

- **Record ID**: `LOG-001`
- **Status**: `RESOLVED`
- **Source**: `/home/antigravity/.agents/teamwork/teamwork_preview_explorer_env_1/handoff.md`
- **Window**: `2026-12-24T18:33:35Z` – `2026-12-24T18:33:54Z` (read-only checks)
- **Summary of Grounded Facts**:
  - **OS / Hardware**: `Linux devbox 6.18.65 #1-DevBox SMP PREEMPT_DYNAMIC x86_64`, `4` CPUs, `15Gi` RAM (`653Mi` used / `14Gi` available, `8.0Gi` swap unused), `98G` overlay disk (`8.1G` used / `85G` available, `9%` used).
  - **Workspace**: `/home/antigravity` contained dotfiles only, no existing app source code, and is **not** a git repository (`git 2.56.1` installed; no `.gitconfig`).
  - **Python**: `3.12.16` (`/opt/pyenv/shims/python3`), `pip 26.3`, `uv 0.13.9`, `pytest 9.2.0`, stdlib `sqlite3 3.45.1`.
    - Pre-installed: `fastapi 0.163.2`, `uvicorn 0.54.0`, `pydantic 2.14.3`, `playwright 1.65.2`.
    - Absent: `flask`, `django`, `sqlalchemy`, `httpx`, `requests`.
  - **Node.js**: `v22.23.5`, `npm 12.2.2`, `pnpm 12.21.0`, `yarn 1.22.22`, `bun 1.2.14`; global `eslint 10.15.0`, `prettier 3.10.1`, `jest 30.5.2`, `mocha 12.0.3`, `pm2 7.1.2`.
  - **Other runtimes observed**: Dart `3.14.0` / Flutter `3.50.0`, Go `1.24.3`, Rust `1.100.0`, OpenJDK `21.0.13.0.3`.
  - **Databases & Containers**: `sqlite3` CLI `3.50.6` at `/opt/android-sdk/platform-tools/sqlite3`; Docker `29.10.0` (daemon running); `psql` and `redis-cli` not found.
  - **Browsers / E2E**: Python `playwright 1.65.2` with `PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright` containing `chromium-1255`, `chromium_headless_shell-1255`, `ffmpeg-1013`, `firefox-1572`, `webkit-2388`. Host `google-chrome 158.0.8127.36` vs `chromedriver 157.0.8103.78` (1 major version mismatch). Node global Playwright not installed.
  - **Registry Connectivity** (`curl -sS -I --max-time 5`): `registry.npmjs.org` (`HTTP/2 200`), `pypi.org/simple/` (`HTTP/2 200`), `pub.dev` (`HTTP/2 200`).
  - **Cloud Auth Env Var Presence** (values never inspected): `FIREBASE_TOKEN` = `NO`, `GOOGLE_APPLICATION_CREDENTIALS` = `NO`.
- **Caveats Logged**:
  - `google-chrome --version` and `npm list -g` triggered creation of standard user cache directories (`.config`, `.npm`) under `/home/antigravity`.
  - Browser launch and Docker container pull/run were intentionally skipped to keep the survey read-only.
  - `sqlite3` CLI comes from `/opt/android-sdk/platform-tools/sqlite3` (tracked as `FOLLOWUP-005`).

---

## 2026-12-24 — M0: Plan Lock

- **Record ID**: `LOG-002`
- **Status**: `RESOLVED`
- **Source**: `/home/antigravity/.agents/teamwork/ORIGINAL_REQUEST.md`, `/home/antigravity/PROJECT.md`
- **Original Request** (`2026-12-24T18:31:56Z`): *"Build a market place app where for restaurants and suppliers use dev-agents-team"*
- **Decisions Locked**:
  - Product name & brand: **PantryBridge** (*"Farm-to-pass wholesale, without the clipboard."*) at `/home/antigravity/pantrybridge`.
  - Architecture decisions `ADR-001` through `ADR-006` recorded in [`ARCHITECTURE_DECISIONS.md`](./ARCHITECTURE_DECISIONS.md).
  - Full interface contract locked: `13` features (`F1`–`F13`), `25` SQLite tables, `14` REST route groups (`62` endpoints), error/pagination envelopes, `pb_session` cookie + `X-Requested-With: PantryBridge` CSRF header, `X-PantryBridge-Signature` HMAC webhook contract, PO/RFQ state machines, and `integrations/factory.py` adapter signatures.
  - Strict disjoint file ownership locked across Wave 1, Wave 2, and Wave 3 (zero `/tmp` usage; runtime data in `data/`, test artifacts in `.test_artifacts/`).

---

## 2026-12-24 — M1: Wave 1 Parallel Build Kickoff & Completion

- **Record ID**: `LOG-003`
- **Status**: `RESOLVED`
- **Parallel Agents Dispatched & Completed**:
  1. `api_integrator_1` (`api-integrator`) → `integrations/`, `.env.example` (stdlib-only adapters: `payments`, `email`, `geocoding`, `storage`, `factory.py`, `config.py`, `types.py`, `README.md`; inline smoke `ALL_SMOKE_TESTS_PASSED`)
  2. `app_builder_1` (`app-builder`) → `backend/`, `.gitignore`, `requirements.txt`, `start.sh` (FastAPI app, 25 SQLite WAL tables, `seed.py`, `security.py`, 5 services, 14 routers / 62 endpoints verified in OpenAPI; live smoke `ALL_WAVE1_BACKEND_SMOKE_TESTS_PASSED`)
  3. `ui_builder_1` (`ui-builder`) → `frontend/` (React + Vite + TS + Tailwind SPA, 9 local editorial SVG illustrations + `favicon.svg`, `tsc --noEmit` exit `0`, `vite v6.4.6` build exit `0` in `5.05s`)
  4. `build_logger_1` (`build-logger`) → `docs/engineering-log/` (`README.md`, `ARCHITECTURE_DECISIONS.md`, `CONTRACT_CHECKLIST.md`, `WAVE_STATUS.md`, `BUILD_LOG.md`)
- **Note on Credentials**: Demo seed accounts (controlled by `SEED_DEMO_DATA=true`) and `PAYMENT_WEBHOOK_SECRET` are referenced by name only; no password, key, or token values are recorded (`[REDACTED]`).

---

## 2026-12-24 — M2: Wave 2 Parallel Testing & Remediation (`issue_solver_1`)

- **Record ID**: `LOG-004`
- **Status**: `RESOLVED`
- **Sources**: `function_tester_1/handoff.md`, `backend_tester_1/handoff.md`, `frontend_tester_1/handoff.md`, `issue_solver_1/handoff.md`
- **Initial Wave 2 Results**:
  - `function_tester_1` (`tests/unit/`): `368 passed, 1 failed` in `3.31s` (`ISSUE-001`)
  - `backend_tester_1` (`tests/backend/`): `36 passed, 1 failed` in `17.66s` (`ISSUE-002`); concurrency race check on stock=MOQ=2 returned strictly `[201, 409]`; 20-way concurrent `GET /api/products` burst `p50=71.0ms`, `p95=95.0ms`, `max=95.0ms` (first run: `p50=53.5ms`, `p95=105.1ms`)
  - `frontend_tester_1` (`tests/frontend/`): `19 passed, 1 failed` (`ISSUE-003`, `ISSUE-004`, plus visual/UX/API findings `ISSUE-005`–`ISSUE-008`)
- **Post-`issue_solver_1` Verification (`10` source files fixed, `0` tests modified)**:
  - `npx tsc --noEmit && npm run build`: exit `0` (`1675` modules, `index-CITpNTJe.js` `529.64 kB`, `4.26s`)
  - `tests/unit`: **`369 passed in 2.98s`**
  - `tests/backend`: **`37 passed in 17.46s`**
  - `tests/frontend`: **`20 passed in 72.34s`**
  - Total: **`426/426` passing** + 4 updated screenshots visually verified (`admin_analytics_desktop.png`, `landing_desktop.png`, `cart_desktop.png`, `supplier_dashboard_desktop.png`).

---

## 2026-12-25 — M3: Wave 3 Gen 1 Interruption, Gen 2 Iter 1 Gate & Remediation (`issue_solver_2`)

- **Record ID**: `LOG-005`
- **Status**: `RESOLVED`
- **Sources**: `teamwork_preview_orchestrator_1/progress.md`, `teamwork_preview_orchestrator_gen2/GATE_STATUS.md`, `code_tester_2/handoff.md`, `auditor_2/handoff.md`, `issue_solver_2/handoff.md`
- **Gen 1 Interruption Note**: Gen 1 Wave 3 agents (`code_tester_1`, `security-auditor`, `code-reviewer`, `auditor_1`) were terminated by a quota error without delivering final handoffs. Gen 2 (`teamwork_preview_orchestrator_gen2`) cleanly restarted Wave 3 from scratch with fresh `_2` agents (`2026-12-25T08:21Z`), confirming port `8000` free and zero orphaned processes.
- **Iteration 1 Gate Verdicts (`PASS WITH FINDINGS`)**:
  - `code_tester_2`: **`PASS`** (`369` unit `3.45s` + `37` backend `19.36s` + `20` E2E `77.71s` = `426/426`, `compileall`/`tsc`/`npm run build` exit `0`, `./start.sh` smoke OK, 15-way parallel GET `15/15` HTTP `200`, `integrity_check=ok`, `fk_violations=0`)
  - `security_auditor_2`: **`PASS WITH WARNINGS`** (`0` CRIT, `0` HIGH, `4` MED, `8` LOW, `4` INFO)
  - `code_reviewer_2`: **`APPROVE WITH COMMENTS`** (`0` CRIT, `0` HIGH, `5` MED, `13` LOW, `7` NIT)
  - `auditor_2`: **`CLEAN`** (`compileall` exit `0`, `369/369` unit `3.05s`, `37/37` backend `21.48s`, 24 adversarial probe assertions; flagged `ISSUE-009` `category_mix` SQL bug)
- **Remediation (`issue_solver_2`, `2026-12-25T08:31:20Z`)**: Applied `9` targeted fixes across `10` files (`SEC-001`–`SEC-005`, `ISSUE-009`–`ISSUE-012`), documented `1` locked-test conflict (`SEC-007`), kept `tests/` and `backend/security.py:140` untouched, and diagnosed `TEST-001` pre-existing E2E timing race (`19/20` on full run, `1/1` on targeted rerun).

---

## 2026-12-25 — M3: Wave 3 Iteration 2 Final Milestone Snapshot

- **Record ID**: `LOG-006`
- **Status**: `RESOLVED`
- **Sources**: `teamwork_preview_orchestrator_gen2/GATE_STATUS.md`, `code_tester_3/handoff.md`, `auditor_3/handoff.md`
- **Final Shipped Verification Verdicts**:
  - `code_tester_3` (`2026-12-25T08:35:45Z`): **`PASS`**
    - `python3 -m compileall -q backend integrations` → exit `0`
    - `npx tsc --noEmit && npm run build` → exit `0` (`1675` modules, `dist/index.html` `0.79 kB`, CSS `40.57 kB`, JS `529.61 kB`, `9` local SVGs, `4.75s`)
    - `tests/unit` (bare via `pytest.ini`) → **`369 passed in 3.37s`**
    - `tests/backend` → **`37 passed in 18.87s`**
    - `tests/frontend` (Playwright Chromium) → **`20 passed in 74.29s`**
    - **Total**: **`426/426` passing, `0` skipped, `0` failed**
    - Live `./start.sh` smoke test on isolated `DATA_DIR` (`127.0.0.1:8000`) → **`PASS`** (`11/11` assertion groups, CSP/XFO/nosniff headers, `0600` secret files, bid privacy, `fulfillment_rate_pct=54.5`, `category_mix=503850`, webhook `413`/`401`/`400`/mismatch guards, clean `SIGTERM` shutdown)
  - `security_auditor_3` (`2026-12-25T08:33:37Z`): **`PASS WITH WARNINGS`** (`0` CRIT, `0` HIGH, `1` MED non-blocking, `2` LOW, `6` INFO)
  - `code_reviewer_3` (`2026-12-25T08:34:00Z`): **`APPROVE WITH COMMENTS`** (`0` CRIT, `0` HIGH, `2` MED non-blocking, `5` LOW, `5` NIT)
  - `auditor_3` (`2026-12-25T08:35:56Z`): **`CLEAN`** (`compileall` exit `0`, bare `pytest tests/unit` `369 passed in 3.30s`, `pytest tests/backend` `37 passed in 18.84s`, `7/7` isolated adversarial probe groups, `0` `tests/*.py` edits since `2026-12-24T18:52:02Z`, `pytest.ini` verified 43 bytes clean, `data/` untouched with `0600` secret files only)
- **Known Gaps & Deferred Risks**: Tracked below under `SEC-006` (`RESOLVED` in `LOG-007`), `SEC-007` (`DEFERRED`), `TEST-001` (`RESOLVED — awaiting dist rebuild + E2E`), `SEC-008` (`RESOLVED` in `LOG-007`), `SEC-009` (`DEFERRED`), `ISSUE-013` (`RESOLVED` in `LOG-007`), `ISSUE-014` (`PARTIAL` — Vite chunk split, 3 silent `.catch` calls, and 2 `messages.py` mypy narrowing errors resolved in `LOG-007`).

---

## 2026-12-25 — M4: Background Non-Blocking Follow-Up Remediation

- **Record ID**: `LOG-007`
- **Status**: `PARTIAL` (backend + unit + isolated frontend typecheck/build verified; `frontend/dist` intentionally untouched while live preview runs on `:8000`, so Playwright E2E awaits user rebuild/restart)
- **Safety Constraints Respected**: Live preview server on `http://127.0.0.1:8000`, `/home/antigravity/pantrybridge/data/`, and `/home/antigravity/pantrybridge/frontend/dist/` were left untouched; `SEC-007` and `SEC-009` were left untouched.
- **Changes Applied**:
  - `SEC-006`: [`backend/routers/auth.py`](../../backend/routers/auth.py) rejects suspended suppliers on `POST /api/auth/login` with `403 ACCOUNT_SUSPENDED` (checked inside `db.write()` after password verification and `is_active` check, keeping `pending` suppliers able to log in); added regression test `test_suspended_supplier_cannot_login_while_pending_supplier_can` in [`tests/backend/test_02_auth_csrf_rbac.py`](../../tests/backend/test_02_auth_csrf_rbac.py).
  - `SEC-008`: [`backend/routers/webhooks.py`](../../backend/routers/webhooks.py) rejects float/non-integer `invoice_id` (requires non-`bool` `int` or ASCII digit-only `str`) and treats explicit JSON `null` (or non-string `currency`) for `amount_cents`, `currency`, and `payment_intent_id` as mismatch statuses; added regression test `test_webhook_rejects_float_invoice_id_and_explicit_null_fields` in [`tests/backend/test_08_payments_webhooks_invoices.py`](../../tests/backend/test_08_payments_webhooks_invoices.py).
  - `TEST-001`: [`frontend/src/pages/supplier/SupplierOrdersPage.tsx`](../../frontend/src/pages/supplier/SupplierOrdersPage.tsx) only includes `tracking_note` when `nextStatus === 'shipped'`; [`tests/frontend/test_tier3_fulfillment.py`](../../tests/frontend/test_tier3_fulfillment.py) asserts the status column cell (`td.nth(2)`) equals `^delivered$` instead of matching the button label.
  - `ISSUE-013`: [`.env.example`](../../.env.example) documents `ENVIRONMENT`, `DATABASE_PATH`, `STATIC_DIST_DIR`, `SESSION_TTL_HOURS`, `AUTH_RATE_LIMIT_MAX`, `AUTH_RATE_LIMIT_WINDOW_SECONDS`, `DEFAULT_TAX_RATE_BPS`, `SESSION_SECRET`, `ALLOWED_ORIGINS`, `DEMO_SEED_PASSWORD`, active optional `S3_REGION`, plus `HOST`/`PORT` for `start.sh`, and notes that neither `start.sh` nor `backend/config.py` auto-loads `.env`.
  - `ISSUE-014` (targeted): [`frontend/vite.config.ts`](../../frontend/vite.config.ts) adds `manualChunks` (`react`, `icons`) eliminating the `>500 kB` chunk warning; [`AuthContext.tsx`](../../frontend/src/context/AuthContext.tsx), [`MarketplacePage.tsx`](../../frontend/src/pages/public/MarketplacePage.tsx), and [`MessagesPage.tsx`](../../frontend/src/pages/shared/MessagesPage.tsx) log contextual `console.warn` instead of silent `.catch(() => {})`; [`backend/routers/messages.py`](../../backend/routers/messages.py) resolves the 2 `mypy` narrowing mismatches (lines 44, 94).
- **Verification Executed**:
  - `python3 -m compileall -q backend integrations` → exit `0` (`COMPILEALL_OK`)
  - `mypy backend/routers/messages.py --ignore-missing-imports` → 2 narrowing mismatches resolved (`3` pre-existing `int(cur.lastrowid)` `int | None` errors remain across `messages.py` and `notifications.py:30`)
  - `npx tsc --noEmit && npx vite build --outDir ../.test_artifacts/dist_check --emptyOutDir` (inside `frontend/`, then removed `dist_check`) → exit `0`, `1675` modules, zero chunk warning (`index-nz1FosNA.js` `451.54 kB` / gzip `116.16 kB`, `react-Cgdr_Vyc.js` `52.66 kB`, `icons-Ycjk46G8.js` `26.21 kB`, `index-B0Lu4dKw.css` `40.57 kB`, `index.html` `0.94 kB`, `6.17s`)
  - `pytest tests/unit -q` (run via pipx `pytest` with repo root + pyenv `site-packages` on `PYTHONPATH`, since `/opt/pyenv` `python3` has no `pytest` module) → **`369 passed in 36.99s`**
  - `pytest tests/backend -q` (isolated `.test_artifacts/backend/` + ephemeral ports, run sequentially) → **`39 passed in 31.13s`** (initial parallel run alongside `tests/unit` timed out spawning `uvicorn` on port `42933` under CPU contention; confirmed no orphan process)
  - `tests/frontend` (Playwright E2E) → **Skipped intentionally** because `tests/frontend/conftest.py` serves `frontend/dist/` directly, which was not overwritten during live preview. Re-run after rebuilding `frontend/dist` and restarting.

---

## Issue / Security / Performance / Testing Register

### Wave 2 Defect Catches & `issue_solver_1` Fixes (`RESOLVED`)

#### ISSUE-001: Email HTML Sanitizer Drops Content After `<embed>` Void Element
- **Date**: `2026-12-24` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Component / File(s)**: [`integrations/email.py`](../../integrations/email.py) (line 62)
- **Symptom / Trigger**: Caught by `function_tester_1` (`test_integrations_email.py`): `sanitize_email_html` discarded all safe HTML/text following an `<embed>` tag.
- **Root Cause**: HTML5 void element `"embed"` was placed in `_DROP_CONTENT_TAGS`; lacking a closing tag, `_drop_stack` never popped it.
- **Fix Applied**: Removed `"embed"` from `_DROP_CONTENT_TAGS`. Because `"embed"` is absent from `_ALLOWED_HTML_TAGS`, `<embed>` tags remain stripped without poisoning `_drop_stack`.
- **Verification Evidence**: `tests/unit/test_integrations_email.py` passed (`369/369` unit in `code_tester_3`); `auditor_2` Probe 1 (`embed_trailing`) passed.
- **Prevention Tip**: Never place HTML5 void elements inside stack-based content-dropping tag sets.

#### ISSUE-002: `DELETE /api/suppliers/me/products/{id}` Always Soft-Deactivates Unreferenced Products
- **Date**: `2026-12-24` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Component / File(s)**: [`backend/routers/catalog.py`](../../backend/routers/catalog.py) (lines 456–492)
- **Symptom / Trigger**: Caught by `backend_tester_1` (`test_supplier_product_delete_behavior`): unreferenced newly created products stayed in `products` with `is_active = 0`.
- **Root Cause**: Handler unconditionally executed `UPDATE products SET is_active = 0` without checking `order_items.product_id` or `rfq_quote_items.product_id` (note `rfq_items` has no `product_id` column).
- **Fix Applied**: Inside `db.write()`, check `order_items` and `rfq_quote_items`; hard-delete unreferenced rows (after deleting `price_tiers`, `cart_items`, `par_list_items`) returning `{"deleted": True, "soft": False, "id": product_id}`, and soft-deactivate referenced rows returning `{"deleted": True, "soft": True, "id": product_id, "is_active": False}`.
- **Verification Evidence**: `test_supplier_product_delete_behavior` passed (`37/37` backend in `code_tester_3`); `auditor_2` Probe 3 confirmed all 3 DB cases (unreferenced, order-referenced, RFQ-quote-referenced).
- **Prevention Tip**: Inspect actual DDL columns before writing delete reference guards.

#### ISSUE-003: Linked Invoice Panel Never Renders on `/orders/:id`
- **Date**: `2026-12-24` | **Status**: `RESOLVED` | **Severity**: `High`
- **Component / File(s)**: [`backend/services/orders.py`](../../backend/services/orders.py) (lines 694–802)
- **Symptom / Trigger**: Caught by `frontend_tester_1` (`test_multi_supplier_cart_moq_warning_split_po_and_sandbox_payment`): Linked Invoice card, `Pay Invoice (Sandbox)`, and HTML/CSV download links were hidden on `/orders/:id`.
- **Root Cause**: `fetch_order_detail` returned flat invoice aliases (`invoice_id`, `invoice_status`, etc.) without a nested `invoice` dict checked by `OrdersPage.tsx:567` (`{order.invoice && ...}`).
- **Fix Applied**: Constructed nested `result["invoice"]` (or `None`) matching the frontend `Invoice` contract while preserving original flat aliases required by existing unit/backend tests.
- **Verification Evidence**: `test_multi_supplier_cart_moq_warning_split_po_and_sandbox_payment` passed end-to-end (`20/20` E2E in `code_tester_3`); `code_tester_2` independently verified both nested `invoice` and flat `invoice_status`.
- **Prevention Tip**: Share/contract-test nested sub-objects consistently between API services and TypeScript types.

#### ISSUE-004: Split PO Checkout Confirmation Cards Render Blank Supplier Names
- **Date**: `2026-12-24` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Component / File(s)**: [`frontend/src/pages/restaurant/CartPage.tsx`](../../frontend/src/pages/restaurant/CartPage.tsx) (line 128), [`frontend/src/types/api.ts`](../../frontend/src/types/api.ts) (lines 300–302)
- **Symptom / Trigger**: Caught by `frontend_tester_1`: checkout confirmation cards showed PO numbers and totals with blank supplier headings.
- **Root Cause**: `POST /api/orders/checkout` returned `supplier_name`, while `CartPage.tsx` read `po.supplier_snapshot_name`.
- **Fix Applied**: Added optional `supplier_name?: string;` to `PurchaseOrder` and rendered `{po.supplier_snapshot_name || po.supplier_name}`.
- **Verification Evidence**: `test_multi_supplier_cart_moq_warning_split_po_and_sandbox_payment` passed (`20/20` E2E in `code_tester_3`).
- **Prevention Tip**: Define dedicated TypeScript response types for summary endpoints instead of reusing table-row interfaces.

#### ISSUE-005: Supplier Dashboard `ACTIVE POs` KPI Contradicts Subtext
- **Date**: `2026-12-24` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Component / File(s)**: [`backend/services/analytics.py`](../../backend/services/analytics.py) (line 26)
- **Symptom / Trigger**: Caught by `frontend_tester_1` (`supplier_dashboard_desktop.png`): KPI displayed `ACTIVE POs: 1` with subtext `2 awaiting confirmation` alongside 3 open rows.
- **Root Cause**: `get_supplier_dashboard` excluded `'pending'` from `active_orders` SQL (`IN ('confirmed', 'preparing', 'shipped')`), unlike `get_admin_analytics`.
- **Fix Applied**: Added `'pending'` to `active_orders` SQL status list.
- **Verification Evidence**: Visually verified by `issue_solver_1` (`ACTIVE POs: 3`, `2 awaiting confirmation`); backend & E2E suites passed in `code_tester_3`.
- **Prevention Tip**: Share status-grouping SQL constants across analytics queries.

#### ISSUE-006: `RevenueBarChart` Squishes 30-Day SVG Chart on `/admin/analytics`
- **Date**: `2026-12-24` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Component / File(s)**: [`frontend/src/components/Charts.tsx`](../../frontend/src/components/Charts.tsx) (lines 9–115)
- **Symptom / Trigger**: Caught by `frontend_tester_1` (`admin_analytics_desktop.png`): 30-day SVG chart rendered ~60px tall with unreadable axis labels.
- **Root Cause**: `viewBox` width grew linearly (`Math.max(520, data.length * 64)` → `1920`) while height stayed `220` with CSS `w-full h-auto`.
- **Fix Applied**: Fixed responsive `viewBox` to `620 × 260`, scaled `barW`/`barRadius` dynamically, added subtle 2px zero-value bars, and thinned x-axis labels when `data.length > 10`.
- **Verification Evidence**: Visually verified in `admin_analytics_desktop.png` (`issue_solver_1`); E2E chart assertions passed in `code_tester_3`.
- **Prevention Tip**: Keep SVG `viewBox` aspect ratio bounded rather than scaling width linearly with point count.

#### ISSUE-007: `GET /api/suppliers` Ignores `page` and `page_size`
- **Date**: `2026-12-24` | **Status**: `RESOLVED` | **Severity**: `Low`
- **Component / File(s)**: [`backend/routers/suppliers.py`](../../backend/routers/suppliers.py) (lines 119–197)
- **Symptom / Trigger**: Caught by `frontend_tester_1` (`landing_desktop.png`): landing spotlight requested `page_size=3&verified_only=true` and received 5 suppliers (unbalanced 3+2 grid).
- **Root Cause**: `list_suppliers` lacked `page`/`page_size` parameters and SQL `LIMIT`/`OFFSET`.
- **Fix Applied**: Implemented `page` (`>= 1`), `page_size` (`1..100`), `COUNT(*)`, `LIMIT ? OFFSET ?`, and standard pagination envelope.
- **Verification Evidence**: Independently confirmed by `code_tester_2` (`3` items returned, `total: 5`, `page_size: 3`, `total_pages` present); `landing_desktop.png` verified 3 cards in 1 row.
- **Prevention Tip**: Apply the standard pagination envelope across all collection endpoints.

#### ISSUE-008: Wave 2 UX Polish & Featured Product Diversity
- **Date**: `2026-12-24` | **Status**: `RESOLVED` | **Severity**: `Low`
- **Component / File(s)**: [`frontend/src/components/Layout.tsx`](../../frontend/src/components/Layout.tsx) (line 279), [`frontend/src/pages/restaurant/CartPage.tsx`](../../frontend/src/pages/restaurant/CartPage.tsx) (lines 412–420), [`frontend/src/pages/supplier/SupplierDashboardPage.tsx`](../../frontend/src/pages/supplier/SupplierDashboardPage.tsx) (lines 160–163), [`backend/routers/catalog.py`](../../backend/routers/catalog.py) (lines 213–231)
- **Fixes Applied**: Shortened admin sidebar label to `Outbox & Webhooks`; changed cart `Delivery Address *` input to `<textarea rows={2}>`; added `whitespace-nowrap` to supplier recent-order PO# cells; updated `sort == "featured"` to rank by `(-int(is_local), -supplier_rating, id)` and round-robin interleave by `category_slug`.
- **Verification Evidence**: Visually verified across 4 screenshots (`issue_solver_1`); `code_tester_2` confirmed `GET /api/products?sort=featured&page_size=4` returns `['produce', 'seafood', 'dairy', 'pantry']`.
- **Prevention Tip**: Capture desktop & mobile screenshots during E2E to catch clipping and repetition early.

---

### Wave 3 Iteration 1 Findings & `issue_solver_2` Fixes (`RESOLVED`)

#### SEC-001: Competitive RFQ Bid Leakage to Suppliers
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Category / Source**: Broken Access Control / Information Disclosure (`security_auditor_2 [MED-1]`)
- **Component / File(s)**: [`backend/routers/rfqs.py`](../../backend/routers/rfqs.py) (lines 44–74)
- **Risk**: `list_rfqs` exposed aggregate `quote_count` and competitors' `lowest_quote_cents` to supplier callers.
- **Fix Applied**: When `user.role == "supplier"`, scoped `quote_count` to `rq.supplier_id = ?` (`0` or `1`) and returned `NULL AS lowest_quote_cents`. Restaurant/admin views unchanged.
- **Verification Evidence**: `code_tester_3` live `./start.sh` smoke (`lowest_quote_cents: null`, `quote_count` in `{0, 1}`); `auditor_3` Probe 1 `[PASS]`.

#### SEC-002: Payment Webhook Body Cap, Type Validation & Replay/Mismatch Guards
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Category / Source**: Input Validation / Payment Integrity (`security_auditor_2 [MED-3]`, `code_reviewer_2 MED-1`)
- **Component / File(s)**: [`backend/routers/webhooks.py`](../../backend/routers/webhooks.py) (lines 17–260)
- **Fix Applied**: Enforced `MAX_WEBHOOK_BODY_BYTES = 1024 * 1024` via `Content-Length` + streaming cap (`413 PAYLOAD_TOO_LARGE`); narrowed JSON decode catch to `(UnicodeDecodeError, json.JSONDecodeError)`; enforced `isinstance(payload, dict)` and non-`bool` integer `invoice_id` (`400 INVALID_WEBHOOK_PAYLOAD`); short-circuited `invoice["status"] == "paid"` with `already_paid`; validated `amount_cents` (non-`bool` `int`), `currency` (case-insensitive), and existing `payment_intent_id` (`ignored_amount_mismatch`, `ignored_currency_mismatch`, `ignored_intent_mismatch`).
- **Verification Evidence**: `code_tester_3` live smoke (`413`, `401`, `400` non-dict/`invoice_id: true`, `ignored_amount_mismatch`, `ignored_currency_mismatch`); `auditor_3` Probe 2 `[PASS]`. *(See `SEC-008` `OPEN` for float `invoice_id` and explicit-null optional fields.)*

#### ISSUE-009: `category_mix` SQL `LEFT JOIN` Counted Cancelled Orders
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Component / File(s)**: [`backend/services/analytics.py`](../../backend/services/analytics.py) (lines 209–218)
- **Root Cause**: Caught by `auditor_2`: `LEFT JOIN purchase_orders po ON po.id = oi.order_id AND po.status != 'cancelled'` preserved `order_items` rows from cancelled POs with `NULL` `po` columns.
- **Fix Applied**: Wrapped sums in `CASE WHEN po.id IS NOT NULL THEN ... ELSE 0 END` for `oi.line_subtotal_cents` and `oi.qty`.
- **Verification Evidence**: `code_tester_3` live smoke confirmed `category_mix` sum (`503850`) matches SQL sum over non-cancelled POs; `auditor_3` Probe 3 `[PASS]`.

#### ISSUE-010: Admin Analytics Fulfillment Rate Heuristic Scaling Removed
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Component / File(s)**: [`frontend/src/pages/admin/AdminAnalyticsPage.tsx`](../../frontend/src/pages/admin/AdminAnalyticsPage.tsx) (lines 51–52)
- **Root Cause**: Caught by `code_reviewer_2 [MED-3]`: frontend applied `rawRate > 0 && rawRate <= 1 ? rawRate * 100 : rawRate` even though `backend/services/analytics.py:158` already returns `fulfillment_rate_pct` on `0–100` (inflating genuine `0.5%` rates to `50.0%`).
- **Fix Applied**: Removed heuristic; renders `rawRate.toFixed(1)` directly.
- **Verification Evidence**: `code_tester_3` live smoke (`fulfillment_rate_pct=54.5`) + `tsc`/`npm run build` exit `0` + `auditor_3` source check.

#### SEC-003: `ResendEmailAdapter` Missing HTML Sanitization
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Category / Source**: Output Encoding / XSS Defense-in-Depth (`security_auditor_2 [MED-4]`)
- **Component / File(s)**: [`integrations/email.py`](../../integrations/email.py) (lines 388–395)
- **Fix Applied**: Wrapped `str(html_body or "")` with `sanitize_email_html(...)` inside `ResendEmailAdapter.send_email` to match `SandboxOutboxEmailAdapter`.
- **Verification Evidence**: `auditor_3` Probe 4 `[PASS]` (mocked `urlopen` verified dangerous tags/URLs stripped and safe links tagged `rel="noopener noreferrer"`).

#### ISSUE-011: Invoice `payment_intent_id` TOCTOU Status Guard
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Component / File(s)**: [`backend/routers/invoices.py`](../../backend/routers/invoices.py) (lines 159–234)
- **Root Cause**: Caught by `code_reviewer_2 [MED-5]`: `UPDATE invoices SET payment_intent_id = ...` lacked a status predicate against concurrent transitions to `paid`/`void`.
- **Fix Applied**: Added `AND status IN ('unpaid', 'pending', 'failed')` to both `create_pay_intent` and `sandbox_confirm_payment` updates, raising `409 INVOICE_STATUS_CONFLICT` if `cur.rowcount != 1`.
- **Verification Evidence**: `auditor_3` Probe 5 `[PASS]` (direct + simulated concurrent status flip raised `409 INVOICE_STATUS_CONFLICT`).

#### SEC-004: Supplier Targeted-RFQ Thread Scoping
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Low`
- **Category / Source**: Broken Access Control (`security_auditor_2 [LOW-1]`, `code_reviewer_2 LOW-1`)
- **Component / File(s)**: [`backend/routers/messages.py`](../../backend/routers/messages.py) (lines 113–126)
- **Fix Applied**: Selected `target_supplier_id` when linking `rfq_id` in `create_thread`; raised `403 FORBIDDEN` when a supplier links an RFQ targeted to a different supplier.
- **Verification Evidence**: `auditor_3` Probe 6 `[PASS]`.

#### SEC-005: Supplier Session Revocation & RFQ Verification/Suspension Enforcement
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Medium`
- **Category / Source**: Session Management & Authorization (`security_auditor_2 [MED-2]`)
- **Component / File(s)**: [`backend/routers/admin.py`](../../backend/routers/admin.py) (lines 90–135), [`backend/routers/rfqs.py`](../../backend/routers/rfqs.py) (lines 86–94), [`backend/services/rfq.py`](../../backend/services/rfq.py) (lines 121–131, 310–338)
- **Fix Applied**: Supplier suspension deletes rows in `sessions` (`DELETE FROM sessions WHERE user_id = ?`). `create_rfq`/`accept_quote` reject suspended restaurants (`403 ACCOUNT_SUSPENDED`); `submit_quote` rejects suspended (`403 ACCOUNT_SUSPENDED`) or non-`verified` (`403 SUPPLIER_UNVERIFIED`) suppliers; `accept_quote` rejects quotes whose supplier is no longer `verified` (`403 SUPPLIER_UNVERIFIED`). *(Restaurant session revocation deferred per `SEC-007`; supplier re-login gap tracked in `SEC-006`.)*
- **Verification Evidence**: `auditor_3` Probe 7 `[PASS]`; `tests/backend` `37/37` passed in `code_tester_3`.

#### ISSUE-012: Root `pytest.ini` for `tests/backend/__init__.py` Shadowing
- **Date**: `2026-12-25` | **Status**: `RESOLVED` | **Severity**: `Low`
- **Component / File(s)**: [`pytest.ini`](../../pytest.ini) (43 bytes)
- **Root Cause**: Bare `pytest tests/unit` inserted `tests/` ahead of repo root on `sys.path`, shadowing `backend` with `tests/backend` (`ModuleNotFoundError: No module named 'backend.errors'`).
- **Fix Applied**: Added `pytest.ini` with `[pytest]` / `addopts = --import-mode=importlib`.
- **Verification Evidence**: `code_tester_3` (`369 passed in 3.37s`) and `auditor_3` (`369 passed in 3.30s`) passed bare `pytest tests/unit` with zero extra flags.

---

### Open & Deferred Follow-Ups (`OPEN` / `DEFERRED`)

#### SEC-006: Suspended Supplier Re-Login Gap
- **Date**: `2026-12-25` | **Status**: `RESOLVED` (`LOG-007`) | **Severity**: `Medium` (non-blocking)
- **Component / File(s)**: [`backend/routers/auth.py`](../../backend/routers/auth.py) (lines 200–232), [`tests/backend/test_02_auth_csrf_rbac.py`](../../tests/backend/test_02_auth_csrf_rbac.py)
- **Risk**: Previously `auth.py:login` checked `users.is_active` only — not `suppliers.verification_status == 'suspended'`, allowing suspended suppliers to obtain a new session cookie.
- **Fix Applied**: Selected `role` on login and, inside `db.write()` after password verification and `is_active` check, checked `suppliers.verification_status == 'suspended'` and raised `403 ACCOUNT_SUSPENDED` (`pending` suppliers remain able to log in).
- **Verification Evidence**: `test_suspended_supplier_cannot_login_while_pending_supplier_can` passed (`39/39` backend tests in `LOG-007`). Preview server restarted on port `8000` (`LOG-008`).

#### SEC-007: Restaurant Session Revocation Conflict With Locked Backend Test
- **Date**: `2026-12-25` | **Status**: `DEFERRED` | **Severity**: `Low`
- **Component / File(s)**: [`backend/routers/admin.py`](../../backend/routers/admin.py) (lines 131–134), [`tests/backend/test_09_admin_analytics_perf.py`](../../tests/backend/test_09_admin_analytics_perf.py) (lines 33–50)
- **Rationale**: `test_09_admin_analytics_perf.py` explicitly asserts that a suspended restaurant's existing session stays valid to receive `200` on cart endpoints, `403 ACCOUNT_SUSPENDED` on checkout, and `200` again after restoration. Action endpoints (`checkout`, `create_rfq`, `accept_quote`) enforce `ACCOUNT_SUSPENDED` directly. Revisit only if test contract changes (`ADR-008`).

#### TEST-001: Pre-Existing E2E Timing Race on `Mark Delivered`
- **Date**: `2026-12-25` | **Status**: `RESOLVED` (`LOG-008`) | **Severity**: `Medium` (non-blocking)
- **Component / File(s)**: [`frontend/src/pages/supplier/SupplierOrdersPage.tsx`](../../frontend/src/pages/supplier/SupplierOrdersPage.tsx) (lines 50–57), [`tests/frontend/test_tier3_fulfillment.py`](../../tests/frontend/test_tier3_fulfillment.py) (lines 133–139)
- **Symptom / Trigger**: Failed once during `issue_solver_2` full E2E run (`19/20`), passed on rerun (`1/1`) and in `code_tester_3` full run (`20/20`).
- **Root Cause**: `expect(po_row).to_contain_text(re.compile(r"delivered", re.I))` matched the `"Mark Delivered"` button text before `POST /orders/{id}/status` committed; `SupplierOrdersPage.tsx:50` also sent `tracking_note` on `'delivered'`, wiping `order.tracking_note` so the old single-match `get_by_text(tracking_text)` only passed when the timeline event existed alone.
- **Fix Applied**: Only include `tracking_note` in the status payload when `nextStatus === 'shipped'`, assert `po_row.locator("td").nth(2)` matches `^delivered$` (case-insensitive), and explicitly assert `tracking_text` in both `get_by_role("definition")` (PO summary) and `get_by_role("list")` (timeline event) in `test_tier3_fulfillment.py`.
- **Verification Evidence**: Rebuilt `frontend/dist/` (`npx tsc --noEmit && npm run build`, exit `0`, zero chunk warnings). Full `tests/frontend` run passed `19/20` (surfacing the strict-mode duplicate match once `tracking_note` was preserved); after tightening the assertion, `tests/frontend/test_tier3_fulfillment.py` passed **`2/2` in `22.37s`** (`LOG-008`).

#### SEC-008: Webhook Float `invoice_id` Truncation & Explicit-`null` Optional Fields
- **Date**: `2026-12-25` | **Status**: `RESOLVED` (`LOG-007`) | **Severity**: `Low`
- **Component / File(s)**: [`backend/routers/webhooks.py`](../../backend/routers/webhooks.py) (lines 55–64, 132–147), [`tests/backend/test_08_payments_webhooks_invoices.py`](../../tests/backend/test_08_payments_webhooks_invoices.py)
- **Source**: `auditor_3` Caveats 1–2 (`[OBS] Float invoice_id=1.9 webhook result: ... invoice_id: 1`).
- **Fix Applied**: Require strict non-`bool` `int` or ASCII digit-only `str` for `invoice_id` (rejecting floats like `1.9` and non-digit strings with `400 INVALID_WEBHOOK_PAYLOAD`); treat explicit JSON `null` (and non-string `currency`) for `amount_cents`, `currency`, and `payment_intent_id` as mismatch statuses (`ignored_amount_mismatch`, `ignored_currency_mismatch`, `ignored_intent_mismatch`).
- **Verification Evidence**: `test_webhook_rejects_float_invoice_id_and_explicit_null_fields` passed (`39/39` backend tests in `LOG-007`). Preview server restarted on port `8000`; unauthenticated bad-signature probe returned `401` (`LOG-008`).

#### SEC-009: `sanitize_csv_cell` Leading `\n` Preservation
- **Date**: `2026-12-25` | **Status**: `DEFERRED` | **Severity**: `Info`
- **Component / File(s)**: [`backend/security.py`](../../backend/security.py) (line 140)
- **Detail**: Checks `("=", "+", "-", "@", "\t", "\r")`; omits `"\n"`. Intentionally left untouched and documented by `test_newline_leading_cell_current_behavior_documented`. Revisit alongside unit test contract if desired.

#### ISSUE-013: `.env.example` Missing 11 Optional Env Vars & `.env` Not Auto-Loaded
- **Date**: `2026-12-25` | **Status**: `RESOLVED` (`LOG-007`) | **Severity**: `Low`
- **Component / File(s)**: [`.env.example`](../../.env.example), [`backend/config.py`](../../backend/config.py), [`integrations/storage.py`](../../integrations/storage.py), [`start.sh`](../../start.sh)
- **Fix Applied**: Documented `ENVIRONMENT`, `DATABASE_PATH`, `STATIC_DIST_DIR`, `SESSION_TTL_HOURS`, `AUTH_RATE_LIMIT_MAX`, `AUTH_RATE_LIMIT_WINDOW_SECONDS`, `DEFAULT_TAX_RATE_BPS`, `SESSION_SECRET`, `ALLOWED_ORIGINS`, `DEMO_SEED_PASSWORD`, `S3_REGION` (uncommented optional default `auto`), plus `HOST`/`PORT` for `start.sh`, with a clear header note explaining that neither `start.sh` nor `backend/config.py` auto-loads `.env` (`set -a && source .env && set +a`).

#### ISSUE-014: Non-Blocking Static Analysis, Bundle Size & Type Drift Notes
- **Date**: `2026-12-25` | **Status**: `PARTIAL` (`LOG-007` / `LOG-008`) | **Severity**: `Low` / `Nit`
- **Component / File(s)**: `backend/`, `integrations/`, `frontend/vite.config.ts`, `frontend/src/types/api.ts`, `frontend/src/context/AuthContext.tsx`, `frontend/src/pages/public/MarketplacePage.tsx`, `frontend/src/pages/shared/MessagesPage.tsx`, `backend/routers/messages.py`, `backend/main.py`
- **Resolved in `LOG-007` / `LOG-008`**:
  - Added `manualChunks` (`react`, `icons`) in [`frontend/vite.config.ts`](../../frontend/vite.config.ts): rebuilt `frontend/dist/` cleanly in `5.33s` with zero `>500 kB` chunk warning (`index-nz1FosNA.js` `451.54 kB`, gzip `116.16 kB`; `react-Cgdr_Vyc.js` `52.66 kB`; `icons-Ycjk46G8.js` `26.21 kB`; `index-B0Lu4dKw.css` `40.57 kB`). Live server serves all 4 assets with HTTP `200`.
  - Replaced the 3 silent `.catch(() => {})` calls (`AuthContext.tsx`, `MarketplacePage.tsx`, `MessagesPage.tsx`) with contextual `console.warn(...)` handlers.
  - Fixed the 2 `mypy` narrowing mismatches in [`backend/routers/messages.py`](../../backend/routers/messages.py) (original lines 44 and 94).
- **Remaining Non-Blocking Notes**:
  - `ruff check backend integrations` (`code_tester_2`): `127` findings (`91 B008` FastAPI `Depends()` defaults, `36` non-`B008` incl. `S110`/`BLE001` at `integrations/payments.py:371`; `webhooks.py` `BLE001` was narrowed in `SEC-002`).
  - `mypy backend integrations --ignore-missing-imports`: `34` remaining `int(cursor.lastrowid)` `int | None` errors across codebase (incl. `messages.py:140,310` and `notifications.py:30`).
  - `frontend/src/types/api.ts` drift & residual non-blocking comments from `code_reviewer_3` (`2` MED, `5` LOW, `5` NIT) and `backend/main.py:45-60,219` (`os.environ` mutation during `_build_integration_bundle`, import-time `create_app()`).

---

## 2026-12-25 — M4: Final Documentation, `mypy` Zero-Error & `ruff` Hygiene Pass

- **Record ID**: `LOG-009`
- **Status**: `RESOLVED`
- **Changes Applied**:
  - Added root [`README.md`](../../README.md) documenting quick start (`./start.sh`), stack, sandbox demo accounts, `.env.example` usage, features (`F1`–`F13`), test commands, and repository layout.
  - Added `require_lastrowid(rowid: int | None) -> int` in [`backend/db.py`](../../backend/db.py) and replaced `34` `int(...lastrowid)` calls across `backend/` (`notifications.py`, `orders.py`, `reviews.py`, `messages.py`, `catalog.py`, `par_lists.py`, `seed.py`, `auth.py`, `rfq.py`, `rfqs.py`).
  - Narrowed `data: dict[str, Any]` in [`backend/routers/webhooks.py`](../../backend/routers/webhooks.py) (lines 51–52), clearing all `7` `union-attr`/`operator` errors.
  - Narrowed Stripe error body exception handling in [`integrations/payments.py`](../../integrations/payments.py) (lines 371–372) from blind `Exception` to `(OSError, UnicodeDecodeError, ValueError, TypeError)` with debug logging.
  - Ran safe `ruff check backend integrations --fix --ignore B008,BLE001,S110,TRY004,PIE810` (`51` fixed; `2` `SIM102` style items intentionally left untouched).
- **Verification Results**:
  - `mypy backend integrations --ignore-missing-imports` → **`Success: no issues found in 38 source files`** (down from `41` errors)
  - `python3 -m compileall -q backend integrations` → exit `0`
  - `tests/unit` → **`369 passed in 5.58s`**
  - `tests/backend` → **`38 passed`** + `1` transient `scrypt` startup timeout in `test_idempotent_seed_on_second_restart`; targeted rerun passed (**`1 passed in 3.10s`**)
  - Live preview server restarted on port `8000` (`./start.sh`).

---

## 2026-12-25 — M5: Mobbin-Style UI/UX Upgrade (P1–P7)

- **Record ID**: `LOG-010`
- **Status**: `RESOLVED`
- **Workflow**: Registered and executed `plan-consultant`, `ui-builder`, `frontend-tester`, `code-reviewer`, `issue-solver`, and `build-logger` from `dev-agent-team`. Direct authenticated Mobbin access was unavailable, so patterns benchmarked Faire, Instacart Business, Choco, Stripe Dashboard, and Toast.
- **Changes Applied (`15` files under `frontend/src/`)**:
  - **P1**: [`ui.tsx`](../../frontend/src/components/ui.tsx) (`StatCard` baseline alignment, `ProgressBar` smooth transition), [`index.css`](../../frontend/src/index.css) (`.no-scrollbar`, focus rings, `@layer components` for `.editorial-card`, Tailwind v4 `@utility` for `animate-fade-in` / `animate-sheet-up`), [`Modal.tsx`](../../frontend/src/components/Modal.tsx) (mobile bottom sheet + grab handle + focus save/trap/restore + `onCloseRef`).
  - **P2**: [`MarketplacePage.tsx`](../../frontend/src/pages/public/MarketplacePage.tsx) (sticky desktop toolbar, `"Search items or SKUs…"` non-clipping mobile placeholder, clear `×`, active filter count badge, single-row category rail, dismissible active filter chips).
  - **P3**: [`ProductCard.tsx`](../../frontend/src/components/ProductCard.tsx) (`Save X% · From ...` pill, framed artwork divider, un-crowded supplier row, `whitespace-nowrap` `MOQ {n}`, `"{n} in cart"` pill).
  - **P4**: [`CartPage.tsx`](../../frontend/src/pages/restaurant/CartPage.tsx) (MOQ readiness pills, `CheckCircle2` on met meters, `"Browse supplier →"` gap link, readiness count & `Bulk tier savings` row, sticky mobile checkout bar `<div>` preserving `section.editorial-card` count, reduced-motion smooth-scroll guard).
  - **P5**: [`OrdersPage.tsx`](../../frontend/src/pages/restaurant/OrdersPage.tsx) (connected horizontal fulfillment progress bar with active `ring-4` halo, cancelled order banner, sticky right sidebar, vertical Google Maps route schematic with ETA/distance pill & `delivery_instructions`, `rel="noopener noreferrer"`).
  - **P6**: [`Charts.tsx`](../../frontend/src/components/Charts.tsx) (right-edge label spacing, separate `hoveredIdx`/`focusedIdx`, `focus-visible` stroke, `Escape` dismissal, `aria-describedby` tooltip, top-edge flip for tall bars), [`SupplierDashboardPage.tsx`](../../frontend/src/pages/supplier/SupplierDashboardPage.tsx) (`lg:col-span-8`/`lg:col-span-4` split eliminating `Recent Orders` clipping), [`AdminAnalyticsPage.tsx`](../../frontend/src/pages/admin/AdminAnalyticsPage.tsx) (`Unrated` text instead of `0.0` hollow stars).
  - **P7**: [`LandingPage.tsx`](../../frontend/src/pages/public/LandingPage.tsx) (inline `BadgeCheck` bound to final word via `whitespace-nowrap`), [`SupplierOrdersPage.tsx`](../../frontend/src/pages/supplier/SupplierOrdersPage.tsx) (single-row mobile status tabs), [`Layout.tsx`](../../frontend/src/components/Layout.tsx) (40px mobile tap targets, drawer `Escape` + scroll lock, `motion-reduce:active:scale-100`), [`SuppliersPage.tsx`](../../frontend/src/pages/public/SuppliersPage.tsx) (sticky desktop bar + clear button), [`InvoicesPage.tsx`](../../frontend/src/pages/restaurant/InvoicesPage.tsx) (`rel="noopener noreferrer"`).
- **Verification Results**:
  - `npx tsc --noEmit && npm run build` → exit `0`, zero warnings (`index-D9xL6nBL.js` `467.78 kB`, `index-DJMgD4nl.css` `47.62 kB`, `4.58s`).
  - `code-reviewer` re-review → **`APPROVE WITH COMMENTS`** (`0` Critical, `0` High, `0` Medium; all `5` prior Medium findings resolved).
  - `frontend-tester` full Playwright E2E → **`20 passed in 76.41s`** (`0` runtime/console/page/asset errors).
  - Follow-up mobile polish fixes (`MarketplacePage.tsx` placeholder + `LandingPage.tsx` final-word `BadgeCheck` wrap): `test_tier1_discovery.py` **`4 passed in 9.80s`**, `test_responsive_a11y_runtime.py` **`7 passed in 27.87s`**, both mobile screenshot crops visually verified clean.


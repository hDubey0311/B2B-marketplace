# PantryBridge — Contract Traceability Checklist

> **Source of Truth**: `/home/antigravity/PROJECT.md`
> **Last Updated**: `2026-12-25` (M3 Wave 3 Iter 2 `PASS` — `426/426` tests, `./start.sh` smoke PASS, `auditor_3` `CLEAN`)
> **Note**: All 13 features (`F1`–`F13`), 25 SQLite tables, and 62 REST endpoints have been implemented (Wave 1), tested (Wave 2 + `issue_solver_1`), remediated (Wave 3 Iter 1 + `issue_solver_2`), and verified (Wave 3 Iter 2). Non-blocking follow-ups are noted inline and tracked in [`BUILD_LOG.md`](./BUILD_LOG.md).

---

## 1. Feature Matrix (`F1`–`F13`)

| ID | Feature | Scope Summary | Wave 1 Owners | Verification Evidence (Wave 2/3) | Status |
|---|---|---|---|---|---|
| `F1` | Auth, Roles & Profiles | Register/login/logout (`restaurant`, `supplier`, seeded `admin`), HttpOnly `pb_session` cookie (SHA-256 hashed), RBAC, CSRF `X-Requested-With`, verification statuses | `app-builder`, `ui-builder` | `test_security.py` (48), `test_02_auth_csrf_rbac.py` (6), `test_03_idor_isolation.py` (2), `code_tester_3` smoke (`401`/`403`/`200` CSRF), `auditor_3` Probe 7 (`SEC-005` resolved; see `SEC-006` `OPEN`, `SEC-007` `DEFERRED`) | `VERIFIED` |
| `F2` | Supplier Catalog & Bulk Pricing | Supplier CRUD for products, categories, SKUs, units, MOQ, stock, active/paused toggle, lead times, organic/local tags, `price_tiers` | `app-builder`, `ui-builder` | `test_pricing.py` (60), `test_04_catalog_suppliers_inputs.py` (4, incl. `ISSUE-002` delete fix), `test_tier3_fulfillment.py` CRUD E2E | `VERIFIED` |
| `F3` | Multi-Supplier Discovery & Search | Keyword search, category/tag/in-stock/max-MOQ/verified filters, sort (`featured`/`price_asc`/`price_desc`/`rating`/`distance`), storefronts w/ distance & ETA | `app-builder`, `ui-builder`, `api-integrator` | `test_integrations_geocoding.py` (22), `test_04_catalog_suppliers_inputs.py`, `ISSUE-007` pagination & `ISSUE-008` featured round-robin verified by `code_tester_2`/`code_tester_3`, `test_tier1_discovery.py` (4) | `VERIFIED` |
| `F4` | Smart Cart → Per-Supplier PO Split | Server-persisted cart grouped by supplier, live tiered pricing, MOQ & free-delivery bars, atomic `BEGIN IMMEDIATE` checkout splitting POs + invoices w/ `Idempotency-Key` | `app-builder`, `ui-builder` | `test_05_cart_checkout_concurrency.py` (4, incl. concurrent `[201, 409]` race), `ISSUE-004` supplier name fix, `test_tier2_checkout.py` (2) | `VERIFIED` |
| `F5` | Order Lifecycle & 1-Click Reorder | State machine (`pending → confirmed → preparing → shipped → delivered` \| `cancelled` w/ stock restore & invoice void), immutable snapshots, `order_events`, reorder | `app-builder`, `ui-builder` | `test_orders_state_machine.py` (120, full 108-case matrix), `test_06_orders_lifecycle_reorder.py` (3), `ISSUE-003` nested `invoice` fix, `test_tier3_fulfillment.py` (see `TEST-001` `OPEN` timing race) | `VERIFIED` |
| `F6` | RFQ (Request for Quote) → PO | Targeted/open RFQs; supplier itemized quotes & revisions; compare & accept 1 quote → atomic PO + invoice (competing quotes → `rejected`) | `app-builder`, `ui-builder` | `test_07_rfq_par_messages_reviews.py` (4), `code_tester_3` live probe & `auditor_3` Probes 1 & 7 (`SEC-001` bid privacy, `SEC-005` suspension/verification), `test_tier4_workflows_and_errors.py` | `VERIFIED` |
| `F7` | Par Lists / Recurring Templates | Named prep templates w/ frequency tags, on-hand delta (`max(0, par_qty - on_hand)`), 1-click Load to Cart | `app-builder`, `ui-builder` | `test_pricing.py` delta unit tests, `test_07_rfq_par_messages_reviews.py`, `test_tier4_workflows_and_errors.py` | `VERIFIED` |
| `F8` | In-App Messaging & Notifications | Participant-scoped threads linked to orders/RFQs, unread counts, notification feed | `app-builder`, `ui-builder` | `test_07_rfq_par_messages_reviews.py`, `test_10_extra_edge_cases.py` Unicode/emoji, `auditor_3` Probe 6 (`SEC-004` targeted RFQ scoping), `test_tier4_workflows_and_errors.py` | `VERIFIED` |
| `F9` | Payments, Invoices & HMAC Webhooks | Payment adapter intents, sandbox confirm routed through real HMAC-SHA256 raw-body verifier + `300s` replay/idempotency guard, safe HTML & CSV downloads | `api-integrator`, `app-builder`, `ui-builder` | `test_integrations_payments.py` (38), `test_08_payments_webhooks_invoices.py` (3), `code_tester_3` live webhook probes & `auditor_3` Probes 2 & 5 (`SEC-002`, `ISSUE-011` resolved; see `SEC-008` `OPEN`, `SEC-009` `DEFERRED`) | `VERIFIED` |
| `F10` | Verified-Order Reviews & Ratings | Delivered-PO-only reviews (1 per order), overall + sub-ratings, single supplier reply, transactional `avg_rating`/`review_count` recompute | `app-builder`, `ui-builder` | `test_07_rfq_par_messages_reviews.py`, `test_tier3_fulfillment.py` | `VERIFIED` |
| `F11` | Admin Moderation & Analytics | Verification/suspension, review hiding, GMV/AOV/fulfillment KPIs, SVG time-series & category charts, formula-neutralized CSV export, outbox & webhook log views | `app-builder`, `ui-builder` | `test_09_admin_analytics_perf.py` (2), `ISSUE-005`/`ISSUE-006`/`ISSUE-009`/`ISSUE-010` resolved, `code_tester_3` live `fulfillment_rate_pct=54.5` & `category_mix=503850`, `auditor_3` Probe 3, `test_tier4_workflows_and_errors.py` | `VERIFIED` |
| `F12` | External Integration Adapters | Swappable stdlib adapters + deterministic local sandbox defaults (`payments`, `email`, `geocoding`, `storage`) + `.env.example` | `api-integrator` | `test_integrations_{config,payments,email,geocoding,storage,factory}.py` (121 unit tests), `ISSUE-001` & `SEC-003` resolved, `auditor_3` Probe 4 (see `ISSUE-013` `OPEN` `.env.example`) | `VERIFIED` |
| `F13` | Rich Deterministic Seed Data | 1 admin, 4 restaurants, 6 suppliers (5 verified + 1 pending), 32 products w/ bulk tiers, orders across all statuses, RFQs w/ quotes, par lists, threads, invoices, reviews, notifications | `app-builder` | `test_01_health_boot_schema.py` idempotent cold-start verification (11 users, 4 restaurants, 6 suppliers incl. 1 pending, 8 categories, 32 products), `code_tester_3` `./start.sh` smoke | `VERIFIED` |

---

## 2. Database Schema Traceability (25 SQLite Tables)

All columns use `snake_case`, money uses integer cents (`_cents`), timestamps use ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`). WAL mode enabled.

| # | Table Name | Domain / Feature Link | Primary Owner | Key Contract / Constraint Notes |
|---|---|---|---|---|
| 1 | `schema_version` | Schema Mgmt | `app-builder` | Tracks schema revision |
| 2 | `users` | `F1` | `app-builder` | Roles (`restaurant`, `supplier`, `admin`), `scrypt` password hash |
| 3 | `sessions` | `F1` | `app-builder` | Stores SHA-256 hash of `pb_session` token |
| 4 | `restaurants` | `F1`, `F3`, `F11` | `app-builder` | Org profile, location, verification status |
| 5 | `suppliers` | `F1`, `F2`, `F3`, `F10`, `F11` | `app-builder` | Storefront profile, service radius, `avg_rating`, `review_count`, verification |
| 6 | `categories` | `F2`, `F3` | `app-builder` | Product taxonomy (8 illustrated categories) |
| 7 | `products` | `F2`, `F3`, `F4` | `app-builder` | SKU, unit, MOQ, stock qty, active/paused, lead time, tags |
| 8 | `price_tiers` | `F2`, `F4` | `app-builder` | Bulk quantity breakpoints + integer `_cents` tier prices |
| 9 | `cart_items` | `F4`, `F7` | `app-builder` | Server-persisted per-restaurant cart lines |
| 10 | `purchase_orders` | `F4`, `F5`, `F6`, `F11` | `app-builder` | Per-supplier POs, lifecycle state, immutable totals, `delivered_at` |
| 11 | `order_items` | `F4`, `F5` | `app-builder` | Immutable line snapshots at order time |
| 12 | `order_events` | `F5` | `app-builder` | Audit timeline for PO status transitions |
| 13 | `invoices` | `F4`, `F5`, `F6`, `F9` | `app-builder` | Linked to PO, `_cents` amounts, voided on unpaid cancellation |
| 14 | `webhook_events` | `F9`, `F11` | `app-builder` | `UNIQUE(event_id)` replay/idempotency guard |
| 15 | `idempotency_keys` | `F4` | `app-builder` | Supports `Idempotency-Key` on `POST /api/orders/checkout` |
| 16 | `rfqs` | `F6` | `app-builder` | Targeted/open RFQs, status (`open`/`quoted`/`accepted`/`closed`/`cancelled`) |
| 17 | `rfq_items` | `F6` | `app-builder` | Requested line items |
| 18 | `rfq_quotes` | `F6` | `app-builder` | Supplier quotes; competing quotes marked `rejected` on accept |
| 19 | `rfq_quote_items` | `F6` | `app-builder` | Itemized quote pricing |
| 20 | `par_lists` | `F7` | `app-builder` | Named recurring prep templates w/ frequency tags |
| 21 | `par_list_items` | `F7` | `app-builder` | Par quantities for `max(0, par_qty - on_hand)` delta |
| 22 | `message_threads` | `F8` | `app-builder` | Participant-scoped threads linked to orders/RFQs |
| 23 | `messages` | `F8` | `app-builder` | Thread message bodies & read tracking |
| 24 | `notifications` | `F8` | `app-builder` | User notification feed & read state |
| 25 | `reviews` | `F10`, `F11` | `app-builder` | 1 per delivered PO, sub-ratings, single supplier reply, moderation flag |

**Count Verification**: `25 / 25` tables matched to `/home/antigravity/PROJECT.md`, verified in SQLite (`PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`) by `backend_tester_1`, `code_tester_2`, and `auditor_2`.

---

## 3. REST API Route Groups (Base `/api` — 14 Groups, 62 Locked Endpoints)

| # | Route Group | Router File | Feature | Locked Endpoints | Count |
|---|---|---|---|---|---|
| 1 | Health | `backend/routers/health.py` | Ops | `GET /api/health` | 1 |
| 2 | Auth | `backend/routers/auth.py` | `F1` | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `GET /api/auth/demo-accounts` | 5 |
| 3 | Catalog | `backend/routers/catalog.py` | `F2`, `F3` | `GET /api/categories`, `GET /api/products`, `GET /api/products/{id}`, `POST /api/suppliers/me/products`, `PATCH /api/suppliers/me/products/{id}`, `DELETE /api/suppliers/me/products/{id}` | 6 |
| 4 | Suppliers | `backend/routers/suppliers.py` | `F2`, `F3` | `GET /api/suppliers`, `GET /api/suppliers/{id}`, `GET /api/suppliers/me/dashboard`, `PATCH /api/suppliers/me/profile`, `GET /api/suppliers/me/products` | 5 |
| 5 | Cart | `backend/routers/cart.py` | `F4` | `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{product_id}`, `DELETE /api/cart/items/{product_id}`, `DELETE /api/cart` | 5 |
| 6 | Orders | `backend/routers/orders.py` | `F4`, `F5` | `POST /api/orders/checkout` (`Idempotency-Key`), `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/status`, `POST /api/orders/{id}/reorder` | 5 |
| 7 | RFQs | `backend/routers/rfqs.py` | `F6` | `GET /api/rfqs`, `POST /api/rfqs`, `GET /api/rfqs/{id}`, `POST /api/rfqs/{id}/quotes`, `POST /api/rfqs/{id}/quotes/{quote_id}/accept`, `POST /api/rfqs/{id}/cancel` | 6 |
| 8 | Par Lists | `backend/routers/par_lists.py` | `F7` | `GET /api/par-lists`, `POST /api/par-lists`, `PATCH /api/par-lists/{id}`, `DELETE /api/par-lists/{id}`, `POST /api/par-lists/{id}/load-to-cart` | 5 |
| 9 | Messages | `backend/routers/messages.py` | `F8` | `GET /api/messages/threads`, `POST /api/messages/threads`, `GET /api/messages/threads/{id}`, `POST /api/messages/threads/{id}/messages` | 4 |
| 10 | Notifications | `backend/routers/notifications.py` | `F8` | `GET /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all` | 3 |
| 11 | Invoices & Payments | `backend/routers/invoices.py` | `F9` | `GET /api/invoices`, `GET /api/invoices/{id}`, `POST /api/invoices/{id}/pay-intent`, `POST /api/invoices/{id}/sandbox-confirm`, `GET /api/invoices/{id}/download?format=html\|csv` | 5 |
| 12 | Webhooks | `backend/routers/webhooks.py` | `F9` | `POST /api/webhooks/payments` | 1 |
| 13 | Reviews | `backend/routers/reviews.py` | `F10` | `POST /api/orders/{id}/review`, `POST /api/reviews/{id}/reply` | 2 |
| 14 | Admin | `backend/routers/admin.py` | `F11` | `GET /api/admin/analytics`, `GET /api/admin/organizations`, `PATCH /api/admin/suppliers/{id}/verification`, `PATCH /api/admin/restaurants/{id}/verification`, `GET /api/admin/reviews`, `PATCH /api/admin/reviews/{id}/moderation`, `GET /api/admin/export/orders.csv`, `GET /api/admin/sandbox/outbox`, `GET /api/admin/sandbox/webhooks` | 9 |

**Total**: `14` route groups, `62` locked REST endpoints — verified in OpenAPI (`app_builder_1`) and exercised across `tests/backend` (`37/37`) + live `./start.sh` smoke (`code_tester_3`).

---

## 4. Cross-Cutting Interface Contracts

### Envelopes
- **Error (4xx/5xx)**: `{"error": {"code": "STRING_CODE", "message": "Human readable", "details": {}}}`
- **Pagination**: `{"items": [...], "total": 32, "page": 1, "page_size": 20, "total_pages": 2}`

### Auth, CSRF & Webhook Headers
- **Cookie**: `pb_session` (`HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when `COOKIE_SECURE=1`), SHA-256 hash stored in `sessions`.
- **CSRF**: `X-Requested-With: PantryBridge` required on cookie-authenticated mutations (`POST`/`PATCH`/`PUT`/`DELETE`). Exempt: `/api/webhooks/payments`, `/api/auth/login`, `/api/auth/register`.
- **Webhook Signature**: `X-PantryBridge-Signature: t=<unix_ts>,v1=<hmac_sha256_hex>` signed over `f"{t}.".encode("utf-8") + raw_body_bytes` with `PAYMENT_WEBHOOK_SECRET`, replay tolerance `300s`.

### State Machines
- **Purchase Order**:
  - `pending` → `confirmed` (`supplier`/`admin`) | `cancelled` (`restaurant`/`supplier`/`admin` → restores stock & voids unpaid invoice)
  - `confirmed` → `preparing` (`supplier`/`admin`) | `cancelled` (`supplier`/`admin` → restores stock & voids unpaid invoice)
  - `preparing` → `shipped` (`supplier`/`admin`, optional `tracking_note`)
  - `shipped` → `delivered` (`supplier`/`restaurant`/`admin`; sets `delivered_at`)
  - `delivered` / `cancelled` → terminal (`409 INVALID_STATUS_TRANSITION` on invalid transition)
- **RFQ**:
  - `open` → `quoted` (auto on first quote) → `accepted` (restaurant accepts 1 quote → atomic PO + invoice, competing quotes → `rejected`) | `closed` | `cancelled`

### Integration Factory (`integrations/factory.py`)
`get_integrations(config: IntegrationConfig | None = None) -> IntegrationBundle`:
- `payments`: `create_payment_intent`, `sign_webhook`, `verify_webhook`, `build_signed_event`, `webhook_secret`
- `email`: `send_email`, `list_outbox`
- `geocoding`: `geocode`, `distance_miles`, `estimate_delivery`
- `storage`: `save_bytes`, `read_bytes`, `render_invoice_html`

---

## 5. Strict Disjoint Ownership Boundaries (Waves 1–3)

| Wave | Agent Role | Exclusive Write Paths | Forbidden Paths |
|---|---|---|---|
| Wave 1 | `api-integrator` | `/home/antigravity/pantrybridge/integrations/`, `/home/antigravity/pantrybridge/.env.example` | `backend/`, `frontend/`, `docs/`, `tests/` |
| Wave 1 | `app-builder` | `/home/antigravity/pantrybridge/backend/`, `.gitignore`, `requirements.txt`, `start.sh` | `integrations/`, `frontend/`, `docs/`, `tests/` |
| Wave 1 | `ui-builder` | `/home/antigravity/pantrybridge/frontend/` | `backend/`, `integrations/`, `docs/`, `tests/`, root configs |
| Wave 1 | `build-logger` | `/home/antigravity/pantrybridge/docs/engineering-log/` | `backend/`, `frontend/`, `integrations/`, `tests/`, root configs |
| Wave 2 | `function-tester` | `/home/antigravity/pantrybridge/tests/unit/` | App source, `tests/backend/`, `tests/frontend/` |
| Wave 2 | `backend-tester` | `/home/antigravity/pantrybridge/tests/backend/` | App source, `tests/unit/`, `tests/frontend/` |
| Wave 2 | `frontend-tester` | `/home/antigravity/pantrybridge/tests/frontend/` | App source, `tests/unit/`, `tests/backend/` |
| Wave 3 | `code-tester`, `security-auditor`, `code-reviewer`, `teamwork_preview_auditor` | Verification reports / handoffs (+ `issue-solver` targeted fixes only when assigned) | Unassigned modules |

**Workspace Hygiene Policy**: No agent uses `/tmp`. Runtime files reside in `/home/antigravity/pantrybridge/data/`; test artifacts reside in `/home/antigravity/pantrybridge/.test_artifacts/`.

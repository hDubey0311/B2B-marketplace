# PantryBridge — Engineering Log Index

> **Project**: PantryBridge (*"Farm-to-pass wholesale, without the clipboard."*)
> **App Root**: `/home/antigravity/pantrybridge`
> **Log Location**: `/home/antigravity/pantrybridge/docs/engineering-log/`
> **Updated**: `2026-12-25` (`M3` Wave 3 Iteration 2 **`PASS`** → `M4` Finalizing)

This directory is the canonical, searchable engineering record for PantryBridge. It tracks architecture decisions, interface contracts, wave-by-wave delivery status, build milestones, defects (`ISSUE-XXX`), security findings (`SEC-XXX`), and testing catches (`TEST-XXX`).

---

## Navigation

| Document | Purpose |
|---|---|
| [`README.md`](./README.md) | Master index table, status summary, and logging hygiene rules |
| [`ARCHITECTURE_DECISIONS.md`](./ARCHITECTURE_DECISIONS.md) | Accepted architecture & integration decisions (`ADR-001`–`ADR-008`) |
| [`CONTRACT_CHECKLIST.md`](./CONTRACT_CHECKLIST.md) | Verified traceability matrix: 13 features (`F1`–`F13`), 25 SQLite tables, 62 REST endpoints across 14 route groups |
| [`WAVE_STATUS.md`](./WAVE_STATUS.md) | Milestone & wave tracker (`M0`–`M4`), Gen 1 → Gen 2 transition, follow-up links, and lessons learned |
| [`BUILD_LOG.md`](./BUILD_LOG.md) | Chronological build journal (`LOG-001`–`LOG-006`) and structured `ISSUE` / `SEC` / `TEST` register |

---

## Master Record Index

| ID | Date (UTC) | Category | Status | Severity / Impact | Title | File |
|---|---|---|---|---|---|---|
| `ADR-001` | `2026-12-24` | Architecture | `ACCEPTED` | High | Tech Stack Selection: FastAPI 0.163.2 + SQLite3 WAL + React/Vite/TS/Tailwind + Python Playwright 1.65.2 | [`ARCHITECTURE_DECISIONS.md#adr-001-tech-stack-selection`](./ARCHITECTURE_DECISIONS.md#adr-001-tech-stack-selection) |
| `ADR-002` | `2026-12-24` | Data Model | `ACCEPTED` | High | Integer Money (`_cents`), Wholesale Units & Basis-Point Tax (`tax_rate_bps`) Representation | [`ARCHITECTURE_DECISIONS.md#adr-002-money--quantity-representation`](./ARCHITECTURE_DECISIONS.md#adr-002-money--quantity-representation) |
| `ADR-003` | `2026-12-24` | Integration | `ACCEPTED` | High | Swappable Stdlib External Integration Adapters with Deterministic Local Sandbox Defaults | [`ARCHITECTURE_DECISIONS.md#adr-003-external-integration-adapter-strategy`](./ARCHITECTURE_DECISIONS.md#adr-003-external-integration-adapter-strategy) |
| `ADR-004` | `2026-12-24` | Security | `ACCEPTED` | Critical | Defense-in-Depth Security Architecture (`scrypt`, Hashed Cookie Sessions, CSRF, HMAC Webhooks, Atomic Transactions, Containment) | [`ARCHITECTURE_DECISIONS.md#adr-004-security-architecture`](./ARCHITECTURE_DECISIONS.md#adr-004-security-architecture) |
| `ADR-005` | `2026-12-24` | Frontend / UX | `ACCEPTED` | Medium | Zero-External-Media Visual System (Local Editorial SVGs & Offline-Safe Font Stacks) | [`ARCHITECTURE_DECISIONS.md#adr-005-zero-external-media-visual-system`](./ARCHITECTURE_DECISIONS.md#adr-005-zero-external-media-visual-system) |
| `ADR-006` | `2026-12-24` | Runtime / Ops | `ACCEPTED` | High | Single-Origin Serving & No-`/tmp` Path Containment Policy (`data/`, `.test_artifacts/`) | [`ARCHITECTURE_DECISIONS.md#adr-006-single-origin-serving--no-tmp-path-policy`](./ARCHITECTURE_DECISIONS.md#adr-006-single-origin-serving--no-tmp-path-policy) |
| `ADR-007` | `2026-12-24` | Integration | `ACCEPTED` | High | External Integration Provider Matrix & Environment Contract (Stripe/Resend/Nominatim/S3) | [`ARCHITECTURE_DECISIONS.md#adr-007-external-integration-provider-matrix--environment-contract`](./ARCHITECTURE_DECISIONS.md#adr-007-external-integration-provider-matrix--environment-contract) |
| `ADR-008` | `2026-12-25` | Testing / Policy | `ACCEPTED` | Medium | Pytest Import Mode (`pytest.ini`) & Suspension Enforcement Split | [`ARCHITECTURE_DECISIONS.md#adr-008-pytest-import-mode-pytestini--suspension-enforcement-split`](./ARCHITECTURE_DECISIONS.md#adr-008-pytest-import-mode-pytestini--suspension-enforcement-split) |
| `LOG-001` | `2026-12-24` | Milestone | `RESOLVED` | Info | M0 Environment & Toolchain Survey Completed (`teamwork_preview_explorer_env_1`) | [`BUILD_LOG.md#2026-12-24--m0-environment--toolchain-survey`](./BUILD_LOG.md#2026-12-24--m0-environment--toolchain-survey) |
| `LOG-002` | `2026-12-24` | Milestone | `RESOLVED` | Info | M0 Architecture, Contracts & Disjoint Ownership Plan Locked (`PROJECT.md`) | [`BUILD_LOG.md#2026-12-24--m0-plan-lock`](./BUILD_LOG.md#2026-12-24--m0-plan-lock) |
| `LOG-003` | `2026-12-24` | Milestone | `RESOLVED` | Info | M1 Wave 1 Parallel Build Completed (`api_integrator_1`, `app_builder_1`, `ui_builder_1`, `build_logger_1`) | [`BUILD_LOG.md#2026-12-24--m1-wave-1-parallel-build-kickoff--completion`](./BUILD_LOG.md#2026-12-24--m1-wave-1-parallel-build-kickoff--completion) |
| `LOG-004` | `2026-12-24` | Milestone | `RESOLVED` | Info | M2 Wave 2 Parallel Testing & `issue_solver_1` Remediation (`426/426` passing) | [`BUILD_LOG.md#2026-12-24--m2-wave-2-parallel-testing--remediation-issue_solver_1`](./BUILD_LOG.md#2026-12-24--m2-wave-2-parallel-testing--remediation-issue_solver_1) |
| `LOG-005` | `2026-12-25` | Milestone | `RESOLVED` | Info | M3 Wave 3 Gen 1 Quota Interruption, Gen 2 Iter 1 Gate & `issue_solver_2` (`9` fixes) | [`BUILD_LOG.md#2026-12-25--m3-wave-3-gen-1-interruption-gen-2-iter-1-gate--remediation-issue_solver_2`](./BUILD_LOG.md#2026-12-25--m3-wave-3-gen-1-interruption-gen-2-iter-1-gate--remediation-issue_solver_2) |
| `LOG-006` | `2026-12-25` | Milestone | `RESOLVED` | Info | M3 Wave 3 Iter 2 Final Snapshot (`code_tester_3` PASS `426/426`, `auditor_3` CLEAN) | [`BUILD_LOG.md#2026-12-25--m3-wave-3-iteration-2-final-milestone-snapshot`](./BUILD_LOG.md#2026-12-25--m3-wave-3-iteration-2-final-milestone-snapshot) |
| `ISSUE-001` | `2026-12-24` | Defect | `RESOLVED` | Medium | Email HTML sanitizer drops content after `<embed>` void element (`integrations/email.py`) | [`BUILD_LOG.md#issue-001-email-html-sanitizer-drops-content-after-embed-void-element`](./BUILD_LOG.md#issue-001-email-html-sanitizer-drops-content-after-embed-void-element) |
| `ISSUE-002` | `2026-12-24` | Defect | `RESOLVED` | Medium | `DELETE /api/suppliers/me/products/{id}` always soft-deactivates unreferenced products | [`BUILD_LOG.md#issue-002-delete-apisuppliersmeproductsid-always-soft-deactivates-unreferenced-products`](./BUILD_LOG.md#issue-002-delete-apisuppliersmeproductsid-always-soft-deactivates-unreferenced-products) |
| `ISSUE-003` | `2026-12-24` | Defect | `RESOLVED` | High | Linked Invoice panel never renders on `/orders/:id` (`backend/services/orders.py`) | [`BUILD_LOG.md#issue-003-linked-invoice-panel-never-renders-on-ordersid`](./BUILD_LOG.md#issue-003-linked-invoice-panel-never-renders-on-ordersid) |
| `ISSUE-004` | `2026-12-24` | Defect | `RESOLVED` | Medium | Split PO checkout confirmation cards render blank supplier names (`CartPage.tsx`, `api.ts`) | [`BUILD_LOG.md#issue-004-split-po-checkout-confirmation-cards-render-blank-supplier-names`](./BUILD_LOG.md#issue-004-split-po-checkout-confirmation-cards-render-blank-supplier-names) |
| `ISSUE-005` | `2026-12-24` | Defect | `RESOLVED` | Medium | Supplier Dashboard `ACTIVE POs` KPI excludes `'pending'` (`backend/services/analytics.py`) | [`BUILD_LOG.md#issue-005-supplier-dashboard-active-pos-kpi-contradicts-subtext`](./BUILD_LOG.md#issue-005-supplier-dashboard-active-pos-kpi-contradicts-subtext) |
| `ISSUE-006` | `2026-12-24` | Defect | `RESOLVED` | Medium | `RevenueBarChart` squishes 30-day SVG ratio (`frontend/src/components/Charts.tsx`) | [`BUILD_LOG.md#issue-006-revenuebarchart-squishes-30-day-svg-chart-on-adminanalytics`](./BUILD_LOG.md#issue-006-revenuebarchart-squishes-30-day-svg-chart-on-adminanalytics) |
| `ISSUE-007` | `2026-12-24` | Defect | `RESOLVED` | Low | `GET /api/suppliers` ignores `page` and `page_size` (`backend/routers/suppliers.py`) | [`BUILD_LOG.md#issue-007-get-apisuppliers-ignores-page-and-page_size`](./BUILD_LOG.md#issue-007-get-apisuppliers-ignores-page-and-page_size) |
| `ISSUE-008` | `2026-12-24` | UX / Polish | `RESOLVED` | Low | Admin sidebar label, cart address textarea, PO# `whitespace-nowrap`, featured round-robin diversity | [`BUILD_LOG.md#issue-008-wave-2-ux-polish--featured-product-diversity`](./BUILD_LOG.md#issue-008-wave-2-ux-polish--featured-product-diversity) |
| `SEC-001` | `2026-12-25` | Security | `RESOLVED` | Medium | Competitive RFQ bid leakage to suppliers (`backend/routers/rfqs.py`) | [`BUILD_LOG.md#sec-001-competitive-rfq-bid-leakage-to-suppliers`](./BUILD_LOG.md#sec-001-competitive-rfq-bid-leakage-to-suppliers) |
| `SEC-002` | `2026-12-25` | Security | `RESOLVED` | Medium | Payment webhook 1 MiB cap, strict types, `already_paid` & amount/currency/intent guards | [`BUILD_LOG.md#sec-002-payment-webhook-body-cap-type-validation--replaymismatch-guards`](./BUILD_LOG.md#sec-002-payment-webhook-body-cap-type-validation--replaymismatch-guards) |
| `ISSUE-009` | `2026-12-25` | Defect | `RESOLVED` | Medium | `category_mix` SQL `LEFT JOIN` counted cancelled orders (`backend/services/analytics.py`) | [`BUILD_LOG.md#issue-009-category_mix-sql-left-join-counted-cancelled-orders`](./BUILD_LOG.md#issue-009-category_mix-sql-left-join-counted-cancelled-orders) |
| `ISSUE-010` | `2026-12-25` | Defect | `RESOLVED` | Medium | Admin Analytics fulfillment rate scaling heuristic removed (`AdminAnalyticsPage.tsx`) | [`BUILD_LOG.md#issue-010-admin-analytics-fulfillment-rate-heuristic-scaling-removed`](./BUILD_LOG.md#issue-010-admin-analytics-fulfillment-rate-heuristic-scaling-removed) |
| `SEC-003` | `2026-12-25` | Security | `RESOLVED` | Medium | `ResendEmailAdapter` HTML sanitization added (`integrations/email.py`) | [`BUILD_LOG.md#sec-003-resendemailadapter-missing-html-sanitization`](./BUILD_LOG.md#sec-003-resendemailadapter-missing-html-sanitization) |
| `ISSUE-011` | `2026-12-25` | Defect | `RESOLVED` | Medium | Invoice `payment_intent_id` TOCTOU status guard (`backend/routers/invoices.py`) | [`BUILD_LOG.md#issue-011-invoice-payment_intent_id-toctou-status-guard`](./BUILD_LOG.md#issue-011-invoice-payment_intent_id-toctou-status-guard) |
| `SEC-004` | `2026-12-25` | Security | `RESOLVED` | Low | Supplier targeted-RFQ thread scoping (`backend/routers/messages.py`) | [`BUILD_LOG.md#sec-004-supplier-targeted-rfq-thread-scoping`](./BUILD_LOG.md#sec-004-supplier-targeted-rfq-thread-scoping) |
| `SEC-005` | `2026-12-25` | Security | `RESOLVED` | Medium | Supplier session revocation & RFQ verification/suspension enforcement | [`BUILD_LOG.md#sec-005-supplier-session-revocation--rfq-verificationsuspension-enforcement`](./BUILD_LOG.md#sec-005-supplier-session-revocation--rfq-verificationsuspension-enforcement) |
| `ISSUE-012` | `2026-12-25` | Tooling | `RESOLVED` | Low | Root `pytest.ini` (`--import-mode=importlib`) fixing `tests/backend/__init__.py` shadowing | [`BUILD_LOG.md#issue-012-root-pytestini-for-testsbackend__init__py-shadowing`](./BUILD_LOG.md#issue-012-root-pytestini-for-testsbackend__init__py-shadowing) |
| `SEC-006` | `2026-12-25` | Security | `OPEN` | Medium | Suspended supplier re-login gap (`backend/routers/auth.py` / `admin.py`) | [`BUILD_LOG.md#sec-006-suspended-supplier-re-login-gap`](./BUILD_LOG.md#sec-006-suspended-supplier-re-login-gap) |
| `SEC-007` | `2026-12-25` | Security / Policy | `DEFERRED` | Low | Restaurant session revocation conflict with `tests/backend/test_09_admin_analytics_perf.py:33-50` | [`BUILD_LOG.md#sec-007-restaurant-session-revocation-conflict-with-locked-backend-test`](./BUILD_LOG.md#sec-007-restaurant-session-revocation-conflict-with-locked-backend-test) |
| `TEST-001` | `2026-12-25` | Testing / UI | `OPEN` | Medium | Pre-existing E2E timing race (`SupplierOrdersPage.tsx:50,162` + `test_tier3_fulfillment.py:133-138`) | [`BUILD_LOG.md#test-001-pre-existing-e2e-timing-race-on-mark-delivered`](./BUILD_LOG.md#test-001-pre-existing-e2e-timing-race-on-mark-delivered) |
| `SEC-008` | `2026-12-25` | Security | `OPEN` | Low | `webhooks.py` float `invoice_id` truncation & explicit-`null` optional amount/currency checks | [`BUILD_LOG.md#sec-008-webhook-float-invoice_id-truncation--explicit-null-optional-fields`](./BUILD_LOG.md#sec-008-webhook-float-invoice_id-truncation--explicit-null-optional-fields) |
| `SEC-009` | `2026-12-25` | Security | `DEFERRED` | Info | `sanitize_csv_cell` omits leading `\n` (`backend/security.py:140`) | [`BUILD_LOG.md#sec-009-sanitize_csv_cell-leading-n-preservation`](./BUILD_LOG.md#sec-009-sanitize_csv_cell-leading-n-preservation) |
| `ISSUE-013` | `2026-12-25` | Config / Docs | `OPEN` | Low | `.env.example` omits 11 optional env vars & `.env` is not auto-loaded | [`BUILD_LOG.md#issue-013-envexample-missing-11-optional-env-vars--env-not-auto-loaded`](./BUILD_LOG.md#issue-013-envexample-missing-11-optional-env-vars--env-not-auto-loaded) |
| `ISSUE-014` | `2026-12-25` | Hygiene / Perf | `OPEN` | Low | Non-blocking `ruff`/`mypy` hygiene, Vite `529.61 kB` chunk warning, `api.ts` drift & `.catch(() => {})` notes | [`BUILD_LOG.md#issue-014-non-blocking-static-analysis-bundle-size--type-drift-notes`](./BUILD_LOG.md#issue-014-non-blocking-static-analysis-bundle-size--type-drift-notes) |
| `FOLLOWUP-001` | `2026-12-24` | Testing | `RESOLVED` | Medium | Execute Wave 2 parallel test suites (`tests/unit/`, `tests/backend/`, `tests/frontend/`) | [`WAVE_STATUS.md#open-follow-ups--deferred-items`](./WAVE_STATUS.md#open-follow-ups--deferred-items) |
| `FOLLOWUP-002` | `2026-12-24` | Security / QA | `RESOLVED` | High | Execute Wave 3 Verification Gate (`code-tester`, `security-auditor`, `code-reviewer`, auditor) | [`WAVE_STATUS.md#open-follow-ups--deferred-items`](./WAVE_STATUS.md#open-follow-ups--deferred-items) |
| `FOLLOWUP-003` | `2026-12-24` | Tooling | `DEFERRED` | Low | Workspace is not a git repo; consider `git init` and baseline commit if VCS history is desired | [`WAVE_STATUS.md#open-follow-ups--deferred-items`](./WAVE_STATUS.md#open-follow-ups--deferred-items) |
| `FOLLOWUP-004` | `2026-12-24` | Tooling | `DEFERRED` | Low | Host `chromedriver` (157) lags `google-chrome` (158); mitigated by Python Playwright `1.65.2` | [`WAVE_STATUS.md#open-follow-ups--deferred-items`](./WAVE_STATUS.md#open-follow-ups--deferred-items) |
| `FOLLOWUP-005` | `2026-12-24` | Tooling | `DEFERRED` | Low | `sqlite3` CLI on `PATH` comes from `/opt/android-sdk/platform-tools/sqlite3` (`3.50.6`) | [`WAVE_STATUS.md#open-follow-ups--deferred-items`](./WAVE_STATUS.md#open-follow-ups--deferred-items) |
| `FOLLOWUP-006` | `2026-12-24` | Ops / Cloud | `DEFERRED` | Info | Cloud deployment auth (`FIREBASE_TOKEN`, `GOOGLE_APPLICATION_CREDENTIALS`) unset; sandbox active | [`WAVE_STATUS.md#open-follow-ups--deferred-items`](./WAVE_STATUS.md#open-follow-ups--deferred-items) |

---

## Status Summary (As of Wave 3 Iteration 2 Final)

- **ADRs (`ADR-001`–`ADR-008`)**: `8` `ACCEPTED`
- **Build Milestones (`LOG-001`–`LOG-006`)**: `6` `RESOLVED`
- **Resolved Defects & Security Fixes**: `17` `RESOLVED` (`ISSUE-001`–`ISSUE-012`, `SEC-001`–`SEC-005`)
- **Open Register Items**: **`5` `OPEN`** (`SEC-006`, `TEST-001`, `SEC-008`, `ISSUE-013`, `ISSUE-014` — all non-blocking; `0` Critical, `0` High)
- **Deferred Items**: **`6` `DEFERRED`** (`2` code/policy: `SEC-007`, `SEC-009`; `4` environment/tooling: `FOLLOWUP-003`–`FOLLOWUP-006`)
- **Completed Wave Follow-Ups**: `2` `RESOLVED` (`FOLLOWUP-001`, `FOLLOWUP-002`)
- **Final Verification Gate (`M3` Iter 2)**: `code_tester_3` **`PASS`** (`426/426` + `./start.sh` smoke), `security_auditor_3` **`PASS WITH WARNINGS`** (`0` CRIT / `0` HIGH), `code_reviewer_3` **`APPROVE WITH COMMENTS`** (`0` CRIT / `0` HIGH), `auditor_3` **`CLEAN`** (`7/7` adversarial probes, `0` test edits)

---

## Status & Hygiene Rules

1. **Standard statuses**: `OPEN`, `IN PROGRESS`, `RESOLVED`, `DEFERRED`, `WONTFIX` (and `ACCEPTED` for locked ADRs; `VERIFIED` / `DONE` for checklist/milestone matrices).
2. **Update in place**: Update existing entries rather than duplicating IDs when items move from `OPEN` to `RESOLVED`.
3. **Evidence required for `RESOLVED`**: Never mark an `ISSUE-XXX`, `SEC-XXX`, `PERF-XXX`, or `TEST-XXX` entry `RESOLVED` without citing actual verification evidence.
4. **Strict redaction**: Never log raw secrets, passwords, API keys, webhook secrets, session tokens, private keys, connection strings, or PII. Always use `[REDACTED]`.
5. **Grounded facts only**: Never fabricate benchmarks, timings, line numbers, or root causes.
6. **File ownership**: Only `build-logger` modifies `/home/antigravity/pantrybridge/docs/engineering-log/`. No log files inside source directories.

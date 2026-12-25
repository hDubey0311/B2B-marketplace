# PantryBridge External Integrations

Swappable, **stdlib-only Python 3.12** adapters wrapping external providers behind clean internal protocols. All adapters default to deterministic **local sandbox mode** so development, demos, and automated tests run offline with zero real charges, emails, or external API calls.

## Module Layout

| File | Responsibility |
|---|---|
| `types.py` | Typed dataclasses (`PaymentIntentResult`, `EmailResult`, `OutboxMessage`, `GeoPoint`, `DeliveryEstimate`, `StorageObject`) and `IntegrationError` |
| `config.py` | `IntegrationConfig` + `from_env()` loader; CSPRNG `.webhook_secret` (`0600`) in sandbox mode; fail-closed in live mode |
| `payments.py` | `PaymentAdapter` protocol, `sign_webhook()`, `verify_webhook()`, `MockPaymentAdapter`, `StripePaymentAdapter` (stdlib HTTPS, retries, idempotency) |
| `email.py` | `EmailAdapter` protocol, allowlist `sanitize_email_html()`, `SandboxOutboxEmailAdapter`, `ResendEmailAdapter` |
| `geocoding.py` | `GeocodingAdapter` protocol, `haversine_miles()`, `estimate_delivery()`, `LocalGeocodingAdapter`, `NominatimGeocodingAdapter` |
| `storage.py` | `StorageAdapter` protocol, `LocalStorageAdapter` (strict containment & symlink defense), `render_invoice_html()` (escaped printable invoice), `S3StorageAdapter` stub |
| `factory.py` | `IntegrationBundle` dataclass and `get_integrations(config=None)` |

---

## Provider Selection Matrix

> **Note:** Free-tier limits and pricing cliffs change frequently. Verify current limits on each vendor's official pricing page before enabling live production traffic.

### 1. Payments & Invoices
| Option | Free Tier / Pricing Model | Strengths & Limits | Regional / Compliance | Recommended? |
|---|---|---|---|---|
| **Stripe** | No monthly fee; pay-as-you-go per-transaction fee (test mode free) | Mature PaymentIntents API, strong webhooks (`t=...,v1=...`), idempotency keys, broad B2B ACH/card support | Global (US/EU/CA/AU/etc.); PCI DSS scope reduced via client elements/hosted flows | **Default pick** (global/US) |
| **Razorpay** | No monthly fee; pay-as-you-go per-transaction fee | Native UPI, RuPay, Indian netbanking, INR invoicing | India-first; KYC required for live settlement | Alternative (India) |
| **Paddle** | No monthly fee; higher % fee as Merchant of Record | Handles global sales tax/VAT remittance automatically | Global MoR; best for digital/SaaS, restricted for physical wholesale goods | Not ideal for physical produce |

### 2. Transactional Email
| Option | Free Tier / Pricing Model | Strengths & Limits | Compliance / Deliverability | Recommended? |
|---|---|---|---|---|
| **Resend** | Free developer tier (low monthly/daily cap); tiered paid plans | Clean REST API, React Email compatibility, idempotency header, fast onboarding | Requires SPF/DKIM DNS verification on sending domain | **Default pick** |
| **Brevo** | Free tier with daily send cap; paid plans scale by volume | Generous free daily allowance, SMTP + REST API, built-in contact tools | GDPR-friendly (EU entity); requires domain authentication | Alternative (higher free volume) |

### 3. Geocoding & Distance
| Option | Free Tier / Pricing Model | Strengths & Limits | Policy / Rate Limits | Recommended? |
|---|---|---|---|---|
| **OpenStreetMap / Nominatim** | Free & open-source (self-hostable) | Zero API key required; global OSM coverage; no vendor lock-in | Public server strictly enforces **max 1 req/s**, descriptive `User-Agent`, and caching; no heavy batching | **Default live pick** (with `LocalGeocodingAdapter` fallback) |
| **Google Maps Geocoding** | Monthly free usage credit; pay-per-1k requests after | High address precision & SLA; autocomplete ecosystem | Requires billing account, API key restriction (HTTP/IP), and ToS storage rules | Alternative (enterprise SLA) |

### 4. Object Storage (Invoices & Attachments)
| Option | Free Tier / Pricing Model | Strengths & Limits | Lock-in / Regional | Recommended? |
|---|---|---|---|---|
| **Cloudflare R2** | Free monthly storage & ops allowance; **zero egress fees** | S3-compatible API (`S3_ENDPOINT_URL`), ideal for downloadable invoices/PDFs | Minimal lock-in (S3 API); global edge | **Default production pick** |
| **AWS S3** | Short-term/limited free tier; pay-per-GB + egress | Industry standard IAM, lifecycle policies, encryption | Global regions; egress fees apply | Alternative (AWS stacks) |
| **Supabase Storage** | Included free storage quota on Starter project | Built-in signed URLs and row-level auth integration | Tighter coupling to Supabase Auth/DB | Alternative (Supabase stacks) |

---

## Security & Reliability Checklist

- [x] **Env-only secrets**: Zero hardcoded API keys, tokens, or fallback signing secrets in source code.
- [x] **CSPRNG sandbox secret**: When `SANDBOX_MODE=true` and `PAYMENT_WEBHOOK_SECRET` is unset, `IntegrationConfig.from_env()` generates a 32-byte URL-safe token via `secrets.token_urlsafe(32)` and persists it atomically to `<data_dir>/.webhook_secret` with `0600` permissions.
- [x] **Fail-closed live mode**: When `SANDBOX_MODE=false` and `PAYMENT_WEBHOOK_SECRET` is unset, startup raises `ValueError`.
- [x] **Public vs. secret separation**: Secret keys (`STRIPE_SECRET_KEY`, `RESEND_API_KEY`, `PAYMENT_WEBHOOK_SECRET`) are excluded from `repr()` and never exposed to frontend bundles.
- [x] **HMAC-SHA256 raw-body verification**: `verify_webhook()` verifies `t=<unix_ts>,v1=<hex>` over `f"{ts}.".encode("utf-8") + raw_body` using `hmac.compare_digest`, rejects empty secrets, malformed headers, non-integer timestamps, and stale/future timestamps outside `tolerance_seconds=300`.
- [x] **Idempotency & bounded retries**: `StripePaymentAdapter` and `ResendEmailAdapter` send `Idempotency-Key` headers, enforce explicit HTTPS timeouts, and retry only transient HTTP 429/5xx or network errors with capped exponential backoff + jitter.
- [x] **Strict path containment**: `LocalStorageAdapter` validates keys against null bytes, backslashes, absolute paths, drive prefixes, `.`/`..` segments, and symlinks escaping `storage_dir` via `resolve().is_relative_to(base_dir)`.
- [x] **XSS & HTML injection defense**: `render_invoice_html()` escapes every dynamic string with `html.escape(..., quote=True)` and includes a strict CSP meta tag; `SandboxOutboxEmailAdapter` runs an allowlist HTML sanitizer before writing preview `.html` files.
- [x] **PII-safe logging**: Email adapters log only masked recipients (`a***@domain.com`), never message bodies or API keys.
- [x] **Fair-use & quota guardrails**: `NominatimGeocodingAdapter` throttles live requests to ≤ 1 req/s with an in-memory cache and descriptive `User-Agent`, falling back automatically to `LocalGeocodingAdapter` on any error.
- [ ] **Production billing alerts** (operator action): Configure Stripe radar/spending alerts, Resend daily quota alerts, and R2/S3 budget alarms in vendor consoles before disabling sandbox mode.

---

## Required User Setup (Live Mode Only)

1. Copy `.env.example` to `.env` (never commit `.env`).
2. Set `SANDBOX_MODE=false`.
3. Configure secrets in your deployment secret manager / `.env`:
   - `PAYMENT_WEBHOOK_SECRET` (required in live mode; from Stripe Webhook signing secret)
   - `STRIPE_SECRET_KEY` (optional; enables `StripePaymentAdapter` with least-privilege restricted key scoped to `PaymentIntents: Write`)
   - `RESEND_API_KEY` and verified `RESEND_FROM_EMAIL` (optional; enables `ResendEmailAdapter`)
   - `ENABLE_LIVE_GEOCODING=true` and descriptive `NOMINATIM_USER_AGENT` (optional; enables `NominatimGeocodingAdapter`)
   - `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` (requires installing `boto3` and replacing the `S3StorageAdapter` stub transport in `storage.py`)
4. **Webhook Endpoint**: Point your payment provider at:
   - `POST https://<your-domain>/api/webhooks/payments`
   - Signature header contract: `X-PantryBridge-Signature: t=<unix_ts>,v1=<hmac_sha256_hex>` (note: Stripe natively sends `Stripe-Signature` using the same `t=...,v1=...` scheme; map that header in the webhook router if connecting directly to Stripe).

---

## Failure Modes & Rollback Strategy

| Failure Mode | Current Behavior | Rollback / Switch |
|---|---|---|
| Live Stripe 429/5xx outage | Bounded retries (2) with backoff, then raises structured `IntegrationError` | Toggle `SANDBOX_MODE=true` or remove `STRIPE_SECRET_KEY` to revert to `MockPaymentAdapter` |
| Resend outage / quota hit | Bounded retries (2), then raises `IntegrationError` | Remove `RESEND_API_KEY` (or swap to a `BrevoEmailAdapter` implementing `EmailAdapter`) to fall back to `SandboxOutboxEmailAdapter` |
| Nominatim rate-limit / timeout | Transparently falls back to `LocalGeocodingAdapter` and caches result | Set `ENABLE_LIVE_GEOCODING=false` |
| Unconfigured S3/R2 storage | `S3StorageAdapter` fails loudly with actionable config guidance | Keep `SANDBOX_MODE=true` or unset `S3_BUCKET` to stay on `LocalStorageAdapter` |

# PantryBridge India — HoReCa B2B Marketplace Monorepo

> Evolved from **PantryBridge** into an **Amazon Business-style** hybrid B2B raw-material marketplace for Indian **restaurants, hotels, catering services, cafes, cloud kitchens, bakeries, and institutional kitchens**.

## Monorepo Layout

| Path | Description |
| --- | --- |
| `backend/` | **FastAPI** unified backend API (`44` OpenAPI routes), SQLite WAL for local dev (`data/pantrybridge_india.db`) |
| `infra/postgres_schema.sql` | Production **PostgreSQL DDL** (double-entry ledger, GST/HSN/TCS, Buy Box offers, GRN, KYC, monetization flags) |
| `packages/api_contract/openapi.json` | Generated OpenAPI 3.1 contract shared across web & Flutter apps |
| `apps/web/` | **All-in-One Responsive Web App** (React 19 + TypeScript + Vanilla CSS tokens, **EN / हिन्दी**): Buyer Storefront & Portal, Supplier Manager + Driver Mode, 1P Central Warehouse Console, Admin Console |
| `packages/flutter_shared/` | Shared **Dart** package: immutable domain models, API client, INR formatting, Google Maps launcher, cardamom-and-linen theme |
| `apps/buyer_app/` | **Flutter Buyer Mobile App** (Android & iOS, `en` + `hi` ARB l10n, MVVM): Phone OTP/Google Sign-In, Buy Box seller compare, Delivery vs Self-Pickup cart, Orders + Navigate to Supplier Pickup, Credit Ledger & Wallet |
| `apps/supplier_app/` | **Flutter Supplier & Driver Mobile App** (Android & iOS, `en` + `hi` ARB l10n, MVVM): **Manager Mode** (offers/orders/assign driver/verify pickup OTP) + **Driver Mode** (high-contrast manifest, Google Maps turn-by-turn navigation, Delivery OTP, GRN shortage & COD collection) |

## Key Features Built (Phase 1 Core MVP)
- **Hybrid Supply Model**: Own **1P Central Warehouse (`PB Assured`)** + **verified 3P local wholesalers & farms**
- **Amazon-Style Buy Box**: Standardized master catalog SKUs (HSN/GST slabs, bulk price tiers) with competing seller comparison **+** independent farm/coastal listings
- **India Compliance & KYC**: Mandatory Supplier KYC (FSSAI, GSTIN, PAN, bank); Browse-first Buyer KYC with **optional GSTIN toggle** for small restaurants/cafés
- **Full-Suite Payments**: UPI, Cards, Net Banking, Prepaid Wallet, B2B Credit Terms (Net-15/30 ledger + aging), Cash/Cheque on Delivery (OTP receipt), and Partial Advance Milestone payments (`30%/70%`)
- **Two-Way Google Maps Navigation**:
  - Delivery: Driver → Buyer kitchen unloading dock
  - Self-Pickup: Buyer → Supplier / 1P warehouse pickup bay
- **GRN & Payout Splits**: Delivery/Pickup OTP verification, short-delivery Credit Notes credited to wallet, escrow payout release, configurable **0% launch commission toggle**
- **Localization & Notifications**: **English + Hindi** (`en` / `hi`), **Push (FCM) + WhatsApp Business API** outbox simulator

## Quick Start

### 1. Run Backend + All-in-One Web App
```bash
chmod +x start.sh && ./start.sh
```
Open `http://127.0.0.1:8010` (API docs at `http://127.0.0.1:8010/docs`).

Demo roles (switchable inside the app, no passwords needed):
- **Buyer (GSTIN Hotel)**: Rohit Sharma — Spice Court Hotel & Kitchen (`+919820000001`, OTP `123456`)
- **Buyer (Non-GSTIN Small Café)**: Meera Nair — Chai Korner Cafe (`+919820000002`, OTP `123456`)
- **1P Warehouse Ops**: Vikram Desai (`+919820000010`)
- **Supplier Manager**: Vikas Kulkarni — Sahyadri Fresh Produce (`+919820000020`)
- **Supplier Driver**: Raju Patil (`+919820000021`)
- **Admin**: Kavita Rao (`+919820000099`)

### 2. Run Flutter Mobile Apps
```bash
cd apps/buyer_app && flutter pub get && flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8010/api
cd apps/supplier_app && flutter pub get && flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8010/api
```
*(Use `http://10.0.2.2:8010/api` on Android emulator, `http://127.0.0.1:8010/api` on iOS simulator, or your live Cloud Run URL.)*

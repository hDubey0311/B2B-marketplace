-- Production PostgreSQL DDL for PantryBridge India (HoReCa B2B Marketplace)
-- Pair with Cloud SQL / PostgreSQL in production; local development mirrors this
-- exact relational model inside SQLite WAL (backend/db.py).

CREATE TABLE users (
  id BIGSERIAL PRIMARY KEY,
  phone TEXT UNIQUE,
  email TEXT UNIQUE,
  google_sub TEXT UNIQUE,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('buyer', 'supplier', 'driver', 'warehouse_ops', 'admin')),
  language TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'hi')),
  buyer_org_id BIGINT,
  supplier_org_id BIGINT,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE buyer_orgs (
  id BIGSERIAL PRIMARY KEY,
  owner_user_id BIGINT NOT NULL REFERENCES users(id),
  business_name TEXT NOT NULL,
  business_type TEXT NOT NULL CHECK (business_type IN ('restaurant', 'hotel', 'catering', 'cafe', 'cloud_kitchen', 'bakery', 'qsr', 'hostel_canteen')),
  fssai_number TEXT,
  fssai_expiry DATE,
  gst_registered BOOLEAN NOT NULL DEFAULT FALSE,
  gstin TEXT, -- Optional for small restaurants/cafes below GST threshold
  pan TEXT,
  address_line TEXT NOT NULL,
  city TEXT NOT NULL,
  state TEXT NOT NULL,
  state_code CHAR(2) NOT NULL,
  postal_code TEXT NOT NULL,
  latitude DOUBLE PRECISION NOT NULL,
  longitude DOUBLE PRECISION NOT NULL,
  dock_instructions TEXT NOT NULL DEFAULT '',
  kyc_status TEXT NOT NULL DEFAULT 'pending' CHECK (kyc_status IN ('unsubmitted', 'pending', 'verified', 'rejected')),
  is_pro_member BOOLEAN NOT NULL DEFAULT FALSE,
  pro_valid_until DATE,
  credit_limit_paise BIGINT NOT NULL DEFAULT 0,
  credit_used_paise BIGINT NOT NULL DEFAULT 0,
  credit_days INT NOT NULL DEFAULT 0,
  wallet_balance_paise BIGINT NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE supplier_orgs (
  id BIGSERIAL PRIMARY KEY,
  owner_user_id BIGINT REFERENCES users(id),
  business_name TEXT NOT NULL,
  is_first_party BOOLEAN NOT NULL DEFAULT FALSE, -- TRUE for own 1P central warehouse
  specialty TEXT NOT NULL,
  fssai_number TEXT NOT NULL,
  fssai_expiry DATE,
  gstin TEXT NOT NULL,
  pan TEXT NOT NULL,
  bank_account_last4 CHAR(4),
  bank_ifsc TEXT,
  phone TEXT NOT NULL,
  address_line TEXT NOT NULL,
  city TEXT NOT NULL,
  state TEXT NOT NULL,
  state_code CHAR(2) NOT NULL,
  postal_code TEXT NOT NULL,
  latitude DOUBLE PRECISION NOT NULL,
  longitude DOUBLE PRECISION NOT NULL,
  pickup_bay_instructions TEXT NOT NULL DEFAULT '',
  pickup_hours TEXT NOT NULL DEFAULT '6:00 AM – 8:00 PM',
  service_radius_km INT NOT NULL DEFAULT 60,
  min_order_paise BIGINT NOT NULL DEFAULT 150000,
  delivery_fee_paise BIGINT NOT NULL DEFAULT 15000,
  free_delivery_threshold_paise BIGINT NOT NULL DEFAULT 500000,
  delivery_enabled BOOLEAN NOT NULL DEFAULT TRUE,
  pickup_enabled BOOLEAN NOT NULL DEFAULT TRUE,
  kyc_status TEXT NOT NULL DEFAULT 'pending' CHECK (kyc_status IN ('pending', 'verified', 'rejected', 'suspended')),
  avg_rating NUMERIC(3,2) NOT NULL DEFAULT 0,
  review_count INT NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE categories (
  id BIGSERIAL PRIMARY KEY,
  slug TEXT UNIQUE NOT NULL,
  name_en TEXT NOT NULL,
  name_hi TEXT NOT NULL,
  default_hsn TEXT NOT NULL,
  commission_bps INT NOT NULL DEFAULT 400, -- 4.00%
  sort_order INT NOT NULL DEFAULT 0
);

CREATE TABLE master_products (
  id BIGSERIAL PRIMARY KEY,
  category_id BIGINT NOT NULL REFERENCES categories(id),
  ean_barcode TEXT UNIQUE,
  brand TEXT NOT NULL,
  name_en TEXT NOT NULL,
  name_hi TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  hsn_code TEXT NOT NULL,
  gst_rate_bps INT NOT NULL DEFAULT 500, -- 5% = 500 bps
  unit TEXT NOT NULL,
  pack_size TEXT NOT NULL,
  is_standardized BOOLEAN NOT NULL DEFAULT TRUE,
  is_perishable BOOLEAN NOT NULL DEFAULT FALSE,
  is_organic BOOLEAN NOT NULL DEFAULT FALSE,
  image_emoji TEXT NOT NULL DEFAULT '📦',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE seller_offers (
  id BIGSERIAL PRIMARY KEY,
  master_product_id BIGINT REFERENCES master_products(id),
  supplier_org_id BIGINT NOT NULL REFERENCES supplier_orgs(id),
  sku TEXT NOT NULL,
  title_override TEXT, -- Used for independent farm/artisan listings
  price_paise BIGINT NOT NULL,
  mrp_paise BIGINT,
  moq INT NOT NULL DEFAULT 1,
  stock_qty INT NOT NULL DEFAULT 0,
  warehouse_bin TEXT,
  lead_hours INT NOT NULL DEFAULT 18,
  delivery_available BOOLEAN NOT NULL DEFAULT TRUE,
  pickup_available BOOLEAN NOT NULL DEFAULT TRUE,
  price_tiers_json JSONB NOT NULL DEFAULT '[]'::jsonb,
  is_sponsored BOOLEAN NOT NULL DEFAULT FALSE,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_offers_master_price ON seller_offers(master_product_id, is_active, price_paise);

CREATE TABLE orders (
  id BIGSERIAL PRIMARY KEY,
  po_number TEXT UNIQUE NOT NULL,
  buyer_org_id BIGINT NOT NULL REFERENCES buyer_orgs(id),
  supplier_org_id BIGINT NOT NULL REFERENCES supplier_orgs(id),
  driver_user_id BIGINT REFERENCES users(id),
  fulfillment_mode TEXT NOT NULL CHECK (fulfillment_mode IN ('delivery', 'pickup')),
  slot_label TEXT NOT NULL,
  status TEXT NOT NULL,
  payment_method TEXT NOT NULL CHECK (payment_method IN ('upi', 'card', 'netbanking', 'wallet', 'credit', 'cod', 'cheque', 'milestone')),
  payment_status TEXT NOT NULL,
  subtotal_paise BIGINT NOT NULL,
  discount_paise BIGINT NOT NULL DEFAULT 0,
  delivery_fee_paise BIGINT NOT NULL DEFAULT 0,
  cgst_paise BIGINT NOT NULL DEFAULT 0,
  sgst_paise BIGINT NOT NULL DEFAULT 0,
  igst_paise BIGINT NOT NULL DEFAULT 0,
  total_paise BIGINT NOT NULL,
  advance_paid_paise BIGINT NOT NULL DEFAULT 0,
  balance_due_paise BIGINT NOT NULL DEFAULT 0,
  commission_paise BIGINT NOT NULL DEFAULT 0,
  commission_gst_paise BIGINT NOT NULL DEFAULT 0,
  tcs_paise BIGINT NOT NULL DEFAULT 0,
  net_payout_paise BIGINT NOT NULL DEFAULT 0,
  payout_status TEXT NOT NULL DEFAULT 'escrow_hold',
  handover_otp_hash TEXT NOT NULL,
  destination_address TEXT NOT NULL,
  destination_lat DOUBLE PRECISION NOT NULL,
  destination_lng DOUBLE PRECISION NOT NULL,
  pod_note TEXT NOT NULL DEFAULT '',
  cheque_ref TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ledger_entries (
  id BIGSERIAL PRIMARY KEY,
  buyer_org_id BIGINT REFERENCES buyer_orgs(id),
  supplier_org_id BIGINT REFERENCES supplier_orgs(id),
  order_id BIGINT REFERENCES orders(id),
  entry_type TEXT NOT NULL, -- debit_invoice | credit_payment | wallet_topup | wallet_debit | credit_note | payout_release | commission
  amount_paise BIGINT NOT NULL,
  due_date DATE,
  description TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE grn_records (
  id BIGSERIAL PRIMARY KEY,
  order_id BIGINT NOT NULL REFERENCES orders(id),
  short_qty_total INT NOT NULL DEFAULT 0,
  damaged_qty_total INT NOT NULL DEFAULT 0,
  credit_note_paise BIGINT NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '',
  verified_by_user_id BIGINT REFERENCES users(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE platform_config (
  key TEXT PRIMARY KEY,
  value_json JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

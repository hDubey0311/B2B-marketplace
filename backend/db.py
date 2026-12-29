"""SQLite WAL database layer & realistic India HoReCa seed data for PantryBridge India."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
try:
    import sqlite3
except ImportError:
    from pysqlite3 import dbapi2 as sqlite3  # type: ignore[no-redef]
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.environ.get("PANTRYBRIDGE_IN_DB", str(DATA_DIR / "pantrybridge_india.db")))


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def date_plus(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")


def hash_otp(otp: str) -> str:
    return hashlib.sha256(f"pb-in:{otp}".encode("utf-8")).hexdigest()


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  phone TEXT UNIQUE,
  email TEXT UNIQUE,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('buyer', 'supplier', 'driver', 'warehouse_ops', 'admin')),
  language TEXT NOT NULL DEFAULT 'en',
  buyer_org_id INTEGER,
  supplier_org_id INTEGER,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS otp_challenges (
  phone TEXT PRIMARY KEY,
  otp_hash TEXT NOT NULL,
  expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS buyer_orgs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_user_id INTEGER NOT NULL REFERENCES users(id),
  business_name TEXT NOT NULL,
  business_type TEXT NOT NULL,
  fssai_number TEXT DEFAULT '',
  fssai_expiry TEXT DEFAULT '',
  gst_registered INTEGER NOT NULL DEFAULT 0,
  gstin TEXT DEFAULT '',
  pan TEXT DEFAULT '',
  address_line TEXT NOT NULL,
  city TEXT NOT NULL,
  state TEXT NOT NULL,
  state_code TEXT NOT NULL DEFAULT '27',
  postal_code TEXT NOT NULL,
  latitude REAL NOT NULL DEFAULT 19.0760,
  longitude REAL NOT NULL DEFAULT 72.8777,
  dock_instructions TEXT DEFAULT '',
  kyc_status TEXT NOT NULL DEFAULT 'unsubmitted',
  kyc_note TEXT DEFAULT '',
  is_pro_member INTEGER NOT NULL DEFAULT 0,
  pro_valid_until TEXT DEFAULT '',
  credit_limit_paise INTEGER NOT NULL DEFAULT 0,
  credit_used_paise INTEGER NOT NULL DEFAULT 0,
  credit_days INTEGER NOT NULL DEFAULT 0,
  wallet_balance_paise INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS supplier_orgs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_user_id INTEGER REFERENCES users(id),
  business_name TEXT NOT NULL,
  is_first_party INTEGER NOT NULL DEFAULT 0,
  specialty TEXT NOT NULL,
  tagline TEXT DEFAULT '',
  fssai_number TEXT NOT NULL DEFAULT '',
  fssai_expiry TEXT DEFAULT '',
  gstin TEXT DEFAULT '',
  pan TEXT DEFAULT '',
  bank_account_last4 TEXT DEFAULT '',
  bank_ifsc TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  address_line TEXT NOT NULL,
  city TEXT NOT NULL,
  state TEXT NOT NULL,
  state_code TEXT NOT NULL DEFAULT '27',
  postal_code TEXT NOT NULL,
  latitude REAL NOT NULL DEFAULT 19.0330,
  longitude REAL NOT NULL DEFAULT 73.0297,
  pickup_bay_instructions TEXT DEFAULT '',
  pickup_hours TEXT DEFAULT '6:00 AM – 8:00 PM',
  service_radius_km INTEGER NOT NULL DEFAULT 60,
  min_order_paise INTEGER NOT NULL DEFAULT 150000,
  delivery_fee_paise INTEGER NOT NULL DEFAULT 15000,
  free_delivery_threshold_paise INTEGER NOT NULL DEFAULT 500000,
  delivery_enabled INTEGER NOT NULL DEFAULT 1,
  pickup_enabled INTEGER NOT NULL DEFAULT 1,
  kyc_status TEXT NOT NULL DEFAULT 'pending',
  kyc_note TEXT DEFAULT '',
  avg_rating REAL NOT NULL DEFAULT 0,
  review_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  slug TEXT UNIQUE NOT NULL,
  name_en TEXT NOT NULL,
  name_hi TEXT NOT NULL,
  default_hsn TEXT NOT NULL,
  commission_bps INTEGER NOT NULL DEFAULT 400,
  emoji TEXT NOT NULL DEFAULT '📦',
  sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS master_products (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category_id INTEGER NOT NULL REFERENCES categories(id),
  ean_barcode TEXT UNIQUE,
  brand TEXT NOT NULL,
  name_en TEXT NOT NULL,
  name_hi TEXT NOT NULL,
  description TEXT DEFAULT '',
  hsn_code TEXT NOT NULL,
  gst_rate_bps INTEGER NOT NULL DEFAULT 500,
  unit TEXT NOT NULL,
  pack_size TEXT NOT NULL,
  is_standardized INTEGER NOT NULL DEFAULT 1,
  is_perishable INTEGER NOT NULL DEFAULT 0,
  is_organic INTEGER NOT NULL DEFAULT 0,
  emoji TEXT NOT NULL DEFAULT '📦',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS seller_offers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  master_product_id INTEGER REFERENCES master_products(id),
  supplier_org_id INTEGER NOT NULL REFERENCES supplier_orgs(id),
  sku TEXT NOT NULL,
  title_override TEXT DEFAULT '',
  price_paise INTEGER NOT NULL,
  mrp_paise INTEGER,
  moq INTEGER NOT NULL DEFAULT 1,
  stock_qty INTEGER NOT NULL DEFAULT 0,
  warehouse_bin TEXT DEFAULT '',
  lead_hours INTEGER NOT NULL DEFAULT 18,
  delivery_available INTEGER NOT NULL DEFAULT 1,
  pickup_available INTEGER NOT NULL DEFAULT 1,
  price_tiers_json TEXT NOT NULL DEFAULT '[]',
  is_sponsored INTEGER NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cart_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  offer_id INTEGER NOT NULL REFERENCES seller_offers(id),
  qty INTEGER NOT NULL,
  fulfillment_mode TEXT NOT NULL DEFAULT 'delivery',
  slot_label TEXT DEFAULT 'Tomorrow 6:00 AM – 9:00 AM',
  UNIQUE(user_id, offer_id)
);

CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  po_number TEXT UNIQUE NOT NULL,
  buyer_org_id INTEGER NOT NULL REFERENCES buyer_orgs(id),
  supplier_org_id INTEGER NOT NULL REFERENCES supplier_orgs(id),
  driver_user_id INTEGER REFERENCES users(id),
  fulfillment_mode TEXT NOT NULL,
  slot_label TEXT NOT NULL,
  status TEXT NOT NULL,
  payment_method TEXT NOT NULL,
  payment_status TEXT NOT NULL,
  subtotal_paise INTEGER NOT NULL,
  discount_paise INTEGER NOT NULL DEFAULT 0,
  delivery_fee_paise INTEGER NOT NULL DEFAULT 0,
  cgst_paise INTEGER NOT NULL DEFAULT 0,
  sgst_paise INTEGER NOT NULL DEFAULT 0,
  igst_paise INTEGER NOT NULL DEFAULT 0,
  total_paise INTEGER NOT NULL,
  advance_paid_paise INTEGER NOT NULL DEFAULT 0,
  balance_due_paise INTEGER NOT NULL DEFAULT 0,
  commission_bps INTEGER NOT NULL DEFAULT 0,
  commission_paise INTEGER NOT NULL DEFAULT 0,
  commission_gst_paise INTEGER NOT NULL DEFAULT 0,
  tcs_paise INTEGER NOT NULL DEFAULT 0,
  net_payout_paise INTEGER NOT NULL DEFAULT 0,
  payout_status TEXT NOT NULL DEFAULT 'escrow_hold',
  handover_otp_plain TEXT NOT NULL,
  handover_otp_hash TEXT NOT NULL,
  origin_address TEXT NOT NULL,
  origin_lat REAL NOT NULL,
  origin_lng REAL NOT NULL,
  destination_address TEXT NOT NULL,
  destination_lat REAL NOT NULL,
  destination_lng REAL NOT NULL,
  pod_note TEXT DEFAULT '',
  cheque_ref TEXT DEFAULT '',
  cod_collected_paise INTEGER NOT NULL DEFAULT 0,
  grn_short_note TEXT DEFAULT '',
  credit_note_paise INTEGER NOT NULL DEFAULT 0,
  events_json TEXT NOT NULL DEFAULT '[]',
  items_json TEXT NOT NULL DEFAULT '[]',
  due_date TEXT DEFAULT '',
  delivered_at TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  invoice_number TEXT UNIQUE NOT NULL,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  buyer_org_id INTEGER NOT NULL REFERENCES buyer_orgs(id),
  supplier_org_id INTEGER NOT NULL REFERENCES supplier_orgs(id),
  buyer_name TEXT NOT NULL,
  buyer_gstin TEXT DEFAULT '',
  buyer_gst_registered INTEGER NOT NULL DEFAULT 0,
  supplier_name TEXT NOT NULL,
  supplier_gstin TEXT DEFAULT '',
  place_of_supply TEXT NOT NULL,
  is_interstate INTEGER NOT NULL DEFAULT 0,
  subtotal_paise INTEGER NOT NULL,
  cgst_paise INTEGER NOT NULL DEFAULT 0,
  sgst_paise INTEGER NOT NULL DEFAULT 0,
  igst_paise INTEGER NOT NULL DEFAULT 0,
  delivery_fee_paise INTEGER NOT NULL DEFAULT 0,
  discount_paise INTEGER NOT NULL DEFAULT 0,
  total_paise INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'unpaid',
  items_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger_entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  buyer_org_id INTEGER,
  supplier_org_id INTEGER,
  order_id INTEGER,
  entry_type TEXT NOT NULL,
  amount_paise INTEGER NOT NULL,
  due_date TEXT DEFAULT '',
  settled INTEGER NOT NULL DEFAULT 0,
  description TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rfqs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rfq_number TEXT UNIQUE NOT NULL,
  buyer_org_id INTEGER NOT NULL REFERENCES buyer_orgs(id),
  title TEXT NOT NULL,
  event_type TEXT DEFAULT 'banquet',
  guest_count INTEGER DEFAULT 0,
  needed_by_date TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open',
  items_json TEXT NOT NULL DEFAULT '[]',
  quotes_json TEXT NOT NULL DEFAULT '[]',
  created_order_id INTEGER,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS par_lists (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  buyer_org_id INTEGER NOT NULL REFERENCES buyer_orgs(id),
  name TEXT NOT NULL,
  frequency TEXT NOT NULL DEFAULT 'daily',
  items_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS standing_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  buyer_org_id INTEGER NOT NULL REFERENCES buyer_orgs(id),
  offer_id INTEGER NOT NULL REFERENCES seller_offers(id),
  qty INTEGER NOT NULL,
  cadence TEXT NOT NULL DEFAULT 'daily',
  fulfillment_mode TEXT NOT NULL DEFAULT 'delivery',
  next_run_date TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  master_product_id INTEGER,
  supplier_org_id INTEGER NOT NULL,
  buyer_name TEXT NOT NULL,
  rating INTEGER NOT NULL,
  comment TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outbox_notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER,
  channel TEXT NOT NULL CHECK (channel IN ('whatsapp', 'push', 'sms', 'email')),
  recipient TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  meta_json TEXT DEFAULT '{}',
  is_read INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS platform_config (
  key TEXT PRIMARY KEY,
  value_json TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
"""


def init_and_seed() -> None:
    with get_db() as conn:
        conn.executescript(SCHEMA_SQL)
        existing = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        if existing > 0:
            return

        ts = now_iso()

        # Platform monetization config (0% launch promo enabled toggle!)
        conn.execute(
            "INSERT INTO platform_config (key, value_json, updated_at) VALUES (?, ?, ?)",
            ("monetization", json.dumps({
                "zero_commission_launch_mode": True,
                "launch_promo_until": date_plus(90),
                "pro_monthly_fee_paise": 99900,
                "pro_free_delivery_min_paise": 100000,
                "sponsored_slot_cpc_paise": 1200,
                "cooling_window_hours_perishable": 24,
                "cooling_window_hours_dry": 48,
                "tcs_rate_bps": 100,
                "commission_gst_bps": 1800,
                "coupons": {
                    "HORECA500": {"type": "flat", "value": 50000, "min_order": 500000, "label": "₹500 off orders above ₹5,000"},
                    "FIRST10": {"type": "pct", "value": 10, "max_off": 150000, "min_order": 200000, "label": "10% off up to ₹1,500"},
                },
            }), ts),
        )

        # Users (demo personas across all roles)
        users_seed = [
            ("+919820000001", "rohit@spicecourtmumbai.in", "Rohit Sharma", "buyer", "en", None, None),
            ("+919820000002", "meera@chaikorner.in", "Meera Nair", "buyer", "hi", None, None),
            ("+919820000010", "ops@pantrybridge.in", "Vikram Desai (1P Warehouse)", "warehouse_ops", "en", None, 1),
            ("+919820000020", "vikas@sahydriproduce.in", "Vikas Kulkarni", "supplier", "en", None, 2),
            ("+919820000021", "driver.raju@sahydriproduce.in", "Raju Patil (Driver)", "driver", "hi", None, 2),
            ("+919820000030", "anita@bharatgrains.in", "Anita Agarwal", "supplier", "en", None, 3),
            ("+919820000040", "farhan@coastalcatch.in", "Farhan Shaikh", "supplier", "en", None, 4),
            ("+919820000050", "neha@packcraftindia.in", "Neha Joshi", "supplier", "en", None, 5),
            ("+919820000060", "deepak@malabarcoffee.in", "Deepak Menon", "supplier", "en", None, 6),
            ("+919820000099", "admin@pantrybridge.in", "Kavita Rao (Admin)", "admin", "en", None, None),
        ]
        for row in users_seed:
            conn.execute(
                "INSERT INTO users (phone, email, full_name, role, language, buyer_org_id, supplier_org_id, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (*row, ts),
            )

        # Buyer orgs (1 GSTIN-registered hotel/restaurant + 1 small non-GSTIN cafe!)
        conn.execute(
            """INSERT INTO buyer_orgs (
                owner_user_id, business_name, business_type, fssai_number, fssai_expiry,
                gst_registered, gstin, pan, address_line, city, state, state_code, postal_code,
                latitude, longitude, dock_instructions, kyc_status, is_pro_member, pro_valid_until,
                credit_limit_paise, credit_used_paise, credit_days, wallet_balance_paise, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (1, "Spice Court Hotel & Kitchen", "hotel", "11524001001842", date_plus(240),
             1, "27AABCS1429B1Z1", "AABCS1429B", "Plot 14, Linking Road, Bandra West", "Mumbai", "Maharashtra", "27", "400050",
             19.0607, 72.8362, "Use rear service lane off 16th Road; ask guard for Chef Ramesh at receiving dock.", "verified", 1, date_plus(180),
             25000000, 1850000, 30, 850000, ts),
        )
        conn.execute(
            """INSERT INTO buyer_orgs (
                owner_user_id, business_name, business_type, fssai_number, fssai_expiry,
                gst_registered, gstin, pan, address_line, city, state, state_code, postal_code,
                latitude, longitude, dock_instructions, kyc_status, is_pro_member, pro_valid_until,
                credit_limit_paise, credit_used_paise, credit_days, wallet_balance_paise, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (2, "Chai Korner Cafe", "cafe", "21525009004112", date_plus(190),
             0, "", "BCPMN4421K", "Shop 4, Carter Road Promenade, Bandra West", "Mumbai", "Maharashtra", "27", "400050",
             19.0680, 72.8216, "Small café side counter; deliver before 9 AM rush.", "verified", 0, "",
             3000000, 0, 15, 250000, ts),
        )
        conn.execute("UPDATE users SET buyer_org_id=1 WHERE id=1")
        conn.execute("UPDATE users SET buyer_org_id=2 WHERE id=2")

        # Suppliers: #1 is OWN 1P CENTRAL WAREHOUSE + 4 verified 3P + 1 pending KYC
        suppliers_seed = [
            (3, "PantryBridge Central Warehouse (1P)", 1, "Staples, Oils, Dairy & Packaging", "PB Assured · Express morning dispatch from Vashi Hub",
             "10023022000101", date_plus(320), "27AADCP9988M1Z5", "AADCP9988M", "7712", "HDFC0000240",
             "+91-22-4800-1000", "Gate 3, APMC Sector 19, Vashi", "Navi Mumbai", "Maharashtra", "27", "400705",
             19.0748, 73.0082, "Report to Pickup Bay A1–A4 with your 6-digit OTP or QR code.", "5:00 AM – 10:00 PM",
             80, 100000, 9900, 400000, 1, 1, "verified", "", 4.9, 148),
            (4, "Sahyadri Fresh Produce & Dairy", 0, "Vegetables, Herbs & Farm Dairy", "Nashik & Pune farm-gate crates delivered chilled",
             "11524002003319", date_plus(22), "27ABFCS7123K1Z8", "ABFCS7123K", "4091", "ICIC0000004",
             "+91-22-4800-2211", "Shed 12, Vegetable Market Yard, Vashi", "Navi Mumbai", "Maharashtra", "27", "400703",
             19.0715, 73.0124, "Cold dock behind Gate 2; ask for Vikas at crate counter.", "5:30 AM – 6:00 PM",
             70, 120000, 14900, 450000, 1, 1, "verified", "", 4.8, 92),
            (6, "Bharat Grains & Masala Depot", 0, "Rice, Flour, Pulses & Spices", "Bulk commercial sacks with FSSAI lab batches",
             "11523008005412", date_plus(280), "27BBGPM3301A1Z2", "BBGPM3301A", "8820", "SBIN0000300",
             "+91-22-4800-3344", "Gala 7, Grain Bazaar, Kalamboli", "Navi Mumbai", "Maharashtra", "27", "410218",
             19.0332, 73.1032, "Loading ramp C; forklift available for 10+ sacks.", "7:00 AM – 8:00 PM",
             120, 200000, 19900, 750000, 1, 1, "verified", "", 4.7, 67),
            (7, "Coastal Catch & Poultry Co.", 0, "Seafood, Chicken & Mutton", "Ice-packed hotel cuts & Halal-certified poultry",
             "11524014009811", date_plus(145), "27CCTPC8877R1Z4", "CCTPC8877R", "5501", "AXIS0000028",
             "+91-22-4800-4488", "Unit 9, Sassoon Dock Cold Chain, Colaba", "Mumbai", "Maharashtra", "27", "400005",
             18.9102, 72.8258, "Enter East Ice Gate; bring insulated crates for self-pickup.", "4:30 AM – 2:00 PM",
             55, 250000, 24900, 800000, 1, 1, "verified", "", 4.9, 54),
            (8, "PackCraft Eco & Disposables", 0, "Takeaway Boxes, Cups & Hygiene", "PFAS-free kraft boxes, cups & kitchen chemicals",
             "11524019002104", date_plus(310), "27PKCEF2210H1Z9", "PKCEF2210H", "1290", "KOTK0000612",
             "+91-22-4800-5599", "Building 5, Bhiwandi Logistics Park", "Thane", "Maharashtra", "27", "421302",
             19.2968, 73.0631, "Dispatch Desk B next to weighbridge.", "8:00 AM – 7:00 PM",
             150, 150000, 17900, 600000, 1, 1, "verified", "", 4.6, 39),
            (9, "Malabar Roasters & Tea Guild", 0, "Coffee Beans, Tea & Syrups", "Single-origin Chikmagalur espresso & Assam CTC",
             "21525011007788", date_plus(340), "29MLBRC9912D1Z7", "MLBRC9912D", "6340", "HDFC0001205",
             "+91-80-4800-7766", "44 Industrial Estate, Peenya", "Bengaluru", "Karnataka", "29", "560058",
             13.0285, 77.5197, "Roastery front pickup window.", "9:00 AM – 6:00 PM",
             900, 100000, 29900, 500000, 1, 1, "pending", "Awaiting final FSSAI & bank penny-drop review", 4.9, 14),
        ]
        for s in suppliers_seed:
            conn.execute(
                """INSERT INTO supplier_orgs (
                    owner_user_id, business_name, is_first_party, specialty, tagline, fssai_number, fssai_expiry,
                    gstin, pan, bank_account_last4, bank_ifsc, phone, address_line, city, state, state_code, postal_code,
                    latitude, longitude, pickup_bay_instructions, pickup_hours, service_radius_km,
                    min_order_paise, delivery_fee_paise, free_delivery_threshold_paise,
                    delivery_enabled, pickup_enabled, kyc_status, kyc_note, avg_rating, review_count, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (*s, ts),
            )

        # Categories with Indian HSN defaults + category commission %
        categories_seed = [
            ("oils-ghee", "Oils, Ghee & Fats", "तेल, घी और वसा", "1512", 350, "🫗", 1),
            ("rice-grains", "Rice, Atta & Pulses", "चावल, आटा और दाल", "1006", 300, "🌾", 2),
            ("dairy-paneer", "Dairy, Butter & Paneer", "डेयरी, मक्खन और पनीर", "0406", 400, "🧈", 3),
            ("produce", "Fresh Produce & Herbs", "ताजी सब्जियां और हर्ब्स", "0709", 450, "🥬", 4),
            ("spices-masala", "Spices, Sauces & Masala", "मसाले और सॉस", "0910", 500, "🌶️", 5),
            ("meat-seafood", "Meat, Poultry & Seafood", "मीट, चिकन और सीफूड", "0304", 500, "🦐", 6),
            ("packaging", "Packaging & Hygiene", "पैकेजिंग और स्वच्छता", "4819", 800, "📦", 7),
            ("beverage-cafe", "Coffee, Tea & Syrups", "कॉफी, चाय और सिरप", "0901", 600, "☕", 8),
        ]
        for c in categories_seed:
            conn.execute(
                "INSERT INTO categories (slug, name_en, name_hi, default_hsn, commission_bps, emoji, sort_order) VALUES (?,?,?,?,?,?,?)",
                c,
            )

        # Master standardized catalog SKUs (multi-seller Buy Box!)
        master_seed = [
            (1, "8901491101122", "Fortune", "Fortune Sunlite Refined Sunflower Oil", "फॉर्च्यून सनलाइट रिफाइंड सूरजमुखी तेल",
             "Food-grade commercial 15 L tin ideal for deep frying & Indian tadka kitchens.", "151219", 500, "tin", "15 L Tin", 1, 0, 0, "🫗"),
            (2, "8901537012345", "Daawat", "Daawat Chef's Secret Basmati Rice", "दावत शेफ्स सीक्रेट बासमती चावल",
             "Extra-long aged grain for biryani, pulao, and hotel banquet service.", "100630", 500, "sack", "25 kg Sack", 1, 0, 0, "🍚"),
            (2, "8901725101114", "Aashirvaad", "Aashirvaad Commercial Chakki Atta", "आशीर्वाद कमर्शियल चक्की आटा",
             "High-absorption whole wheat flour for tandoori roti, naan, and parathas.", "110100", 0, "bag", "25 kg Bag", 1, 0, 0, "🌾"),
            (3, "8901262010023", "Amul", "Amul Pasteurised Salted Butter (HoReCa)", "अमूल सॉल्टेड बटर (होरेका पैक)",
             "Commercial chilled carton of 20 × 500 g blocks for gravies & bakery.", "040510", 1200, "carton", "10 kg (20×500g)", 1, 1, 0, "🧈"),
            (3, "8901262010993", "Amul", "Amul Fresh Malai Paneer Blocks", "अमूल ताजा मलाई पनीर",
             "Uniform cube-ready paneer vacuum-sealed for curries and tikkas.", "040610", 500, "box", "5 kg Vacuum Box", 1, 1, 0, "🧀"),
            (5, "8902167000112", "MDH", "MDH Deggi Mirch & Garam Masala Combo", "एमडीएच देगी मिर्च व गरम मसाला पैक",
             "Bulk chef-pack colour chilli and roasted garam masala blend.", "091091", 500, "case", "5 kg Case", 1, 0, 0, "🌶️"),
            (5, "8901058852001", "Veeba", "Veeba Chef Tomato Ketchup Spout Pouch", "वीबा शेफ टोमैटो केचप पाउच",
             "Rich QSR-grade tomato ketchup pouches for burger & cafe lines.", "210320", 1200, "case", "10 kg (10×1kg)", 1, 0, 0, "🍅"),
            (7, "8904000011122", "PackCraft", "3-Ply Kraft Meal Box (750 ml)", "3-प्लाई क्राफ्ट मील बॉक्स (750 ml)",
             "Leak-resistant PFAS-free compostable delivery containers for cloud kitchens.", "481910", 1200, "case", "300 pcs / Case", 1, 0, 1, "📦"),
            (7, "8904000022233", "PackCraft", "Ripple Double-Wall Paper Cup (250 ml)", "रिपल डबल-वॉल पेपर कप (250 ml)",
             "Insulated café takeaway cups with snug sipper lids.", "482369", 1800, "case", "500 pcs / Case", 1, 0, 1, "🥤"),
            (8, "8906011003344", "Tata", "Tata Tea Gold Hotel Blend", "टाटा टी गोल्ड होटल ब्लेंड",
             "Strong Assam CTC & long-leaf tea blend tuned for masala chai service.", "090240", 500, "case", "10 kg Case", 1, 0, 0, "☕"),
        ]
        for m in master_seed:
            conn.execute(
                """INSERT INTO master_products (
                    category_id, ean_barcode, brand, name_en, name_hi, description,
                    hsn_code, gst_rate_bps, unit, pack_size, is_standardized, is_perishable, is_organic, emoji, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (*m, ts),
            )

        # Competing offers on Master SKUs (Buy Box!) + independent farm/artisan listings
        offers_seed = [
            # Fortune Oil (master 1): 1P vs Bharat Grains vs Sahyadri
            (1, 1, "PB-OIL-15L", "", 198500, 225000, 1, 180, "A1-04", 12, 1, 1, [[5, 192000], [15, 186000]], 0),
            (1, 3, "BGM-OIL-15L", "", 194000, 225000, 2, 120, "C2-11", 24, 1, 1, [[6, 189000], [20, 182500]], 1),
            (1, 2, "SHP-OIL-15L", "", 203000, 225000, 1, 45, "D1-02", 16, 1, 1, [[4, 197500]], 0),
            # Daawat Basmati (master 2): 1P vs Bharat Grains
            (2, 1, "PB-RICE-25K", "", 264000, 299000, 1, 140, "B2-08", 12, 1, 1, [[5, 255000], [10, 248000]], 0),
            (2, 3, "BGM-RICE-25K", "", 258000, 299000, 2, 200, "C1-01", 20, 1, 1, [[5, 249000], [15, 239500]], 0),
            # Aashirvaad Atta (master 3): 1P vs Bharat Grains
            (3, 1, "PB-ATTA-25K", "", 118000, 132000, 1, 220, "B1-02", 10, 1, 1, [[5, 113000], [12, 108500]], 0),
            (3, 3, "BGM-ATTA-25K", "", 116500, 132000, 3, 300, "C1-04", 24, 1, 1, [[10, 109000]], 0),
            # Amul Butter (master 4): 1P vs Sahyadri
            (4, 1, "PB-BUT-10K", "", 542000, 580000, 1, 55, "CHILL-02", 8, 1, 1, [[3, 529000]], 0),
            (4, 2, "SHP-BUT-10K", "", 538000, 580000, 1, 32, "COLD-07", 14, 1, 1, [[4, 521000]], 1),
            # Amul Paneer (master 5): Sahyadri vs 1P
            (5, 2, "SHP-PNR-5K", "", 176000, 195000, 1, 64, "COLD-03", 10, 1, 1, [[4, 169000], [10, 162000]], 0),
            (5, 1, "PB-PNR-5K", "", 179500, 195000, 1, 90, "CHILL-05", 8, 1, 1, [[5, 171000]], 0),
            # MDH Spice combo (master 6)
            (6, 1, "PB-MDH-5K", "", 229000, 265000, 1, 70, "A3-09", 12, 1, 1, [[3, 218000]], 0),
            (6, 3, "BGM-MDH-5K", "", 224000, 265000, 2, 95, "C3-08", 22, 1, 1, [[5, 212000]], 0),
            # Veeba Ketchup (master 7)
            (7, 1, "PB-VEE-10K", "", 139000, 160000, 1, 110, "A2-06", 12, 1, 1, [[4, 132000]], 0),
            # Kraft Boxes (master 8): PackCraft vs 1P
            (8, 5, "PKC-BOX-300", "", 245000, 290000, 1, 160, "BAY-B2", 24, 1, 1, [[5, 229000], [12, 214000]], 1),
            (8, 1, "PB-BOX-300", "", 252000, 290000, 1, 95, "D1-10", 12, 1, 1, [[5, 238000]], 0),
            # Ripple Cups (master 9)
            (9, 5, "PKC-CUP-500", "", 218000, 260000, 1, 130, "BAY-B4", 24, 1, 1, [[4, 205000]], 0),
            # Tata Tea Gold (master 10)
            (10, 1, "PB-TEA-10K", "", 485000, 535000, 1, 75, "A4-01", 12, 1, 1, [[3, 468000]], 0),
            (10, 3, "BGM-TEA-10K", "", 479000, 535000, 2, 50, "C4-02", 24, 1, 1, [[5, 459000]], 0),
            # Independent non-standardized farm/fresh/coastal listings (master_product_id = NULL)
            (None, 2, "SHP-TOM-25K", "Nashik Red Roma Tomatoes (Crate 25 kg)", 74000, 95000, 1, 85, "YARD-12", 8, 1, 1, [[5, 69000], [12, 64000]], 0),
            (None, 2, "SHP-ONI-50K", "Lasalgaon Grade-A Red Onions (50 kg Sack)", 135000, 165000, 1, 140, "YARD-09", 10, 1, 1, [[5, 128000]], 0),
            (None, 4, "CSC-PRN-5K", "Tiger Prawns Cleaned & Deveined (5 kg Ice Pack)", 415000, 480000, 1, 24, "ICE-04", 6, 1, 1, [[3, 395000]], 1),
            (None, 4, "CSC-CHK-10K", "Skinless Curry-Cut Broiler Chicken (10 kg Chilled)", 242000, 275000, 1, 48, "ICE-02", 6, 1, 1, [[4, 229000]], 0),
        ]
        for o in offers_seed:
            mid, sid, sku, title_ov, price, mrp, moq, stock, bin_loc, lead, deliv, pickup, tiers, sponsored = o
            conn.execute(
                """INSERT INTO seller_offers (
                    master_product_id, supplier_org_id, sku, title_override, price_paise, mrp_paise,
                    moq, stock_qty, warehouse_bin, lead_hours, delivery_available, pickup_available,
                    price_tiers_json, is_sponsored, is_active, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)""",
                (mid, sid, sku, title_ov, price, mrp, moq, stock, bin_loc, lead, deliv, pickup, json.dumps(tiers), sponsored, ts),
            )

        # Reviews
        reviews_seed = [
            (1, 1, "Bombay Brasserie", 5, "Clean sealed tins and morning 6:30 AM drop never delays prep."),
            (2, 3, "Royal Orchid Banquet", 5, "Aged grains fluff up consistently for 400-guest wedding biryani."),
            (5, 2, "Dakshin Kitchen", 5, "Fresh soft malai paneer, zero sourness even in peak Mumbai humidity."),
            (8, 5, "Tiffin Express Cloud", 4, "Sturdy kraft boxes hold dal makhani cleanly with zero leak."),
        ]
        for rv in reviews_seed:
            conn.execute(
                "INSERT INTO reviews (master_product_id, supplier_org_id, buyer_name, rating, comment, created_at) VALUES (?,?,?,?,?,?)",
                (*rv, ts),
            )

        # Seed two illustrative orders: one OUT FOR DELIVERY (driver Raju), one READY FOR PICKUP (Buyer self-pickup!)
        otp1 = "482910"
        items1 = [{"offer_id": 20, "name": "Nashik Red Roma Tomatoes (Crate 25 kg)", "hsn": "0702", "gst_rate_bps": 0, "qty": 4, "unit_price_paise": 74000, "line_subtotal_paise": 296000}]
        conn.execute(
            """INSERT INTO orders (
                po_number, buyer_org_id, supplier_org_id, driver_user_id, fulfillment_mode, slot_label,
                status, payment_method, payment_status, subtotal_paise, discount_paise, delivery_fee_paise,
                cgst_paise, sgst_paise, igst_paise, total_paise, advance_paid_paise, balance_due_paise,
                commission_bps, commission_paise, commission_gst_paise, tcs_paise, net_payout_paise, payout_status,
                handover_otp_plain, handover_otp_hash, origin_address, origin_lat, origin_lng,
                destination_address, destination_lat, destination_lng, events_json, items_json, due_date, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("PO-IN-2026-1001", 1, 2, 5, "delivery", "Today 7:00 AM – 9:30 AM",
             "out_for_delivery", "cod", "cod_due", 296000, 0, 14900, 0, 0, 0, 310900, 0, 310900,
             0, 0, 0, 0, 310900, "escrow_hold",
             otp1, hash_otp(otp1), "Shed 12, Vegetable Market Yard, Vashi, Navi Mumbai", 19.0715, 73.0124,
             "Plot 14, Linking Road, Bandra West, Mumbai 400050", 19.0607, 72.8362,
             json.dumps([
                 {"status": "placed", "note": "COD order placed by Spice Court Hotel", "at": ts},
                 {"status": "confirmed", "note": "Accepted by Sahyadri Fresh Produce", "at": ts},
                 {"status": "out_for_delivery", "note": "Assigned to driver Raju Patil (MH-43-BG-4412)", "at": ts},
             ]),
             json.dumps(items1), date_plus(0), ts),
        )

        otp2 = "739204"
        items2 = [{"offer_id": 1, "name": "Fortune Sunlite Refined Sunflower Oil (15 L Tin)", "hsn": "151219", "gst_rate_bps": 500, "qty": 3, "unit_price_paise": 198500, "line_subtotal_paise": 595500}]
        conn.execute(
            """INSERT INTO orders (
                po_number, buyer_org_id, supplier_org_id, driver_user_id, fulfillment_mode, slot_label,
                status, payment_method, payment_status, subtotal_paise, discount_paise, delivery_fee_paise,
                cgst_paise, sgst_paise, igst_paise, total_paise, advance_paid_paise, balance_due_paise,
                commission_bps, commission_paise, commission_gst_paise, tcs_paise, net_payout_paise, payout_status,
                handover_otp_plain, handover_otp_hash, origin_address, origin_lat, origin_lng,
                destination_address, destination_lat, destination_lng, events_json, items_json, due_date, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("PO-IN-2026-1002", 1, 1, None, "pickup", "Today 11:00 AM – 1:00 PM",
             "ready_for_pickup", "credit", "credit_net30", 595500, 0, 0, 14888, 14888, 0, 625276, 0, 625276,
             0, 0, 0, 0, 625276, "escrow_hold",
             otp2, hash_otp(otp2), "Gate 3, APMC Sector 19, Vashi, Navi Mumbai 400705", 19.0748, 73.0082,
             "Gate 3, APMC Sector 19, Vashi, Navi Mumbai 400705", 19.0748, 73.0082,
             json.dumps([
                 {"status": "placed", "note": "Self-pickup order on Net-30 credit", "at": ts},
                 {"status": "packed", "note": "Staged at Bay A2 by 1P Warehouse Ops", "at": ts},
                 {"status": "ready_for_pickup", "note": "Show Pickup OTP 739204 at Gate 3", "at": ts},
             ]),
             json.dumps(items2), date_plus(30), ts),
        )

        # Invoices for the 2 seeded orders
        conn.execute(
            """INSERT INTO invoices (
                invoice_number, order_id, buyer_org_id, supplier_org_id, buyer_name, buyer_gstin, buyer_gst_registered,
                supplier_name, supplier_gstin, place_of_supply, is_interstate, subtotal_paise,
                cgst_paise, sgst_paise, igst_paise, delivery_fee_paise, discount_paise, total_paise, status, items_json, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("GST-2627-0001", 1, 1, 2, "Spice Court Hotel & Kitchen", "27AABCS1429B1Z1", 1,
             "Sahyadri Fresh Produce & Dairy", "27ABFCS7123K1Z8", "Maharashtra (27)", 0, 296000,
             0, 0, 0, 14900, 0, 310900, "cod_due", json.dumps(items1), ts),
        )
        conn.execute(
            """INSERT INTO invoices (
                invoice_number, order_id, buyer_org_id, supplier_org_id, buyer_name, buyer_gstin, buyer_gst_registered,
                supplier_name, supplier_gstin, place_of_supply, is_interstate, subtotal_paise,
                cgst_paise, sgst_paise, igst_paise, delivery_fee_paise, discount_paise, total_paise, status, items_json, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("GST-2627-0002", 2, 1, 1, "Spice Court Hotel & Kitchen", "27AABCS1429B1Z1", 1,
             "PantryBridge Central Warehouse (1P)", "27AADCP9988M1Z5", "Maharashtra (27)", 0, 595500,
             14888, 14888, 0, 0, 0, 625276, "credit_open", json.dumps(items2), ts),
        )

        # Ledger entries for Buyer #1 credit line
        conn.execute(
            "INSERT INTO ledger_entries (buyer_org_id, supplier_org_id, order_id, entry_type, amount_paise, due_date, settled, description, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (1, 1, 2, "debit_invoice", 625276, date_plus(30), 0, "Net-30 invoice GST-2627-0002 (PO-IN-2026-1002)", ts),
        )
        conn.execute(
            "INSERT INTO ledger_entries (buyer_org_id, supplier_org_id, order_id, entry_type, amount_paise, due_date, settled, description, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (1, 3, None, "debit_invoice", 1224724, date_plus(5), 0, "Prior Net-30 balance — Bharat Grains bulk sack order", ts),
        )
        conn.execute(
            "INSERT INTO ledger_entries (buyer_org_id, supplier_org_id, order_id, entry_type, amount_paise, due_date, settled, description, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (1, None, None, "wallet_topup", 850000, "", 1, "UPI prepaid kitchen wallet deposit", ts),
        )

        # Par List & Standing Order
        conn.execute(
            "INSERT INTO par_lists (buyer_org_id, name, frequency, items_json, created_at) VALUES (?,?,?,?,?)",
            (1, "Daily Tandoor & Gravy Prep Sheet", "daily", json.dumps([
                {"offer_id": 6, "name": "Aashirvaad Commercial Chakki Atta", "par_qty": 6, "on_hand_qty": 2},
                {"offer_id": 10, "name": "Amul Fresh Malai Paneer Blocks", "par_qty": 5, "on_hand_qty": 1},
                {"offer_id": 20, "name": "Nashik Red Roma Tomatoes", "par_qty": 4, "on_hand_qty": 1},
            ]), ts),
        )
        conn.execute(
            "INSERT INTO standing_orders (buyer_org_id, offer_id, qty, cadence, fulfillment_mode, next_run_date, is_active, created_at) VALUES (?,?,?,?,?,?,1,?)",
            (2, 18, 2, "weekly", "delivery", date_plus(3), ts),
        )

        # Sample Banquet RFQ
        conn.execute(
            "INSERT INTO rfqs (rfq_number, buyer_org_id, title, event_type, guest_count, needed_by_date, status, items_json, quotes_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("RFQ-IN-2026-001", 1, "Wedding Banquet — 450 Guests Raw Material Lot", "wedding_catering", 450, date_plus(12), "open",
             json.dumps([
                 {"name": "Daawat Chef's Secret Basmati Rice (25 kg)", "qty": 8, "unit": "sack"},
                 {"name": "Amul Fresh Malai Paneer (5 kg)", "qty": 10, "unit": "box"},
                 {"name": "Fortune Refined Oil (15 L Tin)", "qty": 6, "unit": "tin"},
             ]),
             json.dumps([
                 {"id": 1, "supplier_org_id": 3, "supplier_name": "Bharat Grains & Masala Depot", "total_paise": 5240000, "lead_hours": 24, "note": "Includes unloading at Bandra service dock + 15-day credit."}
             ]), ts),
        )

        # Initial Push + WhatsApp outbox messages
        outbox_seed = [
            (1, "whatsapp", "+919820000001", "Order Ready for Pickup", "PO-IN-2026-1002 is staged at Gate 3, APMC Vashi (Bay A2). Show Pickup OTP 739204. Navigate via Google Maps in PantryBridge.", "{}"),
            (5, "push", "+919820000021", "Delivery Stop Assigned", "Deliver PO-IN-2026-1001 to Spice Court Hotel, Bandra West. Collect COD ₹3,109 & verify Delivery OTP.", "{}"),
            (4, "whatsapp", "+919820000020", "FSSAI Expiry Reminder (22 days)", "Your FSSAI license 11524002003319 expires in 22 days. Upload renewed copy in KYC settings to avoid listing pause.", "{}"),
        ]
        for msg in outbox_seed:
            conn.execute(
                "INSERT INTO outbox_notifications (user_id, channel, recipient, title, body, meta_json, is_read, created_at) VALUES (?,?,?,?,?,?,0,?)",
                (*msg, ts),
            )

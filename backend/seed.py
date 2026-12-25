"""Deterministic, idempotent demo seed data for PantryBridge (local sandbox only).

Seeded demo accounts (active only when SEED_DEMO_DATA=true; passwords overrideable via DEMO_SEED_PASSWORD):
- Admin:      admin@pantrybridge.local        / PantryAdmin!2026
- Restaurant: chef@solsticekitchen.local      / SolsticeChef!2026
- Restaurant: buyer@oliveandoak.local         / OliveOak!2026
- Restaurant: orders@mariposa.local           / Mariposa!2026
- Restaurant: ops@saffronhouse.local          / Saffron!2026
- Supplier:   sales@valleycrest.local         / ValleyCrest!2026
- Supplier:   desk@harborline.local           / HarborLine!2026
- Supplier:   orders@hearthstone.local        / HearthStone!2026
- Supplier:   hello@meadowbrook.local         / MeadowBrook!2026
- Supplier:   supply@apexkitchen.local        / ApexKitchen!2026
- Supplier:   hello@pacificroots.local        / PacificRoots!2026 (pending verification)
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

from backend.db import require_lastrowid
from backend.routers.reviews import recompute_supplier_rating
from backend.security import hash_password
from backend.services.pricing import (
    compute_delivery_fee,
    compute_line_totals,
    resolve_unit_price,
)


def _iso_days_ago(days: int, hour: int = 10) -> str:
    dt = datetime.now(UTC) - timedelta(days=days)
    dt = dt.replace(hour=hour, minute=15, second=0, microsecond=0)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _date_plus(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


def seed_database(
    conn: sqlite3.Connection,
    integrations=None,
    password_override: str | None = None,
) -> bool:
    """Populate realistic marketplace seed data if the database has no users yet.

    Returns True if seeding occurred, False if skipped (already seeded).
    """
    existing_users = conn.execute("SELECT COUNT(*) AS cnt FROM users;").fetchone()["cnt"]
    if existing_users > 0:
        return False

    def _pw(default_pw: str) -> str:
        return hash_password(password_override or default_pw)

    def _geo(city: str, state: str, postal: str) -> tuple[float, float]:
        if integrations is not None:
            pt = integrations.geocoding.geocode(city, state, postal)
            return pt.lat, pt.lng
        return 37.7749, -122.4194

    now = _iso_days_ago(0, 9)

    # 1. Categories (8 categories matching local SVGs in frontend/public/illustrations/)
    categories_seed = [
        ("produce", "Produce & Greens", "Field-fresh heirloom vegetables, citrus, herbs, and seasonal greens.", "cat-produce.svg", 1),
        ("seafood", "Seafood & Shellfish", "Day-boat fish, wild-caught fillets, and sustainable shellfish.", "cat-seafood.svg", 2),
        ("butcher", "Butcher & Poultry", "Pasture-raised beef, heritage pork, lamb, and air-chilled poultry.", "cat-butcher.svg", 3),
        ("dairy", "Dairy & Eggs", "Farmstead cheeses, cultured butter, cream, and pasture eggs.", "cat-dairy.svg", 4),
        ("bakery", "Artisan Bakery", "Naturally leavened loaves, brioche buns, and laminated pastries.", "cat-bakery.svg", 5),
        ("pantry", "Pantry & Dry Goods", "Cold-pressed oils, heirloom grains, vinegars, spices, and preserves.", "cat-pantry.svg", 6),
        ("supplies", "Kitchen Supplies", "Compostable takeout ware, parchment, nitrile gloves, and cleaning.", "cat-supplies.svg", 7),
        ("beverage", "Coffee & Beverages", "Whole-bean roasts, botanical shrubs, sparkling water, and teas.", "cat-beverage.svg", 8),
    ]
    cat_ids: dict[str, int] = {}
    for slug, name, desc, illus, sort_order in categories_seed:
        cur = conn.execute(
            """
            INSERT INTO categories (slug, name, description, illustration_file, sort_order)
            VALUES (?, ?, ?, ?, ?);
            """,
            (slug, name, desc, illus, sort_order),
        )
        cat_ids[slug] = require_lastrowid(cur.lastrowid)

    # 2. Users (Admin + 4 Restaurants + 6 Suppliers)
    cur = conn.execute(
        """
        INSERT INTO users (email, password_hash, full_name, role, is_active, created_at, updated_at)
        VALUES (?, ?, ?, 'admin', 1, ?, ?);
        """,
        ("admin@pantrybridge.local", _pw("PantryAdmin!2026"), "Elena Vance", _iso_days_ago(60), now),
    )
    admin_user_id = require_lastrowid(cur.lastrowid)

    restaurants_seed = [
        ("chef@solsticekitchen.local", "SolsticeChef!2026", "Maya Lin", "Solstice Kitchen", "California Seasonal", "415-555-0110", "482 Valencia St", "San Francisco", "CA", "94103", "Deliver via rear alley dock between 6:00 and 9:30 AM."),
        ("buyer@oliveandoak.local", "OliveOak!2026", "Marco Bellini", "Olive & Oak Bistro", "Wood-Fired Italian", "510-555-0142", "3108 College Ave", "Berkeley", "CA", "94705", "Ring prep bell twice; walk-in cooler inside side door."),
        ("orders@mariposa.local", "Mariposa!2026", "Sofia Morales", "Mariposa Cantina", "Coastal Mexican", "415-555-0188", "2190 Chestnut St", "San Francisco", "CA", "94123", "Please place seafood on top rack inside insulated crate."),
        ("ops@saffronhouse.local", "Saffron!2026", "Devon Patel", "Saffron House", "Modern South Asian", "408-555-0194", "154 S First St", "San Jose", "CA", "95113", "Check in with sous chef on duty at loading bay B."),
    ]
    rest_ids: dict[str, int] = {}
    rest_user_ids: dict[str, int] = {}
    for email, pw, full_name, biz, cuisine, phone, addr, city, state, postal, instructions in restaurants_seed:
        u_cur = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, is_active, created_at, updated_at)
            VALUES (?, ?, ?, 'restaurant', 1, ?, ?);
            """,
            (email, _pw(pw), full_name, _iso_days_ago(45), now),
        )
        uid = require_lastrowid(u_cur.lastrowid)
        lat, lng = _geo(city, state, postal)
        r_cur = conn.execute(
            """
            INSERT INTO restaurants (
                user_id, business_name, cuisine_type, phone, address_line,
                city, state, postal_code, latitude, longitude, delivery_instructions,
                verification_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'verified', ?, ?);
            """,
            (uid, biz, cuisine, phone, addr, city, state, postal, lat, lng, instructions, _iso_days_ago(45), now),
        )
        rest_ids[biz] = require_lastrowid(r_cur.lastrowid)
        rest_user_ids[biz] = uid

    suppliers_seed = [
        ("sales@valleycrest.local", "ValleyCrest!2026", "Caleb Mercer", "Valley Crest Farms", "valley-crest-farms", "Peak-season organic produce & specialty herbs", "Family-owned regenerative farms across Sonoma and Salinas delivering harvest-same-day crates to Bay Area kitchens.", "Organic Produce", "707-555-0121", "840 Dry Creek Rd", "Petaluma", "CA", "94952", 95.0, 1, 8500, 1800, 25000, "verified"),
        ("desk@harborline.local", "HarborLine!2026", "Hannah Brooks", "Harborline Seafood", "harborline-seafood", "Day-boat Pacific fish & cold-water shellfish", "MSC-certified catch unloaded each dawn at Half Moon Bay and Pier 45. Iced and packed for morning pass.", "Seafood & Shellfish", "415-555-0133", "220 Harbor Blvd", "Half Moon Bay", "CA", "94019", 80.0, 1, 15000, 2500, 45000, "verified"),
        ("orders@hearthstone.local", "HearthStone!2026", "Lucas Meyer", "Hearthstone Butcher & Bakery", "hearthstone-butcher-bakery", "Pasture-raised meats & wood-fired wholesale bread", "Whole-animal butchery paired with our naturally leavened commercial bakehouse—ideal for bistro dinner service.", "Butcher & Bakery", "510-555-0155", "1122 4th St", "Oakland", "CA", "94607", 70.0, 2, 12000, 2200, 35000, "verified"),
        ("hello@meadowbrook.local", "MeadowBrook!2026", "Claire Moreau", "Meadowbrook Dairy & Pantry", "meadowbrook-dairy-pantry", "Farmstead cheeses, cultured butter & estate oils", "Small-batch creameries from Marin and curated Mediterranean pantry staples stocked in temperature-controlled vans.", "Dairy & Pantry", "415-555-0166", "55 Point Reyes Way", "Novato", "CA", "94945", 100.0, 1, 9000, 1600, 28000, "verified"),
        ("supply@apexkitchen.local", "ApexKitchen!2026", "Marcus Chen", "Apex Kitchen Supply & Roasters", "apex-kitchen-supply", "Eco takeout ware, kitchen tools & house-roasted coffee", "Keep back-of-house moving with compostable packaging, prep essentials, and small-lot espresso blends.", "Supplies & Beverage", "408-555-0177", "901 Industrial Pkwy", "South San Francisco", "CA", "94080", 120.0, 1, 7500, 1400, 22000, "verified"),
        ("hello@pacificroots.local", "PacificRoots!2026", "Nadia Okafor", "Pacific Roots Microgreens", "pacific-roots-microgreens", "Hydroponic microgreens & edible blossoms", "Recently applied wholesale urban farm specializing in chef garnishes, pea tendrils, and shiso.", "Microgreens & Herbs", "510-555-0199", "418 Adeline St", "Oakland", "CA", "94607", 45.0, 1, 5000, 1200, 15000, "pending"),
    ]
    sup_ids: dict[str, int] = {}
    sup_user_ids: dict[str, int] = {}
    sup_meta: dict[str, dict] = {}
    for (
        email, pw, full_name, biz, slug, tagline, desc, specialty, phone,
        addr, city, state, postal, radius, lead, min_ord, fee, free_thresh, status
    ) in suppliers_seed:
        u_cur = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role, is_active, created_at, updated_at)
            VALUES (?, ?, ?, 'supplier', 1, ?, ?);
            """,
            (email, _pw(pw), full_name, _iso_days_ago(50), now),
        )
        uid = require_lastrowid(u_cur.lastrowid)
        lat, lng = _geo(city, state, postal)
        s_cur = conn.execute(
            """
            INSERT INTO suppliers (
                user_id, business_name, slug, tagline, description, specialty, phone,
                address_line, city, state, postal_code, latitude, longitude,
                service_radius_miles, base_lead_days, min_order_cents, delivery_fee_cents,
                free_delivery_threshold_cents, verification_status, avg_rating, review_count,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, 0, ?, ?);
            """,
            (
                uid, biz, slug, tagline, desc, specialty, phone,
                addr, city, state, postal, lat, lng,
                radius, lead, min_ord, fee, free_thresh, status, _iso_days_ago(50), now
            ),
        )
        sid = require_lastrowid(s_cur.lastrowid)
        sup_ids[biz] = sid
        sup_user_ids[biz] = uid
        sup_meta[biz] = {
            "id": sid,
            "name": biz,
            "fee": fee,
            "free_thresh": free_thresh,
        }

    # 3. 32 Rich Wholesale Products (with tiered bulk pricing)
    # tuple: (supplier_name, cat_slug, sku, name, desc, unit, pack_size, base_cents, tax_bps, moq, stock, lead, origin, tags, org, loc, tiers)
    products_seed = [
        # Valley Crest Farms (7 products)
        ("Valley Crest Farms", "produce", "VCF-TOM-10", "Heirloom Brandywine Tomatoes", "Sun-ripened mixed crimson and Cherokee purple tomatoes packed single-layer.", "case", "10 lb flat", 3800, 0, 1, 85, 1, "Sonoma County, CA", "heirloom,organic,seasonal", 1, 1, [(5, 3450), (10, 3150)]),
        ("Valley Crest Farms", "produce", "VCF-ARU-03", "Wild Baby Arugula", "Triple-washed peppery arugula with crisp tender stems for dinner salads.", "case", "3 lb box", 2400, 0, 2, 120, 1, "Salinas Valley, CA", "greens,triple-washed,organic", 1, 1, [(6, 2150), (12, 1950)]),
        ("Valley Crest Farms", "produce", "VCF-AVO-48", "Hass Avocados (48 ct)", "Dry-matter checked creamy avocados staged for 2-day ripening.", "case", "48 count", 6200, 0, 1, 64, 1, "Ventura, CA", "hass,ripe-staged", 0, 1, [(4, 5750), (8, 5400)]),
        ("Valley Crest Farms", "produce", "VCF-LEM-20", "Meyer Lemons", "Aromatic thin-skinned Meyer lemons prized for dressings and pastry.", "case", "20 lb crate", 4600, 0, 1, 70, 1, "Petaluma, CA", "citrus,organic", 1, 1, [(5, 4200)]),
        ("Valley Crest Farms", "produce", "VCF-MSH-05", "Chanterelle Mushrooms", "Foraged golden chanterelles brushed clean and packed in ventilated trays.", "case", "5 lb tray", 9500, 0, 1, 28, 2, "Mendocino, CA", "foraged,mushrooms,seasonal", 0, 1, [(3, 8900)]),
        ("Valley Crest Farms", "produce", "VCF-HRB-01", "Chef Herb Bundle Pack", "Curated assortment of thyme, rosemary, chives, tarragon, and basil.", "bundle", "12 bunches", 2900, 0, 1, 95, 1, "Sonoma County, CA", "herbs,organic", 1, 1, [(5, 2600), (10, 2400)]),
        ("Valley Crest Farms", "produce", "VCF-CAR-25", "Rainbow Nantes Carrots", "Sweet slender heirloom carrots with green tops intact for roasting.", "case", "25 lb sack", 4100, 0, 1, 74, 1, "Salinas Valley, CA", "root-veg,organic,local", 1, 1, [(4, 3750)]),

        # Harborline Seafood (6 products)
        ("Harborline Seafood", "seafood", "HLS-HAL-10", "Pacific Halibut Fillet (Skin-Off)", "Wild-caught line-hooked halibut trimmed into center-cut loin portions.", "case", "10 lb iced", 18500, 0, 1, 32, 1, "Half Moon Bay, CA", "wild-caught,day-boat,fillet", 0, 1, [(3, 17400), (6, 16500)]),
        ("Harborline Seafood", "seafood", "HLS-SAL-10", "King Salmon Side (Pin-Boned)", "Rich ocean-run Chinook salmon scaled, trimmed, and pin-boned.", "case", "10 lb side", 16800, 0, 1, 40, 1, "Monterey Bay, CA", "wild-caught,salmon", 0, 1, [(4, 15900)]),
        ("Harborline Seafood", "seafood", "HLS-OYS-100", "Hog Island Sweetwater Oysters", "Deep-cupped briny oysters harvested same morning with clean finish.", "sack", "100 count", 13200, 0, 1, 25, 1, "Tomales Bay, CA", "shellfish,oysters,raw-bar", 0, 1, [(3, 12200)]),
        ("Harborline Seafood", "seafood", "HLS-SCL-05", "Dry-Pack U-10 Sea Scallops", "Chemical-free diver scallops delivering deep caramelized sear.", "case", "5 lb tub", 14200, 0, 1, 36, 1, "Pacific Coast", "dry-pack,scallops", 0, 0, [(4, 13400)]),
        ("Harborline Seafood", "seafood", "HLS-MUS-10", "Penn Cove Mediterranean Mussels", "Sweet rope-grown mussels purged and debearded ready for steam pot.", "bag", "10 lb mesh", 4400, 0, 2, 55, 1, "Puget Sound, WA", "shellfish,mussels", 0, 0, [(6, 4050)]),
        ("Harborline Seafood", "seafood", "HLS-BRC-10", "Black Cod (Sablefish) Fillets", "Buttery high-omega sablefish ideal for miso glaze or wood roasting.", "case", "10 lb iced", 15400, 0, 1, 22, 2, "Fort Bragg, CA", "wild-caught,sablefish", 0, 1, [(3, 14600)]),

        # Hearthstone Butcher & Bakery (7 products)
        ("Hearthstone Butcher & Bakery", "butcher", "HSB-RIB-15", "Prime Ribeye Boneless Subprimal", "28-day dry-aged pasture-raised ribeye ready for steakhouse fabrication.", "case", "15 lb avg", 24800, 0, 1, 24, 2, "Marin & Sonoma, CA", "dry-aged,prime,beef", 0, 1, [(3, 23500)]),
        ("Hearthstone Butcher & Bakery", "butcher", "HSB-CHK-20", "Air-Chilled Whole Chickens", "Heritage breed birds air-chilled for crisp skin and clean roast flavor.", "case", "6 birds (20 lb)", 8800, 0, 1, 48, 1, "Petaluma, CA", "poultry,pasture-raised,air-chilled", 1, 1, [(4, 8200), (8, 7700)]),
        ("Hearthstone Butcher & Bakery", "butcher", "HSB-PRK-12", "Berkshire Pork Belly (Skin-On)", "Richly marbled heritage pork belly ideal for braising or curing.", "case", "12 lb slab", 9600, 0, 1, 34, 2, "Napa Valley, CA", "heritage,pork", 0, 1, [(4, 9000)]),
        ("Hearthstone Butcher & Bakery", "butcher", "HSB-LMB-08", "French-Trimmed Rack of Lamb", "Frenched 8-bone racks from coastal pasture flocks.", "case", "8 racks", 17200, 0, 1, 18, 2, "Mendocino, CA", "lamb,pasture-raised", 0, 1, [(3, 16200)]),
        ("Hearthstone Butcher & Bakery", "bakery", "HSB-SRD-12", "Country Sourdough Boules", "36-hour naturally leavened hearth loaves with blistered dark crust.", "crate", "12 loaves", 5800, 0, 1, 60, 1, "Oakland, CA", "sourdough,artisan,vegan", 1, 1, [(4, 5300), (8, 4900)]),
        ("Hearthstone Butcher & Bakery", "bakery", "HSB-BRI-36", "Toasted Brioche Burger Buns", "Golden butter-enriched 4-inch brioche buns sliced for fast line assembly.", "case", "36 buns", 3900, 0, 2, 90, 1, "Oakland, CA", "brioche,buns", 0, 1, [(6, 3500), (12, 3200)]),
        ("Hearthstone Butcher & Bakery", "bakery", "HSB-CRS-24", "All-Butter Croissants (Par-Baked)", "Laminated French-style croissants ready for 16-minute oven finish.", "case", "24 count", 4600, 0, 1, 52, 1, "Oakland, CA", "pastry,par-baked", 0, 1, [(5, 4200)]),

        # Meadowbrook Dairy & Pantry (6 products)
        ("Meadowbrook Dairy & Pantry", "dairy", "MDP-BUT-10", "Cultured European-Style Butter", "84% butterfat cultured creamery blocks with balanced sea-salt tang.", "case", "10 lb (20×8oz)", 7400, 0, 1, 66, 1, "Point Reyes, CA", "butter,cultured,local", 1, 1, [(4, 6850), (8, 6500)]),
        ("Meadowbrook Dairy & Pantry", "dairy", "MDP-EGG-15", "Pasture-Raised Heirloom Eggs", "Deep amber-yolk AA eggs gathered daily from rotating clover flocks.", "case", "15 dozen", 7800, 0, 1, 58, 1, "Petaluma, CA", "eggs,pasture-raised,organic", 1, 1, [(4, 7250)]),
        ("Meadowbrook Dairy & Pantry", "dairy", "MDP-BUR-12", "Fresh Hand-Pulled Burrata", "Silky mozzarella shells filled with stracciatella cream in whey tubs.", "case", "12 × 4 oz", 5400, 0, 1, 44, 1, "Sonoma, CA", "cheese,burrata,fresh", 0, 1, [(5, 4950)]),
        ("Meadowbrook Dairy & Pantry", "pantry", "MDP-EVO-03", "Estate Arbequina Olive Oil", "First cold-press green harvest EVOO with bright almond-pepper finish.", "tin", "3 L tin", 6800, 0, 1, 80, 1, "Yolo County, CA", "olive-oil,cold-press,local", 1, 1, [(4, 6250), (8, 5900)]),
        ("Meadowbrook Dairy & Pantry", "pantry", "MDP-SAN-06", "DOP San Marzano Whole Tomatoes", "Sweet volcanic-soil plum tomatoes packed in pure basil puree.", "case", "6 × #10 cans", 4900, 0, 2, 110, 1, "Campania, Italy", "tomatoes,pantry,dop", 0, 0, [(5, 4450), (10, 4200)]),
        ("Meadowbrook Dairy & Pantry", "pantry", "MDP-FLR-50", "Tipo 00 Wood-Oven Pizza Flour", "High-hydration finely milled Italian wheat for leopard-spotted crusts.", "bag", "50 lb sack", 4600, 0, 2, 75, 2, "Naples, Italy", "flour,baking,00", 0, 0, [(6, 4200)]),

        # Apex Kitchen Supply & Roasters (6 products)
        ("Apex Kitchen Supply & Roasters", "supplies", "AKS-CLM-250", "Compostable Clamshell Containers", "BPI-certified sugarcane fiber 9x9 takeout boxes, grease-resistant.", "case", "250 count", 5400, 825, 1, 140, 1, "Bay Area Warehouse", "compostable,takeout,eco", 0, 0, [(4, 4950), (10, 4600)]),
        ("Apex Kitchen Supply & Roasters", "supplies", "AKS-GLV-10", "Black Nitrile Prep Gloves (L)", "Powder-free 4 mil food-safe textured nitrile examination gloves.", "case", "1000 gloves", 6800, 825, 1, 95, 1, "Bay Area Warehouse", "gloves,safety,prep", 0, 0, [(5, 6200)]),
        ("Apex Kitchen Supply & Roasters", "supplies", "AKS-PRCH-01", "Unbleached Half-Sheet Parchment", "Silicone-coated oven-safe baking sheets rated to 450°F.", "case", "1000 sheets", 4200, 825, 1, 88, 1, "Pacific Northwest", "baking,parchment,unbleached", 0, 0, [(4, 3850)]),
        ("Apex Kitchen Supply & Roasters", "beverage", "AKS-ESP-05", "Solstice House Espresso Blend", "Whole-bean medium roast with notes of toasted hazelnut and dark cocoa.", "bag", "5 lb valve bag", 5900, 0, 2, 65, 1, "Oakland, CA", "coffee,espresso,roast", 1, 1, [(6, 5400), (12, 5050)]),
        ("Apex Kitchen Supply & Roasters", "beverage", "AKS-SPK-24", "Mountain Mineral Sparkling Water", "Crisp high-carbonation mineral water in recyclable 750ml glass.", "case", "24 bottles", 3600, 825, 2, 130, 1, "Mendocino, CA", "beverage,sparkling,glass", 0, 1, [(6, 3250), (12, 3000)]),
        ("Apex Kitchen Supply & Roasters", "beverage", "AKS-MTC-01", "Ceremonial Uji Matcha Tin", "First-harvest shade-grown stone-milled green tea for cafe lattes.", "tin", "1 lb bulk tin", 8400, 0, 1, 42, 2, "Kyoto, Japan", "matcha,tea,cafe", 1, 0, [(3, 7800)]),
    ]

    prod_ids: dict[str, dict] = {}
    for (
        sup_name, cat_slug, sku, name, desc, unit, pack_size, base_cents, tax_bps,
        moq, stock, lead, origin, tags, org, loc, tiers
    ) in products_seed:
        p_cur = conn.execute(
            """
            INSERT INTO products (
                supplier_id, category_id, sku, name, description, unit, pack_size,
                base_price_cents, tax_rate_bps, moq, stock_qty, lead_time_days,
                origin_region, tags, is_organic, is_local, is_active, image_url,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, '', ?, ?);
            """,
            (
                sup_ids[sup_name], cat_ids[cat_slug], sku, name, desc, unit, pack_size,
                base_cents, tax_bps, moq, stock, lead, origin, tags, org, loc,
                _iso_days_ago(35), now,
            ),
        )
        pid = require_lastrowid(p_cur.lastrowid)
        for min_qty, tier_price in tiers:
            conn.execute(
                "INSERT INTO price_tiers (product_id, min_qty, unit_price_cents) VALUES (?, ?, ?);",
                (pid, min_qty, tier_price),
            )
        prod_ids[sku] = {
            "id": pid,
            "supplier_name": sup_name,
            "supplier_id": sup_ids[sup_name],
            "sku": sku,
            "name": name,
            "unit": unit,
            "base_cents": base_cents,
            "tax_bps": tax_bps,
            "tiers": [{"min_qty": mq, "unit_price_cents": tp} for mq, tp in tiers],
        }

    # 4. Orders across ALL 6 statuses + Invoices + Order Events
    # (po_number, inv_number, rest_name, sup_name, status, inv_status, days_ago, items: [(sku, qty)], tracking_note, cancel_reason)
    orders_seed = [
        ("PO-20261204-A101", "INV-20261204-A101", "Solstice Kitchen", "Valley Crest Farms", "delivered", "paid", 20, [("VCF-TOM-10", 6), ("VCF-ARU-03", 6), ("VCF-HRB-01", 3)], "Dropped at rear dock 7:05 AM", ""),
        ("PO-20261207-B202", "INV-20261207-B202", "Solstice Kitchen", "Harborline Seafood", "delivered", "paid", 17, [("HLS-HAL-10", 2), ("HLS-OYS-100", 1)], "Iced tote signed by sous chef", ""),
        ("PO-20261210-C303", "INV-20261210-C303", "Olive & Oak Bistro", "Meadowbrook Dairy & Pantry", "delivered", "paid", 14, [("MDP-BUR-12", 4), ("MDP-EVO-03", 2), ("MDP-FLR-50", 6)], "Delivered Van #2", ""),
        ("PO-20261212-D404", "INV-20261212-D404", "Olive & Oak Bistro", "Hearthstone Butcher & Bakery", "delivered", "paid", 12, [("HSB-RIB-15", 1), ("HSB-SRD-12", 4)], "Morning bakehouse drop 6:40 AM", ""),
        ("PO-20261214-E505", "INV-20261214-E505", "Mariposa Cantina", "Valley Crest Farms", "delivered", "unpaid", 10, [("VCF-AVO-48", 4), ("VCF-LEM-20", 3), ("VCF-CAR-25", 2)], "Left inside produce cooler", ""),
        ("PO-20261216-F606", "INV-20261216-F606", "Saffron House", "Apex Kitchen Supply & Roasters", "delivered", "paid", 8, [("AKS-CLM-250", 4), ("AKS-GLV-10", 2), ("AKS-SPK-24", 6)], "Dock B receipt signed", ""),
        ("PO-20261218-G707", "INV-20261218-G707", "Solstice Kitchen", "Hearthstone Butcher & Bakery", "shipped", "unpaid", 6, [("HSB-CHK-20", 4), ("HSB-BRI-36", 6)], "Driver en route via Market St — ETA 7:30 AM", ""),
        ("PO-20261219-H808", "INV-20261219-H808", "Mariposa Cantina", "Harborline Seafood", "preparing", "unpaid", 5, [("HLS-SAL-10", 2), ("HLS-MUS-10", 4)], "Portioning fillets in cold room", ""),
        ("PO-20261221-J909", "INV-20261221-J909", "Olive & Oak Bistro", "Valley Crest Farms", "confirmed", "unpaid", 3, [("VCF-MSH-05", 2), ("VCF-TOM-10", 5)], "", ""),
        ("PO-20261222-K010", "INV-20261222-K010", "Solstice Kitchen", "Meadowbrook Dairy & Pantry", "pending", "unpaid", 2, [("MDP-BUT-10", 3), ("MDP-EGG-15", 2)], "", ""),
        ("PO-20261223-L111", "INV-20261223-L111", "Saffron House", "Valley Crest Farms", "pending", "unpaid", 1, [("VCF-HRB-01", 5), ("VCF-CAR-25", 4)], "", ""),
        ("PO-20261220-M212", "INV-20261220-M212", "Saffron House", "Harborline Seafood", "cancelled", "void", 4, [("HLS-BRC-10", 1)], "", "Menu changed for private buyout dinner"),
    ]

    order_ids: dict[str, int] = {}
    invoice_ids: dict[str, int] = {}
    status_progression = {
        "pending": ["pending"],
        "confirmed": ["pending", "confirmed"],
        "preparing": ["pending", "confirmed", "preparing"],
        "shipped": ["pending", "confirmed", "preparing", "shipped"],
        "delivered": ["pending", "confirmed", "preparing", "shipped", "delivered"],
        "cancelled": ["pending", "cancelled"],
    }

    for po_num, inv_num, rest_name, sup_name, st, inv_st, days_ago, item_specs, track, cancel_rsn in orders_seed:
        created_at = _iso_days_ago(days_ago, 9)
        updated_at = _iso_days_ago(max(0, days_ago - 1), 11)
        subtotal = 0
        tax = 0
        built_lines = []
        for sku, qty in item_specs:
            p = prod_ids[sku]
            u_price, tier_applied = resolve_unit_price(p["base_cents"], p["tiers"], qty)
            line = compute_line_totals(u_price, qty, p["tax_bps"])
            subtotal += line["line_subtotal_cents"]
            tax += line["tax_cents"]
            built_lines.append((p, qty, u_price, tier_applied, line))

        meta = sup_meta[sup_name]
        delivery_fee = compute_delivery_fee(subtotal, meta["fee"], meta["free_thresh"])
        total = subtotal + tax + delivery_fee

        po_cur = conn.execute(
            """
            INSERT INTO purchase_orders (
                po_number, restaurant_id, supplier_id, status, currency,
                subtotal_cents, tax_cents, delivery_fee_cents, total_cents,
                requested_delivery_date, delivery_address, notes, tracking_note, cancel_reason,
                supplier_snapshot_name, restaurant_snapshot_name,
                delivered_at, cancelled_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'USD', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                po_num, rest_ids[rest_name], sup_ids[sup_name], st,
                subtotal, tax, delivery_fee, total,
                _date_plus(max(0, 2 - days_ago)),
                "Standard receiving dock delivery",
                "Handle chilled goods carefully.",
                track, cancel_rsn,
                sup_name, rest_name,
                updated_at if st == "delivered" else None,
                updated_at if st == "cancelled" else None,
                created_at, updated_at,
            ),
        )
        oid = require_lastrowid(po_cur.lastrowid)
        order_ids[po_num] = oid

        for p, qty, u_price, tier_applied, line in built_lines:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, product_id, sku_snapshot, name_snapshot, unit_snapshot,
                    qty, unit_price_cents, tier_min_qty_applied,
                    tax_rate_bps, tax_cents, line_subtotal_cents, line_total_cents
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    oid, p["id"], p["sku"], p["name"], p["unit"],
                    qty, u_price, tier_applied,
                    p["tax_bps"], line["tax_cents"], line["line_subtotal_cents"], line["line_total_cents"],
                ),
            )

        steps = status_progression[st]
        prev = None
        for idx, step_status in enumerate(steps):
            ev_time = _iso_days_ago(max(0, days_ago - idx), 9 + idx)
            actor_role = "restaurant" if step_status == "pending" or (step_status == "cancelled" and cancel_rsn) else "supplier"
            actor_uid = rest_user_ids[rest_name] if actor_role == "restaurant" else sup_user_ids[sup_name]
            note_txt = (
                cancel_rsn if step_status == "cancelled"
                else track if step_status in ("shipped", "delivered") and track
                else f"Order moved to {step_status}."
            )
            conn.execute(
                """
                INSERT INTO order_events (order_id, actor_user_id, actor_role, from_status, to_status, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (oid, actor_uid, actor_role, prev, step_status, note_txt, ev_time),
            )
            prev = step_status

        inv_cur = conn.execute(
            """
            INSERT INTO invoices (
                invoice_number, order_id, restaurant_id, supplier_id, status, currency,
                subtotal_cents, tax_cents, delivery_fee_cents, total_cents,
                payment_intent_id, payment_provider, due_date, paid_at, voided_at,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'USD', ?, ?, ?, ?, ?, 'sandbox', ?, ?, ?, ?, ?);
            """,
            (
                inv_num, oid, rest_ids[rest_name], sup_ids[sup_name], inv_st,
                subtotal, tax, delivery_fee, total,
                f"pi_seed_{oid:04d}" if inv_st == "paid" else None,
                _date_plus(14 - days_ago),
                updated_at if inv_st == "paid" else None,
                updated_at if inv_st == "void" else None,
                created_at, updated_at,
            ),
        )
        inv_id = require_lastrowid(inv_cur.lastrowid)
        invoice_ids[inv_num] = inv_id

        if inv_st == "paid":
            payload_obj = {
                "event_id": f"evt_seed_{inv_id:04d}",
                "event_type": "payment.succeeded",
                "data": {
                    "invoice_id": str(inv_id),
                    "payment_intent_id": f"pi_seed_{oid:04d}",
                    "amount_cents": total,
                },
            }
            conn.execute(
                """
                INSERT INTO webhook_events (
                    event_id, provider, event_type, signature_valid,
                    payload_json, invoice_id, processed_status, received_at
                ) VALUES (?, 'sandbox', 'payment.succeeded', 1, ?, ?, 'paid', ?);
                """,
                (payload_obj["event_id"], json.dumps(payload_obj), inv_id, updated_at),
            )

    # 5. Verified Reviews on delivered orders
    reviews_seed = [
        ("PO-20261204-A101", "Solstice Kitchen", "Valley Crest Farms", 5, 5, 5, 5, "Peak-season Brandywines arrived firm and intensely aromatic. Zero culling needed for our tasting menu.", "Thank you Maya! Harvested at 4 AM from the south block — glad they shined on the pass."),
        ("PO-20261207-B202", "Solstice Kitchen", "Harborline Seafood", 5, 5, 5, 4, "Halibut loins were spotless and ice-cold on arrival. Oysters had great liquor retention.", ""),
        ("PO-20261210-C303", "Olive & Oak Bistro", "Meadowbrook Dairy & Pantry", 5, 5, 4, 5, "Burrata is consistently silky and our wood-oven dough loved the 00 flour lot.", "Appreciate the partnership, Marco!"),
        ("PO-20261212-D404", "Olive & Oak Bistro", "Hearthstone Butcher & Bakery", 4, 5, 4, 4, "Exceptional dry-aged ribeye marbling. Delivery ran 15 min past window but driver called ahead.", ""),
        ("PO-20261216-F606", "Saffron House", "Apex Kitchen Supply & Roasters", 5, 5, 5, 5, "Clamshells hold hot curry sauces cleanly with zero leaks. Great bulk tier pricing.", ""),
    ]
    for po_num, rest_name, sup_name, rating, q_r, d_r, v_r, comment, reply in reviews_seed:
        conn.execute(
            """
            INSERT INTO reviews (
                order_id, restaurant_id, supplier_id,
                rating, quality_rating, delivery_rating, value_rating,
                comment, supplier_reply, supplier_replied_at, is_hidden, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?);
            """,
            (
                order_ids[po_num], rest_ids[rest_name], sup_ids[sup_name],
                rating, q_r, d_r, v_r, comment, reply,
                _iso_days_ago(6) if reply else None,
                _iso_days_ago(7), _iso_days_ago(6),
            ),
        )
        recompute_supplier_rating(conn, sup_ids[sup_name])

    # 6. RFQs (3 RFQs with competing quotes)
    rfq1_cur = conn.execute(
        """
        INSERT INTO rfqs (
            rfq_number, restaurant_id, target_supplier_id, title, description,
            needed_by_date, status, created_at, updated_at
        ) VALUES ('RFQ-20261220-001', ?, NULL, 'New Year Tasting Menu Citrus & Mushrooms',
                  'Seeking competitive quotes for wild fungi and specialty organic citrus for 320 covers.',
                  ?, 'quoted', ?, ?);
        """,
        (rest_ids["Solstice Kitchen"], _date_plus(7), _iso_days_ago(4), _iso_days_ago(2)),
    )
    rfq1_id = require_lastrowid(rfq1_cur.lastrowid)
    ri1_a = require_lastrowid(conn.execute(
        "INSERT INTO rfq_items (rfq_id, product_name, category_id, unit, qty, target_unit_price_cents, notes) VALUES (?, 'Golden Chanterelle Mushrooms', ?, 'case (5 lb)', 8, 8600, 'Brushed dry, minimal soil');",
        (rfq1_id, cat_ids["produce"]),
    ).lastrowid)
    ri1_b = require_lastrowid(conn.execute(
        "INSERT INTO rfq_items (rfq_id, product_name, category_id, unit, qty, target_unit_price_cents, notes) VALUES (?, 'Organic Meyer Lemons', ?, 'case (20 lb)', 6, 4000, 'Bright skin suitable for zesting');",
        (rfq1_id, cat_ids["produce"]),
    ).lastrowid)

    # Quote 1 from Valley Crest Farms
    q1_sub = 8 * 8400 + 6 * 3950
    q1_tax = (q1_sub * 825 + 5000) // 10000
    q1_id = require_lastrowid(conn.execute(
        """
        INSERT INTO rfq_quotes (rfq_id, supplier_id, status, currency, subtotal_cents, tax_cents, delivery_fee_cents, total_cents, lead_time_days, valid_until, message, created_at, updated_at)
        VALUES (?, ?, 'submitted', 'USD', ?, ?, 0, ?, 1, ?, 'Free chilled delivery included if awarded before Friday.', ?, ?);
        """,
        (rfq1_id, sup_ids["Valley Crest Farms"], q1_sub, q1_tax, q1_sub + q1_tax, _date_plus(5), _iso_days_ago(2), _iso_days_ago(2)),
    ).lastrowid)
    conn.execute("INSERT INTO rfq_quote_items (quote_id, rfq_item_id, product_id, unit_price_cents, qty, line_subtotal_cents, notes) VALUES (?, ?, ?, 8400, 8, ?, 'Mendocino lot');", (q1_id, ri1_a, prod_ids["VCF-MSH-05"]["id"], 8 * 8400))
    conn.execute("INSERT INTO rfq_quote_items (quote_id, rfq_item_id, product_id, unit_price_cents, qty, line_subtotal_cents, notes) VALUES (?, ?, ?, 3950, 6, ?, 'Fresh picked');", (q1_id, ri1_b, prod_ids["VCF-LEM-20"]["id"], 6 * 3950))

    # Quote 2 from Meadowbrook Dairy & Pantry (competing)
    q2_sub = 8 * 8750 + 6 * 3800
    q2_tax = (q2_sub * 825 + 5000) // 10000
    q2_id = require_lastrowid(conn.execute(
        """
        INSERT INTO rfq_quotes (rfq_id, supplier_id, status, currency, subtotal_cents, tax_cents, delivery_fee_cents, total_cents, lead_time_days, valid_until, message, created_at, updated_at)
        VALUES (?, ?, 'submitted', 'USD', ?, ?, 1600, ?, 2, ?, 'Can split delivery across two prep mornings at no extra charge.', ?, ?);
        """,
        (rfq1_id, sup_ids["Meadowbrook Dairy & Pantry"], q2_sub, q2_tax, q2_sub + q2_tax + 1600, _date_plus(6), _iso_days_ago(1), _iso_days_ago(1)),
    ).lastrowid)
    conn.execute("INSERT INTO rfq_quote_items (quote_id, rfq_item_id, product_id, unit_price_cents, qty, line_subtotal_cents, notes) VALUES (?, ?, NULL, 8750, 8, ?, 'Partner grower');", (q2_id, ri1_a, 8 * 8750))
    conn.execute("INSERT INTO rfq_quote_items (quote_id, rfq_item_id, product_id, unit_price_cents, qty, line_subtotal_cents, notes) VALUES (?, ?, NULL, 3800, 6, ?, 'Sonoma grove');", (q2_id, ri1_b, 6 * 3800))

    rfq2_id = require_lastrowid(conn.execute(
        """
        INSERT INTO rfqs (rfq_number, restaurant_id, target_supplier_id, title, description, needed_by_date, status, created_at, updated_at)
        VALUES ('RFQ-20261222-002', ?, ?, 'Weekend Raw Bar Oyster Allocation',
                'Looking to lock in 500 oysters weekly through January.', ?, 'open', ?, ?);
        """,
        (rest_ids["Mariposa Cantina"], sup_ids["Harborline Seafood"], _date_plus(4), _iso_days_ago(2), _iso_days_ago(2)),
    ).lastrowid)
    conn.execute(
        "INSERT INTO rfq_items (rfq_id, product_name, category_id, unit, qty, target_unit_price_cents, notes) VALUES (?, 'Hog Island or Kumamoto Oysters', ?, 'sack (100 ct)', 5, 11800, 'Morning tide harvest preferred');",
        (rfq2_id, cat_ids["seafood"]),
    )

    rfq3_id = require_lastrowid(conn.execute(
        """
        INSERT INTO rfqs (rfq_number, restaurant_id, target_supplier_id, title, description, needed_by_date, status, created_at, updated_at)
        VALUES ('RFQ-20261223-003', ?, NULL, 'Q1 Compostable Packaging Contract',
                'Quarterly bulk quote for takeout clamshells and unbleached parchment.', ?, 'open', ?, ?);
        """,
        (rest_ids["Olive & Oak Bistro"], _date_plus(14), _iso_days_ago(1), _iso_days_ago(1)),
    ).lastrowid)
    conn.execute(
        "INSERT INTO rfq_items (rfq_id, product_name, category_id, unit, qty, target_unit_price_cents, notes) VALUES (?, '9x9 Sugarcane Clamshell Boxes', ?, 'case (250 ct)', 20, 4400, 'Grease barrier required');",
        (rfq3_id, cat_ids["supplies"]),
    )
    conn.execute(
        "INSERT INTO rfq_items (rfq_id, product_name, category_id, unit, qty, target_unit_price_cents, notes) VALUES (?, 'Half-Sheet Unbleached Parchment', ?, 'case (1000 ct)', 8, 3700, '450F rated');",
        (rfq3_id, cat_ids["supplies"]),
    )

    # 7. Par Lists (3 prep templates)
    pl1 = require_lastrowid(conn.execute(
        "INSERT INTO par_lists (restaurant_id, name, description, frequency, created_at, updated_at) VALUES (?, 'Monday Brunch Prep', 'Core eggs, butter, brioche, and coffee restock before weekend service.', 'weekly', ?, ?);",
        (rest_ids["Solstice Kitchen"], _iso_days_ago(15), _iso_days_ago(1)),
    ).lastrowid)
    for sku, par_q, on_hand, note in [
        ("MDP-EGG-15", 4, 1, "Check expiration date"),
        ("MDP-BUT-10", 5, 2, "Pastry station needs 3"),
        ("HSB-BRI-36", 8, 2, "Keep frozen backup"),
        ("AKS-ESP-05", 6, 3, "Dial in bar grinder"),
    ]:
        conn.execute(
            "INSERT INTO par_list_items (par_list_id, product_id, par_qty, on_hand_qty, notes) VALUES (?, ?, ?, ?, ?);",
            (pl1, prod_ids[sku]["id"], par_q, on_hand, note),
        )

    pl2 = require_lastrowid(conn.execute(
        "INSERT INTO par_lists (restaurant_id, name, description, frequency, created_at, updated_at) VALUES (?, 'Dinner Line Greens & Garnish', 'Twice-weekly produce replenishment for garde manger.', 'twice_weekly', ?, ?);",
        (rest_ids["Solstice Kitchen"], _iso_days_ago(10), _iso_days_ago(2)),
    ).lastrowid)
    for sku, par_q, on_hand, note in [
        ("VCF-TOM-10", 6, 1, "Select ripe flats first"),
        ("VCF-ARU-03", 8, 2, "Store dry in perforated lexan"),
        ("VCF-HRB-01", 4, 1, "Wrap stems in damp towel"),
    ]:
        conn.execute(
            "INSERT INTO par_list_items (par_list_id, product_id, par_qty, on_hand_qty, notes) VALUES (?, ?, ?, ?, ?);",
            (pl2, prod_ids[sku]["id"], par_q, on_hand, note),
        )

    pl3 = require_lastrowid(conn.execute(
        "INSERT INTO par_lists (restaurant_id, name, description, frequency, created_at, updated_at) VALUES (?, 'Wood-Oven Dough & Cheese', 'Weekly flour, burrata, and San Marzano pull.', 'weekly', ?, ?);",
        (rest_ids["Olive & Oak Bistro"], _iso_days_ago(8), _iso_days_ago(1)),
    ).lastrowid)
    for sku, par_q, on_hand, note in [
        ("MDP-FLR-50", 10, 4, "Stack on dry pallet"),
        ("MDP-SAN-06", 8, 3, "Rotate FIFO"),
        ("MDP-BUR-12", 5, 1, "Use within 5 days"),
    ]:
        conn.execute(
            "INSERT INTO par_list_items (par_list_id, product_id, par_qty, on_hand_qty, notes) VALUES (?, ?, ?, ?, ?);",
            (pl3, prod_ids[sku]["id"], par_q, on_hand, note),
        )

    # 8. Message Threads (3 participant-scoped conversations)
    t1 = require_lastrowid(conn.execute(
        "INSERT INTO message_threads (subject, restaurant_id, supplier_id, order_id, last_message_at, created_at) VALUES ('Brioche bun delivery window tomorrow', ?, ?, ?, ?, ?);",
        (rest_ids["Solstice Kitchen"], sup_ids["Hearthstone Butcher & Bakery"], order_ids["PO-20261218-G707"], _iso_days_ago(0, 8), _iso_days_ago(1, 14)),
    ).lastrowid)
    conn.execute("INSERT INTO messages (thread_id, sender_user_id, sender_role, body, read_by_restaurant, read_by_supplier, created_at) VALUES (?, ?, 'restaurant', 'Hi Lucas, any chance the driver can aim before 7:45 AM? We have a lunch prep meeting right after.', 1, 1, ?);", (t1, rest_user_ids["Solstice Kitchen"], _iso_days_ago(1, 14)))
    conn.execute("INSERT INTO messages (thread_id, sender_user_id, sender_role, body, read_by_restaurant, read_by_supplier, created_at) VALUES (?, ?, 'supplier', 'Morning Maya! You are stop #2 on Van 1 — expect arrival between 7:15 and 7:30 AM.', 0, 1, ?);", (t1, sup_user_ids["Hearthstone Butcher & Bakery"], _iso_days_ago(0, 8)))

    t2 = require_lastrowid(conn.execute(
        "INSERT INTO message_threads (subject, restaurant_id, supplier_id, rfq_id, last_message_at, created_at) VALUES ('Chanterelle moisture check for RFQ-20261220-001', ?, ?, ?, ?, ?);",
        (rest_ids["Solstice Kitchen"], sup_ids["Valley Crest Farms"], rfq1_id, _iso_days_ago(1, 16), _iso_days_ago(2, 11)),
    ).lastrowid)
    conn.execute("INSERT INTO messages (thread_id, sender_user_id, sender_role, body, read_by_restaurant, read_by_supplier, created_at) VALUES (?, ?, 'restaurant', 'Are the Mendocino chanterelles coming in dry after this week’s coastal fog?', 1, 1, ?);", (t2, rest_user_ids["Solstice Kitchen"], _iso_days_ago(2, 11)))
    conn.execute("INSERT INTO messages (thread_id, sender_user_id, sender_role, body, read_by_restaurant, read_by_supplier, created_at) VALUES (?, ?, 'supplier', 'Yes — brushed and air-rested in ventilated wood trays, zero water wash.', 1, 1, ?);", (t2, sup_user_ids["Valley Crest Farms"], _iso_days_ago(1, 16)))

    t3 = require_lastrowid(conn.execute(
        "INSERT INTO message_threads (subject, restaurant_id, supplier_id, order_id, last_message_at, created_at) VALUES ('Tomato ripeness staging for Friday', ?, ?, ?, ?, ?);",
        (rest_ids["Olive & Oak Bistro"], sup_ids["Valley Crest Farms"], order_ids["PO-20261221-J909"], _iso_days_ago(1, 10), _iso_days_ago(1, 10)),
    ).lastrowid)
    conn.execute("INSERT INTO messages (thread_id, sender_user_id, sender_role, body, read_by_restaurant, read_by_supplier, created_at) VALUES (?, ?, 'restaurant', 'Could you split 3 flats ready-to-slice and 2 flats slightly firmer for Saturday?', 1, 0, ?);", (t3, rest_user_ids["Olive & Oak Bistro"], _iso_days_ago(1, 10)))

    # 9. Notifications
    notifs = [
        (rest_user_ids["Solstice Kitchen"], "rfq", "2 competing quotes on RFQ-20261220-001", "Compare Valley Crest Farms and Meadowbrook Dairy & Pantry before Friday.", f"/rfqs/{rfq1_id}", 0),
        (rest_user_ids["Solstice Kitchen"], "order", "PO-20261218-G707 is out for delivery", "Hearthstone Butcher & Bakery driver ETA 7:30 AM.", f"/orders/{order_ids['PO-20261218-G707']}", 0),
        (sup_user_ids["Valley Crest Farms"], "order", "New pending PO-20261223-L111", "Saffron House placed a produce order awaiting confirmation.", f"/orders/{order_ids['PO-20261223-L111']}", 0),
        (sup_user_ids["Valley Crest Farms"], "review", "New 5-star review on PO-20261204-A101", "Solstice Kitchen praised your Heirloom Brandywine Tomatoes.", f"/orders/{order_ids['PO-20261204-A101']}", 1),
        (admin_user_id, "account", "Supplier awaiting verification", "Pacific Roots Microgreens submitted an application for review.", "/admin", 0),
    ]
    for uid, cat, title, body, link, is_read in notifs:
        conn.execute(
            "INSERT INTO notifications (user_id, category, title, body, link_url, is_read, created_at) VALUES (?, ?, ?, ?, ?, ?, ?);",
            (uid, cat, title, body, link, is_read, _iso_days_ago(0, 8)),
        )

    return True

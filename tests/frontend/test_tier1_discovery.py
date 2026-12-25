"""Tier 1 E2E Tests: Public discovery, assets, marketplace filters, bulk pricing calculator, suppliers."""

from __future__ import annotations

import re

from playwright.sync_api import expect

from .conftest import screenshot_path


def test_landing_page_and_assets(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})
    page.goto(f"{server_url}/", wait_until="networkidle")

    # Hero content & CTAs
    expect(page.get_by_role("heading", name=re.compile("Farm-to-pass wholesale", re.I))).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("Explore Marketplace", re.I))).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("Sell Wholesale", re.I))).to_be_visible()

    # Hero illustration loaded cleanly
    hero_img = page.locator("img[src='/illustrations/hero-harvest.svg']")
    expect(hero_img).to_be_visible()
    assert hero_img.evaluate("el => el.complete && el.naturalWidth > 0"), "Hero SVG failed to load"

    # Categories strip (8 aisles)
    cat_links = page.locator("a[href^='/marketplace?category=']")
    assert cat_links.count() >= 8, f"Expected >= 8 category cards, found {cat_links.count()}"

    # Featured products & verified suppliers
    expect(page.get_by_role("heading", name=re.compile("Featured bulk-pricing staples", re.I))).to_be_visible()
    assert page.locator("article").count() >= 4, "Expected >= 4 featured product cards"

    expect(page.get_by_role("heading", name=re.compile("Verified supplier spotlight", re.I))).to_be_visible()
    supplier_spot = page.locator("a[href^='/suppliers/']").filter(has_text=re.compile("lead", re.I))
    assert supplier_spot.count() >= 3, f"Expected >= 3 verified supplier cards, found {supplier_spot.count()}"

    diag.check_images(page, "landing_desktop")
    page.screenshot(path=str(screenshot_path("landing_desktop.png")), full_page=True)
    diag.assert_clean()


def test_marketplace_search_filter_sort_pagination_and_empty_state(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})
    page.goto(f"{server_url}/marketplace", wait_until="networkidle")

    # Initial page 1 renders products and count meta
    expect(page.get_by_text(re.compile(r"Showing \d+ of \d+ wholesale products", re.I))).to_be_visible()
    assert page.locator("article").count() >= 12, "Expected 12 products on page 1"

    diag.check_images(page, "marketplace_desktop")
    page.screenshot(path=str(screenshot_path("marketplace_desktop.png")), full_page=True)

    # Pagination: click page 2 (or Next)
    next_btn = page.get_by_role("button", name=re.compile("Next", re.I))
    if next_btn.count() > 0 and next_btn.is_enabled():
        next_btn.click()
        page.wait_for_url(re.compile(r"page=2"))
        page.wait_for_load_state("networkidle")
        assert page.locator("article").count() >= 1

    # Reset back to page 1 via All aisles chip / URL
    page.goto(f"{server_url}/marketplace", wait_until="networkidle")

    # Category filter: Produce & Greens
    page.get_by_role("button", name="Produce & Greens", exact=True).click()
    page.wait_for_url(re.compile(r"category=produce"))
    page.wait_for_load_state("networkidle")
    expect(page.get_by_text("Heirloom Brandywine Tomatoes")).to_be_visible()

    # Sort: price_asc then price_desc (wait explicitly for backend response)
    sort_select = page.locator("#marketplace-sort")
    with page.expect_response(lambda r: "/api/products" in r.url and "sort=price_asc" in r.url and r.status == 200):
        sort_select.select_option("price_asc")
    page.wait_for_url(re.compile(r"sort=price_asc"))
    expect(page.locator("article").first).to_be_visible()
    first_asc_text = page.locator("article").first.inner_text()

    with page.expect_response(lambda r: "/api/products" in r.url and "sort=price_desc" in r.url and r.status == 200):
        sort_select.select_option("price_desc")
    page.wait_for_url(re.compile(r"sort=price_desc"))
    expect(page.locator("article").first).to_be_visible()
    # Wait for DOM text to reflect the updated sort order
    expect(page.locator("article").first).not_to_have_text(first_asc_text)
    first_desc_text = page.locator("article").first.inner_text()
    assert first_asc_text != first_desc_text, "Sorting price_asc vs price_desc did not change product order"

    # Search for heirloom
    search_box = page.get_by_label("Search products")
    search_box.fill("heirloom")
    page.get_by_role("button", name="Search", exact=True).click()
    page.wait_for_url(re.compile(r"q=heirloom"))
    page.wait_for_load_state("networkidle")
    expect(page.get_by_text("Heirloom Brandywine Tomatoes")).to_be_visible()

    # Empty search state + clear filters
    search_box.fill("zzzxxyy_no_such_sku_999")
    page.get_by_role("button", name="Search", exact=True).click()
    page.wait_for_url(re.compile(r"zzzxxyy_no_such_sku_999"))
    page.wait_for_load_state("networkidle")
    expect(page.get_by_text("No matching wholesale items")).to_be_visible()

    page.get_by_role("button", name="Reset filters", exact=True).click()
    expect(page.get_by_text(re.compile(r"Showing \d+ of \d+ wholesale products", re.I))).to_be_visible()
    expect(page.locator("article")).to_have_count(12)

    diag.check_images(page, "marketplace_after_reset")
    diag.assert_clean()


def test_product_detail_bulk_tier_price_calculator(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})
    page.goto(f"{server_url}/marketplace?q=Heirloom+Brandywine", wait_until="networkidle")
    page.locator("article a", has_text="Heirloom Brandywine Tomatoes").first.click()
    page.wait_for_url(re.compile(r"/products/\d+"))
    page.wait_for_load_state("networkidle")

    expect(page.get_by_role("heading", name="Heirloom Brandywine Tomatoes")).to_be_visible()
    # Initial base price: $38.00
    expect(page.get_by_text("$38.00").first).to_be_visible()

    # Click tier table row 5–9 case ($34.50) to jump quantity
    tier_5_row = page.locator("tbody tr", has_text="5–9").first
    expect(tier_5_row).to_be_visible()
    tier_5_row.click()

    assert page.locator("#product-qty").input_value() == "5"
    expect(page.get_by_text("$34.50").first).to_be_visible()
    expect(page.get_by_text(re.compile(r"Saving\s+\$17\.50", re.I))).to_be_visible()
    expect(page.get_by_text("$172.50")).to_be_visible()

    # Increase qty using stepper button up to 10 (tier $31.50)
    inc_btn = page.get_by_role("button", name="Increase quantity")
    for _ in range(5):
        inc_btn.click()

    assert page.locator("#product-qty").input_value() == "10"
    expect(page.get_by_text("$31.50").first).to_be_visible()
    expect(page.get_by_text("$315.00")).to_be_visible()
    expect(page.get_by_text(re.compile(r"Saving\s+\$65\.00", re.I))).to_be_visible()

    # Step down below tier back to 9 -> $34.50
    page.get_by_role("button", name="Decrease quantity").click()
    assert page.locator("#product-qty").input_value() == "9"
    expect(page.get_by_text("$34.50").first).to_be_visible()

    diag.check_images(page, "product_detail")
    diag.assert_clean()


def test_suppliers_directory_and_storefront_detail(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})
    page.goto(f"{server_url}/suppliers", wait_until="networkidle")

    expect(page.get_by_role("heading", name=re.compile("Independent farms", re.I))).to_be_visible()
    expect(page.get_by_text("Valley Crest Farms")).to_be_visible()
    expect(page.get_by_text("Harborline Seafood")).to_be_visible()

    # Open Valley Crest Farms storefront
    page.locator("a", has_text="Valley Crest Farms").first.click()
    page.wait_for_url(re.compile(r"/suppliers/\d+"))
    page.wait_for_load_state("networkidle")

    expect(page.get_by_role("heading", name="Valley Crest Farms")).to_be_visible()
    expect(page.get_by_text("Delivery Terms")).to_be_visible()
    expect(page.get_by_text("$85.00")).to_be_visible()  # Min order
    expect(page.get_by_text("Organic Produce", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Wholesale Catalog")).to_be_visible()
    assert page.locator("article").count() >= 5

    expect(page.get_by_role("heading", name=re.compile(r"Verified Kitchen Reviews", re.I))).to_be_visible()
    expect(page.get_by_text("Solstice Kitchen")).to_be_visible()

    diag.check_images(page, "supplier_storefront")
    diag.assert_clean()

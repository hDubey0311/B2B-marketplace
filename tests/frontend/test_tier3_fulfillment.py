"""Tier 3 E2E Tests: Supplier dashboard, catalog CRUD persistence, fulfillment lifecycle, reorder, verified review & reply."""

from __future__ import annotations

import re
import time

from playwright.sync_api import expect

from .conftest import login_via_ui, screenshot_path


def test_supplier_dashboard_and_catalog_crud(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})
    login_via_ui(page, server_url, "sales@valleycrest.local", "ValleyCrest!2026")

    # Dashboard KPIs & SVG chart
    page.goto(f"{server_url}/supplier/dashboard", wait_until="networkidle")
    expect(page.get_by_text("Wholesale Revenue")).to_be_visible()
    expect(page.get_by_text("Active POs")).to_be_visible()
    expect(page.get_by_text("Low Stock Alerts")).to_be_visible()
    expect(page.get_by_text("Kitchen Rating")).to_be_visible()

    chart_svg = page.locator("svg[role='img'][aria-label='Revenue bar chart']")
    expect(chart_svg).to_be_visible()
    assert chart_svg.locator("rect").count() >= 1, "Expected >= 1 SVG bar rect in Supplier Revenue Chart"

    diag.check_images(page, "supplier_dashboard")
    page.screenshot(path=str(screenshot_path("supplier_dashboard_desktop.png")), full_page=True)

    # Supplier Catalog CRUD
    page.goto(f"{server_url}/supplier/catalog", wait_until="networkidle")
    unique_suffix = str(int(time.time()))[-5:]
    sku = f"VCF-E2E-{unique_suffix}"
    prod_name = f"E2E Spring Snap Peas {unique_suffix}"

    page.get_by_role("button", name=re.compile("New Product", re.I)).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()

    # Fill fields in modal
    dialog.locator("label", has_text="Product Name *").locator("..").locator("input").fill(prod_name)
    dialog.locator("label", has_text="SKU *").locator("..").locator("input").fill(sku)
    dialog.locator("label", has_text="Base Price ($) *").locator("..").locator("input").fill("42.00")
    dialog.locator("label", has_text="Stock Qty *").locator("..").locator("input").fill("25")
    # Default tier row already has min_qty=5, price=44.00 -> adjust below base price
    tier_inputs = dialog.locator("input[type='number']")
    # Find the tier price input (next to "Unit price ($)")
    tier_price_input = dialog.get_by_text("→ Unit price ($)").locator("xpath=following-sibling::input[1]")
    tier_price_input.fill("38.00")

    dialog.get_by_role("button", name="Publish Product", exact=True).click()
    expect(dialog).to_be_hidden()

    # Reload and verify product persisted with 1 tier
    page.reload(wait_until="networkidle")
    row = page.locator("tbody tr", has_text=prod_name)
    expect(row).to_be_visible()
    expect(row).to_contain_text(sku)
    expect(row).to_contain_text("1 tier(s)")
    expect(row).to_contain_text("25")

    # Edit stock (+10 -> 35), reload and verify
    row.get_by_role("button", name="+10", exact=True).click()
    expect(row).to_contain_text("35")
    page.reload(wait_until="networkidle")
    row = page.locator("tbody tr", has_text=prod_name)
    expect(row).to_contain_text("35")

    # Pause listing, reload and verify
    row.get_by_role("button", name="Active", exact=True).click()
    expect(row.get_by_role("button", name="Paused", exact=True)).to_be_visible()
    page.reload(wait_until="networkidle")
    row = page.locator("tbody tr", has_text=prod_name)
    expect(row.get_by_role("button", name="Paused", exact=True)).to_be_visible()

    # Re-activate listing, reload and verify
    row.get_by_role("button", name="Paused", exact=True).click()
    expect(row.get_by_role("button", name="Active", exact=True)).to_be_visible()
    page.reload(wait_until="networkidle")
    expect(page.locator("tbody tr", has_text=prod_name).get_by_role("button", name="Active", exact=True)).to_be_visible()

    diag.assert_clean()


def test_fulfillment_lifecycle_reorder_and_verified_review_reply(new_session, server_url: str) -> None:
    # Step 1: Restaurant creates a fresh Valley Crest PO (>= $85) so this test is isolated
    _rctx, rpage, rdiag = new_session({"width": 1440, "height": 900})
    login_via_ui(rpage, server_url, "chef@solsticekitchen.local", "SolsticeChef!2026")

    rpage.goto(f"{server_url}/cart", wait_until="networkidle")
    clear_btn = rpage.get_by_role("button", name=re.compile("Clear cart", re.I))
    if clear_btn.count() > 0 and clear_btn.is_visible():
        clear_btn.click()
        expect(rpage.get_by_text("Your pantry cart is empty")).to_be_visible()

    # Add Chanterelle Mushrooms ($95.00, meets $85 min order)
    rpage.goto(f"{server_url}/marketplace?q=VCF-MSH-05", wait_until="networkidle")
    rpage.locator("article").first.get_by_role("button", name=re.compile("Add", re.I)).click()
    expect(rpage.get_by_text("Added to cart")).to_be_visible()

    rpage.goto(f"{server_url}/cart", wait_until="networkidle")
    rpage.get_by_role("button", name=re.compile(r"Place 1 Purchase Order", re.I)).click()
    expect(rpage.get_by_role("heading", name=re.compile(r"Split cleanly into 1 supplier PO", re.I))).to_be_visible()
    po_link = rpage.locator("a[href^='/orders/']").filter(has_text=re.compile(r"PO-")).first
    po_href = po_link.get_attribute("href")
    assert po_href is not None
    po_number = po_link.locator("p").first.inner_text().strip()

    # Step 2: Supplier transitions PO: pending -> confirmed -> preparing -> shipped (with note) -> delivered
    _sctx, spage, sdiag = new_session({"width": 1440, "height": 900})
    login_via_ui(spage, server_url, "sales@valleycrest.local", "ValleyCrest!2026")

    spage.goto(f"{server_url}/supplier/orders", wait_until="networkidle")
    po_row = spage.locator("tbody tr", has_text=po_number)
    expect(po_row).to_be_visible()

    po_row.get_by_role("button", name="Confirm", exact=True).click()
    expect(po_row.get_by_role("button", name="Start Preparing", exact=True)).to_be_visible()

    po_row.get_by_role("button", name="Start Preparing", exact=True).click()
    expect(po_row.get_by_role("button", name=re.compile("Mark Shipped", re.I))).to_be_visible()

    tracking_text = f"Reefer van #7 dispatched for {po_number}"
    po_row.get_by_role("button", name=re.compile("Mark Shipped", re.I)).click()
    ship_dialog = spage.get_by_role("dialog")
    expect(ship_dialog).to_be_visible()
    ship_dialog.locator("#queue-track").fill(tracking_text)
    ship_dialog.get_by_role("button", name="Confirm Shipped", exact=True).click()
    expect(ship_dialog).to_be_hidden()
    expect(po_row.get_by_role("button", name="Mark Delivered", exact=True)).to_be_visible()

    po_row.get_by_role("button", name="Mark Delivered", exact=True).click()
    expect(po_row.locator("td").nth(2)).to_have_text(re.compile(r"^delivered$", re.I))

    # Step 3: Back as restaurant: 1-Click Reorder + Leave Verified Review
    rpage.goto(f"{server_url}{po_href}", wait_until="networkidle")
    expect(rpage.get_by_role("definition").filter(has_text=tracking_text)).to_be_visible()
    expect(rpage.get_by_role("list").get_by_text(tracking_text)).to_be_visible()

    rpage.get_by_role("button", name=re.compile("1-Click Reorder", re.I)).click()
    rpage.wait_for_url(re.compile(r"/cart"))
    rpage.wait_for_load_state("networkidle")
    expect(rpage.get_by_text("Chanterelle Mushrooms").first).to_be_visible()

    # Return to delivered PO and submit verified review
    rpage.goto(f"{server_url}{po_href}", wait_until="networkidle")
    rpage.get_by_role("button", name=re.compile("Leave Verified Review", re.I)).click()
    rev_dialog = rpage.get_by_role("dialog")
    expect(rev_dialog).to_be_visible()
    unique_comment = f"Crisp chanterelles arrived right on schedule for {po_number}!"
    rev_dialog.locator("#rev-comment").fill(unique_comment)
    rev_dialog.get_by_role("button", name="Publish Review", exact=True).click()
    expect(rev_dialog).to_be_hidden()
    expect(rpage.get_by_text(unique_comment)).to_be_visible()

    # Step 4: Back as supplier: post official reply on /supplier/reviews
    spage.goto(f"{server_url}/supplier/reviews", wait_until="networkidle")
    rev_card = spage.locator("article", has_text=unique_comment)
    expect(rev_card).to_be_visible()
    reply_text = f"Thank you Solstice team — glad {po_number} hit your prep window!"
    rev_card.get_by_label("Reply to review").fill(reply_text)
    rev_card.get_by_role("button", name="Post Reply", exact=True).click()
    expect(rev_card.get_by_text(reply_text)).to_be_visible()

    spage.reload(wait_until="networkidle")
    expect(spage.locator("article", has_text=unique_comment).get_by_text(reply_text)).to_be_visible()

    rdiag.assert_clean()
    sdiag.assert_clean()

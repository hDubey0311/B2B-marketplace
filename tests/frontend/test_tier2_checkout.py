"""Tier 2 E2E Tests: Auth redirect, demo chips privacy, multi-supplier cart, MOQ guard, split PO, sandbox payment."""

from __future__ import annotations

import re

from playwright.sync_api import expect

from .conftest import SEEDED_PASSWORDS, login_via_ui, screenshot_path


def test_unauthenticated_cart_redirects_and_login_chips_hide_passwords(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})

    # Protected route redirects unauthenticated visitor to /login
    page.goto(f"{server_url}/cart", wait_until="networkidle")
    page.wait_for_url(re.compile(r"/login\?next=%2Fcart"), timeout=10000)

    # Demo account chips load from /api/auth/demo-accounts
    expect(page.get_by_text("chef@solsticekitchen.local")).to_be_visible()
    expect(page.get_by_text("sales@valleycrest.local")).to_be_visible()
    expect(page.get_by_text("admin@pantrybridge.local")).to_be_visible()

    # Zero plaintext passwords visible anywhere in DOM text
    body_text = page.locator("body").inner_text()
    for pw in SEEDED_PASSWORDS:
        assert pw not in body_text, f"CRITICAL: Password leaked in /login DOM text: {pw}"

    # Clicking a chip fills only email (never password)
    page.locator("button", has_text="chef@solsticekitchen.local").first.click()
    assert page.locator("#login-email").input_value() == "chef@solsticekitchen.local"
    assert page.locator("#login-password").input_value() == ""

    diag.assert_clean()


def test_multi_supplier_cart_moq_warning_split_po_and_sandbox_payment(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})

    # Log in as restaurant buyer via chip + password
    login_via_ui(page, server_url, "chef@solsticekitchen.local", "SolsticeChef!2026", use_chip=True)

    # Clear cart via UI first if anything left over
    page.goto(f"{server_url}/cart", wait_until="networkidle")
    clear_btn = page.get_by_role("button", name=re.compile("Clear cart", re.I))
    if clear_btn.count() > 0 and clear_btn.is_visible():
        clear_btn.click()
        expect(page.get_by_text("Your pantry cart is empty")).to_be_visible()

    # Add 1 case of Heirloom Brandywine Tomatoes ($38.00) from Valley Crest Farms (min order $85.00!)
    page.goto(f"{server_url}/marketplace?q=VCF-TOM-10", wait_until="networkidle")
    page.locator("article").first.get_by_role("button", name=re.compile("Add", re.I)).click()
    expect(page.get_by_text("Added to cart")).to_be_visible()

    # Add 1 case of Pacific Halibut Fillet ($185.00) from Harborline Seafood
    page.goto(f"{server_url}/marketplace?q=HLS-HAL-10", wait_until="networkidle")
    page.locator("article").first.get_by_role("button", name=re.compile("Add", re.I)).click()
    expect(page.get_by_text(re.compile(r"Pacific Halibut", re.I)).first).to_be_visible()

    # Open Smart Cart
    page.goto(f"{server_url}/cart", wait_until="networkidle")

    # Verify 2 distinct supplier group cards
    supplier_sections = page.locator("section.editorial-card")
    assert supplier_sections.count() == 2, f"Expected 2 supplier groups, found {supplier_sections.count()}"
    expect(page.get_by_text("Valley Crest Farms").first).to_be_visible()
    expect(page.get_by_text("Harborline Seafood").first).to_be_visible()

    # Verify MOQ warning shown for Valley Crest ($38 < $85) and checkout button disabled
    expect(page.get_by_text(re.compile(r"Add \$47\.00 to meet MOQ", re.I))).to_be_visible()
    expect(page.get_by_text(re.compile(r"Resolve all MOQ or stock warnings", re.I))).to_be_visible()
    place_btn = page.get_by_role("button", name=re.compile(r"Place 2 Purchase Orders", re.I))
    expect(place_btn).to_be_disabled()

    # Screenshot cart while showing grouped cards & MOQ bar
    page.screenshot(path=str(screenshot_path("cart_desktop.png")), full_page=True)

    # Increase Heirloom Brandywine Tomatoes qty from 1 -> 3 ($114.00 >= $85.00)
    inc_tom = page.get_by_role("button", name=re.compile(r"Increase quantity of Heirloom Brandywine Tomatoes"))
    inc_tom.click()
    expect(page.get_by_text(re.compile(r"Add \$9\.00 to meet MOQ", re.I))).to_be_visible()
    inc_tom.click()
    expect(page.get_by_text("Minimum order met").first).to_be_visible()
    expect(page.get_by_text(re.compile(r"Resolve all MOQ or stock warnings", re.I))).to_have_count(0)
    expect(place_btn).to_be_enabled()

    # Place split POs
    place_btn.click()
    expect(page.get_by_role("heading", name=re.compile(r"Split cleanly into 2 supplier POs", re.I))).to_be_visible()

    po_cards = page.locator("a[href^='/orders/']").filter(has_text=re.compile(r"PO-"))
    assert po_cards.count() == 2, f"Expected 2 split PO cards on confirmation, found {po_cards.count()}"

    # Capture confirmation card texts — records real contract bug if backend returns supplier_name
    # while CartPage.tsx reads po.supplier_snapshot_name (rendering blank supplier titles).
    confirmation_text = " | ".join(po_cards.all_inner_texts())
    missing_suppliers = [
        name for name in ("Valley Crest Farms", "Harborline Seafood") if name not in confirmation_text
    ]

    # Open the first split PO detail & pay invoice via sandbox HMAC webhook
    po_cards.first.click()
    page.wait_for_url(re.compile(r"/orders/\d+"))
    page.wait_for_load_state("networkidle")

    # Wait for OrderDetailPage to mount before checking Linked Invoice panel
    expect(page.get_by_role("heading", name="Immutable Line Items")).to_be_visible()
    po_number = page.get_by_role("heading", level=1).inner_text().strip()
    order_detail_has_invoice_panel = page.get_by_text("Linked Invoice").count() > 0

    # Verify the actual sandbox HMAC webhook payment flow via /invoices
    page.goto(f"{server_url}/invoices", wait_until="networkidle")
    inv_row = page.locator("tbody tr", has_text=po_number)
    expect(inv_row).to_be_visible()
    expect(inv_row).to_contain_text(re.compile(r"unpaid", re.I))
    inv_row.get_by_role("button", name=re.compile(r"Pay Now", re.I)).click()
    expect(page.get_by_text(re.compile(r"Invoice settled \(Sandbox\)", re.I))).to_be_visible()
    expect(inv_row).to_contain_text(re.compile(r"paid", re.I))

    diag.check_images(page, "invoices_paid")
    diag.assert_clean()

    bugs: list[str] = []
    if missing_suppliers:
        bugs.append(
            f"CartPage checkout confirmation omitted supplier name(s) {missing_suppliers}; "
            f"card text={confirmation_text!r} (frontend reads po.supplier_snapshot_name, backend returns supplier_name)."
        )
    if not order_detail_has_invoice_panel:
        bugs.append(
            f"OrderDetailPage (/orders/:id) did not render Linked Invoice / Pay Invoice (Sandbox) panel for {po_number} "
            "(frontend reads order.invoice, backend fetch_order_detail returns flat invoice_* keys)."
        )
    assert not bugs, "Real UI/API contract bug(s) reproduced:\n- " + "\n- ".join(bugs)

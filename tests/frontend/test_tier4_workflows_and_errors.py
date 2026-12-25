"""Tier 4 E2E Tests: RFQ -> Quote -> Accept PO, Par Lists, Messaging, Admin console, Sandbox Outbox & Webhooks, 403/404."""

from __future__ import annotations

import re
import time

from playwright.sync_api import expect

from .conftest import login_via_ui, screenshot_path


def test_rfq_quote_accept_creates_po(new_session, server_url: str) -> None:
    suffix = str(int(time.time()))[-5:]
    rfq_title = f"E2E Weekend Microgreens RFQ {suffix}"

    _rctx, rpage, rdiag = new_session({"width": 1440, "height": 900})
    login_via_ui(rpage, server_url, "chef@solsticekitchen.local", "SolsticeChef!2026")

    rpage.goto(f"{server_url}/rfqs", wait_until="networkidle")
    rpage.get_by_role("button", name=re.compile("New RFQ", re.I)).click()
    dialog = rpage.get_by_role("dialog")
    expect(dialog).to_be_visible()

    dialog.locator("#rfq-title").fill(rfq_title)
    dialog.locator("#rfq-supplier").select_option(label="Valley Crest Farms")
    dialog.locator("#rfq-desc").fill("Looking for freshly harvested specialty greens for Saturday service.")
    dialog.get_by_placeholder("Item name").fill("Wild Sorrel Flats")
    dialog.get_by_placeholder("Target $").fill("30.00")
    dialog.get_by_role("button", name="Publish RFQ", exact=True).click()

    rpage.wait_for_url(re.compile(r"/rfqs/\d+"))
    rpage.wait_for_load_state("networkidle")
    rfq_url = rpage.url
    expect(rpage.get_by_role("heading", name=rfq_title)).to_be_visible()

    # Supplier quotes the RFQ
    _sctx, spage, sdiag = new_session({"width": 1440, "height": 900})
    login_via_ui(spage, server_url, "sales@valleycrest.local", "ValleyCrest!2026")
    spage.goto(f"{server_url}/supplier/rfqs", wait_until="networkidle")

    rfq_card = spage.locator("article", has_text=rfq_title)
    expect(rfq_card).to_be_visible()
    rfq_card.get_by_role("button", name=re.compile("Submit Quote", re.I)).click()

    qdialog = spage.get_by_role("dialog")
    expect(qdialog).to_be_visible()
    qdialog.locator("input[placeholder='0.00']").first.fill("28.50")
    qdialog.locator("textarea").fill("Harvested Friday PM, iced delivery Saturday 6 AM.")
    qdialog.get_by_role("button", name="Send Quote", exact=True).click()
    expect(qdialog).to_be_hidden()

    # Restaurant compares & accepts quote -> creates PO
    rpage.goto(rfq_url, wait_until="networkidle")
    expect(rpage.get_by_text("Valley Crest Farms").first).to_be_visible()
    expect(rpage.get_by_text("$28.50").first).to_be_visible()
    rpage.get_by_role("button", name=re.compile("Accept Quote", re.I)).click()
    rpage.wait_for_url(re.compile(r"/orders/\d+"), timeout=12000)
    expect(rpage.get_by_role("heading", name="Immutable Line Items")).to_be_visible()
    expect(rpage.get_by_text("Wild Sorrel Flats")).to_be_visible()

    rdiag.assert_clean()
    sdiag.assert_clean()


def test_par_lists_on_hand_delta_and_load_to_cart(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})
    login_via_ui(page, server_url, "chef@solsticekitchen.local", "SolsticeChef!2026")

    page.goto(f"{server_url}/par-lists", wait_until="networkidle")
    expect(page.get_by_role("heading", name=re.compile("Par Lists", re.I))).to_be_visible()
    first_section = page.locator("section.editorial-card").first
    expect(first_section).to_be_visible()

    # Ensure at least one on-hand count produces a positive delta
    on_hand_input = first_section.locator("input[type='number']").first
    on_hand_input.fill("0")
    load_btn = first_section.get_by_role("button", name=re.compile(r"Load \d+ units to Cart", re.I))
    expect(load_btn).to_be_enabled()
    load_btn.click()

    page.wait_for_url(re.compile(r"/cart"))
    page.wait_for_load_state("networkidle")
    expect(page.locator("section.editorial-card").first).to_be_visible()

    diag.assert_clean()


def test_messaging_thread_reply_and_unread_badge(new_session, server_url: str) -> None:
    suffix = str(int(time.time()))[-5:]
    subject = f"E2E Dock Window Check {suffix}"
    first_msg = f"Can we shift Friday drop to 6:30 AM? ({suffix})"
    reply_msg = f"Confirmed, driver will arrive at 6:30 AM! ({suffix})"

    _rctx, rpage, rdiag = new_session({"width": 1440, "height": 900})
    login_via_ui(rpage, server_url, "chef@solsticekitchen.local", "SolsticeChef!2026")

    rpage.goto(f"{server_url}/messages", wait_until="networkidle")
    rpage.get_by_role("button", name=re.compile("New Thread", re.I)).click()
    dialog = rpage.get_by_role("dialog")
    expect(dialog).to_be_visible()
    dialog.locator("#new-msg-sup").select_option(label="Valley Crest Farms")
    dialog.locator("#new-msg-subj").fill(subject)
    dialog.locator("#new-msg-body").fill(first_msg)
    dialog.get_by_role("button", name="Start Thread", exact=True).click()
    expect(dialog).to_be_hidden()
    expect(rpage.get_by_text(first_msg).first).to_be_visible()

    # Supplier logs in, checks unread indicator, replies
    _sctx, spage, sdiag = new_session({"width": 1440, "height": 900})
    login_via_ui(spage, server_url, "sales@valleycrest.local", "ValleyCrest!2026")
    spage.goto(f"{server_url}/supplier/messages", wait_until="networkidle")
    thread_btn = spage.locator("aside button", has_text=subject)
    expect(thread_btn).to_be_visible()
    expect(thread_btn).to_contain_text(re.compile(r"unread", re.I))

    thread_btn.click()
    expect(spage.get_by_text(first_msg).first).to_be_visible()
    spage.get_by_label("Reply message").fill(reply_msg)
    spage.get_by_role("button", name="Send", exact=True).click()
    expect(spage.get_by_text(reply_msg).first).to_be_visible()

    # Reading cleared unread badge on that thread
    spage.wait_for_timeout(300)
    expect(spage.locator("aside button", has_text=subject)).not_to_contain_text(re.compile(r"\d+ unread", re.I))

    # Restaurant reloads messages and sees supplier reply
    rpage.goto(f"{server_url}/messages", wait_until="networkidle")
    rpage.locator("aside button", has_text=subject).click()
    expect(rpage.get_by_text(reply_msg).first).to_be_visible()

    rdiag.assert_clean()
    sdiag.assert_clean()


def test_admin_analytics_org_verification_and_sandbox_logs(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})
    login_via_ui(page, server_url, "admin@pantrybridge.local", "PantryAdmin!2026")

    # /admin/analytics
    page.goto(f"{server_url}/admin/analytics", wait_until="networkidle")
    expect(page.get_by_text("Gross Merch Volume")).to_be_visible()
    expect(page.get_by_text("Average Order Value")).to_be_visible()
    expect(page.get_by_text("Category Mix")).to_be_visible()
    chart_svg = page.locator("svg[role='img'][aria-label='Revenue bar chart']")
    expect(chart_svg).to_be_visible()
    assert chart_svg.locator("rect").count() >= 1, "Expected >= 1 bar in Admin GMV chart"

    diag.check_images(page, "admin_analytics")
    page.screenshot(path=str(screenshot_path("admin_analytics_desktop.png")), full_page=True)

    # /admin/organizations — approve pending supplier Pacific Roots
    page.goto(f"{server_url}/admin/organizations", wait_until="networkidle")
    pr_row = page.locator("tbody tr", has_text="Pacific Roots")
    expect(pr_row).to_be_visible()
    expect(pr_row).to_contain_text(re.compile(r"pending", re.I))
    pr_row.get_by_role("button", name="Verify", exact=True).click()
    expect(pr_row).to_contain_text(re.compile(r"verified", re.I))
    page.reload(wait_until="networkidle")
    expect(page.locator("tbody tr", has_text="Pacific Roots")).to_contain_text(re.compile(r"verified", re.I))

    # /admin/sandbox — outbox emails + HMAC webhooks
    page.goto(f"{server_url}/admin/sandbox", wait_until="networkidle")
    expect(page.get_by_role("button", name=re.compile(r"Outbox \(\d+\)"))).to_be_visible()
    outbox_rows = page.locator("tbody tr")
    assert outbox_rows.count() >= 1, "Expected captured emails in sandbox outbox"

    # Inspect email inside strictly sandboxed iframe and test Esc-to-close
    outbox_rows.first.get_by_role("button", name="Inspect", exact=True).click()
    modal = page.get_by_role("dialog")
    expect(modal).to_be_visible()
    iframe = modal.locator("iframe[sandbox='']")
    if iframe.count() > 0:
        expect(iframe).to_be_visible()
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()

    # Switch to Webhooks tab & verify HMAC Valid badge
    page.get_by_role("button", name=re.compile(r"Webhooks \(\d+\)")).click()
    assert page.locator("tbody tr").count() >= 1, "Expected HMAC webhook events in sandbox log"
    expect(page.get_by_text("HMAC Valid").first).to_be_visible()

    diag.assert_clean()


def test_negative_rbac_403_and_404_pages(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})

    # Unauthenticated 404 route renders friendly Not Found page
    page.goto(f"{server_url}/nonexistent-route-xyz", wait_until="networkidle")
    expect(page.get_by_text("404 Not Found")).to_be_visible()
    expect(page.get_by_role("heading", name="Off the menu")).to_be_visible()

    # Authenticated restaurant visiting /admin/analytics gets 403 UI (never blank/crash)
    login_via_ui(page, server_url, "chef@solsticekitchen.local", "SolsticeChef!2026")
    page.goto(f"{server_url}/admin/analytics", wait_until="networkidle")
    expect(page.get_by_text("403 Forbidden")).to_be_visible()
    expect(page.get_by_role("heading", name="Access restricted")).to_be_visible()

    diag.assert_clean()

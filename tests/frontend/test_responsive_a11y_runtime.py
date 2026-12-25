"""Responsive overflow sweep, accessibility basics, modal Escape-to-close, and mobile screenshots."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from .conftest import login_via_ui, screenshot_path

VIEWPORTS = [
    ("desktop", {"width": 1440, "height": 900}),
    ("tablet", {"width": 1024, "height": 768}),
    ("mobile", {"width": 390, "height": 844}),
]


def _assert_no_horizontal_overflow(page: Page, label: str) -> None:
    metrics = page.evaluate(
        """() => ({
            scrollWidth: document.documentElement.scrollWidth,
            innerWidth: window.innerWidth,
        })"""
    )
    assert metrics["scrollWidth"] <= metrics["innerWidth"] + 1, (
        f"Horizontal overflow on {label}: scrollWidth={metrics['scrollWidth']} > innerWidth={metrics['innerWidth']}"
    )


def _assert_header_buttons_named(page: Page, label: str) -> None:
    unnamed = page.evaluate(
        """() => {
            const buttons = Array.from(document.querySelectorAll('header button, header a'));
            return buttons
                .filter(el => {
                    const style = window.getComputedStyle(el);
                    if (style.display === 'none' || style.visibility === 'hidden') return false;
                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 || rect.height === 0) return false;
                    const aria = (el.getAttribute('aria-label') || '').trim();
                    const text = (el.textContent || '').trim();
                    const title = (el.getAttribute('title') || '').trim();
                    return !aria && !text && !title;
                })
                .map(el => el.outerHTML.slice(0, 120));
        }"""
    )
    assert not unnamed, f"Unnamed header buttons/links on {label}: {unnamed}"


@pytest.mark.parametrize("vp_name,viewport", VIEWPORTS)
def test_public_responsive_overflow_sweep(new_session, server_url: str, vp_name: str, viewport: dict[str, int]) -> None:
    _ctx, page, diag = new_session(viewport)

    page.goto(f"{server_url}/", wait_until="networkidle")
    _assert_no_horizontal_overflow(page, f"/ ({vp_name})")
    _assert_header_buttons_named(page, f"/ ({vp_name})")
    diag.check_images(page, f"/ ({vp_name})")
    if vp_name == "mobile":
        page.screenshot(path=str(screenshot_path("landing_mobile.png")), full_page=True)

    page.goto(f"{server_url}/marketplace", wait_until="networkidle")
    _assert_no_horizontal_overflow(page, f"/marketplace ({vp_name})")
    _assert_header_buttons_named(page, f"/marketplace ({vp_name})")
    diag.check_images(page, f"/marketplace ({vp_name})")
    if vp_name == "mobile":
        page.screenshot(path=str(screenshot_path("marketplace_mobile.png")), full_page=True)

    diag.assert_clean()


@pytest.mark.parametrize("vp_name,viewport", VIEWPORTS)
def test_authenticated_portals_responsive_overflow_sweep(
    new_session, server_url: str, vp_name: str, viewport: dict[str, int]
) -> None:
    # Restaurant /cart
    _rctx, rpage, rdiag = new_session(viewport)
    login_via_ui(rpage, server_url, "chef@solsticekitchen.local", "SolsticeChef!2026")
    rpage.goto(f"{server_url}/cart", wait_until="networkidle")
    _assert_no_horizontal_overflow(rpage, f"/cart ({vp_name})")
    _assert_header_buttons_named(rpage, f"/cart ({vp_name})")
    rdiag.assert_clean()

    # Supplier /supplier/dashboard
    _sctx, spage, sdiag = new_session(viewport)
    login_via_ui(spage, server_url, "sales@valleycrest.local", "ValleyCrest!2026")
    spage.goto(f"{server_url}/supplier/dashboard", wait_until="networkidle")
    _assert_no_horizontal_overflow(spage, f"/supplier/dashboard ({vp_name})")
    _assert_header_buttons_named(spage, f"/supplier/dashboard ({vp_name})")
    sdiag.assert_clean()

    # Admin /admin/analytics
    _actx, apage, adiag = new_session(viewport)
    login_via_ui(apage, server_url, "admin@pantrybridge.local", "PantryAdmin!2026")
    apage.goto(f"{server_url}/admin/analytics", wait_until="networkidle")
    _assert_no_horizontal_overflow(apage, f"/admin/analytics ({vp_name})")
    _assert_header_buttons_named(apage, f"/admin/analytics ({vp_name})")
    adiag.assert_clean()


def test_accessibility_landmarks_form_labels_and_modal_esc(new_session, server_url: str) -> None:
    _ctx, page, diag = new_session({"width": 1440, "height": 900})

    # Public landmarks
    page.goto(f"{server_url}/", wait_until="networkidle")
    assert page.locator("main").count() == 1, "Expected <main> landmark on /"
    assert page.locator("nav").count() >= 1, "Expected <nav> landmark on /"

    # /login labeled form controls
    page.goto(f"{server_url}/login", wait_until="networkidle")
    assert page.locator("label[for='login-email']").count() == 1
    assert page.locator("label[for='login-password']").count() == 1
    expect(page.get_by_label("Work Email")).to_be_visible()
    expect(page.get_by_label("Password", exact=True)).to_be_visible()

    # /register labeled form controls
    page.goto(f"{server_url}/register", wait_until="networkidle")
    for field_id in ("reg-name", "reg-email", "reg-business", "reg-specialty", "reg-password", "reg-phone", "reg-address", "reg-city", "reg-state", "reg-zip"):
        assert page.locator(f"label[for='{field_id}']").count() == 1, f"Missing <label for='{field_id}'> on /register"

    # Portal landmarks + Modal Escape-to-close on Supplier Catalog New Product dialog
    login_via_ui(page, server_url, "sales@valleycrest.local", "ValleyCrest!2026")
    page.goto(f"{server_url}/supplier/catalog", wait_until="networkidle")
    assert page.locator("main").count() == 1, "Expected <main> landmark in supplier portal"
    assert page.locator("nav").count() >= 1, "Expected <nav> landmark in supplier portal"

    # Check icon-only buttons on /supplier/catalog have accessible names
    unnamed_catalog = page.evaluate(
        """() => {
            return Array.from(document.querySelectorAll('button')).filter(btn => {
                const style = window.getComputedStyle(btn);
                if (style.display === 'none' || style.visibility === 'hidden') return false;
                const r = btn.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) return false;
                return !(btn.getAttribute('aria-label') || '').trim()
                    && !(btn.textContent || '').trim()
                    && !(btn.getAttribute('title') || '').trim();
            }).map(btn => btn.outerHTML.slice(0, 120));
        }"""
    )
    assert not unnamed_catalog, f"Unnamed buttons on /supplier/catalog: {unnamed_catalog}"

    # Modal Escape-to-close
    page.get_by_role("button", name=re.compile("New Product", re.I)).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()

    diag.assert_clean()

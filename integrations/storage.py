"""Swappable file storage adapters with strict path containment and safe invoice HTML."""

from __future__ import annotations

import html
import os
import re
import secrets
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .types import IntegrationError, StorageObject

_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")


def _resolve_safe_path(base_dir: Path, key: str) -> Path:
    """Resolve ``key`` inside ``base_dir`` and block traversal or symlink escapes.

    Raises:
        ValueError: On null bytes, absolute paths, ``..`` segments, backslashes,
            Windows drive prefixes, empty keys, or symlinks escaping ``base_dir``.
    """
    if not isinstance(key, str):
        raise ValueError("Storage key must be a string.")
    if not key or not key.strip():
        raise ValueError("Storage key must be a non-empty string.")
    if "\x00" in key or "\\" in key:
        raise ValueError(f"Storage key contains forbidden characters: {key!r}")
    if key.startswith("/") or os.path.isabs(key) or _DRIVE_PREFIX_RE.match(key):
        raise ValueError(f"Storage key must be relative: {key!r}")

    parts = key.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"Storage key contains invalid path segment: {key!r}")

    resolved_base = base_dir.resolve()
    # Check any existing symlink along the path segments inside base_dir.
    cursor = resolved_base
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            symlink_target = cursor.resolve()
            if not symlink_target.is_relative_to(resolved_base) or symlink_target == resolved_base:
                raise ValueError(f"Storage key symlink escapes base directory: {key!r}")

    resolved_target = (resolved_base / key).resolve()
    if not resolved_target.is_relative_to(resolved_base) or resolved_target == resolved_base:
        raise ValueError(f"Storage key escapes base directory: {key!r}")
    return resolved_target


def _format_money(cents: Any, currency: str = "USD") -> str:
    try:
        amount = int(cents)
    except (TypeError, ValueError):
        amount = 0
    sign = "-" if amount < 0 else ""
    abs_cents = abs(amount)
    dollars = abs_cents // 100
    rem = abs_cents % 100
    curr = str(currency or "USD").strip().upper()
    if curr == "USD":
        return f"{sign}${dollars:,}.{rem:02d}"
    return f"{sign}{curr} {dollars:,}.{rem:02d}"


def _esc(value: Any, default: str = "") -> str:
    if value is None:
        return html.escape(default, quote=True)
    text = str(value)
    return html.escape(text if text else default, quote=True)


def render_invoice_html(invoice_data: dict[str, Any]) -> str:
    """Render a clean, printable editorial HTML invoice with full HTML escaping.

    Every dynamic value is passed through ``html.escape(..., quote=True)``.
    Includes a strict Content-Security-Policy meta tag blocking scripts and
    external network requests when opened directly in a browser.
    """
    if not isinstance(invoice_data, dict):
        raise ValueError("invoice_data must be a dict.")

    currency = str(invoice_data.get("currency") or "USD").strip().upper()
    invoice_number = _esc(
        invoice_data.get("invoice_number") or invoice_data.get("id") or "DRAFT"
    )
    order_number = _esc(
        invoice_data.get("order_number")
        or invoice_data.get("po_number")
        or invoice_data.get("order_id")
        or "—"
    )
    status = str(invoice_data.get("status") or "issued").strip().upper()
    status_esc = _esc(status)
    issued_at = _esc(
        invoice_data.get("issued_at") or invoice_data.get("created_at") or "—"
    )
    due_date = _esc(invoice_data.get("due_date") or invoice_data.get("due_at") or "Net 15")
    paid_at = invoice_data.get("paid_at")
    notes = str(invoice_data.get("notes") or "").strip()

    supplier_raw = invoice_data.get("supplier")
    supplier = supplier_raw if isinstance(supplier_raw, dict) else {}
    restaurant_raw = invoice_data.get("restaurant")
    restaurant = restaurant_raw if isinstance(restaurant_raw, dict) else {}

    supplier_name = _esc(
        supplier.get("name")
        or supplier.get("business_name")
        or invoice_data.get("supplier_name")
        or "Wholesale Supplier"
    )
    supplier_addr = _esc(
        supplier.get("address")
        or invoice_data.get("supplier_address")
        or ", ".join(
            p for p in [
                str(supplier.get("city") or "").strip(),
                str(supplier.get("state") or "").strip(),
                str(supplier.get("postal_code") or "").strip(),
            ] if p
        )
    )
    supplier_email = _esc(supplier.get("email") or invoice_data.get("supplier_email") or "")

    restaurant_name = _esc(
        restaurant.get("name")
        or restaurant.get("business_name")
        or invoice_data.get("restaurant_name")
        or "Restaurant Buyer"
    )
    restaurant_addr = _esc(
        restaurant.get("address")
        or invoice_data.get("restaurant_address")
        or ", ".join(
            p for p in [
                str(restaurant.get("city") or "").strip(),
                str(restaurant.get("state") or "").strip(),
                str(restaurant.get("postal_code") or "").strip(),
            ] if p
        )
    )
    restaurant_email = _esc(
        restaurant.get("email") or invoice_data.get("restaurant_email") or ""
    )

    items = invoice_data.get("items")
    if not isinstance(items, list):
        items = invoice_data.get("line_items")
    if not isinstance(items, list):
        items = []

    rows_html: list[str] = []
    computed_subtotal = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        name = _esc(item.get("product_name") or item.get("name") or "Line item")
        sku = _esc(item.get("sku") or "")
        unit = _esc(item.get("unit") or "unit")
        raw_qty = item.get("quantity")
        try:
            qty_num = int(raw_qty) if raw_qty is not None else 0
        except (TypeError, ValueError):
            qty_num = 0
        unit_price_cents = item.get("unit_price_cents", 0)
        line_total_cents = item.get("line_total_cents")
        if line_total_cents is None:
            try:
                line_total_cents = qty_num * int(unit_price_cents or 0)
            except (TypeError, ValueError):
                line_total_cents = 0
        try:
            computed_subtotal += int(line_total_cents)
        except (TypeError, ValueError):
            pass

        sku_markup = f'<div class="sku">SKU: {sku}</div>' if sku else ""
        rows_html.append(
            "<tr>"
            f"<td><div class=\"item-name\">{name}</div>{sku_markup}</td>"
            f"<td class=\"num\">{qty_num:,} {unit}</td>"
            f"<td class=\"num\">{html.escape(_format_money(unit_price_cents, currency), quote=True)}</td>"
            f"<td class=\"num strong\">{html.escape(_format_money(line_total_cents, currency), quote=True)}</td>"
            "</tr>"
        )

    if not rows_html:
        rows_html.append(
            '<tr><td colspan="4" class="empty">No line items recorded.</td></tr>'
        )

    subtotal_cents = invoice_data.get("subtotal_cents", computed_subtotal)
    delivery_fee_cents = invoice_data.get("delivery_fee_cents", 0)
    tax_cents = invoice_data.get("tax_cents", 0)
    total_cents = invoice_data.get("total_cents")
    if total_cents is None:
        try:
            total_cents = int(subtotal_cents or 0) + int(delivery_fee_cents or 0) + int(tax_cents or 0)
        except (TypeError, ValueError):
            total_cents = computed_subtotal

    badge_class = "badge-paid" if status == "PAID" else ("badge-void" if status == "VOID" else "badge-open")
    paid_row = (
        f'<div class="meta-line"><span>Paid</span><strong>{_esc(paid_at)}</strong></div>'
        if paid_at
        else ""
    )
    notes_block = (
        f'<section class="notes"><h3>Notes</h3><p>{_esc(notes)}</p></section>'
        if notes
        else ""
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PantryBridge Invoice {invoice_number}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 32px 16px;
      background: #FAF8F4;
      color: #1B241E;
      font-family: Inter, system-ui, -apple-system, sans-serif;
      font-size: 14px;
      line-height: 1.5;
    }}
    .sheet {{
      max-width: 780px;
      margin: 0 auto;
      background: #FFFFFF;
      border: 1px solid #E4DFD5;
      border-radius: 10px;
      padding: 40px 44px;
    }}
    .header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      border-bottom: 2px solid #1F5C42;
      padding-bottom: 20px;
      margin-bottom: 28px;
      gap: 20px;
    }}
    .brand {{
      font-family: Fraunces, Georgia, serif;
      font-size: 28px;
      font-weight: 700;
      color: #1F5C42;
      letter-spacing: -0.02em;
      margin: 0;
    }}
    .tagline {{
      color: #5A655D;
      font-size: 12px;
      margin: 4px 0 0;
    }}
    .doc-meta {{
      text-align: right;
      min-width: 220px;
    }}
    .doc-title {{
      font-family: Fraunces, Georgia, serif;
      font-size: 20px;
      margin: 0 0 6px;
      color: #1B241E;
    }}
    .badge {{
      display: inline-block;
      padding: 2px 10px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.04em;
      margin-bottom: 10px;
    }}
    .badge-paid {{ background: #E3F1E9; color: #1F5C42; border: 1px solid #B7D9C6; }}
    .badge-open {{ background: #FDF3E7; color: #9A5B06; border: 1px solid #EBD0A4; }}
    .badge-void {{ background: #F8EAE6; color: #9E3B16; border: 1px solid #E5BEB2; }}
    .meta-line {{
      display: flex;
      justify-content: flex-end;
      gap: 10px;
      font-size: 12px;
      color: #5A655D;
    }}
    .meta-line strong {{ color: #1B241E; font-variant-numeric: tabular-nums; }}
    .parties {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 24px;
      background: #F2EFE8;
      border: 1px solid #E4DFD5;
      border-radius: 8px;
      padding: 18px 20px;
      margin-bottom: 28px;
    }}
    .party-label {{
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #5A655D;
      margin: 0 0 6px;
    }}
    .party-name {{
      font-size: 15px;
      font-weight: 600;
      margin: 0 0 2px;
      color: #1B241E;
    }}
    .party-detail {{
      font-size: 13px;
      color: #5A655D;
      margin: 0;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin-bottom: 24px;
    }}
    thead th {{
      text-align: left;
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #5A655D;
      border-bottom: 1px solid #E4DFD5;
      padding: 10px 8px;
    }}
    tbody td {{
      border-bottom: 1px solid #F2EFE8;
      padding: 12px 8px;
      vertical-align: top;
    }}
    .num {{
      text-align: right;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }}
    .strong {{ font-weight: 600; }}
    .item-name {{ font-weight: 500; color: #1B241E; }}
    .sku {{ font-size: 11px; color: #5A655D; font-variant-numeric: tabular-nums; margin-top: 2px; }}
    .empty {{ text-align: center; color: #5A655D; padding: 20px; }}
    .totals {{
      margin-left: auto;
      max-width: 300px;
    }}
    .total-row {{
      display: flex;
      justify-content: space-between;
      padding: 6px 0;
      font-size: 13px;
      color: #5A655D;
      font-variant-numeric: tabular-nums;
    }}
    .total-row strong {{ color: #1B241E; }}
    .grand-total {{
      border-top: 2px solid #1B241E;
      margin-top: 8px;
      padding-top: 10px;
      font-size: 16px;
      font-weight: 700;
      color: #1F5C42;
    }}
    .notes {{
      margin-top: 28px;
      padding-top: 16px;
      border-top: 1px solid #E4DFD5;
    }}
    .notes h3 {{
      margin: 0 0 6px;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: #5A655D;
    }}
    .notes p {{ margin: 0; font-size: 13px; color: #1B241E; white-space: pre-wrap; }}
    .footer {{
      margin-top: 32px;
      font-size: 11px;
      color: #5A655D;
      text-align: center;
      border-top: 1px solid #E4DFD5;
      padding-top: 14px;
    }}
    @media print {{
      body {{ background: #FFFFFF; padding: 0; }}
      .sheet {{ border: none; border-radius: 0; padding: 16px 0; max-width: none; }}
    }}
  </style>
</head>
<body>
  <article class="sheet">
    <header class="header">
      <div>
        <h1 class="brand">PantryBridge</h1>
        <p class="tagline">Farm-to-pass wholesale, without the clipboard.</p>
      </div>
      <div class="doc-meta">
        <div class="doc-title">Invoice {invoice_number}</div>
        <div class="badge {badge_class}">{status_esc}</div>
        <div class="meta-line"><span>PO Reference</span><strong>{order_number}</strong></div>
        <div class="meta-line"><span>Issued</span><strong>{issued_at}</strong></div>
        <div class="meta-line"><span>Due</span><strong>{due_date}</strong></div>
        {paid_row}
      </div>
    </header>

    <section class="parties">
      <div>
        <p class="party-label">From Supplier</p>
        <p class="party-name">{supplier_name}</p>
        <p class="party-detail">{supplier_addr}</p>
        <p class="party-detail">{supplier_email}</p>
      </div>
      <div>
        <p class="party-label">Bill To Restaurant</p>
        <p class="party-name">{restaurant_name}</p>
        <p class="party-detail">{restaurant_addr}</p>
        <p class="party-detail">{restaurant_email}</p>
      </div>
    </section>

    <table>
      <thead>
        <tr>
          <th>Description</th>
          <th class="num">Quantity</th>
          <th class="num">Unit Price</th>
          <th class="num">Line Total</th>
        </tr>
      </thead>
      <tbody>
        {"".join(rows_html)}
      </tbody>
    </table>

    <section class="totals">
      <div class="total-row"><span>Subtotal</span><strong>{html.escape(_format_money(subtotal_cents, currency), quote=True)}</strong></div>
      <div class="total-row"><span>Delivery Fee</span><strong>{html.escape(_format_money(delivery_fee_cents, currency), quote=True)}</strong></div>
      <div class="total-row"><span>Tax</span><strong>{html.escape(_format_money(tax_cents, currency), quote=True)}</strong></div>
      <div class="total-row grand-total"><span>Total ({_esc(currency)})</span><span>{html.escape(_format_money(total_cents, currency), quote=True)}</span></div>
    </section>

    {notes_block}

    <footer class="footer">
      Generated by PantryBridge Wholesale Marketplace &middot; Invoice {invoice_number}
    </footer>
  </article>
</body>
</html>
"""


@runtime_checkable
class StorageAdapter(Protocol):
    """Internal contract implemented by binary storage adapters."""

    def save_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StorageObject: ...

    def read_bytes(self, key: str) -> bytes: ...

    def render_invoice_html(self, invoice_data: dict[str, Any]) -> str: ...


class LocalStorageAdapter:
    """Filesystem storage adapter enforcing strict resolved-path containment."""

    def __init__(self, storage_dir: str) -> None:
        if not storage_dir or not str(storage_dir).strip():
            raise ValueError("storage_dir must be a non-empty path.")
        self.base_dir = Path(storage_dir).resolve()

    def save_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StorageObject:
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("data must be bytes or bytearray.")
        raw = bytes(data)
        target = _resolve_safe_path(self.base_dir, key)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Re-verify containment after mkdir in case of unexpected parent symlink.
        verified = _resolve_safe_path(self.base_dir, key)
        temp_path = verified.parent / f".{verified.name}.{secrets.token_hex(4)}.tmp"
        try:
            temp_path.write_bytes(raw)
            os.replace(temp_path, verified)
        finally:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
        return StorageObject(
            key=key,
            size_bytes=len(raw),
            content_type=str(content_type or "application/octet-stream").strip(),
            provider="local",
            url=None,
        )

    def read_bytes(self, key: str) -> bytes:
        target = _resolve_safe_path(self.base_dir, key)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Storage object not found for key: {key!r}")
        return target.read_bytes()

    def render_invoice_html(self, invoice_data: dict[str, Any]) -> str:
        return render_invoice_html(invoice_data)


class S3StorageAdapter:
    """Stub adapter for S3-compatible object storage (Cloudflare R2 / AWS S3).

    Fails loudly with actionable configuration guidance because this stdlib-only
    package does not bundle ``boto3`` or SigV4 signing. Switch to ``SANDBOX_MODE=true``
    for ``LocalStorageAdapter`` or install ``boto3`` and supply credentials.
    """

    def __init__(self, bucket: str | None = None, *, region: str | None = None) -> None:
        self.bucket = (bucket or "").strip() or None
        self.region = (region or os.environ.get("S3_REGION") or "auto").strip()
        if not self.bucket:
            raise IntegrationError(
                "S3_NOT_CONFIGURED",
                "S3StorageAdapter requires S3_BUCKET to be set (plus AWS_ACCESS_KEY_ID, "
                "AWS_SECRET_ACCESS_KEY, optional S3_ENDPOINT_URL for Cloudflare R2, and "
                "installing boto3). Use SANDBOX_MODE=true for LocalStorageAdapter.",
            )

    def _raise_unimplemented(self) -> None:
        raise IntegrationError(
            "S3_SDK_NOT_INSTALLED",
            f"S3StorageAdapter is configured for bucket '{self.bucket}' (region '{self.region}'), "
            "but live S3/R2 transport is not installed in the stdlib-only runtime. "
            "Install 'boto3', configure AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY "
            "(and S3_ENDPOINT_URL for Cloudflare R2), and replace this stub in integrations/storage.py. "
            "Set SANDBOX_MODE=true to use LocalStorageAdapter.",
        )

    def save_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StorageObject:
        self._raise_unimplemented()
        raise AssertionError("unreachable")

    def read_bytes(self, key: str) -> bytes:
        self._raise_unimplemented()
        raise AssertionError("unreachable")

    def render_invoice_html(self, invoice_data: dict[str, Any]) -> str:
        return render_invoice_html(invoice_data)

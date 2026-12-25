"""Pure wholesale pricing calculations and bulk tier validation."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from backend.errors import AppError


def validate_price_tiers(base_price_cents: int, tiers: Iterable[dict[str, Any]]) -> list[dict[str, int]]:
    """Validate and sort bulk price tiers strictly below/equal base price and ascending by min_qty."""
    normalized: list[dict[str, int]] = []
    seen_min_qty: set[int] = set()
    for raw in tiers:
        min_qty = int(raw["min_qty"])
        unit_price_cents = int(raw["unit_price_cents"])
        if min_qty < 2:
            raise AppError(400, "INVALID_PRICE_TIER", "Tier minimum quantity must be at least 2.")
        if unit_price_cents <= 0:
            raise AppError(400, "INVALID_PRICE_TIER", "Tier unit price must be positive.")
        if unit_price_cents > base_price_cents:
            raise AppError(
                400,
                "INVALID_PRICE_TIER",
                "Tier unit price cannot exceed base unit price.",
                {"min_qty": min_qty, "unit_price_cents": unit_price_cents, "base_price_cents": base_price_cents},
            )
        if min_qty in seen_min_qty:
            raise AppError(
                400,
                "DUPLICATE_PRICE_TIER",
                f"Duplicate price tier for minimum quantity {min_qty}.",
            )
        seen_min_qty.add(min_qty)
        normalized.append({"min_qty": min_qty, "unit_price_cents": unit_price_cents})

    normalized.sort(key=lambda t: t["min_qty"])
    return normalized


def resolve_unit_price(
    base_price_cents: int,
    price_tiers: Iterable[dict[str, Any]],
    qty: int,
) -> tuple[int, int | None]:
    """Return (unit_price_cents, tier_min_qty_applied) for the requested quantity."""
    applied_price = int(base_price_cents)
    applied_min_qty: int | None = None
    best_min_qty = -1
    for tier in price_tiers:
        t_min = int(tier["min_qty"])
        t_price = int(tier["unit_price_cents"])
        if qty >= t_min > best_min_qty:
            best_min_qty = t_min
            applied_price = t_price
            applied_min_qty = t_min
    return applied_price, applied_min_qty


def compute_line_totals(
    unit_price_cents: int,
    qty: int,
    tax_rate_bps: int = 0,
) -> dict[str, int]:
    """Compute integer-cent subtotal, tax, and total for a single line item."""
    if unit_price_cents < 0 or qty < 0 or tax_rate_bps < 0:
        raise ValueError("Pricing inputs must be non-negative integers.")
    line_subtotal_cents = unit_price_cents * qty
    tax_cents = (line_subtotal_cents * tax_rate_bps + 5000) // 10000
    line_total_cents = line_subtotal_cents + tax_cents
    return {
        "line_subtotal_cents": line_subtotal_cents,
        "tax_cents": tax_cents,
        "line_total_cents": line_total_cents,
    }


def compute_delivery_fee(
    subtotal_cents: int,
    delivery_fee_cents: int,
    free_delivery_threshold_cents: int | None,
) -> int:
    """Apply supplier delivery fee unless subtotal meets free-delivery threshold."""
    if delivery_fee_cents <= 0:
        return 0
    if free_delivery_threshold_cents is not None and subtotal_cents >= free_delivery_threshold_cents:
        return 0
    return int(delivery_fee_cents)


def compute_par_delta(par_qty: int, on_hand_qty: int) -> int:
    """Return quantity needed to replenish inventory up to par level."""
    return max(0, int(par_qty) - int(on_hand_qty))

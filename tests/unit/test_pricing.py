"""Exhaustive unit tests for backend/services/pricing.py."""

from __future__ import annotations

import copy

import pytest

from backend.errors import AppError
from backend.services.pricing import (
    compute_delivery_fee,
    compute_line_totals,
    compute_par_delta,
    resolve_unit_price,
    validate_price_tiers,
)


class TestValidatePriceTiers:
    def test_empty_tiers_returns_empty_list(self) -> None:
        assert validate_price_tiers(1000, []) == []

    def test_sorts_unsorted_tiers_ascending_by_min_qty(self) -> None:
        raw = [
            {"min_qty": 20, "unit_price_cents": 800},
            {"min_qty": 5, "unit_price_cents": 950},
            {"min_qty": 10, "unit_price_cents": 900},
        ]
        snapshot = copy.deepcopy(raw)
        result = validate_price_tiers(1000, raw)
        assert result == [
            {"min_qty": 5, "unit_price_cents": 950},
            {"min_qty": 10, "unit_price_cents": 900},
            {"min_qty": 20, "unit_price_cents": 800},
        ]
        # Original input list and dicts must not be mutated.
        assert raw == snapshot

    def test_accepts_min_qty_exact_lower_bound_2_and_price_equal_to_base(self) -> None:
        result = validate_price_tiers(500, [{"min_qty": 2, "unit_price_cents": 500}])
        assert result == [{"min_qty": 2, "unit_price_cents": 500}]

    def test_accepts_generator_iterable_and_numeric_strings(self) -> None:
        gen = (t for t in [{"min_qty": "10", "unit_price_cents": "400"}, {"min_qty": 2, "unit_price_cents": 450}])
        assert validate_price_tiers(500, gen) == [
            {"min_qty": 2, "unit_price_cents": 450},
            {"min_qty": 10, "unit_price_cents": 400},
        ]

    @pytest.mark.parametrize("bad_qty", [1, 0, -1, -100])
    def test_rejects_min_qty_below_2(self, bad_qty: int) -> None:
        with pytest.raises(AppError) as exc_info:
            validate_price_tiers(1000, [{"min_qty": bad_qty, "unit_price_cents": 900}])
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "INVALID_PRICE_TIER"

    @pytest.mark.parametrize("bad_price", [0, -1, -500])
    def test_rejects_non_positive_unit_price(self, bad_price: int) -> None:
        with pytest.raises(AppError) as exc_info:
            validate_price_tiers(1000, [{"min_qty": 5, "unit_price_cents": bad_price}])
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "INVALID_PRICE_TIER"

    def test_rejects_tier_price_above_base_price_with_details(self) -> None:
        with pytest.raises(AppError) as exc_info:
            validate_price_tiers(1000, [{"min_qty": 5, "unit_price_cents": 1001}])
        err = exc_info.value
        assert err.status_code == 400
        assert err.code == "INVALID_PRICE_TIER"
        assert err.details == {
            "min_qty": 5,
            "unit_price_cents": 1001,
            "base_price_cents": 1000,
        }

    def test_rejects_duplicate_min_qty(self) -> None:
        tiers = [
            {"min_qty": 5, "unit_price_cents": 900},
            {"min_qty": 10, "unit_price_cents": 850},
            {"min_qty": 5, "unit_price_cents": 800},
        ]
        with pytest.raises(AppError) as exc_info:
            validate_price_tiers(1000, tiers)
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "DUPLICATE_PRICE_TIER"
        assert "5" in exc_info.value.message

    def test_rejects_negative_or_zero_base_price_when_tier_positive(self) -> None:
        with pytest.raises(AppError) as exc_info:
            validate_price_tiers(0, [{"min_qty": 2, "unit_price_cents": 1}])
        assert exc_info.value.code == "INVALID_PRICE_TIER"
        with pytest.raises(AppError) as exc_info:
            validate_price_tiers(-100, [{"min_qty": 2, "unit_price_cents": 1}])
        assert exc_info.value.code == "INVALID_PRICE_TIER"

    def test_missing_required_keys_raise_key_error(self) -> None:
        with pytest.raises(KeyError):
            validate_price_tiers(1000, [{"min_qty": 5}])
        with pytest.raises(KeyError):
            validate_price_tiers(1000, [{"unit_price_cents": 900}])

    def test_non_numeric_values_raise_value_error(self) -> None:
        with pytest.raises(ValueError):
            validate_price_tiers(1000, [{"min_qty": "abc", "unit_price_cents": 900}])


class TestResolveUnitPrice:
    TIERS = [
        {"min_qty": 20, "unit_price_cents": 750},
        {"min_qty": 5, "unit_price_cents": 900},
        {"min_qty": 10, "unit_price_cents": 825},
    ]

    def test_empty_tiers_always_returns_base_price(self) -> None:
        assert resolve_unit_price(1000, [], 0) == (1000, None)
        assert resolve_unit_price(1000, [], 1) == (1000, None)
        assert resolve_unit_price(1000, [], 999) == (1000, None)

    @pytest.mark.parametrize(
        ("qty", "expected"),
        [
            (-5, (1000, None)),
            (0, (1000, None)),
            (1, (1000, None)),
            (4, (1000, None)),
            (5, (900, 5)),
            (6, (900, 5)),
            (9, (900, 5)),
            (10, (825, 10)),
            (15, (825, 10)),
            (19, (825, 10)),
            (20, (750, 20)),
            (1000, (750, 20)),
        ],
    )
    def test_quantity_boundaries_with_unsorted_tiers(
        self, qty: int, expected: tuple[int, int | None]
    ) -> None:
        tiers = copy.deepcopy(self.TIERS)
        snapshot = copy.deepcopy(tiers)
        assert resolve_unit_price(1000, tiers, qty) == expected
        # Immutability check: input tier list must remain untouched/unsorted.
        assert tiers == snapshot

    def test_duplicate_min_qty_first_entry_wins(self) -> None:
        tiers = [
            {"min_qty": 10, "unit_price_cents": 800},
            {"min_qty": 10, "unit_price_cents": 700},
        ]
        # Strict `>` keeps the first matching tier for identical min_qty.
        assert resolve_unit_price(1000, tiers, 10) == (800, 10)

    def test_idempotent_across_repeated_calls(self) -> None:
        tiers = [{"min_qty": 5, "unit_price_cents": 900}]
        first = resolve_unit_price(1000, tiers, 7)
        second = resolve_unit_price(1000, tiers, 7)
        assert first == second == (900, 5)


class TestComputeLineTotals:
    def test_zero_tax_rate(self) -> None:
        assert compute_line_totals(1250, 4, 0) == {
            "line_subtotal_cents": 5000,
            "tax_cents": 0,
            "line_total_cents": 5000,
        }

    def test_standard_800_bps_tax(self) -> None:
        assert compute_line_totals(1000, 3, 800) == {
            "line_subtotal_cents": 3000,
            "tax_cents": 240,
            "line_total_cents": 3240,
        }

    @pytest.mark.parametrize(
        ("unit_price", "qty", "bps", "expected_tax"),
        [
            # Exact half-up rounding checks: (subtotal * bps + 5000) // 10000
            (100, 1, 49, 0),    # 0.49 -> 0
            (100, 1, 50, 1),    # 0.50 -> 1 (half-up)
            (100, 1, 51, 1),    # 0.51 -> 1
            (100, 1, 150, 2),   # 1.50 -> 2 (half-up)
            (100, 1, 250, 3),   # 2.50 -> 3 (half-up, NOT banker's 2)
            (100, 1, 350, 4),   # 3.50 -> 4
            (999, 1, 825, 82),  # 82.4175 -> 82
            (1001, 1, 825, 83), # 82.5825 -> 83
            (1, 1, 5000, 1),    # 0.50 -> 1
            (1, 1, 4999, 0),    # 0.4999 -> 0
        ],
    )
    def test_half_up_rounding_boundaries(
        self, unit_price: int, qty: int, bps: int, expected_tax: int
    ) -> None:
        res = compute_line_totals(unit_price, qty, bps)
        expected_subtotal = unit_price * qty
        assert res == {
            "line_subtotal_cents": expected_subtotal,
            "tax_cents": expected_tax,
            "line_total_cents": expected_subtotal + expected_tax,
        }

    def test_zero_price_and_zero_qty(self) -> None:
        assert compute_line_totals(0, 5, 825) == {
            "line_subtotal_cents": 0,
            "tax_cents": 0,
            "line_total_cents": 0,
        }
        assert compute_line_totals(500, 0, 825) == {
            "line_subtotal_cents": 0,
            "tax_cents": 0,
            "line_total_cents": 0,
        }

    def test_large_integer_values_exact(self) -> None:
        res = compute_line_totals(10_000_000, 1_000, 825)
        assert res["line_subtotal_cents"] == 10_000_000_000
        assert res["tax_cents"] == 825_000_000
        assert res["line_total_cents"] == 10_825_000_000

    @pytest.mark.parametrize(
        ("unit_price", "qty", "bps"),
        [
            (-1, 1, 0),
            (100, -1, 0),
            (100, 1, -1),
            (-50, -5, -800),
        ],
    )
    def test_negative_inputs_raise_value_error(
        self, unit_price: int, qty: int, bps: int
    ) -> None:
        with pytest.raises(ValueError, match="non-negative"):
            compute_line_totals(unit_price, qty, bps)

    def test_default_tax_rate_is_zero(self) -> None:
        assert compute_line_totals(250, 2) == {
            "line_subtotal_cents": 500,
            "tax_cents": 0,
            "line_total_cents": 500,
        }


class TestComputeDeliveryFee:
    def test_zero_or_negative_fee_returns_zero(self) -> None:
        assert compute_delivery_fee(100, 0, 5000) == 0
        assert compute_delivery_fee(100, -500, 5000) == 0
        assert compute_delivery_fee(0, 0, None) == 0

    def test_none_threshold_always_charges_fee(self) -> None:
        assert compute_delivery_fee(0, 1500, None) == 1500
        assert compute_delivery_fee(100_000_000, 1500, None) == 1500

    def test_exact_threshold_and_one_cent_below(self) -> None:
        assert compute_delivery_fee(24999, 1995, 25000) == 1995
        assert compute_delivery_fee(25000, 1995, 25000) == 0
        assert compute_delivery_fee(25001, 1995, 25000) == 0

    def test_zero_threshold_makes_delivery_free(self) -> None:
        assert compute_delivery_fee(0, 1500, 0) == 0
        assert compute_delivery_fee(1, 1500, 0) == 0


class TestComputeParDelta:
    @pytest.mark.parametrize(
        ("par", "on_hand", "expected"),
        [
            (10, 4, 6),
            (10, 10, 0),
            (10, 15, 0),
            (0, 0, 0),
            (5, 0, 5),
            (5, -2, 7),
        ],
    )
    def test_par_delta(self, par: int, on_hand: int, expected: int) -> None:
        assert compute_par_delta(par, on_hand) == expected

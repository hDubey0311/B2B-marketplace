"""Exhaustive unit tests for integrations/geocoding.py."""

from __future__ import annotations

import json
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from integrations.geocoding import (
    LocalGeocodingAdapter,
    NominatimGeocodingAdapter,
    estimate_delivery,
    haversine_miles,
)


class TestHaversineMiles:
    def test_same_point_is_exact_zero(self) -> None:
        assert haversine_miles(37.7749, -122.4194, 37.7749, -122.4194) == 0.0

    def test_symmetry(self) -> None:
        d1 = haversine_miles(37.7749, -122.4194, 34.0522, -118.2437)
        d2 = haversine_miles(34.0522, -118.2437, 37.7749, -122.4194)
        assert d1 == pytest.approx(d2, abs=1e-9)

    def test_known_city_distances(self) -> None:
        # SF <-> Oakland (~8.3 mi)
        sf_oak = haversine_miles(37.7749, -122.4194, 37.8044, -122.2712)
        assert 7.0 <= sf_oak <= 10.0

        # SF <-> LA (~347 mi)
        sf_la = haversine_miles(37.7749, -122.4194, 34.0522, -118.2437)
        assert 340.0 <= sf_la <= 355.0

        # SF <-> NYC (~2565 mi)
        sf_nyc = haversine_miles(37.7749, -122.4194, 40.7128, -74.0060)
        assert 2550.0 <= sf_nyc <= 2585.0

    def test_equator_degree_and_antipodal(self) -> None:
        one_deg = haversine_miles(0.0, 0.0, 0.0, 1.0)
        assert 68.5 <= one_deg <= 69.5
        antipodal = haversine_miles(0.0, 0.0, 0.0, 180.0)
        assert antipodal == pytest.approx(12436.79, rel=1e-3)


class TestLocalGeocodingAdapter:
    def test_known_zip_and_zip_plus_4_normalization(self) -> None:
        geo = LocalGeocodingAdapter()
        p1 = geo.geocode("San Francisco", "CA", "94107")
        p2 = geo.geocode("", "", "94107-1234")
        assert p1.source == "local_zip"
        assert p2.source == "local_zip"
        assert (p1.lat, p1.lng) == (p2.lat, p2.lng)
        assert p2.postal_code == "94107"

    def test_city_state_case_whitespace_and_punctuation_normalization(self) -> None:
        geo = LocalGeocodingAdapter()
        p1 = geo.geocode("St. Helena", "ca", "")
        p2 = geo.geocode("  st   helena  ", "CA ", "00000")
        assert p1.source == "local_city"
        assert p2.source == "local_city"
        assert (p1.lat, p1.lng) == (p2.lat, p2.lng)

    def test_city_only_and_zip_prefix_fallbacks(self) -> None:
        geo = LocalGeocodingAdapter()
        city_only = geo.geocode("austin", "", "")
        assert city_only.source == "local_city"
        assert 30.0 <= city_only.lat <= 31.0

        zip_prefix = geo.geocode("Unknown Town", "ZZ", "94199")
        assert zip_prefix.source == "local_zip_prefix"
        assert 37.5 <= zip_prefix.lat <= 38.0

    def test_deterministic_unknown_fallback_and_us_bounds(self) -> None:
        geo = LocalGeocodingAdapter()
        u1 = geo.geocode("Nowhereville", "XY", "99999")
        u2 = geo.geocode("  nowhereville ", "xy", "99999-0000")
        u3 = geo.geocode("Somewhere Else", "XY", "88888")
        assert u1.source == "local_fallback"
        assert (u1.lat, u1.lng) == (u2.lat, u2.lng)
        assert (u1.lat, u1.lng) != (u3.lat, u3.lng)
        for pt in (u1, u3):
            assert 32.0 <= pt.lat <= 46.0
            assert -123.0 <= pt.lng <= -78.0

    def test_distance_miles_and_estimate_delivery_delegation(self) -> None:
        geo = LocalGeocodingAdapter()
        sf = geo.geocode("San Francisco", "CA", "94107")
        oak = geo.geocode("Oakland", "CA", "94607")
        dist = geo.distance_miles(sf, oak)
        assert 4.0 <= dist <= 12.0
        est = geo.estimate_delivery(dist, 50, 1)
        assert est.in_service_area is True
        assert est.eta_days == 1


class TestEstimateDelivery:
    def test_exact_service_radius_boundary(self) -> None:
        at_boundary = estimate_delivery(50.0, 50, 1)
        assert at_boundary.in_service_area is True
        assert at_boundary.distance_miles == 50.0
        assert "Outside" not in at_boundary.label

        outside = estimate_delivery(50.1, 50, 1)
        assert outside.in_service_area is False
        assert outside.distance_miles == 50.1
        assert "Outside 50 mi radius" in outside.label

    @pytest.mark.parametrize(
        ("dist", "radius", "base", "in_area", "eta", "label_substr"),
        [
            (0.0, 25, 0, True, 0, "Same-day"),
            (10.0, 25, 1, True, 1, "Next-day"),
            (25.0, 25, 2, True, 2, "2 business days"),
            (25.1, 50, 1, True, 2, "2 business days"),
            (100.0, 120, 1, True, 2, "2 business days"),
            (100.1, 150, 1, True, 3, "3 business days"),
            (2000.0, 3000, 1, True, 6, "6 business days"),  # transit capped at 2+3=5
            (5.0, 0, 0, False, 1, "Outside 0 mi radius"),  # outside guarantees >=1 extra
            (-10.0, -5, -2, True, 0, "Same-day"),  # negatives clamped to 0
        ],
    )
    def test_eta_and_label_branches(
        self,
        dist: float,
        radius: int,
        base: int,
        in_area: bool,
        eta: int,
        label_substr: str,
    ) -> None:
        est = estimate_delivery(dist, radius, base)
        assert est.in_service_area is in_area
        assert est.eta_days == eta
        assert label_substr in est.label


class TestNominatimGeocodingAdapter:
    def test_blank_user_agent_raises(self) -> None:
        with pytest.raises(ValueError, match="user_agent"):
            NominatimGeocodingAdapter(user_agent="   ")

    def test_live_response_parsed_and_cached(self) -> None:
        adapter = NominatimGeocodingAdapter(user_agent="PantryBridgeTest/1.0")
        resp = MagicMock()
        resp.read.return_value = json.dumps([{"lat": "37.7793", "lon": "-122.4193"}]).encode("utf-8")
        resp.__enter__.return_value = resp

        with patch("integrations.geocoding.urllib.request.urlopen", return_value=resp) as m_open, patch(
            "integrations.geocoding.time.sleep"
        ):
            p1 = adapter.geocode("San Francisco", "CA", "94102")
            p2 = adapter.geocode("san francisco", "ca", "94102")
        assert p1.source == "nominatim"
        assert p1 == p2
        assert m_open.call_count == 1

    def test_network_error_falls_back_to_local_adapter(self) -> None:
        adapter = NominatimGeocodingAdapter(user_agent="PantryBridgeTest/1.0")
        with patch(
            "integrations.geocoding.urllib.request.urlopen",
            side_effect=urllib.error.URLError("offline"),
        ), patch("integrations.geocoding.time.sleep"):
            pt = adapter.geocode("Oakland", "CA", "94607")
        assert pt.source == "local_zip"
        assert 37.7 <= pt.lat <= 37.9

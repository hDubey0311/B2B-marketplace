"""Unit tests for Google Maps navigation adapter and URL builders."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
from pathlib import Path
from unittest.mock import patch

import pytest

from integrations.config import IntegrationConfig
from integrations.factory import get_integrations
from integrations.navigation import (
    GoogleMapsNavigationAdapter,
    NavigationAdapter,
    build_google_maps_directions_url,
    build_google_maps_search_url,
)


class _DummyResp:
    def __init__(self, payload: dict) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _DummyResp:
        return self

    def __exit__(self, *_args: object) -> bool:
        return False


def test_google_maps_urls_encoding_and_validation() -> None:
    url = build_google_maps_directions_url(
        origin="840 Dry Creek Rd, Petaluma, CA 94952",
        destination="482 Valencia St, San Francisco, CA 94103",
        travel_mode="invalid_mode",
    )
    assert url.startswith("https://www.google.com/maps/dir/?")
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert qs["api"] == ["1"]
    assert qs["travelmode"] == ["driving"]
    assert qs["origin"] == ["840 Dry Creek Rd, Petaluma, CA 94952"]
    assert qs["destination"] == ["482 Valencia St, San Francisco, CA 94103"]

    pin = build_google_maps_search_url("482 Valencia St, San Francisco, CA 94103")
    assert pin.startswith("https://www.google.com/maps/search/?")
    assert urllib.parse.parse_qs(urllib.parse.urlparse(pin).query)["query"] == [
        "482 Valencia St, San Francisco, CA 94103"
    ]

    with pytest.raises(ValueError):
        build_google_maps_directions_url(origin="A", destination="   ")
    with pytest.raises(ValueError):
        build_google_maps_search_url("")


def test_offline_navigation_route_and_validation() -> None:
    adapter = GoogleMapsNavigationAdapter()
    assert isinstance(adapter, NavigationAdapter)

    route = adapter.build_route(
        origin_address="840 Dry Creek Rd, Petaluma, CA 94952",
        destination_address="482 Valencia St, San Francisco, CA 94103",
        origin_lat=38.2324,
        origin_lng=-122.6367,
        destination_lat=37.7726,
        destination_lng=-122.4099,
    )
    assert route.provider == "google_maps_links_local"
    assert route.live_traffic_enabled is False
    assert route.distance_miles > 25.0
    assert route.duration_minutes > 30
    assert "drive" in route.eta_label
    assert route.google_maps_directions_url.startswith("https://www.google.com/maps/dir/?")

    # Coordinate-only origin works (e.g. live driver GPS).
    gps_route = adapter.build_route(
        origin_address="",
        destination_address="482 Valencia St, San Francisco, CA 94103",
        origin_lat=37.78,
        origin_lng=-122.41,
        destination_lat=37.7726,
        destination_lng=-122.4099,
    )
    assert gps_route.origin_label == "37.780000,-122.410000"

    # Partial or out-of-range coordinates raise ValueError.
    with pytest.raises(ValueError):
        adapter.build_route(origin_address="", destination_address="X", origin_lat=37.7)
    with pytest.raises(ValueError):
        adapter.build_route(
            origin_address="A",
            destination_address="B",
            origin_lat=95.0,
            origin_lng=-122.0,
        )


def test_live_google_routes_api_and_fallback_and_secret_redaction() -> None:
    fake_key = "gmaps_test_secret_key_xyz"
    adapter = GoogleMapsNavigationAdapter(api_key=fake_key)

    captured: list[object] = []

    def _fake_urlopen(req, timeout=5.0):
        captured.append(req)
        return _DummyResp({"routes": [{"distanceMeters": 16093.44, "duration": "1500s"}]})

    with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        route = adapter.build_route(
            origin_address="Petaluma, CA",
            destination_address="San Francisco, CA",
            origin_lat=38.2324,
            origin_lng=-122.6367,
            destination_lat=37.7726,
            destination_lng=-122.4099,
        )
        # Second identical call hits TTL cache.
        route_cached = adapter.build_route(
            origin_address="Petaluma, CA",
            destination_address="San Francisco, CA",
            origin_lat=38.2324,
            origin_lng=-122.6367,
            destination_lat=37.7726,
            destination_lng=-122.4099,
        )

    assert len(captured) == 1
    req = captured[0]
    assert req.get_header("X-goog-api-key") == fake_key  # type: ignore[attr-defined]
    assert route.provider == "google_maps_routes"
    assert route.live_traffic_enabled is True
    assert route.distance_miles == 10.0
    assert route.duration_minutes == 25
    assert route_cached == route
    assert fake_key not in route.google_maps_directions_url
    assert fake_key not in route.google_maps_search_url

    # Network error falls back cleanly to local estimate + Google Maps deep links.
    adapter_fail = GoogleMapsNavigationAdapter(api_key=fake_key)
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
        fb = adapter_fail.build_route(
            origin_address="Petaluma, CA",
            destination_address="San Francisco, CA",
            origin_lat=38.2324,
            origin_lng=-122.6367,
            destination_lat=37.7726,
            destination_lng=-122.4099,
        )
    assert fb.provider == "google_maps_links_local"
    assert fb.live_traffic_enabled is False
    assert fb.distance_miles > 25.0


def test_config_and_factory_navigation_secret_handling(unit_tmp_dir: Path) -> None:
    cfg_sandbox = IntegrationConfig(
        data_dir=str(unit_tmp_dir),
        email_outbox_dir=str(unit_tmp_dir / "outbox"),
        storage_dir=str(unit_tmp_dir / "storage"),
        payment_webhook_secret="whsec_test",
        sandbox_mode=True,
        google_maps_api_key="gmaps_should_be_hidden",
    )
    assert "gmaps_should_be_hidden" not in repr(cfg_sandbox)
    bundle_sb = get_integrations(cfg_sandbox)
    assert isinstance(bundle_sb.navigation, GoogleMapsNavigationAdapter)
    assert bundle_sb.navigation._api_key is None

    cfg_live = IntegrationConfig(
        data_dir=str(unit_tmp_dir),
        email_outbox_dir=str(unit_tmp_dir / "outbox"),
        storage_dir=str(unit_tmp_dir / "storage"),
        payment_webhook_secret="whsec_test",
        sandbox_mode=False,
        google_maps_api_key="gmaps_live_key",
    )
    bundle_live = get_integrations(cfg_live)
    assert isinstance(bundle_live.navigation, GoogleMapsNavigationAdapter)
    assert bundle_live.navigation._api_key == "gmaps_live_key"

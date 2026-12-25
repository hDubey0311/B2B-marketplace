"""Google Maps navigation & driving route integration (stdlib-only).

Supports two modes seamlessly:
1. **Default / offline sandbox mode** (no API key required): builds official
   Google Maps Directions & Search deep-link URLs (``https://www.google.com/maps/dir/?api=1&...``)
   and computes a realistic road distance/duration estimate from coordinates
   via great-circle Haversine distance with a road-winding factor.
2. **Live Google Maps Routes API v2 mode** (when ``SANDBOX_MODE=false`` and
   ``GOOGLE_MAPS_API_KEY`` is set): calls ``https://routes.googleapis.com/directions/v2:computeRoutes``
   with ``X-Goog-Api-Key`` header (never exposed in URLs or logs), ``DRIVE``
   travel mode, and ``TRAFFIC_AWARE`` routing preference, falling back safely to
   local estimation + official Google Maps URLs on any network or API error.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol, runtime_checkable

from .geocoding import haversine_miles
from .types import NavigationRoute

logger = logging.getLogger(__name__)

_ROAD_WINDING_FACTOR = 1.28
_AVG_DELIVERY_SPEED_MPH = 28.0
_METERS_PER_MILE = 1609.344
_CACHE_TTL_SECONDS = 300.0


def _validate_coord(value: float | None, *, name: str, limit: float) -> float | None:
    if value is None:
        return None
    fval = float(value)
    if not math.isfinite(fval) or abs(fval) > limit:
        raise ValueError(f"{name} must be a finite number between -{limit} and {limit}.")
    return fval


def _clean_label(value: str | None) -> str:
    return " ".join(str(value or "").split()).strip()


def _format_coord_pair(lat: float, lng: float) -> str:
    return f"{lat:.6f},{lng:.6f}"


def _format_eta_label(distance_miles: float, duration_minutes: int, *, live_traffic: bool) -> str:
    if duration_minutes >= 60:
        hours, mins = divmod(duration_minutes, 60)
        time_part = f"{hours}h {mins}m" if mins else f"{hours}h"
    else:
        time_part = f"{duration_minutes} min"
    prefix = "" if live_traffic else "~"
    suffix = " with live traffic" if live_traffic else " drive"
    return f"{prefix}{time_part}{suffix} ({distance_miles:.1f} mi)"


def build_google_maps_directions_url(
    *,
    origin: str,
    destination: str,
    travel_mode: str = "driving",
) -> str:
    """Build an official Google Maps URLs v1 turn-by-turn directions deep link."""
    clean_origin = _clean_label(origin)
    clean_dest = _clean_label(destination)
    if not clean_dest:
        raise ValueError("destination must be a non-empty address or coordinate pair.")
    params: dict[str, str] = {
        "api": "1",
        "destination": clean_dest,
        "travelmode": travel_mode if travel_mode in {"driving", "walking", "bicycling", "transit"} else "driving",
    }
    if clean_origin:
        params["origin"] = clean_origin
    return f"https://www.google.com/maps/dir/?{urllib.parse.urlencode(params)}"


def build_google_maps_search_url(query: str) -> str:
    """Build an official Google Maps URLs v1 pin/search deep link."""
    clean_query = _clean_label(query)
    if not clean_query:
        raise ValueError("query must be a non-empty address or coordinate pair.")
    params = {"api": "1", "query": clean_query}
    return f"https://www.google.com/maps/search/?{urllib.parse.urlencode(params)}"


def _parse_google_duration_seconds(raw_duration: object) -> int | None:
    if not isinstance(raw_duration, str):
        return None
    text = raw_duration.strip()
    if text.endswith("s"):
        text = text[:-1]
    try:
        secs = float(text)
    except ValueError:
        return None
    if not math.isfinite(secs) or secs < 0:
        return None
    return int(round(secs))


@runtime_checkable
class NavigationAdapter(Protocol):
    """Contract for delivery route and Google Maps navigation link builders."""

    def build_route(
        self,
        *,
        origin_address: str,
        destination_address: str,
        origin_lat: float | None = None,
        origin_lng: float | None = None,
        destination_lat: float | None = None,
        destination_lng: float | None = None,
    ) -> NavigationRoute: ...


class GoogleMapsNavigationAdapter:
    """Builds Google Maps turn-by-turn routes using Routes API v2 or local fallback."""

    ROUTES_API_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        timeout_seconds: float = 5.0,
        max_cache_entries: int = 256,
    ) -> None:
        cleaned_key = str(api_key or "").strip()
        self._api_key: str | None = cleaned_key or None
        self._timeout = max(0.5, float(timeout_seconds))
        self._max_cache_entries = max(16, int(max_cache_entries))
        self._cache: dict[tuple[object, ...], tuple[float, tuple[float, int]]] = {}
        self._lock = threading.Lock()

    def _waypoint_payload(
        self,
        address: str,
        lat: float | None,
        lng: float | None,
    ) -> dict[str, object]:
        if lat is not None and lng is not None:
            return {"location": {"latLng": {"latitude": lat, "longitude": lng}}}
        return {"address": address}

    def _fetch_live_route(
        self,
        *,
        origin_address: str,
        destination_address: str,
        origin_lat: float | None,
        origin_lng: float | None,
        destination_lat: float | None,
        destination_lng: float | None,
    ) -> tuple[float, int] | None:
        if not self._api_key:
            return None

        cache_key = (
            origin_address.lower(),
            destination_address.lower(),
            round(origin_lat, 4) if origin_lat is not None else None,
            round(origin_lng, 4) if origin_lng is not None else None,
            round(destination_lat, 4) if destination_lat is not None else None,
            round(destination_lng, 4) if destination_lng is not None else None,
        )
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached is not None and (now - cached[0]) < _CACHE_TTL_SECONDS:
                return cached[1]

        payload = {
            "origin": self._waypoint_payload(origin_address, origin_lat, origin_lng),
            "destination": self._waypoint_payload(destination_address, destination_lat, destination_lng),
            "travelMode": "DRIVE",
            "routingPreference": "TRAFFIC_AWARE",
            "units": "IMPERIAL",
        }
        req = urllib.request.Request(
            self.ROUTES_API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": self._api_key,
                "X-Goog-FieldMask": "routes.distanceMeters,routes.duration",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            routes = data.get("routes") if isinstance(data, dict) else None
            if isinstance(routes, list) and routes and isinstance(routes[0], dict):
                first = routes[0]
                dist_m = first.get("distanceMeters")
                dur_s = _parse_google_duration_seconds(first.get("duration"))
                if isinstance(dist_m, (int, float)) and not isinstance(dist_m, bool) and dur_s is not None:
                    miles = round(max(0.0, float(dist_m) / _METERS_PER_MILE), 1)
                    minutes = max(1, int(round(dur_s / 60.0)))
                    result = (miles, minutes)
                    with self._lock:
                        if len(self._cache) >= self._max_cache_entries:
                            self._cache.pop(next(iter(self._cache)))
                        self._cache[cache_key] = (now, result)
                    return result
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError, TypeError) as exc:
            logger.warning("Google Maps Routes API fallback activated type=%s", type(exc).__name__)
        return None

    def build_route(
        self,
        *,
        origin_address: str,
        destination_address: str,
        origin_lat: float | None = None,
        origin_lng: float | None = None,
        destination_lat: float | None = None,
        destination_lng: float | None = None,
    ) -> NavigationRoute:
        clean_origin = _clean_label(origin_address)
        clean_dest = _clean_label(destination_address)
        o_lat = _validate_coord(origin_lat, name="origin_lat", limit=90.0)
        o_lng = _validate_coord(origin_lng, name="origin_lng", limit=180.0)
        d_lat = _validate_coord(destination_lat, name="destination_lat", limit=90.0)
        d_lng = _validate_coord(destination_lng, name="destination_lng", limit=180.0)

        if (o_lat is None) != (o_lng is None):
            raise ValueError("origin_lat and origin_lng must be provided together.")
        if (d_lat is None) != (d_lng is None):
            raise ValueError("destination_lat and destination_lng must be provided together.")
        if not clean_dest and (d_lat is None or d_lng is None):
            raise ValueError("destination_address or destination coordinates are required.")

        origin_param = clean_origin or (_format_coord_pair(o_lat, o_lng) if o_lat is not None and o_lng is not None else "")
        dest_param = clean_dest or (_format_coord_pair(d_lat, d_lng) if d_lat is not None and d_lng is not None else "")

        directions_url = build_google_maps_directions_url(
            origin=origin_param,
            destination=dest_param,
            travel_mode="driving",
        )
        search_url = build_google_maps_search_url(dest_param)

        live_result = self._fetch_live_route(
            origin_address=clean_origin,
            destination_address=clean_dest,
            origin_lat=o_lat,
            origin_lng=o_lng,
            destination_lat=d_lat,
            destination_lng=d_lng,
        )
        if live_result is not None:
            distance_miles, duration_minutes = live_result
            provider = "google_maps_routes"
            live_traffic = True
        else:
            if o_lat is not None and o_lng is not None and d_lat is not None and d_lng is not None:
                straight_miles = haversine_miles(o_lat, o_lng, d_lat, d_lng)
                distance_miles = round(max(0.2, straight_miles * _ROAD_WINDING_FACTOR), 1)
                duration_minutes = max(3, int(round((distance_miles / _AVG_DELIVERY_SPEED_MPH) * 60.0)))
            else:
                distance_miles = 0.0
                duration_minutes = 0
            provider = "google_maps_links_local"
            live_traffic = False

        eta_label = (
            _format_eta_label(distance_miles, duration_minutes, live_traffic=live_traffic)
            if duration_minutes > 0
            else "Open in Google Maps for live ETA"
        )

        return NavigationRoute(
            origin_label=clean_origin or (_format_coord_pair(o_lat, o_lng) if o_lat is not None and o_lng is not None else "Current location"),
            destination_label=dest_param,
            origin_lat=o_lat,
            origin_lng=o_lng,
            destination_lat=d_lat,
            destination_lng=d_lng,
            distance_miles=distance_miles,
            duration_minutes=duration_minutes,
            eta_label=eta_label,
            provider=provider,
            live_traffic_enabled=live_traffic,
            google_maps_directions_url=directions_url,
            google_maps_search_url=search_url,
        )

"""Swappable geocoding & delivery distance adapters with deterministic local dataset."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol, runtime_checkable

from .types import DeliveryEstimate, GeoPoint

logger = logging.getLogger(__name__)

_EARTH_RADIUS_MILES = 3958.7613
_ZIP_DIGITS_RE = re.compile(r"\D+")

# Curated 5-digit ZIP coordinates (Bay Area culinary hubs + major US metros).
_ZIP_COORDS: dict[str, tuple[float, float]] = {
    # San Francisco
    "94102": (37.7793, -122.4193),
    "94103": (37.7726, -122.4099),
    "94104": (37.7915, -122.4018),
    "94105": (37.7897, -122.3942),
    "94107": (37.7652, -122.3965),
    "94108": (37.7929, -122.4079),
    "94109": (37.7929, -122.4212),
    "94110": (37.7486, -122.4184),
    "94111": (37.7990, -122.3984),
    "94114": (37.7587, -122.4350),
    "94115": (37.7859, -122.4373),
    "94117": (37.7694, -122.4470),
    "94118": (37.7823, -122.4637),
    "94121": (37.7782, -122.4950),
    "94122": (37.7597, -122.4836),
    "94123": (37.8005, -122.4383),
    "94124": (37.7305, -122.3886),
    "94133": (37.8059, -122.4099),
    # East Bay / Oakland / Berkeley
    "94601": (37.7760, -122.2180),
    "94607": (37.8065, -122.2977),
    "94608": (37.8350, -122.2870),
    "94609": (37.8330, -122.2620),
    "94610": (37.8122, -122.2423),
    "94611": (37.8260, -122.2080),
    "94612": (37.8105, -122.2712),
    "94702": (37.8648, -122.2866),
    "94703": (37.8644, -122.2740),
    "94704": (37.8669, -122.2586),
    "94705": (37.8603, -122.2414),
    "94709": (37.8794, -122.2654),
    "94710": (37.8673, -122.2980),
    # South Bay & Peninsula
    "94010": (37.5779, -122.3662),
    "94019": (37.4636, -122.4286),
    "94025": (37.4529, -122.1817),
    "94041": (37.3861, -122.0839),
    "94063": (37.4852, -122.2364),
    "94080": (37.6547, -122.4077),
    "94301": (37.4419, -122.1430),
    "94401": (37.5630, -122.3255),
    "95014": (37.3230, -122.0322),
    "95035": (37.4323, -121.8996),
    "95110": (37.3492, -121.9089),
    "95112": (37.3446, -121.8842),
    "95113": (37.3352, -121.8907),
    # North Bay / Wine Country / Farm Belts
    "94558": (38.2975, -122.2869),
    "94559": (38.2975, -122.2869),
    "94574": (38.5052, -122.4694),
    "94901": (37.9735, -122.5311),
    "94941": (37.9060, -122.5450),
    "94952": (38.2324, -122.6367),
    "94965": (37.8591, -122.4853),
    "95401": (38.4404, -122.7141),
    "95448": (38.6105, -122.8692),
    "95472": (38.4021, -122.8239),
    "95476": (38.2919, -122.4580),
    # Central Coast & Valley
    "93901": (36.6777, -121.6555),
    "93940": (36.6002, -121.8947),
    "95060": (36.9741, -122.0308),
    "95076": (36.9102, -121.7569),
    "95616": (38.5449, -121.7405),
    "95814": (38.5816, -121.4944),
    "95816": (38.5734, -121.4660),
    # Major US metros (representative central ZIPs)
    "10001": (40.7506, -73.9972),
    "10013": (40.7209, -74.0007),
    "11201": (40.6955, -73.9890),
    "90012": (34.0614, -118.2385),
    "90021": (34.0342, -118.2400),
    "60607": (41.8744, -87.6517),
    "60642": (41.8998, -87.6537),
    "77002": (29.7568, -95.3657),
    "75201": (32.7876, -96.7994),
    "78701": (30.2711, -97.7437),
    "98101": (47.6101, -122.3344),
    "97209": (45.5270, -122.6845),
    "80202": (39.7525, -104.9995),
    "02116": (42.3490, -71.0785),
    "33131": (25.7663, -80.1918),
    "30303": (33.7537, -84.3895),
    "19103": (39.9511, -75.1726),
    "20001": (38.9121, -77.0190),
    "85004": (33.4484, -112.0740),
    "92101": (32.7157, -117.1611),
    "37201": (36.1627, -86.7816),
    "70112": (29.9511, -90.0715),
    "55401": (44.9860, -93.2683),
}

# Curated (city, state) coordinates.
_CITY_COORDS: dict[tuple[str, str], tuple[float, float]] = {
    ("san francisco", "CA"): (37.7749, -122.4194),
    ("oakland", "CA"): (37.8044, -122.2712),
    ("berkeley", "CA"): (37.8715, -122.2730),
    ("emeryville", "CA"): (37.8313, -122.2852),
    ("alameda", "CA"): (37.7652, -122.2416),
    ("san jose", "CA"): (37.3382, -121.8863),
    ("palo alto", "CA"): (37.4419, -122.1430),
    ("mountain view", "CA"): (37.3861, -122.0839),
    ("sunnyvale", "CA"): (37.3688, -122.0363),
    ("redwood city", "CA"): (37.4852, -122.2364),
    ("menlo park", "CA"): (37.4529, -122.1817),
    ("san mateo", "CA"): (37.5630, -122.3255),
    ("south san francisco", "CA"): (37.6547, -122.4077),
    ("burlingame", "CA"): (37.5779, -122.3662),
    ("half moon bay", "CA"): (37.4636, -122.4286),
    ("fremont", "CA"): (37.5485, -121.9886),
    ("hayward", "CA"): (37.6688, -122.0808),
    ("walnut creek", "CA"): (37.9101, -122.0652),
    ("concord", "CA"): (37.9780, -122.0311),
    ("san rafael", "CA"): (37.9735, -122.5311),
    ("sausalito", "CA"): (37.8591, -122.4853),
    ("mill valley", "CA"): (37.9060, -122.5450),
    ("napa", "CA"): (38.2975, -122.2869),
    ("st helena", "CA"): (38.5052, -122.4694),
    ("sonoma", "CA"): (38.2919, -122.4580),
    ("petaluma", "CA"): (38.2324, -122.6367),
    ("santa rosa", "CA"): (38.4404, -122.7141),
    ("sebastopol", "CA"): (38.4021, -122.8239),
    ("healdsburg", "CA"): (38.6105, -122.8692),
    ("santa cruz", "CA"): (36.9741, -122.0308),
    ("watsonville", "CA"): (36.9102, -121.7569),
    ("salinas", "CA"): (36.6777, -121.6555),
    ("monterey", "CA"): (36.6002, -121.8947),
    ("sacramento", "CA"): (38.5816, -121.4944),
    ("davis", "CA"): (38.5449, -121.7405),
    ("stockton", "CA"): (37.9577, -121.2908),
    ("fresno", "CA"): (36.7378, -119.7871),
    ("los angeles", "CA"): (34.0522, -118.2437),
    ("san diego", "CA"): (32.7157, -117.1611),
    ("new york", "NY"): (40.7128, -74.0060),
    ("brooklyn", "NY"): (40.6782, -73.9442),
    ("chicago", "IL"): (41.8781, -87.6298),
    ("houston", "TX"): (29.7604, -95.3698),
    ("dallas", "TX"): (32.7767, -96.7970),
    ("austin", "TX"): (30.2672, -97.7431),
    ("san antonio", "TX"): (29.4241, -98.4936),
    ("phoenix", "AZ"): (33.4484, -112.0740),
    ("tucson", "AZ"): (32.2226, -110.9747),
    ("philadelphia", "PA"): (39.9526, -75.1652),
    ("pittsburgh", "PA"): (40.4406, -79.9959),
    ("seattle", "WA"): (47.6062, -122.3321),
    ("portland", "OR"): (45.5152, -122.6784),
    ("denver", "CO"): (39.7392, -104.9903),
    ("boston", "MA"): (42.3601, -71.0589),
    ("miami", "FL"): (25.7617, -80.1918),
    ("tampa", "FL"): (27.9506, -82.4572),
    ("orlando", "FL"): (28.5383, -81.3792),
    ("atlanta", "GA"): (33.7490, -84.3880),
    ("washington", "DC"): (38.9072, -77.0369),
    ("baltimore", "MD"): (39.2904, -76.6122),
    ("nashville", "TN"): (36.1627, -86.7816),
    ("new orleans", "LA"): (29.9511, -90.0715),
    ("minneapolis", "MN"): (44.9778, -93.2650),
    ("detroit", "MI"): (42.3314, -83.0458),
    ("cleveland", "OH"): (41.4993, -81.6944),
    ("columbus", "OH"): (39.9612, -82.9988),
    ("indianapolis", "IN"): (39.7684, -86.1581),
    ("milwaukee", "WI"): (43.0389, -87.9065),
    ("las vegas", "NV"): (36.1699, -115.1398),
    ("salt lake city", "UT"): (40.7608, -111.8910),
    ("charlotte", "NC"): (35.2271, -80.8431),
    ("raleigh", "NC"): (35.7796, -78.6382),
    ("kansas city", "MO"): (39.0997, -94.5786),
    ("st louis", "MO"): (38.6270, -90.1994),
    ("albuquerque", "NM"): (35.0844, -106.6504),
    ("omaha", "NE"): (41.2565, -95.9345),
    ("honolulu", "HI"): (21.3069, -157.8583),
}

# Unique city-name fallback map (when state is omitted).
_UNIQUE_CITY_COORDS: dict[str, tuple[float, float]] = {
    city: coords for (city, _state), coords in _CITY_COORDS.items()
}

# 3-digit ZIP prefix centroids.
_ZIP_PREFIX_COORDS: dict[str, tuple[float, float]] = {
    "940": (37.55, -122.27),
    "941": (37.77, -122.42),
    "943": (37.44, -122.14),
    "944": (37.56, -122.32),
    "945": (37.98, -122.15),
    "946": (37.80, -122.27),
    "947": (37.87, -122.27),
    "949": (38.06, -122.58),
    "950": (37.13, -121.95),
    "951": (37.34, -121.89),
    "954": (38.44, -122.71),
    "956": (38.54, -121.74),
    "958": (38.58, -121.49),
    "939": (36.64, -121.78),
    "900": (34.05, -118.24),
    "921": (32.72, -117.16),
    "981": (47.61, -122.33),
    "972": (45.52, -122.68),
    "100": (40.75, -73.99),
    "112": (40.68, -73.95),
    "606": (41.88, -87.64),
    "770": (29.76, -95.37),
    "752": (32.78, -96.80),
    "787": (30.27, -97.74),
    "802": (39.74, -104.99),
    "021": (42.36, -71.06),
    "331": (25.76, -80.19),
    "303": (33.75, -84.39),
    "191": (39.95, -75.17),
    "200": (38.91, -77.04),
    "850": (33.45, -112.07),
    "372": (36.16, -86.78),
    "701": (29.95, -90.07),
    "554": (44.98, -93.27),
}


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in statute miles between two coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    sin_dphi = math.sin(d_phi / 2.0)
    sin_dlam = math.sin(d_lambda / 2.0)
    a = sin_dphi * sin_dphi + math.cos(phi1) * math.cos(phi2) * sin_dlam * sin_dlam
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return _EARTH_RADIUS_MILES * c


def estimate_delivery(
    distance_mi: float,
    service_radius_mi: int,
    base_lead_days: int,
) -> DeliveryEstimate:
    """Estimate service-area eligibility, delivery ETA in days, and display label."""
    safe_distance = max(0.0, float(distance_mi))
    safe_radius = max(0, int(service_radius_mi))
    safe_base = max(0, int(base_lead_days))

    in_service_area = safe_distance <= safe_radius
    if safe_distance <= 25.0:
        transit_extra = 0
    elif safe_distance <= 100.0:
        transit_extra = 1
    else:
        transit_extra = 2 + int(min(3, (safe_distance - 100.0) // 250.0))

    if not in_service_area:
        transit_extra = max(transit_extra, 1)

    eta_days = safe_base + transit_extra
    if safe_base > 0:
        eta_days = max(1, eta_days)

    if not in_service_area:
        label = f"Outside {safe_radius} mi radius (~{eta_days}d extended)"
    elif eta_days == 0:
        label = "Same-day local delivery"
    elif eta_days == 1:
        label = "Next-day delivery"
    else:
        label = f"Est. {eta_days} business days"

    return DeliveryEstimate(
        distance_miles=round(safe_distance, 1),
        in_service_area=in_service_area,
        eta_days=eta_days,
        label=label,
    )


def _normalize_city(city: str) -> str:
    cleaned = re.sub(r"[.,]", "", str(city or "")).strip().lower()
    return re.sub(r"\s+", " ", cleaned)


def _normalize_state(state: str) -> str:
    return str(state or "").strip().upper()[:2]


def _normalize_zip(postal_code: str) -> str:
    digits = _ZIP_DIGITS_RE.sub("", str(postal_code or ""))
    return digits[:5]


def _deterministic_fallback_coords(city: str, state: str, postal_code: str) -> tuple[float, float]:
    key = f"{_normalize_city(city)}|{_normalize_state(state)}|{_normalize_zip(postal_code)}"
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    lat_int = int.from_bytes(digest[0:4], "big")
    lng_int = int.from_bytes(digest[4:8], "big")
    # Continental US bounds (excluding extremes) for plausible fallback coordinates.
    lat = 32.0 + (lat_int / 0xFFFFFFFF) * 14.0
    lng = -123.0 + (lng_int / 0xFFFFFFFF) * 45.0
    return round(lat, 4), round(lng, 4)


@runtime_checkable
class GeocodingAdapter(Protocol):
    """Internal contract implemented by geocoding adapters."""

    def geocode(self, city: str, state: str, postal_code: str) -> GeoPoint: ...

    def distance_miles(self, a: GeoPoint, b: GeoPoint) -> float: ...

    def estimate_delivery(
        self, distance_mi: float, service_radius_mi: int, base_lead_days: int
    ) -> DeliveryEstimate: ...


class LocalGeocodingAdapter:
    """Offline deterministic geocoding using curated Bay Area + US metro coordinates."""

    def geocode(self, city: str, state: str, postal_code: str) -> GeoPoint:
        clean_city = str(city or "").strip()
        norm_city = _normalize_city(clean_city)
        norm_state = _normalize_state(state)
        norm_zip = _normalize_zip(postal_code)

        if len(norm_zip) == 5 and norm_zip in _ZIP_COORDS:
            lat, lng = _ZIP_COORDS[norm_zip]
            source = "local_zip"
        elif (norm_city, norm_state) in _CITY_COORDS:
            lat, lng = _CITY_COORDS[(norm_city, norm_state)]
            source = "local_city"
        elif norm_city in _UNIQUE_CITY_COORDS:
            lat, lng = _UNIQUE_CITY_COORDS[norm_city]
            source = "local_city"
        elif len(norm_zip) >= 3 and norm_zip[:3] in _ZIP_PREFIX_COORDS:
            lat, lng = _ZIP_PREFIX_COORDS[norm_zip[:3]]
            source = "local_zip_prefix"
        else:
            lat, lng = _deterministic_fallback_coords(clean_city, norm_state, norm_zip)
            source = "local_fallback"

        return GeoPoint(
            lat=lat,
            lng=lng,
            city=clean_city,
            state=norm_state,
            postal_code=norm_zip or str(postal_code or "").strip(),
            source=source,
        )

    def distance_miles(self, a: GeoPoint, b: GeoPoint) -> float:
        return haversine_miles(a.lat, a.lng, b.lat, b.lng)

    def estimate_delivery(
        self, distance_mi: float, service_radius_mi: int, base_lead_days: int
    ) -> DeliveryEstimate:
        return estimate_delivery(distance_mi, service_radius_mi, base_lead_days)


class NominatimGeocodingAdapter:
    """Optional live OpenStreetMap Nominatim adapter with fair-use controls & fallback.

    Enforces a descriptive User-Agent header, >=1.0s minimum spacing between live
    requests, bounded in-memory caching, strict timeout, and graceful fallback to
    ``LocalGeocodingAdapter`` on any error or empty result.
    """

    SEARCH_URL = "https://nominatim.openstreetmap.org/search"
    _MIN_INTERVAL_SECONDS = 1.0

    def __init__(
        self,
        *,
        user_agent: str = "PantryBridge/1.0",
        fallback: LocalGeocodingAdapter | None = None,
        timeout_seconds: float = 5.0,
        max_cache_entries: int = 512,
    ) -> None:
        cleaned_ua = str(user_agent or "").strip()
        if not cleaned_ua:
            raise ValueError("Nominatim user_agent must be a non-empty string.")
        self.user_agent = cleaned_ua
        self._fallback = fallback or LocalGeocodingAdapter()
        self._timeout = max(0.5, float(timeout_seconds))
        self._max_cache_entries = max(16, int(max_cache_entries))
        self._cache: dict[tuple[str, str, str], GeoPoint] = {}
        self._lock = threading.Lock()
        self._last_request_at = 0.0

    def geocode(self, city: str, state: str, postal_code: str) -> GeoPoint:
        clean_city = str(city or "").strip()
        norm_city = _normalize_city(clean_city)
        norm_state = _normalize_state(state)
        norm_zip = _normalize_zip(postal_code)
        cache_key = (norm_city, norm_state, norm_zip)

        with self._lock:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return cached

        params = urllib.parse.urlencode(
            {
                "city": clean_city,
                "state": norm_state,
                "postalcode": norm_zip,
                "countrycodes": "us",
                "format": "jsonv2",
                "limit": "1",
            }
        )
        url = f"{self.SEARCH_URL}?{params}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "application/json",
            },
            method="GET",
        )

        # Fair-use throttle: maximum 1 request per second to public Nominatim.
        with self._lock:
            elapsed = time.monotonic() - self._last_request_at
            if elapsed < self._MIN_INTERVAL_SECONDS:
                time.sleep(self._MIN_INTERVAL_SECONDS - elapsed)
            self._last_request_at = time.monotonic()

        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, list) and data:
                    first = data[0]
                    lat = float(first["lat"])
                    lng = float(first["lon"])
                    point = GeoPoint(
                        lat=lat,
                        lng=lng,
                        city=clean_city,
                        state=norm_state,
                        postal_code=norm_zip or str(postal_code or "").strip(),
                        source="nominatim",
                    )
                    with self._lock:
                        if len(self._cache) >= self._max_cache_entries:
                            self._cache.pop(next(iter(self._cache)))
                        self._cache[cache_key] = point
                    return point
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as exc:
            logger.warning("Nominatim geocoding fallback activated type=%s", type(exc).__name__)

        fallback_point = self._fallback.geocode(city, state, postal_code)
        with self._lock:
            if len(self._cache) >= self._max_cache_entries:
                self._cache.pop(next(iter(self._cache)))
            self._cache[cache_key] = fallback_point
        return fallback_point

    def distance_miles(self, a: GeoPoint, b: GeoPoint) -> float:
        return haversine_miles(a.lat, a.lng, b.lat, b.lng)

    def estimate_delivery(
        self, distance_mi: float, service_radius_mi: int, base_lead_days: int
    ) -> DeliveryEstimate:
        return estimate_delivery(distance_mi, service_radius_mi, base_lead_days)

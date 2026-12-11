"""
EnergyMind Tunisia — OpenStreetMap Geometry Source
==================================================
Fetches real building footprints and streets for the anchor neighborhood from
the Overpass API, caches the raw responses, and converts them to GeoJSON that
MapLibre can consume directly.

Everything produced here is genuine survey geometry and is tagged
``geometry_provenance: "real"``. Building *heights* are a separate matter: only
a small minority of OSM buildings carry ``building:levels`` or ``height``, so
the rest are estimated from footprint area and building type. Each feature
records which applied via ``height_source``, and the interface must not present
an estimate as a measurement.

Attribution is mandatory wherever this geometry is displayed: see
``OSM_ATTRIBUTION`` in :mod:`src.geo.config`. The data is ODbL 1.0.

Network use is deliberately modest and cached: one request per layer, reused
from disk on subsequent builds unless ``force=True``.
"""

from __future__ import annotations

import json
import logging
import math
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.geo.config import (
    HEIGHT_SOURCE_ESTIMATED,
    HEIGHT_SOURCE_OSM,
    METRES_PER_DEGREE_LAT,
    OSM_ATTRIBUTION,
    OSM_BBOX,
    OSM_CACHE_DIR,
    PROVENANCE_REAL,
)

logger = logging.getLogger(__name__)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
# Identifies the client to Overpass without disclosing anything about the user.
USER_AGENT = "LAMBOUBA-EnergyMind/1.0 (OSM geometry for a grid-monitoring prototype)"

ROAD_CLASSES = (
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "residential", "unclassified", "living_street", "pedestrian",
)

# Typical storey height in metres for Tunisian low-rise residential stock.
STOREY_HEIGHT_M = 3.2

# Height estimation by building tag: (min_storeys, max_storeys).
_TYPE_STOREYS: Dict[str, Tuple[float, float]] = {
    "apartments": (3.0, 7.0),
    "residential": (2.0, 4.0),
    "house": (1.0, 2.0),
    "hospital": (3.0, 6.0),
    "industrial": (1.0, 2.0),
    "warehouse": (1.0, 2.0),
    "retail": (1.0, 3.0),
    "commercial": (2.0, 5.0),
    "public": (2.0, 4.0),
    "school": (2.0, 3.0),
    "mosque": (1.0, 2.0),
    "yes": (1.0, 4.0),
}


def _bbox_clause(bbox: Tuple[float, float, float, float]) -> str:
    return "{:.6f},{:.6f},{:.6f},{:.6f}".format(*bbox)


def buildings_query(bbox: Tuple[float, float, float, float] = OSM_BBOX) -> str:
    return (
        "[out:json][timeout:90];\n"
        f'(\n  way["building"]({_bbox_clause(bbox)});\n);\n'
        "out geom;\n"
    )


def roads_query(bbox: Tuple[float, float, float, float] = OSM_BBOX) -> str:
    pattern = "|".join(ROAD_CLASSES)
    return (
        "[out:json][timeout:90];\n"
        f'(\n  way["highway"~"^({pattern})$"]({_bbox_clause(bbox)});\n);\n'
        "out geom;\n"
    )


def fetch_overpass(query: str, cache_name: str, force: bool = False) -> Dict[str, Any]:
    """
    Runs an Overpass query, caching the raw response under ``OSM_CACHE_DIR``.

    The cache makes rebuilds offline-capable and keeps load off a free public
    service. Pass ``force=True`` to refresh.
    """
    OSM_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = OSM_CACHE_DIR / cache_name

    if cache_path.exists() and not force:
        logger.info("Using cached Overpass response %s", cache_path.name)
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    logger.info("Querying Overpass for %s ...", cache_name)
    body = urllib.parse.urlencode({"data": query}).encode("utf-8")
    req = urllib.request.Request(
        OVERPASS_URL,
        data=body,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        payload = resp.read().decode("utf-8")

    data = json.loads(payload)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    logger.info("Cached %d elements to %s", len(data.get("elements", [])), cache_path.name)
    return data


# ── Geometry helpers ─────────────────────────────────────────────────────────

def _ring_lonlat(geometry: Sequence[Dict[str, float]]) -> List[List[float]]:
    """Overpass node list -> GeoJSON [lon, lat] ring, explicitly closed."""
    ring = [[float(p["lon"]), float(p["lat"])] for p in geometry]
    if len(ring) >= 2 and ring[0] != ring[-1]:
        ring.append(list(ring[0]))
    return ring


def _signed_area_deg2(ring: Sequence[Sequence[float]]) -> float:
    """
    Shoelace area in squared degrees; sign gives winding direction.

    The ring is wrapped rather than assumed closed. Shoelace is only
    translation-invariant over a closed loop, and these coordinates sit far
    from the origin, so on an unclosed ring the missing segment does not just
    lose a sliver of area — it returns a number orders of magnitude wrong. For
    an already-closed ring the wrap segment has zero length and changes
    nothing.
    """
    total = 0.0
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i][0], ring[i][1]
        x1, y1 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        total += x0 * y1 - x1 * y0
    return total / 2.0


def ensure_ccw(ring: List[List[float]]) -> List[List[float]]:
    """
    RFC 7946 requires a counter-clockwise exterior ring.

    Overpass returns ways in their stored node order, which may be either
    direction, so winding is normalised rather than assumed.
    """
    return ring if _signed_area_deg2(ring) >= 0 else list(reversed(ring))


def ring_area_m2(ring: Sequence[Sequence[float]]) -> float:
    """
    Footprint area in square metres.

    Uses a local equirectangular approximation about the ring's own mean
    latitude. At neighborhood scale (~2 km) the distortion is well under a
    percent, which is ample for deriving a plausible building height.
    """
    if len(ring) < 3:
        return 0.0
    lat0 = sum(p[1] for p in ring) / len(ring)
    mx = METRES_PER_DEGREE_LAT * math.cos(math.radians(lat0))
    my = METRES_PER_DEGREE_LAT
    projected = [[p[0] * mx, p[1] * my] for p in ring]
    return abs(_signed_area_deg2(projected))


def _stable_unit(key: str) -> float:
    """Deterministic value in [0, 1) from a string, for repeatable jitter."""
    h = 2166136261
    for ch in key:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h / 0xFFFFFFFF


def _parse_height_tag(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    try:
        return float(str(raw).strip().split()[0].replace(",", "."))
    except (ValueError, IndexError):
        return None


def estimate_height_m(tags: Dict[str, Any], area_m2: float, osm_id: str) -> Tuple[float, str]:
    """
    Returns ``(height_m, height_source)``.

    Real ``height`` or ``building:levels`` tags win. Otherwise the height is
    derived from footprint area and building type: larger footprints skew
    taller, within a per-type storey band, plus a deterministic per-building
    jitter so a street does not render as a row of identical boxes. Estimates
    are labelled as such and must never be shown as surveyed heights.
    """
    tagged = _parse_height_tag(tags.get("height"))
    if tagged and 2.0 <= tagged <= 300.0:
        return round(tagged, 1), HEIGHT_SOURCE_OSM

    levels = _parse_height_tag(tags.get("building:levels"))
    if levels and 1.0 <= levels <= 80.0:
        return round(levels * STOREY_HEIGHT_M, 1), HEIGHT_SOURCE_OSM

    lo, hi = _TYPE_STOREYS.get(str(tags.get("building", "yes")), _TYPE_STOREYS["yes"])
    # Footprint area drives position within the band: 60 m2 -> bottom,
    # 1200 m2 -> top, clamped.
    span = max(hi - lo, 0.0)
    area_factor = min(max((area_m2 - 60.0) / 1140.0, 0.0), 1.0)
    jitter = (_stable_unit(osm_id) - 0.5) * 0.9
    storeys = lo + span * area_factor + jitter
    storeys = min(max(storeys, 1.0), hi + 1.0)
    return round(storeys * STOREY_HEIGHT_M, 1), HEIGHT_SOURCE_ESTIMATED


# ── Converters ───────────────────────────────────────────────────────────────

def buildings_to_geojson(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Overpass building ways -> GeoJSON Polygon FeatureCollection."""
    features: List[Dict[str, Any]] = []
    skipped = 0

    for el in raw.get("elements", []):
        geom = el.get("geometry")
        if el.get("type") != "way" or not geom:
            skipped += 1
            continue
        ring = _ring_lonlat(geom)
        if len(ring) < 4:
            # Not a valid polygon ring; drop rather than emit broken geometry.
            skipped += 1
            continue
        ring = ensure_ccw(ring)

        tags = el.get("tags", {}) or {}
        osm_id = f"way/{el.get('id')}"
        area = ring_area_m2(ring)
        height, height_source = estimate_height_m(tags, area, osm_id)

        features.append({
            "type": "Feature",
            "id": el.get("id"),
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {
                "osm_id": osm_id,
                "building": tags.get("building", "yes"),
                "name": latin_name(tags),
                "footprint_m2": round(area, 1),
                "height_m": height,
                "height_source": height_source,
                "geometry_provenance": PROVENANCE_REAL,
                "attribution": OSM_ATTRIBUTION,
            },
        })

    if skipped:
        logger.info("Skipped %d building elements without usable ring geometry", skipped)
    return {"type": "FeatureCollection", "features": features}


def latin_name(tags: Dict[str, Any]) -> Optional[str]:
    """The feature's French or English name, or its plain ``name`` only when written in Latin script."""
    for key in ("name:fr", "name:en", "name"):
        value = (tags.get(key) or "").strip()
        if value and all(not ch.isalpha() or unicodedata.name(ch, "").startswith("LATIN") for ch in value):
            return value
    return None


def roads_to_geojson(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Overpass highway ways -> GeoJSON LineString FeatureCollection."""
    features: List[Dict[str, Any]] = []

    for el in raw.get("elements", []):
        geom = el.get("geometry")
        if el.get("type") != "way" or not geom or len(geom) < 2:
            continue
        coords = [[float(p["lon"]), float(p["lat"])] for p in geom]
        tags = el.get("tags", {}) or {}
        features.append({
            "type": "Feature",
            "id": el.get("id"),
            "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {
                "osm_id": f"way/{el.get('id')}",
                "highway": tags.get("highway"),
                "name": latin_name(tags),
                "geometry_provenance": PROVENANCE_REAL,
                "attribution": OSM_ATTRIBUTION,
            },
        })

    return {"type": "FeatureCollection", "features": features}


def building_centroids(buildings: Dict[str, Any]) -> List[Tuple[str, float, float, float]]:
    """
    ``(osm_id, lon, lat, footprint_m2)`` per building.

    Used to snap meters onto real premises instead of leaving them floating in
    the street.
    """
    out: List[Tuple[str, float, float, float]] = []
    for f in buildings.get("features", []):
        ring = f["geometry"]["coordinates"][0]
        pts = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
        if not pts:
            continue
        lon = sum(p[0] for p in pts) / len(pts)
        lat = sum(p[1] for p in pts) / len(pts)
        out.append((
            f["properties"]["osm_id"], lon, lat,
            float(f["properties"].get("footprint_m2") or 0.0),
        ))
    return out

"""
EnergyMind Tunisia — Geographic Configuration
=============================================
The MS212 telemetry dataset carries no coordinates. Its only spatial fields are
``feeder_id`` (which feeder a meter hangs off), ``phase`` (L1/L2/L3) and
``distance_from_transformer_m`` (60-800 m along the feeder trunk) — a
one-dimensional radial electrical topology, not a position on Earth.

This package projects that real topology onto a real place so the network can be
inspected on a map. Two kinds of geometry result, and they are kept clearly
distinguishable everywhere downstream:

``real``
    Building footprints and streets, from OpenStreetMap. Genuine survey data.

``synthetic_from_topology``
    Substation, feeder routes, meter positions and neighborhood boundaries.
    These are *derived deterministically from real electrical attributes* —
    a meter 450 m from the transformer on feeder_02 is placed 450 m along
    feeder_02's route — but the route bearings and the anchor are a modelling
    choice, so no meter position is a surveyed location.

Every exported feature carries ``geometry_provenance`` so the interface can say
which is which, and nothing synthetic is ever presented as a measurement.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Final, Tuple

from src.data.config import PROJECT_ROOT

# ── Anchor ───────────────────────────────────────────────────────────────────
# Sfax, Tunisia. Resolved via OpenStreetMap Nominatim (place/city) rather than
# recalled, so the anchor is traceable to a source:
#   https://nominatim.openstreetmap.org/search?city=Sfax&country=Tunisia
CITY_NAME: Final[str] = "Sfax"
CITY_NAME_LOCAL: Final[str] = "صفاقس"
COUNTRY: Final[str] = "Tunisia"
UTILITY: Final[str] = "STEG"

CITY_CENTER_LAT: Final[float] = 34.7394361
CITY_CENTER_LON: Final[float] = 10.7604024

# The substation anchor for this neighborhood. Offset slightly from the city
# centroid so the feeders fan across a residential quarter rather than the
# medina core.
SUBSTATION_LAT: Final[float] = 34.7394
SUBSTATION_LON: Final[float] = 10.7604

# v5 has two MV/LV substations. S1 is the original anchor; S2 sits about
# 700 m east-north-east of it (bearing 67.5 deg), inside the OSM extract, so
# its six feeders fan over a neighbouring block. A modelling choice, not a
# surveyed STEG asset.
SUBSTATION_ANCHORS: Final[Dict[str, Tuple[float, float]]] = {
    "S1": (SUBSTATION_LON, SUBSTATION_LAT),
    "S2": (10.76747, 34.74182),
}

# Extract window for OSM geometry (south, west, north, east). Roughly 2 x 2 km,
# comfortably covering the 800 m maximum trunk distance in the dataset.
OSM_BBOX: Final[Tuple[float, float, float, float]] = (34.7304, 10.7484, 34.7484, 10.7724)

# Camera framing for the detailed city view.
CITY_VIEW: Final[Dict[str, float]] = {
    "center_lon": SUBSTATION_LON,
    "center_lat": SUBSTATION_LAT,
    "zoom": 15.2,
    "pitch": 55.0,
    "bearing": -17.0,
}

# ── Feeder geometry ──────────────────────────────────────────────────────────
# Compass bearing (degrees clockwise from north) for each feeder trunk. Feeders
# fan out from the substation; a deterministic assignment keeps every rebuild
# identical. Feeders beyond this table are spaced evenly around the circle.
FEEDER_BEARINGS: Final[Dict[str, float]] = {
    "feeder_01": 28.0,
    "feeder_02": 152.0,
    "feeder_03": 265.0,
}

# Lateral offset per phase, in metres, so the three phases on one trunk are
# visually separable instead of colinear.
PHASE_OFFSET_M: Final[Dict[str, float]] = {"L1": -22.0, "L2": 0.0, "L3": 22.0}

# Service drops run from the trunk to the premise; meters are snapped to the
# nearest real building centroid within this radius when one exists.
BUILDING_SNAP_RADIUS_M: Final[float] = 90.0

# ── Provenance vocabulary ────────────────────────────────────────────────────
PROVENANCE_REAL: Final[str] = "real"
PROVENANCE_SYNTHETIC: Final[str] = "synthetic_from_topology"

HEIGHT_SOURCE_OSM: Final[str] = "osm_levels"
HEIGHT_SOURCE_ESTIMATED: Final[str] = "estimated_from_footprint"

# ── Paths ────────────────────────────────────────────────────────────────────
GEO_DIR: Final[Path] = PROJECT_ROOT / "data" / "geo"
OSM_CACHE_DIR: Final[Path] = GEO_DIR / "osm_cache"

BUILDINGS_PATH: Final[Path] = GEO_DIR / "buildings.geojson"
ROADS_PATH: Final[Path] = GEO_DIR / "roads.geojson"
METERS_PATH: Final[Path] = GEO_DIR / "meters.geojson"
FEEDERS_PATH: Final[Path] = GEO_DIR / "feeders.geojson"
NEIGHBORHOODS_PATH: Final[Path] = GEO_DIR / "neighborhoods.geojson"
SUBSTATION_PATH: Final[Path] = GEO_DIR / "substation.geojson"
MANIFEST_PATH: Final[Path] = GEO_DIR / "manifest.json"

# ── Attribution ──────────────────────────────────────────────────────────────
# Required whenever OSM-derived geometry is displayed. ODbL applies to the data.
OSM_ATTRIBUTION: Final[str] = "© OpenStreetMap contributors"
OSM_ATTRIBUTION_URL: Final[str] = "https://www.openstreetmap.org/copyright"
OSM_LICENSE: Final[str] = "ODbL 1.0"

# ── Earth model ──────────────────────────────────────────────────────────────
# WGS84 (EPSG:4326) throughout; GeoJSON requires it and MapLibre expects
# [longitude, latitude] ordering in every API.
CRS: Final[str] = "EPSG:4326"
METRES_PER_DEGREE_LAT: Final[float] = 111_320.0

"""
EnergyMind Tunisia — Topology-to-Geography Projection
=====================================================
Turns the dataset's one-dimensional electrical topology into map geometry.

The projection is deterministic and attribute-driven, so it is reproducible and
inspectable rather than decorative:

* A meter's **distance along its feeder** is its real
  ``distance_from_transformer_m``; it is placed exactly that far from the
  substation along its feeder's trunk.
* Its **feeder** fixes which trunk it sits on, and its **phase** fixes a small
  lateral offset so the three phases are separable instead of colinear.
* It is then **snapped to the nearest real OSM building centroid** within
  ``BUILDING_SNAP_RADIUS_M``, so meters sit on actual premises.
* Its **neighborhood** is the real OSM quarter whose labelled point is nearest.

What is real and what is not:

==============================  ==========================================
Real (OpenStreetMap)            Derived / synthetic
==============================  ==========================================
building footprints             substation position (a modelling choice)
street centrelines              feeder trunk bearings
quarter names and label points  meter positions
                                neighborhood boundary rings
==============================  ==========================================

Neighborhood *boundaries* in particular are derived: OSM carries named quarter
points for Sfax but almost no quarter polygons, so a boundary here is the hull
of the real buildings nearest that quarter's point. It approximates the
quarter's extent and is tagged accordingly; it is not an administrative border.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from src.geo.config import (
    BUILDING_SNAP_RADIUS_M,
    FEEDER_BEARINGS,
    METRES_PER_DEGREE_LAT,
    PHASE_OFFSET_M,
    PROVENANCE_REAL,
    PROVENANCE_SYNTHETIC,
    SUBSTATION_LAT,
    SUBSTATION_LON,
)

PROVENANCE_DERIVED_BOUNDARY = "derived_from_osm_place_points"


# ── Local planar projection ──────────────────────────────────────────────────
# A local equirectangular ("flat earth") frame centred on the substation. Over
# a 2 km neighborhood the error is far below the positional meaning of these
# synthetic placements. Coordinates are emitted as [lon, lat] per GeoJSON.

def metres_per_degree_lon(lat_deg: float) -> float:
    return METRES_PER_DEGREE_LAT * math.cos(math.radians(lat_deg))


def local_to_lonlat(
    east_m: float,
    north_m: float,
    lat0: float = SUBSTATION_LAT,
    lon0: float = SUBSTATION_LON,
) -> List[float]:
    lat = lat0 + north_m / METRES_PER_DEGREE_LAT
    lon = lon0 + east_m / metres_per_degree_lon(lat0)
    return [round(lon, 7), round(lat, 7)]


def lonlat_to_local(
    lon: float,
    lat: float,
    lat0: float = SUBSTATION_LAT,
    lon0: float = SUBSTATION_LON,
) -> Tuple[float, float]:
    east = (lon - lon0) * metres_per_degree_lon(lat0)
    north = (lat - lat0) * METRES_PER_DEGREE_LAT
    return east, north


def distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Planar distance in the local frame; adequate at neighborhood scale."""
    lat0 = (lat1 + lat2) / 2.0
    dx = (lon2 - lon1) * metres_per_degree_lon(lat0)
    dy = (lat2 - lat1) * METRES_PER_DEGREE_LAT
    return math.hypot(dx, dy)


# ── Feeder trunks ────────────────────────────────────────────────────────────

def feeder_bearing(feeder_id: str, all_feeders: Sequence[str]) -> float:
    """
    Compass bearing for a feeder trunk, in degrees clockwise from north.

    Known feeders use the fixed table so the three original feeders always
    render identically; any additional feeder is spaced evenly around the
    circle by its index, keeping larger synthetic networks tidy.
    """
    ordered = sorted(set(all_feeders))
    # The fixed table only applies when the network is exactly the three
    # feeders it was drawn for. Mixing table values with evenly spaced ones on
    # a larger network puts trunks almost on top of each other — on the
    # 12-feeder v4 run, feeder_02's tabled 152 deg lands 2 deg from feeder_06's
    # computed 150 deg, and the two trunks render as one.
    if set(ordered) <= set(FEEDER_BEARINGS) and feeder_id in FEEDER_BEARINGS:
        return FEEDER_BEARINGS[feeder_id]
    idx = ordered.index(feeder_id) if feeder_id in ordered else 0
    return (360.0 / max(len(ordered), 1)) * idx


def trunk_point(bearing_deg: float, distance_m_along: float, lateral_m: float = 0.0,
                origin: Optional[Tuple[float, float]] = None) -> List[float]:
    """
    Point ``distance_m_along`` metres down a trunk, offset ``lateral_m`` to its
    right. Bearing is clockwise from north, so east = sin and north = cos.
    ``origin`` is the trunk's (lon, lat) start; the default is the substation.
    """
    rad = math.radians(bearing_deg)
    east = distance_m_along * math.sin(rad)
    north = distance_m_along * math.cos(rad)
    # Right-hand normal to the bearing.
    perp = math.radians(bearing_deg + 90.0)
    east += lateral_m * math.sin(perp)
    north += lateral_m * math.cos(perp)
    if origin is None:
        return local_to_lonlat(east, north)
    return local_to_lonlat(east, north, lat0=origin[1], lon0=origin[0])


def _substation_of(row: Dict[str, Any], anchors: Optional[Dict[str, Tuple[float, float]]]) -> Optional[str]:
    sid = row.get("substation_id")
    return str(sid) if anchors and sid is not None and str(sid) in anchors else None


def _feeders_by_substation(rows: Sequence[Dict[str, Any]],
                           anchors: Optional[Dict[str, Tuple[float, float]]]) -> Dict[Optional[str], List[str]]:
    """Feeders grouped by their substation (None = the single-substation layout)."""
    out: Dict[Optional[str], set] = {}
    for r in rows:
        out.setdefault(_substation_of(r, anchors), set()).add(str(r["feeder_id"]))
    return {k: sorted(v) for k, v in out.items()}


# ── Convex hull (monotone chain) ─────────────────────────────────────────────

def convex_hull(points: Sequence[Sequence[float]]) -> List[List[float]]:
    """
    Andrew's monotone chain hull, returned counter-clockwise.

    Implemented locally rather than via scipy so that degenerate inputs (fewer
    than three points, or collinear points) return something usable instead of
    raising.
    """
    pts = sorted({(round(p[0], 7), round(p[1], 7)) for p in points})
    if len(pts) < 3:
        return [list(p) for p in pts]

    def cross(o, a, b) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: List[Tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)

    upper: List[Tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)

    hull = lower[:-1] + upper[:-1]
    return [list(p) for p in hull]


def expand_ring(ring: Sequence[Sequence[float]], pad_m: float) -> List[List[float]]:
    """
    Pushes a ring outward from its centroid by roughly ``pad_m`` metres, so a
    boundary clears the buildings it encloses instead of clipping them.
    """
    if len(ring) < 3:
        return [list(p) for p in ring]
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    out: List[List[float]] = []
    for lon, lat in ring:
        d = distance_m(cx, cy, lon, lat)
        if d < 1e-6:
            out.append([lon, lat])
            continue
        scale = (d + pad_m) / d
        out.append([
            round(cx + (lon - cx) * scale, 7),
            round(cy + (lat - cy) * scale, 7),
        ])
    return out


def close_ring(ring: List[List[float]]) -> List[List[float]]:
    if len(ring) >= 3 and ring[0] != ring[-1]:
        ring = ring + [list(ring[0])]
    return ring


# ── Quarters (real OSM names, derived extents) ───────────────────────────────

def quarters_from_osm(
    places_raw: Dict[str, Any],
    bbox: Optional[Tuple[float, float, float, float]] = None,
) -> List[Dict[str, Any]]:
    """
    Extracts named quarter anchors (``place=suburb|quarter|neighbourhood``).

    OSM labels Sfax quarters with points far more often than polygons, so these
    anchors carry the real names and the extent is derived later.
    """
    out: List[Dict[str, Any]] = []
    seen: set = set()

    for el in places_raw.get("elements", []):
        tags = el.get("tags") or {}
        kind = tags.get("place")
        if kind not in {"suburb", "quarter", "neighbourhood"}:
            continue

        if el.get("type") == "node":
            lat, lon = el.get("lat"), el.get("lon")
        elif el.get("geometry"):
            g = el["geometry"]
            lat = sum(p["lat"] for p in g) / len(g)
            lon = sum(p["lon"] for p in g) / len(g)
        else:
            continue
        if lat is None or lon is None:
            continue

        if bbox is not None:
            south, west, north, east = bbox
            if not (south <= lat <= north and west <= lon <= east):
                continue

        name_local = tags.get("name")
        name_latin = tags.get("name:fr") or tags.get("name:en") or name_local
        if not name_latin:
            continue
        key = name_latin.strip().lower()
        if key in seen:
            # OSM sometimes carries duplicate anchors for one quarter.
            continue
        seen.add(key)

        out.append({
            "quarter_id": key.replace(" ", "_"),
            "name": name_latin.strip(),
            "name_local": name_local,
            "place": kind,
            "lon": float(lon),
            "lat": float(lat),
            "osm_id": f"{el.get('type')}/{el.get('id')}",
        })

    out.sort(key=lambda q: q["name"])
    return out


def nearest_quarter(lon: float, lat: float, quarters: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not quarters:
        return None
    return min(quarters, key=lambda q: distance_m(lon, lat, q["lon"], q["lat"]))


# ── Meters ───────────────────────────────────────────────────────────────────

def place_meters(
    registry: Iterable[Dict[str, Any]],
    building_centroids: Sequence[Tuple[str, float, float, float]],
    quarters: Sequence[Dict[str, Any]],
    anchors: Optional[Dict[str, Tuple[float, float]]] = None,
) -> Dict[str, Any]:
    """
    Builds the meter point layer.

    With ``anchors`` (substation id -> (lon, lat)) a meter whose row carries a
    known ``substation_id`` is placed along a trunk starting at its own
    substation, and bearings are spread over that substation's feeders. Rows
    without ``substation_id`` are placed exactly as before.

    ``registry`` rows need ``meter_id``, ``feeder_id``, ``phase``,
    ``distance_from_transformer_m`` and ``household_type``. Each meter is placed
    from its real electrical attributes, then snapped to the nearest unused real
    building within ``BUILDING_SNAP_RADIUS_M``; one building holds one meter so
    premises are not double-booked.
    """
    rows = list(registry)
    feeder_groups = _feeders_by_substation(rows, anchors)
    taken: set = set()
    features: List[Dict[str, Any]] = []

    # Place the longest trunks first so distant meters get first claim on the
    # sparse buildings at the edge of the extract.
    for row in sorted(rows, key=lambda r: -float(r["distance_from_transformer_m"])):
        feeder = str(row["feeder_id"])
        phase = str(row["phase"])
        dist = float(row["distance_from_transformer_m"])
        sid = _substation_of(row, anchors)
        bearing = feeder_bearing(feeder, feeder_groups[sid])
        lateral = PHASE_OFFSET_M.get(phase, 0.0)

        nominal = trunk_point(bearing, dist, lateral, origin=anchors[sid] if sid else None)
        lon, lat = nominal
        snapped_to: Optional[str] = None
        placement = "trunk_offset"

        best: Optional[Tuple[float, str, float, float]] = None
        for osm_id, blon, blat, _area in building_centroids:
            if osm_id in taken:
                continue
            d = distance_m(lon, lat, blon, blat)
            if d <= BUILDING_SNAP_RADIUS_M and (best is None or d < best[0]):
                best = (d, osm_id, blon, blat)
        if best is not None:
            _d, osm_id, blon, blat = best
            taken.add(osm_id)
            lon, lat = round(blon, 7), round(blat, 7)
            snapped_to = osm_id
            placement = "snapped_to_building"

        quarter = nearest_quarter(lon, lat, quarters)

        extra = {}
        if sid:
            dcu = row.get("dcu_id")
            extra = {"substation_id": sid, "segment_id": row.get("segment_id"),
                     "dcu_id": dcu if isinstance(dcu, str) else None}
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {
                "meter_id": row["meter_id"],
                "feeder_id": feeder,
                **extra,
                "phase": phase,
                "distance_from_transformer_m": dist,
                "household_type": row.get("household_type"),
                "comm_channel": row.get("comm_channel"),
                "building_osm_id": snapped_to,
                "quarter_id": quarter["quarter_id"] if quarter else None,
                "quarter_name": quarter["name"] if quarter else None,
                "placement": placement,
                "nominal_position": nominal,
                "geometry_provenance": PROVENANCE_SYNTHETIC,
            },
        })

    features.sort(key=lambda f: f["properties"]["meter_id"])
    return {"type": "FeatureCollection", "features": features}


# ── Feeders and substation ───────────────────────────────────────────────────

def feeder_routes(meters: Dict[str, Any],
                  anchors: Optional[Dict[str, Tuple[float, float]]] = None) -> Dict[str, Any]:
    """
    One LineString per feeder, from its substation out to its furthest meter.

    Densified every 40 m: MapLibre interpolates between vertices in *projected*
    space, so a two-point line would cut a visible chord under globe projection
    instead of following the surface.
    """
    by_feeder: Dict[str, float] = {}
    sub_of: Dict[str, Optional[str]] = {}
    for f in meters.get("features", []):
        p = f["properties"]
        fid = p["feeder_id"]
        by_feeder[fid] = max(by_feeder.get(fid, 0.0), float(p["distance_from_transformer_m"]))
        sub_of[fid] = _substation_of(p, anchors)

    feeders = sorted(by_feeder)
    groups: Dict[Optional[str], List[str]] = {}
    for fid in feeders:
        groups.setdefault(sub_of[fid], []).append(fid)
    features: List[Dict[str, Any]] = []
    for fid in feeders:
        sid = sub_of[fid]
        origin = anchors[sid] if sid else None
        reach = by_feeder[fid] + 40.0
        bearing = feeder_bearing(fid, groups[sid])
        step = 40.0
        coords = []
        d = 0.0
        while d < reach:
            coords.append(trunk_point(bearing, d, origin=origin))
            d += step
        coords.append(trunk_point(bearing, reach, origin=origin))

        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {
                "feeder_id": fid,
                **({"substation_id": sid} if sid else {}),
                "bearing_deg": bearing,
                "trunk_length_m": round(reach, 1),
                "meter_count": sum(
                    1 for f in meters["features"] if f["properties"]["feeder_id"] == fid
                ),
                "geometry_provenance": PROVENANCE_SYNTHETIC,
            },
        })

    return {"type": "FeatureCollection", "features": features}


def substation_features(anchors: Optional[Dict[str, Tuple[float, float]]] = None) -> Dict[str, Any]:
    """One point per substation; without ``anchors`` the single v3/v4 substation."""
    note = "Anchor for the synthetic feeder layout; not a surveyed STEG asset."
    if not anchors:
        return {
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [SUBSTATION_LON, SUBSTATION_LAT]},
                "properties": {
                    "name": "MV/LV Distribution Substation",
                    "asset_type": "substation",
                    "geometry_provenance": PROVENANCE_SYNTHETIC,
                    "note": note,
                },
            }],
        }
    return {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {
                "name": f"MV/LV Distribution Substation {sid}",
                "substation_id": sid,
                "asset_type": "substation",
                "geometry_provenance": PROVENANCE_SYNTHETIC,
                "note": note,
            },
        } for sid, (lon, lat) in sorted(anchors.items())],
    }


def substation_feature() -> Dict[str, Any]:
    """The single v3/v4 substation (kept for callers that predate v5)."""
    return substation_features(None)


def neighborhood_polygons(
    meters: Dict[str, Any],
    quarters: Sequence[Dict[str, Any]],
    building_centroids: Sequence[Tuple[str, float, float, float]],
    pad_m: float = 60.0,
    min_buildings: int = 8,
) -> Dict[str, Any]:
    """
    One boundary per quarter that actually holds meters.

    The ring is the padded convex hull of the real buildings nearest that
    quarter's labelled point, restricted to quarters where meters were placed.
    The name is real; the ring is an approximation of extent and is tagged
    ``derived_from_osm_place_points``.
    """
    meters_by_quarter: Dict[str, List[Dict[str, Any]]] = {}
    for f in meters.get("features", []):
        qid = f["properties"].get("quarter_id")
        if qid:
            meters_by_quarter.setdefault(qid, []).append(f)

    buildings_by_quarter: Dict[str, List[List[float]]] = {}
    for _osm_id, blon, blat, _area in building_centroids:
        q = nearest_quarter(blon, blat, quarters)
        if q is not None:
            buildings_by_quarter.setdefault(q["quarter_id"], []).append([blon, blat])

    features: List[Dict[str, Any]] = []
    for q in quarters:
        qid = q["quarter_id"]
        meter_feats = meters_by_quarter.get(qid, [])
        if not meter_feats:
            continue

        pts = buildings_by_quarter.get(qid, [])
        if len(pts) < min_buildings:
            # Too little real structure to outline; fall back to the meters.
            pts = [f["geometry"]["coordinates"] for f in meter_feats]
        ring = close_ring(expand_ring(convex_hull(pts), pad_m))
        if len(ring) < 4:
            continue

        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {
                "quarter_id": qid,
                "name": q["name"],
                "name_local": q["name_local"],
                "place": q["place"],
                "osm_id": q["osm_id"],
                "label_lon": q["lon"],
                "label_lat": q["lat"],
                "meter_count": len(meter_feats),
                "building_count": len(buildings_by_quarter.get(qid, [])),
                "feeders": sorted({f["properties"]["feeder_id"] for f in meter_feats}),
                "name_provenance": PROVENANCE_REAL,
                "geometry_provenance": PROVENANCE_DERIVED_BOUNDARY,
            },
        })

    return {"type": "FeatureCollection", "features": features}

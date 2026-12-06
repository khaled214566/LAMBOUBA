"""
Tests for the topology-to-geography projection.

These cover the properties the map depends on and that are easy to break
silently: metre distances must survive the round trip through lon/lat, rings
must obey RFC 7946, a meter must never be snapped onto a building that already
holds one, and every emitted feature must carry a provenance tag so the UI can
never present a derived position as a survey.
"""

from __future__ import annotations

import math

import pytest

from src.geo import placement as P
from src.geo.config import (
    BUILDING_SNAP_RADIUS_M,
    PHASE_OFFSET_M,
    PROVENANCE_SYNTHETIC,
    SUBSTATION_LAT,
    SUBSTATION_LON,
)


# ── Local projection ─────────────────────────────────────────────────────────

def test_local_frame_origin_is_the_substation():
    lon, lat = P.local_to_lonlat(0.0, 0.0)
    assert lon == pytest.approx(SUBSTATION_LON, abs=1e-9)
    assert lat == pytest.approx(SUBSTATION_LAT, abs=1e-9)


@pytest.mark.parametrize("east,north", [(0, 500), (500, 0), (-320, 210), (1200, -800)])
def test_local_round_trip_preserves_metres(east, north):
    lon, lat = P.local_to_lonlat(east, north)
    back_e, back_n = P.lonlat_to_local(lon, lat)
    assert back_e == pytest.approx(east, abs=0.5)
    assert back_n == pytest.approx(north, abs=0.5)


def test_distance_matches_the_offset_used_to_build_the_point():
    lon, lat = P.local_to_lonlat(300.0, 400.0)      # 3-4-5 triangle
    d = P.distance_m(SUBSTATION_LON, SUBSTATION_LAT, lon, lat)
    assert d == pytest.approx(500.0, rel=1e-3)


# ── Trunk geometry ───────────────────────────────────────────────────────────

def test_bearing_zero_goes_due_north():
    lon, lat = P.trunk_point(0.0, 250.0)
    assert lon == pytest.approx(SUBSTATION_LON, abs=1e-6)
    assert lat > SUBSTATION_LAT


def test_bearing_ninety_goes_due_east():
    lon, lat = P.trunk_point(90.0, 250.0)
    assert lat == pytest.approx(SUBSTATION_LAT, abs=1e-6)
    assert lon > SUBSTATION_LON


def test_trunk_point_is_exactly_the_requested_distance_away():
    for bearing in (0, 37, 128, 265, 310):
        lon, lat = P.trunk_point(bearing, 800.0)
        assert P.distance_m(SUBSTATION_LON, SUBSTATION_LAT, lon, lat) == pytest.approx(800.0, rel=1e-3)


def test_lateral_offset_is_perpendicular_to_the_trunk():
    """A phase offset must move the meter sideways, not along the feeder."""
    on_axis = P.trunk_point(45.0, 600.0, 0.0)
    offset = P.trunk_point(45.0, 600.0, 30.0)
    sideways = P.distance_m(*on_axis, *offset)
    assert sideways == pytest.approx(30.0, rel=1e-2)
    # ...and the along-trunk distance is unchanged to within the offset's own
    # second-order contribution.
    d0 = P.distance_m(SUBSTATION_LON, SUBSTATION_LAT, *on_axis)
    d1 = P.distance_m(SUBSTATION_LON, SUBSTATION_LAT, *offset)
    assert d1 == pytest.approx(math.hypot(d0, 30.0), rel=1e-3)


def test_phase_offsets_separate_the_three_phases():
    pts = {ph: P.trunk_point(90.0, 400.0, off) for ph, off in PHASE_OFFSET_M.items()}
    assert len({tuple(p) for p in pts.values()}) == len(PHASE_OFFSET_M)


def test_the_three_original_feeders_keep_their_tabled_bearings():
    three = ["feeder_01", "feeder_02", "feeder_03"]
    assert [P.feeder_bearing(f, three) for f in three] == [28.0, 152.0, 265.0]


def test_a_larger_network_ignores_the_table_and_spaces_evenly():
    """
    Mixing tabled and computed bearings collides: on a 12-feeder network
    feeder_02's tabled 152 deg sits 2 deg from feeder_06's computed 150 deg.
    """
    twelve = [f"feeder_{i:02d}" for i in range(1, 13)]
    bearings = sorted(P.feeder_bearing(f, twelve) for f in twelve)
    assert len(set(bearings)) == 12
    gaps = [b - a for a, b in zip(bearings, bearings[1:])]
    assert min(gaps) == pytest.approx(30.0)


def test_unknown_feeders_are_spread_around_the_circle():
    feeders = [f"feeder_{i:02d}" for i in range(1, 9)]
    bearings = {f: P.feeder_bearing(f, feeders) for f in feeders}
    assert len(set(bearings.values())) == len(feeders)
    assert all(0.0 <= b < 360.0 for b in bearings.values())


# ── Hulls and rings ──────────────────────────────────────────────────────────

def test_hull_of_a_square_is_counter_clockwise():
    square = [[0, 0], [1, 0], [1, 1], [0, 1], [0.5, 0.5]]
    hull = P.convex_hull(square)
    assert len(hull) == 4
    area = 0.0
    for (x1, y1), (x2, y2) in zip(hull, hull[1:] + hull[:1]):
        area += x1 * y2 - x2 * y1
    assert area > 0, "exterior rings must wind counter-clockwise (RFC 7946)"


@pytest.mark.parametrize("pts", [[], [[0, 0]], [[0, 0], [1, 1]], [[0, 0], [1, 1], [2, 2]]])
def test_degenerate_hulls_do_not_raise(pts):
    """scipy raises on collinear input; this implementation must not."""
    P.convex_hull(pts)


def test_close_ring_is_idempotent():
    ring = [[0, 0], [1, 0], [1, 1]]
    once = P.close_ring(list(ring))
    twice = P.close_ring(list(once))
    assert once[0] == once[-1]
    assert once == twice


def test_expand_ring_grows_the_extent():
    ring = [P.local_to_lonlat(e, n) for e, n in [(0, 0), (200, 0), (200, 200), (0, 200)]]
    grown = P.expand_ring(ring, 50.0)
    def spread(r):
        return max(p[0] for p in r) - min(p[0] for p in r)
    assert spread(grown) > spread(ring)


# ── Quarters ─────────────────────────────────────────────────────────────────

RAW_PLACES = {
    "elements": [
        {"type": "node", "id": 1, "lat": 34.7430, "lon": 10.7607,
         "tags": {"place": "suburb", "name": "حي الزيتونة", "name:fr": "Cité Ezzitouna"}},
        {"type": "node", "id": 2, "lat": 34.7350, "lon": 10.7550,
         "tags": {"place": "quarter", "name": "Sfax El Jadida"}},
        # Duplicate anchor for the same quarter — OSM has these.
        {"type": "node", "id": 3, "lat": 34.7352, "lon": 10.7551,
         "tags": {"place": "neighbourhood", "name": "sfax el jadida"}},
        # Not a place we care about.
        {"type": "node", "id": 4, "lat": 34.7400, "lon": 10.7600,
         "tags": {"place": "city", "name": "Sfax"}},
        # Outside the bbox.
        {"type": "node", "id": 5, "lat": 35.9000, "lon": 10.7600,
         "tags": {"place": "suburb", "name": "Far Away"}},
    ]
}
BBOX = (34.7304, 10.7484, 34.7484, 10.7724)


def test_quarters_keep_real_names_and_drop_duplicates_and_non_quarters():
    qs = P.quarters_from_osm(RAW_PLACES, bbox=BBOX)
    names = [q["name"] for q in qs]
    assert names == ["Cité Ezzitouna", "Sfax El Jadida"]
    assert all(q["osm_id"].startswith("node/") for q in qs)


def test_quarters_prefer_a_latin_name_but_keep_the_local_one():
    q = P.quarters_from_osm(RAW_PLACES, bbox=BBOX)[0]
    assert q["name"] == "Cité Ezzitouna"
    assert q["name_local"] == "حي الزيتونة"


def test_bbox_filter_excludes_distant_anchors():
    assert all(q["name"] != "Far Away" for q in P.quarters_from_osm(RAW_PLACES, bbox=BBOX))


def test_nearest_quarter_picks_the_closer_anchor():
    qs = P.quarters_from_osm(RAW_PLACES, bbox=BBOX)
    near_ezz = P.nearest_quarter(10.7607, 34.7428, qs)
    assert near_ezz["name"] == "Cité Ezzitouna"


def test_nearest_quarter_of_nothing_is_none():
    assert P.nearest_quarter(10.0, 34.0, []) is None


# ── Meter placement ──────────────────────────────────────────────────────────

def registry(n=4, feeder="feeder_01"):
    return [
        {
            "meter_id": f"MS212-TN-{i:04d}",
            "feeder_id": feeder,
            "phase": ["L1", "L2", "L3"][i % 3],
            "distance_from_transformer_m": 100.0 * (i + 1),
            "household_type": "small_flat",
            "comm_channel": "G3-PLC",
        }
        for i in range(n)
    ]


def test_meters_without_nearby_buildings_stay_on_the_trunk():
    out = P.place_meters(registry(3), building_centroids=[], quarters=[])
    assert len(out["features"]) == 3
    for f in out["features"]:
        p = f["properties"]
        assert p["placement"] == "trunk_offset"
        assert p["building_osm_id"] is None
        assert f["geometry"]["coordinates"] == p["nominal_position"]


def test_meter_snaps_to_a_building_inside_the_radius():
    rows = registry(1)
    bearing = P.feeder_bearing("feeder_01", ["feeder_01"])
    lateral = PHASE_OFFSET_M.get("L1", 0.0)
    nominal = P.trunk_point(bearing, 100.0, lateral)
    # A centroid a few metres from where the meter would otherwise land.
    e, n = P.lonlat_to_local(*nominal)
    near = P.local_to_lonlat(e + 10.0, n + 10.0)

    out = P.place_meters(rows, [("way/1", near[0], near[1], 120.0)], [])
    p = out["features"][0]["properties"]
    assert p["placement"] == "snapped_to_building"
    assert p["building_osm_id"] == "way/1"
    assert out["features"][0]["geometry"]["coordinates"] == [round(near[0], 7), round(near[1], 7)]


def test_building_further_than_the_snap_radius_is_ignored():
    rows = registry(1)
    nominal = P.trunk_point(P.feeder_bearing("feeder_01", ["feeder_01"]), 100.0,
                            PHASE_OFFSET_M.get("L1", 0.0))
    e, n = P.lonlat_to_local(*nominal)
    far = P.local_to_lonlat(e + BUILDING_SNAP_RADIUS_M * 3, n)

    out = P.place_meters(rows, [("way/1", far[0], far[1], 120.0)], [])
    assert out["features"][0]["properties"]["placement"] == "trunk_offset"


def test_one_building_never_holds_two_meters():
    """Premises must not be double-booked, however crowded the trunk is."""
    rows = registry(4)
    nominal = P.trunk_point(P.feeder_bearing("feeder_01", ["feeder_01"]), 250.0, 0.0)
    e, n = P.lonlat_to_local(*nominal)
    # Four candidate buildings, all within reach of several meters.
    centroids = [
        ("way/%d" % i, *P.local_to_lonlat(e + 5 * i, n + 5 * i), 100.0)
        for i in range(4)
    ]
    out = P.place_meters(rows, centroids, [])
    used = [f["properties"]["building_osm_id"] for f in out["features"]
            if f["properties"]["building_osm_id"]]
    assert len(used) == len(set(used))


def test_placement_is_deterministic():
    rows = registry(5)
    centroids = [("way/%d" % i, *P.local_to_lonlat(100.0 * i, 20.0 * i), 90.0) for i in range(6)]
    a = P.place_meters(rows, centroids, [])
    b = P.place_meters(rows, centroids, [])
    assert a == b


def test_meter_features_are_sorted_and_tagged_as_derived():
    out = P.place_meters(registry(5), [], [])
    ids = [f["properties"]["meter_id"] for f in out["features"]]
    assert ids == sorted(ids)
    assert all(f["properties"]["geometry_provenance"] == PROVENANCE_SYNTHETIC
               for f in out["features"])


def test_quarter_is_attached_from_the_real_osm_anchors():
    qs = P.quarters_from_osm(RAW_PLACES, bbox=BBOX)
    out = P.place_meters(registry(3), [], qs)
    for f in out["features"]:
        assert f["properties"]["quarter_id"] in {q["quarter_id"] for q in qs}


# ── Feeders and substation ───────────────────────────────────────────────────

def test_feeder_route_is_densified_not_a_two_point_chord():
    meters = P.place_meters(registry(4), [], [])
    routes = P.feeder_routes(meters)
    line = routes["features"][0]
    coords = line["geometry"]["coordinates"]
    assert len(coords) > 2, "a straight two-point line cuts a chord under globe projection"
    # Consecutive vertices no more than the densification step apart.
    for a, b in zip(coords, coords[1:]):
        assert P.distance_m(*a, *b) <= 45.0


def test_feeder_route_starts_at_the_substation_and_reaches_the_last_meter():
    meters = P.place_meters(registry(4), [], [])
    line = routes_first(P.feeder_routes(meters))
    start = line["geometry"]["coordinates"][0]
    end = line["geometry"]["coordinates"][-1]
    assert P.distance_m(*start, SUBSTATION_LON, SUBSTATION_LAT) < 1.0
    # The trunk runs one densification step past the furthest meter (400 m)
    # so the last meter is not sitting on the line's endpoint.
    assert P.distance_m(SUBSTATION_LON, SUBSTATION_LAT, *end) == pytest.approx(440.0, rel=0.02)
    assert line["properties"]["trunk_length_m"] == pytest.approx(440.0, rel=0.02)


def routes_first(fc):
    return fc["features"][0]


def test_substation_declares_that_it_is_not_a_surveyed_asset():
    f = P.substation_feature()["features"][0]
    assert f["geometry"]["coordinates"] == [SUBSTATION_LON, SUBSTATION_LAT]
    assert f["properties"]["geometry_provenance"] == PROVENANCE_SYNTHETIC
    assert "note" in f["properties"]


# ── Neighborhood polygons ────────────────────────────────────────────────────

def test_neighborhood_rings_are_closed_and_counter_clockwise():
    qs = P.quarters_from_osm(RAW_PLACES, bbox=BBOX)
    meters = P.place_meters(registry(6), [], qs)
    centroids = [
        ("way/%d" % i, *P.local_to_lonlat(80.0 * (i % 5), 60.0 * (i // 5)), 100.0)
        for i in range(20)
    ]
    fc = P.neighborhood_polygons(meters, qs, centroids)

    for f in fc["features"]:
        ring = f["geometry"]["coordinates"][0]
        assert ring[0] == ring[-1], "GeoJSON rings must be closed"
        area = 0.0
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            area += x1 * y2 - x2 * y1
        assert area > 0, "exterior rings must wind counter-clockwise"


def test_neighborhood_polygons_are_labelled_as_derived():
    qs = P.quarters_from_osm(RAW_PLACES, bbox=BBOX)
    meters = P.place_meters(registry(6), [], qs)
    centroids = [("way/%d" % i, *P.local_to_lonlat(80.0 * i, 40.0 * i), 100.0) for i in range(12)]
    fc = P.neighborhood_polygons(meters, qs, centroids)
    for f in fc["features"]:
        assert f["properties"]["geometry_provenance"] == P.PROVENANCE_DERIVED_BOUNDARY
        assert f["properties"]["name_provenance"] == "real"


def test_quarters_with_no_meters_are_not_emitted_as_coverage():
    """A quarter nobody meters must not appear as if the network served it."""
    qs = P.quarters_from_osm(RAW_PLACES, bbox=BBOX)
    meters = {"type": "FeatureCollection", "features": []}
    fc = P.neighborhood_polygons(meters, qs, [])
    assert all(f["properties"]["meter_count"] > 0 for f in fc["features"])


# ── v5: two substations ─────────────────────────────────────────────────────
from src.geo.config import OSM_BBOX, SUBSTATION_ANCHORS  # noqa: E402


def _two_substation_registry():
    rows = []
    for s, sid in enumerate(("S1", "S2")):
        for f in range(6):
            fid = f"feeder_{s * 6 + f + 1:02d}"
            for i in range(2):
                rows.append({"meter_id": f"MS212-TN-{len(rows):04d}", "feeder_id": fid, "substation_id": sid,
                             "phase": "L1", "distance_from_transformer_m": 150.0 * (i + 1),
                             "household_type": "small_flat", "comm_channel": "G3-PLC"})
    return rows


def test_s2_anchor_is_inside_the_bbox_and_about_700m_away():
    (lon1, lat1), (lon2, lat2) = SUBSTATION_ANCHORS["S1"], SUBSTATION_ANCHORS["S2"]
    south, west, north, east = OSM_BBOX
    assert south < lat2 < north and west < lon2 < east
    assert 600 < P.distance_m(lon1, lat1, lon2, lat2) < 800 and lon2 > lon1 and lat2 > lat1


def test_feeder_routes_start_at_own_substation():
    meters = P.place_meters(_two_substation_registry(), [], [], anchors=SUBSTATION_ANCHORS)
    routes = P.feeder_routes(meters, anchors=SUBSTATION_ANCHORS)
    assert len(routes["features"]) == 12
    for f in routes["features"]:
        sid = f["properties"]["substation_id"]
        start = f["geometry"]["coordinates"][0]
        assert P.distance_m(*start, *SUBSTATION_ANCHORS[sid]) < 1.0
    # Bearings spread over each substation's own six feeders.
    s2 = sorted(f["properties"]["bearing_deg"] for f in routes["features"] if f["properties"]["substation_id"] == "S2")
    assert s2 == [0.0, 60.0, 120.0, 180.0, 240.0, 300.0]
    # Meters sit at their distance from their own substation.
    for m in meters["features"]:
        p = m["properties"]
        d = P.distance_m(*m["geometry"]["coordinates"], *SUBSTATION_ANCHORS[p["substation_id"]])
        assert d == pytest.approx(p["distance_from_transformer_m"], abs=2.0)
    subs = P.substation_features(SUBSTATION_ANCHORS)
    assert {f["properties"]["substation_id"] for f in subs["features"]} == {"S1", "S2"}


def test_v4_registry_without_substation_id_unchanged():
    rows = [{"meter_id": f"MS212-TN-{i:04d}", "feeder_id": f"feeder_{i % 12 + 1:02d}", "phase": "L2",
             "distance_from_transformer_m": 100.0 + 7 * i, "household_type": "villa", "comm_channel": "G3-PLC"}
            for i in range(36)]
    before_m = P.place_meters(rows, [], [])
    before_r = P.feeder_routes(before_m)
    after_m = P.place_meters(rows, [], [], anchors=SUBSTATION_ANCHORS)
    after_r = P.feeder_routes(after_m, anchors=SUBSTATION_ANCHORS)
    assert before_m == after_m and before_r == after_r
    assert "substation_id" not in before_m["features"][0]["properties"]
    assert P.substation_feature() == P.substation_features(None)


def test_nan_dcu_becomes_null():
    rows = _two_substation_registry()
    rows[0]["dcu_id"] = float("nan")
    rows[1]["dcu_id"] = "DCU-01"
    out = P.place_meters(rows, [], [], anchors=SUBSTATION_ANCHORS)
    import json as _json
    _json.dumps(out, allow_nan=False)
    by_id = {f["properties"]["meter_id"]: f["properties"] for f in out["features"]}
    assert by_id[rows[0]["meter_id"]]["dcu_id"] is None and by_id[rows[1]["meter_id"]]["dcu_id"] == "DCU-01"

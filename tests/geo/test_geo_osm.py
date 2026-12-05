"""
Tests for the OSM ingest: ring orientation, area, and building heights.

The height rule is the one piece of this layer that invents a number, so it is
tested hardest: a real tag must always win, an estimate must be repeatable for
the same building, and the source must be reported truthfully so the inspector
can say which it is.
"""

from __future__ import annotations

import pytest

from src.geo import osm as O
from src.geo.config import HEIGHT_SOURCE_ESTIMATED, HEIGHT_SOURCE_OSM, PROVENANCE_REAL


# ── Rings ────────────────────────────────────────────────────────────────────

CW_SQUARE = [[10.76, 34.74], [10.76, 34.741], [10.761, 34.741], [10.761, 34.74]]
CCW_SQUARE = list(reversed(CW_SQUARE))


def signed_area(ring):
    a = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        a += x1 * y2 - x2 * y1
    return a


def test_clockwise_ring_is_flipped():
    assert signed_area(CW_SQUARE) < 0
    assert signed_area(O.ensure_ccw(list(CW_SQUARE))) > 0


def test_counter_clockwise_ring_is_left_alone():
    assert O.ensure_ccw(list(CCW_SQUARE)) == CCW_SQUARE


def test_ring_area_is_in_square_metres():
    # 0.001 deg of latitude is ~111 m; the square is ~111 m x ~91 m at 34.74 N.
    area = O.ring_area_m2(CCW_SQUARE)
    assert 8_000 < area < 12_000


def test_ring_area_ignores_winding():
    assert O.ring_area_m2(CW_SQUARE) == pytest.approx(O.ring_area_m2(CCW_SQUARE))


# ── Heights ──────────────────────────────────────────────────────────────────

def test_an_explicit_height_tag_wins():
    h, src = O.estimate_height_m({"height": "18"}, 200.0, "way/1")
    assert h == pytest.approx(18.0)
    assert src == HEIGHT_SOURCE_OSM


def test_a_height_tag_with_units_is_parsed():
    h, src = O.estimate_height_m({"height": "12 m"}, 200.0, "way/1")
    assert h == pytest.approx(12.0)
    assert src == HEIGHT_SOURCE_OSM


def test_building_levels_are_converted_to_metres():
    h, src = O.estimate_height_m({"building:levels": "4"}, 200.0, "way/1")
    assert src == HEIGHT_SOURCE_OSM
    assert 10.0 <= h <= 16.0, "four storeys should land in a plausible band"


def test_a_nonsense_height_tag_falls_back_to_an_estimate():
    h, src = O.estimate_height_m({"height": "tall"}, 200.0, "way/1")
    assert src == HEIGHT_SOURCE_ESTIMATED
    assert h > 0


def test_an_untagged_building_is_estimated_and_says_so():
    h, src = O.estimate_height_m({"building": "yes"}, 200.0, "way/1")
    assert src == HEIGHT_SOURCE_ESTIMATED
    assert h > 0


def test_estimates_are_stable_for_the_same_building():
    a = O.estimate_height_m({"building": "yes"}, 200.0, "way/42")
    b = O.estimate_height_m({"building": "yes"}, 200.0, "way/42")
    assert a == b


def test_estimates_differ_between_buildings():
    """Identical heights everywhere would read as a rendering bug, not a city."""
    # Same footprint, different buildings: the per-building jitter alone must
    # break the tie.
    same_area = {O.estimate_height_m({"building": "yes"}, 200.0, f"way/{i}")[0]
                 for i in range(50)}
    assert len(same_area) >= 5
    # Across a realistic spread of footprints the variation is much wider.
    mixed = {O.estimate_height_m({"building": "yes"}, 40.0 + 25 * i, f"way/{i}")[0]
             for i in range(200)}
    assert len(mixed) > 40


def test_larger_footprints_are_not_shorter_on_average():
    small = [O.estimate_height_m({"building": "house"}, 60.0, f"way/{i}")[0] for i in range(40)]
    large = [O.estimate_height_m({"building": "apartments"}, 1500.0, f"way/{i}")[0] for i in range(40)]
    assert sum(large) / len(large) > sum(small) / len(small)


def test_heights_stay_inside_a_plausible_range():
    for i in range(200):
        h, _ = O.estimate_height_m({"building": "yes"}, 10.0 + i * 40, f"way/{i}")
        assert 2.5 <= h <= 60.0


# ── GeoJSON assembly ─────────────────────────────────────────────────────────

RAW_BUILDINGS = {
    "elements": [
        {
            "type": "way", "id": 1,
            "tags": {"building": "apartments", "building:levels": "5", "name": "Résidence"},
            "geometry": [{"lat": y, "lon": x} for x, y in CW_SQUARE] + [{"lat": CW_SQUARE[0][1], "lon": CW_SQUARE[0][0]}],
        },
        {
            "type": "way", "id": 2,
            "tags": {"building": "yes"},
            "geometry": [{"lat": y, "lon": x} for x, y in CCW_SQUARE],
        },
        # Degenerate: too few points to be a polygon.
        {"type": "way", "id": 3, "tags": {"building": "yes"},
         "geometry": [{"lat": 34.74, "lon": 10.76}, {"lat": 34.741, "lon": 10.76}]},
    ]
}


def test_buildings_become_closed_counter_clockwise_polygons():
    fc = O.buildings_to_geojson(RAW_BUILDINGS)
    assert len(fc["features"]) == 2, "the degenerate way must be dropped, not emitted broken"
    for f in fc["features"]:
        ring = f["geometry"]["coordinates"][0]
        assert ring[0] == ring[-1]
        assert signed_area(ring[:-1]) > 0


def test_every_building_carries_provenance_and_attribution():
    for f in O.buildings_to_geojson(RAW_BUILDINGS)["features"]:
        p = f["properties"]
        assert p["geometry_provenance"] == PROVENANCE_REAL
        assert "OpenStreetMap" in p["attribution"]
        assert p["height_source"] in {HEIGHT_SOURCE_OSM, HEIGHT_SOURCE_ESTIMATED}
        assert p["height_m"] > 0


def test_building_centroids_are_inside_their_own_footprints():
    fc = O.buildings_to_geojson(RAW_BUILDINGS)
    for osm_id, lon, lat, area in O.building_centroids(fc):
        ring = next(f for f in fc["features"] if f["properties"]["osm_id"] == osm_id)
        xs = [c[0] for c in ring["geometry"]["coordinates"][0]]
        ys = [c[1] for c in ring["geometry"]["coordinates"][0]]
        assert min(xs) <= lon <= max(xs)
        assert min(ys) <= lat <= max(ys)
        assert area > 0


def test_overpass_queries_are_scoped_to_the_bbox():
    bbox = (34.73, 10.74, 34.75, 10.78)
    for q in (O.buildings_query(bbox), O.roads_query(bbox)):
        assert "34.730000,10.740000,34.750000,10.780000" in q.replace(" ", "")
        assert "out" in q

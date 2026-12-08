"""
EnergyMind Tunisia — Geographic Build
=====================================
Assembles every map layer into ``data/geo/`` as GeoJSON plus a provenance
manifest::

    python -m src.geo.build                  # reuse cached OSM, rebuild layers
    python -m src.geo.build --refresh-osm    # re-query Overpass
    python -m src.geo.build --no-status      # geometry only, no detector needed

Outputs
-------
``buildings.geojson``      real OSM footprints with height + height_source
``roads.geojson``          real OSM street centrelines
``neighborhoods.geojson``  real quarter names, derived boundary rings
``meters.geojson``         meter points projected from real electrical topology
``feeders.geojson``        synthetic feeder trunks
``substation.geojson``     synthetic anchor
``status.json``            detector output for one operational day
``manifest.json``          provenance, attribution and counts

The manifest is the contract the frontend reads to label what is real and what
is derived; it is written last so a partial build cannot be mistaken for a
complete one.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from src.data.config import MODELS_DIR, PROJECT_ROOT, STRUCTURED_DATA_DIR
from src.geo import config as geo_config
from src.geo.osm import (
    building_centroids,
    buildings_query,
    buildings_to_geojson,
    fetch_overpass,
    roads_query,
    roads_to_geojson,
)
from src.geo.placement import (
    feeder_routes,
    neighborhood_polygons,
    place_meters,
    quarters_from_osm,
    substation_features,
)
from src.geo.status import (
    OPERATIONAL_DATE,
    build_frame,
    detected_episodes,
    meter_status,
    restrict_to_day,
    timeline,
)

logger = logging.getLogger(__name__)

PLACES_BBOX = (34.68, 10.68, 34.82, 10.84)

#: A dataset the map can be built from. ``operational_date`` must fall inside
#: the dataset's test_temporal window, so the day shown on the map is one the
#: model was never trained on.
DATASETS: Dict[str, Dict[str, Any]] = {
    "v3": {
        "label": "50 meters, 3 feeders, 7 days",
        "registry": None,                       # structured CSVs
        "processed_dir": None,                  # data/realistic/processed
        "operational_date": "2026-11-19",
        "detector": "hybrid_xgb_ewma",
    },
    "v4": {
        "label": "200 meters, 12 feeders, 14 days",
        "registry": PROJECT_ROOT / "data" / "v4" / "neighborhood_dataset_v4.parquet",
        "processed_dir": PROJECT_ROOT / "data" / "v4" / "processed",
        "operational_date": "2026-11-26",
        "detector": "hybrid_xgb_ewma_v4",
    },
    "v5": {
        "label": "200 meters, 2 substations, 12 feeders, 14 days (hidden root causes)",
        "registry": PROJECT_ROOT / "data" / "v5" / "telemetry.parquet",
        "processed_dir": PROJECT_ROOT / "data" / "v5" / "processed",
        "operational_date": "2026-11-26",
        "detector": "hybrid_xgb_ewma_v5",
        "two_substations": True,
    },
    # 3-minute demo replay (src/data_gen/v5/demo.py): same topology and detector as v5,
    # scripted anomalies. Console only; the map bundle stays the v5 one.
    "demo": {
        "label": "200 meters, 2 substations, 12 feeders, 5-day scripted demo",
        "registry": PROJECT_ROOT / "data" / "demo" / "telemetry.parquet",
        "processed_dir": PROJECT_ROOT / "data" / "demo" / "processed",
        "splits": ("demo",),
        "operational_date": "2026-11-15",
        "operational_days": 3,
        "detector": "hybrid_xgb_ewma_v5",
        "store_root": PROJECT_ROOT / "data" / "demo",
        "two_substations": True,
    },
}


def places_query(bbox=PLACES_BBOX) -> str:
    south, west, north, east = bbox
    clause = f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"
    return (
        "[out:json][timeout:90];\n(\n"
        f'  node["place"~"^(suburb|quarter|neighbourhood)$"]({clause});\n'
        f'  way["place"~"^(suburb|quarter|neighbourhood)$"]({clause});\n'
        f'  relation["place"~"^(suburb|quarter|neighbourhood)$"]({clause});\n'
        ");\nout geom;\n"
    )


def _write(path: Path, payload: Any) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    size = path.stat().st_size
    logger.info("Wrote %s (%.1f KB)", path.name, size / 1024)
    return size


def load_registry(parquet_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """
    Meter registry plus each meter's communication channel.

    With ``parquet_path`` the registry is read from a single typed Parquet
    dataset (the v4 generator emits one); otherwise from the structured CSVs
    the original pipeline produces.
    """
    if parquet_path is not None:
        cols = [
            "meter_id", "feeder_id", "phase",
            "distance_from_transformer_m", "household_type", "comm_channel",
        ]
        import pyarrow.parquet as pq

        present = set(pq.ParquetFile(parquet_path).schema_arrow.names)
        cols += [c for c in ("substation_id", "segment_id", "dcu_id") if c in present]
        reg = (
            pd.read_parquet(parquet_path, columns=cols)
            .drop_duplicates("meter_id")
            .sort_values("meter_id")
            .reset_index(drop=True)
        )
        return reg.to_dict(orient="records")

    reg = pd.read_csv(STRUCTURED_DATA_DIR / "meter_registry.csv")
    comms_path = STRUCTURED_DATA_DIR / "communications.csv"
    if comms_path.exists():
        comms = pd.read_csv(comms_path, usecols=["meter_id", "comm_channel"])
        first = comms.groupby("meter_id")["comm_channel"].first()
        reg["comm_channel"] = reg["meter_id"].map(first)
    return reg.to_dict(orient="records")


def build_status(
    detector_dir: Path,
    k: int,
    n: int,
    processed_dir: Optional[Path] = None,
    operational_date: str = OPERATIONAL_DATE,
) -> Optional[Dict[str, Any]]:
    """
    Runs a trained detector over one operational day and summarises it.

    Returns None when no usable detector bundle exists, so a geometry-only
    build still succeeds.
    """
    from src.data.loader import NeighborhoodDataLoader

    if not (detector_dir / "detector_state.joblib").exists():
        logger.warning(
            "No detector bundle at %s; skipping status layer. Train one with "
            "`python -m src.models.train_hybrid`.", detector_dir
        )
        return None

    from src.models.train_hybrid_kalman_ewma import ExperimentalHybridDetector
    from src.models.xgboost_hybrid import HybridXGBoostDetector

    try:
        det = ExperimentalHybridDetector.load(detector_dir)
        predict = lambda df: det.predict_with_timing(df)[0]
    except (KeyError, TypeError):
        det = HybridXGBoostDetector.load(detector_dir)
        predict = det.predict

    loader = NeighborhoodDataLoader(processed_dir=processed_dir)
    frames: List[pd.DataFrame] = []
    # test_temporal covers the seen meters on the operational date;
    # test_spatial covers the held-out meters across every day.
    for split, unseen in (("test_temporal", False), ("test_spatial", True)):
        logger.info("Scoring %s ...", split)
        df = loader.load_processed_split(split)
        frames.append(
            restrict_to_day(build_frame(df, predict(df), unseen), date=operational_date)
        )

    day = pd.concat(frames, ignore_index=True)
    day = day.sort_values(["meter_id", "event_timestamp"], kind="mergesort").reset_index(drop=True)
    logger.info(
        "Operational day %s: %d rows across %d meters",
        operational_date, len(day), day["meter_id"].nunique(),
    )

    episodes = detected_episodes(day, k=k, n=n)
    statuses = meter_status(day, episodes)
    return {
        "operational_date": operational_date,
        "detector": detector_dir.name,
        "confirmation_rule": {"k": k, "n": n},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "meters": statuses,
        "episodes": episodes,
        "timeline": timeline(day),
        "note": (
            "Classifications, Tier-1 groups and confidences are the detector's own "
            "output on held-out data. Meters flagged unseen_in_training were excluded "
            "from fitting and the model is measurably weaker on them."
        ),
    }


def run_build(refresh_osm: bool = False, with_status: bool = True,
              detector: Optional[str] = None, k: int = 2, n: int = 5,
              dataset: str = "v3", out_dir: Optional[Path] = None) -> Dict[str, Any]:
    """
    ``dataset`` selects which partitioned run the electrical layer comes from
    (see :data:`DATASETS`); ``out_dir`` writes the bundle somewhere other than
    ``data/geo`` so a new build can be inspected before it replaces the one the
    frontend is serving. The OSM cache is always shared — the city geometry does
    not depend on which dataset is projected onto it.
    """
    if dataset not in DATASETS:
        raise ValueError(f"Unknown dataset {dataset!r}; expected one of {sorted(DATASETS)}")
    spec = DATASETS[dataset]
    detector = detector or spec["detector"]
    operational_date = spec["operational_date"]

    geo_dir = Path(out_dir) if out_dir is not None else geo_config.GEO_DIR
    geo_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        name: geo_dir / getattr(geo_config, f"{name.upper()}_PATH").name
        for name in ("buildings", "roads", "meters", "feeders", "neighborhoods",
                     "substation", "manifest")
    }
    logger.info("Dataset %s (%s) -> %s", dataset, spec["label"], geo_dir)

    # ── Real geometry from OpenStreetMap ─────────────────────────────────────
    raw_buildings = fetch_overpass(buildings_query(), "buildings.json", force=refresh_osm)
    raw_roads = fetch_overpass(roads_query(), "roads.json", force=refresh_osm)
    raw_places = fetch_overpass(places_query(), "places.json", force=refresh_osm)

    buildings = buildings_to_geojson(raw_buildings)
    roads = roads_to_geojson(raw_roads)
    centroids = building_centroids(buildings)
    quarters = quarters_from_osm(raw_places, bbox=None)
    logger.info(
        "OSM: %d buildings, %d roads, %d named quarters",
        len(buildings["features"]), len(roads["features"]), len(quarters),
    )

    # ── Projection of the real electrical topology ───────────────────────────
    registry = load_registry(spec["registry"])
    anchors = geo_config.SUBSTATION_ANCHORS if spec.get("two_substations") else None
    meters = place_meters(registry, centroids, quarters, anchors=anchors)
    feeders = feeder_routes(meters, anchors=anchors)
    hoods = neighborhood_polygons(meters, quarters, centroids)
    substation = substation_features(anchors)

    snapped = sum(
        1 for f in meters["features"]
        if f["properties"]["placement"] == "snapped_to_building"
    )
    logger.info(
        "Placed %d meters (%d snapped to real buildings) across %d quarters",
        len(meters["features"]), snapped, len(hoods["features"]),
    )

    _write(paths["buildings"], buildings)
    _write(paths["roads"], roads)
    _write(paths["meters"], meters)
    _write(paths["feeders"], feeders)
    _write(paths["neighborhoods"], hoods)
    _write(paths["substation"], substation)

    # ── Operational status from a trained detector ───────────────────────────
    status_summary: Optional[Dict[str, Any]] = None
    if with_status:
        status_summary = build_status(
            MODELS_DIR / detector, k=k, n=n,
            processed_dir=spec["processed_dir"], operational_date=operational_date,
        )
        if status_summary is not None:
            _write(geo_dir / "status.json", status_summary)

    # ── Manifest ─────────────────────────────────────────────────────────────
    heights = [f["properties"]["height_source"] for f in buildings["features"]]
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": {"name": dataset, "description": spec["label"], "detector": detector},
        "anchor": {
            "city": geo_config.CITY_NAME,
            "city_local": geo_config.CITY_NAME_LOCAL,
            "country": geo_config.COUNTRY,
            "utility": geo_config.UTILITY,
            "center": [geo_config.CITY_CENTER_LON, geo_config.CITY_CENTER_LAT],
            "substation": [geo_config.SUBSTATION_LON, geo_config.SUBSTATION_LAT],
            "substations": {k: list(v) for k, v in (anchors or {}).items()} or None,
            "geocoded_via": "OpenStreetMap Nominatim (place=city)",
        },
        "crs": geo_config.CRS,
        "coordinate_order": "[longitude, latitude] (GeoJSON / MapLibre)",
        "bbox": list(geo_config.OSM_BBOX),
        "city_view": geo_config.CITY_VIEW,
        "attribution": {
            "text": geo_config.OSM_ATTRIBUTION,
            "url": geo_config.OSM_ATTRIBUTION_URL,
            "license": geo_config.OSM_LICENSE,
            "applies_to": ["buildings.geojson", "roads.geojson", "neighborhoods.geojson (names only)"],
        },
        "layers": {
            "buildings": {
                "file": geo_config.BUILDINGS_PATH.name,
                "features": len(buildings["features"]),
                "geometry_provenance": geo_config.PROVENANCE_REAL,
                "height_sources": {
                    geo_config.HEIGHT_SOURCE_OSM: heights.count(geo_config.HEIGHT_SOURCE_OSM),
                    geo_config.HEIGHT_SOURCE_ESTIMATED: heights.count(geo_config.HEIGHT_SOURCE_ESTIMATED),
                },
            },
            "roads": {
                "file": geo_config.ROADS_PATH.name,
                "features": len(roads["features"]),
                "geometry_provenance": geo_config.PROVENANCE_REAL,
            },
            "neighborhoods": {
                "file": geo_config.NEIGHBORHOODS_PATH.name,
                "features": len(hoods["features"]),
                "name_provenance": geo_config.PROVENANCE_REAL,
                "geometry_provenance": "derived_from_osm_place_points",
            },
            "meters": {
                "file": geo_config.METERS_PATH.name,
                "features": len(meters["features"]),
                "snapped_to_building": snapped,
                "geometry_provenance": geo_config.PROVENANCE_SYNTHETIC,
            },
            "feeders": {
                "file": geo_config.FEEDERS_PATH.name,
                "features": len(feeders["features"]),
                "geometry_provenance": geo_config.PROVENANCE_SYNTHETIC,
            },
            "substation": {
                "file": geo_config.SUBSTATION_PATH.name,
                "features": len(substation["features"]),
                "geometry_provenance": geo_config.PROVENANCE_SYNTHETIC,
            },
            "status": {
                "file": "status.json" if status_summary else None,
                "operational_date": operational_date if status_summary else None,
                "meters": len(status_summary["meters"]) if status_summary else 0,
                "episodes": len(status_summary["episodes"]) if status_summary else 0,
                "provenance": "detector_output_on_held_out_data",
            },
        },
        "disclosure": (
            "Building footprints, street centrelines and quarter names are real "
            "OpenStreetMap data. The substation, feeder trunks, meter positions and "
            "neighborhood boundary rings are derived from the dataset's electrical "
            "topology (feeder, phase, distance_from_transformer_m) and are NOT "
            "surveyed locations. Building heights are from OSM tags where present and "
            "otherwise estimated from footprint area. Anomaly classifications and "
            "confidences are a trained detector's own output on held-out telemetry."
        ),
    }
    _write(paths["manifest"], manifest)
    return manifest


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--refresh-osm", action="store_true", help="re-query Overpass")
    p.add_argument("--no-status", action="store_true", help="skip the detector pass")
    p.add_argument("--detector", default=None,
                   help="bundle under models/ (default: the dataset's own)")
    p.add_argument("--dataset", default="v5", choices=sorted(DATASETS),
                   help="which partitioned run to project (default v5)")
    p.add_argument("--out-dir", type=Path, default=None,
                   help="write the bundle here instead of data/geo")
    p.add_argument("--k", type=int, default=2)
    p.add_argument("--n", type=int, default=5)
    args = p.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    m = run_build(
        refresh_osm=args.refresh_osm,
        with_status=not args.no_status,
        detector=args.detector,
        k=args.k,
        n=args.n,
        dataset=args.dataset,
        out_dir=args.out_dir,
    )
    print(json.dumps(m["layers"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

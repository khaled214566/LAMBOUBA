"""
EnergyMind Tunisia — v5 Dataset Partitioner
===========================================
Same splits and cutoffs as v4 (``partition_v4``), with one change: the
held-out meters are whole service-cable segments, spread over both
substations. Neighbouring houses share a cable, so holding out half a segment
would let the model see the other half of the same event during training.

    python -m src.data.partition_v5
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import List

import pandas as pd

from src.data.config import PROJECT_ROOT
from src.data.partition_v4 import build_v4_splits

V5_DIR = PROJECT_ROOT / "data" / "v5"
V5_TELEMETRY = V5_DIR / "telemetry.parquet"
V5_PROCESSED_DIR = V5_DIR / "processed"
V5_SPLITS_MANIFEST = V5_DIR / "splits_manifest.json"
V5_HELD_OUT_FRACTION = 0.20


def select_held_out_segments(registry: pd.DataFrame, fraction: float = V5_HELD_OUT_FRACTION) -> List[str]:
    """
    Meter ids of whole held-out segments, about ``fraction`` of all meters.

    Segments are ordered by (substation, feeder, nearest distance) and visited
    with a stride of 5 (offsets 2, 4, 1, 3, 0), so the hold-out spreads across
    both substations and along each trunk. Deterministic: no RNG.
    """
    first = registry.groupby("segment_id").agg(
        substation_id=("substation_id", "first"),
        feeder_id=("feeder_id", "first"),
        d=("distance_from_transformer_m", "min"),
        n=("meter_id", "size"),
    ).reset_index().sort_values(["substation_id", "feeder_id", "d", "segment_id"]).reset_index(drop=True)
    target = fraction * len(registry)
    chosen: List[str] = []
    total = 0
    for offset in (2, 4, 1, 3, 0):
        for i in range(offset, len(first), 5):
            if total >= target:
                break
            chosen.append(first.loc[i, "segment_id"])
            total += int(first.loc[i, "n"])
    held = registry[registry["segment_id"].isin(chosen)]["meter_id"]
    return sorted(held.tolist())


def build_v5_splits(telemetry: Path = V5_TELEMETRY, processed_dir: Path = V5_PROCESSED_DIR,
                    meters_per_batch: int = 25):
    cols = ["meter_id", "feeder_id", "substation_id", "segment_id", "distance_from_transformer_m"]
    registry = pd.read_parquet(telemetry, columns=cols).drop_duplicates("meter_id").reset_index(drop=True)
    held = select_held_out_segments(registry)
    return build_v4_splits(telemetry, processed_dir, held_out=held, meters_per_batch=meters_per_batch,
                           manifest_path=V5_SPLITS_MANIFEST, version="5.0.0")


def main() -> None:
    ap = argparse.ArgumentParser(description="Partition the v5 dataset into spatio-temporal splits.")
    ap.add_argument("--telemetry", type=Path, default=V5_TELEMETRY)
    ap.add_argument("--processed-dir", type=Path, default=V5_PROCESSED_DIR)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    build_v5_splits(args.telemetry, args.processed_dir)


if __name__ == "__main__":
    main()

"""
EnergyMind Tunisia — v4 Dataset Partitioner
===========================================
Partitions the regenerated v4 telemetry (200 meters, 12 feeders, 14 days,
4,032,000 rows) into the same spatio-temporal splits the original 50-meter
dataset uses, so the two are directly comparable.

Why a separate module rather than new flags on ``DatasetPartitioner``:

* The original partitioner reads the **structured CSV domain files**. Writing
  4 million rows out to seven CSVs and reading them back costs minutes and
  gigabytes for no benefit — the v4 generator already emits one typed Parquet
  file.
* ``src/data/config.py`` pins the held-out meters and the day-6/day-7 cutoffs
  of a 7-day, 50-meter run. Those constants are load-bearing for the trained
  models and for ``src/geo/build.py``, so they are read, not rewritten.

What is shared: the feature definitions. Both partitioners call
``src.data.feature_matrix.compute_feature_matrix``, so a feature cannot mean
one thing on v3 and another on v4.

Split design, scaled from the original 5 / 1 / 1 days over 7 and 10 / 50
held-out meters:

===============  ==========================================  ===========
Split            Content                                     Rows
===============  ==========================================  ===========
train            days 1–10 (Nov 13–22), 160 seen meters       2,304,000
val              days 11–12 (Nov 23–24), 160 seen meters        460,800
test_temporal    days 13–14 (Nov 25–26), 160 seen meters        460,800
test_spatial     all 14 days, 40 never-seen meters              806,400
===============  ==========================================  ===========

Features are computed in batches of meters. Every derived column is a
within-meter operation (``groupby("meter_id")`` diffs and causal rolling
windows), so batching by meter is exact, not an approximation — and it keeps
peak memory at a few hundred megabytes instead of several gigabytes.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.data.config import PROJECT_ROOT, TIER1_TARGET_MAP
from src.data.feature_matrix import FEATURE_EXPORT_COLUMNS, compute_feature_matrix

logger = logging.getLogger(__name__)

V4_DIR = PROJECT_ROOT / "data" / "v4"
V4_RAW_PARQUET = V4_DIR / "neighborhood_dataset_v4.parquet"
V4_PROCESSED_DIR = V4_DIR / "processed"
V4_SPLITS_MANIFEST = V4_DIR / "splits_manifest.json"
V4_FEATURE_MANIFEST = V4_PROCESSED_DIR / "feature_manifest.json"

#: Two of the fourteen days for validation, two for the forward-time test.
V4_VAL_CUTOFF = "2026-11-23T00:00:00+00:00"
V4_TEST_CUTOFF = "2026-11-25T00:00:00+00:00"

#: Fraction of meters never shown to the model, matching the original 10/50.
V4_HELD_OUT_FRACTION = 0.20

SPLIT_NAMES = ("train", "val", "test_temporal", "test_spatial")


# ── Held-out meter selection ─────────────────────────────────────────────────

def meter_registry(parquet_path: Path) -> pd.DataFrame:
    """Static per-meter topology, read from the one Parquet file."""
    cols = ["meter_id", "feeder_id", "phase", "distance_from_transformer_m", "household_type"]
    df = pd.read_parquet(parquet_path, columns=cols)
    return df.drop_duplicates("meter_id").sort_values("meter_id").reset_index(drop=True)


def select_held_out_meters(
    registry: pd.DataFrame,
    fraction: float = V4_HELD_OUT_FRACTION,
) -> List[str]:
    """
    Picks a spatial hold-out stratified across every feeder and distance band.

    Each feeder contributes its share, chosen at evenly spaced distance
    quantiles so the hold-out spans near, mid and far meters rather than
    clustering at one end of a trunk — a model that has only ever seen
    near-transformer meters would be flattered by a near-transformer test set.

    Deterministic: no RNG, only sorting and quantile positions.
    """
    held_out: List[str] = []

    for feeder in sorted(registry["feeder_id"].unique()):
        f_df = (
            registry[registry["feeder_id"] == feeder]
            .sort_values(["distance_from_transformer_m", "meter_id"])
            .reset_index(drop=True)
        )
        n = len(f_df)
        k = max(1, int(round(n * fraction)))
        if n == 0:
            continue

        chosen: set = set()
        for j in range(k):
            # Evenly spaced quantile positions across this feeder's trunk.
            q = (j + 0.5) / k
            idx = min(int(round(q * (n - 1))), n - 1)
            while idx in chosen and idx < n - 1:
                idx += 1
            while idx in chosen and idx > 0:
                idx -= 1
            chosen.add(idx)
        held_out.extend(f_df.iloc[i]["meter_id"] for i in sorted(chosen))

    return sorted(held_out)


# ── Split assignment ─────────────────────────────────────────────────────────

def assign_split(
    df: pd.DataFrame,
    held_out: Sequence[str],
    val_cutoff: str = V4_VAL_CUTOFF,
    test_cutoff: str = V4_TEST_CUTOFF,
) -> np.ndarray:
    """
    Spatial hold-out wins over the temporal rule.

    A held-out meter contributes *all* of its days to test_spatial and none to
    train, so there is no path by which the model sees a held-out meter at any
    point in time. Timestamps are ISO-8601 with a fixed offset, so lexical
    comparison and chronological comparison agree.
    """
    spatial = df["meter_id"].isin(set(held_out))
    ts = df["event_timestamp"]
    conditions = [
        spatial,
        (~spatial) & (ts < val_cutoff),
        (~spatial) & (ts >= val_cutoff) & (ts < test_cutoff),
        (~spatial) & (ts >= test_cutoff),
    ]
    return np.select(conditions, ["test_spatial", "train", "val", "test_temporal"], default="unknown")


# ── Build ────────────────────────────────────────────────────────────────────

class _SplitWriter:
    """Appends row groups to one Parquet file per split, schema fixed on first write."""

    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self._writers: Dict[str, pq.ParquetWriter] = {}
        self.counts: Dict[str, int] = {s: 0 for s in SPLIT_NAMES}

    def write(self, split: str, df: pd.DataFrame) -> None:
        if df.empty:
            return
        table = pa.Table.from_pandas(df, preserve_index=False)
        if split not in self._writers:
            path = self.directory / f"{split}.parquet"
            self._writers[split] = pq.ParquetWriter(path, table.schema, compression="snappy")
        self._writers[split].write_table(table)
        self.counts[split] += len(df)

    def close(self) -> None:
        for w in self._writers.values():
            w.close()


def build_v4_splits(
    parquet_path: Path = V4_RAW_PARQUET,
    processed_dir: Path = V4_PROCESSED_DIR,
    held_out: Optional[Sequence[str]] = None,
    meters_per_batch: int = 25,
    manifest_path: Path = V4_SPLITS_MANIFEST,
    version: str = "4.0.0",
) -> Dict[str, Any]:
    if not parquet_path.exists():
        raise FileNotFoundError(
            f"v4 dataset not found at {parquet_path}. Generate it with "
            f"src/data_gen/generate_neighborhood_dataset_v2.py."
        )

    registry = meter_registry(parquet_path)
    if held_out is None:
        held_out = select_held_out_meters(registry)
    held_out = sorted(held_out)
    all_meters = registry["meter_id"].tolist()
    logger.info(
        "%d meters, %d feeders; holding out %d meters for test_spatial",
        len(all_meters), registry["feeder_id"].nunique(), len(held_out),
    )

    writer = _SplitWriter(processed_dir)
    label_counts: Dict[str, Dict[str, int]] = {s: {} for s in SPLIT_NAMES}

    batches = [all_meters[i:i + meters_per_batch] for i in range(0, len(all_meters), meters_per_batch)]
    for b_i, batch in enumerate(batches, 1):
        logger.info("Batch %d/%d — %d meters", b_i, len(batches), len(batch))
        df = pd.read_parquet(parquet_path, filters=[("meter_id", "in", batch)])
        df = compute_feature_matrix(df)
        df["split"] = assign_split(df, held_out)

        for split in SPLIT_NAMES:
            part = df.loc[df["split"] == split, FEATURE_EXPORT_COLUMNS].reset_index(drop=True)
            writer.write(split, part)
            for lab, n in part["label_25"].value_counts().items():
                label_counts[split][lab] = label_counts[split].get(lab, 0) + int(n)
        del df

    writer.close()

    unknown = sum(writer.counts.values())
    manifest = {
        "version": version,
        "dataset": str(parquet_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "strategy": "spatio-temporal-hybrid",
        "total_records": unknown,
        "split_counts": dict(writer.counts),
        "meters": {
            "total_count": len(all_meters),
            "training_meters_count": len(all_meters) - len(held_out),
            "held_out_meters_count": len(held_out),
            "held_out_meters": list(held_out),
        },
        "feeders": sorted(registry["feeder_id"].unique().tolist()),
        "temporal_cutoffs": {"val_start": V4_VAL_CUTOFF, "test_start": V4_TEST_CUTOFF},
        "split_descriptions": {
            "train": "Days 1-10 (Nov 13-22) across the seen meters.",
            "val": "Days 11-12 (Nov 23-24) across the seen meters. Early stopping and threshold tuning.",
            "test_temporal": "Days 13-14 (Nov 25-26) across the seen meters. Forward-time detection.",
            "test_spatial": "All 14 days across the held-out meters. Zero-shot generalization.",
        },
        "label_counts_per_split": label_counts,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    feature_cols = [
        c for c in FEATURE_EXPORT_COLUMNS
        if c not in ("record_id", "meter_id", "event_timestamp", "label_25", "label_tier1")
    ]
    with open(Path(processed_dir) / "feature_manifest.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "total_features": len(feature_cols),
                "feature_columns": feature_cols,
                "target_columns": ["label_25", "label_tier1"],
                "tier1_classes": sorted(set(TIER1_TARGET_MAP.values())),
                "tier2_classes_count": len(TIER1_TARGET_MAP),
            },
            f,
            indent=2,
        )

    logger.info("Split counts: %s", writer.counts)
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Partition the v4 dataset into spatio-temporal splits.")
    ap.add_argument("--parquet", type=Path, default=V4_RAW_PARQUET)
    ap.add_argument("--processed-dir", type=Path, default=V4_PROCESSED_DIR)
    ap.add_argument("--meters-per-batch", type=int, default=25)
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    build_v4_splits(args.parquet, args.processed_dir, meters_per_batch=args.meters_per_batch)


if __name__ == "__main__":
    main()

"""
EnergyMind Tunisia — Dataset Partitioner
========================================
Implements the spatio-temporal hybrid partitioning architecture:
1. 10 meters held out via topological stratification -> test_spatial (100,800 rows)
2. 40 meters split chronologically:
   - Days 1–5: train (288,000 rows)
   - Day 6: val (57,600 rows)
   - Day 7: test_temporal (57,600 rows)

Generates:
- data/realistic/splits/splits_manifest.json
- data/realistic/splits/split_index.csv
- data/realistic/processed/*.parquet (ML-ready feature matrices with dual targets)
- data/realistic/processed/feature_manifest.json
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.data.config import (
    DOMAIN_CATALOG,
    FEATURE_MANIFEST_PATH,
    HELD_OUT_METERS,
    PROCESSED_DATA_DIR,
    SPLITS_DIR,
    SPLITS_MANIFEST_PATH,
    STRUCTURED_DATA_DIR,
    TEST_CUTOFF_TIMESTAMP,
    TIER1_TARGET_MAP,
    VAL_CUTOFF_TIMESTAMP,
)
from src.data.feature_matrix import FEATURE_EXPORT_COLUMNS, compute_feature_matrix
from src.data.loader import NeighborhoodDataLoader

logger = logging.getLogger(__name__)


class DatasetPartitioner:
    """
    Orchestrates leak-free spatio-temporal partitioning across the 504,000 observations.
    """

    def __init__(
        self,
        structured_dir: Optional[Path] = None,
        splits_dir: Optional[Path] = None,
        processed_dir: Optional[Path] = None,
    ):
        self.structured_dir = Path(structured_dir) if structured_dir is not None else STRUCTURED_DATA_DIR
        self.splits_dir = Path(splits_dir) if splits_dir is not None else SPLITS_DIR
        self.processed_dir = Path(processed_dir) if processed_dir is not None else PROCESSED_DATA_DIR

        self.splits_dir.mkdir(parents=True, exist_ok=True)
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        self.loader = NeighborhoodDataLoader(self.structured_dir)

    def select_held_out_meters(self) -> List[str]:
        """
        Selects exactly 10 meters stratified across all 3 feeders, 3 phases, and distance ranges:
        - feeder_01 (Phase L1, small_flat): 3 meters (near, mid, far)
        - feeder_02 (Phase L2, family_home): 4 meters (near, 2 mid, far)
        - feeder_03 (Phase L3, high_usage_home): 3 meters (near, mid, far)
        """
        reg = self.loader.load_meter_registry()
        held_out: List[str] = []

        # Allocation per feeder
        targets = {
            "feeder_01": [0.15, 0.50, 0.85],           # 3 meters
            "feeder_02": [0.10, 0.40, 0.70, 0.90],     # 4 meters
            "feeder_03": [0.15, 0.50, 0.85],           # 3 meters
        }

        for feeder, quantiles in targets.items():
            f_df = reg[reg["feeder_id"] == feeder].sort_values("distance_from_transformer_m").reset_index(drop=True)
            n_meters = len(f_df)
            selected_indices = set()
            for q in quantiles:
                idx = min(int(round(q * (n_meters - 1))), n_meters - 1)
                # Ensure no duplicates if n_meters is small
                while idx in selected_indices and idx < n_meters - 1:
                    idx += 1
                while idx in selected_indices and idx > 0:
                    idx -= 1
                selected_indices.add(idx)
                held_out.append(f_df.iloc[idx]["meter_id"])

        logger.info(f"Selected 10 stratified held-out meters: {held_out}")
        return sorted(held_out)

    def generate_splits_manifest(self) -> Dict[str, Any]:
        """
        Builds and saves splits_manifest.json with zero redundant index file overhead.
        """
        logger.info("Generating splits manifest...")
        held_out_meters = HELD_OUT_METERS
        spatial_set = set(held_out_meters)

        # Load reference timestamps and meter IDs
        comm_meta = DOMAIN_CATALOG["communications"]
        df_obs = pd.read_csv(
            self.structured_dir / comm_meta["filename"],
            usecols=["record_id", "meter_id", "event_timestamp"],
            low_memory=False,
        )

        conditions = [
            df_obs["meter_id"].isin(spatial_set),
            (~df_obs["meter_id"].isin(spatial_set)) & (df_obs["event_timestamp"] < VAL_CUTOFF_TIMESTAMP),
            (~df_obs["meter_id"].isin(spatial_set))
            & (df_obs["event_timestamp"] >= VAL_CUTOFF_TIMESTAMP)
            & (df_obs["event_timestamp"] < TEST_CUTOFF_TIMESTAMP),
            (~df_obs["meter_id"].isin(spatial_set)) & (df_obs["event_timestamp"] >= TEST_CUTOFF_TIMESTAMP),
        ]
        choices = ["test_spatial", "train", "val", "test_temporal"]

        df_obs["split"] = np.select(conditions, choices, default="unknown")
        counts = df_obs["split"].value_counts().to_dict()

        all_meters = sorted(df_obs["meter_id"].unique().tolist())
        train_meters = sorted(list(set(all_meters) - spatial_set))

        manifest = {
            "version": "1.0.0",
            "created_at": "2026-11-21",
            "strategy": "spatio-temporal-hybrid",
            "total_records": len(df_obs),
            "split_counts": counts,
            "meters": {
                "total_count": len(all_meters),
                "training_meters_count": len(train_meters),
                "held_out_meters_count": len(held_out_meters),
                "training_meters": train_meters,
                "held_out_meters": held_out_meters,
            },
            "temporal_cutoffs": {
                "val_start": VAL_CUTOFF_TIMESTAMP,
                "test_start": TEST_CUTOFF_TIMESTAMP,
            },
            "split_descriptions": {
                "train": "Days 1-5 (Nov 13-17) across 40 meters. Used for training and baseline learning.",
                "val": "Day 6 (Nov 18) across 40 meters. Used for early stopping and threshold tuning.",
                "test_temporal": "Day 7 (Nov 19) across 40 meters. Tests forward-time detection on known meters.",
                "test_spatial": "Days 1-7 (Nov 13-19) across 10 unseen held-out meters. Tests zero-shot generalization.",
            },
        }

        with open(SPLITS_MANIFEST_PATH, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        logger.info(f"Saved splits manifest to {SPLITS_MANIFEST_PATH}")

        return manifest

    def build_processed_ml_matrices(self) -> Dict[str, Path]:
        """
        Extracts full physics-informed feature set and dual target labels,
        then partitions and exports compressed Parquet datasets into data/realistic/processed/.
        """
        logger.info("Loading unified observation dataset for feature processing...")

        # Load all domains
        df_all = self.loader.load_domains(
            domain_names=[
                "energy_registers",
                "electrical_measurements",
                "meter_events",
                "device_status",
                "communications",
                "labels",
            ],
            include_registry=True,
        )

        logger.info("Computing physics-informed electrical features...")
        # One definition of the feature set, shared with any other dataset that
        # has to be partitioned the same way (see src/data/feature_matrix.py).
        df_all = compute_feature_matrix(df_all)

        # 7. Direct Rule-Based Split Assignment (Zero CSV index overhead)
        spatial_set = set(HELD_OUT_METERS)
        conditions = [
            df_all["meter_id"].isin(spatial_set),
            (~df_all["meter_id"].isin(spatial_set)) & (df_all["event_timestamp"] < VAL_CUTOFF_TIMESTAMP),
            (~df_all["meter_id"].isin(spatial_set))
            & (df_all["event_timestamp"] >= VAL_CUTOFF_TIMESTAMP)
            & (df_all["event_timestamp"] < TEST_CUTOFF_TIMESTAMP),
            (~df_all["meter_id"].isin(spatial_set)) & (df_all["event_timestamp"] >= TEST_CUTOFF_TIMESTAMP),
        ]
        choices = ["test_spatial", "train", "val", "test_temporal"]
        df_all["split"] = np.select(conditions, choices, default="unknown")

        feature_columns = FEATURE_EXPORT_COLUMNS

        # Export split files
        splits = ["train", "val", "test_temporal", "test_spatial"]
        results: Dict[str, Path] = {}

        for sp in splits:
            sp_df = df_all[df_all["split"] == sp][feature_columns].reset_index(drop=True)
            out_file = self.processed_dir / f"{sp}.parquet"
            sp_df.to_parquet(out_file, index=False)
            results[sp] = out_file
            logger.info(f"Exported {sp}: {len(sp_df)} rows to {out_file}")

        # Feature manifest
        manifest_feature_cols = [
            c
            for c in feature_columns
            if c not in ["record_id", "meter_id", "event_timestamp", "label_25", "label_tier1"]
        ]
        manifest_meta = {
            "total_features": len(manifest_feature_cols),
            "feature_columns": manifest_feature_cols,
            "target_columns": ["label_25", "label_tier1"],
            "tier1_classes": sorted(list(set(TIER1_TARGET_MAP.values()))),
            "tier2_classes_count": len(TIER1_TARGET_MAP),
        }
        with open(FEATURE_MANIFEST_PATH, "w", encoding="utf-8") as f:
            json.dump(manifest_meta, f, indent=2)

        return results


def run_partitioning() -> Tuple[Dict[str, Any], Dict[str, Path]]:
    """CLI / programmatic helper to run partitioner."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    partitioner = DatasetPartitioner()
    manifest = partitioner.generate_splits_manifest()
    parquet_paths = partitioner.build_processed_ml_matrices()
    return manifest, parquet_paths


if __name__ == "__main__":
    run_partitioning()

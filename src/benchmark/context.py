"""Everything a benchmark model may use while fitting, built once per run."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

from src.benchmark.data import TabularSplit


@dataclass
class SequenceSplit:
    channels: np.ndarray  # (N, C) float32
    starts: np.ndarray  # (N,) first row index of each row's meter


@dataclass
class BenchContext:
    classes: List[str]
    detector: object  # deployed HybridXGBoostDetector (features + reference model)
    train: TabularSplit
    val: TabularSplit
    tests: Dict[str, TabularSplit]
    train_idx: np.ndarray  # stratified subsample of train rows
    train_w: np.ndarray  # matching sample weights
    val_idx: np.ndarray  # uniform subsample of val rows (early stopping, calibration)
    window: int = 32
    seq: Dict[str, SequenceSplit] = field(default_factory=dict)  # by split name
    seed: int = 42
    n_threads: int = 8

    @property
    def n_classes(self) -> int:
        return len(self.classes)

    def split(self, name: str) -> TabularSplit:
        if name == "train":
            return self.train
        if name == "val":
            return self.val
        return self.tests[name]

    def class_prior_effective(self) -> np.ndarray:
        """Class mix the weighted training objective targets (sums to 1)."""
        p = np.bincount(self.train.y[self.train_idx], weights=self.train_w, minlength=self.n_classes)
        return p / p.sum()

    def normal_rows(self, split: TabularSplit, rows: Optional[np.ndarray] = None) -> np.ndarray:
        t1 = split.meta["label_tier1"].astype(str).to_numpy()
        mask = t1 == "NORMAL"
        if rows is None:
            return np.flatnonzero(mask)
        return rows[mask[rows]]

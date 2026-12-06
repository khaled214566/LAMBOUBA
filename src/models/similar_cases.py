"""
EnergyMind Tunisia — Similar Past Cases
=======================================
Nearest-neighbour lookup over labelled historical episodes, so a report can
say "the 5 most similar past episodes were 4 × constant_bias, 1 × normal".

It uses the same interpretable 15-minute window features the white-box
escalators read (``WINDOW_FEATURE_NAMES``), standardised with statistics
fitted on the history, and plain Euclidean distance. Nothing is learned beyond
the scaling, so a neighbour list is fully reproducible from the stored arrays.

The model-context features (``b_*``) are excluded on purpose: precedent should
be judged on what the meter measured, not on what the AI said about it.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import joblib
import numpy as np
import pandas as pd

from src.models.whitebox_escalation_core import WINDOW_FEATURE_NAMES

CASE_FEATURES: tuple = tuple(f for f in WINDOW_FEATURE_NAMES if not f.startswith("b_"))


class SimilarCaseIndex:
    """Standardised k-NN over labelled episode windows."""

    def __init__(self, max_cases_per_class: int = 4000, random_state: int = 42):
        self.max_cases_per_class = max_cases_per_class
        self.random_state = random_state
        self.feature_names_: List[str] = list(CASE_FEATURES)
        self.mean_: Optional[np.ndarray] = None
        self.scale_: Optional[np.ndarray] = None
        self.X_: Optional[np.ndarray] = None
        self.labels_: Optional[np.ndarray] = None
        self.meta_: Optional[pd.DataFrame] = None
        self.source_: str = ""

    def fit(
        self,
        X: pd.DataFrame,
        labels: Sequence[str],
        meta: Optional[pd.DataFrame] = None,
        source: str = "",
    ) -> "SimilarCaseIndex":
        """
        ``meta`` (optional) has one row per episode with ``meter_id`` and
        ``timestamp`` so neighbours can be cited. Classes larger than
        ``max_cases_per_class`` are subsampled with a fixed seed to keep the
        index small and the rare classes visible.
        """
        self.feature_names_ = [c for c in CASE_FEATURES if c in X.columns]
        y = np.asarray(labels, dtype=object)
        rng = np.random.default_rng(self.random_state)

        keep: List[int] = []
        for cls in sorted(set(y.tolist())):
            idx = np.flatnonzero(y == cls)
            if len(idx) > self.max_cases_per_class:
                idx = np.sort(rng.choice(idx, self.max_cases_per_class, replace=False))
            keep.extend(idx.tolist())
        keep_arr = np.array(sorted(keep), dtype=np.int64)

        Xa = X[self.feature_names_].fillna(0.0).to_numpy(dtype=np.float64)[keep_arr]
        self.mean_ = Xa.mean(axis=0)
        sd = Xa.std(axis=0)
        self.scale_ = np.where(sd > 1e-9, sd, 1.0)
        self.X_ = ((Xa - self.mean_) / self.scale_).astype(np.float32)
        self.labels_ = y[keep_arr]
        if meta is not None and len(meta) == len(y):
            self.meta_ = meta.iloc[keep_arr].reset_index(drop=True)
        self.source_ = source
        return self

    def query(self, feat_row: pd.Series, k: int = 5) -> Dict[str, Any]:
        if self.X_ is None or len(self.X_) == 0:
            return {"neighbors": [], "label_counts": {}, "k": 0, "source": self.source_}
        x = np.array([float(feat_row.get(c, 0.0)) for c in self.feature_names_], dtype=np.float64)
        x = np.nan_to_num(x)
        z = ((x - self.mean_) / self.scale_).astype(np.float32)
        d = np.sqrt(np.sum((self.X_ - z) ** 2, axis=1))
        k = int(min(k, len(d)))
        nn = np.argpartition(d, k - 1)[:k]
        nn = nn[np.argsort(d[nn])]

        neighbors: List[Dict[str, Any]] = []
        for i in nn:
            item: Dict[str, Any] = {"label_25": str(self.labels_[i]), "distance": round(float(d[i]), 3)}
            if self.meta_ is not None:
                row = self.meta_.iloc[int(i)]
                item["meter_id"] = str(row.get("meter_id", ""))
                item["timestamp"] = str(row.get("timestamp", ""))
            neighbors.append(item)
        counts = Counter(n["label_25"] for n in neighbors)
        return {
            "neighbors": neighbors,
            "label_counts": dict(counts.most_common()),
            "k": k,
            "source": self.source_,
        }

    def save(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path, compress=3)
        return path

    @staticmethod
    def load(path: Path) -> "SimilarCaseIndex":
        return joblib.load(path)

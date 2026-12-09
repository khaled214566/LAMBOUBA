"""
Tabular challengers: they all receive the deployed detector's 50 causal features.

Each model exposes ``fit(ctx)`` and ``predict_proba(ctx, split_name, rows=None)``
returning an (N, 25) probability matrix in ``ctx.classes`` order.
"""

from __future__ import annotations

import logging
from typing import Dict, Optional

import numpy as np
import pandas as pd

from src.benchmark.context import BenchContext

logger = logging.getLogger(__name__)


class BenchModel:
    name: str = "base"
    family: str = ""
    kind: str = "supervised"  # or "anomaly"
    calibrated: bool = True  # False for hard-label models (ECE is meaningless)
    why: str = ""
    train_rows: Optional[int] = None

    def fit(self, ctx: BenchContext) -> "BenchModel":
        raise NotImplementedError

    def predict_proba(self, ctx: BenchContext, split: str, rows: Optional[np.ndarray] = None) -> np.ndarray:
        raise NotImplementedError

    def describe(self) -> Dict[str, object]:
        return {"family": self.family, "kind": self.kind, "why": self.why, "train_rows": self.train_rows}


def _full_probs(probs: np.ndarray, model_classes: np.ndarray, n_classes: int) -> np.ndarray:
    """Expands a model's probability columns to all classes (missing → 0)."""
    out = np.zeros((probs.shape[0], n_classes), dtype=np.float64)
    out[:, np.asarray(model_classes, dtype=int)] = probs
    return out


def _rows(n: int, rows: Optional[np.ndarray]) -> np.ndarray:
    return np.arange(n) if rows is None else rows


# ── Reference: the deployed detector ──────────────────────────────────────────


class XGBoostDeployed(BenchModel):
    name = "xgboost_deployed"
    family = "Reference"
    why = "The model in production: trained on all 2.25 M training rows with the v4 recipe."

    def fit(self, ctx):
        self.train_rows = int(len(ctx.train.y))
        return self

    def predict_proba(self, ctx, split, rows=None):
        det = ctx.detector
        X = ctx.split(split).X_frame
        X = X if rows is None else X.iloc[rows]
        from src.benchmark.metrics import apply_temperature

        return apply_temperature(det.model.predict_proba(X), det.temperature_)


# ── Gradient boosting ─────────────────────────────────────────────────────────


class XGBoostSubsample(BenchModel):
    name = "xgboost_same_budget"
    family = "Gradient boosting"
    why = "Same XGBoost recipe on the benchmark's training subsample: isolates the effect of the smaller training set."

    def fit(self, ctx):
        import xgboost as xgb

        Xt = ctx.train.X_frame.iloc[ctx.train_idx]
        yt = ctx.train.y[ctx.train_idx]
        Xv = ctx.val.X_frame.iloc[ctx.val_idx]
        yv = ctx.val.y[ctx.val_idx]
        self.model = xgb.XGBClassifier(
            objective="multi:softprob",
            num_class=ctx.n_classes,
            n_estimators=600,
            max_depth=6,
            learning_rate=0.08,
            subsample=0.8,
            colsample_bytree=0.8,
            tree_method="hist",
            enable_categorical=True,
            eval_metric="mlogloss",
            early_stopping_rounds=30,
            random_state=ctx.seed,
            n_jobs=ctx.n_threads,
        )
        self.model.fit(Xt, yt, sample_weight=ctx.train_w, eval_set=[(Xv, yv)], verbose=False)
        self.train_rows = int(len(yt))
        return self

    def predict_proba(self, ctx, split, rows=None):
        X = ctx.split(split).X_frame
        return self.model.predict_proba(X if rows is None else X.iloc[rows])


class LightGBMModel(BenchModel):
    name = "lightgbm"
    family = "Gradient boosting"
    why = "Leaf-wise boosted trees: usually equal or better than XGBoost on large tables, faster, and still exact TreeSHAP."

    def fit(self, ctx):
        import lightgbm as lgb

        Xt = ctx.train.X_frame.iloc[ctx.train_idx]
        yt = ctx.train.y[ctx.train_idx]
        Xv = ctx.val.X_frame.iloc[ctx.val_idx]
        yv = ctx.val.y[ctx.val_idx]
        self.model = lgb.LGBMClassifier(
            objective="multiclass",
            num_class=ctx.n_classes,
            n_estimators=1000,
            learning_rate=0.08,
            num_leaves=63,
            min_child_samples=20,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            random_state=ctx.seed,
            n_jobs=ctx.n_threads,
            verbose=-1,
        )
        self.model.fit(
            Xt,
            yt,
            sample_weight=ctx.train_w,
            eval_set=[(Xv, yv)],
            callbacks=[lgb.early_stopping(30, verbose=False)],
        )
        self.train_rows = int(len(yt))
        return self

    def predict_proba(self, ctx, split, rows=None):
        X = ctx.split(split).X_frame
        p = self.model.predict_proba(X if rows is None else X.iloc[rows])
        return _full_probs(p, self.model.classes_, ctx.n_classes)


class CatBoostModel(BenchModel):
    name = "catboost"
    family = "Gradient boosting"
    why = "Ordered boosting resists overfitting to the meters it trained on (matters for unseen segments) and handles the flag/state categoricals natively."

    @staticmethod
    def _frame(X: pd.DataFrame, cat_cols) -> pd.DataFrame:
        X = X.copy()
        for c in cat_cols:
            X[c] = X[c].astype(str)
        return X

    def fit(self, ctx):
        from catboost import CatBoostClassifier

        self.cat_cols = [c for c in ctx.train.X_frame.columns if str(ctx.train.X_frame[c].dtype) == "category"]
        Xt = self._frame(ctx.train.X_frame.iloc[ctx.train_idx], self.cat_cols)
        yt = ctx.train.y[ctx.train_idx]
        Xv = self._frame(ctx.val.X_frame.iloc[ctx.val_idx], self.cat_cols)
        yv = ctx.val.y[ctx.val_idx]
        self.model = CatBoostClassifier(
            loss_function="MultiClass",
            iterations=700,
            depth=6,
            learning_rate=0.2,
            random_seed=ctx.seed,
            thread_count=ctx.n_threads,
            od_type="Iter",
            od_wait=40,
            verbose=False,
            allow_writing_files=False,
        )
        self.model.fit(Xt, yt, sample_weight=ctx.train_w, cat_features=self.cat_cols, eval_set=(Xv, yv), use_best_model=True)
        self.train_rows = int(len(yt))
        return self

    def predict_proba(self, ctx, split, rows=None):
        X = ctx.split(split).X_frame
        X = self._frame(X if rows is None else X.iloc[rows], self.cat_cols)
        p = self.model.predict_proba(X)
        return _full_probs(p, np.asarray(self.model.classes_, dtype=int), ctx.n_classes)


class HistGBModel(BenchModel):
    name = "sklearn_hist_gb"
    family = "Gradient boosting"
    why = "scikit-learn's histogram boosting: a dependency-free control that tells whether the result depends on the library."

    def fit(self, ctx):
        from sklearn.ensemble import HistGradientBoostingClassifier

        self.model = HistGradientBoostingClassifier(
            max_iter=600,
            learning_rate=0.05,  # 0.1 diverged on 25 classes (macro-F1 0.73, ECE 0.27)
            max_leaf_nodes=63,
            min_samples_leaf=40,
            l2_regularization=1.0,
            early_stopping=True,
            scoring="loss",
            validation_fraction=0.1,
            n_iter_no_change=30,
            random_state=ctx.seed,
        )
        self.model.fit(ctx.train.X_dense[ctx.train_idx], ctx.train.y[ctx.train_idx], sample_weight=ctx.train_w)
        self.train_rows = int(len(ctx.train_idx))
        vs = getattr(self.model, "validation_score_", None)
        if vs is not None and len(vs):
            logger.info("  hist_gb: %d iterations, val loss start %.4f best %.4f last %.4f",
                        self.model.n_iter_, -vs[0], -max(vs), -vs[-1])
        return self

    def predict_proba(self, ctx, split, rows=None):
        X = ctx.split(split).X_dense
        p = self.model.predict_proba(X if rows is None else X[rows])
        return _full_probs(p, self.model.classes_, ctx.n_classes)


# ── Bagged trees and single tree ──────────────────────────────────────────────


class _SklearnDense(BenchModel):
    def _make(self, ctx):
        raise NotImplementedError

    def fit(self, ctx):
        self.model = self._make(ctx)
        self.model.fit(ctx.train.X_dense[ctx.train_idx], ctx.train.y[ctx.train_idx], sample_weight=ctx.train_w)
        self.train_rows = int(len(ctx.train_idx))
        return self

    def predict_proba(self, ctx, split, rows=None):
        X = ctx.split(split).X_dense
        X = X if rows is None else X[rows]
        parts = [self.model.predict_proba(X[i : i + 200_000]) for i in range(0, len(X), 200_000)]
        return _full_probs(np.concatenate(parts), self.model.classes_, ctx.n_classes)


class RandomForestModel(_SklearnDense):
    name = "random_forest"
    family = "Bagged trees"
    why = "Many classes are hard threshold rules (V = 0, I_n >> I_ph, V > 750 V); bagged deep trees learn such rules reliably with almost no tuning."

    def _make(self, ctx):
        from sklearn.ensemble import RandomForestClassifier

        return RandomForestClassifier(
            n_estimators=150, min_samples_leaf=5, max_features="sqrt", n_jobs=ctx.n_threads, random_state=ctx.seed
        )


class ExtraTreesModel(_SklearnDense):
    name = "extra_trees"
    family = "Bagged trees"
    why = "Random split thresholds average out meter-specific quirks, which can help on never-seen meters; shows whether boosting adds anything over averaging."

    def _make(self, ctx):
        from sklearn.ensemble import ExtraTreesClassifier

        return ExtraTreesClassifier(
            n_estimators=150, min_samples_leaf=5, max_features="sqrt", n_jobs=ctx.n_threads, random_state=ctx.seed
        )


class DecisionTreeModel(_SklearnDense):
    name = "decision_tree"
    family = "Interpretable baseline"
    why = "One readable tree: grid, device and data-quality classes follow hard rules, so it should hold up there and show the price of full transparency elsewhere."

    def _make(self, ctx):
        from sklearn.tree import DecisionTreeClassifier

        return DecisionTreeClassifier(max_depth=14, min_samples_leaf=20, random_state=ctx.seed)


# ── Linear and instance-based ─────────────────────────────────────────────────


class LogisticRegressionModel(BenchModel):
    name = "logistic_regression"
    family = "Interpretable baseline"
    why = "Linear floor: the EWMA residuals already make most classes nearly linearly separable; if this scores high, the features carry the result."

    def fit(self, ctx):
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler

        X = ctx.train.X_dense[ctx.train_idx]
        self.scaler = StandardScaler().fit(X)
        self.model = LogisticRegression(C=1.0, max_iter=400, n_jobs=ctx.n_threads)
        self.model.fit(self._z(X), ctx.train.y[ctx.train_idx], sample_weight=ctx.train_w)
        self.train_rows = int(len(ctx.train_idx))
        return self

    def _z(self, X):
        return np.clip(self.scaler.transform(X), -10, 10)

    def predict_proba(self, ctx, split, rows=None):
        X = ctx.split(split).X_dense
        p = self.model.predict_proba(self._z(X if rows is None else X[rows]))
        return _full_probs(p, self.model.classes_, ctx.n_classes)


class KNNModel(BenchModel):
    name = "knn"
    family = "Instance-based"
    why = "Anomalies of one type look alike once features are scaled, so nearest labelled neighbours vote well; it is the learned cousin of the case matcher."

    def __init__(self, per_class: int = 3000, k: int = 15):
        self.per_class = per_class
        self.k = k

    def fit(self, ctx):
        from sklearn.neighbors import KNeighborsClassifier
        from sklearn.preprocessing import StandardScaler

        rng = np.random.default_rng(ctx.seed)
        y_sub = ctx.train.y[ctx.train_idx]
        keep = []
        for c in np.unique(y_sub):
            idx = np.flatnonzero(y_sub == c)
            keep.append(rng.choice(idx, size=min(self.per_class, len(idx)), replace=False))
        keep = np.sort(np.concatenate(keep))
        X = ctx.train.X_dense[ctx.train_idx[keep]]
        y = y_sub[keep]
        self.scaler = StandardScaler().fit(X)
        self.model = KNeighborsClassifier(n_neighbors=self.k, weights="distance", algorithm="brute", n_jobs=ctx.n_threads)
        self.model.fit(np.clip(self.scaler.transform(X), -10, 10), y)
        # kNN votes follow the reference set's (flattened) class mix; reweight to
        # the class mix every other model is trained for.
        ref_prior = np.bincount(y, minlength=ctx.n_classes) / len(y)
        target = ctx.class_prior_effective()
        self.prior_ratio = np.where(ref_prior > 0, target / np.maximum(ref_prior, 1e-12), 0.0)
        self.train_rows = int(len(y))
        return self

    def predict_proba(self, ctx, split, rows=None):
        X = ctx.split(split).X_dense
        X = np.clip(self.scaler.transform(X if rows is None else X[rows]), -10, 10)
        parts = [self.model.predict_proba(X[i : i + 50_000]) for i in range(0, len(X), 50_000)]
        p = _full_probs(np.concatenate(parts), self.model.classes_, ctx.n_classes) * self.prior_ratio
        # Smooth so that the hierarchy never sees an all-zero row.
        p = p + 1e-6
        return p / p.sum(axis=1, keepdims=True)

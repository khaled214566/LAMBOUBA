"""
Benchmark runner.

    python -m src.benchmark.run                         # every model
    python -m src.benchmark.run --models lightgbm,gru   # a subset (results are merged)
    python -m src.benchmark.run --cap-per-class 5000    # quicker, smaller budget

Writes ``reports/benchmark_v5/results.json`` and caches per-model test
predictions in ``data/v5/benchmark_cache/`` so the bootstrap and the report
can be rebuilt without retraining.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import platform
import subprocess
import time
import warnings
from pathlib import Path
from typing import Dict, List

import numpy as np

from src.benchmark.context import BenchContext, SequenceSplit
from src.benchmark.data import (
    V5_MODEL_DIR,
    V5_PROCESSED_DIR,
    DenseEncoder,
    SequenceScaler,
    build_tabular_split,
    load_split_frame,
    meter_start_index,
    raw_sequence_matrix,
    sequence_channels,
    stratified_subsample,
)
from src.benchmark.metrics import (
    apply_temperature,
    binary_detection,
    fit_temperature,
    hierarchical_predictions,
    meter_bootstrap,
    score_split,
    threshold_for_far,
)
from src.benchmark.models_neural import (
    AutoencoderModel,
    GRUModel,
    IsolationForestModel,
    MiniRocketModel,
    MLPModel,
    TCNModel,
)
from src.benchmark.models_tabular import (
    CatBoostModel,
    DecisionTreeModel,
    ExtraTreesModel,
    HistGBModel,
    KNNModel,
    LightGBMModel,
    LogisticRegressionModel,
    RandomForestModel,
    XGBoostDeployed,
    XGBoostSubsample,
)
from src.benchmark.rules import PhysicsRules
from src.data.config import PROJECT_ROOT

logger = logging.getLogger("benchmark")

RESULTS_DIR = PROJECT_ROOT / "reports" / "benchmark_v5"
CACHE_DIR = PROJECT_ROOT / "data" / "v5" / "benchmark_cache"
TEST_SPLITS = ["test_spatial", "test_temporal"]
REFERENCE = "xgboost_deployed"

REGISTRY = {
    m.name: m
    for m in [
        XGBoostDeployed,
        XGBoostSubsample,
        LightGBMModel,
        CatBoostModel,
        HistGBModel,
        RandomForestModel,
        ExtraTreesModel,
        DecisionTreeModel,
        LogisticRegressionModel,
        KNNModel,
        PhysicsRules,
        MLPModel,
        MiniRocketModel,
        TCNModel,
        GRUModel,
        IsolationForestModel,
        AutoencoderModel,
    ]
}


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT, text=True).strip()
    except Exception:  # pragma: no cover
        return "unknown"


def build_context(
    processed_dir: Path,
    model_dir: Path,
    cap_per_class: int,
    val_rows: int,
    window: int,
    need_sequences: bool,
    seed: int,
    n_threads: int,
    max_rows: int = 0,
) -> BenchContext:
    from src.models.xgboost_hybrid import HybridXGBoostDetector

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # sklearn version note on the pickled LabelEncoder
        detector = HybridXGBoostDetector.load(model_dir)
    classes = [str(c) for c in detector.label_encoder.classes_]

    frames = {}
    for name in ["train", "val"] + TEST_SPLITS:
        t0 = time.perf_counter()
        df = load_split_frame(name, processed_dir)
        if max_rows and len(df) > max_rows:  # smoke runs only: keep whole meters
            meters = df["meter_id"].drop_duplicates().to_numpy()
            keep = set(meters[: max(2, int(len(meters) * max_rows / len(df)))])
            df = df[df["meter_id"].isin(keep)].reset_index(drop=True)
        frames[name] = df
        logger.info("loaded %s: %s rows (%.1fs)", name, f"{len(df):,}", time.perf_counter() - t0)

    encoder = DenseEncoder()
    train_tab = build_tabular_split(detector, frames["train"], "train", classes, encoder)
    encoder.fit(train_tab.X_frame, detector.categorical_vocab_)
    train_tab.X_dense = encoder.transform(train_tab.X_frame)
    val_tab = build_tabular_split(detector, frames["val"], "val", classes, encoder)
    tests = {s: build_tabular_split(detector, frames[s], s, classes, encoder) for s in TEST_SPLITS}

    train_idx, train_w = stratified_subsample(train_tab.y, cap_per_class, len(classes), weight_alpha=detector.weight_alpha, seed=seed)
    rng = np.random.default_rng(seed)
    val_idx = np.sort(rng.choice(len(val_tab.y), size=min(val_rows, len(val_tab.y)), replace=False))

    ctx = BenchContext(
        classes=classes, detector=detector, train=train_tab, val=val_tab, tests=tests,
        train_idx=train_idx, train_w=train_w, val_idx=val_idx, window=window, seed=seed, n_threads=n_threads,
    )

    if need_sequences:
        normal_train = frames["train"][frames["train"]["label_tier1"] == "NORMAL"]
        sample = normal_train.sample(n=min(300_000, len(normal_train)), random_state=seed)
        scaler = SequenceScaler().fit(raw_sequence_matrix(sample))
        for name, df in frames.items():
            ctx.seq[name] = SequenceSplit(channels=sequence_channels(df, scaler), starts=meter_start_index(df["meter_id"].to_numpy()))
    logger.info("train subsample: %s rows; val subsample: %s rows", f"{len(train_idx):,}", f"{len(val_idx):,}")
    return ctx


def evaluate_model(model, ctx: BenchContext, deployed_val_far: float) -> Dict:
    """Fits one model and scores it on every test split."""
    res: Dict = {"name": model.name, **model.describe()}
    t0 = time.perf_counter()
    model.fit(ctx)
    res["fit_seconds"] = round(time.perf_counter() - t0, 1)
    res["train_rows"] = model.train_rows
    res["splits"] = {}

    if model.kind == "anomaly":
        val_scores = model.anomaly_score(ctx, "val", ctx.val_idx)
        normal_val = ctx.normal_rows(ctx.val, ctx.val_idx)
        pos = np.searchsorted(ctx.val_idx, normal_val)
        thr = threshold_for_far(val_scores[pos], deployed_val_far)
        res["threshold"] = {"value": float(thr), "matched_val_far": round(deployed_val_far, 5)}
        for split in TEST_SPLITS:
            t1 = time.perf_counter()
            s = model.anomaly_score(ctx, split)
            res["splits"][split] = {
                "binary": binary_detection(ctx.split(split).meta, s, s > thr),
                "inference_us_per_row": round(1e6 * (time.perf_counter() - t1) / len(s), 2),
            }
            np.savez_compressed(CACHE_DIR / f"{model.name}__{split}.npz", score=s.astype(np.float32), flag=(s > thr))
        return res

    temperature = 1.0
    if model.calibrated and model.name != REFERENCE:
        temperature = fit_temperature(model.predict_proba(ctx, "val", ctx.val_idx), ctx.val.y[ctx.val_idx])
    res["temperature"] = round(temperature, 3)

    for split in TEST_SPLITS:
        sp = ctx.split(split)
        t1 = time.perf_counter()
        probs = apply_temperature(model.predict_proba(ctx, split), temperature)
        elapsed = time.perf_counter() - t1
        preds = hierarchical_predictions(probs, ctx.classes, sp.ewma_alert)
        metrics = score_split(sp.meta, preds, split, calibrated=model.calibrated)
        metrics["binary"] = binary_detection(sp.meta, 1.0 - preds["p_normal"].to_numpy(), preds["pred_label_tier1"].to_numpy() != "NORMAL")
        metrics["inference_us_per_row"] = round(1e6 * elapsed / len(sp.y), 2)
        res["splits"][split] = metrics
        cls_index = {c: i for i, c in enumerate(ctx.classes)}
        np.savez_compressed(
            CACHE_DIR / f"{model.name}__{split}.npz",
            pred=np.array([cls_index[c] for c in preds["pred_label_25"]], dtype=np.int16),
            p_normal=preds["p_normal"].to_numpy(np.float32),
        )
        logger.info(
            "  %-22s %-13s tier2 macro-F1=%.4f tier1 macro-F1=%.4f FAR=%.4f ep-recall=%.4f (%.1fs)",
            model.name, split, metrics["tier2_macro_f1_present"], metrics["tier1_macro_f1"],
            metrics["normal_false_alarm_rate"], metrics["episodes"]["macro_episode_recall"], elapsed,
        )
    return res


def run_bootstrap(ctx: BenchContext, names: List[str], n_boot: int) -> Dict:
    out = {}
    for split in TEST_SPLITS:
        sp = ctx.split(split)
        preds = {}
        for n in names:
            f = CACHE_DIR / f"{n}__{split}.npz"
            if f.exists():
                z = np.load(f)
                if "pred" in z.files and len(z["pred"]) == len(sp.y):
                    preds[n] = z["pred"].astype(np.int64)
        if preds:
            out[split] = meter_bootstrap(
                sp.meta["meter_id"].to_numpy(), sp.y, preds, ctx.n_classes,
                reference=REFERENCE if REFERENCE in preds else None, n_boot=n_boot,
            )
    return out


def main(argv=None) -> Dict:
    ap = argparse.ArgumentParser(description="Benchmark challengers against the deployed XGBoost + EWMA detector (v5).")
    ap.add_argument("--models", default="all", help="comma-separated names, or 'all'. Known: " + ",".join(REGISTRY))
    ap.add_argument("--cap-per-class", type=int, default=25_000)
    ap.add_argument("--val-rows", type=int, default=120_000)
    ap.add_argument("--window", type=int, default=32)
    ap.add_argument("--n-boot", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--threads", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--processed-dir", type=Path, default=V5_PROCESSED_DIR)
    ap.add_argument("--model-dir", type=Path, default=V5_MODEL_DIR)
    ap.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    ap.add_argument("--max-rows", type=int, default=0, help="smoke runs: cap rows per split (whole meters)")
    ap.add_argument("--fresh", action="store_true", help="discard earlier results instead of merging")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    names = list(REGISTRY) if args.models == "all" else [m.strip() for m in args.models.split(",") if m.strip()]
    unknown = [n for n in names if n not in REGISTRY]
    if unknown:
        raise SystemExit(f"unknown models: {unknown}")
    if REFERENCE not in names:
        names = [REFERENCE] + names  # the reference sets the matched FAR and the bootstrap baseline

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    args.results_dir.mkdir(parents=True, exist_ok=True)
    results_path = args.results_dir / "results.json"
    results = {} if args.fresh or not results_path.exists() else json.loads(results_path.read_text(encoding="utf-8"))
    results.setdefault("models", {})

    need_seq = any(getattr(REGISTRY[n], "family", "").startswith("Sequence") for n in names)
    ctx = build_context(
        args.processed_dir, args.model_dir, args.cap_per_class, args.val_rows, args.window,
        need_seq, args.seed, args.threads, args.max_rows,
    )

    # Matched operating point for the label-free detectors: the deployed model's
    # row false-alarm rate on NORMAL validation rows.
    dep = XGBoostDeployed().fit(ctx)
    val_pred = hierarchical_predictions(dep.predict_proba(ctx, "val", ctx.val_idx), ctx.classes)
    normal_val = ctx.normal_rows(ctx.val, ctx.val_idx)
    pos = np.searchsorted(ctx.val_idx, normal_val)
    deployed_val_far = float(np.mean(val_pred["pred_label_tier1"].to_numpy()[pos] != "NORMAL"))

    for n in names:
        logger.info("=== %s ===", n)
        try:
            results["models"][n] = evaluate_model(REGISTRY[n](), ctx, deployed_val_far)
        except Exception as exc:  # keep the other models' results
            logger.exception("model %s failed", n)
            results["models"][n] = {"name": n, "error": f"{type(exc).__name__}: {exc}"}
        results_path.write_text(json.dumps(results, indent=2, default=float), encoding="utf-8")

    prev_setup = results.get("setup")
    results["bootstrap"] = run_bootstrap(ctx, list(results["models"]), args.n_boot)
    results["setup"] = {
        "git_commit": _git_commit(),
        "dataset": str(args.processed_dir.relative_to(PROJECT_ROOT)) if args.processed_dir.is_relative_to(PROJECT_ROOT) else str(args.processed_dir),
        "classes": ctx.classes,
        "rows": {"train": int(len(ctx.train.y)), "val": int(len(ctx.val.y)), **{s: int(len(ctx.split(s).y)) for s in TEST_SPLITS}},
        "meters": {s: int(ctx.split(s).meta["meter_id"].nunique()) for s in ["train", "val"] + TEST_SPLITS},
        "train_subsample_rows": int(len(ctx.train_idx)),
        "cap_per_class": args.cap_per_class,
        "val_subsample_rows": int(len(ctx.val_idx)),
        "window_minutes": args.window,
        "n_features_tabular": int(ctx.train.X_frame.shape[1]),
        "n_features_dense": int(ctx.train.X_dense.shape[1]),
        "n_channels_sequence": int(ctx.seq["train"].channels.shape[1]) if ctx.seq else None,
        "deployed_val_far": round(deployed_val_far, 5),
        "n_boot": args.n_boot,
        "seed": args.seed,
        "threads": args.threads,
        "python": platform.python_version(),
        "cpu": platform.processor(),
    }
    # A partial rerun (--models x) keeps setup fields it did not recompute.
    for k, v in (prev_setup or {}).items():
        if results["setup"].get(k) is None:
            results["setup"][k] = v
    results_path.write_text(json.dumps(results, indent=2, default=float), encoding="utf-8")
    logger.info("wrote %s", results_path)
    return results


if __name__ == "__main__":
    main()

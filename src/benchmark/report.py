"""
Builds ``reports/benchmark_v5/BENCHMARK.md`` (+ PNG charts) from results.json.

    python -m src.benchmark.report

Hand-written interpretation lives in ``reports/benchmark_v5/findings.md`` and is
inserted verbatim, so re-running the report never erases it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from src.benchmark.metrics import HARD_CLASSES
from src.benchmark.rules import RULES
from src.benchmark.run import REFERENCE, RESULTS_DIR

PRIMARY = "test_spatial"
SECONDARY = "test_temporal"

# Reference palette (dataviz skill): reference model in slot-1 blue, everything else recessive gray.
REF_COLOR = "#257de0"
OTHER_COLOR = "#9a9a9a"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
SEQ_CMAP = ["#f3f8fe", "#cfe2fa", "#9cc5f3", "#5fa2ea", "#257de0", "#1a5aa6", "#123d70"]


def _fmt(v, nd=4, pct=False):
    if v is None:
        return "—"
    if isinstance(v, str):
        return v
    return f"{100 * v:.2f}%" if pct else f"{v:.{nd}f}"


def _supervised(models: Dict) -> List[str]:
    return [n for n, m in models.items() if "error" not in m and m.get("kind") == "supervised"]


def _rank(models: Dict, split: str) -> List[str]:
    return sorted(_supervised(models), key=lambda n: -models[n]["splits"][split]["tier2_macro_f1_present"])


# ── Charts ────────────────────────────────────────────────────────────────────


def _style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9, length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_macro_f1(res: Dict, out: Path, split: str) -> Optional[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    boot = res.get("bootstrap", {}).get(split, {})
    names = [n for n in _rank(res["models"], split)][::-1]
    if not names:
        return None
    vals = [res["models"][n]["splits"][split]["tier2_macro_f1_present"] for n in names]
    lo = [boot.get(n, {}).get("ci_low", v) for n, v in zip(names, vals)]
    hi = [boot.get(n, {}).get("ci_high", v) for n, v in zip(names, vals)]
    colors = [REF_COLOR if n == REFERENCE else OTHER_COLOR for n in names]

    fig, ax = plt.subplots(figsize=(8.5, 0.38 * len(names) + 1.4), dpi=150)
    y = np.arange(len(names))
    ax.hlines(y, lo, hi, color=colors, linewidth=2, alpha=0.55)
    ax.scatter(vals, y, color=colors, s=46, zorder=3, edgecolor="white", linewidth=2)
    for yi, v, h in zip(y, vals, hi):
        ax.text(max(v, h) + 0.004, yi, f"{v:.3f}", va="center", fontsize=8.5, color=TEXT)
    ax.set_yticks(y, names, fontsize=9, color=TEXT)
    xmin = max(0.0, min(lo) - 0.03)
    ax.set_xlim(xmin, 1.02)
    ax.set_xlabel("Tier-2 macro-F1 (25 classes) — dot = point estimate, line = 95% meter-bootstrap CI", fontsize=8.5, color=TEXT_2)
    ax.set_title(f"Tier-2 macro-F1 on {split} (blue = deployed XGBoost)", loc="left", fontsize=11, color=TEXT)
    _style(ax)
    fig.tight_layout()
    path = out / f"macro_f1_{split}.png"
    fig.savefig(path)
    plt.close(fig)
    return path.name


def chart_hard_classes(res: Dict, out: Path, split: str) -> Optional[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    names = _rank(res["models"], split)
    classes = [c for c in HARD_CLASSES if c in res["models"][names[0]]["splits"][split]["per_class_f1"]]
    M = np.array([[res["models"][n]["splits"][split]["per_class_f1"].get(c, np.nan) for c in classes] for n in names])
    cmap = LinearSegmentedColormap.from_list("seq", SEQ_CMAP)

    fig, ax = plt.subplots(figsize=(1.05 * len(classes) + 3, 0.36 * len(names) + 1.8), dpi=150)
    vmin = float(np.nanmin(M)) if np.isfinite(M).any() else 0.0
    ax.imshow(M, cmap=cmap, vmin=max(0.0, vmin), vmax=100, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            v = M[i, j]
            if np.isfinite(v):
                frac = (v - vmin) / max(1e-9, 100 - vmin)
                ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=7.5, color="white" if frac > 0.6 else TEXT)
    ax.set_xticks(range(len(classes)), [c.replace("_", " ") for c in classes], rotation=30, ha="right", fontsize=8.5, color=TEXT)
    ax.set_yticks(range(len(names)), names, fontsize=8.5, color=TEXT)
    for t in ax.get_yticklabels():
        if t.get_text() == REFERENCE:
            t.set_fontweight("bold")
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(f"F1 (%) on the hardest classes — {split}", loc="left", fontsize=11, color=TEXT)
    fig.tight_layout()
    path = out / f"hard_classes_{split}.png"
    fig.savefig(path)
    plt.close(fig)
    return path.name


def chart_speed(res: Dict, out: Path, split: str) -> Optional[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = _rank(res["models"], split)
    xs = [max(res["models"][n]["splits"][split]["inference_us_per_row"], 0.05) for n in names]
    ys = [res["models"][n]["splits"][split]["tier2_macro_f1_present"] for n in names]
    fig, ax = plt.subplots(figsize=(8.5, 5), dpi=150)
    for n, x, y in zip(names, xs, ys):
        c = REF_COLOR if n == REFERENCE else OTHER_COLOR
        ax.scatter([x], [y], s=60, color=c, edgecolor="white", linewidth=2, zorder=3)
        ax.annotate(n, (x, y), xytext=(6, 3), textcoords="offset points", fontsize=8, color=TEXT)
    ax.set_xscale("log")
    ax.set_xlabel("Inference time per row (µs, log scale, single CPU process)", fontsize=9, color=TEXT_2)
    ax.set_ylabel("Tier-2 macro-F1", fontsize=9, color=TEXT_2)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_title(f"Accuracy vs. inference cost — {split}", loc="left", fontsize=11, color=TEXT)
    _style(ax)
    fig.tight_layout()
    path = out / f"speed_{split}.png"
    fig.savefig(path)
    plt.close(fig)
    return path.name


# ── Markdown ──────────────────────────────────────────────────────────────────


def build_markdown(res: Dict, charts: Dict[str, Optional[str]], findings: str) -> str:
    models = res["models"]
    setup = res.get("setup", {})
    boot = res.get("bootstrap", {})
    L: List[str] = []
    w = L.append

    w("# Model benchmark — challengers vs. the deployed XGBoost + EWMA detector (v5)\n")
    w(f"Generated by `python -m src.benchmark.report` from `reports/benchmark_v5/results.json` "
      f"(commit `{setup.get('git_commit', '?')}`, seed {setup.get('seed', '?')}).\n")

    if findings.strip():
        w(findings.strip() + "\n")

    # ── Setup
    w("## 1. What was compared, and how\n")
    rows = setup.get("rows", {})
    meters = setup.get("meters", {})
    w("| Split | Rows | Meters | Role |")
    w("|---|---|---|---|")
    roles = {
        "train": "fit every model (challengers: stratified subsample, see below)",
        "val": f"early stopping, temperature calibration, unsupervised thresholds ({setup.get('val_subsample_rows', '?'):,} random rows)" if isinstance(setup.get('val_subsample_rows'), int) else "early stopping / calibration",
        "test_spatial": "**primary score**: whole cable segments never seen in training",
        "test_temporal": "secondary score: known meters, later days",
    }
    for s in ["train", "val", "test_spatial", "test_temporal"]:
        if s in rows:
            w(f"| `{s}` | {rows[s]:,} | {meters.get(s, '?')} | {roles[s]} |")
    w("")
    w("**Same inputs for everyone.**")
    w(f"- *Tabular models* get the deployed detector's {setup.get('n_features_tabular', 50)} causal features, built with the deployed, "
      "already-fitted EWMA monitor, so the residual features are identical for every model "
      f"({setup.get('n_features_dense', '?')} columns after one-hot encoding for models that need a dense matrix).")
    w(f"- *Sequence models* get only raw per-minute telemetry: a causal window of the last {setup.get('window_minutes', 32)} minutes per meter, "
      f"{setup.get('n_channels_sequence', '?')} channels (electrical values, per-row residuals, meter flags, breaker and diagnostic state). "
      "No rolling means and no EWMA: they must learn their own temporal summary. Windows never read the future or another meter.\n")
    w("**Same training budget.** Classical models cannot all fit 2.25 M rows on a CPU in reasonable time, so every challenger trains on the same "
      f"class-stratified subsample: at most {setup.get('cap_per_class', '?'):,} rows per class, {setup.get('train_subsample_rows', 0):,} rows in total. "
      "Sample weights undo the subsampling and then apply the deployed recipe's tempered class balancing (`w_c = balanced_c^0.5`), so each model optimises "
      "the same objective as the deployed detector. The deployed model itself was trained on all rows, so the row `xgboost_same_budget` "
      "(identical recipe on the subsample) shows how much of any gap is just the smaller training set.\n")
    w("**Same decision rule.** Every probabilistic model is temperature-calibrated on validation, then decoded exactly like the deployed "
      "detector: sum the class probabilities per Tier-1 group, choose the group, then choose the best class inside it.\n")
    w("**Same scoring code.** Row metrics come from `src/models/evaluate.py`, episode metrics from `src/models/episode_eval.py` "
      "(an episode counts as detected when 2 of 5 consecutive rows are right), calibration from `compute_ece`.\n")
    w(f"**Uncertainty.** Rows from one meter are not independent, so confidence intervals resample whole meters "
      f"({setup.get('n_boot', 1000)} cluster-bootstrap resamples). Differences versus the deployed model are *paired* "
      "(same resampled meters for both), which is far tighter than comparing two separate intervals.\n")

    # ── Models
    w("## 2. The models and why each could work\n")
    w("| Model | Family | Train rows | Why it should work here |")
    w("|---|---|---|---|")
    for n, m in models.items():
        tr = m.get("train_rows")
        w(f"| `{n}` | {m.get('family', '')} | {f'{tr:,}' if isinstance(tr, int) else '—'} | {m.get('why', '')} |")
    w("")
    errs = {n: m["error"] for n, m in models.items() if "error" in m}
    if errs:
        w("**Models that failed to run:** " + "; ".join(f"`{n}`: {e}" for n, e in errs.items()) + "\n")

    # ── Headline
    for split in [PRIMARY, SECONDARY]:
        ranked = _rank(models, split)
        if not ranked:
            continue
        b = boot.get(split, {})
        sec = "3" if split == PRIMARY else "4"
        w(f"## {sec}. Results on `{split}`" + (" (primary)" if split == PRIMARY else "") + "\n")
        if charts.get(f"f1_{split}"):
            w(f"![Tier-2 macro-F1 on {split}]({charts[f'f1_{split}']})\n")
        w("| # | Model | Tier-2 macro-F1 [95% CI] | Δ vs deployed [95% CI] | P(better) | Tier-1 macro-F1 | Tier-2 acc. | Normal FAR | Episode recall | False alerts / meter-day | ECE | µs / row | Fit (s) |")
        w("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for i, n in enumerate(ranked, 1):
            s = models[n]["splits"][split]
            bb = b.get(n, {})
            ci = f"{_fmt(s['tier2_macro_f1_present'])} [{_fmt(bb.get('ci_low'))}, {_fmt(bb.get('ci_high'))}]" if bb else _fmt(s["tier2_macro_f1_present"])
            if n == REFERENCE:
                d, pb = "reference", "—"
            elif "delta_vs_ref" in bb:
                d = f"{bb['delta_vs_ref']:+.4f} [{bb['delta_ci_low']:+.4f}, {bb['delta_ci_high']:+.4f}]"
                pb = f"{bb['p_better']:.2f}"
            else:
                d, pb = "—", "—"
            name = f"**`{n}`**" if n == REFERENCE else f"`{n}`"
            w(f"| {i} | {name} | {ci} | {d} | {pb} | {_fmt(s['tier1_macro_f1'])} | {_fmt(s['tier2_accuracy'])} | "
              f"{_fmt(s['normal_false_alarm_rate'], pct=True)} | {_fmt(s['episodes']['macro_episode_recall'])} | "
              f"{_fmt(s['episodes']['false_alerts_per_meter_day'], 3)} | {_fmt(s.get('ece_tier1'), 4)} | "
              f"{s['inference_us_per_row']:.2f} | {models[n].get('fit_seconds', 0):.0f} |")
        w("")
        w("*How to read Δ:* the interval is for the paired difference in Tier-2 macro-F1 against the deployed model over meter resamples. "
          "If it contains 0, the two models are not distinguishable on this split. *P(better)* is the share of resamples in which the challenger wins. "
          "ECE is blank for hard-label models (rules), where confidence is always 1.\n")

        if charts.get(f"hard_{split}"):
            w(f"![Hard classes on {split}]({charts[f'hard_{split}']})\n")
        classes = [c for c in HARD_CLASSES if c in models[ranked[0]]["splits"][split]["per_class_f1"]]
        w(f"**Per-class F1 (%) on the classes that separate the models — `{split}`**\n")
        w("| Model | " + " | ".join(f"`{c}`" for c in classes) + " |")
        w("|---|" + "---|" * len(classes))
        for n in ranked:
            pc = models[n]["splits"][split]["per_class_f1"]
            w(f"| `{n}` | " + " | ".join(f"{pc.get(c, float('nan')):.1f}" for c in classes) + " |")
        w("")

        w(f"**Episode recall and median detection delay on drift / bias / cover tampers — `{split}`**\n")
        ep_classes = [c for c in ["meter_drift", "constant_bias", "tamper_top_cover", "tamper_terminal_cover", "energy_power_mismatch"]
                      if c in models[ranked[0]]["splits"][split]["episodes"]["per_class"]]
        w("| Model | " + " | ".join(f"`{c}` recall / delay" for c in ep_classes) + " |")
        w("|---|" + "---|" * len(ep_classes))
        for n in ranked:
            pe = models[n]["splits"][split]["episodes"]["per_class"]
            cells = []
            for c in ep_classes:
                e = pe.get(c, {})
                dly = e.get("median_delay_min")
                cells.append(f"{100 * e.get('episode_recall', 0):.1f}% / {'—' if dly is None else f'{dly:.0f} min'}")
            w(f"| `{n}` | " + " | ".join(cells) + " |")
        w("")

        if split == PRIMARY and charts.get(f"speed_{split}"):
            w(f"![Speed vs accuracy]({charts[f'speed_{split}']})\n")

    # ── Binary detection
    w("## 5. Binary detection: \"is anything wrong?\" — including the label-free models\n")
    w(f"Isolation Forest and the autoencoder never see an anomaly label. Their alarm threshold is set so that their row false-alarm rate on "
      f"NORMAL validation rows equals the deployed model's ({_fmt(setup.get('deployed_val_far'), pct=True)}), which puts every detector at "
      "the same operating point. For supervised models, \"anomalous\" means the predicted Tier-1 group is not NORMAL and the score is 1 − P(NORMAL).\n")
    groups = ["GENUINE_GRID_EVENT", "EQUIPMENT_FAULT", "FALSIFICATION_ATTACK", "DATA_QUALITY_ISSUE"]
    w("| Model | AUROC | Row recall | Row FAR | Episode recall | " + " | ".join(f"{g.split('_')[0].title()} ep. recall" for g in groups) + " |")
    w("|---|---|---|---|---|" + "---|" * len(groups))
    order = sorted([n for n, m in models.items() if "error" not in m],
                   key=lambda n: -(models[n]["splits"][PRIMARY]["binary"].get("episode_recall") or 0))
    for n in order:
        bd = models[n]["splits"][PRIMARY]["binary"]
        pg = bd.get("per_group", {})
        w(f"| `{n}` | {_fmt(bd.get('auroc'))} | {_fmt(bd['row_recall'], pct=True)} | {_fmt(bd['row_far'], pct=True)} | "
          f"{_fmt(bd.get('episode_recall'), pct=True)} | " + " | ".join(_fmt(pg.get(g, {}).get("episode_recall"), pct=True) for g in groups) + " |")
    w(f"\n*Split: `{PRIMARY}`. Group columns: share of that group's anomaly episodes caught by the 2-of-5 rule.*\n")

    # ── Rules appendix
    w("## 6. Appendix — the physics-rule decision list\n")
    w("Applied top to bottom; the first rule that fires names the class. No training data is used.\n")
    w("| # | Class | Rule |")
    w("|---|---|---|")
    for i, (c, r) in enumerate(RULES, 1):
        w(f"| {i} | `{c}` | {r} |")
    w("")

    w("## 7. Reproduce\n")
    w("```powershell\npython -m pip install lightgbm catboost torch\npython -m src.benchmark.run --fresh        # all models, ~2 h on 14 CPU threads\npython -m src.benchmark.report\n```\n")
    w(f"Environment: Python {setup.get('python', '?')}, {setup.get('threads', '?')} threads, CPU only. "
      "Fit and inference times are single-run wall-clock numbers on that machine; treat them as relative, not absolute.\n")
    return "\n".join(L)


def main(results_dir: Path = RESULTS_DIR) -> Path:
    res = json.loads((results_dir / "results.json").read_text(encoding="utf-8"))
    charts: Dict[str, Optional[str]] = {}
    for split in [PRIMARY, SECONDARY]:
        if _rank(res["models"], split):
            charts[f"f1_{split}"] = chart_macro_f1(res, results_dir, split)
            charts[f"hard_{split}"] = chart_hard_classes(res, results_dir, split)
    charts[f"speed_{PRIMARY}"] = chart_speed(res, results_dir, PRIMARY)
    findings_path = results_dir / "findings.md"
    findings = findings_path.read_text(encoding="utf-8") if findings_path.exists() else ""
    out = results_dir / "BENCHMARK.md"
    out.write_text(build_markdown(res, charts, findings), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(main())

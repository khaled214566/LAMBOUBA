"""
Physics-rule baseline: an ordered decision list of MS212 signal thresholds.

No learning. Each rule reads one physical quantity or one meter flag, and the
first rule that fires names the class. Thresholds come from the MS212 limits
and the generator's injection ranges (PROJECT_STATUS.md, section 2), so this is
the score you get from domain knowledge alone. It tells us where machine
learning actually adds value.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.benchmark.context import BenchContext
from src.benchmark.models_tabular import BenchModel

# (class, short rule text) in decision order — also printed in the report.
RULES = [
    ("missing_data", "voltage is NaN"),
    ("power_cut", "mains_power_cut flag, or breaker OPEN, or f = 0 Hz"),
    ("device_fault", "V = 0 and auto-diagnostic = ERROR"),
    ("dropout", "V = 0 with breaker CLOSED"),
    ("random_corruption", "V > 400 V (impossible on LV)"),
    ("frequency_deviation", "|f − 50| > 0.5 Hz"),
    ("overvoltage", "V ≥ 250 V"),
    ("undervoltage", "V ≤ 205 V"),
    ("tamper_multiple", "auto-diagnostic = ALARM, or magnetic + terminal-cover flags"),
    ("tamper_magnetic", "magnetic_field_detected flag"),
    ("tamper_io_swap", "io_swap flag"),
    ("tamper_phase_neutral_swap", "phase_neutral_swap flag, or I_n < 0.2 A while load > 0.1 kW"),
    ("neutral_disturbance", "neutral_disturbance flag"),
    ("tamper_top_cover", "top_cover_opened flag"),
    ("tamper_terminal_cover", "terminal_cover_opened flag"),
    ("overcurrent", "I_n ≥ 60 A (80 A meter)"),
    ("neutral_current_imbalance", "I_n / I_ph ≥ 2.4"),
    ("poor_power_factor", "PF-variation flag, or PF < 0.65"),
    ("energy_power_mismatch", "1.3 ≤ I_n / I_ph < 2.4"),
    ("constant_bias / meter_drift", "EWMA residual-power alert (rising side → drift, else bias)"),
    ("normal_export_q2 / q3", "export > 0: Q2 if q2 kvar ≥ q3 kvar, else Q3"),
    ("normal_capacitive_q4", "q4 kvar > q1 kvar"),
    ("normal", "otherwise"),
]


def rule_labels(X: pd.DataFrame, ewma_h: float) -> np.ndarray:
    """Applies the decision list to the deployed feature frame."""
    n = len(X)
    out = np.full(n, "", dtype=object)

    def g(col, default=0.0):
        return X[col].astype(np.float64).to_numpy() if col in X.columns else np.full(n, default)

    v = g("voltage_V")
    f = g("frequency_Hz")
    dev = g("abs_freq_dev_Hz")
    i_n = g("neutral_current_A")
    i_ph = g("derived_phase_current_A")
    load = g("derived_load_kW")
    export = g("derived_export_kW")
    pf = g("derived_power_factor", 1.0)
    ratio = np.where(i_ph > 0.05, i_n / np.maximum(i_ph, 1e-6), 1.0)
    diag = X["auto_diagnostic"].astype(str).to_numpy()
    breaker = X["breaker_state"].astype(str).to_numpy()
    flag = lambda c: g(c) > 0.5  # noqa: E731
    ewma_pos = g("residual_power_kW_ewma_pos")
    ewma_neg = g("residual_power_kW_ewma_neg")
    ewma_score = g("residual_power_kW_monitoring_score")
    q1, q2, q3, q4 = (g(f"derived_q{k}_kvar") for k in (1, 2, 3, 4))

    def assign(mask, label):
        sel = mask & (out == "")
        out[sel] = label

    nan_v = np.isnan(v)
    vv = np.nan_to_num(v, nan=230.0)
    assign(nan_v, "missing_data")
    assign(flag("mains_power_cut") | (breaker == "OPEN") | (np.nan_to_num(f, nan=50.0) < 1.0), "power_cut")
    assign((vv < 1.0) & (diag == "ERROR"), "device_fault")
    assign(vv < 1.0, "dropout")
    assign(vv > 400.0, "random_corruption")
    assign(np.nan_to_num(dev) > 0.5, "frequency_deviation")
    assign(vv >= 250.0, "overvoltage")
    assign(vv <= 205.0, "undervoltage")
    assign((diag == "ALARM") | (flag("magnetic_field_detected") & flag("terminal_cover_opened")), "tamper_multiple")
    assign(flag("magnetic_field_detected"), "tamper_magnetic")
    assign(flag("io_swap"), "tamper_io_swap")
    assign(flag("phase_neutral_swap") | ((np.nan_to_num(i_n, nan=1.0) < 0.2) & (load > 0.1)), "tamper_phase_neutral_swap")
    assign(flag("neutral_disturbance"), "neutral_disturbance")
    assign(flag("top_cover_opened"), "tamper_top_cover")
    assign(flag("terminal_cover_opened"), "tamper_terminal_cover")
    assign(np.nan_to_num(i_n) >= 60.0, "overcurrent")
    assign(ratio >= 2.4, "neutral_current_imbalance")
    assign(flag("power_factor_variation_detected") | (pf < 0.65), "poor_power_factor")
    assign((ratio >= 1.3) & (ratio < 2.4), "energy_power_mismatch")
    alert = ewma_score > ewma_h
    assign(alert & (ewma_pos >= ewma_neg) & (ewma_score < 2.0 * ewma_h), "meter_drift")
    assign(alert, "constant_bias")
    exporting = export > 0.0
    assign(exporting & (q2 >= q3), "normal_export_q2")
    assign(exporting, "normal_export_q3")
    assign(q4 > q1, "normal_capacitive_q4")
    assign(np.ones(n, dtype=bool), "normal")
    return out


class PhysicsRules(BenchModel):
    name = "physics_rules"
    family = "Interpretable baseline"
    calibrated = False
    why = "Most classes are defined by a physical limit or a meter flag, so thresholds alone should catch them; the gap to ML shows where learning is needed."

    def fit(self, ctx: BenchContext):
        self.h = float(ctx.detector.ewma.h)
        self.cls_index = {c: i for i, c in enumerate(ctx.classes)}
        self.train_rows = 0
        return self

    def predict_proba(self, ctx, split, rows=None):
        X = ctx.split(split).X_frame
        X = X if rows is None else X.iloc[rows]
        labels = rule_labels(X, self.h)
        p = np.zeros((len(X), ctx.n_classes))
        p[np.arange(len(X)), [self.cls_index[c] for c in labels]] = 1.0
        return p

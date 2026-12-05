"""Tests for episode-level evaluation (src/models/episode_eval.py)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.models.episode_eval import (
    evaluate_episodes,
    first_confirmation_index,
    segment_episodes,
)


# ── segment_episodes ─────────────────────────────────────────────────────────

def test_segment_episodes_splits_on_meter_and_label_change():
    meters = ["M1", "M1", "M1", "M2", "M2"]
    labels = ["normal", "normal", "tamper_top_cover", "tamper_top_cover", "normal"]
    eps = segment_episodes(meters, labels)
    # M1/normal, M1/tamper, M2/tamper, M2/normal -> 4 distinct episodes
    assert eps.tolist() == [0, 0, 1, 2, 3]


def test_segment_episodes_empty_input():
    assert segment_episodes([], []).tolist() == []


def test_segment_episodes_same_label_different_meters_are_separate():
    eps = segment_episodes(["M1", "M2"], ["normal", "normal"])
    assert eps.tolist() == [0, 1]


# ── first_confirmation_index ─────────────────────────────────────────────────

def test_first_confirmation_k1_is_first_hit():
    hits = np.array([False, False, True, False])
    assert first_confirmation_index(hits, k=1, n=5) == 2


def test_first_confirmation_requires_k_within_window():
    # Two hits 6 apart never co-occur inside a 5-row window.
    hits = np.array([True, False, False, False, False, False, True])
    assert first_confirmation_index(hits, k=2, n=5) is None


def test_first_confirmation_fires_when_window_satisfied():
    hits = np.array([True, False, False, True, False])
    # rows 0..3 contain 2 hits within a trailing window of 5 -> confirm at 3
    assert first_confirmation_index(hits, k=2, n=5) == 3


def test_first_confirmation_no_hits_returns_none():
    assert first_confirmation_index(np.zeros(10, dtype=bool), k=1, n=5) is None


def test_first_confirmation_empty_returns_none():
    assert first_confirmation_index(np.array([], dtype=bool)) is None


def test_first_confirmation_rejects_k_greater_than_n():
    with pytest.raises(ValueError):
        first_confirmation_index(np.ones(5, dtype=bool), k=6, n=5)


# ── evaluate_episodes ────────────────────────────────────────────────────────

def _frame(rows):
    """rows: list of (meter, minute_offset, true_25, tier1, pred_25, pred_tier1)."""
    base = pd.Timestamp("2026-11-13T00:00:00Z")
    df_eval = pd.DataFrame(
        {
            "meter_id": [r[0] for r in rows],
            "event_timestamp": [base + pd.Timedelta(minutes=r[1]) for r in rows],
            "label_25": [r[2] for r in rows],
            "label_tier1": [r[3] for r in rows],
        }
    )
    preds = pd.DataFrame(
        {
            "pred_label_25": [r[4] for r in rows],
            "pred_label_tier1": [r[5] for r in rows],
        }
    )
    return df_eval, preds


def test_intermittent_evidence_missed_per_row_but_caught_per_episode():
    """The core claim: a class whose evidence appears in only some minutes is
    heavily penalised row-wise yet fully detected episode-wise."""
    rows = []
    # One 10-minute cover-tamper episode; model is right on only 3 of 10 rows.
    correct_at = {2, 5, 6}
    for i in range(10):
        ok = i in correct_at
        rows.append(
            (
                "M1",
                i,
                "tamper_top_cover",
                "FALSIFICATION_ATTACK",
                "tamper_top_cover" if ok else "normal",
                "FALSIFICATION_ATTACK" if ok else "NORMAL",
            )
        )
    df_eval, preds = _frame(rows)
    out = evaluate_episodes(df_eval, preds, "unit", k=2, n=5)

    cls = out["per_class"]["tamper_top_cover"]
    assert cls["episodes_total"] == 1
    assert cls["row_recall"] == 0.3           # 3/10 rows correct
    assert cls["episode_recall"] == 1.0       # but the episode is caught
    # hits at 2,5,6 -> at row 5 the trailing window (rows 1..5) holds hits 2 and 5
    assert cls["median_delay_min"] == 5.0


def test_episode_missed_when_confirmation_never_holds():
    rows = []
    for i in range(10):
        ok = i == 4  # a single isolated correct row cannot satisfy k=2
        rows.append(
            (
                "M1", i, "meter_drift", "DATA_QUALITY_ISSUE",
                "meter_drift" if ok else "normal",
                "DATA_QUALITY_ISSUE" if ok else "NORMAL",
            )
        )
    df_eval, preds = _frame(rows)
    out = evaluate_episodes(df_eval, preds, "unit", k=2, n=5)
    cls = out["per_class"]["meter_drift"]
    assert cls["episodes_detected"] == 0
    assert cls["episode_recall"] == 0.0
    assert cls["median_delay_min"] is None


def test_tier1_credit_when_subclass_is_confused_within_group():
    """Predicting the wrong tamper subclass still counts at Tier-1 level."""
    rows = [
        ("M1", i, "tamper_top_cover", "FALSIFICATION_ATTACK",
         "tamper_terminal_cover", "FALSIFICATION_ATTACK")
        for i in range(6)
    ]
    df_eval, preds = _frame(rows)
    out = evaluate_episodes(df_eval, preds, "unit", k=2, n=5)
    cls = out["per_class"]["tamper_top_cover"]
    assert cls["episode_recall"] == 0.0
    assert cls["episode_recall_tier1"] == 1.0


def test_two_episodes_on_same_meter_are_counted_separately():
    rows = []
    for i in range(6):  # episode 1, detected
        rows.append(("M1", i, "tamper_magnetic", "FALSIFICATION_ATTACK",
                     "tamper_magnetic", "FALSIFICATION_ATTACK"))
    for i in range(6, 12):  # normal gap
        rows.append(("M1", i, "normal", "NORMAL", "normal", "NORMAL"))
    for i in range(12, 18):  # episode 2, missed
        rows.append(("M1", i, "tamper_magnetic", "FALSIFICATION_ATTACK",
                     "normal", "NORMAL"))
    df_eval, preds = _frame(rows)
    out = evaluate_episodes(df_eval, preds, "unit", k=2, n=5)
    cls = out["per_class"]["tamper_magnetic"]
    assert cls["episodes_total"] == 2
    assert cls["episodes_detected"] == 1
    assert cls["episode_recall"] == 0.5


def test_false_alerts_counted_once_per_event_not_per_row():
    """A single sustained false alarm on NORMAL is one alert, not many."""
    rows = []
    for i in range(40):
        # rows 10-19 are a sustained wrong prediction
        wrong = 10 <= i < 20
        rows.append(
            ("M1", i, "normal", "NORMAL",
             "tamper_magnetic" if wrong else "normal",
             "FALSIFICATION_ATTACK" if wrong else "NORMAL")
        )
    df_eval, preds = _frame(rows)
    out = evaluate_episodes(df_eval, preds, "unit", k=2, n=5)
    assert out["false_alert_episodes"] == 1
    assert out["per_class"] == {}  # no anomaly episodes present


def test_isolated_single_row_false_positive_is_suppressed():
    rows = [("M1", i, "normal", "NORMAL",
             "tamper_magnetic" if i == 15 else "normal",
             "FALSIFICATION_ATTACK" if i == 15 else "NORMAL")
            for i in range(40)]
    df_eval, preds = _frame(rows)
    out = evaluate_episodes(df_eval, preds, "unit", k=2, n=5)
    assert out["false_alert_episodes"] == 0


def test_false_alerts_per_meter_day_normalisation():
    # 1440 normal rows = exactly one meter-day, with one sustained false alert.
    rows = [("M1", i, "normal", "NORMAL",
             "tamper_magnetic" if 100 <= i < 110 else "normal",
             "FALSIFICATION_ATTACK" if 100 <= i < 110 else "NORMAL")
            for i in range(1440)]
    df_eval, preds = _frame(rows)
    out = evaluate_episodes(df_eval, preds, "unit", k=2, n=5)
    assert out["false_alert_episodes"] == 1
    assert out["false_alerts_per_meter_day"] == pytest.approx(1.0, abs=1e-6)


def test_unsorted_input_is_handled():
    """Rows arriving out of chronological order must not fragment episodes."""
    rows = [("M1", i, "tamper_io_swap", "FALSIFICATION_ATTACK",
             "tamper_io_swap", "FALSIFICATION_ATTACK") for i in range(8)]
    df_eval, preds = _frame(rows)
    order = [5, 0, 3, 7, 1, 6, 2, 4]
    df_shuf = df_eval.iloc[order].reset_index(drop=True)
    preds_shuf = preds.iloc[order].reset_index(drop=True)
    out = evaluate_episodes(df_shuf, preds_shuf, "unit", k=2, n=5)
    assert out["per_class"]["tamper_io_swap"]["episodes_total"] == 1


def test_macro_recalls_reported():
    rows = []
    for i in range(6):
        rows.append(("M1", i, "tamper_magnetic", "FALSIFICATION_ATTACK",
                     "tamper_magnetic", "FALSIFICATION_ATTACK"))
    for i in range(6, 12):
        rows.append(("M2", i, "meter_drift", "DATA_QUALITY_ISSUE",
                     "normal", "NORMAL"))
    df_eval, preds = _frame(rows)
    out = evaluate_episodes(df_eval, preds, "unit", k=2, n=5)
    assert out["macro_episode_recall"] == 0.5
    assert out["anomaly_episodes_total"] == 2


def test_missing_columns_raise():
    df_eval, preds = _frame([("M1", 0, "normal", "NORMAL", "normal", "NORMAL")])
    with pytest.raises(KeyError):
        evaluate_episodes(df_eval.drop(columns=["label_25"]), preds, "unit")
    with pytest.raises(KeyError):
        evaluate_episodes(df_eval, preds.drop(columns=["pred_label_25"]), "unit")


def test_misaligned_lengths_raise():
    df_eval, preds = _frame([("M1", i, "normal", "NORMAL", "normal", "NORMAL") for i in range(4)])
    with pytest.raises(ValueError):
        evaluate_episodes(df_eval, preds.iloc[:2], "unit")

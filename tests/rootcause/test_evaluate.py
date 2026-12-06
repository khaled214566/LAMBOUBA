import pandas as pd

from src.rootcause.eval_set import build_eval_set, eligible_events
from src.rootcause.evaluate import score
from src.rootcause.validate import check_verdict, ungrounded_numbers
from src.rootcause.verdict import FAMILY_LOOKS_WRONG, Verdict


def _v(cause, runner=None, fam=None):
    return Verdict(cause, runner, 0.6, fam, [], [], "", "rule", [], {}, 0.0)


def _e(tf, pf, cause, trap=False, xf=False):
    return dict(true_family=tf, predicted_family=pf, true_cause=cause, is_trap=trap, cross_family=xf,
                trap_kind="k" if trap else None)


def test_score_groups():
    e = [_e("F1", "F1", "surge_damage"), _e("F4", "F5", "cable_fault", True, True)]
    v = [_v("surge_damage", "bad_batch"), _v(FAMILY_LOOKS_WRONG, None, "F4")]
    s = score(e, v)
    assert s["group_a"]["n"] == 1 and s["group_a"]["top1"] == 1.0
    assert s["group_b"]["mismatch_detected"] == 1.0 and s["group_b"]["suggested_family_correct"] == 1.0


def test_family_looks_wrong_on_correct_family_is_wrong_and_top2_counts_runner_up():
    e = [_e("F1", "F1", "surge_damage"), _e("F1", "F1", "bad_batch")]
    v = [_v(FAMILY_LOOKS_WRONG, None, "F4"), _v("surge_damage", "bad_batch")]
    s = score(e, v)
    assert s["group_a"]["top1"] == 0.0 and s["group_a"]["top2"] == 0.5
    assert 0 < s["group_a"]["chance"] < 0.5 and "F1" in s["group_a"]["per_family"]


def test_ungrounded_numbers():
    outs = ['{"v_max": 262.43, "error_minutes": 14, "kwh_vs_own_history_pct": -41}']
    assert ungrounded_numbers("Peak 262.4 V for 14 min on MS212-TN-0005 at 2026-11-26T10:00", outs) == []
    assert ungrounded_numbers("Peak 270 V", outs) == ["270"]
    assert ungrounded_numbers("262.430 V and consumption down 41 %", outs) == []
    assert ungrounded_numbers("1 storm, 0 errors", outs) == []


def test_check_verdict_problems():
    raw = {"cause": "made_up", "runner_up": None, "confidence": 1.4, "suggested_family": None,
           "evidence": [{"tool": "asset", "fact": "age 99 years"}], "discarded": [], "explanation": ""}
    probs = check_verdict(raw, ["surge_damage", "bad_batch", FAMILY_LOOKS_WRONG], ['{"age_years": 12.1}'])
    text = " ".join(probs)
    assert "made_up" in text and "confidence" in text and "99" in text
    ok = {"cause": FAMILY_LOOKS_WRONG, "runner_up": "bad_batch", "confidence": 0.5, "suggested_family": None,
          "evidence": [], "discarded": [], "explanation": "x"}
    assert any("suggested_family" in p for p in check_verdict(ok, ["bad_batch", FAMILY_LOOKS_WRONG], []))


def test_build_eval_set_eligibility_and_strata(answer_key, store):
    held = store.meter_ids[:10]
    elig = eligible_events(answer_key, held_out=held, test_cutoff="2026-11-15T00:00:00+00:00")
    preds = {e["event_id"]: e["true_label"] for e in elig}
    preds[elig[0]["event_id"]] = "normal"  # out-of-scope prediction: excluded
    entries = build_eval_set(elig, preds, n_target=60, seed=5)
    assert elig[0]["event_id"] not in {e["event_id"] for e in entries}
    assert entries
    for e in entries:
        assert e["meter"] in held or e["anchor_ts"] >= "2026-11-15T00:00:00+00:00"
        assert e["predicted_family"] in {"F1", "F2", "F3", "F4", "F5", "F6"}
    assert len({e["event_id"] for e in entries}) == len(entries)
    included = {e["event_id"] for e in entries}
    for _, ev in answer_key[answer_key["cross_family"]].iterrows():
        anchor = pd.Timestamp(ev["start_ts"]) + pd.Timedelta(minutes=min(10, int(
            (pd.Timestamp(ev["end_ts"]) - pd.Timestamp(ev["start_ts"])).total_seconds() // 60) - 1))
        if (ev["representative"] in held or anchor >= pd.Timestamp("2026-11-15T00:00:00+00:00"))                 and ev["event_id"] != elig[0]["event_id"]:
            assert ev["event_id"] in included

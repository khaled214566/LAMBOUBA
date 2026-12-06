import json

import pandas as pd
import pytest

from src.data_gen.v5.causes import CAUSES, LABEL_FAMILY
from src.rootcause.rule_baseline import rule_investigate
from src.rootcause.tools import InvestigationTools
from src.rootcause.validate import ungrounded_numbers
from src.rootcause.verdict import FAMILY_LOOKS_WRONG, candidate_list


def _anchor(ev):
    start, end = pd.Timestamp(ev["start_ts"]), pd.Timestamp(ev["end_ts"])
    return start + pd.Timedelta(minutes=min(10, int((end - start).total_seconds() // 60) - 1))


def test_candidate_list_shuffled_and_has_family_looks_wrong():
    a = candidate_list("F1", seed=1)
    b = candidate_list("F1", seed=2)
    assert [c["id"] for c in a][-1] == FAMILY_LOOKS_WRONG
    assert {c["id"] for c in a} == {c["id"] for c in b}
    assert len(a) == 6 and any([x["id"] for x in a[:5]] != [y["id"] for y in b[:5]] for _ in [0])


def test_rule_rejects_out_of_family_label(store, any_meter):
    t = InvestigationTools(store, any_meter, pd.Timestamp("2026-11-14T12:00Z"))
    with pytest.raises(ValueError):
        rule_investigate(t, "tamper_io_swap")


def test_rule_answers_a_candidate_for_every_event(store, answer_key):
    for _, ev in answer_key.head(40).iterrows():
        t = InvestigationTools(store, ev["representative"], _anchor(ev))
        v = rule_investigate(t, ev["label"])
        cands = {c.id for c in CAUSES.values() if c.family == LABEL_FAMILY[ev["label"]]} | {FAMILY_LOOKS_WRONG}
        assert v.cause in cands and v.source == "rule"
        assert 0.0 <= v.confidence <= 1.0 and v.evidence


def test_rule_flags_comms_when_power_is_off(store, answer_key):
    xf = answer_key[answer_key["cross_family"]]
    assert len(xf)
    hits = 0
    for _, ev in xf.iterrows():
        t = InvestigationTools(store, ev["representative"], _anchor(ev))
        v = rule_investigate(t, "missing_data")  # what the classifier would likely say
        hits += v.cause == FAMILY_LOOKS_WRONG and v.suggested_family == "F4"
    assert hits >= 1


def test_rule_evidence_numbers_are_grounded(store, answer_key):
    for _, ev in answer_key.head(25).iterrows():
        t = InvestigationTools(store, ev["representative"], _anchor(ev))
        v = rule_investigate(t, ev["label"])
        outs = [json.dumps(x["output"]) for x in t.trail]
        text = " ".join(e["fact"] for e in v.evidence) + " " + v.explanation
        assert ungrounded_numbers(text, outs) == [], (ev["cause"], text)

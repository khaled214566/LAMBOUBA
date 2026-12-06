"""RootCauseBackend against the small v5 store, with a fake report backend (no detector)."""
import pytest

from src.geo.serve import OUT_OF_SCOPE, OutOfFamily, RootCauseBackend, UnknownMeter


class FakeReports:
    dataset = "v5"

    def __init__(self, label):
        self.label = label
        self.calls = 0

    def available(self):
        return True

    def report_dict(self, meter, time, lang):
        self.calls += 1
        return {"section_1_verdict": {"final_label_25": self.label, "confidence": 0.9},
                "technician": {"summary": "s", "key_readings": [], "severity": {"urgency": "routine"}}}


def test_out_of_family_label_is_422_error(store, any_meter):
    rc = RootCauseBackend(FakeReports("tamper_io_swap"), store=store, client=None, cache=None)
    with pytest.raises(OutOfFamily) as ei:
        rc.investigate(any_meter, "2026-11-14T10:00:00Z", "en")
    assert str(ei.value) == OUT_OF_SCOPE


def test_unknown_meter_is_key_error(store):
    rc = RootCauseBackend(FakeReports("device_fault"), store=store, client=None, cache=None)
    with pytest.raises(UnknownMeter):
        rc.investigate("MS212-TN-9999", "2026-11-14T10:00:00Z", "en")


def test_rule_verdict_without_key_and_memoised(store, any_meter):
    reports = FakeReports("device_fault")
    rc = RootCauseBackend(reports, store=store, client=None, cache=None)
    v = rc.investigate(any_meter, "2026-11-14T10:00:00Z", "fr")
    assert v["source"] == "rule" and "cause_description" in v
    assert rc.investigate(any_meter, "2026-11-14T10:00:00Z", "fr") is v and reports.calls == 1
    assert rc.cached(any_meter, "2026-11-14T10:00:00Z", "fr") is v
    assert rc.cached(any_meter, "2026-11-14T10:00:00Z", "en") is None


def test_anchor_at_data_start_degrades_gracefully(store, any_meter):
    rc = RootCauseBackend(FakeReports("power_cut"), store=store, client=None, cache=None)
    start = store.data_start.isoformat()
    v = rc.investigate(any_meter, start, "en")
    assert v["source"] == "rule" and v["cause"]

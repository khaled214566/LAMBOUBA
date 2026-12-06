import json

import pandas as pd
import pytest

from src.data_gen.v5.causes import CAUSES, LABEL_FAMILY
from src.rootcause.tools import TOOL_SCHEMAS, InvestigationTools, default_args


@pytest.fixture()
def tools_at_noon(store, any_meter):
    return InvestigationTools(store, any_meter, pd.Timestamp("2026-11-14T12:00Z"))


def test_answer_key_unreadable(store):
    with pytest.raises(PermissionError):
        store._read("answer_key/root_causes.parquet")


def test_twelve_tools_with_schemas():
    names = {s["function"]["name"] for s in TOOL_SCHEMAS}
    assert names == {"report", "meter_history", "neighbours", "feeder_head", "other_feeders", "substation",
                     "asset", "meters_like", "customer", "maintenance", "dcu", "weather"}


def test_no_future_data(tools_at_noon):
    out = tools_at_noon.meter_history(tools_at_noon.meter, days=7)
    assert out["last_ts"] <= tools_at_noon.anchor.isoformat()
    head = tools_at_noon.feeder_head(tools_at_noon.store.feeder_of(tools_at_noon.meter), minutes=60)
    assert head["window_end"] <= tools_at_noon.anchor.isoformat()
    w = tools_at_noon.weather(hours=48)
    assert all(h["hour"] <= tools_at_noon.anchor.isoformat() for h in w["last_hours"])


def test_maintenance_never_shows_future_records(store, any_meter):
    early = InvestigationTools(store, any_meter, pd.Timestamp("2026-11-13T01:00Z"))
    for asset in [any_meter, store.feeder_of(any_meter)]:
        rows = early.maintenance(asset, days=14)["records"]
        assert all(r["ts"] <= early.anchor.isoformat() for r in rows)


def test_anchor_at_data_start_degrades_gracefully(store, any_meter):
    t = InvestigationTools(store, any_meter, pd.Timestamp("2026-11-13T00:10Z"))
    s = t.meter_history(any_meter, days=7)
    assert "error" not in s and s["history_minutes"] <= 11
    n = t.neighbours(any_meter, scope="segment", minutes=60)
    assert "error" not in n and all(x["minutes"] <= 11 for x in n["meters"])


def test_bad_arguments_return_error(tools_at_noon):
    assert "error" in tools_at_noon.neighbours("MS212-TN-9999")
    assert "error" in tools_at_noon.neighbours(tools_at_noon.meter, scope="city")
    assert "error" in tools_at_noon.meters_like(tools_at_noon.meter, attribute="colour")
    assert "error" in tools_at_noon.call("drop_tables", {})
    assert "error" in tools_at_noon.call("asset", {"meter": tools_at_noon.meter, "bogus": 1})
    assert "error" in tools_at_noon.report()  # constructed without a report


def test_call_records_trail(tools_at_noon):
    tools_at_noon.call("asset", {"meter": tools_at_noon.meter})
    assert tools_at_noon.trail[-1]["tool"] == "asset" and "output" in tools_at_noon.trail[-1]


def test_no_leakage_in_any_tool_output(store, sample_anchors):
    banned = set(CAUSES) | set(LABEL_FAMILY) | {"normal", "is_trap", "trap_kind"}
    for meter, anchor in sample_anchors:
        t = InvestigationTools(store, meter, anchor, report=None)
        for schema in TOOL_SCHEMAS:
            name = schema["function"]["name"]
            out = json.dumps(t.call(name, default_args(name, t)))
            tokens = set(out.replace('"', " ").replace(",", " ").replace(":", " ").split())
            assert not tokens & banned, (name, tokens & banned)
            assert '"label"' not in out and '"cause"' not in out, name


def test_outputs_compact(store, sample_anchors):
    for meter, anchor in sample_anchors[:8]:
        t = InvestigationTools(store, meter, anchor)
        for schema in TOOL_SCHEMAS:
            name = schema["function"]["name"]
            out = json.dumps(t.call(name, default_args(name, t)))
            assert len(out) < 2500, (name, len(out))


def test_breaker_trip_visible_at_head(store, answer_key):
    trips = answer_key[answer_key["cause"].isin(["feeder_breaker_trip", "planned_outage", "substation_outage"])]
    if trips.empty:
        pytest.skip("no breaker-open event in the small run")
    ev = trips.iloc[0]
    anchor = pd.Timestamp(ev["start_ts"]) + pd.Timedelta(minutes=5)
    t = InvestigationTools(store, ev["representative"], anchor)
    head = t.feeder_head(store.feeder_of(ev["representative"]), minutes=15)
    assert head["breaker_open_minutes"] >= 1

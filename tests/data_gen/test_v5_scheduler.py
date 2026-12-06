import json
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from src.data_gen.v5 import knobs
from src.data_gen.v5.causes import CAUSES
from src.data_gen.v5.context import make_weather
from src.data_gen.v5.scheduler import CauseScheduler
from src.data_gen.v5.topology import build_topology

START = pd.Timestamp("2026-11-13", tz="UTC")
N_STEPS = 14 * 1440


@pytest.fixture(scope="module")
def topo():
    return build_topology(42)


@pytest.fixture(scope="module")
def weather():
    return make_weather(42, 14, START)


@pytest.fixture(scope="module")
def scheduler(topo, weather):
    s = CauseScheduler(topo, weather, N_STEPS, seed=42)
    s.schedule()
    return s


@pytest.fixture(scope="module")
def sched(scheduler):
    return scheduler.result


def events(sched, cause):
    return [e for e in sched.cause_events if e.cause == cause]


def episodes_of(sched, meter, event_id):
    return [ep for ep in sched.meter_events[meter] if ep.params.get("_event") == event_id]


def storm_at(weather, step):
    return bool(weather["storm"].iloc[step // 60])


def age_years(topo, meter):
    return (START.date() - topo.meter(meter).install_date).days / 365.25


def count_meter_episodes(sched, label):
    # bursts of one intermittent episode count once
    seen = set()
    for m, eps in sched.meter_events.items():
        for ep in eps:
            if ep.label == label:
                seen.add((m, ep.params.get("_event"), ep.params.get("_burst_of", ep.start)))
    return len(seen)


# ── Task 3: meter-local families ─────────────────────────────────────────────

def test_family_label_budgets_match_v4_sampler(scheduler, sched):
    for lab in ("device_fault", "meter_drift", "constant_bias", "tamper_magnetic", "dropout", "missing_data"):
        n = count_meter_episodes(sched, lab)
        want = scheduler.v4_local_counts[lab]
        assert abs(n - want) <= 0.10 * want, (lab, n, want)


def test_surge_damage_same_segment_storm_and_head_spike(sched, topo, weather):
    evs = events(sched, "surge_damage")
    assert len(evs) >= 6
    for ev in evs:
        assert 2 <= len(ev.meters) <= 5
        assert len({topo.meter(m).segment_id for m in ev.meters}) == 1
        assert storm_at(weather, ev.start)
        feeder = topo.feeder_of(ev.representative)
        assert any(h.kind == "v_offset" and h.target == feeder and 0 < ev.start - h.start <= 10
                   for h in sched.head_effects)


def test_bad_batch_crosses_feeders(sched, topo):
    for ev in events(sched, "bad_batch"):
        assert len({topo.meter(m).batch_id for m in ev.meters}) == 1
        assert len({topo.feeder_of(m) for m in ev.meters}) >= 2
        starts = [min(ep.start for ep in episodes_of(sched, m, ev.event_id)) for m in ev.meters]
        assert max(starts) - min(starts) <= 4 * 1440
        assert ev.start == max(starts)  # representative fails last


def test_firmware_regression_follows_push(sched, topo):
    for ev in events(sched, "firmware_regression"):
        batch = topo.meter(ev.representative).batch_id
        pushes = [r for r in sched.maintenance if r["action"] == f"firmware update pushed to batch {batch}"
                  and r.get("_event") == ev.event_id]
        assert len(pushes) == 1


def test_bad_calibration_has_prior_swap(sched):
    for ev in events(sched, "bad_calibration_after_swap"):
        swaps = [r for r in sched.maintenance if r["asset_id"] == ev.representative and r["action"] == "meter replaced"
                 and r.get("_event") == ev.event_id]
        assert len(swaps) == 1


def test_water_ingress_outdoor_after_rain(sched, topo, weather):
    heavy = weather["rain_mm"].to_numpy() >= knobs.HEAVY_RAIN_MM
    for ev in events(sched, "water_ingress"):
        assert topo.meter(ev.representative).location == "outdoor"
        h = ev.start // 60
        assert heavy[max(0, h - 48):max(0, h - 6) + 1].any()
        assert sched.precursors.get(ev.representative)


def test_heat_stress_hot_hours_one_model_two_feeders(sched, topo, weather):
    hot = weather["temp_C"].to_numpy() >= knobs.HEAT_C
    for ev in events(sched, "heat_stress"):
        assert len({topo.meter(m).model for m in ev.meters}) == 1
        assert len({topo.feeder_of(m) for m in ev.meters}) >= 2
        for m in ev.meters:
            for ep in episodes_of(sched, m, ev.event_id):
                assert hot[ep.start // 60] and hot[(ep.end - 1) // 60]


def test_external_field_adjacent_and_unsuppressed(sched, topo):
    for ev in events(sched, "external_field_false_alarm"):
        seg = topo.meter(ev.representative).segment_id
        order = topo.segments[seg]
        pos = sorted(order.index(m) for m in ev.meters)
        assert 2 <= len(pos) <= 4 and pos == list(range(pos[0], pos[0] + len(pos)))
        for m in ev.meters:
            assert all(ep.params["suppression"] == 1.0 for ep in episodes_of(sched, m, ev.event_id))


def test_no_overlap_per_meter_same_priority(sched):
    for m, eps in sched.meter_events.items():
        by_p = {}
        for ep in eps:
            by_p.setdefault(ep.params.get("_prio", 0), []).append((ep.start, ep.end))
        for p, iv in by_p.items():
            iv.sort()
            for (s1, e1), (s2, e2) in zip(iv, iv[1:]):
                assert e1 <= s2, (m, p, (s1, e1), (s2, e2))


def test_decoys_match_or_outnumber_cause_clues(sched, topo):
    old = [m.meter_id for m in topo.meters if age_years(topo, m.meter_id) >= knobs.OLD_METER_YEARS]
    eol = {e.representative for e in events(sched, "end_of_life")}
    assert len(set(old) - eol) >= len(eol & set(old))
    swaps = [r for r in sched.maintenance if r["action"] == "meter replaced"]
    assert sum(1 for r in swaps if "_event" not in r) >= knobs.DECOY_METER_REPLACEMENTS


def test_representative_labelled_at_anchor(scheduler, sched):
    for ev in sched.cause_events:
        anchor = ev.start + min(10, ev.end - ev.start - 1)
        ep = scheduler.active(ev.representative, anchor)
        assert ep is not None and ep.params.get("_event") == ev.event_id, ev


# ── Task 4: grid and comms families, traps, answer key ──────────────────────

def test_grid_label_budgets(sched):
    for lab in ("overvoltage", "undervoltage", "power_cut"):
        n = count_meter_episodes(sched, lab)
        assert 300 <= n <= 700, (lab, n)


def test_every_cause_has_enough_events(sched):
    c = Counter(e.cause for e in sched.cause_events)
    wide = {"upstream_supply", "substation_outage"}
    short = {k: c[k] for k in CAUSES if c[k] < (4 if k in wide else 6)}
    assert not short, short


def test_upstream_supply_hits_all_feeders_of_substation(sched, topo):
    for ev in events(sched, "upstream_supply"):
        sub = topo.meter(ev.representative).substation_id
        assert {topo.feeder_of(m) for m in ev.meters} == set(topo.substations[sub])
        assert any(h.kind == "mv_offset" and h.target == sub for h in sched.head_effects)


def test_floating_neutral_mixes_over_and_under_in_one_segment(sched, topo):
    for ev in events(sched, "floating_neutral"):
        assert len({topo.meter(m).segment_id for m in ev.meters}) == 1
        labels = {ep.label for m in ev.meters for ep in episodes_of(sched, m, ev.event_id)}
        assert labels == {"overvoltage", "undervoltage"}


def test_feeder_overload_far_meters_lower_voltage(sched, topo):
    for ev in events(sched, "feeder_overload"):
        eps = sorted(((topo.meter(m).distance_m, episodes_of(sched, m, ev.event_id)[0].params["v_range"])
                      for m in ev.meters))
        half = len(eps) // 2
        if half:
            near = np.mean([sum(v) for _, v in eps[:half]])
            far = np.mean([sum(v) for _, v in eps[-half:]])
            assert far < near


def test_dcu_failure_covers_whole_dcu_and_logs_link_down(sched, topo):
    for ev in events(sched, "dcu_failure"):
        dcu = topo.meter(ev.representative).dcu_id
        assert set(ev.meters) == set(topo.dcus[dcu])
        assert any(r["dcu_id"] == dcu and r["event"] == "link_down" and r.get("_event") == ev.event_id
                   for r in sched.dcu_log)


def test_plc_noise_spares_gprs(sched, topo):
    for ev in events(sched, "plc_noise"):
        assert all(topo.meter(m).comm_channel == "G3-PLC" for m in ev.meters)


def test_planned_outage_announced_24h_before(sched):
    for ev in events(sched, "planned_outage"):
        rows = [r for r in sched.maintenance if r.get("_event") == ev.event_id]
        assert rows and all(r["action"].startswith("planned outage") for r in rows)
        announced = pd.Timestamp(rows[0]["ts"])
        assert (START + pd.Timedelta(minutes=ev.start)) - announced >= pd.Timedelta(hours=24)


def test_trap_fraction_and_cross_family(sched):
    fam = sched.cause_events
    share = sum(e.is_trap for e in fam) / len(fam)
    assert 0.13 <= share <= 0.17, share
    xf = [e for e in fam if e.cross_family]
    assert len(xf) >= knobs.CROSS_FAMILY_MIN
    assert all(e.family == "F4" and e.is_trap for e in xf)
    assert len({e.trap_kind for e in fam if e.is_trap}) >= 5


def test_answer_key_columns_and_no_cause_in_records(scheduler, sched):
    ak = scheduler.answer_key()
    assert list(ak.columns) == ["event_id", "family", "cause", "label", "representative", "meters",
                                "start_ts", "end_ts", "is_trap", "trap_kind", "cross_family"]
    assert len(ak) == len(sched.cause_events) and ak["event_id"].is_unique
    public = [{k: v for k, v in r.items() if not k.startswith("_")} for r in sched.maintenance + sched.dcu_log]
    text = json.dumps(public, default=str).lower()
    for cid in CAUSES:
        if cid == "planned_outage":
            continue  # "planned outage" is the scheduled-work record's own wording
        assert cid not in text and cid.replace("_", " ") not in text, cid


def test_deterministic(topo, weather, scheduler):
    other = CauseScheduler(topo, weather, N_STEPS, seed=42)
    other.schedule()
    assert other.answer_key().equals(scheduler.answer_key())

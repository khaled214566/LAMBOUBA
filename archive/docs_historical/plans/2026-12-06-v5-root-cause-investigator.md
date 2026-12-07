# v5 Dataset + LLM Root-Cause Investigator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate a v5 dataset in which every anomaly episode in six cause families has a hidden true cause that leaves overlapping clues across several data sources. Then add an investigator that uses tools to name the cause: a Groq LLM, plus a rule baseline that needs no key. Show the answer in the technician report when the user clicks a button in the console.

**Architecture:** A new `src/data_gen/v5/` package reuses the v4 physics modules unchanged. It adds a topology (2 substations, cable segments, DCUs), a weather and context generator, and a cause scheduler that turns each cause into labelled meter episodes plus effects at the feeder head and substation. A new `src/rootcause/` package reads the v5 files through read-only tools that are bounded in time. The rule baseline and the LLM loop use the same tools. An evaluation harness scores the rule baseline on the full eval set and runs at most 6 LLM showcase examples. The console calls a new `/api/root_cause` endpoint.

**Tech Stack:** Python 3, numpy, pandas, pyarrow, xgboost, scikit-learn, `requests` (Groq's OpenAI-compatible REST API; no new SDK), pytest, vanilla JS console.

**Spec:** `docs/superpowers/specs/2026-12-06-v5-root-cause-investigator-design.md`

## Global Constraints

- Scale: 200 meters, 2 substations × 6 feeders (`feeder_01`..`feeder_12`; S1 owns 01–06, S2 owns 07–12), 14 days from `2026-11-13T00:00Z`, 1-minute data, the same 25 labels and the same feature definitions (`src.data.feature_matrix.compute_feature_matrix`).
- Deterministic: same seed → byte-identical Parquet outputs. Every random draw comes from a seeded `np.random.Generator` (never global `np.random`).
- **v4 is frozen:** do not edit `src/data_gen/module1_grid_physics.py`, `module2_stateful_integrator.py`, `module3_spatial_sensor_engine.py`, anything in `data/v4/`, `models/hybrid_xgb_ewma_v4/`, or `reports/*_v4*`. Extend through subclassing and new modules. Shared code may gain parameters only if their defaults keep v4's behaviour.
- **No answer leakage:** no tool output and no maintenance/DCU/customer record may contain a cause id, a `label` value of another meter, or a diagnosis word ("surge damage", "bad batch", "fraud confirmed"). Logs record events only.
- The answer key lives at `data/v5/answer_key/root_causes.parquet`; the tool layer refuses to open anything under `answer_key/`.
- Groq is called only on a console click or by the showcase script (default and hard cap 6 episodes; `--allow-more` lifts the cap). The API key comes only from the `GROQ_API_KEY` environment variable and is never logged. The model comes from `GROQ_MODEL`, default `llama-3.3-70b-versatile`.
- LLM responses are cached on disk by `(episode_key, prompt_hash, model)` in `data/v5/llm_cache/` (gitignored). Showcase audit trails are committed under `reports/root_cause_showcase/`.
- Investigator tool budget: 8 calls. Output JSON keys: `cause, runner_up, confidence, suggested_family, evidence:[{tool, fact}], discarded:[{source, why}], explanation`.
- Families: F1 `device_fault`; F2 `meter_drift`, `constant_bias`; F3 `overvoltage`, `undervoltage`; F4 `power_cut`; F5 `dropout`, `missing_data`; F6 `tamper_magnetic`.
- Clue magnitudes are tuned so the rule baseline's top-1 accuracy on the eval set is clearly above chance and **below 90 %**.
- Cover-tamper flags (`top_cover_opened`, `terminal_cover_opened`) stay at 1 for the whole episode in v5.
- Report languages: `en`, `fr`, `ar`. The LLM writes in the report's language.

## Review Focus

1. **A console click on a class outside the six families** (e.g. `tamper_io_swap`): `/api/root_cause` returns HTTP 422 with a plain sentence listing the six families. It must not return a 500 and must not show a made-up cause. Test in Task 12.
2. **Groq failure (HTTP 429/5xx, timeout, non-JSON or truncated JSON):** the endpoint still returns the rule baseline's verdict with `source: "rule_fallback"`, labelled "LLM unavailable". The failure is not cached as a success. Tests in Task 11.
3. **Anchor near the start of the data** (day 1, 00:10): `meter_history(days=7)` and the "vs own history" comparisons return what exists, with `history_minutes` stating how much. They never raise and never read past the anchor. Test in Task 8.
4. **The LLM calls a tool with bad arguments** (an unknown meter, `scope="city"`, a time after the anchor): the tool returns `{"error": ...}` to the model, the call counts against the budget, and the loop continues. Test in Task 11.
5. **The same click twice, or the same episode in two languages:** the second identical click is served from the cache with no network call. A different `lang` is a different cache key, because the prompt differs. Test in Task 10.

---

## File Structure

| File | Responsibility |
|---|---|
| `src/data_gen/v5/__init__.py` | Package marker |
| `src/data_gen/v5/topology.py` | Substations, feeders, segments, DCUs, meters, assets, customers |
| `src/data_gen/v5/context.py` | Hourly weather and background ("decoy") maintenance, firmware and DCU records |
| `src/data_gen/v5/causes.py` | Cause catalogue: families, causes, clue tags, label→family map |
| `src/data_gen/v5/knobs.py` | Every tunable clue magnitude and noise level, in one place |
| `src/data_gen/v5/scheduler.py` | `CauseScheduler`: cause events → meter episodes, head/substation effects, records, answer key |
| `src/data_gen/v5/physics.py` | `V5Integrator`, `LatchedSensorModel` (subclasses of the v4 modules) |
| `src/data_gen/v5/generate.py` | Minute loop and writers for every v5 file; CLI |
| `src/data/partition_v5.py` | Held-out segments and the v5 splits |
| `src/models/train_v5.py` | Thin training entry point for v5 |
| `src/rootcause/store.py` | `V5Store`: read-only loaded v5 files, answer-key guard |
| `src/rootcause/tools.py` | `InvestigationTools` (12 tools) and the tool JSON schemas |
| `src/rootcause/verdict.py` | `Verdict` dataclass, candidate lists |
| `src/rootcause/rule_baseline.py` | Hand-written baseline per family + family-mismatch check |
| `src/rootcause/eval_set.py` | Builds the fixed eval set from the answer key and the detector |
| `src/rootcause/evaluate.py` | Scores the rule baseline; writes the JSON + HTML summary |
| `src/rootcause/llm_client.py` | `LLMClient` protocol, `GroqClient`, `ScriptedClient`, disk cache |
| `src/rootcause/validate.py` | Guardrails: numbers grounded in tool output, candidate check |
| `src/rootcause/investigator.py` | Tool-calling loop, retry, fallback, audit trail |
| `src/rootcause/showcase.py` | ≤ 6 Groq runs next to the rule baseline |
| `src/models/technician_report.py` | Modify: optional "Likely root cause" section |
| `src/models/report_knowledge.py` | Modify: EN/FR/AR strings for the new section |
| `src/geo/serve.py`, `src/geo/build.py`, `src/geo/placement.py` | Modify: v5 dataset, two substations, `/api/root_cause` |
| `web/js/ui/panels.js`, `web/css/app.css` | Modify: "Generate root cause" button and result panel |

---

### Task 1: v5 topology

**Files:**
- Create: `src/data_gen/v5/__init__.py`, `src/data_gen/v5/topology.py`
- Test: `tests/data_gen/test_v5_topology.py` (also create `tests/data_gen/__init__.py` only if other test folders have one; they don't, so skip it)

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class MeterV5(MeterTopology)`, adding `substation_id: str, segment_id: str, dcu_id: Optional[str], location: str ("indoor"|"outdoor"), model: str, batch_id: str, firmware: str, install_date: date, contract: str ("PV"|"no_PV"), occupant_change: Optional[date], prior_fraud_cases: int`. `MeterTopology` is the v4 dataclass and is not frozen, so define `MeterV5` as a plain `@dataclass` subclass.
  - `@dataclass class Topology: meters: List[MeterV5]; substations: Dict[str, List[str]]  # sub → feeders; segments: Dict[str, List[str]]  # segment → meter ids ordered by distance; dcus: Dict[str, List[str]]  # dcu → meter ids`, with helper methods `feeder_of(meter)`, `segment_meters(segment_id)`, `feeder_meters(feeder_id)`.
  - `build_topology(seed: int = 42, n_meters: int = 200, n_substations: int = 2, feeders_per_substation: int = 6) -> Topology`
  - `assets_frame(topo) -> pd.DataFrame` with columns `meter_id, model, batch_id, firmware, install_date, location`; `customers_frame(topo) -> pd.DataFrame` with `meter_id, contract, occupant_change_date, prior_fraud_cases`.

Decisions: build the v4 attributes with v4's index rules (`hh = i % 3`, `phase = i % 3`, solar `i % 7 == 0`, comm `i % 3`), so the household mix matches v4. Feeder = `feeder_{(i % 12) + 1:02d}`. Segments: walk each feeder's meters sorted by distance and cut runs of 3–6 (draw each size, merge a last run under 3 into the previous one). `G3-PLC` and `W-Mbus` meters report through a DCU; `Cellular-4G` is the "GPRS" path with `dcu_id=None`. DCUs: walk the via-DCU meters ordered by (substation, feeder, distance) and cut runs of 20–30, so some DCUs span two adjacent feeders. Models: 3 (`MS212-A`, `MS212-B`, `MS212-C`). Batches: 10 (`B1`..`B10`), each tied to one model, spread across feeders. Firmware: `4.1`, `4.2`, `4.3` by batch. Install age: 0–14 years, with about 25 % of meters ≥ 9 years. Outdoor location: about 35 %. Prior fraud cases ≥ 1: about 6 %. Occupant change in the last 90 days: about 8 %.

- [ ] **Step 1: Write the failing tests**

```python
def test_shape():
    topo = build_topology(seed=42)
    assert len(topo.meters) == 200
    assert set(topo.substations) == {"S1", "S2"}
    assert all(len(f) == 6 for f in topo.substations.values())
    assert topo.substations["S1"] == [f"feeder_{i:02d}" for i in range(1, 7)]

def test_segments_3_to_6_and_single_feeder():
    topo = build_topology(seed=42)
    for seg, ids in topo.segments.items():
        assert 3 <= len(ids) <= 6
        assert len({topo.feeder_of(m) for m in ids}) == 1

def test_dcus_20_to_30_gprs_bypass_and_some_span_two_feeders():
    topo = build_topology(seed=42)
    by_id = {m.meter_id: m for m in topo.meters}
    assert all(20 <= len(ids) <= 30 for ids in topo.dcus.values())
    assert all(by_id[m].comm_channel != "Cellular-4G" for ids in topo.dcus.values() for m in ids)
    assert all(m.dcu_id is None for m in topo.meters if m.comm_channel == "Cellular-4G")
    assert any(len({by_id[m].feeder_id for m in ids}) == 2 for ids in topo.dcus.values())

def test_batches_span_feeders_and_age_mix():
    topo = build_topology(seed=42)
    df = assets_frame(topo)
    feeders_per_batch = df.merge(pd.DataFrame({"meter_id": [m.meter_id for m in topo.meters],
        "feeder_id": [m.feeder_id for m in topo.meters]})).groupby("batch_id")["feeder_id"].nunique()
    assert (feeders_per_batch >= 3).all()
    age = (pd.Timestamp("2026-11-13") - pd.to_datetime(df["install_date"])).dt.days / 365.25
    assert 0.18 <= (age >= 9).mean() <= 0.32

def test_deterministic():
    a, b = build_topology(seed=42), build_topology(seed=42)
    assert assets_frame(a).equals(assets_frame(b)) and a.segments == b.segments
```

- [ ] **Step 2: Run them to see them fail.** Command: `python -m pytest tests/data_gen/test_v5_topology.py -v`. Expected: FAIL with `ModuleNotFoundError: src.data_gen.v5`.
- [ ] **Step 3: Implement `topology.py`** as decided above. Use one `np.random.default_rng(seed)` and a fixed draw order.
- [ ] **Step 4: Run the tests to see them pass.** Same command. Expected: 5 passed.
- [ ] **Step 5: Commit.** `git add src/data_gen/v5 tests/data_gen/test_v5_topology.py && git commit -m "feat(v5): grid topology with substations, segments and DCUs"`

---

### Task 2: Weather and background (decoy) records

**Files:**
- Create: `src/data_gen/v5/context.py`, `src/data_gen/v5/knobs.py`
- Test: `tests/data_gen/test_v5_context.py`

**Interfaces:**
- Consumes: `Topology` (Task 1).
- Produces:
  - `make_weather(seed: int, n_days: int, start: pd.Timestamp) -> pd.DataFrame` with hourly rows `hour_ts, temp_C, rain_mm, storm`. `storm` is bool (a lightning indicator).
  - `hot_hours(weather, threshold_C=knobs.HEAT_C) -> pd.Series[bool]`; `storm_hours(weather)`; `heavy_rain_hours(weather, mm=knobs.HEAVY_RAIN_MM)`.
  - `background_records(topo, weather, seed, n_days) -> Tuple[List[dict], List[dict]]`, returning `(maintenance_rows, dcu_rows)` that no cause produced. Maintenance row: `{ts, asset_kind: "meter"|"feeder"|"substation"|"dcu"|"batch", asset_id, action}`. DCU row: `{ts, dcu_id, event: "link_down"|"link_up"|"packet_loss_burst", value}`.
  - `knobs.py`: module-level constants only. Examples: `HEAT_C = 30.0`, `HEAVY_RAIN_MM = 4.0`, `SURGE_HEAD_SPIKE_V = (12, 25)`, `DECOY_FIRMWARE_PUSHES = 6`, `DECOY_METER_REPLACEMENTS = 25`, `DECOY_TAP_CHANGES = 4`, `DECOY_PACKET_LOSS_BURSTS = 40`, `TRAP_FRACTION = 0.15`. Task 9 tunes these values.

Decisions: Sfax in November means 14–24 °C with a diurnal cycle. Add 2 "hot spell" days (31–34 °C peaks) and 3 rain spells, with 4–8 storm hours in total, at least half of them during rain. The allowed maintenance action strings are a closed set in `context.ACTIONS`: `"meter replaced"`, `"firmware update pushed to batch {b}"`, `"tap changed to position {p}"`, `"planned outage {start}–{end}"`, `"inspection visit"`, `"customer disconnected (non-payment)"`, `"customer reconnected"`, `"terminal tightened"`. Decoys use the same strings as real causes, which is the point.

- [ ] **Step 1: Write the failing tests**

```python
def test_weather_hourly_and_has_storms_heat_rain():
    w = make_weather(seed=42, n_days=14, start=pd.Timestamp("2026-11-13", tz="UTC"))
    assert len(w) == 14 * 24
    assert 4 <= w["storm"].sum() <= 8
    assert hot_hours(w).sum() >= 6 and heavy_rain_hours(w).sum() >= 6

def test_background_actions_are_events_not_diagnoses():
    topo = build_topology(42); w = make_weather(42, 14, pd.Timestamp("2026-11-13", tz="UTC"))
    maint, dcu = background_records(topo, w, seed=42, n_days=14)
    banned = ("surge", "batch defect", "fraud", "faulty", "cause", "damaged", "ingress")
    assert all(not any(b in r["action"].lower() for b in banned) for r in maint)
    assert sum("firmware update pushed" in r["action"] for r in maint) == knobs.DECOY_FIRMWARE_PUSHES
    assert sum(r["event"] == "packet_loss_burst" for r in dcu) == knobs.DECOY_PACKET_LOSS_BURSTS

def test_deterministic():
    ...  # two calls with seed 42 give equal frames and equal record lists
```

- [ ] **Step 2: Run them to see them fail.** Command: `python -m pytest tests/data_gen/test_v5_context.py -v`. Expected: FAIL (import error).
- [ ] **Step 3: Implement `context.py` and `knobs.py`.**
- [ ] **Step 4: Run them to see them pass.** Expected: 3 passed.
- [ ] **Step 5: Commit.** `git commit -m "feat(v5): weather and decoy maintenance/DCU records"`

---

### Task 3: Cause catalogue and scheduler for the meter-local families (F1, F2, F6)

**Files:**
- Create: `src/data_gen/v5/causes.py`, `src/data_gen/v5/scheduler.py`
- Test: `tests/data_gen/test_v5_causes.py`, `tests/data_gen/test_v5_scheduler.py`

**Interfaces:**
- Consumes: `Topology`, `make_weather`, `background_records`, `knobs`.
- Produces (in `causes.py`):
  - `FAMILY_LABELS: Dict[str, Tuple[str, ...]] = {"F1": ("device_fault",), "F2": ("meter_drift", "constant_bias"), "F3": ("overvoltage", "undervoltage"), "F4": ("power_cut",), "F5": ("dropout", "missing_data"), "F6": ("tamper_magnetic",)}`
  - `LABEL_FAMILY: Dict[str, str]`, the inverse map.
  - `@dataclass(frozen=True) class Cause: id: str; family: str; description: str; clues: Tuple[str, ...]`, and `CAUSES: Dict[str, Cause]`. The 27 cause ids are spelled exactly as in spec §5.3 (`end_of_life`, `surge_damage`, …, `device_sensor_glitch`). Descriptions are one neutral line each; the LLM sees them as candidates.
  - `candidates(family) -> List[Cause]`.
- Produces (in `scheduler.py`):
  - `@dataclass(frozen=True) class MeterEpisode: start: int; end: int; label: str; params: Mapping[str, Any]`
  - `@dataclass class CauseEvent: event_id: str; family: str; cause: str; meters: List[str]; representative: str; start: int; end: int; is_trap: bool; trap_kind: Optional[str]; cross_family: bool`
  - `@dataclass class HeadEffect: kind: str; target: str; start: int; end: int; value: float`. `kind` is one of `breaker_open, v_offset, current_spike, kw_zero, mv_offset, tap`; `target` is a feeder id or a substation id.
  - `@dataclass class Schedule: meter_events: Dict[str, List[MeterEpisode]]; grid_events: list; cause_events: List[CauseEvent]; head_effects: List[HeadEffect]; precursors: Dict[str, List[Tuple[int, int, float]]]; maintenance: List[dict]; dcu_log: List[dict]`
  - `class CauseScheduler: __init__(self, topo, weather, n_steps, seed); schedule(self, anomaly_fraction=0.18, long_episode_fraction=0.25, grid_quota=None) -> Schedule`; `active(self, meter_id, step) -> Optional[MeterEpisode]`. `active` gives grid events priority, as in v4's `get_active_label`.

Decisions:
- **Quotas inside v4's:** first run v4's meter-local sampler (`SpatialFeederEventScheduler.schedule_meter_local_events`, same label list, same fraction and long fraction) on a dedicated rng. Keep its episodes for the 11 labels outside the families, as they are. For each family label, take the number of v4 meter-episodes as that label's budget and fill it with cause events: draw a cause, materialise its meter episodes, and stop when the label's budget is reached. Episode durations use v4's distribution (5–50 min, or 60–240 min with p = 0.25).
- **Causes leave clues** as listed in spec §5.3. Each one is realised through: the episodes' `params`; `precursors` (minutes with a raised WARNING/ERROR rate before the fault); `maintenance` rows (e.g. "meter replaced" 1–5 days before a `bad_calibration_after_swap`); `HeadEffect` (a `v_offset` spike of `SURGE_HEAD_SPIKE_V` a few minutes before a surge); and the weather (surges start inside storm hours; ingress starts 6–48 h after heavy rain and only at outdoor meters; heat-stress drift happens only in hot hours, on meters of one model across ≥ 2 feeders).
- **Params the physics honours:** `bias_scale` (batch_calibration uses one scale for the whole batch); `drift_rate`; `intermittent: float` (share of the episode's minutes when the label's effect is on; the label stays on); `neutral_scale: Tuple[float, float]` (loose_terminal); `v_range: Tuple[float, float]`; `comms_lost: bool`.
- `external_field_false_alarm` episodes have `params["suppression"] = 1.0`, so consumption matches history while the flag fires on 2–4 adjacent meters (consecutive in the segment's distance order). `genuine_magnet_fraud` keeps v4's suppression.
- F1–F6 causes must also leave clues at meters that are *not* the representative. Example: bad_batch schedules failures on 2–4 meters of the same batch, on other feeders, within 1–4 days.

- [ ] **Step 1: Write the failing catalogue tests**

```python
def test_27_causes_six_families():
    assert len(CAUSES) == 27
    assert {c.family for c in CAUSES.values()} == set(FAMILY_LABELS)
    assert len(candidates("F5")) == 4 and all(4 <= len(candidates(f)) <= 5 for f in FAMILY_LABELS)

def test_no_single_giveaway_clue():
    for c in CAUSES.values():
        assert len(c.clues) >= 2, c.id
    tag_users = Counter(tag for c in CAUSES.values() for tag in set(c.clues))
    assert all(n >= 2 for n in tag_users.values()), [t for t, n in tag_users.items() if n < 2]
```

- [ ] **Step 2: Write the failing scheduler tests (F1/F2/F6 only).** Use a fixture `sched = CauseScheduler(build_topology(42), make_weather(42, 14, START), 14 * 1440, seed=42).schedule()` with module scope.

```python
def test_family_label_budgets_match_v4_sampler(sched, v4_local_counts):
    # v4_local_counts: fixture that reruns v4's local sampler with the same rng and counts episodes per label
    for lab in ("device_fault", "meter_drift", "constant_bias", "tamper_magnetic"):
        n = sum(ep.label == lab for eps in sched.meter_events.values() for ep in eps)
        assert abs(n - v4_local_counts[lab]) <= 0.10 * v4_local_counts[lab]

def test_surge_damage_same_segment_storm_and_head_spike(sched, topo, weather):
    for ev in [e for e in sched.cause_events if e.cause == "surge_damage"]:
        assert 2 <= len(ev.meters) <= 5
        assert len({seg_of(topo, m) for m in ev.meters}) == 1
        assert is_storm_minute(weather, ev.start)
        assert any(h.kind == "v_offset" and h.target == topo.feeder_of(ev.representative)
                   and 0 < ev.start - h.start <= 10 for h in sched.head_effects)

def test_bad_batch_crosses_feeders(sched, topo): ...       # ≥2 feeders, same batch_id, starts within 4 days
def test_bad_calibration_has_prior_swap(sched): ...        # "meter replaced" for that meter 1–5 days before start
def test_water_ingress_outdoor_after_rain(sched, topo, weather): ...  # outdoor, heavy rain 6–48 h before, precursor errors present
def test_heat_stress_hot_hours_one_model_two_feeders(sched, topo, weather): ...
def test_external_field_adjacent_and_unsuppressed(sched, topo): ...  # 2–4 consecutive meters in one segment, suppression == 1.0
def test_no_overlap_per_meter(sched): ...                   # meter_events never overlap on the same meter
def test_decoys_outnumber_or_match_cause_clues(sched, topo): # old meters without F1 events ≥ old meters with end_of_life;
    ...                                                      # "meter replaced" rows not followed by bias ≥ those that are
```

- [ ] **Step 3: Run them to see them fail.** Command: `python -m pytest tests/data_gen/test_v5_causes.py tests/data_gen/test_v5_scheduler.py -v`. Expected: FAIL (import error).
- [ ] **Step 4: Implement `causes.py` and the F1/F2/F6 part of `CauseScheduler.schedule`.** Write one private `_place_<cause>(rng, budget_state)` per cause. Each returns `CauseEvent` plus its episodes, effects and records, and returns `None` when it cannot be placed (no storm hour left, a meter is busy), in which case the scheduler draws again.
- [ ] **Step 5: Run them to see them pass.**
- [ ] **Step 6: Commit.** `git commit -m "feat(v5): cause catalogue and meter-local cause scheduling"`

---

### Task 4: Scheduler for the grid and comms families (F3, F4, F5), traps and the answer key

**Files:**
- Modify: `src/data_gen/v5/scheduler.py`
- Test: `tests/data_gen/test_v5_scheduler.py` (append)

**Interfaces:**
- Produces: `CauseScheduler.answer_key(self) -> pd.DataFrame` with columns `event_id, family, cause, label, representative, meters (comma-joined), start_ts, end_ts, is_trap, trap_kind, cross_family`. Here `label` is the representative meter's label. This table is the only place causes are written.

Decisions:
- `frequency_deviation` stays a GRID event with v4's quota (400) and durations.
- F3/F4 replace v4's whole-feeder over/under/power_cut events. The budget per label is the v4 quota (400 meter-episodes) with a tolerance of ±25 %. Every cause gets **≥ 6 events**; substation-wide causes (`upstream_supply`, `substation_outage`) are capped at 6–8 events, and narrower causes fill the remaining budget. Grid-scope events stay globally non-overlapping, as in v4.
- `feeder_overload`: evening peak (17:00–22:00) or hot hours. Only meters beyond the feeder's distance median get `undervoltage`, with `v_range` falling with distance (far meters 175–190 V, mid meters 190–204 V). Add a `current_spike` head effect for high feeder current.
- `floating_neutral`: one segment, simultaneously; about half its meters get `overvoltage` (`v_range` 254–268 V) and the rest `undervoltage` (175–200 V).
- `light_load_night`: 00:00–05:00, overvoltage at the far third of the feeder, plus `v_offset` +4..+6 V at the head.
- `tap_misset`: a maintenance row "tap changed to position {p}" 0–30 min before the event, a `tap` head effect on that substation, and one feeder affected.
- `upstream_supply`: `mv_offset` on the substation; every meter of all 6 of its feeders is labelled.
- `substation_outage`: `kw_zero` on the substation and `breaker_open` on all its feeders.
- `feeder_breaker_trip`: a `current_spike` 1–3 min before, then `breaker_open` on one feeder.
- `cable_fault`: one segment only, no head effect.
- `planned_outage`: a maintenance row "planned outage {start}–{end}" written ≥ 24 h earlier, plus `breaker_open`.
- `customer_disconnection`: one meter; a maintenance row "customer disconnected (non-payment)".
- F5 `dcu_failure`: every meter of one DCU gets `dropout`, with `link_down`/`link_up` DCU rows. `plc_noise`: G3-PLC meters of one feeder get intermittent `missing_data` (`intermittent` 0.3–0.6) during high-load hours, while GPRS meters on that feeder stay fine. `gprs_outage`: Cellular-4G meters on 2–4 adjacent feeders get `missing_data`. `comms_module_fault`: one meter gets `dropout`, biased to old meters or one batch.
- **Traps** (`is_trap=True`, `knobs.TRAP_FRACTION` = 13–17 % of all family events), with `trap_kind` ∈:
  - `old_meter_surge`: a surge segment whose representative is ≥ 9 years old.
  - `neighbour_unrelated_tamper`: `genuine_magnet_fraud`, plus an independent `tamper_magnetic` on a same-segment neighbour at an overlapping time, listed as its own cause event.
  - `segment_over_in_feeder_event`: a `floating_neutral` placed during a feeder-wide `light_load_night` on the same feeder.
  - `storm_end_of_life`: `end_of_life` starting inside a storm hour with no segment neighbours failing.
- **Cross-family traps** (`cross_family=True`, `is_trap=True`, ≥ 12 events): `cable_fault` or `feeder_breaker_trip` episodes whose representative has `params["comms_lost"]=True`. The label stays `power_cut`.

- [ ] **Step 1: Write the failing tests**

```python
def test_grid_label_budgets(sched):
    for lab in ("overvoltage", "undervoltage", "power_cut"):
        n = count_meter_episodes(sched, lab)
        assert 300 <= n <= 500, (lab, n)

def test_every_cause_has_at_least_6_events(sched):
    c = Counter(e.cause for e in sched.cause_events)
    assert all(c[k] >= 6 for k in CAUSES), {k: c[k] for k in CAUSES if c[k] < 6}

def test_upstream_supply_hits_all_feeders_of_substation(sched, topo): ...
def test_floating_neutral_mixes_over_and_under_in_one_segment(sched, topo): ...
def test_feeder_overload_far_meters_lower_voltage(sched, topo): ...  # mean v_range of the far half < mean of the near half
def test_dcu_failure_covers_whole_dcu_and_logs_link_down(sched, topo): ...
def test_plc_noise_spares_gprs(sched, topo): ...
def test_planned_outage_announced_24h_before(sched): ...

def test_trap_fraction_and_cross_family(sched):
    fam = sched.cause_events
    share = sum(e.is_trap for e in fam) / len(fam)
    assert 0.13 <= share <= 0.17
    xf = [e for e in fam if e.cross_family]
    assert len(xf) >= 12 and all(e.family == "F4" and e.is_trap for e in xf)

def test_answer_key_columns_and_no_cause_in_records(sched):
    ak = sched_obj.answer_key()
    assert list(ak.columns) == ["event_id", "family", "cause", "label", "representative", "meters",
                                "start_ts", "end_ts", "is_trap", "trap_kind", "cross_family"]
    text = json.dumps(sched.maintenance + sched.dcu_log, default=str).lower()
    assert not any(cid.replace("_", " ") in text or cid in text for cid in CAUSES if cid != "planned_outage")
```

- [ ] **Step 2: Run them to see them fail.** Command: `python -m pytest tests/data_gen/test_v5_scheduler.py -v`.
- [ ] **Step 3: Implement the F3/F4/F5 placers, the trap and cross-family placers, and `answer_key()`.**
- [ ] **Step 4: Run the whole `tests/data_gen` folder to see it pass.**
- [ ] **Step 5: Commit.** `git commit -m "feat(v5): grid/comms causes, traps and answer key"`

---

### Task 5: v5 physics and generator (all files, deterministic), then the full generation run

**Files:**
- Create: `src/data_gen/v5/physics.py`, `src/data_gen/v5/generate.py`
- Modify: `.gitignore` (add `data/v5/*.parquet`, `data/v5/answer_key/`, `data/v5/processed/*.parquet`, `data/v5/llm_cache/`)
- Test: `tests/data_gen/test_v5_generate.py`

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces:
  - `class LatchedSensorModel(AntiTheftSensorModel)`: `evaluate_tamper_flags(label, params)`. Cover flags are 1 on every row of a `tamper_top_cover` / `tamper_terminal_cover` episode. `tamper_magnetic` with `params["flag_always"]` sets the magnetic flag on every row (used by `external_field_false_alarm`). Everything else defers to the parent.
  - `class V5Integrator(StatefulRegisterIntegrator)`: `step(meter_id, step_idx, p_data, flow_data, episode: Optional[MeterEpisode], precursor_rate: float = 0.0, breaker_state="CLOSED")`. It applies `params` on top of the parent's physics:
    - `v_range` → voltage drawn in that range.
    - `bias_scale` / `drift_rate` → override the per-episode draws.
    - `intermittent` → on non-effect minutes it returns the parent's no-label output but keeps the label.
    - `comms_lost` → voltage/frequency/neutral are NaN while the label stays `power_cut`.
    - `suppression` → magnetic CT suppression factor.
    - `precursor_rate` → auto-diagnostic WARNING (or ERROR at half that rate) on normal rows.
  - `generate_v5(output_dir: Path, seed=42, n_meters=200, n_days=14, anomaly_fraction=0.18, long_episode_fraction=0.25, grid_quota=None) -> Dict[str, Path]` writes:
    - `telemetry.parquet`: the v4 columns, plus `substation_id, segment_id, dcu_id` after `feeder_id`.
    - `feeder_head.parquet`: `feeder_id, ts, head_voltage_V, total_current_A, delivered_kW, breaker_state`.
    - `substation.parquet`: `substation_id, ts, mv_voltage_kV, tap_position, total_kW`.
    - `assets.parquet`, `customers.parquet`.
    - `maintenance_log.parquet`: `ts, asset_kind, asset_id, action`.
    - `dcu_log.parquet`, `weather.parquet`.
    - `answer_key/root_causes.parquet`.
    - `v5_meta.json`, which holds the generation parameters, per-label episode counts next to v4's, per-cause event counts and the trap share.
  - CLI: `python -m src.data_gen.v5.generate --output-dir data/v5 [--days N] [--meters N] [--seed S]`.

Decisions:
- Head effects: `v_offset`, `mv_offset` and `tap` shift the per-feeder bus voltage before the power flow, so meter voltages and the feeder head stay physically consistent. Each tap step is ±2.5 % of 230 V. `breaker_open` sets `breaker_state="OPEN"` at the head and zeroes delivered kW and current.
- Head voltage noise is σ = 0.3 V. MV is nominal 30 kV with σ = 0.05 kV; `mv_offset` moves it by ±1.5–2.5 kV.
- `delivered_kW` is the sum of the true (unsuppressed) demand of powered meters on the feeder. `total_current_A` is the sum of the trunk currents at each phase's first meter.
- Timestamps are written as ISO strings, as in v4, in `event_timestamp` (telemetry) and `ts` (other files). Parquet is written with `compression="snappy"`. Rows are sorted by their natural key before writing, which makes outputs byte-identical across runs.

- [ ] **Step 1: Write the failing tests.** A module-scope fixture generates `n_meters=24, n_days=2` into `tmp_path_factory` twice, with the same seed.

```python
def test_all_files_written(small_run):
    out = small_run[0]
    for name in ("telemetry", "feeder_head", "substation", "assets", "customers",
                 "maintenance_log", "dcu_log", "weather"):
        assert (out / f"{name}.parquet").exists()
    assert (out / "answer_key" / "root_causes.parquet").exists()

def test_byte_identical(small_run):
    a, b = small_run
    for p in sorted(a.rglob("*.parquet")):
        assert p.read_bytes() == (b / p.relative_to(a)).read_bytes(), p.name

def test_no_label_or_cause_columns_outside_answer_key(small_run):
    out = small_run[0]
    for p in out.glob("*.parquet"):
        cols = set(pd.read_parquet(p).columns)
        assert "cause" not in cols and "is_trap" not in cols
        assert p.name == "telemetry.parquet" or "label" not in cols

def test_cover_flags_latched(small_run): ...          # every tamper_top_cover row has top_cover_opened == 1
def test_power_cut_rows_have_breaker_open_or_nan(small_run): ...
def test_comms_lost_rows_nan_but_labelled_power_cut(small_run): ...  # if any cross-family event lands in the small run
def test_head_breaker_open_matches_feeder_trip(small_run): ...
def test_floating_neutral_rows_split_over_under(small_run): ...  # skipped if none in the small run
```

- [ ] **Step 2: Run them to see them fail.** Command: `python -m pytest tests/data_gen/test_v5_generate.py -v`.
- [ ] **Step 3: Implement `physics.py` and `generate.py`.** Copy v4's minute loop structure from `generate_neighborhood_dataset_v2.generate_v3_dataset` (do not import and patch it). Flush by day. Aggregate the feeder-head and substation rows inside the same loop.
- [ ] **Step 4: Run them to see them pass.**
- [ ] **Step 5: Commit.** `git commit -m "feat(v5): cause-driven generator writing all v5 data sources"`
- [ ] **Step 6: Full run.** Run in the background: `python -m src.data_gen.v5.generate --output-dir data/v5`. Expected: `telemetry.parquet` with 4,032,000 rows, and `v5_meta.json` showing each family label within its tolerance, every cause with ≥ 6 events, and a trap share of 0.13–0.17. Commit `data/v5/v5_meta.json`.

---

### Task 6: Partition, retrain and re-evaluate the detector on v5; rebuild the report bundle

**Files:**
- Create: `src/data/partition_v5.py`, `src/models/train_v5.py`
- Modify: `src/data/partition_v4.py` (`build_v4_splits` gains `manifest_path: Path = V4_SPLITS_MANIFEST, version: str = "4.0.0"`; the defaults are unchanged), `src/models/build_report_bundle.py` (a `DATASETS["v5"]` entry → `models/hybrid_xgb_ewma_v5`, `data/v5/processed`, `technician_reports_v5`), `src/models/evaluate_episodes.py` (a `--dataset v4|v5` flag that selects the model dir, the processed dir and `reports/episode_level_comparison_v5.json`; the default stays v4)
- Test: `tests/data/test_partition_v5.py`

**Interfaces:**
- Produces: `select_held_out_segments(registry: pd.DataFrame, fraction=0.20) -> List[str]` (meter ids); `build_v5_splits(...)`, which writes `data/v5/processed/{train,val,test_temporal,test_spatial}.parquet` and `data/v5/splits_manifest.json`. The cutoffs are v4's.

Decisions: order segments by (substation, feeder, first distance) and take every 5th, starting at index 2. Whole segments are held out. Both substations get held-out meters. The total is 18–22 % of meters.

- [ ] **Step 1: Write the failing tests.** `test_whole_segments_held_out`, `test_both_substations_represented`, `test_fraction_between_18_and_22_percent`, `test_deterministic`. They run on a registry built from `build_topology(42)`, so no data files are needed.
- [ ] **Step 2: Run them to see them fail. Step 3: Implement. Step 4: Run them to see them pass.** Command: `python -m pytest tests/data/test_partition_v5.py -v`.
- [ ] **Step 5: Run the pipeline (background, long).**
  - `python -m src.data.partition_v5`
  - `python -m src.models.train_v5`, which writes `models/hybrid_xgb_ewma_v5/` and `reports/ewma_hybrid_results_v5.json`.
  - `python -m src.models.evaluate_episodes --dataset v5`
  - `python -m src.models.build_report_bundle --dataset v5`

  Expected: Tier-2 macro-F1 on test_spatial is reported. `tamper_top_cover` and `tamper_terminal_cover` F1 are now ≥ 0.97, because the latched flags remove the ceiling. v4 files are unchanged (`git status` shows nothing under `models/hybrid_xgb_ewma_v4` or `reports/*_v4*`).
- [ ] **Step 6: Commit** the code, `data/v5/splits_manifest.json`, the v5 model bundle (`xgb_model.json`, `detector_state.joblib`, `deployed_escalator.joblib`, `deployed_manifest.json`, `eval_report.json`) and the v5 reports. `git commit -m "feat(v5): partition, retrain and evaluate the detector on v5"`

---

### Task 7: Map and console on v5 (two substations)

**Files:**
- Modify: `src/geo/build.py` (a `DATASETS["v5"]` entry: registry `data/v5/telemetry.parquet`, processed dir `data/v5/processed`, `operational_date` `2026-11-26`, detector `hybrid_xgb_ewma_v5`; `load_registry` also reads `substation_id, segment_id, dcu_id` when present; the default `--dataset` becomes `v5`), `src/geo/placement.py`, `src/geo/config.py` (`SUBSTATION_ANCHORS = {"S1": (SUBSTATION_LON, SUBSTATION_LAT), "S2": <a point about 700 m east-north-east, inside the OSM bbox>}`), `src/geo/serve.py` (default `--dataset v5`)
- Test: `tests/geo/test_geo_placement.py` (append)

**Interfaces:**
- `place_meters(..., anchors: Optional[Dict[str, Tuple[float, float]]] = None)` and `feeder_routes(meters, anchors=None)`. When a meter has `substation_id` and `anchors` is given, its trunk starts at that anchor, and bearings are spread over the 6 feeders of each substation. `substation_feature()` becomes `substation_features(anchors=None) -> List[feature]`; keep `substation_feature()` as a wrapper for v4.

- [ ] **Step 1: Write the failing tests.** `test_feeder_routes_start_at_own_substation` (S2 feeders' first coordinate is the S2 anchor) and `test_v4_registry_without_substation_id_unchanged` (v4 output equals the output before the change, for a 12-feeder registry with no `substation_id`).
- [ ] **Step 2: Run them to see them fail. Step 3: Implement. Step 4: Run them to see them pass.** Command: `python -m pytest tests/geo -v`.
- [ ] **Step 5: Build the map.** Run `python -m src.geo.build --dataset v5`, start `python -m src.geo.serve`, and verify in the browser pane that the console shows two substations and that a Field report link opens. Screenshot as proof.
- [ ] **Step 6: Commit** the code and the rebuilt `data/geo/*.geojson`, `status.json` and `manifest.json`. `git commit -m "feat(v5): console on v5 with two substations"`

---

### Task 8: V5Store and the investigation tools

**Files:**
- Create: `src/rootcause/__init__.py`, `src/rootcause/store.py`, `src/rootcause/tools.py`
- Test: `tests/rootcause/conftest.py` (fixture: a 24-meter, 2-day v5 run generated once per session into a tmp dir), `tests/rootcause/test_tools.py`

**Interfaces:**
- `class V5Store: __init__(self, root: Path = PROJECT_ROOT / "data" / "v5")`. It holds lazily loaded frames: `telemetry` (only the columns the tools use; float32; indexed by meter), `feeder_head`, `substation`, `assets`, `customers`, `maintenance`, `dcu_log`, `weather`, `topology` (meters → feeder/segment/dcu/substation). `_read(name)` raises `PermissionError` for any path containing `answer_key`.
- `class InvestigationTools: __init__(self, store: V5Store, meter: str, anchor: pd.Timestamp, report: Optional[dict] = None)`. Methods (all return JSON-serialisable dicts, all clamp times to ≤ anchor, and all return `{"error": "..."}` on bad arguments instead of raising):
  - `report()`
  - `meter_history(meter: str, days: int = 7)`
  - `neighbours(meter: str, scope: str = "segment", minutes: int = 60)` (scope ∈ segment|feeder)
  - `feeder_head(feeder: str, minutes: int = 60)`
  - `other_feeders(minutes: int = 60, substation: Optional[str] = None)`
  - `substation(substation_id: str, minutes: int = 60)`
  - `asset(meter: str)`
  - `meters_like(meter: str, attribute: str, hours: int = 72)` (attribute ∈ batch|firmware|model)
  - `customer(meter: str)`
  - `maintenance(asset_id: str, days: int = 14)`
  - `dcu(dcu_id: str, hours: int = 24)`
  - `weather(hours: int = 48)`
- `TOOL_SCHEMAS: List[dict]`: OpenAI function-calling schemas for the 12 tools. `call(name: str, args: dict) -> dict` dispatches, rejects unknown names, and logs `(name, args, output)` to `self.trail`.
- `meter_window_summary(df) -> dict`: `minutes, missing_minutes, zero_voltage_minutes, v_min, v_mean, v_max, error_minutes, warning_minutes, magnetic_flag_minutes, cover_flag_minutes, kwh, kwh_vs_own_history_pct, history_minutes, neutral_ratio_median`. Numbers are rounded to 1 decimal place (kWh to 2). The "own history" baseline is the same clock hours over up to 7 prior days.

Outputs are compact: `neighbours` returns one summary per meter (≤ 6 for a segment) or, for a feeder, aggregate counts plus the 5 most abnormal meters. Telemetry `label` is never read.

- [ ] **Step 1: Write the failing tests**

```python
def test_answer_key_unreadable(store):
    with pytest.raises(PermissionError):
        store._read("answer_key/root_causes.parquet")

def test_no_future_data(tools_at_noon):
    out = tools_at_noon.meter_history(tools_at_noon.meter, days=7)
    assert out["last_ts"] <= tools_at_noon.anchor.isoformat()

def test_anchor_at_data_start_degrades_gracefully(store, any_meter):
    t = InvestigationTools(store, any_meter, pd.Timestamp("2026-11-13T00:10Z"))
    s = t.meter_history(any_meter, days=7)
    assert s["history_minutes"] <= 10 and "error" not in s

def test_bad_arguments_return_error(tools_at_noon):
    assert "error" in tools_at_noon.neighbours("MS212-TN-9999")
    assert "error" in tools_at_noon.neighbours(tools_at_noon.meter, scope="city")
    assert "error" in tools_at_noon.call("drop_tables", {})

def test_no_leakage_in_any_tool_output(store, sample_anchors):
    banned = set(CAUSES) | {"label", "is_trap", "cause"} | (set(LABEL_FAMILY) - {"__predicted__"})
    for meter, anchor in sample_anchors:      # 20 deterministic anchors
        t = InvestigationTools(store, meter, anchor, report=None)
        for schema in TOOL_SCHEMAS:
            out = json.dumps(t.call(schema["function"]["name"], default_args(schema, t)))
            assert not any(f'"{b}"' in out or b in out.split('"') for b in banned), schema["function"]["name"]

def test_outputs_compact(store, sample_anchors):  # every output < 2,500 characters of JSON
    ...
```

(`report()` is excluded from the label check because it legitimately carries the classifier's predicted label; the fixture passes `report=None`, so it returns `{"error": "no report"}`.)

- [ ] **Step 2: Run them to see them fail. Step 3: Implement. Step 4: Run them to see them pass.** Command: `python -m pytest tests/rootcause/test_tools.py -v`.
- [ ] **Step 5: Commit.** `git commit -m "feat(rootcause): read-only, time-bounded investigation tools"`

---

### Task 9: Rule baseline, eval set, evaluation harness and clue tuning

**Files:**
- Create: `src/rootcause/verdict.py`, `src/rootcause/rule_baseline.py`, `src/rootcause/eval_set.py`, `src/rootcause/evaluate.py`
- Output (committed): `data/v5/root_cause_eval_set.json`, `reports/root_cause_eval_v5.json`, `reports/root_cause_eval_v5.html`
- Test: `tests/rootcause/test_rule_baseline.py`, `tests/rootcause/test_evaluate.py`

**Interfaces:**
- `verdict.py`:
  - `FAMILY_LOOKS_WRONG = "family_looks_wrong"`.
  - `@dataclass class Verdict: cause: str; runner_up: Optional[str]; confidence: float; suggested_family: Optional[str]; evidence: List[Dict[str, str]]; discarded: List[Dict[str, str]]; explanation: str; source: str ("llm"|"rule"|"rule_fallback"); tool_trail: List[dict]; validator: Dict[str, Any]; latency_s: float`, with `to_dict()` and `from_dict()`.
  - `candidate_list(family, seed) -> List[Dict[str, str]]`: shuffled `[{id, description}]` plus the `family_looks_wrong` entry.
- `rule_baseline.py`: `rule_investigate(tools: InvestigationTools, predicted_label: str) -> Verdict`. It raises `ValueError` if the label is outside the six families. The family-mismatch check: if the predicted family is F5 and `feeder_head` shows `breaker_state == "OPEN"` minutes, or delivered kW below 10 % of its own previous hour, then the answer is `family_looks_wrong` with `suggested_family="F4"`. Otherwise there is one scoring function per family (about 10 lines each) that reads 2–4 tools and ranks the candidates. Its evidence `fact` strings quote numbers from the tool outputs.
- `eval_set.py`: `build_eval_set(store, answer_key, predictions: pd.DataFrame, n_target=200, seed=5) -> List[dict]`. Each entry is `{episode_key, event_id, meter, anchor_ts, true_label, true_family, true_cause, is_trap, trap_kind, cross_family, predicted_label, predicted_family}`.
  - Only events whose representative row at the anchor is in `test_temporal` or `test_spatial` are eligible.
  - The anchor is the start plus min(10, duration − 1) minutes.
  - The set is stratified by (family, cause), includes all traps up to ≈30, and includes every eligible cross-family trap.
  - `predicted_label` is the v5 detector's Tier-2 prediction at the anchor row.
  - Predictions come from `HybridXGBoostDetector.load(models/hybrid_xgb_ewma_v5).predict` on those meters' rows, with 24 h of history before the anchor.
- `evaluate.py`: `score(entries, verdicts) -> dict` and the CLI `python -m src.rootcause.evaluate [--build-eval-set]`, which runs the rule baseline on every entry and writes the JSON and HTML reports. Metrics:
  - Group A (predicted family == true family): top-1, top-2 (cause or runner-up), per family, traps vs non-traps, chance (mean 1/|candidates|) and majority cause per family.
  - Group B (family wrong): mismatch detection rate and the suggested-family accuracy.

Scoring as in spec §7. In group A, `family_looks_wrong` counts as wrong. In group B, only `family_looks_wrong` is correct.

- [ ] **Step 1: Write the failing tests**

```python
def test_score_groups():
    e = [dict(true_family="F1", predicted_family="F1", true_cause="surge_damage", is_trap=False, cross_family=False),
         dict(true_family="F4", predicted_family="F5", true_cause="cable_fault", is_trap=True, cross_family=True)]
    v = [Verdict("surge_damage", "bad_batch", .7, None, [], [], "", "rule", [], {}, 0.0),
         Verdict(FAMILY_LOOKS_WRONG, None, .6, "F4", [], [], "", "rule", [], {}, 0.0)]
    s = score(e, v)
    assert s["group_a"]["top1"] == 1.0 and s["group_b"]["mismatch_detected"] == 1.0
    assert s["group_b"]["suggested_family_correct"] == 1.0

def test_family_looks_wrong_on_correct_family_is_wrong(): ...
def test_rule_rejects_out_of_family_label(tools): pytest.raises(ValueError, rule_investigate, tools, "tamper_io_swap")
def test_rule_flags_comms_when_head_breaker_open(small_store_with_breaker_trip): ...  # uses a cross-family event of the fixture run
def test_rule_evidence_numbers_are_grounded(tools_on_fixture_events):  # Task 11's ungrounded_numbers() returns [] for every rule verdict
    ...
```

- [ ] **Step 2: Run them to see them fail. Step 3: Implement. Step 4: Run them to see them pass.** Command: `python -m pytest tests/rootcause -v`.
- [ ] **Step 5: Build the eval set and score.** Run `python -m src.rootcause.evaluate --build-eval-set`. Expected: 180–220 entries, about 30 traps, every eligible cross-family trap, and the rule baseline's group-A top-1 printed next to chance.
- [ ] **Step 6: Tune the clues.** If group-A top-1 ≥ 0.90 or < chance + 0.20, change `knobs.py` (decoy counts, noise levels, clue magnitudes), regenerate (Task 5 step 6, then Task 6 step 5), and repeat step 5. Record each attempt's knob values and the top-1 they gave in `reports/root_cause_eval_v5.json["tuning_log"]`. Stop at the first setting inside the band.
- [ ] **Step 7: Commit.** `git commit -m "feat(rootcause): rule baseline, fixed eval set and evaluation harness"`

---

### Task 10: LLM client and disk cache

**Files:**
- Create: `src/rootcause/llm_client.py`
- Test: `tests/rootcause/test_llm_client.py`

**Interfaces:**
- `class LLMClient(Protocol): model: str; def chat(self, messages: List[dict], tools: Optional[List[dict]] = None, tool_choice: str = "auto", json_mode: bool = False) -> dict`. The return value is the assistant `message` dict (OpenAI shape: `content`, `tool_calls`).
- `class GroqClient`:
  - `__init__(self, model: Optional[str] = None, api_key: Optional[str] = None, timeout: float = 60.0, max_retries: int = 2)`.
  - It POSTs to `https://api.groq.com/openai/v1/chat/completions` with `requests`.
  - On 429 it retries after `Retry-After` (capped at 20 s). On 5xx or a timeout it raises `LLMUnavailable` once the retries are used up.
  - It never includes the key in exception text.
  - `GroqClient.available() -> bool` is True iff `GROQ_API_KEY` is set.
- `class ScriptedClient(LLMClient)`: returns preset messages in order. Tests use it.
- `class InvestigationCache: __init__(self, root=PROJECT_ROOT / "data" / "v5" / "llm_cache")`, `key(episode_key, prompt, model) -> str` (sha256), `get(key) -> Optional[dict]`, `put(key, record: dict)`. It writes `record` as JSON atomically (a temp file, then `os.replace`).

- [ ] **Step 1: Write the failing tests**

```python
def test_cache_roundtrip_and_language_in_key(tmp_path):
    c = InvestigationCache(tmp_path)
    k_en = c.key("MS212-TN-0005@2026-11-26T10:00Z", "prompt-en", "m"); k_fr = c.key("MS212-TN-0005@2026-11-26T10:00Z", "prompt-fr", "m")
    assert k_en != k_fr
    c.put(k_en, {"verdict": {"cause": "x"}}); assert c.get(k_en)["verdict"]["cause"] == "x"

def test_groq_retries_429_then_succeeds(monkeypatch): ...   # fake requests.post: 429 (Retry-After: 0), then 200
def test_groq_raises_unavailable_without_leaking_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret123")
    # fake post always 503
    with pytest.raises(LLMUnavailable) as ei: GroqClient(max_retries=1).chat([{"role": "user", "content": "x"}])
    assert "gsk_secret123" not in str(ei.value)
def test_available_reflects_env(monkeypatch): ...
```

- [ ] **Step 2: Run them to see them fail. Step 3: Implement. Step 4: Run them to see them pass.** Command: `python -m pytest tests/rootcause/test_llm_client.py -v`.
- [ ] **Step 5: Commit.** `git commit -m "feat(rootcause): Groq client, scripted client and response cache"`

---

### Task 11: Investigator loop and guardrails

**Files:**
- Create: `src/rootcause/validate.py`, `src/rootcause/investigator.py`
- Test: `tests/rootcause/test_validate.py`, `tests/rootcause/test_investigator.py`

**Interfaces:**
- `validate.py`:
  - `ungrounded_numbers(text: str, tool_outputs: List[str]) -> List[str]`. Number tokens are matched by `(?<![\w.:-])-?\d+(?:\.\d+)?(?![\w:-])` (so ids like `MS212-TN-0005` and ISO times are skipped). A token is grounded if the same value, normalised by stripping trailing zeros, appears as a token in any output. `0` and `1` are always grounded.
  - `check_verdict(raw: dict, candidates: List[str], tool_outputs: List[str]) -> List[str]`: a list of problems, which is empty when the verdict is valid. It checks the required keys, that `cause` and `runner_up` are in the candidates, that `suggested_family` is present iff the cause is `family_looks_wrong` and is one of F1–F6, that confidence is in [0, 1], and that no number in `evidence[].fact` or `explanation` is ungrounded.
- `investigator.py`:
  - `@dataclass class CaseContext: meter: str; anchor: pd.Timestamp; predicted_label: str; report: dict; lang: str; episode_key: str`.
  - `investigate(ctx, store, client: Optional[LLMClient], cache: Optional[InvestigationCache] = None, budget: int = 8) -> Verdict`. It raises `ValueError` for a label outside the six families.
  - The flow:
    1. Build the system prompt: the role, the rule "cite only numbers you saw in tool output", the language, the candidate list via `candidate_list(family, seed=hash(episode_key))`, and the JSON contract.
    2. Look up the cache.
    3. Loop: call `client.chat` with `TOOL_SCHEMAS`, execute the tool calls through `InvestigationTools.call`, and add each result as a `tool` message. At most `budget` calls; after that, one final `chat` with `tool_choice="none"` and `json_mode=True`.
    4. Parse the JSON and run `check_verdict`. If there are problems, send one retry message that lists them. If the problems remain, or on `LLMUnavailable` or a JSON error, return `rule_investigate(...)` with `source="rule_fallback"` and `validator={"ok": False, "problems": [...], "note": "LLM unavailable"}`.
    5. Cache only successful LLM verdicts, together with the full message log (the audit trail).
  - With `client=None`, it returns the rule verdict with `source="rule"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_ungrounded_numbers():
    outs = ['{"v_max": 262.4, "error_minutes": 14}']
    assert ungrounded_numbers("Peak 262.4 V for 14 min on MS212-TN-0005 at 2026-11-26T10:00", outs) == []
    assert ungrounded_numbers("Peak 270 V", outs) == ["270"]
    assert ungrounded_numbers("262.40 V", outs) == []

def test_happy_path_with_scripted_client(fixture_case, store):
    client = ScriptedClient([tool_call("neighbours", {"meter": M, "scope": "segment"}),
                             final_json(cause=fixture_case.true_cause_id, numbers_from="neighbours")])
    v = investigate(fixture_case.ctx, store, client)
    assert v.source == "llm" and v.validator["ok"] and len(v.tool_trail) == 1

def test_budget_enforced(fixture_case, store):  # client asks for tools forever → exactly 8 executed, then tool_choice="none"
    ...
def test_bad_tool_args_count_and_continue(fixture_case, store): ...  # first call neighbours(scope="city") → error in trail, loop goes on
def test_invented_number_retry_then_fallback(fixture_case, store):
    client = ScriptedClient([final_json(explanation="voltage hit 999 V"), final_json(explanation="voltage hit 999 V")])
    v = investigate(fixture_case.ctx, store, client)
    assert v.source == "rule_fallback" and "999" in " ".join(v.validator["problems"])
def test_unavailable_falls_back_and_is_not_cached(fixture_case, store, tmp_path): ...
def test_cache_hit_makes_no_call(fixture_case, store, tmp_path): ...   # second investigate() with a ScriptedClient([]) succeeds from cache
def test_out_of_family_label_raises(fixture_case, store): ...
```

- [ ] **Step 2: Run them to see them fail. Step 3: Implement. Step 4: Run them to see them pass.** Command: `python -m pytest tests/rootcause -v`.
- [ ] **Step 5: Commit.** `git commit -m "feat(rootcause): tool-using LLM investigator with grounding guardrails"`

---

### Task 12: "Likely root cause" report section, `/api/root_cause`, console button

**Files:**
- Modify: `src/models/report_knowledge.py` (add the `UI_TEXT` keys `s_root_cause` (EN "Likely root cause", FR "Cause racine probable", AR "السبب الجذري المرجح"), `rc_runner_up`, `rc_confidence`, `rc_trail`, `rc_discarded`, `rc_source_llm`, `rc_source_rule`, `rc_source_fallback` (EN "Rule baseline — LLM unavailable"), `rc_family_wrong`), `src/models/technician_report.py`, `src/geo/serve.py`, `web/js/ui/panels.js`, `web/css/app.css`
- Test: `tests/models/test_technician_report.py` (append), `tests/geo/test_serve_root_cause.py`

**Interfaces:**
- `generate_technician_report(..., root_cause: Optional[dict] = None)` stores the dict at `technician["root_cause"]`. `render_report_markdown` and `render_report_html` render the section right after the `s_summary` ("What happened") section, only when it is present. The section shows: cause (its description), runner-up, confidence, the source label, the suggested family when the cause is `family_looks_wrong`, the numbered trail (tool, then the fact cited), and what was discarded and why. With no `root_cause`, the output is identical to today's.
- `serve.py`:
  - `RootCauseBackend(report_backend: ReportBackend)` reuses the report backend's detail to get the predicted label and the JSON report.
  - `GET /api/root_cause?meter=&time=&lang=` → 200 with the `Verdict.to_dict()` JSON, plus `"cause_description"`.
  - Out-of-family label → 422 with the text "Root-cause investigation covers device_fault, meter drift/bias, over/undervoltage, power_cut, dropout/missing_data and tamper_magnetic."
  - An unknown meter → 404.
  - `GET /api/report?...&root_cause=1` includes the cached verdict when one exists.
  - `/api/health` adds `"root_cause": bool` and `"llm": GroqClient.available()`.
  - The client is `GroqClient()` when a key is set, else `None` (the rule baseline).
- `panels.js`: inside `reportLinks(ep)`, a `<button class="rc-btn">Generate root cause</button>`, shown when `health.root_cause`. On click it fetches `/api/root_cause` with the current language, shows a spinner, renders cause / runner-up / confidence / source badge / trail into `<div class="rc-result">`, and rewrites the Field-report links to add `&root_cause=1`. On a 422 it shows the server's sentence in place.

- [ ] **Step 1: Write the failing tests**

```python
def test_report_without_root_cause_unchanged(sample_detail):
    a = render_report_markdown(generate_technician_report(sample_detail))
    assert "Likely root cause" not in a

def test_report_with_root_cause_after_summary(sample_detail, sample_verdict):
    md = render_report_markdown(generate_technician_report(sample_detail, root_cause=sample_verdict))
    assert md.index("## What happened") < md.index("## Likely root cause") < md.index("## " + t("s_why", "en"))
    assert "Rule baseline — LLM unavailable" in render_report_markdown(
        generate_technician_report(sample_detail, root_cause={**sample_verdict, "source": "rule_fallback"}))

def test_report_root_cause_arabic_heading(sample_detail, sample_verdict): ...

# tests/geo/test_serve_root_cause.py — Handler with a stub RootCauseBackend (no model loading)
def test_out_of_family_returns_422(): ...
def test_unknown_meter_404(): ...
def test_health_reports_llm_flag(monkeypatch): ...
def test_root_cause_json_shape(): ...  # keys: cause, runner_up, confidence, source, evidence, discarded, explanation, cause_description
```

- [ ] **Step 2: Run them to see them fail. Step 3: Implement. Step 4: Run them to see them pass.** Command: `python -m pytest tests/models/test_technician_report.py tests/geo -v`.
- [ ] **Step 5: Verify in the browser.** Start `python -m src.geo.serve` with no key, open `/web/`, pick a device_fault episode, and click "Generate root cause". The rule verdict appears with a "Rule baseline" badge, and the FR report link shows "Cause racine probable". Pick a `tamper_io_swap` episode and click: the sentence about the six families is shown. Screenshot as proof.
- [ ] **Step 6: Commit.** `git commit -m "feat: on-click root-cause section in the technician report and console"`

---

### Task 13: Showcase runs, summary and project status

**Files:**
- Create: `src/rootcause/showcase.py`
- Modify: `src/rootcause/evaluate.py` (the HTML summary gains a showcase table when `reports/root_cause_showcase/showcase.json` exists), `PROJECT_STATUS.md`, `README.md`
- Output (committed): `reports/root_cause_showcase/showcase.json`, one audit file per episode, and `reports/root_cause_eval_v5.html`
- Test: `tests/rootcause/test_showcase.py`

**Interfaces:**
- `pick_showcase(entries, k=6) -> List[dict]`: deterministic. It covers ≥ 4 families, ≥ 2 traps, and ≥ 1 cross-family trap, and takes only entries where the rule baseline's answer exists.
- CLI: `python -m src.rootcause.showcase [--limit N] [--allow-more]`. With `N > 6` and no `--allow-more`, it exits with code 2 and the message "Showcase is capped at 6 Groq runs; pass --allow-more to exceed it." Without `GROQ_API_KEY`, it exits with code 3 and says to set the variable.
- For each episode it prints and records: the LLM verdict, the rule verdict, the true cause, the tool trail, the validator result, the number of tool calls and the latency.

- [ ] **Step 1: Write the failing tests.** `test_pick_showcase_coverage` (on the committed eval set), `test_cap_enforced` (`main(["--limit", "7"])` raises `SystemExit(2)`), and `test_requires_key` (without the env var, `SystemExit(3)`).
- [ ] **Step 2: Run them to see them fail. Step 3: Implement. Step 4: Run them to see them pass.** Command: `python -m pytest tests/rootcause/test_showcase.py -v`.
- [ ] **Step 5: Run the showcase.** Only if `GROQ_API_KEY` is set in the user's environment: `python -m src.rootcause.showcase`, then `python -m src.rootcause.evaluate`. If the key is absent, ask the user to run it and leave the showcase table out of the summary.
- [ ] **Step 6: Update the docs.** Add the v5 results to `PROJECT_STATUS.md`: a v5 detector table next to v4 (with cover-tamper F1 before and after), the rule baseline vs chance and majority (per family, traps, mismatch detection), and the showcase table with no accuracy claim. Add the README commands for generate → partition → train → evaluate → serve on v5.
- [ ] **Step 7: Run the full suite.** Command: `python -m pytest`. Expected: everything passes, including the 127 existing tests.
- [ ] **Step 8: Commit.** `git commit -m "docs+feat: root-cause showcase, v5 results and status"`

---

## Decisions this plan adds (check these)

1. **Grid-label quotas get ±25 % tolerance**, not v4's exact 400. Every cause needs ≥ 6 events, and a substation-wide event labels about 100 meters at once. So F3/F4 meter-episode counts can differ from v4's within that band, and `v5_meta.json` reports them next to v4's.
2. **"GPRS" means `Cellular-4G`;** `G3-PLC` and `W-Mbus` meters report through DCUs.
3. **Tools summarise raw telemetry, never labels**, including the neighbours' labels. A real operator sees readings and flags, not ground truth.
4. **The eval set stores the v5 detector's prediction per episode** when the set is built, so the rule baseline can be re-scored without reloading the detector.
5. **`requests` instead of the Groq SDK:** no new dependency.

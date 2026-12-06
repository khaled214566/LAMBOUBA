# v5 Dataset + LLM Root-Cause Investigator — Design

**Date:** 2026-12-06 · **Status:** draft, awaiting approval (owner answers recorded in §11)

## 1. Intent

The classifier says *what* is wrong with a meter (25 classes, 97.6 % macro-F1 on
unseen meters). The deterministic technician report says *what evidence* supports
that. Neither says **why it happened**. A `device_fault` on a 12-year-old meter, a
`device_fault` after a lightning surge that killed five meters on the same cable,
and a `device_fault` from a bad manufacturing batch need three different crews.

This project adds an **LLM investigator** that works out the root cause the way a
STEG engineer would: it decides what to look at (this house, its neighbours, the
feeder head, other feeders, the substation, asset and maintenance records,
weather), notices when a source is misleading, picks the most likely cause from a
list of candidates, and explains the choice.

### Why an LLM and not rules (the justification we pitch)

Comparing a house with its neighbours is the core clue, but a fixed rule can do a
single comparison. The LLM is justified because:

1. **Which data to read depends on the suspicion.** Asset age matters for a dead
   meter; the feeder head matters for overvoltage; billing history matters for a
   bias. The investigator chooses, and the report shows what it chose and why.
2. **Sources contradict each other.** A neighbour shows the same anomaly but has
   its own tamper flag; a whole street "drops out" because one concentrator lost
   comms, not because power was cut. Knowing which source to trust is the skill.
3. **How far to look varies.** Neighbours settle a single-house fault; other
   feeders only matter to tell a substation event from a feeder event.

The owner's success criterion: given ~5 candidate causes per case, the LLM picks
the right one far more often than chance and explains it better than a rule. **A
hand-written rule matching its accuracy is acceptable** as long as the LLM's
explanation is better; we report both honestly.

## 2. Goals, non-goals, anti-goals

**Goals**
- G1. A v5 dataset where every anomaly episode in six cause families has a
  **hidden true cause**, and each cause leaves physically consistent, overlapping,
  noisy clues across several data sources — especially neighbour patterns.
- G2. A tool-using LLM investigator (free tier, Groq) that returns a structured
  root-cause verdict with cited evidence, discarded sources and confidence. It may
  also say **"the classifier's family looks wrong"** and name the family it
  believes instead (owner decision, §11).
- G3. A no-key evaluation of the **rule baseline** over the full eval set (chance,
  majority, per family, traps), plus **at most 6 Groq showcase runs** that show the
  LLM works end to end, each printed next to the rule baseline's answer.
- G4. The root cause appears as a new section in the existing technician report,
  generated **only when a user clicks "Generate root cause"** in the console.

**Non-goals**
- The LLM does not change the 25-class classification or the deterministic report.
- No fine-tuning, no new anomaly classes, no cloud deployment.
- Root causes for the 15 classes outside the six families (later work).

**Anti-goals (failure even if it "works")**
- **Answer leakage:** any tool output that states the cause ("damaged by surge",
  `cause=old_meter`). Logs record events, never conclusions.
- **Single-giveaway causes:** if one field alone always identifies a cause, it is
  a lookup, not reasoning. Every cause needs at least two corroborating sources and
  at least one other cause must share each individual clue.
- **Invented evidence:** any number in the LLM's answer that is not in a tool output.
- **v4 drift:** changing v4 files or v4 results. v4 stays the published baseline.

## 3. Constraints

- Python stack already in use (pandas, pyarrow, numpy, xgboost, scikit-learn).
- Deterministic: same seed → byte-identical v5 data (same guarantee as v4).
- Same scale as v4 unless noted: 200 meters, 12 feeders, 14 days, 1-minute data,
  same 25 labels and same feature definitions, so the detector pipeline is reused.
- Groq is called **only on a user click** (console) or by the showcase script,
  which is hard-capped at **6 episodes** per run. No batch LLM evaluation. Responses
  cached on disk by (episode, prompt-hash, model), so a repeated click is free.
- API key only from the `GROQ_API_KEY` environment variable; never in code, logs
  or commits. Without a key everything else (data, rule baseline, report) works.

## 4. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Sidecar files over v4 (causes assigned after the fact) | Keeps v4 and all results; but v4 grid events are **always** whole-feeder and per-meter anomalies **always** isolated, so neighbours could never distinguish causes within a class | Rejected: neighbour reasoning is the core of the pitch |
| A+ | Sidecars + a small overlay of extra partial-group episodes | Neighbours matter; overlay episodes unseen by the classifier, two data versions to explain | Rejected in favour of B |
| **B** | **v5 generator where causes drive the simulation** | New data + retrain + re-evaluate; but every clue is physically produced by its cause | **Chosen by the owner** |

LLM provider: **Groq (Llama 3.x 70B class)** chosen; Gemini Flash and local
Ollama considered. Code is provider-agnostic behind one `LLMClient` interface;
switching is configuration.

## 5. The v5 world (what the generator must add)

### 5.1 Topology (new structure, all exported)
- **2 substations × 6 feeders** (v4: 1 × 12). Substation-level events hit several
  feeders; "other feeders" become informative.
- **Service-cable segments:** each feeder is split into segments of 3–6 houses
  sharing a cable/pole. Cable faults and floating neutrals hit one segment.
- **Concentrators (DCUs):** each PLC meter belongs to one DCU (≈20–30 meters,
  can span two feeders); GPRS meters bypass DCUs.
- **Meter physical location:** indoor / outdoor cabinet (drives water ingress).

### 5.2 New data sources (one file each, joined on ids and time)

| File | Grain | Content |
|---|---|---|
| `telemetry.parquet` | meter × minute | v4 schema + `segment_id`, `dcu_id`, `substation_id` |
| `feeder_head.parquet` | feeder × minute | head voltage, total current, delivered kW, breaker state |
| `substation.parquet` | substation × minute | MV-side voltage, transformer tap position, total kW |
| `assets.parquet` | meter | model, batch id, firmware version, install date, location |
| `customers.parquet` | meter | contract type (PV / no PV), occupant-change date, prior fraud cases |
| `maintenance_log.parquet` | event | date, asset (meter / feeder / substation / DCU), action (e.g. "tap changed", "meter replaced", "firmware update pushed to batch B7", "planned outage") — never a diagnosis |
| `dcu_log.parquet` | DCU × event | link up/down, packet-loss bursts |
| `weather.parquet` | hour | Sfax temperature, rain, storm/lightning indicator |
| `root_causes.parquet` | episode | **answer key**: meter, start, end, label, cause, is_trap. Never readable by any tool |

### 5.3 Cause catalogue (six families, 4–5 causes each)

Each cause lists the clues it produces. Clues deliberately overlap between causes.

**F1 `device_fault`**
- *end_of_life* — install date 9–14 y ago; rising WARNING rate in prior days; isolated.
- *surge_damage* — storm hour; feeder-head voltage spike seconds before; 2–5 meters on the **same segment** fail together.
- *bad_batch* — same batch id failing on **other feeders** within days; meter age normal.
- *firmware_regression* — firmware update pushed to a batch hours before; same-firmware meters across feeders show errors.
- *water_ingress* — outdoor cabinet; heavy rain 6–48 h before; intermittent ERRORs before the hard fault.

**F2 `meter_drift` / `constant_bias` (metering accuracy)**
- *sensor_ageing* — old meter, slow drift, isolated.
- *heat_stress* — heat-wave hours; same-model meters on several feeders drift during hot hours and recover at night.
- *bad_calibration_after_swap* — maintenance log: meter replaced recently; bias from day one.
- *batch_calibration* — same batch biased across feeders, same direction and size.
- *loose_terminal* — intermittent bias with neutral-ratio oddities; recent intervention on the meter.

**F3 `overvoltage` / `undervoltage`**
- *upstream_supply* — substation MV voltage out of band; **all feeders** of that substation affected.
- *tap_misset* — maintenance log "tap changed" on that substation/feeder; one feeder affected, starts right after.
- *feeder_overload* — evening peak / heat; undervoltage grows with **distance** along the feeder; feeder-head current high.
- *floating_neutral* — one **segment** only; some houses over, some under at the same time.
- *light_load_night* — night, low feeder load, overvoltage at the far end; feeder-head voltage at the top of band.

**F4 `power_cut`**
- *substation_outage* — several feeders, substation kW → 0.
- *feeder_breaker_trip* — one whole feeder; feeder-head current spike just before; breaker OPEN at head.
- *cable_fault* — one segment only; neighbours on other segments fine.
- *planned_outage* — maintenance log scheduled outage for that feeder/time window.
- *customer_disconnection* — single house; customer record (non-payment) or customer breaker; neighbours fine.

**F5 `dropout` / `missing_data` (communications)**
- *dcu_failure* — all meters on one DCU (across feeders) silent; DCU log link down; power present at feeder head.
- *plc_noise* — PLC meters on one feeder intermittent; GPRS meters on same feeder fine; noisy load hours.
- *gprs_outage* — GPRS meters in an area silent; PLC meters fine.
- *comms_module_fault* — single meter; often old or one batch; neighbours fine.

F5 has four causes. "Missing data because the power was actually off" is **not** an
F5 cause: telemetry labels follow physics, so those minutes are labelled
`power_cut`. It is modelled as a **cross-family trap** instead (§5.4).

**F6 `tamper_magnetic`**
- *genuine_magnet_fraud* — isolated; consumption well below the house's own history; occupant change or prior case possible.
- *external_field_false_alarm* — magnetic flag on 2–4 **adjacent** meters (workshop/equipment nearby); consumption matches history.
- *repeat_offender* — prior fraud case in customer record; pattern matches past episode.
- *device_sensor_glitch* — flag on one meter with no consumption drop; meter batch with known sensor issues.

**Label consistency rule (all families):** the per-minute label is whatever the
physics at that meter produces. So `floating_neutral` gives some meters
`overvoltage` and others `undervoltage` in the same event (both F3);
`cable_fault` and `customer_disconnection` give `power_cut` on one segment / one
house (new in v5 — v4 power cuts were always whole-feeder); `dcu_failure` gives
`dropout` on every meter of that DCU, even across feeders;
`external_field_false_alarm` is still labelled `tamper_magnetic` (the flag really
fires) — the *cause* is what differs.

### 5.4 Trap cases (≈15 % of family episodes, flagged `is_trap` in the answer key)

Designed so the first obvious clue points the wrong way, e.g.: an old meter that
actually died from a surge (age is a red herring, segment neighbours died too); a
neighbour with the same anomaly that is its own unrelated tamper; overvoltage on
one segment during a feeder-wide event.

**Cross-family traps:** a power cut during which the meter's comms also drop, so
rows go missing. The label is `power_cut` (physics), but the classifier may say
`dropout`. The feeder head and the neighbours show the outage. This is the case
built for the investigator's "family looks wrong" answer.

### 5.4b Cover tamper fix (owner decision)
In v5 the cover-open / terminal-cover flags stay on for the **whole episode**, as
on a real MS212, instead of v4's intermittent behaviour. This removes the known
~77 % / ~85 % ceiling on those two classes. The change in their scores is reported
openly next to v4.

### 5.5 What stays the same
Labels, feature definitions, splits design (train/val/test_temporal/test_spatial),
detector code. The detector is retrained on v5 with the v4 recipe; v5 results are
reported next to v4, never replacing them.

## 6. The investigator

### 6.1 Tools (read-only, plain Python over v5 files, all time-bounded to ≤ the anchor time)
`report(episode)` (the existing deterministic report JSON) ·
`meter_history(meter, days)` · `neighbours(meter, t, scope=segment|feeder)` ·
`feeder_head(feeder, t)` · `other_feeders(t, substation=…)` · `substation(id, t)` ·
`asset(meter)` · `meters_like(batch|firmware|model, t)` · `customer(meter)` ·
`maintenance(asset, days)` · `dcu(dcu_id, t)` · `weather(t, hours)`.
Outputs are compact summaries (counts, min/mean/max, lists), not raw minute dumps,
to fit free-tier token limits.

### 6.2 Loop
Input: classification, deterministic report, candidate causes for the predicted
family (ids + one-line descriptions, shuffled per episode), plus one extra
candidate **`family_looks_wrong`**. The model calls tools via function calling
(budget: 8 calls), then returns JSON:
`{cause, runner_up, confidence, suggested_family (only if cause = family_looks_wrong), evidence:[{tool, fact}], discarded:[{source, why}], explanation}`.
When it answers `family_looks_wrong`, the report shows its suggested family and
the evidence; it does **not** re-run with the other family's causes (keeps it to
one investigation per click).

### 6.3 Guardrails
- Every number in `evidence` / `explanation` must appear in a tool output → else
  one retry, then fall back to the rule baseline's answer marked "LLM unavailable".
- `cause` must be one of the candidates.
- Full prompt, tool calls and response logged per episode (audit trail), cached.

### 6.4 Baselines
- **Rule baseline** (hand-written, ~10 lines per family) using the same tools,
  including its own simple family-mismatch check (feeder head shows outage while
  classifier says comms).
- Chance and majority cause.
- The "LLM without tools" ablation is **dropped**: with a 6-run cap it would not
  say anything reliable.

## 7. Evaluation

- **Eval set:** ≈200 episodes from v5 test splits, stratified by family and cause,
  ≈30 traps, plus every cross-family trap. Fixed list stored in the repo. An
  episode is one **event** with one representative meter (a surge that kills five
  meters counts once).
- **Scoring:** for episodes where the classifier got the family right, the answer
  is correct if it names the true cause. Where the classifier got the family
  wrong, it is correct only if it answers `family_looks_wrong` (bonus metric: the
  suggested family is right). A `family_looks_wrong` answer on a correctly
  classified episode counts as wrong. Both groups are reported separately.
- **Rule baseline (no key, full eval set):** top-1 / top-2, per family, traps vs
  non-traps, mismatch detection rate, vs chance and majority.
- **LLM showcase (≤ 6 Groq runs):** chosen to cover different families, at least
  two traps and one cross-family trap. For each: the LLM's answer, the rule's
  answer, the true cause, the tool trail, validator result, tool-call count and
  latency. No accuracy percentage is claimed from 6 runs; the claim is "it works,
  and here is how it reasons".
- The harness can run more episodes with `--limit N` if the owner later wants
  that; the default and the documented command use 6.
- Output: `reports/root_cause_eval_v5.json` + a short HTML summary.

## 8. Report and console integration
- New section **"Likely root cause"** after "What happened" in the technician
  report (EN/FR/AR headings; the LLM writes in the report's language).
- Shows: cause, runner-up, confidence, the investigation trail (sources read in
  order, what each showed, what was discarded and why).
- Generated only when the user clicks **"Generate root cause"** next to the
  Field-report links in the console (new `/api/root_cause` endpoint on the
  existing `src.geo.serve` server); cached per episode; the report renders
  without it. Without a key the button shows the rule baseline's answer, labelled
  as such.

## 9. Delivery order (my call)
1. v5 generator + new files + answer key + determinism test.
2. Partition, retrain, re-evaluate detector on v5; rebuild report bundle and map.
3. Tools + rule baseline + evaluation harness (works with no key).
4. LLM client (Groq + mock) + investigator loop + guardrails.
5. Rule-baseline evaluation, ≤ 6 showcase runs, report section, console button,
   PROJECT_STATUS update.

## 10. Left to the builder
Exact segment/DCU sizes within the stated ranges; clue magnitudes and noise levels
(tuned so the rule baseline is clearly above chance but below ~90 %); file
compression; prompt wording; Groq model id available at build time; HTML styling.

## 11. Decisions log

**Owner decisions**
- Approach B (v5 dataset where causes drive the simulation); Groq as provider.
- Six cause families; the LLM decides how far to look and may read the whole grid.
- A rule with the same accuracy is acceptable if the LLM explains better.
- Wrong-family episodes: the investigator may answer "family looks wrong" (option b).
- Groq runs only on a user click, plus at most 6 showcase examples for now.
- Cover-tamper flags persist for the whole episode in v5.
- The v4 verification tree stays as deployed.

**My calls (check these)**
1. **Episode unit** = one event with one representative meter in the eval set, so
   multi-meter events are not counted several times.
2. **Episode counts and lengths match v4** (same per-class quotas, same share of
   long episodes); causes are sampled *inside* those quotas, so v5 detector scores
   stay comparable with v4.
3. **The generator owns the topology** (substations, segments, DCUs); the map
   assets are rebuilt from it; the console defaults to v5 with v4 behind a flag.
4. **Held-out meters re-picked for v5**, spread over both substations, whole
   segments held out together; the `neighbours` tool still reads every meter, as a
   real operator could.
5. "Power off → missing data" moved from F5 to a cross-family trap, so labels
   always follow physics.
6. No-tools LLM ablation dropped (not meaningful at 6 runs).
7. "Family looks wrong" does not trigger a second investigation with the other
   family's causes; it reports the suggested family and stops.

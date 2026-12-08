# 3-minute demo replay — design

**Date:** 2026-12-08 · **Status:** approved in conversation ("start building this now")

## Why

The PowerSense console replays the v5 test window, which carries training-grade anomaly
density: 16 % of meter-minutes are anomalous, about 6 episodes per meter per day, 33 meters
already in an episode at the first replayed minute, and up to 200 alerts at once (one per
meter for each grid-wide event). Played at 60×, a new alert arrives about every second. It
does not look like a real STEG network, and it buries the story in front of the judges.

## Goals

- A **3-minute live demo**: in that time, **5–6 anomalies** appear on their own.
- Every anomaly class and root-cause family can still be shown, **on demand**, from the
  Episode Replay page.
- **STEG grid problems show as one grid incident** (feeder or substation), raised from the
  feeder-head and substation data, with the affected meter alerts grouped under it.

## Non-goals

- No change to the v5 training data, the detector or its scores.
- The existing v5 console mode keeps working as it is.

## Anti-goals

- Jumped-to anomalies must not be preloaded: they appear only after the jump.
- One clock: everything on screen (dashboard, map, alerts) stays consistent with it.

## Decisions (user)

1. Grid problems → **one grid incident** per feeder/substation event, meter alerts grouped
   under it.
2. Jump → **the clock jumps**: the replay seeks to just before the chosen anomaly, which is
   then detected live. Alerts already seen stay; anything skipped over is not dumped into the
   list.
3. Demo length 3 minutes, 5–6 automatic anomalies.

## Approaches considered

- **Subsample the v5 test window** (drop most episodes): rejected. Telemetry is generated
  with the anomalies baked in, so removing episodes means regenerating anyway.
- **Patch the console** (start later, slow down, stricter confirmation): rejected. It hides
  the density without fixing it, and still can't guarantee every class is available.
- **Scripted demo dataset from the v5 generator** (chosen): same physics and topology
  (seed 42, 200 meters), but the anomalies are placed on a script instead of drawn to a budget.

## Design

### Demo dataset — `data/demo/`

`python -m src.data_gen.v5.demo` generates 5 days (2026-11-13 → 11-17) with the v5 physics,
the same topology and the same file set as v5 (telemetry, feeder_head, substation, assets,
customers, maintenance_log, dcu_log, weather, answer_key), so the reports and the
root-cause investigator work on it unchanged.

- **Days 1–2: history.** No scripted anomalies. Gives the detector's causal EWMA its
  warm-up, the daily-load chart its past, and the investigator its records.
- **Replay range: day 3 06:00 → day 5 23:59.**
- **Live window, 06:00–09:00 (= 3 minutes at 60×):** 6 scripted anomalies, about 30
  minutes apart, each finished before the next starts. Mix: a magnetic tamper, an
  overcurrent, a feeder breaker trip (grid incident), a constant bias, a phase–neutral swap
  and a misset tap (grid incident).
- **Catalogue, 09:30 onwards:** at least one episode of every anomaly class, and one event
  per root cause where the cause can be placed, spaced at least 30 minutes apart so a jump
  lands on one anomaly at a time.

Placement reuses the v5 cause placers (`CauseScheduler._<cause>`), constrained to a time
window by rejection: a placement is kept only if every episode it creates lies in its window.
Causes that need multi-day spans or weather the run doesn't have are skipped and listed in
`demo_meta.json` (builder's call).

### Scored replay — `data/demo/monitor_cache/demo_replay.sqlite3`

`python -m src.monitor.build_demo` computes the v5 features for all 200 meters over the
5 days, scores them with the v5 detector, and writes the replay archive for the replay range
(the same schema as the v5 replay, plus the grid incidents). Meters held out of v5 training
keep their "unseen" flag.

### Grid incidents

They are derived from the SCADA-side tables only (never from labels or the answer key):

| Source | Rule (≥ 2 consecutive minutes) | Incident label |
|---|---|---|
| substation | MV voltage = 0 | `substation_supply_lost` |
| substation | MV voltage off 30 kV by > 2 kV | `mv_supply_out_of_band` |
| feeder head | breaker OPEN (substation alive) | `feeder_breaker_open` |
| feeder head | tap position ≠ 0 | `feeder_tap_off_nominal` |
| feeder head | head voltage off its normal band | `feeder_head_voltage` |
| meters | ≥ 50 % of meters predicted `frequency_deviation` | `grid_frequency_deviation` |

Grid-type meter alerts (power_cut, overvoltage, undervoltage, frequency_deviation, dropout)
that overlap an incident in time and scope are grouped under it. The alert list shows one
card, "`feeder_breaker_open — feeder_06 · 17 meters affected`", which expands to the
grouped meter alerts. Each meter alert keeps its XAI, report and root-cause actions.

### Jump to an anomaly (Episode Replay page)

- The page lists the **whole catalogue** from the first second, grouped by class, with grid
  incidents included: a new endpoint, `/api/replay/catalog`.
- **Jump** seeks the replay to a few minutes before the chosen episode starts. The console
  drops its recent-minute buffer and continues from there. Alerts already seen stay in the
  list, and alerts in the skipped stretch are not added. The anomaly then confirms live
  within seconds and its replay chart loads.
- Jumping to an episode that is already in the past just plays its chart.

### Serving

`python -m src.geo.serve --dataset demo` serves the demo archive with a 60× replay. Reports
and the root-cause investigator read `data/demo/`, with a separate investigation cache.
`--dataset v5` is unchanged.

## As built (calls made while building)

- **Incidents are meter clusters named by SCADA.** Grid-type meter alerts on one feeder (or DCU,
  or the whole grid for frequency) that overlap in time form a cluster; at least 3 meters
  (20 % of all meters for frequency) make an incident. Clusters on 3+ feeders of one substation
  that start together become a substation incident. The name comes from the head/substation
  tables when they show the cause (breaker OPEN, MV 0 kV / out of band, tap off nominal, feeder
  current spike); otherwise a family fallback (`segment_supply_lost`, `feeder_voltage_out_of_band`,
  `dcu_comms_loss`, `grid_frequency_deviation`). When SCADA saw it first, the incident confirms
  one minute after SCADA did.
- **Demo alerting is stricter than v5:** 3 consecutive minutes confirm an alert (v5: 2), and
  runs on one meter less than 10 minutes apart are one alert. Without this, the detector's
  meter_drift ↔ constant_bias flicker made one drifting meter into about 20 alerts.
- **Result:** the live window has exactly 6 anomalies (2 grid incidents). Over the whole replay,
  79 top-level alerts replace 647 meter alerts (583 grouped into 15 incidents).
- **Known leftovers:** 12 unscripted detector alerts after the live window (mostly meter_drift
  on a few meters; real detector false positives). `bad_batch` is skipped (needs a 4-day spread).
  `voltage_interruption` never appears (the v5 generator never produces it either).

## Left to the builder

Exact live-window times and meters, catalogue order, incident thresholds within the table's
intent, UI styling of the incident card, and the jump lead time (3 minutes, about 3 s at 60×).

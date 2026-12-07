# Why v5: EnergyMind v4 vs v5

2026-12-07

## v5 is the version to ship

v5 explains why an anomaly happened, which v4 cannot do, and it keeps detection accuracy close to v4 on a stricter test. v4 still scores higher on some detection measures, listed below.

- **From alarm to cause:** v5 names the true root cause first in 66.5% of 200 test events, against 17.9% by chance.
- **Stricter generalisation test:** v5 holds out whole cable segments (44 meters), so neighbours on one cable cannot leak into training.
- **Class balance holds up:** Tier-2 macro-F1 is 97.8% on both v5 test splits.

## What v5 adds

| Capability | v4 | v5 |
| --- | --- | --- |
| Output for an anomaly | Class and explanation | Class, explanation and likely root cause |
| Hidden causes in the data | None | 28 causes in 6 families |
| Decoy cases that mislead simple rules | None | About 15% of events |
| Grid context | Meters and 12 feeders | 2 substations, 12 feeders, 44 segments, 5 DCUs, assets, maintenance, weather |
| Unseen-meter test | 36 single meters | 44 meters in whole cable segments |
| Cover-tamper flags | Set in only some rows of an episode | Held for the whole episode, as an alarm latch would |

The root-cause step is a rule baseline that works offline, plus an optional LLM. In a 6-event LLM trial, 2 events got a model answer and 4 fell back to the rules (rate limits or timeout).

## Detector results

v5 is ahead on class-balanced scores for known meters and on calibration. Each version is scored on its own dataset, so differences are indicative, not like for like.

| Measure | v4 | v5 | Higher or better |
| --- | --- | --- | --- |
| Tier-2 macro-F1, known meters, later days | 96.7% | 97.8% | v5 |
| Tier-1 macro-F1, known meters, later days | 98.4% | 98.7% | v5 |
| Tier-2 macro-F1, unseen meters | 97.6% | 97.8% | v5 |
| Calibration error, unseen meters (lower is better) | 0.0034 | 0.0015 | v5 |
| Top-cover tamper F1, unseen meters | 84.5% | 97.9% | v5 (data change) |
| Terminal-cover tamper F1, unseen meters | 90.6% | 98.0% | v5 (data change) |

The cover-tamper gain comes from the latched flag in the data, not from a better model.

## Where v4 scores higher

v4 raises fewer false alarms and catches slightly more episodes on unseen meters. An episode counts as caught when 2 of 5 consecutive rows are correct.

| Measure, unseen meters | v4 | v5 |
| --- | --- | --- |
| False alerts per meter per day | 0.33 | 0.54 |
| Normal rows flagged as anomalies | 0.24% | 0.38% |
| Average episode recall across classes | 99.5% | 98.3% |
| Tier-1 macro-F1 | 98.7% | 98.4% |
| Energy–power mismatch, row recall | 99.1% | 87.6% |
| Magnetic tamper F1 | 99.7% | 97.0% |
| Meter drift, row recall | 80.7% | 78.7% |

A harder dataset and hold-out may explain part of this gap, but that has not been tested. Running both models on the same v5 data would settle it. Until then, the false-alarm rate and the mismatch recall are the two items to fix in v5.

---

## What extra information v5 has that v4 does not

v4 only stores flat 1-minute meter telemetry (`33` columns) and a static meter registry (`1` substation, `12` feeders). v5 adds **multi-tier grid topology, 7 contextual tables, causal propagation across neighbors, and a held-out root-cause answer key**:

### 1. Three new topology columns in `telemetry.parquet` (36 columns vs. 33 in v4)
- **`substation_id`**: Ties each meter to one of **2 substations** (v4 had 1 implicit substation).
- **`segment_id`**: Groups meters onto **44 cable segments** so neighbor correlation and whole-segment spatial hold-outs are possible.
- **`dcu_id`**: Links PLC/RF meters to one of **5 Data Concentrator Units** (cellular/GPRS meters have `null`).

### 2. Seven new grid, asset, customer & weather tables (`data/v5/*.parquet`)
| Table | Rows | Columns | What it lets the investigator diagnose |
| --- | ---: | --- | --- |
| `feeder_head.parquet` | 241,920 | `feeder_id`, `ts`, `head_voltage_V`, `total_current_A`, `delivered_kW`, `breaker_state`, `tap_position` | Distinguishes feeder-level breaker trips, overloads, and tap missettings from single-meter issues. |
| `substation.parquet` | 40,320 | `substation_id`, `ts`, `mv_voltage_kV`, `tap_position`, `total_kW` | Separates upstream MV/substation faults from single-feeder or local events. |
| `assets.parquet` | 200 | `meter_id`, `model`, `batch_id`, `firmware`, `install_date`, `location` | Spots manufacturing `bad_batch` defects, `firmware_regression`, and `end_of_life` meters. |
| `customers.parquet` | 200 | `meter_id`, `contract`, `occupant_change_date`, `prior_fraud_cases` | Separates `genuine_magnet_fraud` / repeat fraud history from innocent `bad_calibration_after_swap` or `external_field_false_alarm`. |
| `maintenance_log.parquet` | 540 | `ts`, `asset_kind`, `asset_id`, `action` | Links recent swaps/repairs to faults (`bad_calibration_after_swap`, `tap_misset`), including decoy entries. |
| `dcu_log.parquet` | 190 | `ts`, `dcu_id`, `event`, `value` | Distinguishes shared `dcu_failure` from `gprs_outage` or single-meter `comms_module_fault`. |
| `weather.parquet` | 336 | `hour_ts`, `temp_C`, `rain_mm`, `storm` | Separates `heat_stress` / storm-driven outages from internal hardware or tamper faults. |

### 3. Held-out root-cause answer key (`data/v5/answer_key/root_causes.parquet`)
- **2,159 cause-event records** with `event_id`, `family` (`F1`–`F6`), `cause` (28 root causes), `label`, `representative`, `meters`, `start_ts`, `end_ts`, `is_trap`, `trap_kind`, and `cross_family`.
- Never read by the detector or investigation tools; used strictly to score the root-cause evaluator (`data/v5/root_cause_eval_set.json`).

### 4. Multi-meter causal scope & realistic traps
- In v4, grid events always hit an entire feeder and meter anomalies were always isolated.
- In v5, anomalies propagate at the **physical scope of their root cause** (substation-wide, feeder-wide, cable-segment neighbors, DCU-shared, manufacturing batch/firmware, or single meter), with **~15% decoy traps** and **cross-family overlaps** (e.g., a power cut that also drops meter communications).

# Technician Field Report: Normal solar export (Q2)
**Meter:** `MS212-TN-0092` | **Time:** `2026-11-13T07:31:00+00:00` | **Episode:** `EP-MS212-TN-0092-07510`

> MS212-TN-0092: Normal solar export (Q2) (Normal), uncertain, verify before acting (57 %). Visit: no visit needed.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | None | None | **No visit needed** |

## What happened
A registered PV installation is exporting energy. On this meter, the key readings are within their normal ranges. None, if the customer has a PV contract.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Uncertain, verify before acting (57 %)

The AI model answered Normal solar export (Q2) (57 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: Yes.
5. AI confidence in exact class was 57 %, at or below the limit of 77 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Supply voltage | 223.9 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.22 kW (gap -0.00 kW (-0 %)) | 0.22 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 1.0 A vs. 1.0 A (×1.00) | about equal (×0.8–1.25) | OK |
| Highest current in window | 1.9 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.99 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.42 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Normal solar export (Q2)** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `████░░░░░░░░░░░░░░░░` 19.4 % · Total reactive power = 0.00 kvar
- `██░░░░░░░░░░░░░░░░░░`  8.6 % · Supply voltage = 223.9 V
- `█░░░░░░░░░░░░░░░░░░░`  7.1 % · Metered consumption (import) = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  6.3 % · Apparent power = 0.00 kVA
- `█░░░░░░░░░░░░░░░░░░░`  5.0 % · Neutral current = 0.02 A

**Argues against**
- `████░░░░░░░░░░░░░░░░` 19.9 % · Reactive power Q2 = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  7.5 % · Metered export = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  2.3 % · Neutral / phase current ratio = 0.20 ×
- `█░░░░░░░░░░░░░░░░░░░`  1.9 % · Consumption, 15-min average = 0.22 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.3 % · Time of day (cyclic) = -0.39

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Metered consumption (import) pointed to Normal solar export (Q2).
- Reactive power Q1 (inductive import) pointed to Normal solar export (Q2).
- Reactive power Q2 pointed to Normal consumption.

## What would change the verdict
- If AI confidence in exact class had been above 77 % (it was 57 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▄▃▆▇▆▆▁▆█▆▅▆▁▃▅`
- Voltage V: `▄▃▂▇▇██▅▄▁█▂▇██`
- Persistence σ: `▃▅▁▄▄▅█▃▆▆▂▄▇█▆`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 07:17 | 223.4 | 0.24 | 0.25 | -0.01 | 1.1 | 0.27 | OK | — |
| 07:18 | 223.2 | 0.36 | 0.38 | -0.02 | 1.7 | 0.38 | OK | — |
| 07:19 | 223.1 | 0.18 | 0.17 | 0.01 | 0.8 | 0.17 | OK | — |
| 07:20 | 223.8 | 0.30 | 0.28 | 0.02 | 1.3 | 0.33 | OK | — |
| 07:21 | 223.8 | 0.24 | 0.23 | 0.01 | 1.0 | 0.34 | OK | — |
| 07:22 | 223.9 | 0.24 | 0.23 | 0.01 | 1.1 | 0.39 | OK | — |
| 07:23 | 223.9 | 0.12 | 0.16 | -0.04 | 0.7 | 0.51 | OK | — |
| 07:24 | 223.5 | 0.36 | 0.35 | 0.01 | 1.6 | 0.28 | OK | — |
| 07:25 | 223.4 | 0.42 | 0.39 | 0.03 | 1.8 | 0.43 | OK | — |
| 07:26 | 223.0 | 0.18 | 0.17 | 0.01 | 0.8 | 0.40 | OK | — |
| 07:27 | 223.9 | 0.06 | 0.07 | -0.01 | 0.3 | 0.21 | OK | — |
| 07:28 | 223.1 | 0.24 | 0.23 | 0.01 | 1.0 | 0.32 | OK | — |
| 07:29 | 223.8 | 0.30 | 0.34 | -0.04 | 1.6 | 0.47 | OK | — |
| 07:30 | 223.9 | 0.06 | 0.08 | -0.02 | 0.3 | 0.52 | OK | — |
| 07:31 | 223.9 | 0.00 | 0.00 | -0.00 | 0.0 | 0.42 | OK | — |

## Similar past cases
4 of the 5 most similar past episodes were confirmed as Normal solar export (Q2).
4 × Normal solar export (Q2), 1 × Normal capacitive load (Q4)
- Normal solar export (Q2) · MS212-TN-0155 · 2026-11-16 17:10:00+00:00 · d=0.109
- Normal solar export (Q2) · MS212-TN-0155 · 2026-11-17 17:11:00+00:00 · d=0.187
- Normal solar export (Q2) · MS212-TN-0057 · 2026-11-13 17:28:00+00:00 · d=0.223
- Normal capacitive load (Q4) · MS212-TN-0040 · 2026-11-15 16:30:00+00:00 · d=0.246
- Normal solar export (Q2) · MS212-TN-0155 · 2026-11-19 17:34:00+00:00 · d=0.261

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Confirm the customer has a declared PV contract; if not, treat as possible line/load reversal.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_8` · triggers: low_confidence
- B_ewma baseline: `normal_export_q2` (0.570)
- Engine note: MS212-TN-0092 @ 2026-11-13T07:31:00+00:00: normal_export_q2 (NORMAL) [abstain_keep_baseline, conf=0.57] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (1.0000) > 0.5000`
- `SPLIT: b_label25_conf (0.5699) <= 0.7682`
- `LEAF: predict 'normal_export_q3' with purity=0.42 (n=6311 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0090
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0048
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0223
- Step 4: `b_is_normal` = 1.0 (> 0.5000) → +0.1204
- Step 5: `b_label25_conf` = 0.5699 (<= 0.7682) → +0.0372

**TreeSHAP (log-odds, class `normal_export_q2`), additivity error 1.24e-05**
- `derived_q2_kvar` = 0.0 → -1.2122
- `derived_reactive_kvar` = 0.0 → +1.1869
- `voltage_V` = 223.9 → +0.5273
- `derived_export_kW` = 0.0 → -0.4555
- `derived_load_kW` = 0.0 → +0.4311

**TreeSHAP by domain**
- Power & Load Residuals: +1.8717
- Context & Telemetry: -1.1591
- Voltage & Frequency: +0.7074
- EWMA Drift & Persistence: +0.1990
- Neutral & Current: +0.1840
- Hardware Tamper & Diagnostics: +0.0691

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.7682 (current 0.5699, delta 0.1983).
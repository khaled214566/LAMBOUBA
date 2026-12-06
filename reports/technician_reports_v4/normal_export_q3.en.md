# Technician Field Report: Normal solar export (Q3)
**Meter:** `MS212-TN-0092` | **Time:** `2026-11-13T07:39:00+00:00` | **Episode:** `EP-MS212-TN-0092-07515`

> MS212-TN-0092: Normal solar export (Q3) (Normal), very likely (100 %). Visit: no visit needed.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| None | None | None | **No visit needed** |

## What happened
A registered PV inverter is exporting with capacitive behaviour. On this meter, the key readings are within their normal ranges. None, if the customer has a PV contract.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Very likely (100 %)

The AI model answered Normal solar export (Q3) (100 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: Yes.
5. AI confidence in exact class was 100 %, above the limit of 77 %.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Supply voltage | 223.1 V | 207–253 V (≈230 V for this distance and load) | OK |
| Metered power (15-min avg) | 0.14 kW (gap +0.01 kW (+4 %)) | 0.14 kW, implied by the neutral current | OK |
| Neutral vs. phase current | 0.6 A vs. 0.7 A (×0.96) | about equal (×0.8–1.25) | OK |
| Highest current in window | 1.9 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.99 Hz | 49.5–50.5 Hz | OK |
| Power-gap persistence score | 0.30 σ | below 2.52 σ (alarm line) | OK |
| Meter tamper / event sensors | None found. | none active | OK |
| Meter self-diagnostic | 0 of 15 minutes not OK | all OK | OK |

## Evidence for and against
How the AI model's evidence about **Normal solar export (Q3)** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `████████████░░░░░░░░` 58.4 % · Reactive power Q3 = 0.06 kvar
- `██░░░░░░░░░░░░░░░░░░` 12.0 % · Metered export = 0.18 kW
- `█░░░░░░░░░░░░░░░░░░░`  6.2 % · Metered consumption (import) = 0.00 kW
- `█░░░░░░░░░░░░░░░░░░░`  3.9 % · Reactive power Q2 = 0.00 kvar
- `█░░░░░░░░░░░░░░░░░░░`  1.9 % · Reactive power Q1 (inductive import) = 0.00 kvar

**Argues against**
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Voltage-gap persistence score = 0.45 σ
- `█░░░░░░░░░░░░░░░░░░░`  1.4 % · Total reactive power = 0.06 kvar
- `█░░░░░░░░░░░░░░░░░░░`  0.9 % · Voltage variability, 15 min = 0.45 V
- `█░░░░░░░░░░░░░░░░░░░`  0.6 % · Upward voltage-gap trend = 0.45
- `█░░░░░░░░░░░░░░░░░░░`  0.5 % · Downward neutral-ratio trend = 2.67

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Metered export pointed to Normal solar export (Q3).
- Reactive power Q3 pointed to Normal solar export (Q3).
- Metered consumption (import) pointed to Normal solar export (Q3).

## What would change the verdict
- If AI confidence in exact class had been at or below 77 % (it was 100 %), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▇▅▄▆▁▃▄█▄▆▄▆▄▆▅`
- Voltage V: `▆▃█▄███▅▃▆▄▁█▇▄`
- Persistence σ: `▆▅▁▃▇█▆█▂▄▂▅▁▄▃`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 07:25 | 223.4 | 0.42 | 0.39 | 0.03 | 1.8 | 0.43 | OK | — |
| 07:26 | 223.0 | 0.18 | 0.17 | 0.01 | 0.8 | 0.40 | OK | — |
| 07:27 | 223.9 | 0.06 | 0.07 | -0.01 | 0.3 | 0.21 | OK | — |
| 07:28 | 223.1 | 0.24 | 0.23 | 0.01 | 1.0 | 0.32 | OK | — |
| 07:29 | 223.8 | 0.30 | 0.34 | -0.04 | 1.6 | 0.47 | OK | — |
| 07:30 | 223.9 | 0.06 | 0.08 | -0.02 | 0.3 | 0.52 | OK | — |
| 07:31 | 223.9 | 0.00 | 0.00 | -0.00 | 0.0 | 0.42 | OK | — |
| 07:32 | 223.3 | 0.30 | 0.26 | 0.04 | 1.2 | 0.50 | OK | — |
| 07:33 | 222.8 | 0.00 | 0.01 | -0.01 | 0.0 | 0.24 | OK | — |
| 07:34 | 223.6 | 0.12 | 0.10 | 0.02 | 0.5 | 0.35 | OK | — |
| 07:35 | 223.1 | 0.06 | 0.06 | -0.00 | 0.3 | 0.24 | OK | — |
| 07:36 | 222.5 | 0.12 | 0.10 | 0.02 | 0.5 | 0.39 | OK | — |
| 07:37 | 223.8 | 0.00 | 0.00 | -0.00 | 0.0 | 0.22 | OK | — |
| 07:38 | 223.7 | 0.12 | 0.10 | 0.02 | 0.5 | 0.33 | OK | — |
| 07:39 | 223.1 | 0.18 | 0.17 | 0.01 | 0.8 | 0.30 | OK | — |

## Similar past cases
2 of the 5 most similar past episodes were confirmed as Normal solar export (Q3).
2 × Normal solar export (Q2), 2 × Normal solar export (Q3), 1 × Normal consumption
- Normal solar export (Q2) · MS212-TN-0071 · 2026-11-19 07:41:00+00:00 · d=0.147
- Normal solar export (Q2) · MS212-TN-0162 · 2026-11-22 09:06:00+00:00 · d=0.174
- Normal solar export (Q3) · MS212-TN-0050 · 2026-11-13 17:42:00+00:00 · d=0.274
- Normal solar export (Q3) · MS212-TN-0008 · 2026-11-22 17:30:00+00:00 · d=0.275
- Normal consumption · MS212-TN-0036 · 2026-11-22 17:09:00+00:00 · d=0.284

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera

- [ ] Confirm the declared PV contract; if none, check for line/load reversal.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_9` · triggers: ewma_disagreement
- B_ewma baseline: `normal_export_q3` (0.999)
- Engine note: MS212-TN-0092 @ 2026-11-13T07:39:00+00:00: normal_export_q3 (NORMAL) [abstain_keep_baseline, conf=1.00] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (1.0000) > 0.5000`
- `SPLIT: b_label25_conf (0.9992) > 0.7682`
- `LEAF: predict 'normal' with purity=0.28 (n=33778 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0092
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0046
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0270
- Step 4: `b_is_normal` = 1.0 (> 0.5000) → +0.1258
- Step 5: `b_label25_conf` = 0.9992 (> 0.7682) → -0.0874

**TreeSHAP (log-odds, class `normal_export_q3`), additivity error 1.24e-05**
- `derived_q3_kvar` = 0.06 → +3.4590
- `derived_export_kW` = 0.18 → +0.7130
- `derived_load_kW` = 0.0 → +0.3681
- `derived_q2_kvar` = 0.0 → +0.2324
- `derived_q1_kvar` = 0.0 → +0.1119

**TreeSHAP by domain**
- Context & Telemetry: +3.9390
- Power & Load Residuals: +0.9887
- Neutral & Current: +0.0945
- Voltage & Frequency: +0.0699
- Hardware Tamper & Diagnostics: +0.0646
- EWMA Drift & Persistence: -0.0441

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_label25_conf crossing 0.7682 (current 0.9992, delta 0.2310).
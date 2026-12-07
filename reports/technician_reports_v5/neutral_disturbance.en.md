# Technician Field Report: Neutral disturbance
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-23T05:49:00+00:00` | **Episode:** `EP-MS212-TN-0006-01142`

> MS212-TN-0006: Neutral disturbance (Fraud / tampering), possible, verify on site (60 %). Visit: within 72 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| Medium | Medium | Medium | **Within 72 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
The neutral path is being interfered with, often a partial neutral diversion. On this meter, metered power (15-min avg): 0.59 kW (expected 0.43 kW, implied by the neutral current); neutral vs. phase current: 2.0 A vs. 2.8 A (×0.73) (expected about equal (×0.8–1.25)). Under-billing and possible floating-neutral overvoltage at the customer.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Possible, verify on site (60 %)

The AI model answered Neutral disturbance (60 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 223.7 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: No.
5. AI said metering error: No.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.59 kW (gap +0.16 kW (+38 %)) | 0.43 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 2.0 A vs. 2.8 A (×0.73) | about equal (×0.8–1.25) | **Abnormal** |
| Power-gap persistence score | 3.54 σ | below 2.52 σ (alarm line) | **Abnormal** |
| Meter tamper / event sensors | Neutral disturbance sensor | none active | **Abnormal** |
| Meter self-diagnostic | 6 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 223.7 V | 207–253 V (≈229 V for this distance and load) | OK |
| Highest current in window | 3.7 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.99 Hz | 49.5–50.5 Hz | OK |

## Evidence for and against
How the AI model's evidence about **Neutral disturbance** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `█████░░░░░░░░░░░░░░░` 26.4 % · Neutral current = 1.19 A
- `██░░░░░░░░░░░░░░░░░░` 12.3 % · Power gap: metered vs. neutral-implied = 0.22 kW
- `█░░░░░░░░░░░░░░░░░░░`  7.1 % · Upward power-gap trend = 3.54
- `█░░░░░░░░░░░░░░░░░░░`  6.9 % · Time of day (cyclic) = 1.00
- `█░░░░░░░░░░░░░░░░░░░`  6.1 % · Meter self-diagnostic = WARNING

**Argues against**
- `███░░░░░░░░░░░░░░░░░` 13.6 % · Neutral disturbance sensor = No
- `█░░░░░░░░░░░░░░░░░░░`  1.7 % · Consumption variability, 15 min = 0.11 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.5 % · Neutral-ratio persistence score = 3.55 σ
- `█░░░░░░░░░░░░░░░░░░░`  1.4 % · Neutral / phase current ratio = 0.54 ×
- `█░░░░░░░░░░░░░░░░░░░`  1.2 % · Voltage, 15-min average = 223.5 V

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Power gap: metered vs. neutral-implied pointed to Neutral disturbance.
- Neutral current pointed to Neutral disturbance.
- Neutral-ratio persistence score pointed to Neutral disturbance.

## What would change the verdict
- Without the signal 'AI said cover tamper', the verdict would not be Neutral disturbance.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▁▁▁▁▂▁▁▁▁█▃▇▆▄▃`
- Voltage V: `▅▅▆█▂▅▅▆▅▁▆▅█▆▆`
- Persistence σ: `▁▁▁▂▁▂▁▂▁▃▅▆▇██`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 05:35 | 223.3 | 0.60 | 0.60 | -0.00 | 2.8 | 0.22 | ERROR | — |
| 05:36 | 223.5 | 0.72 | 0.74 | -0.02 | 3.4 | 0.30 | OK | — |
| 05:37 | 223.6 | 0.60 | 0.61 | -0.01 | 2.8 | 0.28 | OK | — |
| 05:38 | 224.2 | 0.48 | 0.50 | -0.02 | 2.4 | 0.47 | OK | — |
| 05:39 | 222.4 | 0.60 | 0.56 | 0.04 | 2.6 | 0.42 | OK | — |
| 05:40 | 223.5 | 0.48 | 0.47 | 0.01 | 2.2 | 0.44 | ERROR | — |
| 05:41 | 223.5 | 0.48 | 0.48 | 0.00 | 2.2 | 0.31 | OK | — |
| 05:42 | 223.6 | 0.72 | 0.76 | -0.04 | 3.7 | 0.45 | OK | — |
| 05:43 | 223.4 | 0.72 | 0.71 | 0.01 | 3.4 | 0.20 | OK | — |
| 05:44 | 222.1 | 0.78 | 0.07 | 0.71 | 0.3 | 1.28 | OK | neutral_disturbance |
| 05:45 | 223.8 | 0.48 | 0.26 | 0.22 | 1.2 | 2.09 | OK | neutral_disturbance |
| 05:46 | 223.5 | 0.72 | 0.12 | 0.60 | 0.5 | 2.67 ⚠ | WARNING | neutral_disturbance |
| 05:47 | 224.3 | 0.54 | 0.06 | 0.48 | 0.3 | 3.07 ⚠ | WARNING | neutral_disturbance |
| 05:48 | 223.8 | 0.48 | 0.25 | 0.23 | 1.2 | 3.35 ⚠ | WARNING | neutral_disturbance |
| 05:49 | 223.7 | 0.48 | 0.26 | 0.22 | 1.2 | 3.54 ⚠ | WARNING | — |

## Similar past cases
5 of the 5 most similar past episodes were confirmed as Neutral disturbance.
5 × Neutral disturbance
- Neutral disturbance · MS212-TN-0016 · 2026-11-15 07:47:00+00:00 · d=0.846
- Neutral disturbance · MS212-TN-0162 · 2026-11-18 10:05:00+00:00 · d=1.104
- Neutral disturbance · MS212-TN-0046 · 2026-11-20 14:48:00+00:00 · d=1.234
- Neutral disturbance · MS212-TN-0061 · 2026-11-22 17:30:00+00:00 · d=1.271
- Neutral disturbance · MS212-TN-0081 · 2026-11-19 03:54:00+00:00 · d=1.328

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Clamp neutral and phase and compare. (expected: Neutral ≈ phase)
- [ ] Check neutral connections at the meter and the service drop for corrosion or looseness.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `neutral_disturbance` (0.605)
- Engine note: MS212-TN-0006 @ 2026-11-23T05:49:00+00:00: neutral_disturbance (FALSIFICATION_ATTACK) [abstain_keep_baseline, conf=0.60] — SPLIT: voltage_V_now (223.7000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (223.7000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `LEAF: predict 'neutral_current_imbalance' with purity=0.26 (n=669 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 223.7 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0124
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0074
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0521
- Step 5: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0954

**TreeSHAP (log-odds, class `neutral_disturbance`), additivity error 1.24e-05**
- `neutral_current_A` = 1.19 → +2.3675
- `neutral_disturbance` = 0.0 → -1.2161
- `residual_power_kW` = 0.2217 → +1.1074
- `residual_power_kW_ewma_pos` = 3.5422 → +0.6407
- `sin_time` = 0.9988 → +0.6211

**TreeSHAP by domain**
- Neutral & Current: +2.1220
- Power & Load Residuals: +1.7366
- EWMA Drift & Persistence: +0.7271
- Context & Telemetry: +0.7220
- Hardware Tamper & Diagnostics: -0.5366
- Voltage & Frequency: -0.1250

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_is_cover_tamper crossing 0.5000 (current 0.0000, delta 0.5000).
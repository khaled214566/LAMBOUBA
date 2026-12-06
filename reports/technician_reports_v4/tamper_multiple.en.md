# Technician Field Report: Combined tampering
**Meter:** `MS212-TN-0083` | **Time:** `2026-11-26T14:54:00+00:00` | **Episode:** `EP-MS212-TN-0083-06232`

> MS212-TN-0083: Combined tampering (Fraud / tampering), possible, verify on site (64 %). Visit: within 24 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| High | High | Medium | **Within 24 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
Several techniques at once, typically a magnet plus a neutral bypass. On this meter, metered power (15-min avg): 0.14 kW (expected 0.01 kW, implied by the neutral current); neutral vs. phase current: 0.1 A vs. 0.8 A (×0.10) (expected about equal (×0.8–1.25)). Organised theft with a shock hazard.

## Why the system thinks so
**Decided by:** AI model (XGBoost) + Verification tree · **Confidence:** Possible, verify on site (64 %)

The AI model answered Combined tampering (64 %) and the verification tree confirmed it.

The verification tree checked 5 readings, in this order:
1. AI said cover tamper: No.
2. Line/load reversal (15 min): No.
3. AI said metering error: No.
4. AI said normal: No.
5. Downward power-gap trend was 0.00, at or below the limit of 0.33.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 0.14 kW (gap +0.13 kW (+259 %)) | 0.01 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 0.1 A vs. 0.8 A (×0.10) | about equal (×0.8–1.25) | **Abnormal** |
| Power-gap persistence score | 3.48 σ | below 2.52 σ (alarm line) | **Abnormal** |
| Meter tamper / event sensors | Magnetic-field sensor, Terminal cover opened, Neutral disturbance sensor | none active | **Abnormal** |
| Meter self-diagnostic | 15 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 222.1 V | 207–253 V (≈230 V for this distance and load) | OK |
| Highest current in window | 1.1 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 49.99 Hz | 49.5–50.5 Hz | OK |

## Evidence for and against
How the AI model's evidence about **Combined tampering** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `████████░░░░░░░░░░░░` 38.3 % · Neutral current = 0.11 A
- `██░░░░░░░░░░░░░░░░░░` 10.0 % · Meter self-diagnostic = WARNING
- `█░░░░░░░░░░░░░░░░░░░`  7.0 % · Neutral disturbance sensor = Yes
- `█░░░░░░░░░░░░░░░░░░░`  5.0 % · Consumption, 15-min average = 0.14 kW
- `█░░░░░░░░░░░░░░░░░░░`  3.6 % · Supply interruptions counter = 4

**Argues against**
- `██░░░░░░░░░░░░░░░░░░`  7.8 % · Power factor = 0.95
- `█░░░░░░░░░░░░░░░░░░░`  6.7 % · Terminal cover opened = No
- `█░░░░░░░░░░░░░░░░░░░`  3.4 % · Magnetic-field sensor = No
- `█░░░░░░░░░░░░░░░░░░░`  1.9 % · Voltage-gap persistence score = 0.28 σ
- `█░░░░░░░░░░░░░░░░░░░`  0.8 % · Upward voltage-gap trend = 0.28

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Neutral current pointed to Combined tampering.
- Neutral-ratio persistence score pointed to Combined tampering.
- Meter self-diagnostic pointed to Combined tampering.

## What would change the verdict
- If Downward power-gap trend had been above 0.33 (it was 0.00), the verdict would change.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `███▄▄▇▄▄█▅▇▄▄▁▇`
- Voltage V: `▃▃▁▅▄▅▃▄▃▅█▄▅▅▄`
- Persistence σ: `██████▇▇▇███▇▁▃`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 14:40 | 221.8 | 0.18 | 0.01 | 0.17 | 0.0 | 3.99 ⚠ | ALARM | magnetic_field_detected, neutral_disturbance |
| 14:41 | 222.0 | 0.18 | 0.01 | 0.17 | 0.1 | 4.00 ⚠ | WARNING | magnetic_field_detected |
| 14:42 | 221.4 | 0.18 | 0.01 | 0.17 | 0.0 | 4.00 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 14:43 | 222.4 | 0.12 | 0.02 | 0.10 | 0.1 | 4.00 ⚠ | ALARM | magnetic_field_detected, neutral_disturbance |
| 14:44 | 222.1 | 0.12 | 0.01 | 0.11 | 0.1 | 4.00 ⚠ | WARNING | magnetic_field_detected, neutral_disturbance |
| 14:45 | 222.4 | 0.18 | 0.02 | 0.16 | 0.1 | 4.00 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened |
| 14:46 | 222.0 | 0.12 | 0.02 | 0.10 | 0.1 | 3.92 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 14:47 | 222.1 | 0.12 | 0.02 | 0.10 | 0.1 | 3.89 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened |
| 14:48 | 221.9 | 0.18 | 0.01 | 0.17 | 0.0 | 3.92 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 14:49 | 222.3 | 0.12 | 0.00 | 0.12 | 0.0 | 3.95 ⚠ | WARNING | magnetic_field_detected, terminal_cover_opened |
| 14:50 | 223.2 | 0.18 | 0.02 | 0.16 | 0.1 | 3.96 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 14:51 | 222.1 | 0.12 | 0.02 | 0.10 | 0.1 | 3.97 ⚠ | WARNING | — |
| 14:52 | 222.5 | 0.12 | 0.02 | 0.10 | 0.1 | 3.91 ⚠ | ALARM | magnetic_field_detected, terminal_cover_opened, neutral_disturbance |
| 14:53 | 222.3 | 0.06 | 0.01 | 0.05 | 0.1 | 3.26 ⚠ | WARNING | terminal_cover_opened |
| 14:54 | 222.1 | 0.18 | 0.02 | 0.16 | 0.1 | 3.48 ⚠ | WARNING | neutral_disturbance |

## Similar past cases
2 of the 5 most similar past episodes were confirmed as Combined tampering.
2 × Combined tampering, 2 × Normal consumption, 1 × Normal solar export (Q2)
- Combined tampering · MS212-TN-0155 · 2026-11-20 08:35:00+00:00 · d=1.794
- Combined tampering · MS212-TN-0057 · 2026-11-18 09:13:00+00:00 · d=3.061
- Normal consumption · MS212-TN-0017 · 2026-11-15 05:37:00+00:00 · d=3.208
- Normal consumption · MS212-TN-0067 · 2026-11-13 08:49:00+00:00 · d=3.288
- Normal solar export (Q2) · MS212-TN-0169 · 2026-11-16 17:29:00+00:00 · d=3.321

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Shock hazard. Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Visit with two agents; secure the site and photograph before touching.
- [ ] Check for magnets, broken terminal seal and neutral-to-earth links.
- [ ] Clamp phase and neutral and compare with the meter display.
- [ ] Replace the meter and open a fraud file.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `confirm` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `tamper_multiple` (0.637)
- Engine note: MS212-TN-0083 @ 2026-11-26T14:54:00+00:00: tamper_multiple (FALSIFICATION_ATTACK) [confirm, conf=0.64] — SPLIT: b_is_cover_tamper (0.0000) <= 0.5000

**Rule trace**
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: ewma_pwr_neg (0.0000) <= 0.3344`
- `LEAF: predict 'tamper_multiple' with purity=0.27 (n=448 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0103
- Step 2: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0076
- Step 3: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.0290
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0969
- Step 5: `ewma_pwr_neg` = 0.0 (<= 0.3344) → +0.0618

**TreeSHAP (log-odds, class `tamper_multiple`), additivity error 1.24e-05**
- `neutral_current_A` = 0.11 → +4.0788
- `auto_diagnostic` = WARNING → +1.0589
- `derived_power_factor` = 0.9487 → -0.8333
- `neutral_disturbance` = 1.0 → +0.7425
- `terminal_cover_opened` = 0.0 → -0.7131

**TreeSHAP by domain**
- Neutral & Current: +4.5643
- Hardware Tamper & Diagnostics: +0.7697
- Context & Telemetry: +0.3171
- EWMA Drift & Persistence: -0.2977
- Voltage & Frequency: +0.2740
- Power & Load Residuals: +0.0616

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0343): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: ewma_pwr_neg crossing 0.3344 (current 0.0000, delta 0.3344).
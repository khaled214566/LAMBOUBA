# Technician Field Report: Phase/neutral swap or neutral bypass
**Meter:** `MS212-TN-0006` | **Time:** `2026-11-19T01:37:00+00:00` | **Episode:** `EP-MS212-TN-0006-00737`

> MS212-TN-0006: Phase/neutral swap or neutral bypass (Fraud / tampering), likely (81 %). Visit: within 24 hours.

## Priority
| Safety risk | Revenue impact | Customer impact | Visit |
|---|---|---|---|
| High | High | Medium | **Within 24 hours** |
- Unbilled energy cannot be measured from this meter alone, because its sensors are being fooled. Compare with the customer's billing history.

## What happened
Phase and neutral were swapped or the neutral was diverted to earth, so the return current bypasses the meter. On this meter, metered power (15-min avg): 1.33 kW (expected 0.70 kW, implied by the neutral current); neutral vs. phase current: 3.5 A vs. 6.5 A (×0.53) (expected about equal (×0.8–1.25)). Energy theft and an electric-shock hazard: exposed parts may be live.

## Why the system thinks so
**Decided by:** AI model (XGBoost) · **Confidence:** Likely (81 %)

The AI model answered Phase/neutral swap or neutral bypass (81 %). The verification tree leaned elsewhere but was not sure enough to change it.

The verification tree checked 5 readings, in this order:
1. Supply voltage now was 212.8 V, at or below the limit of 248.4 V.
2. AI said cover tamper: No.
3. Line/load reversal (15 min): No.
4. AI said normal: No.
5. AI said metering error: No.

## Key readings: measured vs. expected
| Reading | Measured | Expected / limit | Status |
|---|---|---|---|
| Metered power (15-min avg) | 1.33 kW (gap +0.62 kW (+88 %)) | 0.70 kW, implied by the neutral current | **Abnormal** |
| Neutral vs. phase current | 3.5 A vs. 6.5 A (×0.53) | about equal (×0.8–1.25) | **Abnormal** |
| Power-gap persistence score | 3.67 σ | below 2.52 σ (alarm line) | **Abnormal** |
| Meter tamper / event sensors | Phase/neutral swap sensor | none active | **Abnormal** |
| Meter self-diagnostic | 3 of 15 minutes not OK | all OK | **Abnormal** |
| Supply voltage | 212.8 V | 207–253 V (≈229 V for this distance and load) | OK |
| Highest current in window | 8.8 A | ≤ 60 A (MS212 5(60) A) | OK |
| Grid frequency | 50.00 Hz | 49.5–50.5 Hz | OK |

## Evidence for and against
How the AI model's evidence about **Phase/neutral swap or neutral bypass** breaks down (exact TreeSHAP shares of the total).

**Supports the verdict**
- `█████░░░░░░░░░░░░░░░` 26.0 % · Neutral current = 0.11 A
- `████░░░░░░░░░░░░░░░░` 17.6 % · Power gap: metered vs. neutral-implied = 1.78 kW
- `█░░░░░░░░░░░░░░░░░░░`  5.8 % · Downward neutral-ratio trend = 3.67
- `█░░░░░░░░░░░░░░░░░░░`  4.9 % · Neutral-ratio persistence score = 3.67 σ
- `█░░░░░░░░░░░░░░░░░░░`  3.0 % · Neutral disturbance sensor = No

**Argues against**
- `██░░░░░░░░░░░░░░░░░░` 10.5 % · Phase/neutral swap sensor = No
- `█░░░░░░░░░░░░░░░░░░░`  7.0 % · Neutral/phase ratio, 15-min average = 0.54 ×
- `█░░░░░░░░░░░░░░░░░░░`  2.0 % · Time of day (cyclic) = 0.91
- `█░░░░░░░░░░░░░░░░░░░`  1.6 % · Metered consumption (import) = 1.80 kW
- `█░░░░░░░░░░░░░░░░░░░`  1.3 % · Supply interruptions counter = 3

## Why not something else
The closest alternative was Normal consumption. The readings that separated the two most:
- Power gap: metered vs. neutral-implied pointed to Phase/neutral swap or neutral bypass.
- Neutral current pointed to Phase/neutral swap or neutral bypass.
- Neutral-ratio persistence score pointed to Phase/neutral swap or neutral bypass.

## What would change the verdict
- Without the signal 'AI said cover tamper', the verdict would not be Phase/neutral swap or neutral bypass.

## Data checks
- ✓ All readings are physically plausible.

## Last 15 minutes
- Power gap kW: `▁▁▁▁▁▁▁▁▆▆▆▆▅▆█`
- Voltage V: `▅▃▂▃▃▇▅▅▁▆▆▅██▂`
- Persistence σ: `▁▁▁▁▁▂▁▂▃▅▆▇▇██`

| Time | Voltage V | Metered kW | Neutral-implied kW | Power gap kW | Neutral A | Persistence σ | Diagnostic | Sensors |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 01:23 | 213.6 | 1.14 | 1.11 | 0.03 | 5.5 | 0.29 | OK | — |
| 01:24 | 213.1 | 1.26 | 1.24 | 0.03 | 6.2 | 0.48 | OK | — |
| 01:25 | 212.9 | 1.26 | 1.29 | -0.03 | 6.4 | 0.35 | OK | — |
| 01:26 | 213.1 | 1.44 | 1.44 | -0.00 | 7.1 | 0.26 | OK | — |
| 01:27 | 213.1 | 1.26 | 1.22 | 0.04 | 6.0 | 0.45 | OK | — |
| 01:28 | 214.3 | 1.14 | 1.19 | -0.05 | 5.8 | 0.58 | OK | — |
| 01:29 | 213.7 | 1.56 | 1.55 | 0.01 | 7.6 | 0.35 | OK | — |
| 01:30 | 213.8 | 1.38 | 1.42 | -0.04 | 6.9 | 0.68 | OK | — |
| 01:31 | 212.5 | 1.26 | 0.02 | 1.24 | 0.1 | 1.20 | OK | phase_neutral_swap |
| 01:32 | 214.1 | 1.20 | 0.01 | 1.19 | 0.1 | 2.04 | OK | phase_neutral_swap |
| 01:33 | 214.1 | 1.38 | 0.03 | 1.35 | 0.1 | 2.63 ⚠ | OK | phase_neutral_swap |
| 01:34 | 213.8 | 1.38 | 0.02 | 1.36 | 0.1 | 3.04 ⚠ | OK | phase_neutral_swap |
| 01:35 | 214.5 | 1.08 | 0.01 | 1.07 | 0.0 | 3.33 ⚠ | WARNING | phase_neutral_swap |
| 01:36 | 214.6 | 1.38 | 0.01 | 1.37 | 0.0 | 3.53 ⚠ | WARNING | phase_neutral_swap |
| 01:37 | 212.8 | 1.80 | 0.02 | 1.78 | 0.1 | 3.67 ⚠ | WARNING | — |

## Similar past cases
5 of the 5 most similar past episodes were confirmed as Phase/neutral swap or neutral bypass.
5 × Phase/neutral swap or neutral bypass
- Phase/neutral swap or neutral bypass · MS212-TN-0020 · 2026-11-15 12:07:00+00:00 · d=1.944
- Phase/neutral swap or neutral bypass · MS212-TN-0024 · 2026-11-20 20:24:00+00:00 · d=2.126
- Phase/neutral swap or neutral bypass · MS212-TN-0030 · 2026-11-13 14:27:00+00:00 · d=2.664
- Phase/neutral swap or neutral bypass · MS212-TN-0042 · 2026-11-19 10:38:00+00:00 · d=2.973
- Phase/neutral swap or neutral bypass · MS212-TN-0056 · 2026-11-20 11:01:00+00:00 · d=2.984

## Field checklist
**Bring:** Clamp meter, multimeter / voltage tester, MS212 optical probe + HHU, seal kit, camera
**⚠ Safety:** Shock hazard: metal parts may be live. Verify absence of voltage on enclosures first. Live LV work: insulated gloves and tools, voltage tester checked before and after use, never open the main seal without a witness.

- [ ] Test phase and neutral polarity against the feeder reference before touching anything.
- [ ] Clamp phase and neutral separately. (expected: Neutral ≈ phase current)
- [ ] Look for a link from neutral to earth or to a water pipe.

---
## Engineering appendix (audit trail)
- Engine: `option_2_decision_tree` · mode `abstain_keep_baseline` · rule `leaf_5` · triggers: low_confidence
- B_ewma baseline: `tamper_phase_neutral_swap` (0.815)
- Engine note: MS212-TN-0006 @ 2026-11-19T01:37:00+00:00: tamper_phase_neutral_swap (FALSIFICATION_ATTACK) [abstain_keep_baseline, conf=0.81] — SPLIT: voltage_V_now (212.8000) <= 248.4500

**Rule trace**
- `SPLIT: voltage_V_now (212.8000) <= 248.4500`
- `SPLIT: b_is_cover_tamper (0.0000) <= 0.5000`
- `SPLIT: flag_io_swap_any_15m (0.0000) <= 0.5000`
- `SPLIT: b_is_normal (0.0000) <= 0.5000`
- `SPLIT: b_is_drift_bias (0.0000) <= 0.5000`
- `LEAF: predict 'neutral_current_imbalance' with purity=0.26 (n=669 training episodes).`

**Decision-tree path (exact probability shifts)**
- Step 1: `voltage_V_now` = 212.8 (<= 248.4500) → +0.0048
- Step 2: `b_is_cover_tamper` = 0.0 (<= 0.5000) → +0.0124
- Step 3: `flag_io_swap_any_15m` = 0.0 (<= 0.5000) → +0.0088
- Step 4: `b_is_normal` = 0.0 (<= 0.5000) → +0.0550
- Step 5: `b_is_drift_bias` = 0.0 (<= 0.5000) → +0.1119

**TreeSHAP (log-odds, class `tamper_phase_neutral_swap`), additivity error 1.24e-05**
- `neutral_current_A` = 0.11 → +2.7688
- `residual_power_kW` = 1.7776 → +1.8728
- `phase_neutral_swap` = 0.0 → -1.1215
- `neutral_imbalance_roll_mean_15m` = 0.5398 → -0.7444
- `neutral_imbalance_ratio_ewma_neg` = 3.6706 → +0.6145

**TreeSHAP by domain**
- Neutral & Current: +2.2478
- Power & Load Residuals: +2.2233
- EWMA Drift & Persistence: +1.5926
- Hardware Tamper & Diagnostics: -0.6232
- Context & Telemetry: -0.1518
- Voltage & Frequency: +0.0209

**Threshold provenance**
- `tree_max_depth` = 5.0 (hybrid_spec_and_val): `max_depth=5, min_samples_leaf=20`. Caps rule depth to <=5 splits so every classification is human-readable in seconds.
- `min_override_purity` = 0.75 (val_calibrated, val FAR=0.0297): `min leaf purity on val s.t. NORMAL override FAR <= 0.005`. Requires sufficient leaf class purity before overriding B_ewma.

**Counterfactual (raw):** Tightest split boundary: b_is_cover_tamper crossing 0.5000 (current 0.0000, delta 0.5000).
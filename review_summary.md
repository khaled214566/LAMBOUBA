# Design Review Summary: `docs/designs/hybrid_xgboost_cusum.md`

*(Explainability, audit logging, and escalation thresholds are intentionally deferred until after XGBoost + CUSUM are trained and tested.)*

---

## Remaining Blockers

1. **`peer_voltage_dev` breaks on `test_spatial` and single-meter inference**
   - Grouping by `(feeder_id, phase, event_timestamp)` leaves only 1–2 meters per group in `test_spatial` (10 meters across 9 groups). With 1 meter, `voltage_V - median(voltage_V)` is always `0.0`, disabling that channel.
   - **Fix:** Drop `peer_voltage_dev` (keep `residual_voltage_V`, which already models per-meter cable drop) or compute peer reference from the 40 training meters.

2. **CUSUM latching & split-boundary state reset**
   - Resetting only on `mains_power_cut == 1` means a 5-hour drift takes ~15 hours of `NORMAL` operation to decay back to `0`, causing long false-positive tails.
   - Resetting `S = 0` at Day 6 (`val`) and Day 7 (`test_temporal`) drops cross-day drift state and makes `train` (5 days) reach 5x higher CUSUM values than 1-day splits.
   - **Fix:** Cap or decay CUSUM (`S_max` or leaky decay `< 1`), and carry per-meter CUSUM state across `train -> val -> test_temporal` for the 40 seen meters.

3. **`Open Questions` still inside an `Approved` doc**
   - `Open Questions` (lines 39–43) contradicts decisions already written in `Technical Plan`.
   - **Fix:** Remove `Open Questions` once all decisions are locked.

---

## Remaining Majors

4. **`NaN` poisoning in non-voltage CUSUM channels**
   - Freezing only when `voltage_V` is `NaN` lets a `NaN` in `residual_power_kW` or `neutral_imbalance_ratio` poison `S_t` permanently.
   - **Fix:** Freeze each channel independently whenever its own value is `NaN`.

5. **Global baseline $(\mu_c, \sigma_c)$ vs. per-meter / household offsets**
   - One global baseline across all meters can cause healthy meters with small static offsets (e.g., `high_usage_home` or solar PV) to accumulate CUSUM unboundedly.
   - **Fix:** Verify `NORMAL` false-alarm rate on `val`; if needed, fit $(\mu_c, \sigma_c)$ per `household_type` or use leaky CUSUM.

6. **Class count mismatch (`25` vs. `26`)**
   - `TIER1_TARGET_MAP` in `src/data/config.py` has 26 keys (includes unused `voltage_interruption`), while `labels.csv` has 25 classes.
   - **Fix:** Read active classes dynamically from `train.parquet` (`num_class` = actual classes present in `train`).

7. **Early stopping & probability calibration under imbalance**
   - `val` (Day 6) is missing `overvoltage` and `power_cut` (23/25 classes), and `balanced` sample weights (~445x on `overvoltage`) inflate rare-class probabilities when summed to `label_tier1`.
   - **Fix:** Pass `num_class=25` explicitly; narrow the Tier-1/Tier-2 consistency claim to probabilities (or define `argmax` tie handling); tune weight dampening $\alpha$ on `val`.

8. **CUSUM feature bloat & coupled `(k, h)` tuning**
   - `{c}_cusum_max` is redundant with `pos`/`neg`, and feeding thresholded `cusum_any_alert` / `run_length` into XGBoost couples `h` tuning to retraining.
   - **Fix:** Feed only continuous `{c}_cusum_pos` and `{c}_cusum_neg` into XGBoost; keep `(k, h)` tuning only for the standalone alert.

9. **`xgboost` not installed vs. `lightgbm 4.7.0` already installed**
   - `xgboost` requires `pip install xgboost`, whereas `lightgbm 4.7.0` is already installed.
   - **Fix:** Confirm whether to install `xgboost` or switch to `lightgbm`.

10. **Naming, notation, and ownership cleanup**
    - Standardize CUSUM column names across the doc; commit to `1.4826 * MAD` (or `std`); make the detector own `CausalCUSUM` cleanly; fix UTF-8 mojibake (`â€”`, `Â±`).

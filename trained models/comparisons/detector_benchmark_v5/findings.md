## Findings

### Executive summary

- **No challenger beats the deployed XGBoost by a meaningful margin, but three tie or edge ahead by about 0.5 F1 point.**
  - **Primary split (test_spatial, held-out cable segments):** GRU 0.9774, XGBoost on the benchmark subsample 0.9772, TCN 0.9765, deployed 0.9714.
  - **Significance:** the gains are +0.5 to +0.6 points, with 95% meter-bootstrap CIs on the paired delta that exclude 0. For example, GRU is +0.61 [+0.40, +0.81].
- **The deployed model's main weakness is false alarms, not missed anomalies.**
  - It flags 1.16% of normal rows on test_spatial, which is 2.5 false alerts per meter-day.
  - The best challengers run at 0.3–0.5% (0.5–1.0 alerts per meter-day) with the same or better episode recall.
- **The deployed artifact is out of date with the current data, and that explains most of the gap.**
  - `xgboost_same_budget` uses the deployed hyperparameters on a 23% subsample of today's training data and still beats it.
  - The v5 data was regenerated on 2026-12-07 at 18:19 (`data/v5/v5_meta.json`), after the model was trained.
  - The model's own `eval_report.json` reports 0.9784 / FAR 0.38%. Today's splits give 0.9714 / FAR 1.16%. Both runs use the detector's own `predict()`, so the change is in the data, not in the benchmark code.
  - **Retraining the deployed recipe on the current data is the cheapest win** and should come before any model-family change.
- **Sequence models are the only family that clearly helps on the hardest classes.** TCN and GRU read 32 minutes of raw channels, with no rolling or EWMA features, and get the best F1 on:
  - meter_drift: 84–86, vs 74 deployed
  - constant_bias: 91, vs 88
  - neutral_disturbance
- **Labels matter.** Without labels, the autoencoder reaches AUROC 0.98 and catches 93% of anomaly episodes at the deployed false-alarm rate. That is good enough for a cold-start fallback but well below any supervised model. Isolation forest is weaker (77% episode recall).

### What each comparison tells you

| Question | Comparison | Answer |
|---|---|---|
| Is the training budget the issue? | deployed vs `xgboost_same_budget` | The subsample model is *better* (+0.58 spatial, +0.86 temporal), so data volume is not the bottleneck. The deployed model's stale training data and its row weighting are. |
| Does the boosting library matter? | XGBoost vs LightGBM / CatBoost / sklearn HistGB | Slightly. With matched budgets XGBoost leads: LightGBM is −0.7 and CatBoost −0.3 vs deployed (both significant). CatBoost took 67 min to train, 30× slower than XGBoost. sklearn HistGB is +0.25 (significant) once its learning rate is lowered to 0.05. At 0.1 it diverged in the first run (0.73, ECE 0.27), a known risk of 25-class softmax boosting without shrinkage. |
| Does boosting beat bagging? | XGBoost vs random forest | Barely. The random forest is +0.36 over deployed (CI excludes 0) and within 0.2 of `xgboost_same_budget`, with the lowest FAR of the tabular models (0.47%). It is a robust, tuning-free second opinion. |
| Do the 50 hand-built features carry the signal? | MLP / logistic regression vs trees | Mostly yes. A linear model on the same features reaches 0.935. The loss is concentrated in meter_drift and constant_bias, which need thresholds a linear model cannot learn. |
| Can raw time windows replace the feature engineering? | TCN / GRU vs tabular | Yes, and slightly better. On raw channels alone they match or exceed every tabular model, with the best drift and bias F1 and the lowest false-alarm rates. MiniRocket (random convolutions + linear head) trails at 0.945, so the gain comes from learned temporal filters, not from windowing alone. |
| How far do simple rules get? | physics_rules, decision tree | 0.90 and 0.92. Rules catch every hard-threshold event (V, breaker, flags) but fail on drift and bias (F1 41 and 27): those classes are statistical, not threshold, problems. |
| Can we detect without labels? | autoencoder, isolation forest | Autoencoder: AUROC 0.980, 93% episode recall at matched FAR, 97.5% row recall on FALSIFICATION_ATTACK, weaker on DATA_QUALITY (60%). It is a useful drift monitor for meters or classes with no labels yet. |

### Temporal split (generalisation to later days)

The ranking holds. `xgboost_same_budget` leads (0.9768), then GRU (0.9743), random forest and TCN (0.9711), then deployed (0.9682). Models that lean on raw thresholds lose more over time: rules −3.6 points and logistic regression −4.3 between the spatial and temporal splits. XGBoost, random forest, GRU and TCN each lose under 0.6. LightGBM (−0.9) and extra trees (−1.3) lose more.

### Latency

Every tree and neural model scores a row in under 35 µs on CPU, so latency does not decide anything. The exceptions are KNN at 119 µs (brute force), sklearn HistGB at 121 µs (6,700 trees) and MiniRocket at 62 µs (our NumPy implementation). HistGB's test_spatial timing (9 ms per row) was taken while another job shared the CPU, so its test_temporal figure is the representative one.

### Caveats

- **One seed, one training subsample.** Bootstrap CIs cover the variance from test meters, not from training randomness. A gap under about 0.3 points should be treated as a tie.
- **Unequal training budgets.**
  - The challengers trained on 520k rows: a class-stratified cap of 25k per class, reweighted to the full-data class mix.
  - The deployed model trained on all 2.25M rows of the *previous* data release.
  - `xgboost_same_budget` is the like-for-like XGBoost.
- **Sequence models see 32 minutes of history.** Drift episodes can last hours, so a longer window or a stateful GRU may do better still.
- **MiniRocket is our own NumPy implementation** (168 kernels, {-1, 2} weights), not the reference `sktime` version. Treat its score as a lower bound.
- **Light tuning only.** Every challenger got sensible defaults plus early stopping, and none was tuned on test.
- **Python 3.9 environment.** The deployed LabelEncoder was pickled with sklearn 1.7.2 and loaded in 1.6.1, which raised only a version warning. The class order was checked against `xgb_model.json`.

### Recommendations

1. **Retrain the deployed XGBoost + EWMA detector on the current v5 data now.** The same recipe on a quarter of the data already gains +0.6 F1 and cuts false alarms by 57%.
2. **Add a TCN as a second-stage specialist for drift and bias.** It is the best model on exactly the classes the deployed system misses. It runs in about 30 µs per row and keeps the causal, per-meter contract.
3. **Keep the random forest as a shadow model.** It is nearly as accurate, has the lowest tabular FAR and needs almost no tuning. Disagreement between it and XGBoost is a cheap uncertainty signal for the escalator.
4. **Use the autoencoder as a label-free canary** for new meter fleets or anomaly types not in the 25-class taxonomy.
5. **Do not adopt LightGBM, CatBoost, sklearn HistGB, MiniRocket, KNN or a single decision tree.** None is better than XGBoost here, and CatBoost and KNN are much slower.

# Trained models and model comparisons

Copies gathered in one place. The originals stay where the code expects them.

## comparisons/
| Folder | What it compares |
|---|---|
| `detector_benchmark_v5/` | 16 challengers against the deployed XGBoost + EWMA detector on v5 data. Start with `BENCHMARK.md`. From branch `feat/benchmark-models`. |
| `detector_experiments/` | Earlier detector runs: XGBoost with CUSUM, EWMA and Kalman-EWMA, and episode-level results per data release (v3, v4, v5). |
| `escalation_options/` | The four white-box escalation options. |
| `root_cause/` | Root-cause investigator against the rule baseline. |

The benchmark code is not included here; it is on `feat/benchmark-models`.

## models/ (trained, never deployed)
| Folder | Contents |
|---|---|
| `xgboost_cusum/` | XGBoost + CUSUM experiment. It predates the current code, which can no longer load it as a detector. |
| `xgboost_kalman_ewma/` | XGBoost + Kalman-EWMA experiment. |
| `escalation_options/` | Options 1 (physics rules), 3 (risk scorecard) and 4 (case matcher). Option 2, the decision tree, was deployed and is not here. |

The benchmark's challenger models are not included: the benchmark run saved scores, not model weights.
The `.joblib` files are Python pickles; load them only from this repository.

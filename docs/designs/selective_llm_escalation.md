# Selective LLM Escalation Layer for Hybrid XGBoost + CUSUM

*   **Author:** khaled214566
*   **Status:** Proposed
*   **Date:** 2026-12-04

--------------------------------------------------------------------------------

## Overview

This design adds a selective **LLM Escalation Layer** on top of the existing `HybridXGBoostDetector` ([`src/models/xgboost_hybrid.py`](../../src/models/xgboost_hybrid.py)) and `CausalCUSUM` ([`src/models/cusum.py`](../../src/models/cusum.py)) pipeline. Rather than sending all 1-minute smart-meter rows to a language model, the layer inspects fast-path outputs (`pred_label_tier1`, `pred_label_25`, `tier1_confidence`, `label_25_confidence`, and `cusum_any_alert`) plus diagnostic flags and escalates only uncertain, disagreeing, or failure-prone episodes.

When an episode is escalated, the layer computes native XGBoost TreeSHAP attributions (`pred_contribs=True`) for the anchor row, builds a 15-minute causal context window (recent telemetry, physics residuals, CUSUM trajectories, and event/diagnostic codes), retrieves domain context through a decoupled `KnowledgeRetriever` protocol with a deterministic local fallback (optionally wrapping `Agentic Rag` behind a timeout-guarded adapter), and queries a provider-agnostic `LLMClient` (targeting Groq via `GROQ_API_KEY`, with a deterministic mock for tests). Validated, confidence-gated LLM responses return a revised classification (`pred_label_tier1`, `pred_label_25`), structured `top_shap_features`, and a plain-language, evidence-backed explanation (`anomaly_reason`) whenever an anomaly is present, so operators see both quantitative feature attributions and temporal reasoning instead of a black-box label. If the LLM call fails or falls below the confidence threshold, the pipeline falls back to the original XGBoost prediction while preserving the TreeSHAP attributions.

## The Problem

Benchmark evaluation of `HybridXGBoostDetector` ([`models/hybrid_xgb_cusum/eval_report.json`](../../models/hybrid_xgb_cusum/eval_report.json) and [`reports/evaluation_charts/per_class_metrics.csv`](../../reports/evaluation_charts/per_class_metrics.csv)) shows strong overall Tier-1 accuracy (96.28%–97.56%), but five gaps remain that single-row tree inference and raw thresholded CUSUM do not resolve alone:

1.  **Missed Slow Drift (`meter_drift`):** Recall is 15.84% on `val`, 29.11% on `test_temporal`, and 24.05% on `test_spatial`. Most `meter_drift` rows are misclassified as `NORMAL` even when `CausalCUSUM` accumulates a drift signal (`standalone_cusum` drift/bias recall is 41.54%–47.64%, with an 8.97%–13.25% `NORMAL` false-alarm rate).
2.  **Unseen-Meter False Positives (`tamper_io_swap`):** On `test_spatial` (10 held-out meters), `tamper_io_swap` precision drops from 99.60% (`test_temporal`) to 31.17%, generating high false-positive volume on unseen meters.
3.  **Borderline Cover Tamper (`tamper_top_cover`):** Recall is 68.95% on `test_spatial` and 78.32% on `test_temporal`, often missed or confused when confidence is low or when event/diagnostic codes need temporal context.
4.  **Fragile Prototype RAG Dependency:** `Agentic Rag\Agentic Rag\` is an unhardened prototype with its own `.venv` and `AR.ipynb`. Calling it directly from `src/models/` would couple core inference stability to unstable external code.
5.  **Opaque Black-Box Outputs:** `HybridXGBoostDetector` returns class labels and probabilities without a human-readable explanation of which telemetry channel, CUSUM trend, or diagnostic flag caused the decision, slowing down operator verification and auditability.

## Goals

*   **Targeted Episode Escalation:** Escalate only rows/episodes matching multi-signal trigger rules (low `tier1_confidence` or `label_25_confidence`, CUSUM-vs-XGBoost disagreement where `cusum_any_alert == 1` and `pred_label_tier1 == "NORMAL"`, targeted failure-prone classes such as `meter_drift`, `tamper_io_swap`, `tamper_top_cover`, or diagnostic-flag disagreement), grouped per `meter_id` into 5-minute cooldown episodes with state invalidation on new events.
*   **15-Minute Causal Context Window:** Assemble strictly causal (`t - 14 .. t`) meter history, 3-channel CUSUM trajectories, event/diagnostic codes, and top-k XGBoost probabilities without leaking future rows.
*   **Zero Hard Dependency on `Agentic Rag`:** Define a `KnowledgeRetriever` protocol in `src/` with a built-in deterministic local fallback (MS212 parameters, diagnostic-code mappings, and fault signatures) and an optional timeout-guarded `AgenticRagAdapter`.
*   **Safe Conditional Override & Hybrid Explainability (TreeSHAP + LLM):** Compute exact native XGBoost TreeSHAP attributions (`pred_contribs=True`) on escalated episodes, validate LLM JSON outputs against the 25-class taxonomy (`TIER1_TARGET_MAP`), apply classification overrides only when `llm_confidence >= min_override_conf`, and output both `top_shap_features` and a grounded `anomaly_reason` (citing TreeSHAP drivers, telemetry, CUSUM trajectory, and event/diagnostic codes) whenever an anomaly is present. Fall back to the original `HybridXGBoostDetector` prediction on any API error, timeout, rate limit, or schema failure.
*   **Provider-Agnostic Client & Offline Verification:** Support Groq (`GROQ_API_KEY`) through an `LLMClient` protocol alongside a deterministic mock client so `pytest` tests and evaluation harnesses run reliably without network access.

## Non-Goals

*   **No Retraining or Modification of `HybridXGBoostDetector` / `CausalCUSUM`:** Fast-path model architecture, features, and Parquet splits remain unchanged.
*   **No Refactoring of `Agentic Rag` Internals:** We will not rewrite `AR.ipynb` or `Agentic Rag\Agentic Rag\`; we only wrap it behind a fault-isolated adapter.
*   **No Production Streaming Broker or UI:** Kafka consumers, FastAPI endpoints, and operator dashboards are out of scope for this step.
*   **No Row-by-Row Unbounded LLM Calls:** Calling an LLM for every 1-minute row across 57k–100k row splits is explicitly out of scope.

## Open Questions

*   What exact `min_override_conf` threshold (default `0.75`) maximizes `meter_drift` recall and `tamper_io_swap` precision on `val` without introducing false positives? (To be tuned on `val` during verification.)

## Critical User Journeys (CUJs)

### CUJ 1: Escalating Missed `meter_drift` via CUSUM Disagreement

*   **Given**: A trained `HybridXGBoostDetector` predicts `NORMAL` (`pred_label_tier1 == "NORMAL"`), while `CausalCUSUM` reports `cusum_any_alert == 1` over a rising 15-minute `residual_power_kW_cusum_pos` trajectory on `meter_id = MS212-TN-0008`.
*   **When**: The escalation router evaluates the row, groups it into a new 5-minute episode for `MS212-TN-0008`, fetches local MS212 drift signatures via `KnowledgeRetriever`, and sends the 15-minute causal window + TreeSHAP attributions to the `LLMClient`.
*   **Then**: If the LLM returns valid JSON predicting `meter_drift` with `llm_confidence >= min_override_conf`, the pipeline overrides `pred_label_25` to `meter_drift` and `pred_label_tier1` to `DATA_QUALITY_ISSUE`, attaches a grounded `anomaly_reason` explaining the rising power residual and CUSUM drift, and caches the episode decision for the 5-minute cooldown window unless a new event invalidates it.

### CUJ 2: Filtering Unseen-Meter `tamper_io_swap` False Positives

*   **Given**: `HybridXGBoostDetector` predicts `tamper_io_swap` on a held-out meter in `test_spatial`, where `test_spatial` precision is historically low (31.17%).
*   **When**: The escalation router triggers on `pred_label_25 == "tamper_io_swap"`, builds the 15-minute causal window including `auto_diagnostic`, `breaker_state`, neutral/phase current history, and TreeSHAP attributions, and queries the `LLMClient`.
*   **Then**: If the 15-minute trajectory and diagnostic codes show normal load behavior rather than persistent I/O swap signatures and `llm_confidence >= min_override_conf`, the LLM overrides the false positive back to `normal` / `NORMAL` and records a short clearance note explaining why the alert was dismissed.

### CUJ 3: Fail-Safe Degradation When `Agentic Rag` or Groq Fails

*   **Given**: An episode triggers escalation, but `AgenticRagAdapter` raises an exception/timeout or the Groq API returns a 429 rate-limit error or malformed JSON.
*   **When**: The escalation layer executes retrieval and inference.
*   **Then**: `KnowledgeRetriever` silently falls back to the local deterministic MS212 knowledge store, and on LLM failure the layer preserves the original `HybridXGBoostDetector` prediction (`pred_label_tier1`, `pred_label_25`) with `escalation_status = "fallback_error"` while still retaining `top_shap_features`.

## Technical Plan (Architecture)

### 1. End-to-End Escalation Pipeline

The escalation layer wraps `HybridXGBoostDetector` without modifying its training, `CausalCUSUM` state, or fast-path `predict()` contract.

```text
+-----------------------------------------------------------------------------+
| 1. Fast-Path Scoring (HybridXGBoostDetector)                                |
|    Outputs: pred_label_tier1, pred_label_25, tier1_confidence,              |
|             label_25_confidence, cusum_any_alert, probs_25, df_cusum        |
+-----------------------------------------------------------------------------+
                                      |
                                      v
+-----------------------------------------------------------------------------+
| 2. Escalation Router & Per-Meter Episode Grouper                            |
|    Triggers: low confidence | CUSUM-vs-XGB disagreement |                   |
|              targeted classes (meter_drift, tamper_io_swap,                 |
|              tamper_top_cover) | diagnostic-flag disagreement               |
|    Groups contiguous/cooldown rows per meter_id; invalidates on new events  |
+-----------------------------------------------------------------------------+
            | (not triggered)                           | (new episode anchor t)
            |                                           v
            |                         +---------------------------------------+
            |                         | 3. Evidence & Attribution Builder       |
            |                         |    - 15-min causal window [t-14 .. t] |
            |                         |    - CUSUM trajectories (6 channels)  |
            |                         |    - Native TreeSHAP (pred_contribs)  |
            |                         +---------------------------------------+
            |                                           |
            |                                           v
            |                         +---------------------------------------+
            |                         | 4. KnowledgeRetriever (Fault-Isolated)|
            |                         |    - Optional AgenticRagAdapter       |
            |                         |      (timeout + try/except)           |
            |                         |    - Default LocalMS212Retriever      |
            |                         +---------------------------------------+
            |                                           |
            |                                           v
            |                         +---------------------------------------+
            |                         | 5. LLMClient (Groq API / Mock)        |
            |                         |    Returns JSON: label_25,            |
            |                         |    llm_confidence, anomaly_reason     |
            |                         +---------------------------------------+
            |                                           |
            +-------------------------+-----------------+
                                      |
                                      v
+-----------------------------------------------------------------------------+
| 6. Schema Validator, Confidence Gate & Fail-Safe Merger                     |
|    - Verify label_25 in TIER1_TARGET_MAP; derive pred_label_tier1           |
|    - Override only if llm_confidence >= min_override_conf                   |
|    - Fallback to original XGBoost label on error/timeout/low confidence     |
|    - Emit orig_*, escalation_status, top_shap_features, anomaly_reason      |
+-----------------------------------------------------------------------------+
```

### 2. Multi-Signal Trigger Policy & Episode Grouping

1.  **Trigger Signals:** A row at `(meter_id, event_timestamp)` is flagged for escalation if any of the following hold:
    *   **Low Confidence:** `tier1_confidence < tau_tier1` or `label_25_confidence < tau_25` (tuned on `val` against a configurable max escalation rate).
    *   **CUSUM-vs-XGBoost Disagreement:** `cusum_any_alert == 1` while `pred_label_tier1 == "NORMAL"` (catches missed slow drifts).
    *   **Failure-Prone Predictions:** `pred_label_25` is in `{"meter_drift", "tamper_io_swap", "tamper_top_cover"}`.
    *   **Diagnostic Disagreement:** `auto_diagnostic` or tamper/cover event flags indicate an anomaly while `pred_label_tier1 == "NORMAL"`.
2.  **Per-Meter Episode Grouping:** Data is processed in `(meter_id, event_timestamp)` order. When a meter triggers, an episode opens with an anchor timestamp `t_anchor` and a configurable cooldown (`cooldown_minutes`, default `5`). Subsequent triggered rows on the same `meter_id` within `cooldown_minutes` reuse the episode's verdict unless an **invalidation event** occurs:
    *   `auto_diagnostic` or `breaker_state` changes from the anchor row.
    *   `cusum_any_alert` flips from `0` to `1`.
    *   `pred_label_25` shifts to a different targeted fault class.

### 3. Causal Context Window & Native TreeSHAP Attributions

For each episode anchor row `t` on `meter_id`:
*   **15-Minute Causal Window:** Slice rows `[t - 14, t]` for that `meter_id` only (strictly `event_timestamp <= t`, zero future leakage). Include compact per-minute values for `voltage_V`, `current_A`, `active_power_kW`, `power_factor`, `residual_voltage_V`, `residual_power_kW`, `neutral_imbalance_ratio`, the 6 CUSUM accumulators (`{c}_cusum_pos`, `{c}_cusum_neg`), `breaker_state`, `auto_diagnostic`, and tamper/power-cut flags.
*   **Native XGBoost TreeSHAP:** Call `booster.predict(dmatrix_anchor, pred_contribs=True)` on the single anchor row (shape `(1, n_classes, n_features + 1)`). Extract the top-5 features by absolute SHAP contribution for the XGBoost predicted class (`orig_pred_label_25`), formatted as `(feature_name, feature_value, shap_value)` so both the LLM and downstream audit logs see what drove the tree.

### 4. Fault-Isolated Knowledge Retrieval (`KnowledgeRetriever`)

To use `Agentic Rag` without depending on its stability:
*   **`KnowledgeRetriever` Protocol:** `retrieve(triggers: list[str], pred_label_25: str, diagnostic_codes: list[str]) -> list[KnowledgeSnippet]`.
*   **`LocalMS212Retriever` (Default & Fallback):** Deterministic, zero-dependency retriever backed by structured Python dictionaries derived from [`ms212_parameters.md`](../../ms212_parameters.md) and [`DATA_FOUNDATION_SPECIFICATION.md`](../../DATA_FOUNDATION_SPECIFICATION.md) (covering `meter_drift` vs. `constant_bias`, `tamper_io_swap`, `tamper_top_cover`, and STEG MS212 diagnostic codes).
*   **`AgenticRagAdapter` (Optional):** Wraps `Agentic Rag\Agentic Rag\` calls in a `concurrent.futures` timeout (`timeout_s = 2.0`) and `try/except`. On any import error, runtime exception, timeout, or empty result, it logs a warning and returns `LocalMS212Retriever` output.

### 5. `LLMClient` Protocol, Groq Adapter & Output Schema

*   **`LLMClient` Protocol:** `classify_episode(request: EscalationRequest) -> EscalationDecision`.
*   **`GroqLLMClient`:** Uses `GROQ_API_KEY` from the environment, sends a compact system + user prompt with `response_format={"type": "json_object"}`, enforces request timeouts, and handles 429/5xx responses with bounded exponential backoff.
*   **`MockLLMClient`:** Deterministic in-memory client for `pytest` CI and offline pipeline verification.
*   **Structured Response Contract:**
    *   `label_25`: Must be a valid key in `TIER1_TARGET_MAP` ([`src/data/config.py`](../../src/data/config.py)). `pred_label_tier1` is derived deterministically via `TIER1_TARGET_MAP[label_25]`.
    *   `llm_confidence`: Float in `[0.0, 1.0]`. Override applies only if `llm_confidence >= min_override_conf`.
    *   `anomaly_reason`: Concise plain-language explanation citing specific telemetry values, CUSUM trajectory, TreeSHAP drivers, or diagnostic codes (required when `pred_label_tier1 != "NORMAL"`, or a brief dismissal note when overriding an alert to `NORMAL`).

## Alternatives Considered

### Alternative A: Advisory-Only Escalation (No Classification Override)

*   **Pros**: Zero risk of LLM regressions on automated classification metrics; simpler validation logic.
*   **Cons**: Leaves `meter_drift` recall (15.84%–29.11%) and unseen-meter `tamper_io_swap` precision (31.17%) uncorrected in pipeline predictions.
*   **Reason for Rejection**: Rejected by author: the escalation layer must actively revise uncertain and failure-prone predictions (`pred_label_tier1`, `pred_label_25`) while also explaining the anomaly.

### Alternative B: Per-Row Escalation Without Episode Grouping

*   **Pros**: Avoids episode state tracking and responds independently to every 1-minute row.
*   **Cons**: Generates thousands of redundant LLM calls across consecutive minutes of the same fault or drift episode, risking Groq rate-limit exhaustion and minute-to-minute label flicker.
*   **Reason for Rejection**: Rejected by author: per-meter 5-minute episode grouping with event-based invalidation bounds API volume and stabilizes labels.

### Alternative C: Direct Coupling to `Agentic Rag` (No Local Fallback)

*   **Pros**: Avoids building a local deterministic MS212 retriever.
*   **Cons**: Couples `src/models/` to an unhardened prototype (`Agentic Rag\Agentic Rag\`) with its own `.venv` and `AR.ipynb`, risking import failures, dependency conflicts, and unstable retrieval.
*   **Reason for Rejection**: Rejected by author: a `KnowledgeRetriever` protocol with a built-in deterministic local fallback and optional timeout-guarded `AgenticRagAdapter` eliminates hard dependencies on `Agentic Rag`.

### Alternative D: LIME / External `shap` Library or LLM-Only Explanations

*   **Pros**: LLM-only requires no attribution computation; LIME is model-agnostic.
*   **Cons**: LLM-only gives no quantitative proof of what features drove XGBoost; LIME is orders of magnitude slower, non-deterministic, and can sample physically invalid meter states (e.g., `mains_power_cut == 1` with `voltage_V == 230`).
*   **Reason for Rejection**: Rejected by author: native XGBoost TreeSHAP (`pred_contribs=True`) provides exact, sub-millisecond attributions on escalated anchor rows with zero extra dependencies.

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Security & Secrets:** `GROQ_API_KEY` must be read strictly from environment variables (never hardcoded or logged). Telemetry payloads sent to Groq contain synthetic/anonymized meter IDs and electrical readings only.
*   **Performance & Rate Limits:** Fast-path `HybridXGBoostDetector.predict()` remains unchanged (`< 50ms` per batch). Escalation runs only on triggered 5-minute episode anchors, uses single-row `pred_contribs=True` TreeSHAP, enforces a `2.0s` timeout on `AgenticRagAdapter`, and applies bounded exponential backoff + max-episode budget caps for Groq API calls.
*   **Rollout & Fallback:** Escalation is opt-in via a wrapper/flag around `HybridXGBoostDetector`. Any LLM timeout, rate limit, or schema error falls back deterministically to the original XGBoost prediction.

--------------------------------------------------------------------------------

### Additional Resources

*   [`docs/designs/hybrid_xgboost_cusum.md`](./hybrid_xgboost_cusum.md): Approved baseline design for `HybridXGBoostDetector` and `CausalCUSUM`.
*   [`models/hybrid_xgb_cusum/eval_report.json`](../../models/hybrid_xgb_cusum/eval_report.json) & [`reports/evaluation_charts/per_class_metrics.csv`](../../reports/evaluation_charts/per_class_metrics.csv): Baseline per-class recall/precision metrics motivating targeted escalation.
*   [`ms212_parameters.md`](../../ms212_parameters.md) & [`DATA_FOUNDATION_SPECIFICATION.md`](../../DATA_FOUNDATION_SPECIFICATION.md): Domain specifications used to build `LocalMS212Retriever`.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

### Target Files to Create/Modify

#### 1. `src/models/escalation_config.py` (Create)

*   **Type / Scope**: Python configuration and schema module.
*   **Proposed Changes**: Define `EscalationConfig` (`tau_tier1`, `tau_25`, `cooldown_minutes=5`, `window_minutes=15`, `min_override_conf=0.75`, `targeted_classes={"meter_drift", "tamper_io_swap", "tamper_top_cover"}`, `max_episodes_per_run`, `rag_timeout_s=2.0`, `llm_timeout_s=15.0`), `KnowledgeSnippet`, `EscalationRequest`, and `EscalationDecision` dataclasses/validators. Include strict validation that `label_25` exists in `TIER1_TARGET_MAP` ([`src/data/config.py`](../../src/data/config.py)), derive `label_tier1` deterministically, and require non-empty `anomaly_reason` when `label_tier1 != "NORMAL"`.
*   **Rationale**: Centralizes thresholds, payload contracts, and taxonomy validation so the router, retriever, and LLM client share one typed boundary.

#### 2. `src/models/knowledge_retriever.py` (Create)

*   **Type / Scope**: Fault-isolated RAG retrieval module.
*   **Proposed Changes**: Define the `KnowledgeRetriever` protocol (`retrieve(triggers, pred_label_25, diagnostic_codes) -> list[KnowledgeSnippet]`), `LocalMS212Retriever` (deterministic lookup table of MS212 parameters, diagnostic codes, and drift/tamper signatures), and `AgenticRagAdapter` (executes `Agentic Rag\Agentic Rag\` retrieval inside a `concurrent.futures` timeout and `try/except`, falling back silently to `LocalMS212Retriever` on any import error, exception, timeout, or empty result).
*   **Rationale**: Allows using `Agentic Rag` when available while guaranteeing zero hard dependency or crash risk in `src/models/`.

#### 3. `src/models/llm_client.py` (Create)

*   **Type / Scope**: Provider-agnostic LLM client module.
*   **Proposed Changes**: Define the `LLMClient` protocol (`classify_episode(request: EscalationRequest) -> EscalationDecision`), `GroqLLMClient` (reads `GROQ_API_KEY` from environment, sends compact prompt with `response_format={"type": "json_object"}`, enforces `llm_timeout_s`, and applies bounded exponential backoff on HTTP 429/5xx), and `MockLLMClient` (deterministic fixture/rule-based responses for `pytest` CI and offline dry runs).
*   **Rationale**: Decouples escalation logic from Groq SDK/HTTP details and enables deterministic, zero-network unit testing.

#### 4. `src/models/escalation.py` (Create)

*   **Type / Scope**: Core escalation router and `EscalatedDetector` wrapper.
*   **Proposed Changes**: Implement `EscalatedDetector(base_detector: HybridXGBoostDetector, config: EscalationConfig, retriever: KnowledgeRetriever, llm_client: LLMClient)` with `predict_with_escalation(df: pd.DataFrame) -> pd.DataFrame`:
    1. Call `base_detector.predict_proba(df)` and `base_detector.predict(df)` to obtain fast-path predictions, confidences, and `df_cusum` trajectories.
    2. Sort per `(meter_id, event_timestamp)`, evaluate multi-signal triggers, and group contiguous/cooldown (`cooldown_minutes=5`) triggers into episodes per `meter_id`, invalidating cached episode verdicts on `auto_diagnostic`, `breaker_state`, `cusum_any_alert` (`0 -> 1`), or targeted class transitions.
    3. For each episode anchor `t`, extract the strictly causal `[t - 14, t]` window and compute single-row native XGBoost TreeSHAP (`booster.predict(dmatrix, pred_contribs=True)`) to extract top-5 feature attributions (`top_shap_features`).
    4. Retrieve knowledge snippets, call `llm_client.classify_episode()`, validate `label_25` and `llm_confidence >= min_override_conf`, and merge results with fail-safe fallback to original XGBoost labels.
    5. Return enriched DataFrame adding `escalated`, `episode_id`, `escalation_triggers`, `escalation_status`, `llm_confidence`, `anomaly_reason`, `top_shap_features`, `orig_pred_label_tier1`, and `orig_pred_label_25`.
*   **Rationale**: Implements selective episode escalation, TreeSHAP + LLM explainability, and fail-safe overrides without modifying `HybridXGBoostDetector` or `CausalCUSUM`.

#### 5. `src/models/evaluate.py` (Modify)

*   **Type / Scope**: Evaluation metrics module.
*   **Proposed Changes**: Add `evaluate_escalation_impact(df_eval, preds_df, split_name)` (or optional escalation stats block in `evaluate_split()`) reporting escalation rate, episode count, override rate, fallback rate, and before/after `meter_drift` recall and `tamper_io_swap` precision.
*   **Rationale**: Quantifies whether LLM overrides improve target failure-prone classes without inflating `NORMAL` false-alarm rate.

#### 6. `src/models/__init__.py` (Modify)

*   **Type / Scope**: Package exports.
*   **Proposed Changes**: Export `EscalatedDetector`, `EscalationConfig`, `LocalMS212Retriever`, `AgenticRagAdapter`, `GroqLLMClient`, and `MockLLMClient`.
*   **Rationale**: Exposes the new escalation API cleanly alongside `HybridXGBoostDetector` and `CausalCUSUM`.

#### 7. `tests/models/test_escalation.py` (Create)

*   **Type / Scope**: Unit and integration test suite.
*   **Proposed Changes**: Test (a) each multi-signal trigger condition, (b) 5-minute per-meter episode grouping and invalidation on diagnostic/breaker/CUSUM state changes, (c) strict 15-minute causal windowing with zero future row leakage, (d) native TreeSHAP (`pred_contribs=True`) extraction on anchor rows, (e) `AgenticRagAdapter` timeout and exception fallback to `LocalMS212Retriever`, (f) `GroqLLMClient` / `MockLLMClient` malformed JSON, invalid class, timeout, and low-confidence fallback behavior, and (g) end-to-end `EscalatedDetector` execution on synthetic multi-meter telemetry.
*   **Rationale**: Verifies correctness, causality, and fail-safe guarantees in CI without requiring a live `GROQ_API_KEY` or `Agentic Rag` runtime.

### Verification Plan

*   **Unit & Integration Tests:** Run `python -m pytest tests/models/test_escalation.py tests/models/test_hybrid_pipeline.py -v` and confirm all tests pass using `MockLLMClient`.
*   **Offline Threshold Tuning (`val`):** Run an evaluation script on a stratified subset of `data/realistic/processed/val.parquet` using `GroqLLMClient` (with `max_episodes_per_run` cap) to tune `tau_tier1`, `tau_25`, and `min_override_conf` and verify `meter_drift` recall and `tamper_io_swap` precision deltas.
*   **Existing Suite Regression Check:** Run `python -m pytest` across `tests/` to ensure zero regressions in data or baseline model tests.

--------------------------------------------------------------------------------

<!-- Provenance: Indicates initial structural drafting via EGM. -->

*Drafted with EGM*

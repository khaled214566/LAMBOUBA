# Graph Report - TSYP 2  (2026-12-05)

## Corpus Check
- 94 files · ~69,995 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 13 file(s) not represented in the graph (top: .csv 9, (none) 2, .ini 1)

## Summary
- 1438 nodes · 2453 edges · 98 communities (87 shown, 11 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 238 edges (avg confidence: 0.87)
- Token cost: 821,108 input · 0 output

## Community Hubs (Navigation)
- Training Scripts & Libraries
- Synthetic Dataset Generator
- Sample Technician Report
- Device Status Schema
- Communications Schema
- Meter Registry Schema
- SQLite Database Layer
- Domain Data Architecture
- Labels Schema
- White-Box Escalators
- Pydantic Data Contracts
- Escalation Benchmark & Reports
- Escalation Core & Triggers
- Schema Loader Helpers
- SchemaLoader Class
- EscalationService
- Schema Validation Tests
- Schema Validator
- Dataset Splitter
- Kalman EWMA Detector
- Dataset Reconstructor
- Domain Loader Methods
- Spatio-Temporal Partitioner
- Causal CUSUM
- Entity Model & Tables
- STEG Smart Grid Context
- TreeSHAP Explainability
- XGBoost+CUSUM Design
- Challenge Explainability Criteria
- NeighborhoodDataLoader
- Physics Residuals & Features
- Data Contracts & Versioning
- Selective LLM Escalation Design
- Challenge Anomaly Detection Goal
- Causal EWMA Monitor
- White-Box Escalation Design
- Sagemcom MS212 Meter
- Data Integrity Validator
- Challenge Deliverables
- Label Taxonomy & Dataset Guide
- Challenge Dataset Plan
- Data Foundation Spec
- Raw Telemetry Ingestion
- Relationship Joins
- HybridXGBoostDetector
- Train/Test Partitioning
- AI Trust Layer Scope
- Challenge Scoring Rubric
- Noosphere Shared Learning
- Electrical Measurements Schema
- Energy Registers Schema
- Meter Events Schema
- Human-AI Escalation Governance
- Frequency Field Contract
- Neutral Current Field Contract
- Voltage Field Contract
- Relationships YAML
- Foreign Key Rules
- Domain Registry
- Meter Registry Loading
- Loader Tests
- Spatial vs Temporal Chart
- Event Timestamp Field A
- Record ID Field A
- Active Export Register
- Active Import Register
- Event Timestamp Field B
- Meter ID Field A
- Reactive Q1 Register
- Reactive Q2 Register
- Reactive Q3 Register
- Reactive Q4 Register
- Event Timestamp Field C
- Mains Power Cut Flag
- Challenge Bonus Points
- Per-Class F1 Chart
- Meter ID Field B
- Record ID Field B
- Tariff Register Field
- IO Swap Flag
- Magnetic Tamper Flag
- Meter ID Field C
- Neutral Disturbance Flag
- Phase-Neutral Swap Flag
- PF Variation Flag
- Record ID Field C
- Terminal Cover Flag
- Top Cover Flag
- Voltage Interruptions Counter
- Voltage Restorations Counter
- Meter Registry Key Spec
- Observation Domains Key Spec
- Per-Class Recall Chart
- Feature Engineer
- Semver Policy

## God Nodes (most connected - your core abstractions)
1. `HybridXGBoostDetector` - 49 edges
2. `NeighborhoodDataLoader` - 42 edges
3. `run_benchmark()` - 26 edges
4. `generate_v3_dataset()` - 24 edges
5. `CausalEWMAMonitor` - 24 edges
6. `EscalationService` - 21 edges
7. `EnergyMind Realistic Neighborhood Data Architecture` - 21 edges
8. `EnergyMindDatabase` - 20 edges
9. `run_all_experiments()` - 19 edges
10. `ThresholdProvenance` - 19 edges

## Surprising Connections (you probably didn't know these)
- `EnergyMindDatabase` --references--> `v_tamper_incidents view`  [INFERRED]
  src/data/database.py → RELATIONAL_DATABASE_IMPLEMENTATION.md
- `Rule-Based In-Memory Split Slicing` --implements--> `NeighborhoodDataLoader`  [INFERRED]
  docs/dataset_partitioning.md → src/data/loader.py
- `8-Point Data Integrity Validation` --implements--> `DataIntegrityValidator`  [INFERRED]
  docs/data_architecture.md → src/data/validator.py
- `CausalEWMAMonitor` --conceptually_related_to--> `meter_drift (worst class, 53.4%)`  [AMBIGUOUS]
  src/models/ewma_monitor.py → reports/evaluation_charts/all_25_scenarios_recall.png
- `Per-Scenario Accuracy Comparison: test_spatial (25/25) vs test_temporal (23/25)` --references--> `HybridXGBoostDetector`  [AMBIGUOUS]
  reports/evaluation_charts/test_spatial_vs_temporal.png → src/models/xgboost_hybrid.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Seven MS212 domain observation tables keyed by meter_registry** — relational_database_implementation_meter_registry, relational_database_implementation_energy_registers, relational_database_implementation_electrical_measurements, relational_database_implementation_meter_events, relational_database_implementation_device_status, relational_database_implementation_communications, relational_database_implementation_labels [EXTRACTED 1.00]
- **AC physics coupling residuals for falsification detection** — data_foundation_specification_ohms_law_residual_r_p, data_foundation_specification_voltage_drop_residual_r_v, data_foundation_specification_energy_step_residual_r_e, data_foundation_specification_physical_engineering_constraints [EXTRACTED 1.00]
- **STEG Smart Grid project partners and meter-data pipeline** — ms212_steg_energymind_research_sagemcom_ms212, ms212_steg_energymind_research_siemens_advanta, ms212_steg_energymind_research_siemens_gridscalex_mdms, ms212_steg_energymind_research_efluid, ms212_steg_energymind_research_sia_partners, ms212_steg_energymind_research_steg_ami_infrastructure [EXTRACTED 1.00]
- **Seven Modular Data Domains** — docs_data_architecture_meter_registry, docs_data_architecture_energy_registers, docs_data_architecture_electrical_measurements, docs_data_architecture_meter_events, docs_data_architecture_device_status, docs_data_architecture_communications, docs_data_architecture_labels [EXTRACTED 1.00]
- **Spatio-Temporal Hybrid Splits** — docs_dataset_partitioning_train_split, docs_dataset_partitioning_val_split, docs_dataset_partitioning_test_temporal_split, docs_dataset_partitioning_test_spatial_split, docs_dataset_partitioning_held_out_meters [EXTRACTED 1.00]
- **Four White-Box Escalation Architectures** — docs_designs_whitebox_escalation_benchmark_physicsewmaruleengine, docs_designs_whitebox_escalation_benchmark_shallowdecisiontreeescalator, docs_designs_whitebox_escalation_benchmark_calibratedscorecardescalator, docs_designs_whitebox_escalation_benchmark_prototypecasematcherescalator [EXTRACTED 1.00]
- **Four white-box escalation architectures over B_ewma** — reports_sample_technician_report_option_1_physics_rules, reports_whitebox_escalation_comparison_option_2_decision_tree, reports_whitebox_escalation_comparison_option_3_risk_scorecard, reports_whitebox_escalation_comparison_option_4_case_matcher, reports_sample_technician_report_b_ewma_baseline [EXTRACTED 1.00]
- **Technician report explainability layers** — reports_sample_technician_report_white_box_decision_trace, reports_sample_technician_report_treeshap_drivers, reports_sample_technician_report_threshold_provenance, reports_sample_technician_report_counterfactual_margin, reports_sample_technician_report_causal_timeline_15m [EXTRACTED 1.00]
- **Hybrid XGBoost + CausalCUSUM pipeline flow** — reports_xgboost_architecture_explorer_parquet_telemetry_features, reports_xgboost_architecture_explorer_causal_cusum, reports_xgboost_architecture_explorer_xgboost_25_class, reports_xgboost_architecture_explorer_hierarchical_argmax, reports_xgboost_architecture_explorer_llm_escalation [EXTRACTED 1.00]
- **Four Challenge Goals of the Trust Layer** — energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__anomaly___bias_detection, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__confidence_scores___explainability, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__human_ai_escalation___governance, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__shared_learning_across_the_noosphere [EXTRACTED 1.00]
- **Suggested Interpretable Explainability Methods** — energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__shap, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__lime, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__rule_backed_models, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__interpretable_ensembles, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__rule_backed_scoring [EXTRACTED 1.00]
- **Confidence-Driven Escalation Pipeline** — energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__confidence_score, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__confidence_based_routing, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__automatic_corrective_action_thresholds, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__human_approval_situations, energymind_tunisia__architects_of_the_energy_noosphere_a_human_ai_collective_intelligence_network_for_energy_resilience__operator_interface [INFERRED 0.85]
- **Hybrid XGBoost + Causal EWMA evaluated on test_spatial across 25 classes** — reports_evaluation_charts_all_25_scenarios_f1_chart, src_models_xgboost_hybrid_hybridxgboostdetector, src_models_ewma_monitor_causalewmamonitor, reports_evaluation_charts_all_25_scenarios_f1_test_spatial_split, reports_evaluation_charts_all_25_scenarios_f1_tier1_macro_groups [INFERRED 0.85]
- **Hybrid XGBoost + Causal EWMA evaluated on test_spatial** — src_models_xgboost_hybrid_hybridxgboostdetector, src_models_ewma_monitor_causalewmamonitor, reports_evaluation_charts_all_25_scenarios_recall_test_spatial_split, reports_evaluation_charts_all_25_scenarios_recall_chart [INFERRED 0.85]
- **Spatial vs temporal held-out evaluation** — reports_evaluation_charts_test_spatial_vs_temporal_chart, reports_evaluation_charts_test_spatial_vs_temporal_test_spatial_split, reports_evaluation_charts_test_spatial_vs_temporal_test_temporal_split, reports_evaluation_charts_test_spatial_vs_temporal_generalization_insight [EXTRACTED 1.00]

## Communities (98 total, 11 thin omitted)

### Community 0 - "Training Scripts & Libraries"
Cohesion: 0.06
Nodes (14): run_audit(), engineer_features(), run_benchmarking(), evaluate_split(), compute_per_class_df(), generate_all_charts(), compute_ece(), evaluate_monitoring_episodes() (+6 more)

### Community 1 - "Synthetic Dataset Generator"
Cohesion: 0.06
Nodes (20): neighborhood_dataset.csv, 5-category anomaly taxonomy (NORMAL, FALSIFICATION_ATTACK, DATA_QUALITY_ISSUE, EQUIPMENT_FAULT, GENUINE_GRID_EVENT), Near-uniform anomaly injection (~0.92-1.16% per class), EnergyMind Raw Dataset Distribution chart (25 classes, 504,000 rows), Severe class imbalance: NORMAL 80.68% vs anomalies 19.32%, Rare GENUINE_GRID_EVENT classes (overvoltage 0.14%, power_cut 0.31%), build_meters(), generate_v3_dataset() (+12 more)

### Community 2 - "Sample Technician Report"
Cohesion: 0.06
Nodes (43): Sample Technician Field Report (Markdown), B_ewma baseline detector, bias_abs_thr = 2.5 kW, 15-Minute Causal Timeline, constant_bias (DATA_QUALITY_ISSUE), drift_slope_thr = 0.3062, Episode EP-MS212-TN-0008-00003 (meter MS212-TN-0008), Escalation trigger: ewma_disagreement (+35 more)

### Community 3 - "Device Status Schema"
Cohesion: 0.04
Nodes (46): allowed_values, description, nullable, required, type, allowed_values, description, nullable (+38 more)

### Community 4 - "Communications Schema"
Cohesion: 0.05
Nodes (41): allowed_values, description, nullable, required, type, description, description, format (+33 more)

### Community 5 - "Meter Registry Schema"
Cohesion: 0.05
Nodes (40): description, description, max, min, nullable, required, type, unit (+32 more)

### Community 6 - "SQLite Database Layer"
Cohesion: 0.08
Nodes (9): database_architecture.md, EnergyMind Relational Database Layer Implemented, build_database(), EnergyMindDatabase, test_database_tables_and_views_created(), test_db(), test_foreign_key_enforcement(), test_incident_audit_log() (+1 more)

### Community 7 - "Domain Data Architecture"
Cohesion: 0.08
Nodes (31): 8-Point Data Integrity Validation, communications Domain, device_status Domain, EnergyMind Realistic Neighborhood Data Architecture, electrical_measurements Domain, energy_registers Domain, Feature Engineering (feature_engineering.py), labels Domain (+23 more)

### Community 8 - "Labels Schema"
Cohesion: 0.06
Nodes (34): description, description, format, nullable, required, timezone, type, fields (+26 more)

### Community 9 - "White-Box Escalators"
Cohesion: 0.12
Nodes (7): ThresholdProvenance, WhiteBoxDecision, CalibratedScorecardEscalator, PhysicsEwmaRuleEngine, PrototypeCaseMatcherEscalator, ShallowDecisionTreeEscalator, _tier1_of()

### Community 10 - "Pydantic Data Contracts"
Cohesion: 0.09
Nodes (13): CommunicationsRecord, DeviceStatusRecord, ElectricalMeasurementsRecord, EnergyRegistersRecord, LabelsRecord, MeterEventsRecord, MeterRegistryRecord, test_all_domains_have_pydantic_model() (+5 more)

### Community 11 - "Escalation Benchmark & Reports"
Cohesion: 0.14
Nodes (9): _default_checklist(), generate_technician_report(), render_report_html(), render_report_markdown(), compute_anchor_treeshap(), EpisodeSummary, EscalationConfig, _make_synthetic_meter_df() (+1 more)

### Community 12 - "Escalation Core & Triggers"
Cohesion: 0.09
Nodes (6): run_benchmark(), _targeted_metrics(), _write_comparison_html(), BaseWhiteBoxEscalator, evaluate_row_triggers(), extract_causal_window_features()

### Community 13 - "Schema Loader Helpers"
Cohesion: 0.11
Nodes (8): get_all_schemas(), get_relationships(), get_version_info(), SchemaNotFoundError, test_relationships_contract_rules(), test_synchronous_record_id_alignment(), test_relationships_and_version_syntax(), test_schema_files_exist()

### Community 14 - "SchemaLoader Class"
Cohesion: 0.12
Nodes (3): SchemaLoader, test_schema_columns_match_domain_catalog(), test_schema_loader_load_all()

### Community 15 - "EscalationService"
Cohesion: 0.15
Nodes (5): EscalationService, WhiteBoxEscalatedDetector, test_decision_tree_telescopic_path_additivity(), test_treeshap_additivity_domain_and_contrastive_on_real_val(), test_escalation_service_two_tier_and_persistence()

### Community 16 - "Schema Validation Tests"
Cohesion: 0.10
Nodes (9): sample_data(), test_duplicate_primary_key_rejected(), test_missing_required_column_rejected(), test_non_nullable_null_rejected(), test_numerical_range_bounds_rejected(), test_orphan_foreign_key_rejected(), test_unpermitted_categorical_value_rejected(), test_valid_data_passes_validation() (+1 more)

### Community 17 - "Schema Validator"
Cohesion: 0.19
Nodes (6): get_schema(), SchemaValidator, validate_all_datasets(), validate_dataset(), ValidationErrorDetail, ValidationResult

### Community 18 - "Dataset Splitter"
Cohesion: 0.13
Nodes (5): DatasetSplitter, run_split(), test_meter_registry_structure(), test_observation_files_row_counts_and_columns(), test_splitter_files_exist()

### Community 22 - "Spatio-Temporal Partitioner"
Cohesion: 0.16
Nodes (4): DatasetPartitioner, run_partitioning(), partitioner_manifest(), test_stratified_meter_selection()

### Community 24 - "Entity Model & Tables"
Cohesion: 0.17
Nodes (13): Canonical Entity Model (Substation, Feeder, Premise, Meter Asset, Installation, Telemetry), METER_INSTALLATION with Temporal Topology Versioning (valid_from/valid_to), Per-Quadrant Reactive Registers Q1-Q4 kvarh, Operating Quadrant Definitions Q1-Q4, device_status table, electrical_measurements table, energy_registers table, incident_audit_log table (+5 more)

### Community 25 - "STEG Smart Grid Context"
Cohesion: 0.13
Nodes (13): eFluid Customer Information System, EnergyMind Proposed External Analytics & AI Layer, French Treasury -- STEG Smart Grid, Meter-to-MDMS Conceptual Data Flow, EnergyMind Research Directions (consumption anomaly, PQ, abnormality, tamper, outage), Sia Partners (project management assistance), Siemens Advanta (system integration), Siemens GridscaleX Meter Data Management (formerly EnergyIP MDM) (+5 more)

### Community 26 - "TreeSHAP Explainability"
Cohesion: 0.14
Nodes (4): AnchorExplanation, DecisionTreePathExplainer, ExactTreeSHAPExplainer, get_feature_domain()

### Community 27 - "XGBoost+CUSUM Design"
Cohesion: 0.18
Nodes (12): Precomputed Parquet Feature Matrices, Alternative C: LightGBM Primary Classifier, Alternative A: Pure Parallel XGBoost + CUSUM, Alternative B: Rolling-Window XGBoost Without CUSUM, Alternative D: Separate Tier-1 and Tier-2 Models, Two-Sided Capped Causal CUSUM, cusum_any_alert Standalone Alert, Hybrid XGBoost + Causal CUSUM Design (+4 more)

### Community 28 - "Challenge Explainability Criteria"
Cohesion: 0.15
Nodes (14): Auditable Decision Log, Black-Box Scoring, Detection Precision/Recall, Evaluation Metrics, Explanation Quality, False-Positive Rate, Interpretable Ensembles, LIME (+6 more)

### Community 29 - "NeighborhoodDataLoader"
Cohesion: 0.16
Nodes (4): NeighborhoodDataLoader, test_processed_parquet_matrices_and_dual_targets(), test_rule_based_loader_split_row_counts(), test_zero_leakage_between_train_and_test()

### Community 30 - "Physics Residuals & Features"
Cohesion: 0.19
Nodes (10): Derived Fields from MS212 Register Deltas (load_kW, phase_current_A, power_factor...), Discrete Energy Step Residual r_E, neutral_imbalance_ratio (neutral_current_A / phase_current_A), Ohm's Law Apparent Power Residual r_P, Physical & Engineering Boundaries (V, I, P, PF, f), Radial Cable Line Drop Physics (R_cable=0.0022 ohm/m), Radial Voltage Drop Residual r_V, Stealth Magnetic Tamper (35% shielded, flag unset) (+2 more)

### Community 31 - "Data Contracts & Versioning"
Cohesion: 0.18
Nodes (10): Add Field or Domain Procedure, EnergyMind Data Contracts & Schemas Guide, Pydantic V2 Models (src/data/models.py), Schema YAML Files (schemas/*.schema.yaml), Schema Versioning & Evolution Policy, Schema Change Governance Workflow, last_updated, project (+2 more)

### Community 32 - "Selective LLM Escalation Design"
Cohesion: 0.15
Nodes (11): Agentic Rag Prototype, Alternative A: Advisory-Only Escalation, Alternative C: Direct Agentic Rag Coupling, Alternative B: Per-Row Escalation Without Episodes, anomaly_reason Explanation, 15-Minute Causal Context Window, Selective LLM Escalation Layer Design, ms212_parameters.md / DATA_FOUNDATION_SPECIFICATION.md Domain Specs (+3 more)

### Community 33 - "Challenge Anomaly Detection Goal"
Cohesion: 0.15
Nodes (13): Autoencoders, Current, Data-Quality Problem, Degraded Sensors, Equipment Faults, Genuine Grid Event, Isolation Forest, Natural Equipment Failures (+5 more)

### Community 34 - "Causal EWMA Monitor"
Cohesion: 0.22
Nodes (6): CausalEWMAMonitor, _make_synthetic_two_meters(), sampled_splits(), test_ewma_meter_isolation_and_deterministic_ordering(), test_ewma_per_channel_nan_freeze_and_stability(), test_ewma_strict_causality()

### Community 35 - "White-Box Escalation Design"
Cohesion: 0.32
Nodes (11): Alternative D: LIME / shap Library / LLM-Only Explanations, B_ewma Base Detector, CalibratedScorecardEscalator (option_3_risk_scorecard), Counterfactual Margin, White-Box Escalation Architecture & Benchmark Design, EpisodeSummary (Always-On, 0 LLM Tokens), PhysicsEwmaRuleEngine (option_1_physics_rules), PrototypeCaseMatcherEscalator (option_4_case_matcher) (+3 more)

### Community 36 - "Sagemcom MS212 Meter"
Cohesion: 0.22
Nodes (13): MS212 Current Rating 5(60)A (120-240V), MS212 Data Access (optical port IEC 62056-21, P1 DSMR, G3-PLC RF Hybrid, cellular), MS212 Smart Meter: Parameter Reference, ms212_sample_data.csv, MS212 Tamper & Fraud Detection Flags (7 binary flags), DLMS/COSEM Protocol, Sagemcom MS212 Smart Meter -- STEG Tunisia Project Research, G3-PLC Power Line Communication (+5 more)

### Community 38 - "Challenge Deliverables"
Cohesion: 0.21
Nodes (12): 5-Minute Presentation, Demo Video, EnergyMind Tunisia Challenge, Full Project Report, GitHub Repository, Important Dates, Kaggle Notebook, Phase 1: Ideation & Data Exploration (+4 more)

### Community 39 - "Label Taxonomy & Dataset Guide"
Cohesion: 0.20
Nodes (10): Data Lifecycle (48h hot buffer, 5y warm incident store, cold Parquet archive), GroundTruthEvent Pydantic Model (labels.csv registry), Storage Evaluation (SQLite WAL, Apache Parquet, TimescaleDB roadmap), Two-Tier Label Taxonomy (5-class competition + 26-class MS212-native), 33-Column Dataset Dictionary, Sagemcom MS212 Neighborhood Telemetry Dataset Executive Guide, neighborhood_dataset.csv (504,000 rows, 50 meters, 7 days, 33 columns), 22 Problem Classes in 5 Macro Categories (+2 more)

### Community 40 - "Challenge Dataset Plan"
Cohesion: 0.18
Nodes (10): Biased Readings, Corrupted or Falsified Readings, Data/Anomaly-Simulation Plan, Preliminary Design per Challenge Goal, Project Proposal, Public Data Sources, Scope Definition, Sensor Drift (+2 more)

### Community 43 - "Data Foundation Spec"
Cohesion: 0.20
Nodes (7): 4-Stage Chain-of-Thought ChatML Instruction Dataset, Diurnal Residential Load Model (sin^2 harmonics + Gamma noise), EnergyMind Data Foundation Specification & Physical Modeling Architecture, 4-Tier Data Generation Taxonomy (Baseline, Injection, Feature Aggregation, LLM Instruction), Stage 2 Balanced Episode Dataset (2,800 episodes, 48 features), Validation & Testing Specification (schema, physics, temporal, leakage tests), simulator.py (gridsentinel physical simulator)

### Community 44 - "Raw Telemetry Ingestion"
Cohesion: 0.24
Nodes (8): Dual-Clock Temporal Model (event_timestamp vs ingest_timestamp, latency bands), Edge Cases & Failure Handling (CT saturation, loose neutral, ADC freeze, replay, RTC failure), Raw Ingestion Schema ms212_telemetry_stream, MS212TelemetryRecord Pydantic Contract (CTR-01), QualityFlag IntFlag 7-bit Bitmask, supply_quality_flag (OK/DEGRADED/FAILED), communications table, core/schemas.py (canonical Pydantic v2 schema package)

### Community 45 - "Relationship Joins"
Cohesion: 0.20
Nodes (10): joins, observation_alignment, registry_enrichment, consistency_keys, description, join_type, on, description (+2 more)

### Community 47 - "Train/Test Partitioning"
Cohesion: 0.25
Nodes (6): Training & Testing Dataset Partitioning Architecture, HELD_OUT_METERS (10 stratified meters), test_spatial Split, test_temporal Split, train Split, val Split

### Community 48 - "AI Trust Layer Scope"
Cohesion: 0.22
Nodes (7): Factory Power Line, IoT Devices, Microgrid, Renewable Energy Expansion, Simulated Grid Segment, Smart-Metered Neighborhood, Smart Meters

### Community 49 - "Challenge Scoring Rubric"
Cohesion: 0.28
Nodes (9): Adherence to Challenge Requirements, Final Phase Scoring (45 points), Innovation and Creativity, Live Presentation Quality, Phase 1 Pre-selection Scoring (50 points), Pitching (5 min presentation + 3 min demo), Quality & Clarity of Deliverables, Scoring Rubric (100 points) (+1 more)

### Community 50 - "Noosphere Shared Learning"
Cohesion: 0.22
Nodes (7): Anomaly Patterns, Calibration Insights, Documented Sharing Protocol, Federated Learning Concepts, Multi-Agent Collective Defense, Prototype Functionality & Features, Single-Node Prototype

### Community 51 - "Electrical Measurements Schema"
Cohesion: 0.22
Nodes (8): description, foreign_keys, column, references, owner, primary_key, schema_name, schema_version

### Community 52 - "Energy Registers Schema"
Cohesion: 0.22
Nodes (8): description, foreign_keys, column, references, owner, primary_key, schema_name, schema_version

### Community 53 - "Meter Events Schema"
Cohesion: 0.22
Nodes (8): description, foreign_keys, column, references, owner, primary_key, schema_name, schema_version

### Community 54 - "Human-AI Escalation Governance"
Cohesion: 0.29
Nodes (6): Automatic Corrective Action Thresholds, Confidence-Based Routing, Confidence Score, Human Approval Situations, Operator Interface, Rule-Based Thresholds

### Community 55 - "Frequency Field Contract"
Cohesion: 0.25
Nodes (8): frequency_Hz, description, max, min, nullable, required, type, unit

### Community 56 - "Neutral Current Field Contract"
Cohesion: 0.25
Nodes (8): neutral_current_A, description, max, min, nullable, required, type, unit

### Community 57 - "Voltage Field Contract"
Cohesion: 0.25
Nodes (8): voltage_V, description, max, min, nullable, required, type, unit

### Community 58 - "Relationships YAML"
Cohesion: 0.25
Nodes (7): description, description, isolation_level, target_domain, quarantine_rules, labels, version

### Community 59 - "Foreign Key Rules"
Cohesion: 0.25
Nodes (8): foreign_keys, cardinality, description, on_delete, source_column, source_domains, target_column, target_domain

### Community 60 - "Domain Registry"
Cohesion: 0.25
Nodes (8): domains, communications, device_status, electrical_measurements, energy_registers, labels, meter_events, meter_registry

### Community 62 - "Loader Tests"
Cohesion: 0.25
Nodes (3): loader(), test_load_domain_electrical(), test_load_domains_multi_join()

### Community 63 - "Spatial vs Temporal Chart"
Cohesion: 0.38
Nodes (7): power_cut and overvoltage absent from Day 7 test_temporal, Per-Scenario Accuracy Comparison: test_spatial (25/25) vs test_temporal (23/25), Spatial generalization gap is small, concentrated in subtle drift/tamper classes, Hardest scenarios: meter_drift, tamper_top_cover, tamper_terminal_cover, constant_bias, neighborhood_dataset.csv, test_spatial split (10 unseen meters), test_temporal split (Day 7, known meters)

### Community 64 - "Event Timestamp Field A"
Cohesion: 0.29
Nodes (7): description, format, nullable, required, timezone, type, event_timestamp

### Community 65 - "Record ID Field A"
Cohesion: 0.29
Nodes (7): fields, record_id, description, min, nullable, required, type

### Community 66 - "Active Export Register"
Cohesion: 0.29
Nodes (7): description, min, nullable, required, type, unit, active_export_kWh

### Community 67 - "Active Import Register"
Cohesion: 0.29
Nodes (7): description, min, nullable, required, type, unit, active_import_kWh

### Community 68 - "Event Timestamp Field B"
Cohesion: 0.29
Nodes (7): description, format, nullable, required, timezone, type, event_timestamp

### Community 69 - "Meter ID Field A"
Cohesion: 0.29
Nodes (7): fields, meter_id, description, format, nullable, required, type

### Community 70 - "Reactive Q1 Register"
Cohesion: 0.29
Nodes (7): reactive_Q1_kvarh, description, min, nullable, required, type, unit

### Community 71 - "Reactive Q2 Register"
Cohesion: 0.29
Nodes (7): reactive_Q2_kvarh, description, min, nullable, required, type, unit

### Community 72 - "Reactive Q3 Register"
Cohesion: 0.29
Nodes (7): reactive_Q3_kvarh, description, min, nullable, required, type, unit

### Community 73 - "Reactive Q4 Register"
Cohesion: 0.29
Nodes (7): reactive_Q4_kvarh, description, min, nullable, required, type, unit

### Community 74 - "Event Timestamp Field C"
Cohesion: 0.29
Nodes (7): description, format, nullable, required, timezone, type, event_timestamp

### Community 75 - "Mains Power Cut Flag"
Cohesion: 0.29
Nodes (7): fields, mains_power_cut, allowed_values, description, nullable, required, type

### Community 77 - "Challenge Bonus Points"
Cohesion: 0.33
Nodes (6): Bonus Points (5 points), Business Scope Coverage, Deployment & Continuous Training Cost, IEEE IES Membership, IEEE PES Membership, IEEE Young Professionals Membership

### Community 78 - "Per-Class F1 Chart"
Cohesion: 0.33
Nodes (6): Per-Scenario F1 Across All 25 Classes (test_spatial) chart, Insight: genuine grid events and equipment faults near-perfect (100% F1), Insight: physical cover tampering weakest attack classes, Insight: slow/gradual anomalies are hardest (meter_drift 64.3% F1), test_spatial evaluation split, Tier-1 Macro Groups (NORMAL, FALSIFICATION_ATTACK, GENUINE_GRID_EVENT, EQUIPMENT_FAULT, DATA_QUALITY_ISSUE)

### Community 79 - "Meter ID Field B"
Cohesion: 0.33
Nodes (6): meter_id, description, format, nullable, required, type

### Community 80 - "Record ID Field B"
Cohesion: 0.33
Nodes (6): record_id, description, min, nullable, required, type

### Community 81 - "Tariff Register Field"
Cohesion: 0.33
Nodes (6): tariff_register, allowed_values, description, nullable, required, type

### Community 82 - "IO Swap Flag"
Cohesion: 0.33
Nodes (6): io_swap, allowed_values, description, nullable, required, type

### Community 83 - "Magnetic Tamper Flag"
Cohesion: 0.33
Nodes (6): magnetic_field_detected, allowed_values, description, nullable, required, type

### Community 84 - "Meter ID Field C"
Cohesion: 0.33
Nodes (6): meter_id, description, format, nullable, required, type

### Community 85 - "Neutral Disturbance Flag"
Cohesion: 0.33
Nodes (6): neutral_disturbance, allowed_values, description, nullable, required, type

### Community 86 - "Phase-Neutral Swap Flag"
Cohesion: 0.33
Nodes (6): phase_neutral_swap, allowed_values, description, nullable, required, type

### Community 87 - "PF Variation Flag"
Cohesion: 0.33
Nodes (6): power_factor_variation_detected, allowed_values, description, nullable, required, type

### Community 88 - "Record ID Field C"
Cohesion: 0.33
Nodes (6): record_id, description, min, nullable, required, type

### Community 89 - "Terminal Cover Flag"
Cohesion: 0.33
Nodes (6): terminal_cover_opened, allowed_values, description, nullable, required, type

### Community 90 - "Top Cover Flag"
Cohesion: 0.33
Nodes (6): top_cover_opened, allowed_values, description, nullable, required, type

### Community 91 - "Voltage Interruptions Counter"
Cohesion: 0.33
Nodes (6): voltage_interruptions, description, min, nullable, required, type

### Community 92 - "Voltage Restorations Counter"
Cohesion: 0.33
Nodes (6): voltage_restorations, description, min, nullable, required, type

### Community 93 - "Meter Registry Key Spec"
Cohesion: 0.33
Nodes (6): columns, description, type, uniqueness, primary_keys, meter_registry

### Community 94 - "Observation Domains Key Spec"
Cohesion: 0.33
Nodes (6): columns, description, domains, type, uniqueness, observation_domains

### Community 95 - "Per-Class Recall Chart"
Cohesion: 0.50
Nodes (5): Hybrid XGBoost + Causal EWMA Per-Scenario Accuracy (25 classes, test_spatial), meter_drift (worst class, 53.4%), Classes at 100% recall (grid events, equipment faults, io_swap, dropout, etc.), test_spatial split (10 unseen meters), Weak tail: tamper_top_cover 71.3%, tamper_terminal_cover 77.6%, constant_bias 81.3%, energy_power_mismatch 87.4%

### Community 97 - "Semver Policy"
Cohesion: 0.50
Nodes (4): semver_policy, major, minor, patch

## Ambiguous Edges - Review These
- `CausalEWMAMonitor` → `meter_drift (worst class, 53.4%)`  [AMBIGUOUS]
  reports/evaluation_charts/all_25_scenarios_recall.png · relation: conceptually_related_to
- `HybridXGBoostDetector` → `Per-Scenario Accuracy Comparison: test_spatial (25/25) vs test_temporal (23/25)`  [AMBIGUOUS]
  reports/evaluation_charts/test_spatial_vs_temporal.png · relation: references
- `DEC-008: Current Rating Corrected 5(60)A to 5(80)A` → `MS212 Current Rating 5(60)A (120-240V)`  [AMBIGUOUS]
  DATA_FOUNDATION_SPECIFICATION.md · relation: conceptually_related_to

## Knowledge Gaps
- **112 isolated node(s):** `Top Predictive Features (neutral_imbalance_ratio, sin/cos time, voltage_roll_mean_15m, residual_voltage_V)`, `Stealth Magnetic Tamper (35% shielded, flag unset)`, `Diurnal Residential Load Model (sin^2 harmonics + Gamma noise)`, `Discrete Energy Step Residual r_E`, `4-Stage Chain-of-Thought ChatML Instruction Dataset` (+107 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 757 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **11 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `NeighborhoodDataLoader` connect `NeighborhoodDataLoader` to `Training Scripts & Libraries`, `Domain Data Architecture`, `Escalation Benchmark & Reports`, `Escalation Core & Triggers`, `Train/Test Partitioning`, `EscalationService`, `Schema Validator`, `Domain Loader Methods`, `Spatio-Temporal Partitioner`, `XGBoost+CUSUM Design`, `Meter Registry Loading`, `Loader Tests`, `Data Contracts & Versioning`?**
  _High betweenness centrality (0.106) - this node is a cross-community bridge._
- **Are the 16 inferred relationships involving `HybridXGBoostDetector` (e.g. with `Per-Scenario F1 Across All 25 Classes (test_spatial) chart` and `Hybrid XGBoost + Causal EWMA Per-Scenario Accuracy (25 classes, test_spatial)`) actually correct?**
  _`HybridXGBoostDetector` has 16 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Top Predictive Features (neutral_imbalance_ratio, sin/cos time, voltage_roll_mean_15m, residual_voltage_V)`, `Stealth Magnetic Tamper (35% shielded, flag unset)`, `Diurnal Residential Load Model (sin^2 harmonics + Gamma noise)` to the rest of the system?**
  _112 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Training Scripts & Libraries` be split into smaller, more focused modules?**
  _Cohesion score 0.05826330532212885 - nodes in this community are weakly interconnected._
- **Why does `EnergyMindDatabase` connect `SQLite Database Layer` to `Entity Model & Tables`, `Schema Validator`, `Label Taxonomy & Dataset Guide`, `Domain Data Architecture`?**
  _High betweenness centrality (0.091) - this node is a cross-community bridge._

### Low-confidence Hints
_AMBIGUOUS edges — the extractor was unsure. Verify before acting on these._

- **What is the exact relationship between `CausalEWMAMonitor` and `meter_drift (worst class, 53.4%)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `HybridXGBoostDetector` and `Per-Scenario Accuracy Comparison: test_spatial (25/25) vs test_temporal (23/25)`?**
  _Edge tagged AMBIGUOUS (relation: references) - confidence is low._
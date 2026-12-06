# Handoff — 2026-12-06

## Goal
Add an **LLM root-cause investigator** to EnergyMind. The classifier says *what* is
wrong with a meter (25 classes). The deterministic technician report says *what
evidence* supports that. The investigator says **why it happened**:
- It picks the most likely cause from about 5 candidates per family.
- It decides which data to read (neighbours on the same cable or feeder, the feeder
  head, other feeders, the substation, asset and maintenance records, weather).
- It explains its choice in the technician report.

The owner decided to build a **new v5 dataset** in which the hidden causes drive
the simulation, so that neighbour patterns and metadata really distinguish
causes. v4 cannot do this: grid events are always whole-feeder, and per-meter
anomalies are always isolated.

Full design: `docs/superpowers/specs/2026-12-06-v5-root-cause-investigator-design.md`.

## Current state
- **Design doc: written, builder-checked, owner's answers recorded (§11). Awaiting
  the owner's "approved".** No v5 code has been written yet (hard gate: nothing
  is built before approval).
- The technician-report upgrade on v4 is **done and working**: 13 token-free
  improvements, a technician-first layout, EN/FR/AR, data checks, similar cases,
  a local server, and report links in the console.
- The v4 report bundle is built (`models/hybrid_xgb_ewma_v4/`).
- `PROJECT_STATUS.md` has **not** been updated with the report-upgrade results yet.

## Key decisions (owner)
- Approach B: a v5 generator where causes drive the simulation. Provider: Groq
  free tier, behind a provider-agnostic `LLMClient`.
- Six cause families:
  - F1 device_fault
  - F2 drift/bias
  - F3 over/undervoltage
  - F4 power_cut
  - F5 comms (dropout/missing)
  - F6 tamper_magnetic
- The LLM may read the whole grid and decides how far to look.
- A rule with the same accuracy is acceptable if the LLM explains better.
- **Wrong class:** the investigator may answer `family_looks_wrong` with a
  suggested family. It does not start a second investigation.
- **Groq usage:** called only when a user clicks "Generate root cause" in the
  console, plus **at most 6 showcase runs** for now. The full ~200-episode
  evaluation uses the rule baseline only, so it needs no key.
- **Cover tamper:** in v5 the cover-tamper flags stay on for the whole episode.
- **v4:** the verification tree stays as deployed. v4 files and results are never
  modified.

## Files involved

**Design (new, uncommitted)**
- `docs/superpowers/specs/2026-12-06-v5-root-cause-investigator-design.md`

**Report system built this session (v4, working)**
- `src/models/report_knowledge.py` (new): feature glossary, class knowledge, UI
  text in EN/FR/AR.
- `src/models/report_evidence.py` (new): readings, conditions, severity, data
  checks, timeline, narrative.
- `src/models/similar_cases.py` (new): `SimilarCaseIndex`.
- `src/models/technician_report.py` (rewritten): technician-first Markdown/HTML,
  RTL for Arabic.
- `src/models/whitebox_escalation_core.py` and
  `src/models/whitebox_escalators.py`: structured conditions, counterfactuals,
  `rule_id`.
- `src/models/explainability.py`: `evidence_for` / `evidence_against`.
- `src/models/escalation_service.py`: `case_index`, `lang`, `detail_at()`,
  `load_deployed` prefers v4.
- `src/models/build_report_bundle.py` (new): run with
  `python -m src.models.build_report_bundle --dataset v4`.
- `src/geo/serve.py` (new): `python -m src.geo.serve` on port 8777, endpoints
  `/api/health` and `/api/report`.
- `web/js/ui/panels.js`, `web/js/main.js`, `web/css/app.css`: EN/FR/AR report
  links on episodes.
- `src/data_gen/generate_neighborhood_dataset_v2.py`: import-path fix and
  automatic file extension.
- Tests: `tests/models/test_technician_report.py` (new, 14 tests) and
  `tests/models/test_explainability.py` (updated).
- `README.md`: report-bundle and console server instructions.

**Artifacts (uncommitted)**
- `models/hybrid_xgb_ewma_v4/deployed_escalator.joblib`
- `models/hybrid_xgb_ewma_v4/case_index.joblib`
- `models/hybrid_xgb_ewma_v4/deployed_manifest.json`
- `reports/technician_reports_v4/`
- `reports/sample_technician_report.{md,html}`

## What changed (this session)
1. Fixed the generator imports and the README command.
2. Implemented all 13 token-free report improvements: plain-language glossary,
   per-class causes and check steps with expected readings, severity and urgency,
   evidence for and against, "why not the runner-up", "what would change the
   verdict", data-consistency checks, timeline, sparklines, similar past cases,
   multilingual output with RTL, and a technician-first layout with an
   engineering appendix.
3. Built the v4 report bundle and sample reports. Added the local report server
   and the console links.
4. Brainstormed and wrote the v5 + investigator design.

## What failed and why (all resolved)
- **`ModuleNotFoundError: module1_grid_physics`:** the generator used bare
  imports. Fixed with a `sys.path` insert.
- **Generator output had no extension:** it now appends `.{ext}`.
- **`sed -i` converted CRLF line endings in metadata:** files restored from git.
  Avoid `sed -i` on tracked CRLF files.
- **Tests expected the old report headings:** tests updated and pinned to the v3
  bundle.
- **`UnicodeEncodeError` on the Windows console (Arabic):** set
  `PYTHONIOENCODING=utf-8`.
- **Wording bugs** ("above the limit of Yes", decimal confidences, French
  grammar, duplicated units): fixed with `merge_conditions`, percent display and
  template fixes.
- **A "normal" verdict hid an abnormal window:** added a data-check warning and an
  urgency bump.
- **First bundle build was killed at session end:** rebuilt successfully.
- **Known, accepted, not fixed:**
  - The v4 verification tree lowers T2 macro-F1 from 0.9756 to 0.9704.
  - Its override threshold missed the FAR budget (0.0343 > 0.005).
  - The owner chose to keep it.
- **Design finding:** v4 co-occurrence analysis showed neighbours cannot separate
  causes within a class. This is why v5 is needed.

## Security notes
- The Groq key comes **only** from the `GROQ_API_KEY` environment variable, set by
  the owner (`setx GROQ_API_KEY "..."`). Never paste it in chat, code, logs or
  commits.
- Don't commit or push unless the owner asks.

## Next step
1. The owner reviews the design doc (especially "My calls" in §11) and replies
   "approved" or asks for changes.
2. On approval, invoke the **`superpowers:writing-plans`** skill to produce the
   implementation plan. Delivery order is in design §9:
   1. v5 generator, new files, answer key and determinism test.
   2. Retrain and re-evaluate the detector on v5; rebuild the report bundle and
      the map.
   3. Tools, rule baseline and evaluation harness (works with no key).
   4. LLM client (Groq + mock), investigator loop and guardrails.
   5. Rule-baseline evaluation, at most 6 showcase runs, report section, console
      button, and the PROJECT_STATUS update.
3. Separately: update `PROJECT_STATUS.md` with the report-upgrade results.

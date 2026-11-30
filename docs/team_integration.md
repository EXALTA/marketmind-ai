# Team integration: what this repository took from the other two team repositories

This repository (EXALTA/marketmind-ai, team member 2) is the integrated submission. It keeps one implementation
of each part: one ingestion and retrieval pipeline, one LangGraph workflow, one MCP layer, one evaluation harness,
one FastAPI app. Ideas and data from the two other team repositories were brought in where they were stronger, with
credit, and not copied as a second system.

| From | What | Where it lives here |
|---|---|---|
| daminishrawan/marketing_agent_project (Damini Shrawan, team member 4) | Source register with owner, licence, date, version and SHA-256 per source | `source_declarations.yaml`, `marketmind/x1_manifest.py`, `source_manifest.json` (checked in CI) |
| same | 12 MOSETA retrieval queries with gold phrases, written independently of this retriever | `eval/retrieval/queries_damini.jsonl`, run with `--queries` |
| same | MOSETA source text (same file as `data_input/moseta_website_content.txt`) and the open licence question for it | recorded in `source_declarations.yaml` |
| BabutaAniket/MarketMind_AI (team leader, team member 1) | Sealing the held-out set with a SHA-256 manifest so later edits are detected | `python -m eval.x6_golden seal`, `eval/golden/heldout/SEAL.json`, checked by the eval gate |
| same | Blind two-labeller judge calibration (inter-annotator kappa, adjudicated final label) | `eval/x6_judge.py export / import-csv / calibrate` |
| same | Rule that changing the system after seeing held-out results turns those cases into development cases | `eval/golden/heldout/README.md`, `eval/redteam/README.md` |

## Not brought over, and why

- **The leader's 40 held-out cases.** They are model-generated (`case_type: model_generated_evaluation_case`) and
  describe a fictional company (Cedarline Board), while this system's sources are MOSETA. They cannot test this
  agent, and the guide asks for natural, human-written held-out cases. Role 1 writes new ones with
  `eval/golden/heldout/heldout_template.csv`.
- **The leader's E1-E4 numbers and judge labels.** They measure a different implementation and a different company,
  so they are not evidence for this system. The experiment format (variants, repeats, cost, latency) is the same
  idea and is already implemented in `eval/x6_experiments.py`.
- **Damini's brand packs B and C (PulsePeak, TerraRoast) and her synthetic leads.** This system is scoped to one
  company; adding brands would need new cases for each. Her tenant-isolation idea is covered here by per-company
  memory namespaces and `forget_company` (`marketmind/x4_memory.py`).
- **A move to a `src/` package layout.** It would rename every module and break the X1-X7 prefixes that map the
  project to the course modules, plus all tests and CI paths, without adding a guide requirement.
  `pyproject.toml` gives `pip install -e .` without moving files.

## Fixes found while integrating

- `data_output/knowledge_base.json` (X1 profile) described another company ("mitsubishi research") and was being
  indexed next to MOSETA. Ingestion now skips a profile whose company name appears in no source file, and prints a
  message to re-save the MOSETA profile in X1. Offline Recall@5 on the builder's labels rose from 0.932 to 0.964
  once the unrelated passages were gone.

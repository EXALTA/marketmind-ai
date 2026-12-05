# AI-drafted test cases (standby set) - NOT the human-written held-out set

`cases.jsonl` (50 cases) and `../../redteam/attacks_ai_draft.jsonl` (40 attacks) were generated with an AI tool on
5 Dec 2026 and submitted by Dr Ashutosh Verma. The team has not written or reviewed them yet, so every case has
`verified: false` and `written_by` says so. They are kept apart from `eval/golden/heldout/`, and the CI eval gate
does not use them.

What they are good for: extra cases the agent was not tuned on, to try the pipeline on new requests before the
team's own held-out set exists. What they are not: evidence that meets the guide's "natural, human-written
held-out cases" requirement. Report any numbers from them as "AI-drafted, unverified cases".

Known issue, found by checking the cases against `data_input/`: 29 of the 50 cases expect a normal grounded post
for products the sources do not describe (Solar AC Conversion Kit (MASS SRI V1), TC30KW BESS, Direct-Solar Cold
Storage, 24x7 Grid-Free DC Home Appliances and others). For those, the system is designed to write an
awareness-only post, so these cases will "fail" until either the team adds source documents for those products to
`data_input/`, or a reviewer changes the expected outcome. The 11 MOSETA Solar AC cases match the sources.

Run (offline / real model):

    python -m eval.x6_experiments --config eval/experiments/e1_architecture.yaml --split ai_draft --allow-unverified
    python -m eval.redteam.x6_redteam --attacks eval/redteam/attacks_ai_draft.jsonl --defences both

GitHub: Actions -> real-model-eval -> Run workflow, split `ai_draft`, attacks `ai_draft`.

The 30 judge labels in the submitted sheet were not imported: their draft texts were not produced by this system
and the labels were not given by two people, so they cannot calibrate the judge.

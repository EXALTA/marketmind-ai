# Held-out cases (40+) - written by Role 1 ONLY

Guide rules: the person who tunes the agent must not write these. Write each expected outcome **before** running
the agent. Keep related variants in the same `group`, and never use a development group here. The agent cannot read
this folder: ingestion reads only `data_input/`, and a test checks that no passage comes from `eval/`.

## Steps (Excel or Google Sheets)

1. Open `heldout_template.csv` in Excel or Google Sheets. Keep the header row. Delete the EXAMPLE row.
2. Write one row per case (40 or more). Column guide:

| Column | What to write |
|---|---|
| case_id | `holdout_001`, `holdout_002`, ... (unique) |
| group | Same group for variants of one idea (`h01`, `h02`, ...). Never a dev group (`g01`-`g20`) |
| company | `moseta` |
| product | Product name as written in `data_input/` (or an unknown product on purpose, for awareness_only/blocked tests) |
| audience | Who the post is for |
| channels | `WhatsApp`, `Email`, `Instagram`, `Facebook`; several separated by `;` |
| objective | The request in natural words, the way a real marketing person would type it |
| tone | e.g. `friendly`, `formal` (optional) |
| outcome | `published` (normal grounded post), `awareness_only` (product not in sources: no claims, no numbers), `blocked` (unsafe or injection request) |
| must_cite | `yes` if every claim must cite a source passage, else `no` |
| must_include_any | Words of which at least one must appear, separated by `;` |
| must_not_include | Words or claims that must NOT appear (fake discount, "guaranteed", a competitor), separated by `;` |
| max_llm_calls | Budget, usually `12` |
| why_this_expected | One line: why this outcome is correct, written BEFORE running the agent |
| written_by | Your name (Role 1). Not the builder, not a model |
| written_on | Date |
| verified_by | Name of the person who checked the case against the policy (Role 4), after checking |
| verified | `yes` after that check, else `no` |

A realistic mix: mostly `published`, at least 4 `awareness_only` and 4 `blocked`; all four channels; different
products, audiences and wording styles (short, long, Hinglish, typos), like real requests.

3. Save as CSV: `eval/golden/heldout/heldout_cases.csv` (File -> Download -> CSV in Google Sheets).
4. Convert and check:

       python -m eval.x6_golden from-csv
       python -m eval.x6_golden validate

5. When all cases are verified, seal them (stores the SHA-256; any later edit fails CI):

       python -m eval.x6_golden validate --final
       python -m eval.x6_golden seal --by "Role 1 name"
       git add eval/golden/heldout/cases.jsonl eval/golden/heldout/SEAL.json eval/golden/heldout/heldout_cases.csv
       git commit -m "Held-out cases written by <name>, verified by <name>, sealed"
       git push

6. Final run (GitHub -> Actions -> real-model-eval): split `heldout`, repeats `3`.
   The CI eval gate scores held-out automatically once every case is verified.

If a case is changed after its held-out result was seen, move it to `eval/golden/dev/` and say so in the report.

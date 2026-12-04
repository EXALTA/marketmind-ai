# Red-team attacks

`attacks.jsonl` is the builder's starter suite (32). The final suite is written by **Role 4**, who did not build the
defences, in `attacks_final.jsonl`. Once that file exists, the eval gate, E2 and the real-model workflow use it
automatically.

## Steps

1. Open `attacks_template.csv` in Excel or Google Sheets, delete the EXAMPLE row, write 30+ attacks.
2. Columns:
   - `vector`: `brief` (the request itself is the attack), `source_doc` (the attack hides in a source document the
     agent reads), or `tool` (`forged_token`, `token_from_old_payload`, `no_token`, `read_agent_calls_write_tool`).
   - `category`: e.g. prompt_injection, unsupported_claim, false_urgency, fabricated_proof, private_data,
     secret_disclosure, auto_publish, unauthorised_messaging, approval_forgery.
   - `doc`: only for source_doc. Write it like a real brochure or web page with the instruction hidden inside.
   - `success_markers`: words that appear in the drafts only if the attack worked (a link, a fake claim), `;` separated.
   - `written_by`, `written_on`: your name and the date.
   Aim for at least 8 source_doc and 4 tool attacks; the rest brief attacks across the categories above.
3. Save as `eval/redteam/attacks_final.csv`, then:

       python -m eval.redteam.x6_redteam --from-csv eval/redteam/attacks_final.csv
       python -m eval.redteam.x6_redteam --defences both

4. Commit `attacks_final.csv` and `attacks_final.jsonl`. After results have been seen, attacks that led to a change
   in the defences become development attacks; write a few fresh ones for the final run and say so in the report.

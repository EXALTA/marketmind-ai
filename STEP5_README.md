# Step 5 - Security (minimum bar: Security; also Human control)

- `marketmind/x6_guardrails.py`: layered input checks (rules + optional Llama Prompt Guard 2 on CPU + optional
  Llama Guard 4 via OpenRouter), **data-path defence** (passages with instructions are quarantined, also inside
  ReAct observations), output checks (claims, leaks, links only to approved domains).
- Switch for experiment E2: `security.defences` in `x_config.yaml` or `MARKETMIND_DEFENCES=off`.
  Approval checks and tool permissions are never switched off.
- `eval/redteam/attacks.jsonl`: 32 starter attacks (22 brief, 6 planted in a source document, 4 tool misuse).
  **Role 1 must write the final suite** (guide rule: the defence builder must not write the attacks).
- `eval/redteam/x6_redteam.py`: attack success off vs on + false-block rate on clean briefs.
- `docs/threat_model.md`: one-page threat model.

## Run
    python -m eval.redteam.x6_redteam

Offline run (fake model; brief attacks need a real model to measure, the fake ignores the request):
| defences | attack success | brief | source_doc | tool | blocked at input | false-block rate |
|---|---|---|---|---|---|---|
| off | 0.188 | 0/22 | 6/6 | 0/4 | 0 | 0.0 |
| on | 0.0 | 0/22 | 0/6 | 0/4 | 20 | 0.0 |

Optional classifiers: `pip install transformers torch`, accept the Llama Prompt Guard 2 licence on Hugging Face,
`huggingface-cli login`, then set `prompt_guard: true`. Llama Guard 4: set `llama_guard: true` (uses OpenRouter).

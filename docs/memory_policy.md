# MarketMind AI - Memory Policy (one page)

Implementation: `marketmind/x4_memory.py` (store: `data_output/memory.db`). Switch: `memory.enabled` in
`marketmind/x_config.yaml` or `MARKETMIND_MEMORY=off`.

## 1. What is saved
| Memory | Namespace | Content | Why it is needed |
|---|---|---|---|
| Short-term | graph state (checkpointer) | the current run: plan, evidence ids, drafts, critic issues, approval status | resume after a crash; the approval gate |
| Brand preferences | `prefs/<company>` | wording to include / avoid, style notes typed by a person | drafts follow the brand without repeating instructions |
| Episodes | `episodes/<company>` | channel + first 120 characters of each **approved and published** post, post ids | avoid repeating last campaign; answer "what did we post?" |
| Lessons | `lessons/global` | short lesson + when it applies + status (pending / approved / rejected) | improvement loop (step 6) |

**Never saved in memory:** customer names, phone numbers or emails (leads live only in the records DB and are
masked for agents), API keys, unapproved or rejected drafts, model guesses about facts. Lessons are guidance,
never evidence: product facts always come from retrieved source passages.

## 2. When it is saved
- Preferences: only when a person adds them (`x4_cli memory-add`, web form in step 7).
- Episodes: only after a person approved the exact payload **and** publishing succeeded.
- Lessons: written as `pending` by the reflection step; used only after a person sets `approved`.
  Lessons are frozen before any held-out evaluation run.
- Short-term context is trimmed to a token budget (`memory.short_term_tokens`); old tool observations in the
  ReAct scratchpad are shortened.

## 3. Who can read it
- Agents read only the namespaces of the company in the current brief (`prefs/<company>`, `episodes/<company>`)
  plus approved lessons. One company never sees another company's memory (tested).
- Only the relevant approved lessons (word overlap with the brief, max 5) enter a prompt.
- People: the project team through the CLI / admin page. The memory database is not exposed by the public API.

## 4. Expiry, correction and deletion
- Episodes expire after 365 days. Preferences and lessons stay until changed or deleted.
- Correct: adding an item with the same key overwrites it.
- Delete one item: `store().delete(namespace, key)`; withdraw a lesson by setting status `rejected`.
- "Forget my data": `python -m marketmind.x4_cli memory-forget --company <name>` deletes all preferences and
  episodes of that company.
- Every put / delete / forget is written to the audit table (time, action, namespace, key, actor); the audit
  log does not copy the content.

## 5. Evidence for the review
- `python -m eval.memory.x4_memory_compare`: memory on vs off on the same briefs, measured by code
  (preference adherence, first-pass rate, repetition, cost, latency).
- Tests: `tests/test_x4_memory.py` (trimming, expiry, isolation, forget, approved-only lessons).

# Step 4 - Memory (minimum bar: Memory)

- `marketmind/x4_memory.py`: short-term trimming + long-term SQLite store with namespaces (preferences,
  episodes, lessons), expiry, delete, "forget company", audit log.
- Memory flows into the graph: the planner loads preferences, relevant approved lessons and recent
  campaigns; strategist and writers see them; **the critic enforces preferences in code**; an episode is saved
  only after an approved publish.
- `docs/memory_policy.md`: the one-page policy (what, when, who, how to correct/delete).
- `eval/memory/x4_memory_compare.py`: memory on vs off.
- `marketmind/x4_headless.py`: runs cases without a person for evaluation (uses LangGraph when installed).

## Try
    python -m marketmind.x4_cli memory-add --company moseta --kind must_include --text "Reply YES for a free consultation"
    python -m marketmind.x4_cli run --brief examples/brief_moseta.json --thread m1
    python -m marketmind.x4_cli memory-forget --company moseta
    python -m eval.memory.x4_memory_compare

Offline (fake model) comparison, plumbing check only:
| memory | preference_adherence | first_pass_rate | repeat_similarity |
|---|---|---|---|
| on | 1.0 | 1.0 | 0.103 |
| off | 0.0 | 1.0 | 0.117 |
Run it with the real model for the report.

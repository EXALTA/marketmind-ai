# MarketMind AI — Memory and Feedback Policy

## Purpose

MarketMind stores only human-reviewed feedback that can improve future campaign drafts. This is an application memory layer, not automatic model training.

## What is stored

- The raw user request, including fast typing, for traceability.
- The human-corrected meaning.
- The approved or rejected decision.
- The human-written lesson.
- The campaign source references used during the review.
- Timestamp and schema version.

## What guides future Qwen3 prompts

Only records with `human_approved: true` are written to `data_output/approved_lessons.jsonl` and loaded by `x4.py`.

Approved lessons guide style, safety and wording. They are not treated as factual evidence. Product facts must still come from the current knowledge base and retrieved source passages.

## What does not guide future prompts

- Rejected drafts.
- Unconfirmed claims.
- Unreviewed model output.
- API keys, passwords or secrets.
- Personal customer information unless there is a documented business need and access control.

Rejected records may remain in `data_output/feedback_records.jsonl` for audit and evaluation, but they are not used as examples.

## Correction and deletion

The human reviewer may correct or reject a lesson before approval. To delete a lesson, remove its JSONL record from `approved_lessons.jsonl` and regenerate future prompts. Keep an audit copy only when required by the project policy.

## Evaluation rule

Freeze the approved lesson set before a held-out evaluation run. Do not add lessons from held-out cases until the evaluation is complete.

## Human control

No feedback record publishes content, sends messages, changes a CRM record or performs an external action. All external actions remain disabled until a later approval-gate module is implemented.

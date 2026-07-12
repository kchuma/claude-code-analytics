---
description: Execute the next unchecked ROADMAP.md step under the step gate
---

Execute the next roadmap step, strictly following the step-gate workflow:

1. Read ROADMAP.md. Identify the FIRST step whose checkbox is `[ ]`.
   - If a step is marked `[~]`, STOP: report that it awaits human review and
     do nothing else.
   - If the step's phase depends on unapproved earlier steps, STOP and say so.
2. Restate the step's Goal, Deliverables, and every Acceptance criterion in
   your own words. If any criterion is ambiguous or seems wrongly scoped,
   STOP and raise it before writing code.
3. Consult the `telemetry-dataset` skill if the step touches data in any way.
4. Implement the step. Follow every rule in CLAUDE.md, especially: one shared
   ingestion module, typed casts at ingestion, DuckDB single writer,
   idempotency on log_event_id, no secrets committed.
5. Write and run the tests named in the step. Run the full backend test suite
   (`uv run pytest`) and linters (`ruff check`, `mypy`). All must pass.
6. Self-verify each Acceptance criterion. For criteria you can execute
   (row-count matches, double-run idempotency, corrupted-input handling),
   actually execute them and paste the evidence.
7. Mark the step `[~]` in ROADMAP.md. Do NOT mark `[x]`.
8. Append a draft entry to docs/AI_USAGE.md: what was built, what broke
   during this step, how it was fixed (honest, 3–6 lines).
9. Output a review summary for the human:
   - Step ID and goal
   - Files created/changed
   - Acceptance criteria: each with PASS + evidence, or NEEDS-HUMAN-CHECK
   - Problems hit and how they were solved
   - Open questions, if any
10. STOP. Do not begin the next step.

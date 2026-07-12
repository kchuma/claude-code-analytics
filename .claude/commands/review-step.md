---
description: Audit the step currently marked [~] against its acceptance criteria before human review
---

Audit the roadmap step currently marked `[~]` as if you were a skeptical
reviewer who did not write the code:

1. Read ROADMAP.md; find the `[~]` step. If none exists, STOP and say so.
2. Re-read the step's Acceptance criteria and the relevant CLAUDE.md rules.
3. For each criterion, verify from scratch — do not trust the previous
   session's claims:
   - Executable criteria: run them now (tests, double-ingest idempotency
     check, lint, build). Paste actual output.
   - Inspection criteria: open the relevant files and quote the evidence.
4. Additionally check, regardless of the step:
   - `uv run pytest` fully green, `ruff check` and `mypy` clean
   - no `.env`, credentials, or `data/output/` content staged or committed
   - no TODO/FIXME left in files touched by this step
   - README quick-start commands still valid if anything they touch changed
   - new architectural choices have an ADR; ADR statuses are honest
5. Produce a verdict per criterion: PASS / FAIL / NEEDS-HUMAN-CHECK, with
   evidence. Overall verdict: READY FOR REVIEW or NOT READY (with the exact
   gaps).
6. If NOT READY: list the minimal fixes, apply them only if they are clearly
   within the step's scope, then re-run this audit once. If the gaps exceed
   the step's scope, STOP and report — do not expand the step.
7. Do not modify ROADMAP.md checkboxes. The human decides.

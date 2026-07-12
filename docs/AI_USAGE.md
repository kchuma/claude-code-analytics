# AI-Assisted Development Log

An honest, per-step record of how this solution was built with a tuned Claude Code
agent: what was produced, what broke, and how it was fixed. The failure narrative
is a deliberate deliverable — see `CLAUDE.md`.

The agent setup itself (dataset skill, `/next-step` + `/review-step` commands,
protect-paths and lint hooks, `CLAUDE.md` rules, `ROADMAP.md` step gate) was
authored during planning, before implementation, and is committed under `.claude/`.

---

## Step 0.1 — Repository scaffold

**Built:** git repo initialized; monorepo skeleton per CLAUDE.md layout —
`backend/` (uv project, FastAPI dep, empty `app/{ingest,api,analytics,streaming}`
packages, one placeholder pytest), `frontend/` (Vite + React + TS strict + MUI +
ECharts + Vitest), `data/` (generator relocated in, `data/output/` gitignored),
`docs/adr/` template, `docs/AI_USAGE.md`, `.env.example` (commented per variable),
`.gitignore`, project `README.md`.

**Environment:** the machine lacked `uv`, Node, and Docker. Installed `uv`
(user-space) and Node LTS (via nvm) to satisfy the step's acceptance criteria;
Docker deferred to Phases 5–6 where it is first required.

**Problems / fixes:**
- uv resolved CPython 3.14 (from `>=3.12`); CLAUDE.md pins 3.12. Constrained to
  `>=3.12,<3.13` + `.python-version` so the environment is exactly 3.12.13.
- The current Vite `react-ts` template ships **React 19 + MUI 9** and dropped the
  explicit `"strict": true`, and uses **oxlint** not eslint. Re-added `strict:true`.
  Human approved React 19 + MUI 9 as the project stack (no ADR required);
  CLAUDE.md updated from "React 18" to reflect this.
- The `protect_paths`/`lint` hooks invoke `python3 .claude/hooks/...` by
  repo-root-relative path; running tool calls from `frontend/` broke hook
  resolution. Fixed: hook commands now use
  `"$CLAUDE_PROJECT_DIR/.claude/hooks/..."` so they resolve from any CWD.
  Also gitignored `.claude/settings.local.json` (local permissions, not a
  deliverable).

---

## Step 0.2 — Founding ADRs

**Built:** five Architecture Decision Records under `docs/adr/`, status `proposed`:
0001 DuckDB embedded OLAP (vs Postgres/Mongo/ClickHouse), 0002 classical ML only
(no PyTorch/TF), 0003 monorepo + single-command Compose, 0004 Redpanda streaming
(vs SSE-only; records the DuckDB single-writer consequence), 0005 one ingestion
module with two entrypoints. Each states context, options, decision, consequences.

**Problems / fixes:** none — documentation-only step. Kept each ADR to the four
required sections and cross-linked the DuckDB single-writer thread through
0001 → 0004 → 0005 so the constraint's origin and effects are traceable.

**Acceptance is human-only:** reviewer reads all five, retells each in two
sentences, and flips statuses `proposed` → `accepted`. Awaiting that review.

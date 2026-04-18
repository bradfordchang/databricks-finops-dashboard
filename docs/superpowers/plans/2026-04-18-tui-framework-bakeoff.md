# TUI Framework Bakeoff Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Autonomously build three prototype TUIs of the same scoped cost screen — Python/Textual, Go/Bubble Tea, Rust/Ratatui — then dispatch reviewer and synthesizer subagents to pick a winner. No user prompts between kickoff and final report.

**Architecture:** The executing agent is the orchestrator. Three phases run sequentially; within a phase, subagents run in parallel (single message, multiple `Agent` tool calls). Builders use `isolation: "worktree"`; reviewers `cd` into the pushed branches; synthesizer reads artifacts only.

**Tech Stack:** Python 3.10+ / Textual (reuses existing `databricks-sdk` integration), Go / Bubble Tea + Lip Gloss + `databricks-sdk-go`, Rust / Ratatui + Crossterm + `reqwest`/`serde`/`tokio`. Orchestration: `git worktree`, `Agent` tool, `tmux capture-pane` or `ptyprocess` for snapshots.

**Spec:** [docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md](../specs/2026-04-18-tui-framework-bakeoff-design.md)

**Working directory:** `/Users/bradford.chang/Devel/databricks-finops-dashboard`

**Live Databricks target:** profile `cds-analytics`, warehouse id `72ee91bd24dbb082` (name `databricks_account_team`).

**Main-branch invariant:** No implementation code lands on `main` as part of this plan. Each impl lives only on its branch (`tui/textual`, `tui/bubbletea`, `tui/ratatui`). Only plan, spec, review, and fixture files land on `main`. Integrating the winner is a separate follow-up project.

---

## Phase 0 — Orchestrator prep

Done on `main`. Everything here is a small, committable change.

### Task 1: Create the shared fallback fixture

Reviewers need this when live Databricks queries fail (spec §6). Builders use it for local testing. This is the single source of truth for "cost rows shaped like the real ones."

**Files:**
- Create: `tests/fixtures/bakeoff_cost_rows.json`

- [ ] **Step 1: Write the fixture**

Content (realistic shape; all three impls must consume this schema):

```json
{
  "group_by": "product",
  "time_range_days": 30,
  "generated_at": "2026-04-18T00:00:00Z",
  "rows": [
    {"key": "JOBS",              "current_cost": 12450.37, "previous_cost": 11200.10, "delta_pct":  11.16, "delta_abs":  1250.27},
    {"key": "SQL",               "current_cost":  8321.08, "previous_cost":  9110.55, "delta_pct":  -8.67, "delta_abs":  -789.47},
    {"key": "INTERACTIVE",       "current_cost":  5012.00, "previous_cost":  4800.00, "delta_pct":   4.42, "delta_abs":   212.00},
    {"key": "DLT",               "current_cost":  3220.44, "previous_cost":  2100.00, "delta_pct":  53.35, "delta_abs":  1120.44},
    {"key": "MODEL_SERVING",     "current_cost":   812.50, "previous_cost":   912.50, "delta_pct": -10.96, "delta_abs":  -100.00},
    {"key": "VECTOR_SEARCH",     "current_cost":   105.22, "previous_cost":     0.00, "delta_pct":   null, "delta_abs":   105.22}
  ],
  "details": {
    "JOBS":          [{"line_item": "job_id_1a", "cost": 4100.12}, {"line_item": "job_id_9b", "cost": 3020.00}, {"line_item": "job_id_x", "cost": 2200.25}, {"line_item": "job_id_z", "cost": 1880.00}, {"line_item": "job_id_q", "cost": 1250.00}],
    "SQL":           [{"line_item": "warehouse_main",    "cost": 5100.08}, {"line_item": "warehouse_bi",  "cost": 2221.00}, {"line_item": "warehouse_adhoc", "cost": 1000.00}],
    "INTERACTIVE":   [{"line_item": "cluster_adhoc_1",   "cost": 3012.00}, {"line_item": "cluster_platform","cost": 2000.00}],
    "DLT":           [{"line_item": "pipeline_core",     "cost": 2220.44}, {"line_item": "pipeline_cdc",  "cost": 1000.00}],
    "MODEL_SERVING": [{"line_item": "endpoint_llm",      "cost":  812.50}],
    "VECTOR_SEARCH": [{"line_item": "index_products",    "cost":  105.22}]
  }
}
```

Notes on schema (builder subagents must respect these):
- `delta_pct` may be `null` when previous is zero — all three impls must render "new" (not crash).
- `current_cost` and `previous_cost` are USD, two-decimal precision at the source; impls may display with their own formatting.
- `details` is keyed by the same `key` used in `rows` — exercise the detail-pane rendering.

- [ ] **Step 2: Verify the fixture parses as JSON**

Run: `python3 -c "import json; d = json.load(open('tests/fixtures/bakeoff_cost_rows.json')); assert len(d['rows']) == 6; print('ok')"`
Expected: `ok`

Note: `.gitignore` globs `*.json` but exempts `tests/**/*.json`, so this file will be tracked (see project memory).

- [ ] **Step 3: Commit**

```bash
git add tests/fixtures/bakeoff_cost_rows.json
git commit -m "Add shared fallback fixture for TUI bakeoff prototypes"
```

---

### Task 2: Pre-flight verification script

Before dispatching builders, verify the live target works and credentials are non-interactive. If this fails, the whole run falls back to fixture mode (spec §6).

**Files:**
- Create: `docs/superpowers/plans/bakeoff_preflight.py`

- [ ] **Step 1: Write the preflight script**

```python
"""Pre-flight check for the TUI bakeoff. Exits 0 if live Databricks is reachable,
1 if credentials are broken (fail the whole run), 2 if warehouse unreachable
(builders + reviewers fall back to fixture mode).
"""
import sys

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementParameterListItem


def main() -> int:
    try:
        w = WorkspaceClient(profile="cds-analytics")
    except Exception as e:
        print(f"credentials broken: {e}", file=sys.stderr)
        return 1

    warehouse_id = "72ee91bd24dbb082"
    try:
        resp = w.statement_execution.execute_statement(
            statement="SELECT 1 AS pre_warm",
            warehouse_id=warehouse_id,
            wait_timeout="50s",
        )
    except Exception as e:
        print(f"warehouse unreachable: {e}", file=sys.stderr)
        return 2

    state = resp.status.state.value if resp.status and resp.status.state else "UNKNOWN"
    print(f"pre-warm state: {state}")
    if state not in {"SUCCEEDED", "RUNNING", "PENDING"}:
        print("warehouse unexpected state", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Run it**

Run: `uv run python docs/superpowers/plans/bakeoff_preflight.py`
Expected: exit 0, stdout includes `pre-warm state: SUCCEEDED` (or RUNNING/PENDING).

If exit 1: stop — fix credentials before continuing, do NOT proceed with the bakeoff.
If exit 2: continue, but record in `bakeoff.log` that reviewers are in fixture-only mode.

- [ ] **Step 3: Commit**

```bash
git add docs/superpowers/plans/bakeoff_preflight.py
git commit -m "Add pre-flight check for TUI bakeoff"
```

---

### Task 3: Create the three branches and verify origin remote

Each builder subagent uses `isolation: "worktree"` with a pre-existing branch. We create the branches here so they're discoverable and so this task leaves a clean audit trail.

- [ ] **Step 0: Verify origin remote is reachable**

Run: `git remote get-url origin`
Expected: a URL (e.g., `git@github.com:bradfordchang/databricks-finops-dashboard.git`). If this errors, the builders' `git push` steps will fail — stop and fix before continuing.

Run: `git ls-remote --heads origin HEAD`
Expected: a SHA. This verifies the remote is not just configured but actually reachable/authenticated.

- [ ] **Step 1: Create branches from main, idempotently**

Run each (the `-f` makes this re-runnable if a prior run left branches behind):
```bash
git branch -f tui/textual main
git branch -f tui/bubbletea main
git branch -f tui/ratatui main
```

- [ ] **Step 2: Verify**

Run: `git branch --list 'tui/*'`
Expected (order may vary):
```
  tui/bubbletea
  tui/ratatui
  tui/textual
```

- [ ] **Step 3: Stay on main**

Run: `git status`
Expected: `On branch main` and `nothing to commit, working tree clean`.

No commit — branch creation is a local state change with no tree changes.

---

### Task 4: Create the orchestrator log

**Files:**
- Create: `docs/superpowers/reviews/bakeoff.log`

- [ ] **Step 1: Seed the log**

Write:
```
# TUI framework bakeoff log
# Format: ISO8601 timestamp | phase | event | notes
```

- [ ] **Step 2: Record Phase 0 complete**

Append:
```
2026-04-18T00:00:00Z | phase0 | complete | preflight ok, branches created
```

(Use the actual current timestamp when executing.)

- [ ] **Step 3: Commit**

```bash
git add docs/superpowers/reviews/bakeoff.log
git commit -m "Seed TUI bakeoff orchestrator log"
```

---

## Phase A — Builder subagents (parallel)

All three dispatched in a **single message** with three `Agent` tool calls. No user interaction between dispatch and barrier.

### Task 5: Dispatch three builder subagents in parallel

- [ ] **Step 1: Record Phase A start in the log**

Append to `docs/superpowers/reviews/bakeoff.log`:
```
<now> | phaseA | start | dispatching 3 builders
```
Commit: `git add docs/superpowers/reviews/bakeoff.log && git commit -m "Phase A start"`

- [ ] **Step 2: Dispatch three Agents in one message**

Send **one message** with three `Agent` tool calls. Use `isolation: "worktree"` on each so the three subagents get independent checkouts.

**Agent call 1 — Python/Textual builder:**
- `description`: "Build Textual TUI prototype"
- `subagent_type`: `general-purpose`
- `isolation`: `"worktree"`
- `prompt`: (full text below, verbatim)

```
You are a builder subagent for a TUI framework bakeoff. Your job: build a working Python/Textual prototype of the cost screen defined in the spec.

SPEC: /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md

Read the spec end-to-end before you start. Sections 2, 3, and 4.2 are binding on you.

BRANCH: tui/textual (already exists on main at task start; check it out in your worktree)

CODE LOCATION: databricks_finops_dashboard/tui/ (inside the existing Python package on your branch)

REUSE RULES:
- Reuse databricks_finops_dashboard/auth.py for WorkspaceClient construction (profile-based).
- Reuse databricks_finops_dashboard/sql_exec.py (SqlExecutor) for statement execution. Note the live-debug invariants in the code comments — do not bypass _await_terminal, do not pass raw dicts, treat status.state as a StatementState enum.
- Reuse databricks_finops_dashboard/pricing.py for the account_prices-then-list_prices fallback.
- Reuse the SQL templates under databricks_finops_dashboard/queries/ for cost by group-by.

REQUIREMENTS:
1. Textual app with:
   - Warehouse-picker modal on launch (lists warehouses from WorkspaceClient.warehouses.list), blocks until selection. Skip if --warehouse-id provided.
   - Cost table with columns: group key, current $, previous $, Δ %, Δ $. Sortable by column.
   - Keybindings: q quit, r refresh, g cycle group-by (product/workspace/sku), t cycle time-range (7/30/90), ↑↓ row focus, enter open/close detail pane.
   - Detail pane shows top 5 line items for focused row.
   - Loading, error, and empty states must all render without crashing.
2. Accept --profile and --warehouse-id flags.
3. Single entry point runnable via `uv run databricks-finops-tui` or equivalent. Wire it in pyproject.toml.
4. DEMO.md at package root explaining how to run.
5. If live queries fail, fall back to tests/fixtures/bakeoff_cost_rows.json. Detail pane uses the `details` dict from the fixture. Log "fallback to fixture" to stderr when this happens.
6. Cost totals must match within 1% or $1 against the Go and Rust impls when all three hit the same profile + warehouse + group-by + time-range. You can't verify this in isolation; the reviewer will.

SELF-VERIFY CHECKLIST (all must pass before you commit):
- `uv sync` succeeds.
- `uv run python -c "from databricks_finops_dashboard.tui.app import CostApp"` imports cleanly.
- Running the app against the fixture (no network) renders the warehouse picker (if no --warehouse-id) then the cost table without crashing.
- Pressing g, t, r, enter, q each produce the expected state change.
- A bogus --warehouse-id shows the error state, not a stack trace.

ABSOLUTE RULES:
- No interactive prompts. Every codepath must run non-interactively.
- Do not modify code outside databricks_finops_dashboard/tui/ or pyproject.toml's [project.scripts] entry.
- Commit your work to the tui/textual branch with descriptive messages.
- Push the branch: `git push -u origin tui/textual`.
- Return a one-paragraph status summary with the absolute worktree path so downstream can find your code.

If you hit a blocker you genuinely can't resolve in 2 retry attempts, commit what you have to the branch, return a failure summary listing what works and what doesn't, and stop. Do NOT ask the user anything.
```

**Agent call 2 — Go/Bubble Tea builder:**
- `description`: "Build Bubble Tea TUI prototype"
- `subagent_type`: `general-purpose`
- `isolation`: `"worktree"`
- `prompt`: (full text below)

```
You are a builder subagent for a TUI framework bakeoff. Your job: build a working Go/Bubble Tea prototype of the cost screen defined in the spec.

SPEC: /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md

Read the spec end-to-end before you start. Sections 2, 3, and 4.2 are binding on you.

BRANCH: tui/bubbletea

CODE LOCATION: tui-go/ at the worktree root. Self-contained Go module (go.mod, go.sum), no coupling to the Python package. Use Go 1.22+.

DEPENDENCIES:
- github.com/charmbracelet/bubbletea
- github.com/charmbracelet/lipgloss
- github.com/charmbracelet/bubbles (tables, textinput, lists)
- github.com/databricks/databricks-sdk-go (use `workspace.NewWithProfile("cds-analytics")` style construction)

REQUIREMENTS:
1. Bubble Tea app with identical user-facing behavior to the spec:
   - Warehouse picker modal on launch (list via databricks-sdk-go warehouses service). Skip if --warehouse-id.
   - Cost table: group key, current $, previous $, Δ %, Δ $. Sortable.
   - Keybindings: q, r, g, t, ↑↓, enter — same semantics as spec.
   - Detail pane showing top 5 line items for focused row.
   - Loading, error, empty states render without crashing.
2. SQL matches the Python app's cost queries. You may port the templates by reading databricks_finops_dashboard/queries/*.sql; preserve parameterized placeholders for time-range and group-by. Pricing fallback = account_prices preferred, list_prices fallback.
3. Accept --profile and --warehouse-id flags (use stdlib flag package).
4. Single binary target: `go build -o tui-go/tui-go ./cmd/tui-go` or equivalent. Document exact build command in DEMO.md.
5. DEMO.md at tui-go/ root.
6. If live query fails, fall back to tests/fixtures/bakeoff_cost_rows.json. The fixture lives at the worktree root, so from inside tui-go/ the relative path is `../tests/fixtures/bakeoff_cost_rows.json`; from a binary invoked at the worktree root it is `./tests/fixtures/bakeoff_cost_rows.json`. Accept `--fixture <path>` to override. Log "fallback to fixture" to stderr when triggered.

SELF-VERIFY CHECKLIST:
- `go vet ./...` clean.
- `go build ./...` succeeds.
- Binary launches, warehouse picker renders (or is skipped with --warehouse-id), cost table renders from fixture without network.
- All keybindings produce the expected state change.
- Bogus --warehouse-id → error state, not a panic.

ABSOLUTE RULES:
- No interactive prompts. Non-interactive execution only.
- Do not modify code outside tui-go/ (you may touch README.md to add a link if desired).
- Commit to tui/bubbletea branch, push: `git push -u origin tui/bubbletea`.
- Return a one-paragraph status summary with absolute worktree path.

If blocked after 2 retries, commit partial work, return a failure summary, stop. No user prompts.
```

**Agent call 3 — Rust/Ratatui builder:**
- `description`: "Build Ratatui TUI prototype"
- `subagent_type`: `general-purpose`
- `isolation`: `"worktree"`
- `prompt`: (full text below)

```
You are a builder subagent for a TUI framework bakeoff. Your job: build a working Rust/Ratatui prototype of the cost screen defined in the spec.

SPEC: /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md

Read the spec end-to-end. Sections 2, 3, and 4.2 are binding.

BRANCH: tui/ratatui

CODE LOCATION: tui-rs/ at worktree root. Self-contained Cargo project (Cargo.toml, Cargo.lock), no coupling to the Python package. Use Rust stable (2021 edition).

DEPENDENCIES (target these in Cargo.toml):
- ratatui = "0.26" (or newer stable)
- crossterm = "0.27"
- tokio = { version = "1", features = ["full"] }
- reqwest = { version = "0.12", features = ["json", "rustls-tls"] }
- serde = { version = "1", features = ["derive"] }
- serde_json = "1"
- clap = { version = "4", features = ["derive"] }
- anyhow = "1"

DATABRICKS DATA LAYER (no first-party SDK, roll your own):
- Parse ~/.databrickscfg for the [cds-analytics] profile: read `host` and `token`.
- Call POST {host}/api/2.0/sql/statements with body {"statement": "...", "warehouse_id": "...", "wait_timeout": "50s", "parameters": [...]} and Authorization: Bearer {token}.
- Poll GET {host}/api/2.0/sql/statements/{id} until status.state is a terminal (SUCCEEDED, FAILED, CANCELED, CLOSED).
- Extract the data_array from result.data_array.
- Port the SQL from databricks_finops_dashboard/queries/*.sql; preserve placeholders and pricing fallback (account_prices preferred).

REQUIREMENTS:
1. Ratatui app with identical user-facing behavior to the spec:
   - Warehouse picker modal on launch (GET /api/2.0/sql/warehouses). Skip if --warehouse-id.
   - Cost table: group key, current $, previous $, Δ %, Δ $. Sortable.
   - Keybindings: q, r, g, t, ↑↓, enter — same semantics as spec.
   - Detail pane showing top 5 line items.
   - Loading, error, empty states render without crashing.
2. Accept --profile and --warehouse-id flags via clap.
3. Single release binary: `cargo build --release` produces tui-rs/target/release/tui-rs. Document in DEMO.md.
4. DEMO.md at tui-rs/ root.
5. If the SDK layer errors, fall back to tests/fixtures/bakeoff_cost_rows.json. The fixture lives at the worktree root, so from inside tui-rs/ the relative path is `../tests/fixtures/bakeoff_cost_rows.json`; from a binary invoked at the worktree root it is `./tests/fixtures/bakeoff_cost_rows.json`. Accept `--fixture <path>` to override. Log "fallback to fixture" to stderr when triggered.

SELF-VERIFY CHECKLIST:
- `cargo check` clean.
- `cargo clippy -- -D warnings` passes (or explicit #[allow] with justification).
- `cargo build --release` succeeds.
- Release binary launches, renders warehouse picker (or skips), renders cost table from fixture without network.
- All keybindings produce expected state changes.
- Bogus --warehouse-id → error state, not a panic.

ABSOLUTE RULES:
- No interactive prompts. Non-interactive only.
- Do not modify code outside tui-rs/.
- Commit to tui/ratatui branch, push: `git push -u origin tui/ratatui`.
- Return a one-paragraph status summary with absolute worktree path.

If blocked after 2 retries, commit partial work, return failure summary, stop.
```

- [ ] **Step 3: Wait for all three to return**

Three `Agent` tool calls in a single message all return before the message response completes — the barrier is automatic. Each returns a summary including its worktree path.

- [ ] **Step 4: Record builder results in the log**

Append for each builder:
```
<now> | phaseA | builder_done | <framework>: <success|partial|fail>, worktree=<path>
```

---

### Task 6: Verify builder outputs

- [ ] **Step 1: Verify all three branches have commits diverging from main**

Run for each branch:
```bash
git log main..tui/textual --oneline
git log main..tui/bubbletea --oneline
git log main..tui/ratatui --oneline
```
Expected: each shows ≥1 commit.

If any branch is empty, flag that impl as disqualified in Phase B dispatch (don't send a reviewer for it; pass a "disqualified: no code produced" record to the synthesizer).

- [ ] **Step 2: Verify worktree paths returned by builders**

Each builder returned an absolute path. Sanity-check each exists and contains the expected artifact:

```bash
test -f <textual-worktree>/databricks_finops_dashboard/tui/app.py || echo "textual missing"
test -f <bubbletea-worktree>/tui-go/go.mod || echo "bubbletea missing"
test -f <ratatui-worktree>/tui-rs/Cargo.toml || echo "ratatui missing"
```

- [ ] **Step 3: Record verification in the log**

Append `<now> | phaseA | verified | <summary>`. Commit the log.

---

## Phase B — Reviewer subagents (parallel)

### Task 7: Pre-warm the warehouse

Spec §4.4 — removes cold-start from reviewers' time-to-first-paint measurements.

- [ ] **Step 1: Run the preflight again**

Run: `uv run python docs/superpowers/plans/bakeoff_preflight.py`

Three possible outcomes:
- **Exit 0:** warehouse is warm, reviewers proceed in live mode.
- **Exit 1 (credentials broken):** This is a hard failure. Append `<now> | phaseB | prewarm_fail | credentials` to the log, commit, and jump to Task 11 with a failure summary. Do not dispatch reviewers.
- **Exit 2 (warehouse unreachable):** Not a hard failure. Append `<now> | phaseB | prewarm | fixture-only: <reason>` to the log and set a local variable `FIXTURE_ONLY=true`. In Task 8, prepend this line to each reviewer prompt: `OVERRIDE: warehouse is unreachable — use the fixture at tests/fixtures/bakeoff_cost_rows.json for all data, and note 'tested on fixtures, not live' in every axis's evidence.`

- [ ] **Step 2: Record in the log**

Append `<now> | phaseB | prewarm | <state>` (state = `live` / `fixture-only` / `failed`) and commit.

---

### Task 8: Dispatch three reviewer subagents in parallel

Same pattern as Task 5: one message, three `Agent` calls, no isolation (reviewers need to read the pushed branches).

- [ ] **Step 1: Record Phase B start**

Append `<now> | phaseB | start | dispatching 3 reviewers` to the log. Commit.

- [ ] **Step 2: Dispatch three Agents in one message**

Use a fresh worktree per reviewer (check out the target branch). Don't reuse the builder's worktree — we want an independent clone to catch missing files.

**Reviewer prompt template** (applies to each; substitute `<FRAMEWORK>`, `<BRANCH>`, `<BUILD_CMD>`, `<RUN_CMD>`, `<CODE_DIR>` per impl):

```
You are a reviewer subagent for a TUI framework bakeoff. Your job: independently evaluate one implementation against the 5-axis rubric and produce a review document.

SPEC: /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md
REVIEW RUBRIC: spec §5.
FRAMEWORK UNDER REVIEW: <FRAMEWORK>
BRANCH: <BRANCH>
CODE DIR WITHIN WORKTREE: <CODE_DIR>
BUILD COMMAND: <BUILD_CMD>
RUN COMMAND: <RUN_CMD>
LIVE DATABRICKS: profile cds-analytics, warehouse id 72ee91bd24dbb082.

STEP 1 — CHECKOUT:
Clean up any stale worktree from a prior run, then create a fresh one:
```
git worktree remove --force /tmp/bakeoff-review-<FRAMEWORK> 2>/dev/null || true
git worktree add /tmp/bakeoff-review-<FRAMEWORK> <BRANCH>
```
cd into it. Verify HEAD matches the branch tip.

STEP 2 — RED TEAM (mandatory, do this BEFORE scoring):
Read the impl code thoroughly. Identify three concrete things you dislike — real issues, not nits. Write them down. These go in the "Three things I dislike" section of the review verbatim.

STEP 3 — BUILD:
Run <BUILD_CMD>. Capture stdout+stderr to the review's Build log section.
If build fails: mark UX quality NE, Dev velocity NE, Distribution=1. Proceed to steps 4-5 with NE flags. Do not retry builds more than once.

STEP 4 — RUN + CAPTURE (only if build succeeded):
Run the impl against live Databricks (profile cds-analytics, warehouse 72ee91bd24dbb082). Measure time-to-first-paint precisely per spec §5.1: from the enter keypress confirming warehouse selection to the first fully populated cost-table frame. Report seconds to one decimal.

Capture SEVEN text-buffer snapshots using `tmux capture-pane -p` against a tmux session running the TUI, or `ptyprocess` / `script` against a headless PTY. Save under /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/reviews/captures/<FRAMEWORK>/:
- warehouse-picker.txt — modal visible, before selection
- post-load.txt — cost table rendered after first query
- detail-open.txt — detail pane visible for the focused row
- group-by-toggled.txt — after one g keypress
- time-range-toggled.txt — after one t keypress
- empty.txt — empty-result state (force by selecting a group-by with no data, or by using the fixture with a filter)
- error.txt — error state (force by passing a bogus --warehouse-id like `--warehouse-id=invalid`)

If the warehouse is unreachable, use the fixture at tests/fixtures/bakeoff_cost_rows.json and note "tested on fixtures, not live" in the UX evidence.

STEP 5 — SCORE:
Score each axis 1–5 or NE per the rubric (spec §5.1). Distribution of 1 is reserved for "would not install this" / "broken install story." Write the review to:
/Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/reviews/2026-04-18-<FRAMEWORK>-review.md

Use the exact template from spec §5.2. Compute the weighted total yourself using the re-normalization formula from spec §5.5. Any NE axis must cite the reason in its Evidence paragraph.

STEP 6 — DO NOT COMMIT:
Write the review file and the seven capture files directly to the paths above on disk. DO NOT run `git add` or `git commit` — three reviewers running in parallel committing to the same checkout would race. The orchestrator commits all review artifacts in a single commit during Task 9.

ABSOLUTE RULES:
- No interactive prompts.
- Do not modify the impl code — you are evaluating it, not fixing it.
- Do not read the other two reviews — your evaluation must be independent.
- Do not run any `git commit` command. Write files only.
- Return a one-paragraph status summary with your final weighted total.
```

**Reviewer substitutions:**

| Reviewer | FRAMEWORK | BRANCH | CODE_DIR | BUILD_CMD | RUN_CMD |
|----------|-----------|--------|----------|-----------|---------|
| 1 | textual | tui/textual | `.` (repo root) | `uv sync` | `uv run databricks-finops-tui --profile cds-analytics` |
| 2 | bubbletea | tui/bubbletea | `tui-go/` | `cd tui-go && go build -o tui-go ./...` | `./tui-go/tui-go --profile cds-analytics` |
| 3 | ratatui | tui/ratatui | `tui-rs/` | `cd tui-rs && cargo build --release` | `./tui-rs/target/release/tui-rs --profile cds-analytics` |

- [ ] **Step 3: Wait for all three reviewer Agent calls to return**

- [ ] **Step 4: Record reviewer completion in the log**

Append per reviewer: `<now> | phaseB | reviewer_done | <framework>: total=<re-normalized> evaluable=<n>/5`

---

### Task 9: Verify reviewer outputs

- [ ] **Step 1: Verify three review files exist**

```bash
ls docs/superpowers/reviews/2026-04-18-textual-review.md
ls docs/superpowers/reviews/2026-04-18-bubbletea-review.md
ls docs/superpowers/reviews/2026-04-18-ratatui-review.md
```

If any is missing: the reviewer failed. Record in log, proceed to synthesizer with the two that succeeded; synthesizer will handle DQ per spec §5.5.

- [ ] **Step 2: Verify each review has seven captures**

```bash
for fw in textual bubbletea ratatui; do
  ls docs/superpowers/reviews/captures/$fw/ 2>/dev/null | wc -l
done
```
Expected: each prints 7. If any prints fewer, the reviewer didn't capture everything — note it; not fatal.

- [ ] **Step 3: Commit all review artifacts in one commit**

Reviewers write files only (per the prompt); the orchestrator commits now. Run:
```bash
git add docs/superpowers/reviews/
git commit -m "Add all three TUI bakeoff reviews and captures"
```
Expected: single commit containing the three `*-review.md` files and all files under `captures/<framework>/`. If `git status` shows nothing to commit, all three reviewers failed to produce files — record in log and skip to Task 10 with no-viable-winner as the likely synthesizer outcome.

---

## Phase C — Synthesizer

### Task 10: Dispatch the synthesizer subagent

One `Agent` call, no parallelism.

- [ ] **Step 1: Record Phase C start**

Append `<now> | phaseC | start | dispatching synthesizer` to the log. Commit.

- [ ] **Step 2: Dispatch synthesizer**

- `description`: "Synthesize TUI bakeoff winner"
- `subagent_type`: `general-purpose`
- No isolation.
- `prompt`:

```
You are the synthesizer for a TUI framework bakeoff. You read three reviews, pick a winner per the rubric, and write the final report. You do NOT build, run, or read source code of the impls.

SPEC: /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md (sections 5.4, 5.5, 6 are binding).

REVIEWS:
- /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/reviews/2026-04-18-textual-review.md
- /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/reviews/2026-04-18-bubbletea-review.md
- /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/reviews/2026-04-18-ratatui-review.md

If any is missing: read the bakeoff.log to learn why. Treat as DQ per spec §5.5.

YOUR TASK:
1. Read all three reviews.
2. Recompute re-normalized totals from the per-axis scores to verify the reviewers' math. Record mismatches.
3. Apply spec §5.5 disqualification: any impl with <3 evaluable axes is disqualified. If ≥2 are DQd, write a "no viable winner" report per spec §6.
4. Pick the winner: highest re-normalized total. Ties broken by UX quality, then Maintainability.
5. Write /Users/bradford.chang/Devel/databricks-finops-dashboard/docs/superpowers/reviews/2026-04-18-tui-bakeoff-result.md with:
   - Winner + weighted totals table for all three (showing evaluable/5 where partial).
   - Rationale paragraph per axis where the winner is ahead.
   - "Why not X" paragraph per loser/DQ'd impl.
   - Links to the three source reviews.
   - Links to each impl's post-load.txt and detail-open.txt snapshots (the two most informative).
   - If you had to recompute any totals, call that out explicitly.

COMMIT when done:
git add docs/superpowers/reviews/2026-04-18-tui-bakeoff-result.md
git commit -m "Add TUI bakeoff winner report"

Return a one-paragraph summary naming the winner and the decisive axis. No interactive prompts.
```

- [ ] **Step 3: Wait for synthesizer return**

- [ ] **Step 4: Verify winner report exists**

Run: `ls docs/superpowers/reviews/2026-04-18-tui-bakeoff-result.md`
Expected: file exists.

- [ ] **Step 5: Record Phase C complete**

Append `<now> | phaseC | complete | winner=<framework>` to the log. Commit.

---

## Phase D — Close out

### Task 11: Surface the result to the user

- [ ] **Step 1: Read the winner report**

Read `docs/superpowers/reviews/2026-04-18-tui-bakeoff-result.md` fully so you can summarize accurately.

- [ ] **Step 2: Summarize to the user in ≤100 words**

State: winner framework, weighted total, the decisive axis, and the path to the full report. Link the three review files and the snapshot dirs. That is the handoff — the user decides next steps (integrate winner, run a second round, etc.).

- [ ] **Step 3: Verify all artifacts are committed**

```bash
git status
```
Expected: working tree clean on main. If not, commit remaining artifacts with message `Add final TUI bakeoff artifacts`.

- [ ] **Step 4: Final log entry**

Append `<now> | bakeoff | complete | winner=<framework>` to the log. Commit.

---

## Rollback / cleanup (out of plan — for reference only)

If the user wants to abandon the bakeoff after the fact:
- `git branch -D tui/textual tui/bubbletea tui/ratatui` (force, since they're not merged anywhere)
- `rm -rf docs/superpowers/reviews/` (if they want the artifacts gone)
- The plan, spec, and fixture stay on main as history.

---

## Notes for the executing agent

- **Parallelism is load-bearing.** Builders run simultaneously; reviewers run simultaneously. If you serialize them you'll waste hours of wall time. Use one message with three `Agent` tool calls per phase.
- **Each Agent call is self-contained.** The subagent has no conversation history from you. The prompts above are full — do not shorten them.
- **Do not prompt the user between kickoff and Task 11.** Spec §4 explicitly requires autonomous execution. If you hit a hard blocker (credentials broken, all three builders fail), write a failure summary to the log and surface it in Task 11 instead of interrupting.
- **Use the log as durable state.** If the run is interrupted, the log tells you which phase completed and where to resume.

# TUI framework bakeoff — design

Status: approved by user 2026-04-18, pending spec review.

## 1. Goal

Pick the TUI framework databricks-finops-dashboard should adopt by building three scoped prototypes — one in Python (Textual), one in Go (Bubble Tea), one in Rust (Ratatui) — and scoring each with autonomous reviewer subagents. The bakeoff itself is the decision process; no framework is chosen before the bakeoff runs.

The exercise must run end to end with no user interaction between kickoff and final winner report.

## 2. Scope of each prototype

Each implementation renders the same single interactive screen — not full feature parity with the existing CLI. The screen is designed to exercise the things that differ between TUI frameworks (layout, state, async data, keybindings, modals), not re-test the SDK or SQL.

### 2.1 Screen requirements

- **Warehouse picker** (modal on launch) — lists available SQL warehouses for the current profile, user selects one before anything else renders. `--warehouse-id` flag skips the picker.
- **Cost table** — sortable, filterable. Columns: group key, current-period $, previous-period $, Δ %, Δ $.
- **Group-by toggle** — cycles product / workspace / sku via a keybinding. Re-runs the query.
- **Time-range picker** — cycles 7 / 30 / 90 days via a keybinding. Re-runs the query.
- **Detail pane** — on row focus, shows top 5 line items for the focused group key.
- **Refresh** — keybinding re-runs the current query.
- **States** — loading, error, empty must all be reachable and render correctly.

### 2.2 Shared keybindings (all three impls)

| Key | Action |
|-----|--------|
| `q` | quit |
| `r` | refresh |
| `g` | cycle group-by |
| `t` | cycle time-range |
| `↑` / `↓` | move row focus |
| `enter` | open / close detail pane |

### 2.3 Shared CLI surface

All three accept `--profile <name>` and `--warehouse-id <id>` (optional; skips picker). No other flags. Single-binary (or `uv run`-equivalent) entry point.

### 2.4 Data source

- `system.billing.usage` + pricing fallback: prefer `system.billing.account_prices`, fall back to `system.billing.list_prices`. This matches the existing Python app's pricing logic — all three impls must replicate it.
- Queries mirror the current `cost` subcommand's SQL (see `databricks_finops_dashboard/queries/`).
- Cost row totals must agree across the three impls when pointed at the same profile + warehouse + group-by + time-range. **Agreement tolerance:** current and previous period totals per row must match within 1% or $1, whichever is larger. Differences outside that band indicate a real bug (wrong pricing table, wrong time-window math) and disqualify the prototype from the bakeoff until fixed.

## 3. Implementations

| Language | Framework | Databricks data layer | Branch | Code location within its worktree |
|----------|-----------|-----------------------|--------|-----------------------------------|
| Python | Textual | `databricks-sdk` (reuses existing `SqlExecutor`, `auth`, `pricing` modules) | `tui/textual` | `databricks_finops_dashboard/tui/` (inside the existing Python package) |
| Go | Bubble Tea + Lip Gloss | `databricks-sdk-go` Statement Execution | `tui/bubbletea` | `tui-go/` at the worktree root, self-contained `go.mod` |
| Rust | Ratatui + Crossterm | hand-rolled `reqwest` + `serde` against Statement Execution API | `tui/ratatui` | `tui-rs/` at the worktree root, self-contained `Cargo.toml` |

Each branch lives in its own `git worktree` checkout. "Worktree root" means the root of that checkout (not the root of the main repo checkout). The Go and Rust directories appear at the top level of the worktree and are fully self-contained — a reviewer subagent `cd`s into `tui-go/` or `tui-rs/` and everything it needs is there. The Python impl extends the existing package in-place on its branch; the reviewer `cd`s into the worktree root and runs it via `uv run`.

Rationale for Rust data layer: no first-party Databricks SDK exists in Rust. Shelling out to the Python CLI would unfairly make the Rust impl look lean and hide async/error-handling patterns the reviewer needs to evaluate. Direct REST against Statement Execution API is ~200 LoC and gives the reviewer something real to score.

Each impl must ship:
- A working build that produces a runnable artifact (`uv run`, `go build`, `cargo build --release`).
- A `DEMO.md` in the impl's root describing how to run it.

## 4. Autonomous orchestration

One user trigger kicks off the whole flow. No further prompts until the synthesizer writes the final report.

### 4.1 Phase sequence

```
kickoff
  ↓
create 3 git worktrees on branches tui/textual, tui/bubbletea, tui/ratatui
  ↓
PHASE A — 3 builder subagents in parallel (single message, 3 Agent calls)
  Python/Textual    Go/BubbleTea    Rust/Ratatui
  each: scaffold → implement → build → self-test → commit → push
  ↓ (barrier: wait for all three)
PHASE B — 3 reviewer subagents in parallel (single message, 3 Agent calls)
  each: pull worktree → build → run live → capture → score → write review.md
  ↓ (barrier: wait for all three)
PHASE C — 1 synthesizer subagent
  reads 3 reviews → computes weighted totals → writes winner report
  ↓
user sees final report
```

Each builder Agent call uses `isolation: "worktree"` so branches diverge cleanly. Reviewers don't use isolation — they need to read the actual committed branch and run it.

### 4.2 Builder subagent briefing

Every builder subagent is dispatched with:
- The full spec doc (sections 1–3).
- Pointers to reference code: existing `databricks_finops_dashboard/queries/` for SQL, `sql_exec.py` for the PENDING-state polling pattern, `pricing.py` for the account_prices fallback.
- A **build-and-self-verify checklist**: artifact builds, TUI launches, warehouse picker renders, cost view renders, all keybindings respond, empty state doesn't crash, error state doesn't crash.
- Explicit ban on interactive prompts. All execution must be non-interactive.
- Commit at the end of work, push the branch, return a one-paragraph status message.

### 4.3 Reviewer subagent briefing

Each reviewer is dispatched with:
- The path to one worktree.
- The 5-axis rubric with weights (section 5).
- Explicit red-team instruction: "Before scoring, find three concrete things you dislike about this implementation."
- Live Databricks credentials: profile `cds-analytics`, warehouse id `72ee91bd24dbb082` (warehouse name `databricks_account_team`).
- Output location: `docs/superpowers/reviews/2026-04-18-<framework>-review.md`.
- Capture output location: `docs/superpowers/reviews/captures/<framework>/`.

### 4.4 Warehouse pre-warm

Before Phase B (reviewers) is dispatched, the orchestrator fires a `SELECT 1` through the Databricks SDK against warehouse `72ee91bd24dbb082` to trigger auto-start. This removes cold-start latency (typically 30–60 seconds) from the reviewers' time-to-first-paint measurements. Without this, all three reviewers would observe the same cold-start cost on their first query and the UX-quality axis would measure warehouse spin-up rather than framework performance.

If the pre-warm itself fails (warehouse unavailable, credentials broken), the orchestrator skips Phase B's live requirement and instructs each reviewer to use the bundled fixture (per section 6) — no user prompt.

### 4.5 Synthesizer subagent briefing

- Paths to the three review docs.
- Weight formula (section 5).
- Tie-break order: UX quality score, then maintainability.
- Output: `docs/superpowers/reviews/2026-04-18-tui-bakeoff-result.md`, containing winner, weighted totals, rationale, and links to all three source reviews.
- Synthesizer does not build or run anything — it only reads and synthesizes.
- Partial-rubric handling is in section 5.5; synthesizer must use re-normalized totals, not raw ones, when comparing.

### 4.6 Parallelism

Within each phase, all Agent calls are issued in a single message (parallel execution). Phase barriers are natural — the orchestrator waits for all N Agent calls in a message to return before issuing the next phase's message.

## 5. Review rubric

### 5.1 Axes and weights

| Axis | Weight | What reviewer evaluates |
|------|--------|------------------------|
| Maintainability | 25% | LoC, readability, how obvious adding a second screen would be |
| UX quality | 25% | Keybinding feel, time to first paint, responsiveness, polish |
| Ecosystem fit | 20% | Databricks SDK maturity, widget library breadth, docs quality |
| Dev velocity | 15% | Ratio of scaffolding to real logic, error messages, iteration speed |
| Distribution | 15% | End-user install story (single binary? pipx? cargo install?) |

**Time-to-first-paint** is defined precisely: elapsed wall time from the moment the user presses `enter` to confirm warehouse selection in the picker modal, to the moment the first fully populated cost-table frame is rendered. This excludes process start and warehouse cold-start (see section 4.4 pre-warm), so it measures the framework's event-loop and query-orchestration latency rather than Databricks spin-up. Reviewers time this manually with a stopwatch and report in seconds to one decimal.

### 5.2 Review document template

Each reviewer writes `docs/superpowers/reviews/2026-04-18-<framework>-review.md` with this exact structure:

```markdown
# <framework> review

## Scores
| Axis | Score (1-5 or NE) | Weight |
|------|-------------------|--------|
| Maintainability | _ | 25% |
| UX quality      | _ | 25% |
| Ecosystem fit   | _ | 20% |
| Dev velocity    | _ | 15% |
| Distribution    | _ | 15% |

**Weighted total (re-normalized over evaluable axes):** _ / 5.00

Any `NE` axis must cite the reason in the Evidence section (e.g., "Build failed at step X; could not evaluate UX").

## Three things I dislike about this impl
1. ...
2. ...
3. ...

## Evidence
### Maintainability
<paragraph citing file:line counts, concrete patterns>
### UX quality
<paragraph; must include: time to first paint, keybinding latency observations>
### Ecosystem fit
<paragraph>
### Dev velocity
<paragraph>
### Distribution
<paragraph>

## Build log
<paste of build + run output>

## Captures
Text-buffer snapshots only (no asciinema — subagents lack a PTY):
- `captures/<framework>/warehouse-picker.txt`
- `captures/<framework>/post-load.txt`
- `captures/<framework>/detail-open.txt`
- `captures/<framework>/group-by-toggled.txt`
- `captures/<framework>/time-range-toggled.txt`
- `captures/<framework>/empty.txt`
- `captures/<framework>/error.txt`
```

### 5.3 Capture format

Subagents do not have a real PTY, so asciinema recording is not used. Reviewers capture text-buffer snapshots only, via `tmux capture-pane -p` or equivalent against a headless pty (`script`, `ptyprocess`, etc.). Required snapshots, one per key state:
- `warehouse-picker.txt` — modal visible, before selection
- `post-load.txt` — cost table rendered after first query
- `detail-open.txt` — detail pane visible for the focused row
- `group-by-toggled.txt` — after one `g` keypress (different grouping from `post-load.txt`)
- `time-range-toggled.txt` — after one `t` keypress (different range from `post-load.txt`)
- `empty.txt` — empty-result state
- `error.txt` — error state (force by passing a bogus `--warehouse-id`)

### 5.4 Synthesizer output

`docs/superpowers/reviews/2026-04-18-tui-bakeoff-result.md`:
- Winner framework and weighted totals table for all three (re-normalized totals per section 5.5 where applicable).
- One-paragraph rationale per axis where the winner is ahead.
- One-paragraph "why not the others" per loser.
- Links to all three source reviews.
- Links to the key text snapshots from each review.

### 5.5 Partial-rubric handling

When a reviewer cannot evaluate an axis — the most common case is "cannot build the impl," which blocks Distribution + UX quality + Dev velocity scoring — the reviewer marks each unevaluable axis as `NE` (not evaluable) and provides evidence for why. The weighted total is then **re-normalized over the evaluable axes only**:

```
re_normalized_total = Σ(score_i × weight_i for evaluable i) / Σ(weight_i for evaluable i)
```

So a reviewer that could only evaluate Maintainability (25%) and Ecosystem fit (20%) at scores 4 and 5 gets re-normalized total `(4×0.25 + 5×0.20) / (0.25 + 0.20) = 4.44`, directly comparable on the same 1.00–5.00 scale as a full-rubric total.

**Disqualification threshold:** any impl with fewer than 3 of the 5 axes evaluable is disqualified — the comparison is no longer meaningful. A disqualified impl appears in the synthesizer report with its partial score and the reason, but is not eligible to win. If two or more impls are disqualified, the synthesizer writes a "no viable winner" report (per section 6).

## 6. Failure handling (no user prompt)

| Failure | Handling |
|---------|----------|
| Builder code doesn't compile | Subagent retries up to 2x using its own error logs. If still broken, commits broken state, reports failure in its return message. |
| Live Databricks query fails (creds, warehouse not running) | Builder falls back to a JSON fixture of sample cost rows (checked into repo under `tests/fixtures/`). TUI still runs. Reviewer notes "tested on fixtures, not live." |
| Reviewer can't build the impl | Review scores Distribution=1, marks UX quality / Dev velocity `NE` with failure evidence. Partial total re-normalized per section 5.5. If fewer than 3 axes are evaluable, the impl is disqualified per section 5.5. |
| All three builders fail | Synthesizer writes "no viable winner" report with failure summary and next-step recommendations. User decides whether to retry. |
| Two or more impls disqualified (section 5.5) | Synthesizer writes "no viable winner" report even if one impl produced a full score — comparison is no longer meaningful. |
| Reviewer bias toward assigned framework | Mitigated by the "three things I dislike" red-team section being mandatory. No cross-reviewer calibration — each reviewer sees only one impl. |

Orchestrator logs phase start/end timestamps to `docs/superpowers/reviews/bakeoff.log` for wall-time audit.

## 7. Out of scope

- Any feature beyond the single cost screen (no trend, audit, configure equivalents).
- Production-grade error handling, retries, observability.
- CI / release pipelines for any of the three impls.
- Final integration of the winner into main — that's a separate follow-up project.
- Cross-reviewer calibration or bias-correction beyond the red-team prompt.

## 8. Review advisories explicitly declined

Surfaced by the spec reviewer on 2026-04-18 and consciously not patched; noted here so they aren't re-raised during implementation.

- **"Can't build" scoring could look respectable under re-normalization** — a broken impl scoring NE/NE/4/5/1 re-normalizes to 3.58. Could auto-disqualify on build failure instead. Declined: keep re-normalization uniform; the synthesizer's rationale text is expected to surface "this impl didn't build" plainly regardless of the numeric total.
- **Pre-warm SELECT 1 has no timeout** — indefinite hang could block orchestrator. Declined: the orchestrator's outer timeout handling is implementation detail for the plan, not the spec.
- **Stopwatch jitter on time-to-first-paint** — ~200ms human-timing jitter. Declined: accepted as noise given UX-quality is weighted at 25% with other sub-criteria; reviewers are not to over-interpret sub-500ms deltas.

## 9. Done means

- Three working prototype builds on three branches.
- Three review documents with complete scores, evidence, and text snapshots.
- One winner report at `docs/superpowers/reviews/2026-04-18-tui-bakeoff-result.md`.
- `bakeoff.log` capturing wall-time for each phase.
- All of the above committed; user has not been prompted since kickoff.

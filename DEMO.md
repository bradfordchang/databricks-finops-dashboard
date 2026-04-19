# Textual TUI prototype — DEMO

Single-screen Textual prototype of the cost view, built for the TUI framework
bakeoff (see `docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md`).

## Install and run

```bash
# From the root of this worktree (tui/textual branch):
uv sync

# Launch with the warehouse picker:
uv run databricks-finops-tui --profile <your-databricks-cli-profile>

# Or skip the picker by providing a warehouse id directly:
uv run databricks-finops-tui --profile cds-analytics --warehouse-id 72ee91bd24dbb082
```

## What you see

- **On launch** — if `--warehouse-id` is not provided, a modal appears listing
  every SQL warehouse the profile can see. Use arrow keys or the mouse to pick
  one and press `enter` to confirm. `esc` or `q` quits.
- **Cost table** — columns: group key, current-period $, previous-period $,
  Δ %, Δ $. Rows sorted by current $ descending by default. Click any column
  header to sort by that column.
- **Detail pane** — press `enter` on a focused row to open a side panel with
  the top 5 line-item breakdown for that key. Press `enter` again to close.
- **States** — loading, error, and empty all render as in-place messages; the
  app never shows a stack trace to the user.

## Keybindings

| Key       | Action                               |
|-----------|--------------------------------------|
| `q`       | quit                                 |
| `r`       | refresh the current query            |
| `g`       | cycle group-by (product → workspace → sku) |
| `t`       | cycle time range (7 → 30 → 90 days)  |
| `↑` `↓`   | move the focused row                 |
| `enter`   | open / close the detail pane         |

## Offline / fixture fallback

If the live Databricks query fails for any reason (bad warehouse id, network
unreachable, warehouse stopped, etc.), the app falls back to the shared bakeoff
fixture `tests/fixtures/bakeoff_cost_rows.json` and prints a
`fallback to fixture: <reason>` line to stderr. A warning banner inside the
app shows the fallback reason so the reviewer knows they're looking at stub
data.

This is the same fixture used by the Go and Rust prototypes, so the reviewer
can spot-check that all three impls render the identical row set when offline.

## Headless smoke tests

```bash
uv run pytest tests/test_tui_smoke.py -v
```

Covers the spec's self-verify checklist:

- `CostApp` imports cleanly.
- App renders fixture rows when auth/live queries fail — no crash, no stack trace.
- A bogus `--warehouse-id` renders the error state, not a traceback.
- Cycling group-by / time-range / detail-pane via `pilot.press(...)` does not crash.

## Where the code lives

- `databricks_finops_dashboard/tui/app.py` — `CostApp` (the Textual app).
- `databricks_finops_dashboard/tui/picker.py` — `WarehousePicker` modal.
- `databricks_finops_dashboard/tui/data.py` — fixture loader + live query path,
  reusing `auth.py`, `sql_exec.py`, `pricing.py`, and the SQL templates under
  `databricks_finops_dashboard/queries/`.
- `databricks_finops_dashboard/tui/__main__.py` — CLI entry (`databricks-finops-tui`).

# Databricks FinOps Dashboard — Design Spec

**Date:** 2026-04-17
**Status:** Draft for review
**Author:** Bradford Chang (with Claude)

## Purpose

A Python CLI that reports Databricks cost and usage hygiene, modeled conceptually on AWS FinOps dashboards but built from scratch against Databricks system tables. Terminal-first (Rich UI), with CSV/JSON/PDF export and optional push to Unity Catalog Volumes or Slack.

The `aws-finops-dashboard` package in this repo served only as a conceptual reference for which FinOps views are useful. **No code is inherited.** The new package is a clean-room rewrite with no shared license lineage.

## Goals

- Produce a cost dashboard, trend report, and audit report for a Databricks account using only system tables.
- Use `system.billing.account_prices` (preview) when available, falling back to `system.billing.list_prices`.
- Make the SQL queries the authoritative source of every number — copy-pasteable into DBSQL for verification.
- Stay single-binary and easy to run locally: `uv run databricks-finops cost`.

## Non-goals

- Web UI, Lakeview dashboard, or Streamlit app (may come later — not v1).
- Cross-cloud support beyond what system tables naturally cover.
- Multi-currency output (USD only).
- Per-SKU price source mixing — pricing source is all-or-nothing per run.
- Inheriting any code, layout, or config shape from `aws-finops-dashboard`.

## Architecture

Three layers, each independently testable:

```
┌─────────────────────────────────────────┐
│  CLI / Config  (argparse, TOML/YAML)    │  user-facing surface
├─────────────────────────────────────────┤
│  Views         (cost, trend, audit)     │  orchestrates queries, shapes rows
├─────────────────────────────────────────┤
│  Query layer   (SQL templates + exec)   │  parameterized system-table SQL
│  Pricing       (account vs list probe)  │
│  Auth / SDK    (profile, warehouse pick)│
├─────────────────────────────────────────┤
│  Render        (Rich tables, bars)      │  terminal output
│  Export        (CSV, JSON, PDF)         │
│  Transport     (local, UC Volume, Slack)│  destination for exports
└─────────────────────────────────────────┘
```

### Runtime flow

1. Parse CLI and optional config file; resolve Databricks profile (reads `~/.databrickscfg`).
2. Authenticate via Databricks SDK. If no cached `warehouse_id`, list serverless warehouses and prompt interactively.
3. Probe `system.billing.account_prices` once per run; set pricing source for the session.
4. Selected view (`cost` / `trend` / `audit`) renders SQL templates with bind params, executes via Statement Execution API, shapes the result into typed dicts.
5. Render to Rich terminal. If exports requested, serialize to CSV/JSON/PDF and hand off to the chosen transport (local, UC Volume, Slack).

### Key design decisions

- **SQL as the domain language.** Every cost/trend/audit fact is one SQL query. No client-side aggregation except formatting. Makes logic auditable.
- **Synchronous Statement Execution API.** Result sets are small (thousands of rows max). No async polling needed.
- **Transport orthogonal to format.** PDF/CSV/JSON produce files; local/volume/slack are destinations. Any format × any destination.
- **No pandas/polars.** Stdlib is enough for result sets this size.

## Module layout

```
databricks_finops_dashboard/
├── __init__.py
├── cli.py                  # argparse, subcommands, config merge
├── config.py               # TOML/YAML/JSON loader, cached warehouse_id
├── auth.py                 # Databricks SDK client, profile resolution
├── warehouse.py            # list + interactive picker + validation
├── pricing.py              # probe account_prices, pick source for run
├── sql_exec.py             # thin wrapper around Statement Execution API
├── queries/                # all SQL lives here as .sql templates
│   ├── cost_summary.sql    # parameterized by {group_select}/{group_by}
│   ├── trend_monthly.sql
│   ├── budget_status.sql
│   ├── workspaces_lookup.sql
│   ├── audit_cost_spikes.sql
│   ├── audit_idle_warehouses.sql
│   ├── audit_zero_traffic_serving.sql
│   ├── audit_photon_eligible.sql
│   └── audit_failed_jobs.sql
├── filters.py              # build_workspace_filter + build_tag_filter + group_by spec
├── views/
│   ├── cost.py             # runs cost_* queries, builds cost view rows
│   ├── trend.py            # runs trend query, builds monthly series
│   └── audit.py            # runs audit_* queries, builds audit rows
├── render/
│   ├── tables.py           # Rich table builders
│   ├── bars.py             # Rich bar chart for trend
│   └── formatting.py       # currency, delta arrows, truncation
├── export/
│   ├── csv.py
│   ├── json.py
│   └── pdf.py              # reportlab-based, no dependency on rendering
├── transport/
│   ├── local.py
│   ├── volume.py           # UC Volume upload via Files API
│   └── slack.py
└── types.py                # TypedDicts: CostRow, TrendPoint, AuditFinding, etc.
```

### Why this split

- `queries/` as plain `.sql` files — copy-pasteable into DBSQL for debugging, version-controllable with readable diffs, parameterized via `:name` binds.
- `views/` return pure data structures. No rendering, no I/O. Unit-testable against mocked SQL results.
- `render/` and `export/` both read `views/` output, never the other way. PDF doesn't depend on Rich; CSV doesn't depend on PDF.
- `transport/` sees only `(filename, bytes)`. CSV-to-Slack and PDF-to-Volume are trivially composable.
- PDF layout (v1): title + run metadata (profile, account, pricing source, window); one table per view section (workspace × product, budget status, etc.); trend renders as a simple bar chart drawn with reportlab primitives (no external chart lib). No need to match the terminal's Rich styling pixel-for-pixel.
- `warehouse.py` owns the first-run interactive picker; once `warehouse_id` is written to config, it is never prompted again.
- No `utils.py` / `helpers.py` — every concern has a named home.

## CLI surface

Subcommand-based:

```
databricks-finops <subcommand> [options]
```

### Subcommands

| Command | Purpose |
|---|---|
| `cost` | Default view: current vs previous period, by workspace + product + budget status |
| `trend` | 6-month cost trend bars, optionally grouped by workspace/product/tag |
| `audit` | Run enabled audit checks |
| `configure` | First-run helper: picks profile, lists warehouses interactively, writes `warehouse_id` to config |

### Shared options

| Flag | Purpose |
|---|---|
| `-p, --profile` | Databricks CLI profile name (default: `DEFAULT`) |
| `--warehouse-id` | Override configured warehouse |
| `--pricing {auto,account,list}` | Force pricing source (default: auto-probe) |
| `-c, --config-file` | Path to TOML/YAML/JSON config |
| `-w, --workspaces` | Filter to specific workspace names or IDs |
| `-t, --time-range` | Days (e.g. `30`, `90`) or `last-month` |
| `-g, --tag` | Filter by `custom_tags` entries: `--tag team=data env=prod` |
| `-n, --report-name` | Base filename for exports |
| `-y, --report-type` | `csv`, `json`, `pdf` (multi-valued) |
| `-d, --dir` | Local output directory |
| `--volume` | UC Volume path: `catalog.schema.volume[/prefix]` |
| `--slack` | Slack channel ID (requires `SLACK_BOT_TOKEN` env) |

### Subcommand-specific

| Flag | Scope | Purpose |
|---|---|---|
| `--group-by` | `cost`, `trend` | `workspace`, `product`, `sku`, `tag:<key>` |
| `--checks` | `audit` | Subset of audit checks to run (default: all) |
| `--spike-threshold` | `audit` | Week-over-week % threshold for cost spike check (default: 25) |
| `--idle-threshold` | `audit` | Hours of idle time before flagging a warehouse (default: 24) |

### Config-file parity

Every CLI flag has a config-file equivalent. CLI overrides config. Example `finops.toml`:

```toml
profile = "customer-prod"
warehouse_id = "abcd1234..."
workspaces = ["analytics-prod", "ml-prod"]
time_range = 30
report_type = ["pdf"]
volume = "main.finops.reports/monthly"

[audit]
spike_threshold = 20
checks = ["cost_spikes", "idle_warehouses", "failed_jobs"]
```

The AWS tool's `--combine` flag (for same-account profiles) is not carried over — one workspace connection is one account with system tables.

## Feature-to-system-table mapping

| AWS FinOps concept | Databricks implementation | Source |
|---|---|---|
| Cost summary (current vs previous period) | `SUM(usage_quantity * price)` grouped by period | `system.billing.usage` × pricing |
| Cost by service | Cost grouped by `billing_origin_product` | `system.billing.usage` |
| Cost by tag | Cost filtered/grouped by `custom_tags[...]` | `system.billing.usage` |
| Budget limits vs actuals | Budget policy rows joined to usage rollup | `system.billing.budget_policy` (preview/unverified — see schema notes) + usage (`usage_metadata.budget_policy_id`) |
| EC2 instance status | Running warehouses/clusters/pipelines summary | `system.compute.warehouses`, `system.compute.clusters`, `system.lakeflow.pipelines` |
| 6-month cost trend | Monthly cost rollup for last 6 months | `system.billing.usage` × pricing |
| Multi-account (AWS profiles) | Single workspace connection → account-wide via system tables; `workspace_id` is a grouping dimension | `system.billing.usage`, joined to `system.access.workspaces_latest` for names |

### Features dropped (no meaningful Databricks equivalent)

- Stopped EC2 instances
- Unused EBS volumes
- Unused Elastic IPs
- Cross-profile combine

### Audit checks (v1)

Priority order:

1. **Cost spikes** (priority) — workspace × product where week-over-week cost jumped ≥ `--spike-threshold`% (default 25%).
2. **Idle SQL warehouses** — warehouses with high uptime and low query volume over the window, using `system.compute.warehouses` × `system.query.history`.
3. **Zero-traffic serving endpoints** — served entities with no `endpoint_usage` in the last N days.
4. **Photon-eligible jobs not using Photon** — jobs whose DBU-heavy tasks ran on non-Photon SKUs.
5. **Failed / retried jobs** — jobs with high failure rate or heavy retries, weighted by DBU burn.

Dropped audit idea from brainstorming: "no-auto-termination clusters" — not in v1.

## Query design

### Base usage × price join

Used by every cost query. `{price_table}` is substituted once per run by `pricing.py`, validated against a small allowlist to prevent injection.

```sql
-- {price_table} ∈ {system.billing.account_prices, system.billing.list_prices}
-- {workspace_filter}, {tag_filter} are either "" or AND-predicates emitted by filters.py
WITH priced_usage AS (
  SELECT
    u.account_id,
    u.workspace_id,
    u.billing_origin_product AS product,
    u.sku_name,
    u.usage_date,
    u.custom_tags,
    u.usage_quantity,
    u.usage_quantity * p.pricing.default AS cost
  FROM system.billing.usage u
  INNER JOIN {price_table} p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :start_date AND :end_date
    {workspace_filter}
    {tag_filter}
)
```

Join pattern follows the example provided during brainstorming.

### Cost summary

```sql
SELECT
  {group_select},
  SUM(CASE WHEN usage_date BETWEEN :curr_start AND :curr_end THEN cost END) AS current_cost,
  SUM(CASE WHEN usage_date BETWEEN :prev_start AND :prev_end THEN cost END) AS previous_cost
FROM priced_usage
GROUP BY {group_by}
```

For the default `--group-by` (unset), `{group_select}` = `{group_by}` = `"workspace_id, product"`. Joined client-side to `system.access.workspaces_latest` for friendly workspace names.

#### `--group-by` variants

All cost groupings reuse the same `cost_summary.sql` template, with the `SELECT` list and `GROUP BY` clause set via two identifier placeholders — `{group_select}` and `{group_by}` — that are chosen together from an allowlist in `filters.py`. There is not a separate query file per grouping.

| `--group-by` flag | `{group_select}` | `{group_by}` |
|---|---|---|
| _(unset; default)_ | `workspace_id, product` | `workspace_id, product` |
| `workspace` | `workspace_id` | `workspace_id` |
| `product` | `product` | `product` |
| `sku` | `sku_name` | `sku_name` |
| `tag:<key>` | `custom_tags['<key>'] AS tag_value` | `custom_tags['<key>']` |

For `tag:<key>`, the `<key>` is validated against `^[a-zA-Z_][a-zA-Z0-9_\-]{0,127}$` before substitution — user input never reaches the template raw. Values (tag values, workspace IDs, date bounds) go through named bind parameters.

#### Period arithmetic for `--time-range`

The single `--time-range` value derives both windows:

- Integer `N` → current = last `N` days ending today; previous = the `N` days immediately before that. E.g. `--time-range 30` on 2026-04-17 → current `2026-03-19 → 2026-04-17`, previous `2026-02-17 → 2026-03-18`.
- `last-month` → current = previous calendar month (e.g. March 2026); previous = the calendar month before that (February 2026).

These four dates are bound as `:curr_start`, `:curr_end`, `:prev_start`, `:prev_end`.

### Trend (6-month)

```sql
SELECT date_trunc('MONTH', usage_date) AS month, SUM(cost) AS monthly_cost
FROM priced_usage
WHERE usage_date >= add_months(current_date, -6)
GROUP BY 1 ORDER BY 1
```

### Audit — cost spikes (priority check)

```sql
WITH weekly AS (
  SELECT
    workspace_id, product,
    date_trunc('WEEK', usage_date) AS week,
    SUM(cost) AS weekly_cost
  FROM priced_usage
  WHERE usage_date >= add_months(current_date, -2)
  GROUP BY 1, 2, 3
),
with_lag AS (
  SELECT *,
    LAG(weekly_cost) OVER (PARTITION BY workspace_id, product ORDER BY week) AS prev_week
  FROM weekly
)
SELECT workspace_id, product, week, weekly_cost, prev_week,
  (weekly_cost - prev_week) / NULLIF(prev_week, 0) * 100 AS pct_change
FROM with_lag
WHERE prev_week IS NOT NULL
  AND (weekly_cost - prev_week) / NULLIF(prev_week, 0) * 100 >= :threshold
ORDER BY pct_change DESC
```

### Other audit queries

Shape-sketched here; exact joins pinned down during implementation.

- **Idle warehouses** — `system.compute.warehouses` × `system.query.history`: warehouses with uptime > X hrs and queries < Y in the window.
- **Zero-traffic serving** — `system.serving.served_entities` LEFT JOIN `system.serving.endpoint_usage` over the last N days; keep rows with no usage.
- **Photon-eligible not using** — `system.lakeflow.jobs` joined to usage: jobs whose DBU-heavy tasks ran on non-Photon SKUs.
- **Failed/retried jobs** — `system.lakeflow.job_run_timeline`: jobs with `result_state = 'FAILED'` or elevated retries, weighted by DBU burn.

### Pricing probe

At session start:

```sql
SELECT COUNT(*) FROM system.billing.account_prices LIMIT 1
```

If successful with rows > 0, use `account_prices` for the run; else `list_prices`. Pricing source is surfaced in the dashboard header. `--pricing account|list` forces a source for testing/comparison.

### Workspace filter (`--workspaces`)

`--workspaces` accepts names or IDs. Resolution happens once at startup, before building any query:

1. Read `system.access.workspaces_latest` via a one-off lookup query.
2. For each user-supplied value, match against `workspace_id` first, then `workspace_name`.
3. Error if any value matches nothing; warn if any matches multiple (shouldn't happen but surface it).
4. `filters.build_workspace_filter(ids)` returns a `(fragment, binds)` pair:
   - `fragment = "AND u.workspace_id IN (:ws_0, :ws_1, …)"`
   - `binds   = {"ws_0": "123…", "ws_1": "456…", …}`
5. The fragment is substituted into the `cost_summary.sql` (and other cost/trend queries) `{workspace_filter}` placeholder; the binds are merged into the params passed to `SqlExecutor.query`. If no workspace filter is set, `fragment = ""` and `binds = {}`.

This keeps values as named binds (the Statement Execution API doesn't accept array parameters), keeps the filter at the CTE level, and avoids any raw-string injection of user input.

### Budget status

```sql
-- !! system.billing.budget_policy is NOT in the public docs as of 2026-04-17.
-- See docs/superpowers/notes/2026-04-17-system-tables-schema.md.
-- Before writing budget_status.sql we need a spike to confirm whether the
-- table exists (possibly under a different name) or whether policies must be
-- fetched via the Budget Policy REST API and joined client-side against
-- usage_metadata.budget_policy_id. Column names / period fields below are
-- placeholder. The join key from usage is
-- u.usage_metadata.budget_policy_id, NOT workspace_id.
WITH policies AS (
  SELECT policy_id, policy_name, workspace_id, period_start, period_end, budget_amount
  FROM system.billing.budget_policy
  WHERE period_end >= :today
),
spend AS (
  SELECT
    policy_id,
    SUM(cost) AS actual_spend
  FROM priced_usage pu
  JOIN policies p
    ON pu.usage_metadata.budget_policy_id = p.policy_id
    AND pu.usage_date BETWEEN p.period_start AND p.period_end
  GROUP BY policy_id
)
SELECT
  p.policy_name,
  p.workspace_id,
  p.budget_amount,
  COALESCE(s.actual_spend, 0) AS actual_spend,
  COALESCE(s.actual_spend, 0) / NULLIF(p.budget_amount, 0) * 100 AS pct_used
FROM policies p
LEFT JOIN spend s USING (policy_id)
ORDER BY pct_used DESC
```

Rendered in the default cost view alongside the workspace/product table. Rows where `pct_used > 100` are highlighted red.

### Tag filtering

`custom_tags` is a `MAP<STRING, STRING>`. `--tag team=data env=prod` runs through `filters.build_tag_filter({"team": "data", "env": "prod"})`, which returns a `(fragment, binds)` pair:

- `fragment = "AND custom_tags['team'] = :tag_team AND custom_tags['env'] = :tag_env"` — tag keys are regex-validated (`^[a-zA-Z_][a-zA-Z0-9_\-]{0,127}$`) before string substitution
- `binds   = {"tag_team": "data", "tag_env": "prod"}` — tag values go through named binds

The fragment is substituted into the `{tag_filter}` placeholder of `cost_summary.sql` / `trend_monthly.sql` / `budget_status.sql`; binds are merged into the call to `SqlExecutor.query`. If no tag filter is set, fragment and binds are both empty.

Note: `-g, --tag` serves two distinct purposes which the runner disambiguates:

- `--tag team=data env=prod` with an `=` sign → _filter_ (passes values through `build_tag_filter`)
- `--group-by tag:team` → _grouping_ dimension (handled via `{group_select}`/`{group_by}`)

### SQL parameterization

- Named binds (`:param`) for values, passed through the Statement Execution API.
- One templated identifier: `{price_table}`, resolved once per run against an allowlist (`system.billing.account_prices`, `system.billing.list_prices`). No user input reaches the template.
- Base `priced_usage` CTE is repeated per query rather than created as a view — tool stays self-contained with no DDL in the user's catalog.

## Data types

Typed dicts live in `types.py`. Representative shapes:

```python
class CostRow(TypedDict):
    workspace_id: str
    workspace_name: Optional[str]
    product: str
    current_cost: float
    previous_cost: float
    pct_change: Optional[float]

class TrendPoint(TypedDict):
    month: str  # "Feb 2026"
    cost: float

class AuditFinding(TypedDict):
    check: str           # "cost_spikes"
    severity: str        # "high" | "medium" | "info"
    subject: str         # workspace/product/warehouse name
    detail: str          # human-readable finding
    metrics: Dict[str, float]
```

## Error handling

| Failure | Behavior |
|---|---|
| No Databricks profile configured | Point at `databricks configure`; exit 2 |
| Warehouse ID invalid or stopped | Offer interactive picker if TTY; else fail with list; exit 1 |
| System tables not enabled | Explicit error linking to the enablement doc; exit 3 |
| `account_prices` query fails | Log at info, silently fall back to `list_prices` |
| Individual audit check fails | Render that row as an error; continue others |
| Statement Execution 429/timeout | Per-query retry (once, exponential backoff) inside `sql_exec.py`; surface if second attempt fails |
| Slack token missing with `--slack` | Fail fast at arg validation, before any query runs |

Rule: data-layer failures should never kill the whole run if another view can still produce output. Config/auth failures should exit fast.

## Testing strategy

- **Unit** — `views/`, `render/`, `export/`, `transport/` against in-memory fixtures. Covers ~80% of code. No live workspace.
- **Query snapshot tests** — per `.sql` template, render with sample params, assert against checked-in `.sql.snapshot`. Catches accidental changes without requiring a warehouse.
- **Integration** — `--live` pytest flag hits a real workspace via env vars (`DATABRICKS_HOST`, `DATABRICKS_TOKEN`, `TEST_WAREHOUSE_ID`). Runs each subcommand end-to-end. Not required for PR merge; nightly CI.
- **No SDK mocking.** `sql_exec.py` wraps the SDK; tests mock `sql_exec`, not the SDK.

## Dependencies

Managed with `uv`. Runtime:

- `databricks-sdk` — auth, warehouse listing, statement exec, files API
- `rich` — terminal UI
- `reportlab` — PDF
- `pyyaml`, `tomli` — config
- `slack-sdk` — slack push

Dev:

- `pytest`, `pytest-snapshot`
- `ruff` (lint + format)
- `mypy`

## Open edges (acknowledged, not resolved in v1)

1. **Storage-unit SKUs.** `system.billing.usage` mixes `DBU` and `STORAGE_BYTES` and other units. All priced the same way. v1 shows a single `cost` column; `--split-units` can be added later.
2. **`pricing.default` column name.** The list-price struct has variants (promotional, introductory). v1 uses `pricing.default` only. Verified against `/admin/system-tables/pricing` on 2026-04-17.
3. **Deleted workspaces.** `workspaces_latest` only covers active workspaces. Usage from deleted workspaces shows the raw ID. Acceptable.
4. **Currency.** USD only. No FX.
5. **First-run UX.** `configure` subcommand does the interactive setup. Running `cost` with no cached `warehouse_id` runs the picker inline and saves before proceeding. No cold failures.
6. **`system.billing.account_prices`.** Not in the public docs as of 2026-04-17. We assume it is schema-compatible with `list_prices` and probe for it at runtime. If the schema turns out to differ, the probe falls back to `list_prices` and the run continues in list-price mode.
7. **`system.billing.budget_policy`.** Not in the public docs as of 2026-04-17. Phase 2 requires a spike to determine whether the table exists (possibly under a different path) or whether budget data must come from the Budget Policy REST API. `budget_status.sql` is deferred until that spike resolves. See `docs/superpowers/notes/2026-04-17-system-tables-schema.md`.

## Licensing

Clean-room rewrite. No code, no structure, no copy-pasted text from `aws-finops-dashboard` (MIT). The existing `aws-finops-dashboard/` directory in this repo is reference material only and will not be a dependency or template.

License for the new package: TBD (MIT or Apache-2.0 — decide before first public release).

## Out of scope for v1

- HTML/Streamlit/Lakeview dashboard
- Scheduled runs (user can wrap in cron/Workflows)
- Cost allocation to organizations/teams beyond custom tags
- Anomaly detection beyond simple threshold-based spike check
- Multi-account tenancy (one profile = one account)

# Usage Reference

## Flag reference

### Shared flags (all subcommands)

| Flag | Short | Type | Description |
|------|-------|------|-------------|
| `--profile` | `-p` | string | Databricks config profile (default: `DEFAULT`) |
| `--warehouse-id` | | string | SQL warehouse to run queries against |
| `--pricing` | | `auto\|account\|list` | Pricing source (default: `auto`) |
| `--config-file` | `-c` | path | Path to config file (TOML/YAML/JSON) |
| `--workspaces` | `-w` | string... | Filter to one or more workspace names/IDs |
| `--time-range` | `-t` | int or `last-month` | Lookback window (see below) |
| `--tag` | `-g` | `KEY=VAL`... | Filter by resource tag(s) |
| `--report-name` | `-n` | string | Base filename for exported reports |
| `--report-type` | `-y` | `csv\|json\|pdf`... | One or more export formats |
| `--dir` | `-d` | path | Local directory to write exports to |
| `--volume` | | `CATALOG.SCHEMA.VOLUME[/prefix]` | Unity Catalog volume path for uploads |
| `--slack` | | channel | Slack channel to post report to (e.g. `#finops`) |

### `cost`

| Flag | Type | Description |
|------|------|-------------|
| `--group-by` | `workspace\|product\|sku\|tag:KEY` | Dimension to group cost by |

### `audit`

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--checks` | string... | all | Names of checks to run (see below) |
| `--spike-threshold` | float | `25.0` | % week-over-week cost increase to flag as spike |
| `--idle-threshold` | float | `24.0` | Minimum warehouse runtime hours to flag as idle |

---

## Time-range semantics

`-t <N>` (integer): compares the last N days (current window) against the
preceding N days (previous window).

`-t last-month`: compares the calendar month just ended against the calendar
month before that. Day boundaries follow the UTC clock.

When `--time-range` is omitted, the default is set by the config file or, if
absent, each subcommand falls back to a 30-day window.

**`trend` is the exception:** it always renders the last 6 calendar months
(including the current, partial month) and ignores `--time-range`.

---

## Config-file examples

Config files are loaded from the path given by `-c` / `--config-file`, or
from `./finops.toml` if that file exists. CLI flags override file values.

**TOML (`finops.toml`)**
```toml
profile       = "my-profile"
warehouse_id  = "abc123def456"
pricing       = "auto"
workspaces    = ["prod", "staging"]
```

**YAML (`finops.yaml`)**
```yaml
profile: my-profile
warehouse_id: abc123def456
pricing: auto
workspaces:
  - prod
  - staging
```

**JSON (`finops.json`)**
```json
{
  "profile": "my-profile",
  "warehouse_id": "abc123def456",
  "pricing": "auto",
  "workspaces": ["prod", "staging"]
}
```

---

## Pricing source

`--pricing auto` (default): tries `system.billing.account_prices` first. If
that table is not provisioned or returns no rows, falls back to
`system.billing.list_prices`.

`--pricing account`: forces `system.billing.account_prices`. Fails if your
account does not have this table enabled.

`--pricing list`: forces `system.billing.list_prices` (public catalog
list prices).

---

## Audit checks

Pass `--checks <name> ...` to run a subset. Omit the flag to run all five.

| Check | Description |
|-------|-------------|
| `cost_spikes` | Week-over-week cost jumps that exceed `--spike-threshold` percent |
| `idle_warehouses` | SQL warehouses that ran at least `--idle-threshold` hours but processed 5 or fewer queries in the window |
| `zero_traffic_serving` | Model-serving endpoints with 0 invocations over the lookback period |
| `photon_eligible` | DBU spend on SKUs where `is_photon = false` (Photon could be enabled to reduce cost) |
| `failed_jobs` | Job runs that terminated with `result_state = 'FAILED'`, reported at run level with associated cost |

---

## Export and transport combinations

Reports can be written locally, uploaded to a Unity Catalog volume, or posted
to Slack. Combinations are additive: you can pass multiple `-y` formats and
both `--dir` and `--volume` at the same time.

- `-y csv -d /tmp` — write `<report-name>.csv` to a local directory
- `-y pdf -d /tmp` — write `<report-name>.pdf` to a local directory
- `-y json --volume catalog.schema.vol/prefix` — upload JSON to a UC volume
- `-y csv --slack #finops` — post CSV as a file attachment to Slack
- `-y pdf --volume main.finops.reports -d /tmp` — write locally and upload

When `--report-name` is omitted, a name is generated from the subcommand and
timestamp.

Slack uploads require the `SLACK_BOT_TOKEN` environment variable to be set
with a bot token that has `files:write` and `chat:write` scopes.

---

## Troubleshooting

**System tables not enabled**
System tables (`system.billing.*`, `system.query.*`, etc.) must be enabled per
workspace in the Databricks account console under
`Settings > System tables`. See the
[Databricks documentation](https://docs.databricks.com/en/admin/system-tables/index.html)
for setup instructions.

**`PermissionDenied` on `system.billing.usage`**
The warehouse principal needs `SELECT` on system tables and `CAN_USE` on the
warehouse. Grant access with:
```sql
GRANT SELECT ON TABLE system.billing.usage TO `user@example.com`;
```
Or assign the `system tables access` entitlement at the account level.

**`--slack requires SLACK_BOT_TOKEN env var`**
Export the token before running:
```bash
export SLACK_BOT_TOKEN=xoxb-...
databricks-finops cost -y csv --slack #finops
```

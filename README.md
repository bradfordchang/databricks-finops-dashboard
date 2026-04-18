# Databricks FinOps Dashboard

A CLI for cost reporting, trend analysis, and waste auditing against Databricks
system tables. Queries `system.billing.usage`, `system.billing.list_prices`,
`system.billing.account_prices`, `system.query.history`, `system.compute.*`,
and `system.lakeflow.*`. Intended for platform engineers and FinOps practitioners
who want a fast, scriptable view of Databricks spend without standing up a
separate BI tool.

This is a clean-room project and is not officially supported by Databricks.

## Install

```bash
# development
uv pip install -e .

# intended distribution (not yet published)
pipx install databricks-finops-dashboard
```

## Quickstart

```bash
# 1. Pick a SQL warehouse and write finops.toml
databricks-finops configure

# 2. Show cost breakdown for the last 30 days
databricks-finops cost -t 30 --group-by product

# 3. Run all five waste-detection checks
databricks-finops audit -t 30
```

The `cost` and `audit` commands render Rich tables in the terminal. Pass
`-y csv -d /tmp` to write a file instead.

## Auth

Run `databricks configure --profile <name>` to set up credentials, then pass
`-p <name>` to `databricks-finops` (or set `profile` in `finops.toml`).

The authenticated principal needs `CAN_USE` on the SQL warehouse and `SELECT`
access on the relevant `system.*` tables. System tables must be enabled in your
account console before first use.

## Subcommands

| Subcommand  | What it does                                                    |
|-------------|----------------------------------------------------------------|
| `cost`      | Current vs previous period cost, grouped per `--group-by`      |
| `trend`     | 6-month cost trend with a bar chart                            |
| `audit`     | 5 opinionated checks for waste and cost spikes                 |
| `configure` | Interactive warehouse picker; writes `finops.toml`             |

## Further reading

See [docs/usage.md](docs/usage.md) for the full flag reference and
config-file examples.

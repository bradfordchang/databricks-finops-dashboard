# tui-go — Bubble Tea prototype

Go/Bubble Tea implementation of the bakeoff cost screen (see
`docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md`).

## Build

From this directory:

```
# Default build: fixture-only. No Databricks SDK dependency, no network.
go build -o tui-go ./cmd/tui-go
```

For live Databricks access you need the SDK. Two commands:

```
# One-time: fetch the SDK + resolve go.sum
go get github.com/databricks/databricks-sdk-go@latest

# Build with the live tag
go build -tags live -o tui-go ./cmd/tui-go
```

The live path uses `databricks.NewWorkspaceClient(&databricks.Config{Profile: profile})`
and calls `Warehouses.ListAll` and `StatementExecution.ExecuteStatement` to run
the same SQL as the Python app (ported in `internal/query/sql.go`).

## Run

```
./tui-go --profile cds-analytics
./tui-go --profile cds-analytics --warehouse-id 72ee91bd24dbb082
./tui-go --fixture ../tests/fixtures/bakeoff_cost_rows.json      # explicit fixture
```

If the live query fails (missing tag, bad creds, warehouse down), the app
logs `fallback to fixture` to stderr and renders from
`../tests/fixtures/bakeoff_cost_rows.json`.

## Keybindings

| Key        | Action                         |
|------------|--------------------------------|
| `q`        | quit                           |
| `r`        | refresh (re-run current query) |
| `g`        | cycle group-by                 |
| `t`        | cycle time-range (7/30/90)     |
| `↑` / `↓`  | move row focus                 |
| `enter`    | open / close detail pane       |

## Verify

```
go vet ./...
go build ./...
go test ./...

# Non-interactive smoke test (no TTY; prints the rendered picker/table)
./tui-go --warehouse-id fixture-7a --non-interactive
```

Force the error state for the capture requirement (section 5.3):

```
./tui-go --warehouse-id bogus-id                    # fixture mode
./tui-go --warehouse-id bogus-id --profile cds-analytics  # live mode
```

## Layout

```
tui-go/
  cmd/tui-go/main.go           # flag parsing, tea.Program bootstrap
  internal/ui/                 # Bubble Tea model + views + styles
  internal/query/sql.go        # SQL templates + identifier substitution (ported from Python)
  internal/fixture/fixture.go  # JSON fixture loader
  internal/databricks/         # SDK wrapper (live build tag) + stub (default)
  internal/model/              # shared data types
```

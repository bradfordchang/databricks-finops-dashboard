# tui-rs — Ratatui FinOps cost-screen prototype

Self-contained Rust/Ratatui prototype built for the TUI framework bakeoff
(see `docs/superpowers/specs/2026-04-18-tui-framework-bakeoff-design.md`).

## Build

```
cd tui-rs
cargo build --release
# artifact: tui-rs/target/release/tui-rs
```

Requires a stable Rust toolchain (edition 2021). All dependencies are vendored
through `Cargo.toml` — no first-party Databricks SDK is used; the REST layer
is hand-rolled against the Statement Execution API.

## Run

Against live Databricks (pulls `host` + `token` from `~/.databrickscfg`):

```
./target/release/tui-rs --profile cds-analytics
```

Skip the warehouse-picker modal:

```
./target/release/tui-rs --profile cds-analytics --warehouse-id 72ee91bd24dbb082
```

Force offline (bundled JSON fixture, no network calls):

```
./target/release/tui-rs --offline --warehouse-id any
```

Point at a custom fixture:

```
./target/release/tui-rs --offline --warehouse-id any \
  --fixture ../tests/fixtures/bakeoff_cost_rows.json
```

## Keybindings

| Key | Action |
|-----|--------|
| `q` / Ctrl-C | quit |
| `r` | refresh current query |
| `g` | cycle group-by: product → workspace → sku |
| `t` | cycle time-range: 7d → 30d → 90d |
| `s` | cycle sort column |
| `↑` / `↓` | move row focus |
| `enter` | toggle detail pane (top 5 line items for focused row) |

## Data layer

- `~/.databrickscfg` parsed for `[profile]`'s `host` and `token` (simple INI).
- `POST /api/2.0/sql/statements` with a `wait_timeout=50s` + bearer auth.
- Poll `GET /api/2.0/sql/statements/{id}` every 2s until terminal state.
- Pricing preference matches `pricing.py`: probe `system.billing.account_prices`;
  fall back to `system.billing.list_prices` if it's empty or unqueryable.
- Windowing matches `windows.py` (N-day current vs. previous N-day windows).

## States & fallbacks

- **Loading**: banner visible while a query is in flight.
- **Error**: rendered inline — a bogus `--warehouse-id` surfaces a visible
  error state, not a panic.
- **Empty**: rendered if the query returns zero rows.
- If the REST layer errors at runtime the app logs
  `fallback to fixture` to stderr and populates the table from the JSON
  fixture so the UI stays interactive.

## Non-interactive verification

```
cd tui-rs
cargo test --test smoke
```

This loads the fixture, builds the same state the live path would, and renders
one frame into `ratatui::backend::TestBackend` to confirm the UI wires up.

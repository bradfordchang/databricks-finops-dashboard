//! tui-rs — Ratatui prototype of the databricks-finops cost screen.
//!
//! See DEMO.md for how to run. See specs/2026-04-18-tui-framework-bakeoff-design.md
//! sections 2, 3 and 4.2 for the binding requirements.

mod app;
mod config;
mod databricks;
mod fixture;
mod query;
mod ui;

use std::io;
use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;

use anyhow::{Context, Result};
use clap::Parser;
use crossterm::{
    event::{
        DisableMouseCapture, EnableMouseCapture, Event, EventStream, KeyCode, KeyEvent,
        KeyEventKind, KeyModifiers,
    },
    execute,
    terminal::{EnterAlternateScreen, LeaveAlternateScreen, disable_raw_mode, enable_raw_mode},
};
use futures::StreamExt;
use ratatui::{Terminal, backend::CrosstermBackend};
use tokio::sync::mpsc;

use crate::app::{CostRow, CostState, DetailRow, Msg, Screen, SortKey};
use crate::databricks::{Client, Param};
use crate::fixture::Fixture;
use crate::query::{self, GroupBy, TimeRange};

#[derive(Parser, Debug, Clone)]
#[command(name = "tui-rs", version, about = "Ratatui cost-screen prototype")]
struct Cli {
    /// ~/.databrickscfg profile name.
    #[arg(long, default_value = "cds-analytics")]
    profile: String,

    /// Warehouse id — if provided, skips the picker modal.
    #[arg(long)]
    warehouse_id: Option<String>,

    /// Override fixture path. Defaults to ../tests/fixtures/bakeoff_cost_rows.json.
    #[arg(long)]
    fixture: Option<PathBuf>,

    /// Force the app to use the fixture even if Databricks is reachable.
    #[arg(long)]
    offline: bool,
}

#[tokio::main]
async fn main() -> Result<()> {
    let cli = Cli::parse();
    let fixture_path = cli
        .fixture
        .clone()
        .unwrap_or_else(|| PathBuf::from("../tests/fixtures/bakeoff_cost_rows.json"));

    // Load profile (non-fatal if absent — we'll fall back to fixture).
    let profile_result = config::load_profile(&cli.profile);
    let client = if cli.offline {
        None
    } else {
        match profile_result.as_ref() {
            Ok(p) => match Client::new(p.clone()) {
                Ok(c) => Some(Arc::new(c)),
                Err(e) => {
                    eprintln!("fallback to fixture (client init failed: {e})");
                    None
                }
            },
            Err(e) => {
                eprintln!("fallback to fixture (profile load failed: {e})");
                None
            }
        }
    };

    let fixture = Fixture::load(&fixture_path).ok();

    // Set up terminal.
    enable_raw_mode().context("enable_raw_mode")?;
    let mut stdout = io::stdout();
    execute!(stdout, EnterAlternateScreen, EnableMouseCapture)
        .context("enter alternate screen")?;
    let backend = CrosstermBackend::new(stdout);
    let mut terminal = Terminal::new(backend).context("build terminal")?;

    let result = run_app(&mut terminal, cli.clone(), client, fixture).await;

    // Restore terminal.
    disable_raw_mode().ok();
    execute!(
        terminal.backend_mut(),
        LeaveAlternateScreen,
        DisableMouseCapture
    )
    .ok();
    terminal.show_cursor().ok();

    result
}

async fn run_app(
    terminal: &mut Terminal<CrosstermBackend<io::Stdout>>,
    cli: Cli,
    client: Option<Arc<Client>>,
    fixture: Option<Fixture>,
) -> Result<()> {
    let (tx, mut rx) = mpsc::unbounded_channel::<Msg>();
    let fixture = fixture.map(Arc::new);

    // Initial screen: picker unless --warehouse-id was given.
    let mut screen: Screen = if let Some(id) = cli.warehouse_id.clone() {
        let mut cs = CostState::new(
            id.clone(),
            format!("id:{}", short(&id)),
            GroupBy::Product,
            TimeRange::D30,
        );
        cs.loading = true;
        spawn_cost_load(
            &tx,
            client.clone(),
            fixture.clone(),
            id,
            cs.group,
            cs.range,
        );
        Screen::Cost(cs)
    } else {
        // Kick off warehouse load.
        if let Some(c) = client.clone() {
            let tx2 = tx.clone();
            tokio::spawn(async move {
                let r = c
                    .list_warehouses()
                    .await
                    .map_err(|e| e.to_string());
                let _ = tx2.send(Msg::WarehousesLoaded(r));
            });
        } else {
            // No client — immediately deliver a synthetic error so the picker
            // shows an error state and lets the user escape with q.
            let tx2 = tx.clone();
            let reason = match (fixture.is_some(), cli.offline) {
                (true, true) => "running offline; press q to quit, or pass --warehouse-id".into(),
                (true, false) => "no Databricks client; press q to quit, or pass --warehouse-id".into(),
                _ => "no Databricks client and no fixture available".into(),
            };
            tokio::spawn(async move {
                let _ = tx2.send(Msg::WarehousesLoaded(Err(reason)));
            });
        }
        Screen::WarehousePicker {
            warehouses: Vec::new(),
            selected: 0,
            loading: true,
            error: None,
        }
    };

    let mut events = EventStream::new();
    loop {
        terminal.draw(|f| ui::render(f, &screen))?;

        tokio::select! {
            maybe_msg = rx.recv() => {
                if let Some(msg) = maybe_msg {
                    handle_msg(&mut screen, msg, &tx, client.clone(), fixture.clone());
                }
            }
            maybe_ev = events.next() => {
                match maybe_ev {
                    Some(Ok(Event::Key(key))) => {
                        if should_quit(&key) { break; }
                        if handle_key(&mut screen, key, &tx, client.clone(), fixture.clone()) {
                            break;
                        }
                    }
                    Some(Ok(_)) => {}
                    Some(Err(e)) => {
                        eprintln!("input error: {e}");
                        break;
                    }
                    None => break,
                }
            }
            _ = tokio::time::sleep(Duration::from_millis(250)) => {
                // redraw tick for spinners / loading labels
            }
        }
    }
    Ok(())
}

fn short(s: &str) -> String {
    if s.len() <= 8 { s.into() } else { format!("{}…", &s[..8]) }
}

fn should_quit(k: &KeyEvent) -> bool {
    if k.kind != KeyEventKind::Press {
        return false;
    }
    matches!(k.code, KeyCode::Char('q'))
        || (k.code == KeyCode::Char('c') && k.modifiers.contains(KeyModifiers::CONTROL))
}

/// Handle a keystroke. Returns true if the app should exit.
fn handle_key(
    screen: &mut Screen,
    key: KeyEvent,
    tx: &mpsc::UnboundedSender<Msg>,
    client: Option<Arc<Client>>,
    fixture: Option<Arc<Fixture>>,
) -> bool {
    if key.kind != KeyEventKind::Press {
        return false;
    }
    match screen {
        Screen::WarehousePicker { warehouses, selected, loading, error } => {
            if *loading {
                return false;
            }
            match key.code {
                KeyCode::Up => {
                    if *selected > 0 { *selected -= 1; }
                }
                KeyCode::Down => {
                    if *selected + 1 < warehouses.len() { *selected += 1; }
                }
                KeyCode::Enter => {
                    if warehouses.is_empty() {
                        // Nothing to pick — but if the user passed --warehouse-id, we'd
                        // not be here. Offer to quit via q. No-op otherwise.
                        return false;
                    }
                    let w = warehouses[*selected].clone();
                    let group = GroupBy::Product;
                    let range = TimeRange::D30;
                    let mut cs = CostState::new(w.id.clone(), w.name.clone(), group, range);
                    cs.loading = true;
                    spawn_cost_load(tx, client, fixture, w.id, group, range);
                    *screen = Screen::Cost(cs);
                }
                KeyCode::Esc => {
                    if error.is_some() {
                        // noop: user can still press q.
                    }
                }
                _ => {}
            }
            false
        }
        Screen::Cost(state) => {
            match key.code {
                KeyCode::Up => {
                    if state.selected > 0 {
                        state.selected -= 1;
                        maybe_reload_detail(state, tx, client.clone(), fixture.clone());
                    }
                }
                KeyCode::Down => {
                    if state.selected + 1 < state.rows.len() {
                        state.selected += 1;
                        maybe_reload_detail(state, tx, client.clone(), fixture.clone());
                    }
                }
                KeyCode::Char('g') => {
                    state.group = state.group.next();
                    state.loading = true;
                    state.error = None;
                    state.detail_open = false;
                    spawn_cost_load(
                        tx,
                        client,
                        fixture,
                        state.warehouse_id.clone(),
                        state.group,
                        state.range,
                    );
                }
                KeyCode::Char('t') => {
                    state.range = state.range.next();
                    state.loading = true;
                    state.error = None;
                    state.detail_open = false;
                    spawn_cost_load(
                        tx,
                        client,
                        fixture,
                        state.warehouse_id.clone(),
                        state.group,
                        state.range,
                    );
                }
                KeyCode::Char('r') => {
                    state.loading = true;
                    state.error = None;
                    spawn_cost_load(
                        tx,
                        client,
                        fixture,
                        state.warehouse_id.clone(),
                        state.group,
                        state.range,
                    );
                }
                KeyCode::Char('s') => {
                    // Cycle sort key: current -> previous -> Δ% -> Δ$ -> key -> current.
                    state.sort = match state.sort {
                        SortKey::Current => SortKey::Previous,
                        SortKey::Previous => SortKey::DeltaPct,
                        SortKey::DeltaPct => SortKey::DeltaAbs,
                        SortKey::DeltaAbs => SortKey::Key,
                        SortKey::Key => SortKey::Current,
                    };
                    state.apply_sort();
                }
                KeyCode::Enter => {
                    state.detail_open = !state.detail_open;
                    if state.detail_open {
                        maybe_reload_detail(state, tx, client.clone(), fixture.clone());
                    }
                }
                _ => {}
            }
            false
        }
    }
}

fn maybe_reload_detail(
    state: &mut CostState,
    tx: &mpsc::UnboundedSender<Msg>,
    client: Option<Arc<Client>>,
    fixture: Option<Arc<Fixture>>,
) {
    if !state.detail_open {
        return;
    }
    let Some(row) = state.rows.get(state.selected) else { return };
    state.detail_loading = true;
    state.detail_error = None;
    state.detail.clear();
    spawn_detail_load(
        tx,
        client,
        fixture,
        state.warehouse_id.clone(),
        state.group,
        state.range,
        row.key.clone(),
    );
}

fn handle_msg(
    screen: &mut Screen,
    msg: Msg,
    tx: &mpsc::UnboundedSender<Msg>,
    client: Option<Arc<Client>>,
    fixture: Option<Arc<Fixture>>,
) {
    match msg {
        Msg::WarehousesLoaded(r) => {
            if let Screen::WarehousePicker { warehouses, loading, error, selected } = screen {
                *loading = false;
                match r {
                    Ok(ws) => {
                        *warehouses = ws;
                        *selected = 0;
                        *error = None;
                    }
                    Err(e) => {
                        *error = Some(e);
                    }
                }
            }
        }
        Msg::CostLoaded { group, range, result } => {
            if let Screen::Cost(state) = screen {
                // Only apply if the group/range still match (drop stale responses).
                if state.group != group || state.range != range {
                    return;
                }
                state.loading = false;
                match result {
                    Ok((rows, source)) => {
                        state.rows = rows;
                        state.source_label = source;
                        state.error = None;
                        state.selected = 0;
                        state.apply_sort();
                        // If detail pane was open, refresh.
                        if state.detail_open && !state.rows.is_empty() {
                            maybe_reload_detail(state, tx, client, fixture);
                        }
                    }
                    Err(e) => {
                        state.rows.clear();
                        state.error = Some(e);
                        state.source_label = "error".into();
                    }
                }
            }
        }
        Msg::DetailLoaded { group, key, result } => {
            if let Screen::Cost(state) = screen {
                if state.group != group {
                    return;
                }
                let current_key = state.rows.get(state.selected).map(|r| r.key.as_str());
                if current_key != Some(key.as_str()) {
                    return;
                }
                state.detail_loading = false;
                match result {
                    Ok(d) => {
                        state.detail = d;
                        state.detail_error = None;
                    }
                    Err(e) => {
                        state.detail.clear();
                        state.detail_error = Some(e);
                    }
                }
            }
        }
    }
}

fn spawn_cost_load(
    tx: &mpsc::UnboundedSender<Msg>,
    client: Option<Arc<Client>>,
    fixture: Option<Arc<Fixture>>,
    warehouse_id: String,
    group: GroupBy,
    range: TimeRange,
) {
    let tx2 = tx.clone();
    tokio::spawn(async move {
        let result = load_cost(client, fixture, warehouse_id, group, range).await;
        let _ = tx2.send(Msg::CostLoaded { group, range, result });
    });
}

fn spawn_detail_load(
    tx: &mpsc::UnboundedSender<Msg>,
    client: Option<Arc<Client>>,
    fixture: Option<Arc<Fixture>>,
    warehouse_id: String,
    group: GroupBy,
    range: TimeRange,
    key: String,
) {
    let tx2 = tx.clone();
    tokio::spawn(async move {
        let result = load_detail(client, fixture, warehouse_id, group, range, key.clone()).await;
        let _ = tx2.send(Msg::DetailLoaded { group, key, result });
    });
}

async fn load_cost(
    client: Option<Arc<Client>>,
    fixture: Option<Arc<Fixture>>,
    warehouse_id: String,
    group: GroupBy,
    range: TimeRange,
) -> Result<(Vec<CostRow>, String), String> {
    if let Some(c) = client {
        match run_cost_live(&c, &warehouse_id, group, range).await {
            Ok(rows) => return Ok((rows, "live".into())),
            Err(e) => {
                eprintln!("fallback to fixture (cost query failed: {e})");
                if let Some(f) = fixture.as_ref() {
                    let rows = f.cost_rows();
                    return Ok((rows, format!("fixture (fallback: {e})")));
                }
                return Err(format!("{e}"));
            }
        }
    }
    if let Some(f) = fixture.as_ref() {
        return Ok((f.cost_rows(), "fixture".into()));
    }
    Err("no client and no fixture available".into())
}

async fn load_detail(
    client: Option<Arc<Client>>,
    fixture: Option<Arc<Fixture>>,
    warehouse_id: String,
    group: GroupBy,
    range: TimeRange,
    key: String,
) -> Result<Vec<DetailRow>, String> {
    if let Some(c) = client {
        match run_detail_live(&c, &warehouse_id, group, range, &key).await {
            Ok(rows) => return Ok(rows),
            Err(e) => {
                eprintln!("fallback to fixture (detail query failed: {e})");
                if let Some(f) = fixture.as_ref() {
                    return Ok(f.details_for(&key));
                }
                return Err(format!("{e}"));
            }
        }
    }
    if let Some(f) = fixture.as_ref() {
        return Ok(f.details_for(&key));
    }
    Err("no client and no fixture available".into())
}

async fn run_cost_live(
    client: &Client,
    warehouse_id: &str,
    group: GroupBy,
    range: TimeRange,
) -> Result<Vec<CostRow>> {
    // Prefer account_prices; probe first, fall back to list_prices.
    let price_table = resolve_price_table(client, warehouse_id).await;

    let sql = query::render_cost_sql(group, price_table);
    let (cs, ce, ps, pe) = query::derive_windows(range.days());
    // :start_date / :end_date bound the outer priced_usage filter over the union of
    // previous + current windows. (:curr_start / :curr_end / :prev_start / :prev_end
    // drive the CASE aggregates.)
    let params = vec![
        Param::date("start_date", ps.to_string()),
        Param::date("end_date", ce.to_string()),
        Param::date("curr_start", cs.to_string()),
        Param::date("curr_end", ce.to_string()),
        Param::date("prev_start", ps.to_string()),
        Param::date("prev_end", pe.to_string()),
    ];
    let r = client.query(warehouse_id, &sql, params).await?;
    Ok(r.rows
        .into_iter()
        .map(|row| {
            let key = row
                .first()
                .map(json_to_string)
                .unwrap_or_else(|| "?".into());
            let current = row.get(1).and_then(json_to_f64);
            let previous = row.get(2).and_then(json_to_f64);
            CostRow::new(key, current, previous)
        })
        .collect())
}

async fn run_detail_live(
    client: &Client,
    warehouse_id: &str,
    group: GroupBy,
    range: TimeRange,
    group_value: &str,
) -> Result<Vec<DetailRow>> {
    let price_table = resolve_price_table(client, warehouse_id).await;
    let sql = query::render_detail_sql(group, price_table);
    let (cs, ce, _ps, _pe) = query::derive_windows(range.days());
    let params = vec![
        Param::date("curr_start", cs.to_string()),
        Param::date("curr_end", ce.to_string()),
        Param::string("group_value", group_value),
    ];
    let r = client.query(warehouse_id, &sql, params).await?;
    Ok(r.rows
        .into_iter()
        .map(|row| {
            let line_item = row
                .first()
                .map(json_to_string)
                .unwrap_or_else(|| "?".into());
            let cost = row.get(1).and_then(json_to_f64).unwrap_or(0.0);
            DetailRow { line_item, cost }
        })
        .collect())
}

/// All-or-nothing pricing resolution: probe account_prices; if queryable and non-empty use it,
/// otherwise fall back to list_prices. Matches `pricing.py`.
async fn resolve_price_table(client: &Client, warehouse_id: &str) -> &'static str {
    let probe = client
        .query(
            warehouse_id,
            "SELECT COUNT(*) FROM system.billing.account_prices",
            vec![],
        )
        .await;
    match probe {
        Ok(r) => {
            let n = r
                .rows
                .first()
                .and_then(|row| row.first())
                .and_then(json_to_f64)
                .unwrap_or(0.0);
            if n > 0.0 {
                query::ACCOUNT_PRICES
            } else {
                query::LIST_PRICES
            }
        }
        Err(_) => query::LIST_PRICES,
    }
}

fn json_to_string(v: &serde_json::Value) -> String {
    match v {
        serde_json::Value::String(s) => s.clone(),
        serde_json::Value::Null => String::new(),
        other => other.to_string(),
    }
}

fn json_to_f64(v: &serde_json::Value) -> Option<f64> {
    match v {
        serde_json::Value::Null => None,
        serde_json::Value::Number(n) => n.as_f64(),
        serde_json::Value::String(s) => s.parse::<f64>().ok(),
        _ => None,
    }
}


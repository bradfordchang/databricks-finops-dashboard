//! Non-interactive smoke test: load fixture, build cost state, render one frame
//! into a TestBackend buffer. Verifies the app is wired correctly without needing
//! a live TTY or network.

use std::path::PathBuf;

use ratatui::{Terminal, backend::TestBackend};

// Pull in the binary crate's modules via path-inclusion so tests don't require
// a separate lib target.
#[allow(dead_code)]
#[path = "../src/app.rs"]
mod app;
#[allow(dead_code)]
#[path = "../src/config.rs"]
mod config;
#[allow(dead_code)]
#[path = "../src/databricks.rs"]
mod databricks;
#[allow(dead_code)]
#[path = "../src/fixture.rs"]
mod fixture;
#[allow(dead_code)]
#[path = "../src/query.rs"]
mod query;
#[allow(dead_code)]
#[path = "../src/ui.rs"]
mod ui;

use app::{CostState, Screen};
use fixture::Fixture;
use query::{GroupBy, TimeRange};

fn fixture_path() -> PathBuf {
    let manifest = env!("CARGO_MANIFEST_DIR");
    PathBuf::from(manifest).join("../tests/fixtures/bakeoff_cost_rows.json")
}

#[test]
fn fixture_loads_and_renders_cost_frame() {
    let fx = Fixture::load(&fixture_path()).expect("load fixture");
    let mut state = CostState::new(
        "wh".into(),
        "demo".into(),
        GroupBy::Product,
        TimeRange::D30,
    );
    state.rows = fx.cost_rows();
    state.loading = false;
    state.source_label = "fixture".into();
    state.apply_sort();

    assert!(!state.rows.is_empty(), "fixture should include rows");
    assert_eq!(state.rows[0].key, "JOBS", "sort by current desc puts JOBS first");

    let backend = TestBackend::new(120, 30);
    let mut term = Terminal::new(backend).unwrap();
    let screen = Screen::Cost(state);
    term.draw(|f| ui::render(f, &screen)).unwrap();
    let buf = term.backend().buffer().clone();
    let rendered = buffer_to_string(&buf);
    assert!(rendered.contains("cost by product"));
    assert!(rendered.contains("JOBS"));
}

#[test]
fn empty_state_does_not_panic() {
    let mut state = CostState::new(
        "wh".into(),
        "demo".into(),
        GroupBy::Product,
        TimeRange::D7,
    );
    state.loading = false;
    let backend = TestBackend::new(120, 30);
    let mut term = Terminal::new(backend).unwrap();
    let screen = Screen::Cost(state);
    term.draw(|f| ui::render(f, &screen)).unwrap();
}

#[test]
fn error_state_does_not_panic() {
    let mut state = CostState::new(
        "wh".into(),
        "demo".into(),
        GroupBy::Sku,
        TimeRange::D90,
    );
    state.loading = false;
    state.error = Some("bogus warehouse id".into());
    let backend = TestBackend::new(120, 30);
    let mut term = Terminal::new(backend).unwrap();
    let screen = Screen::Cost(state);
    term.draw(|f| ui::render(f, &screen)).unwrap();
    let buf = term.backend().buffer().clone();
    let rendered = buffer_to_string(&buf);
    assert!(rendered.contains("Error"));
}

#[test]
fn picker_renders_loading_then_list() {
    let backend = TestBackend::new(120, 30);
    let mut term = Terminal::new(backend).unwrap();
    let screen = Screen::WarehousePicker {
        warehouses: vec![
            databricks::Warehouse {
                id: "abc123".into(),
                name: "analytics".into(),
                state: Some("RUNNING".into()),
            },
        ],
        selected: 0,
        loading: false,
        error: None,
    };
    term.draw(|f| ui::render(f, &screen)).unwrap();
    let buf = term.backend().buffer().clone();
    let rendered = buffer_to_string(&buf);
    assert!(rendered.contains("Select SQL warehouse"));
    assert!(rendered.contains("analytics"));
}

fn buffer_to_string(buf: &ratatui::buffer::Buffer) -> String {
    let mut out = String::new();
    let area = buf.area();
    for y in 0..area.height {
        for x in 0..area.width {
            out.push_str(buf.get(x, y).symbol());
        }
        out.push('\n');
    }
    out
}

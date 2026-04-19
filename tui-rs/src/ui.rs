//! Rendering — pure functions from state -> ratatui Frame.

use ratatui::{
    Frame,
    layout::{Alignment, Constraint, Direction, Layout, Rect},
    style::{Color, Modifier, Style},
    text::{Line, Span},
    widgets::{Block, Borders, Cell, Clear, List, ListItem, ListState, Paragraph, Row, Table, TableState, Wrap},
};

use crate::app::{CostState, Screen, SortKey};

pub fn render(f: &mut Frame, screen: &Screen) {
    match screen {
        Screen::WarehousePicker { warehouses, selected, loading, error } => {
            render_picker(f, warehouses, *selected, *loading, error.as_deref());
        }
        Screen::Cost(state) => render_cost(f, state),
    }
}

fn render_picker(
    f: &mut Frame,
    warehouses: &[crate::databricks::Warehouse],
    selected: usize,
    loading: bool,
    error: Option<&str>,
) {
    let area = centered(f.size(), 70, 60);
    f.render_widget(Clear, area);

    let block = Block::default()
        .borders(Borders::ALL)
        .title(" Select SQL warehouse ")
        .title_alignment(Alignment::Center)
        .style(Style::default().fg(Color::White));
    let inner = block.inner(area);
    f.render_widget(block, area);

    let rows = Layout::default()
        .direction(Direction::Vertical)
        .constraints([Constraint::Min(1), Constraint::Length(1)])
        .split(inner);

    if loading {
        let p = Paragraph::new("Loading warehouses…")
            .style(Style::default().fg(Color::Yellow));
        f.render_widget(p, rows[0]);
    } else if let Some(err) = error {
        let p = Paragraph::new(format!("Error: {err}"))
            .style(Style::default().fg(Color::Red))
            .wrap(Wrap { trim: true });
        f.render_widget(p, rows[0]);
    } else if warehouses.is_empty() {
        let p = Paragraph::new("No warehouses visible for this profile.")
            .style(Style::default().fg(Color::Gray));
        f.render_widget(p, rows[0]);
    } else {
        let items: Vec<ListItem> = warehouses
            .iter()
            .map(|w| {
                let state = w.state.clone().unwrap_or_else(|| "?".into());
                ListItem::new(format!("{:<28}  {:<10}  {}", w.name, state, w.id))
            })
            .collect();
        let list = List::new(items)
            .highlight_style(
                Style::default()
                    .bg(Color::Blue)
                    .fg(Color::White)
                    .add_modifier(Modifier::BOLD),
            )
            .highlight_symbol(" > ");
        let mut ls = ListState::default();
        ls.select(Some(selected));
        f.render_stateful_widget(list, rows[0], &mut ls);
    }

    let hint = Paragraph::new("↑/↓ navigate   enter confirm   q quit")
        .style(Style::default().fg(Color::DarkGray))
        .alignment(Alignment::Center);
    f.render_widget(hint, rows[1]);
}

fn render_cost(f: &mut Frame, state: &CostState) {
    let size = f.size();
    let root = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Length(1), // header
            Constraint::Min(5),    // body
            Constraint::Length(1), // footer
        ])
        .split(size);

    // Header
    let header = Line::from(vec![
        Span::styled(
            " databricks-finops / cost ",
            Style::default()
                .fg(Color::White)
                .bg(Color::Blue)
                .add_modifier(Modifier::BOLD),
        ),
        Span::raw(format!(
            "  warehouse: {}   group: {}   range: {}   source: {}",
            state.warehouse_label,
            state.group.label(),
            state.range.label(),
            state.source_label,
        )),
    ]);
    f.render_widget(Paragraph::new(header), root[0]);

    // Body: split for detail pane if open
    let body_chunks: Vec<Rect> = if state.detail_open {
        Layout::default()
            .direction(Direction::Horizontal)
            .constraints([Constraint::Percentage(60), Constraint::Percentage(40)])
            .split(root[1])
            .to_vec()
    } else {
        vec![root[1]]
    };

    render_table(f, body_chunks[0], state);
    if state.detail_open {
        render_detail(f, body_chunks[1], state);
    }

    // Footer
    let footer = Line::from(vec![Span::styled(
        " q quit  r refresh  g group  t range  ↑/↓ row  enter detail ",
        Style::default().fg(Color::DarkGray),
    )]);
    f.render_widget(Paragraph::new(footer), root[2]);
}

fn render_table(f: &mut Frame, area: Rect, state: &CostState) {
    let title = format!(
        " cost by {} — last {}  (rows: {}) ",
        state.group.label(),
        state.range.label(),
        state.rows.len()
    );
    let block = Block::default().borders(Borders::ALL).title(title);

    if state.loading {
        let p = Paragraph::new("Loading cost data…")
            .style(Style::default().fg(Color::Yellow))
            .block(block);
        f.render_widget(p, area);
        return;
    }
    if let Some(err) = &state.error {
        let p = Paragraph::new(format!("Error: {err}\n\nPress r to retry."))
            .style(Style::default().fg(Color::Red))
            .wrap(Wrap { trim: true })
            .block(block);
        f.render_widget(p, area);
        return;
    }
    if state.rows.is_empty() {
        let p = Paragraph::new("No rows returned for this window. Try r or adjust t.")
            .style(Style::default().fg(Color::Gray))
            .block(block);
        f.render_widget(p, area);
        return;
    }

    let header = Row::new(vec![
        Cell::from(sort_marker("key", state, SortKey::Key)),
        Cell::from(sort_marker("current", state, SortKey::Current)),
        Cell::from(sort_marker("previous", state, SortKey::Previous)),
        Cell::from(sort_marker("Δ %", state, SortKey::DeltaPct)),
        Cell::from(sort_marker("Δ $", state, SortKey::DeltaAbs)),
    ])
    .style(
        Style::default()
            .fg(Color::White)
            .add_modifier(Modifier::BOLD),
    )
    .height(1);

    let rows: Vec<Row> = state
        .rows
        .iter()
        .map(|r| {
            let d_abs = r.delta_abs();
            let d_pct = r.delta_pct();
            let delta_style = match d_abs {
                Some(v) if v > 0.0 => Style::default().fg(Color::Red),
                Some(v) if v < 0.0 => Style::default().fg(Color::Green),
                _ => Style::default().fg(Color::Gray),
            };
            Row::new(vec![
                Cell::from(r.key.clone()),
                Cell::from(fmt_money(r.current)).style(Style::default().fg(Color::White)),
                Cell::from(fmt_money(r.previous)).style(Style::default().fg(Color::DarkGray)),
                Cell::from(fmt_pct(d_pct)).style(delta_style),
                Cell::from(fmt_money(d_abs)).style(delta_style),
            ])
        })
        .collect();

    let widths = [
        Constraint::Percentage(30),
        Constraint::Percentage(18),
        Constraint::Percentage(18),
        Constraint::Percentage(14),
        Constraint::Percentage(20),
    ];

    let table = Table::new(rows, widths)
        .header(header)
        .block(block)
        .highlight_style(
            Style::default()
                .bg(Color::Blue)
                .fg(Color::White)
                .add_modifier(Modifier::BOLD),
        )
        .highlight_symbol(" > ");

    let mut ts = TableState::default();
    ts.select(Some(state.selected));
    f.render_stateful_widget(table, area, &mut ts);
}

fn render_detail(f: &mut Frame, area: Rect, state: &CostState) {
    let key = state
        .rows
        .get(state.selected)
        .map(|r| r.key.clone())
        .unwrap_or_default();
    let block = Block::default()
        .borders(Borders::ALL)
        .title(format!(" top 5 line items — {key} "));

    if state.detail_loading {
        let p = Paragraph::new("Loading detail…")
            .style(Style::default().fg(Color::Yellow))
            .block(block);
        f.render_widget(p, area);
        return;
    }
    if let Some(err) = &state.detail_error {
        let p = Paragraph::new(format!("Error: {err}"))
            .style(Style::default().fg(Color::Red))
            .wrap(Wrap { trim: true })
            .block(block);
        f.render_widget(p, area);
        return;
    }
    if state.detail.is_empty() {
        let p = Paragraph::new("No line items.")
            .style(Style::default().fg(Color::Gray))
            .block(block);
        f.render_widget(p, area);
        return;
    }

    let rows: Vec<Row> = state
        .detail
        .iter()
        .map(|d| {
            Row::new(vec![
                Cell::from(d.line_item.clone()),
                Cell::from(fmt_money(Some(d.cost))).style(Style::default().fg(Color::White)),
            ])
        })
        .collect();
    let table = Table::new(
        rows,
        [Constraint::Percentage(65), Constraint::Percentage(35)],
    )
    .header(
        Row::new(vec!["line item", "cost"])
            .style(Style::default().add_modifier(Modifier::BOLD)),
    )
    .block(block);
    f.render_widget(table, area);
}

fn sort_marker(label: &str, s: &CostState, key: SortKey) -> String {
    if s.sort == key {
        let arrow = if s.sort_desc { "▼" } else { "▲" };
        format!("{label} {arrow}")
    } else {
        label.to_string()
    }
}

fn fmt_money(v: Option<f64>) -> String {
    match v {
        Some(n) => format!("${:>12.2}", n),
        None => "            —".into(),
    }
}

fn fmt_pct(v: Option<f64>) -> String {
    match v {
        Some(n) => format!("{:>+8.2}%", n),
        None => "      —".into(),
    }
}

fn centered(area: Rect, pct_x: u16, pct_y: u16) -> Rect {
    let v = Layout::default()
        .direction(Direction::Vertical)
        .constraints([
            Constraint::Percentage((100 - pct_y) / 2),
            Constraint::Percentage(pct_y),
            Constraint::Percentage((100 - pct_y) / 2),
        ])
        .split(area)[1];
    Layout::default()
        .direction(Direction::Horizontal)
        .constraints([
            Constraint::Percentage((100 - pct_x) / 2),
            Constraint::Percentage(pct_x),
            Constraint::Percentage((100 - pct_x) / 2),
        ])
        .split(v)[1]
}

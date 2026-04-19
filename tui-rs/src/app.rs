//! App state: what's on screen, what's selected, what's loading.

use crate::databricks::Warehouse;
use crate::query::{GroupBy, TimeRange};

#[derive(Debug, Clone)]
pub struct CostRow {
    pub key: String,
    pub current: Option<f64>,
    pub previous: Option<f64>,
}

impl CostRow {
    pub fn new(key: String, current: Option<f64>, previous: Option<f64>) -> Self {
        Self { key, current, previous }
    }
    pub fn delta_abs(&self) -> Option<f64> {
        match (self.current, self.previous) {
            (Some(c), Some(p)) => Some(c - p),
            _ => None,
        }
    }
    pub fn delta_pct(&self) -> Option<f64> {
        match (self.current, self.previous) {
            (Some(c), Some(p)) if p.abs() > f64::EPSILON => Some(((c - p) / p) * 100.0),
            _ => None,
        }
    }
}

#[derive(Debug, Clone)]
pub struct DetailRow {
    pub line_item: String,
    pub cost: f64,
}

/// What is the app currently showing?
#[derive(Debug, Clone)]
pub enum Screen {
    /// Modal picker at launch.
    WarehousePicker {
        warehouses: Vec<Warehouse>,
        selected: usize,
        loading: bool,
        error: Option<String>,
    },
    /// Main cost table view.
    Cost(CostState),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SortKey {
    Current,
    Previous,
    DeltaPct,
    DeltaAbs,
    Key,
}

#[derive(Debug, Clone)]
pub struct CostState {
    pub warehouse_id: String,
    pub warehouse_label: String,
    pub group: GroupBy,
    pub range: TimeRange,
    pub rows: Vec<CostRow>,
    pub selected: usize,
    pub loading: bool,
    pub error: Option<String>,
    pub detail_open: bool,
    pub detail_loading: bool,
    pub detail: Vec<DetailRow>,
    pub detail_error: Option<String>,
    pub source_label: String, // "live" / "fixture"
    pub sort: SortKey,
    pub sort_desc: bool,
}

impl CostState {
    pub fn new(
        warehouse_id: String,
        warehouse_label: String,
        group: GroupBy,
        range: TimeRange,
    ) -> Self {
        Self {
            warehouse_id,
            warehouse_label,
            group,
            range,
            rows: Vec::new(),
            selected: 0,
            loading: true,
            error: None,
            detail_open: false,
            detail_loading: false,
            detail: Vec::new(),
            detail_error: None,
            source_label: String::from("…"),
            sort: SortKey::Current,
            sort_desc: true,
        }
    }

    pub fn apply_sort(&mut self) {
        let desc = self.sort_desc;
        let sort = self.sort;
        self.rows.sort_by(|a, b| {
            let ord = match sort {
                SortKey::Key => a.key.cmp(&b.key),
                SortKey::Current => cmp_opt(a.current, b.current),
                SortKey::Previous => cmp_opt(a.previous, b.previous),
                SortKey::DeltaPct => cmp_opt(a.delta_pct(), b.delta_pct()),
                SortKey::DeltaAbs => cmp_opt(a.delta_abs(), b.delta_abs()),
            };
            if desc { ord.reverse() } else { ord }
        });
        // Clamp selection.
        if self.selected >= self.rows.len() {
            self.selected = self.rows.len().saturating_sub(1);
        }
    }
}

fn cmp_opt(a: Option<f64>, b: Option<f64>) -> std::cmp::Ordering {
    match (a, b) {
        (Some(x), Some(y)) => x.partial_cmp(&y).unwrap_or(std::cmp::Ordering::Equal),
        (Some(_), None) => std::cmp::Ordering::Greater,
        (None, Some(_)) => std::cmp::Ordering::Less,
        (None, None) => std::cmp::Ordering::Equal,
    }
}

/// Messages delivered to the app from async workers.
#[derive(Debug)]
pub enum Msg {
    WarehousesLoaded(Result<Vec<Warehouse>, String>),
    CostLoaded {
        group: GroupBy,
        range: TimeRange,
        result: Result<(Vec<CostRow>, String), String>, // (rows, source label)
    },
    DetailLoaded {
        group: GroupBy,
        key: String,
        result: Result<Vec<DetailRow>, String>,
    },
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn delta_calculations() {
        let row = CostRow::new("x".into(), Some(110.0), Some(100.0));
        assert!((row.delta_abs().unwrap() - 10.0).abs() < 1e-9);
        assert!((row.delta_pct().unwrap() - 10.0).abs() < 1e-9);

        let zero_prev = CostRow::new("y".into(), Some(5.0), Some(0.0));
        assert!(zero_prev.delta_pct().is_none());

        let missing = CostRow::new("z".into(), None, Some(1.0));
        assert!(missing.delta_abs().is_none());
    }

    #[test]
    fn sort_desc_by_current() {
        let mut s = CostState::new("w".into(), "W".into(), GroupBy::Product, TimeRange::D30);
        s.rows = vec![
            CostRow::new("a".into(), Some(1.0), Some(1.0)),
            CostRow::new("b".into(), Some(3.0), Some(1.0)),
            CostRow::new("c".into(), Some(2.0), Some(1.0)),
        ];
        s.apply_sort();
        assert_eq!(s.rows[0].key, "b");
        assert_eq!(s.rows[1].key, "c");
        assert_eq!(s.rows[2].key, "a");
    }
}

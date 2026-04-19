//! Fixture loader: reads the JSON fallback used when live Databricks is unavailable.

use anyhow::{Context, Result};
use serde::Deserialize;
use std::path::Path;

use crate::app::{CostRow, DetailRow};

#[derive(Debug, Deserialize)]
pub struct Fixture {
    pub group_by: String,
    pub time_range_days: i64,
    pub rows: Vec<FixtureRow>,
    pub details: std::collections::HashMap<String, Vec<FixtureDetail>>,
}

#[derive(Debug, Deserialize)]
pub struct FixtureRow {
    pub key: String,
    pub current_cost: Option<f64>,
    pub previous_cost: Option<f64>,
}

#[derive(Debug, Deserialize)]
pub struct FixtureDetail {
    pub line_item: String,
    pub cost: f64,
}

impl Fixture {
    pub fn load(path: &Path) -> Result<Self> {
        let text = std::fs::read_to_string(path)
            .with_context(|| format!("reading fixture {}", path.display()))?;
        let f: Fixture = serde_json::from_str(&text)
            .with_context(|| format!("parsing fixture {}", path.display()))?;
        Ok(f)
    }

    pub fn cost_rows(&self) -> Vec<CostRow> {
        self.rows
            .iter()
            .map(|r| CostRow::new(r.key.clone(), r.current_cost, r.previous_cost))
            .collect()
    }

    pub fn details_for(&self, key: &str) -> Vec<DetailRow> {
        self.details
            .get(key)
            .map(|v| {
                v.iter()
                    .map(|d| DetailRow {
                        line_item: d.line_item.clone(),
                        cost: d.cost,
                    })
                    .collect()
            })
            .unwrap_or_default()
    }
}

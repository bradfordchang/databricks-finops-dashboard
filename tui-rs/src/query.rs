//! SQL template helpers — ports the pieces of `queries/loader.py` and `windows.py`
//! we need for the cost screen.

use chrono::{Duration, NaiveDate, Utc};

/// Group-by cycling for the cost screen.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum GroupBy {
    Product,
    Workspace,
    Sku,
}

impl GroupBy {
    pub fn label(self) -> &'static str {
        match self {
            GroupBy::Product => "product",
            GroupBy::Workspace => "workspace",
            GroupBy::Sku => "sku",
        }
    }
    pub fn next(self) -> Self {
        match self {
            GroupBy::Product => GroupBy::Workspace,
            GroupBy::Workspace => GroupBy::Sku,
            GroupBy::Sku => GroupBy::Product,
        }
    }
    pub fn group_select(self) -> &'static str {
        match self {
            GroupBy::Product => "product",
            GroupBy::Workspace => "workspace_id",
            GroupBy::Sku => "sku_name",
        }
    }
    pub fn group_by_clause(self) -> &'static str {
        self.group_select()
    }
}

/// Time-range cycling for the cost screen.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TimeRange {
    D7,
    D30,
    D90,
}

impl TimeRange {
    pub fn label(self) -> &'static str {
        match self {
            TimeRange::D7 => "7d",
            TimeRange::D30 => "30d",
            TimeRange::D90 => "90d",
        }
    }
    pub fn days(self) -> i64 {
        match self {
            TimeRange::D7 => 7,
            TimeRange::D30 => 30,
            TimeRange::D90 => 90,
        }
    }
    pub fn next(self) -> Self {
        match self {
            TimeRange::D7 => TimeRange::D30,
            TimeRange::D30 => TimeRange::D90,
            TimeRange::D90 => TimeRange::D7,
        }
    }
}

/// Date window: (curr_start, curr_end, prev_start, prev_end)
pub fn derive_windows(days: i64) -> (NaiveDate, NaiveDate, NaiveDate, NaiveDate) {
    let today = Utc::now().date_naive();
    let curr_end = today;
    let curr_start = today - Duration::days(days - 1);
    let prev_end = curr_start - Duration::days(1);
    let prev_start = prev_end - Duration::days(days - 1);
    (curr_start, curr_end, prev_start, prev_end)
}

/// Render the cost summary SQL, identifier substitutions only; values go through binds.
/// Mirrors queries/cost_summary.sql with account_prices as the preferred table.
pub fn render_cost_sql(group: GroupBy, price_table: &str) -> String {
    let g_select = group.group_select();
    let g_by = group.group_by_clause();
    format!(
        "WITH priced_usage AS (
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
)
SELECT
  {g_select} AS group_key,
  SUM(CASE WHEN usage_date BETWEEN :curr_start AND :curr_end THEN cost END) AS current_cost,
  SUM(CASE WHEN usage_date BETWEEN :prev_start AND :prev_end THEN cost END) AS previous_cost
FROM priced_usage
GROUP BY {g_by}
ORDER BY current_cost DESC NULLS LAST
LIMIT 200",
        price_table = price_table,
        g_select = g_select,
        g_by = g_by,
    )
}

/// Per-group detail SQL: top 5 line items (sku + workspace context depending on group).
pub fn render_detail_sql(group: GroupBy, price_table: &str) -> String {
    // For each group, define a line_item column that makes sense.
    let (where_group, line_item) = match group {
        GroupBy::Product => ("product = :group_value", "sku_name"),
        GroupBy::Workspace => (
            "CAST(workspace_id AS STRING) = :group_value",
            "product",
        ),
        GroupBy::Sku => ("sku_name = :group_value", "workspace_id"),
    };
    format!(
        "WITH priced_usage AS (
  SELECT
    u.workspace_id,
    u.billing_origin_product AS product,
    u.sku_name,
    u.usage_date,
    u.usage_quantity * p.pricing.default AS cost
  FROM system.billing.usage u
  INNER JOIN {price_table} p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :curr_start AND :curr_end
)
SELECT CAST({line_item} AS STRING) AS line_item, SUM(cost) AS cost
FROM priced_usage
WHERE {where_group}
GROUP BY {line_item}
ORDER BY cost DESC NULLS LAST
LIMIT 5",
        price_table = price_table,
        line_item = line_item,
        where_group = where_group,
    )
}

pub const ACCOUNT_PRICES: &str = "system.billing.account_prices";
pub const LIST_PRICES: &str = "system.billing.list_prices";

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn windows_30d_cover_expected_days() {
        let (cs, ce, ps, pe) = derive_windows(30);
        assert_eq!((ce - cs).num_days(), 29);
        assert_eq!((pe - ps).num_days(), 29);
        assert_eq!(pe + Duration::days(1), cs);
    }

    #[test]
    fn sql_substitutes_identifiers_only() {
        let sql = render_cost_sql(GroupBy::Product, ACCOUNT_PRICES);
        assert!(sql.contains("system.billing.account_prices"));
        assert!(sql.contains("GROUP BY product"));
        assert!(sql.contains(":curr_start"));
        assert!(!sql.contains("{price_table}"));
    }
}

-- Audit: week-over-week cost spikes per (workspace_id, product) exceeding :threshold percent.
-- workspace_filter expects alias: u
WITH priced_usage AS (
  SELECT
    u.workspace_id,
    u.billing_origin_product AS product,
    u.usage_date,
    u.custom_tags,
    u.usage_quantity * p.pricing.default AS cost
  FROM system.billing.usage u
  INNER JOIN system.billing.list_prices p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :start_date AND :end_date
    AND u.workspace_id IN (:ws_0)
    AND custom_tags['team'] = :tag_team
),
weekly AS (
  SELECT
    workspace_id,
    product,
    date_trunc('WEEK', usage_date) AS week,
    SUM(cost) AS weekly_cost
  FROM priced_usage
  GROUP BY 1, 2, 3
),
with_lag AS (
  SELECT
    workspace_id,
    product,
    week,
    weekly_cost,
    LAG(weekly_cost) OVER (PARTITION BY workspace_id, product ORDER BY week) AS prev_week
  FROM weekly
)
SELECT
  workspace_id,
  product,
  week,
  weekly_cost,
  prev_week,
  (weekly_cost - prev_week) / NULLIF(prev_week, 0) * 100 AS pct_change
FROM with_lag
WHERE prev_week IS NOT NULL
  AND (weekly_cost - prev_week) / NULLIF(prev_week, 0) * 100 >= :threshold
ORDER BY pct_change DESC

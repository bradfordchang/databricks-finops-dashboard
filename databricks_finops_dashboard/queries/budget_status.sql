-- Budget policy spend: total priced cost per budget_policy_id in the given window.
-- NOTE: This template intentionally does NOT join to system.billing.budget_policy --
-- that table is not documented publicly and its schema is unverified. Only the
-- usage-side link (usage_metadata.budget_policy_id) is documented. Budget-limit
-- comparison is deferred until the policy-table schema is confirmed; the view
-- layer can fall back to the Budget Policy REST API for limits.
WITH priced_usage AS (
  SELECT
    u.usage_metadata.budget_policy_id AS policy_id,
    u.workspace_id,
    u.usage_date,
    u.custom_tags,
    u.usage_quantity * p.pricing.default AS cost
  FROM system.billing.usage u
  INNER JOIN {price_table} p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :start_date AND :end_date
    AND u.usage_metadata.budget_policy_id IS NOT NULL
    {workspace_filter}
    {tag_filter}
)
SELECT policy_id, SUM(cost) AS period_cost
FROM priced_usage
GROUP BY policy_id
ORDER BY period_cost DESC

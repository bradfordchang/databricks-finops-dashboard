-- Cost summary: current vs previous period, grouped per --group-by.
-- Identifier placeholders are substituted by queries/loader.py; filters come
-- from filters.py; values go through named bind parameters.
WITH priced_usage AS (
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
  INNER JOIN system.billing.list_prices p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :start_date AND :end_date
    AND u.workspace_id IN (:ws_0, :ws_1)
    
)
SELECT
  workspace_id, product,
  SUM(CASE WHEN usage_date BETWEEN :curr_start AND :curr_end THEN cost END) AS current_cost,
  SUM(CASE WHEN usage_date BETWEEN :prev_start AND :prev_end THEN cost END) AS previous_cost
FROM priced_usage
GROUP BY workspace_id, product

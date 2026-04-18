-- Monthly cost trend: priced usage rolled up per calendar month.
-- Identifier placeholders are substituted by queries/loader.py; filters come
-- from filters.py; values go through named bind parameters.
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
)
SELECT date_trunc('MONTH', usage_date) AS month, SUM(cost) AS monthly_cost
FROM priced_usage
GROUP BY 1
ORDER BY 1

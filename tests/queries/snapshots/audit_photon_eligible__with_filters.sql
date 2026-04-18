-- Audit: DBU usage on compute where Photon was NOT enabled (product_features.is_photon = false).
-- Costed via the standard priced_usage CTE so results include both DBU quantity and dollar cost.
-- workspace_filter expects alias: u
WITH priced_usage AS (
  SELECT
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
    AND u.usage_unit = 'DBU'
    AND u.product_features.is_photon = false
    AND u.workspace_id IN (:ws_0)
    AND custom_tags['team'] = :tag_team
)
SELECT
  workspace_id,
  product,
  sku_name,
  SUM(usage_quantity) AS dbus,
  SUM(cost) AS cost
FROM priced_usage
GROUP BY workspace_id, product, sku_name
ORDER BY cost DESC

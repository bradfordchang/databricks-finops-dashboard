-- Audit: active warehouses with few queries over the window (candidates for downsizing).
-- system.compute.warehouses has no `state` column; "active" == delete_time IS NULL.
-- Query counts come from system.query.history via qh.compute.warehouse_id (struct field).
-- The warehouses table is aliased as `u` so the shared workspace_filter fragment
-- (which hard-codes `u.workspace_id` in filters.py) resolves correctly here.
SELECT
  u.workspace_id,
  u.warehouse_id,
  u.warehouse_name,
  u.warehouse_type,
  u.warehouse_size,
  COALESCE(qh_agg.query_count, 0) AS query_count,
  qh_agg.uptime_hours
FROM system.compute.warehouses u
LEFT JOIN (
  SELECT
    qh.workspace_id,
    qh.compute.warehouse_id AS warehouse_id,
    COUNT(*) AS query_count,
    TIMESTAMPDIFF(HOUR, MIN(qh.start_time), MAX(qh.end_time)) AS uptime_hours
  FROM system.query.history qh
  WHERE qh.compute.type = 'WAREHOUSE'
    AND qh.start_time >= :start_date
    AND qh.end_time <= :end_date
  GROUP BY qh.workspace_id, qh.compute.warehouse_id
  HAVING TIMESTAMPDIFF(HOUR, MIN(qh.start_time), MAX(qh.end_time)) >= :min_uptime_hours
) qh_agg
  ON qh_agg.workspace_id = u.workspace_id
  AND qh_agg.warehouse_id = u.warehouse_id
WHERE u.delete_time IS NULL
  {workspace_filter}
  AND COALESCE(qh_agg.query_count, 0) <= :max_queries
ORDER BY query_count ASC, u.warehouse_id

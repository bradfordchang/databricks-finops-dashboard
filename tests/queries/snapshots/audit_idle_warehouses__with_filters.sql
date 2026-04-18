-- Audit: active warehouses with few queries over the window (candidates for downsizing).
-- system.compute.warehouses has no `state` column; "active" == delete_time IS NULL.
-- Query counts come from system.query.history via qh.compute.warehouse_id (struct field).
-- query_span_hours is MIN→MAX query time, not actual warehouse uptime. For true uptime, join system.compute.node_timeline (future).
-- workspace_filter expects alias: w
SELECT
  w.workspace_id,
  w.warehouse_id,
  w.warehouse_name,
  w.warehouse_type,
  w.warehouse_size,
  COALESCE(qh_agg.query_count, 0) AS query_count,
  qh_agg.query_span_hours
FROM system.compute.warehouses w
LEFT JOIN (
  SELECT
    qh.workspace_id,
    qh.compute.warehouse_id AS warehouse_id,
    COUNT(*) AS query_count,
    TIMESTAMPDIFF(HOUR, MIN(qh.start_time), MAX(qh.end_time)) AS query_span_hours
  FROM system.query.history qh
  WHERE qh.compute.type = 'WAREHOUSE'
    -- end_date is inclusive: add 1 day because :end_date is a DATE (coerces to midnight).
    AND qh.start_time >= :start_date
    AND qh.start_time < :end_date + INTERVAL 1 DAY
  GROUP BY qh.workspace_id, qh.compute.warehouse_id
) qh_agg
  ON qh_agg.workspace_id = w.workspace_id
  AND qh_agg.warehouse_id = w.warehouse_id
WHERE w.delete_time IS NULL
  AND w.workspace_id IN (:ws_0)
  AND COALESCE(qh_agg.query_count, 0) <= :max_queries
  AND (qh_agg.query_span_hours IS NULL OR qh_agg.query_span_hours >= :min_uptime_hours)
ORDER BY query_count ASC, w.warehouse_id

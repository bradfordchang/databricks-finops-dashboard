-- Audit: active model-serving endpoints with zero invocations over the last :lookback_days days.
-- served_entities is aliased as `u` so the shared workspace_filter fragment
-- (which hard-codes `u.workspace_id` in filters.py) resolves correctly here.
SELECT
  u.workspace_id,
  u.endpoint_id,
  u.endpoint_name,
  u.served_entity_id,
  u.served_entity_name,
  u.entity_type,
  COUNT(eu.served_entity_id) AS request_count,
  MAX(eu.request_time) AS last_request_time
FROM system.serving.served_entities u
LEFT JOIN system.serving.endpoint_usage eu
  ON eu.served_entity_id = u.served_entity_id
  AND eu.request_time >= current_timestamp() - INTERVAL :lookback_days DAYS
WHERE u.endpoint_delete_time IS NULL
  {workspace_filter}
GROUP BY
  u.workspace_id,
  u.endpoint_id,
  u.endpoint_name,
  u.served_entity_id,
  u.served_entity_name,
  u.entity_type
HAVING COUNT(eu.served_entity_id) = 0
ORDER BY u.workspace_id, u.endpoint_name

-- Audit: active model-serving endpoints with zero invocations over the last :lookback_days days.
-- workspace_filter expects alias: se
SELECT
  se.workspace_id,
  se.endpoint_id,
  se.endpoint_name,
  se.served_entity_id,
  se.served_entity_name,
  se.entity_type,
  COUNT(eu.served_entity_id) AS request_count,
  MAX(eu.request_time) AS last_request_time
FROM system.serving.served_entities se
LEFT JOIN system.serving.endpoint_usage eu
  ON eu.served_entity_id = se.served_entity_id
  AND eu.request_time >= current_timestamp() - INTERVAL :lookback_days DAYS
WHERE se.endpoint_delete_time IS NULL
  AND se.workspace_id IN (:ws_0)
GROUP BY
  se.workspace_id,
  se.endpoint_id,
  se.endpoint_name,
  se.served_entity_id,
  se.served_entity_name,
  se.entity_type
HAVING COUNT(eu.served_entity_id) = 0
ORDER BY se.workspace_id, se.endpoint_name

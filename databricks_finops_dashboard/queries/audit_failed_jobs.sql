-- Audit: DBU cost burned on FAILED job runs in [:start_date, :end_date].
-- Joins lakeflow.job_run_timeline to billing.usage via usage_metadata.job_id / job_run_id,
-- and to lakeflow.jobs for the human-readable job name (jobs.name, NOT job_name).
WITH priced_usage AS (
  SELECT
    u.workspace_id,
    u.usage_metadata.job_id AS job_id,
    u.usage_metadata.job_run_id AS job_run_id,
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
    AND u.usage_metadata.job_id IS NOT NULL
    AND u.usage_metadata.job_run_id IS NOT NULL
    {workspace_filter}
    {tag_filter}
)
SELECT
  jrt.workspace_id,
  jrt.job_id,
  j.name AS job_name,
  jrt.run_id,
  MIN(jrt.period_start_time) AS run_start,
  MAX(jrt.period_end_time) AS run_end,
  MAX(jrt.termination_code) AS termination_code,
  SUM(pu.usage_quantity) AS dbus,
  SUM(pu.cost) AS cost
FROM system.lakeflow.job_run_timeline jrt
LEFT JOIN system.lakeflow.jobs j
  ON j.job_id = jrt.job_id
  AND j.workspace_id = jrt.workspace_id
LEFT JOIN priced_usage pu
  ON pu.workspace_id = jrt.workspace_id
  AND pu.job_id = jrt.job_id
  AND pu.job_run_id = jrt.run_id
WHERE jrt.result_state = 'FAILED'
  AND jrt.period_start_time >= :start_date
  AND jrt.period_end_time <= :end_date
GROUP BY jrt.workspace_id, jrt.job_id, j.name, jrt.run_id
ORDER BY cost DESC NULLS LAST

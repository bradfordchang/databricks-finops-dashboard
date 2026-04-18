-- audit_failed_jobs: report DBU cost of failed job runs.
-- system.lakeflow.job_run_timeline is time-sliced at up to 1 hour per row; the
-- result_state column is only populated on the terminal row. We pick run_ids
-- whose terminal row is FAILED, then join back to all slices of those run_ids
-- to compute the full run span. Cost is derived via priced_usage joined on
-- usage_metadata.{job_id, job_run_id}.
-- workspace_filter expects alias: jrt
WITH priced_usage AS (
  SELECT
    u.account_id,
    u.workspace_id,
    u.sku_name,
    u.usage_date,
    u.usage_start_time,
    u.usage_end_time,
    u.custom_tags,
    u.usage_metadata,
    u.usage_quantity * p.pricing.default AS cost
  FROM system.billing.usage u
  INNER JOIN system.billing.list_prices p
    ON u.cloud = p.cloud
    AND u.sku_name = p.sku_name
    AND u.usage_start_time >= p.price_start_time
    AND (u.usage_end_time <= p.price_end_time OR p.price_end_time IS NULL)
  WHERE u.usage_date BETWEEN :start_date AND :end_date
    AND custom_tags['team'] = :tag_team
),
failed_runs AS (
  -- terminal slices only: FAILED runs whose terminal slice lands in the window
  SELECT
    jrt.workspace_id,
    jrt.job_id,
    jrt.run_id,
    jrt.termination_code
  FROM system.lakeflow.job_run_timeline jrt
  WHERE jrt.result_state = 'FAILED'
    AND jrt.period_start_time >= :start_date
    AND jrt.period_start_time < :end_date + INTERVAL 1 DAY
    AND jrt.workspace_id IN (:ws_0)
),
run_spans AS (
  -- full run span: join back to every slice of each failed run
  SELECT
    fr.workspace_id,
    fr.job_id,
    fr.run_id,
    fr.termination_code,
    MIN(jrt.period_start_time) AS run_start,
    MAX(jrt.period_end_time) AS run_end
  FROM failed_runs fr
  JOIN system.lakeflow.job_run_timeline jrt
    ON jrt.workspace_id = fr.workspace_id
    AND jrt.job_id = fr.job_id
    AND jrt.run_id = fr.run_id
  GROUP BY 1, 2, 3, 4
),
run_costs AS (
  SELECT
    rs.workspace_id,
    rs.job_id,
    rs.run_id,
    SUM(pu.cost) AS run_cost
  FROM run_spans rs
  LEFT JOIN priced_usage pu
    ON pu.workspace_id = rs.workspace_id
    AND pu.usage_metadata.job_id = rs.job_id
    AND pu.usage_metadata.job_run_id = rs.run_id
  GROUP BY 1, 2, 3
)
SELECT
  rs.workspace_id,
  rs.job_id,
  j.name AS job_name,
  rs.run_id,
  rs.termination_code,
  rs.run_start,
  rs.run_end,
  COALESCE(rc.run_cost, 0) AS run_cost
FROM run_spans rs
LEFT JOIN system.lakeflow.jobs j
  ON j.job_id = rs.job_id
  AND j.workspace_id = rs.workspace_id
  AND j.delete_time IS NULL
LEFT JOIN run_costs rc
  ON rc.workspace_id = rs.workspace_id
  AND rc.job_id = rs.job_id
  AND rc.run_id = rs.run_id
ORDER BY run_cost DESC NULLS LAST, rs.run_start DESC

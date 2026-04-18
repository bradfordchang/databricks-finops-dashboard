# System-table schema reference (verified 2026-04-17)

Working reference for SQL-writing tasks. Sourced from the AWS Databricks docs at
`https://docs.databricks.com/aws/en/admin/system-tables/` and subpages. Only
columns we expect to touch are listed; the rest are skipped to keep this short.

Flagged surprises are marked `!!` — read those first.

## system.billing.usage

Source: `/admin/system-tables/billing`.

| Column | Type | Notes |
|---|---|---|
| `record_id` | string | |
| `account_id` | string | |
| `workspace_id` | string | |
| `sku_name` | string | join key to `list_prices` |
| `cloud` | string | join key to `list_prices` |
| `usage_start_time` | timestamp | join key; used against `price_start_time` |
| `usage_end_time` | timestamp | join key; used against `price_end_time` |
| `usage_date` | date | primary partition for our `WHERE` / period filters |
| `custom_tags` | `map<string,string>` | access as `custom_tags['key']` |
| `usage_unit` | string | `DBU`, `GPU_HOUR`, `STORAGE_BYTES`, etc. |
| `usage_quantity` | decimal | |
| `billing_origin_product` | string | our `product` grouping dimension |
| `usage_type` | string | |
| `record_type` | string | |
| `ingestion_date` | date | |
| `usage_metadata` | struct | see below |
| `identity_metadata` | struct | see below |
| `product_features` | struct | see below |

### `usage_metadata` struct (all fields string)

`cluster_id`, `job_id`, `warehouse_id`, `instance_pool_id`, `node_type`,
`job_run_id`, `notebook_id`, `dlt_pipeline_id`, `endpoint_name`, `endpoint_id`,
`dlt_update_id`, `dlt_maintenance_id`, `metastore_id`, `run_name`, `job_name`,
`notebook_path`, `central_clean_room_id`, `source_region`, `destination_region`,
`app_id`, `app_name`, `private_endpoint_name`, `budget_policy_id`,
`storage_api_type`, `ai_runtime_workload_id`, `uc_table_catalog`,
`uc_table_schema`, `uc_table_name`, `database_instance_id`,
`sharing_materialization_id`, `usage_policy_id`, `agent_bricks_id`,
`base_environment_id`, `schema_id`, `table_id`.

!! `usage_metadata.budget_policy_id` exists — this (not `custom_tags`) is the
canonical link from a usage row to a budget policy. Serverless usage also
propagates the policy's tags to `custom_tags`, but `budget_policy_id` is the
stable ID.

### `identity_metadata` struct

- `run_as` (string)
- `owned_by` (string)
- `created_by` (string)

### `product_features` struct

- `jobs_tier` (string: `LIGHT` | `CLASSIC` | null)
- `sql_tier` (string: `CLASSIC` | `PRO` | null)
- `dlt_tier` (string: `CORE` | `PRO` | `ADVANCED` | null)
- `is_serverless` (boolean | null)
- `is_photon` (boolean | null) — use this for the Photon audit
- `serving_type` (string | null)
- `offering_type` (string | null)
- `performance_target` (string | null)
- `ai_runtime.compute_type` (string | null)
- `model_serving.offering_type` (string | null)
- `ai_gateway.feature_type` (string | null)
- `serverless_gpu.workload_type` (string | null)
- `ai_functions.ai_function` (string | null)
- `networking.connectivity_type` (string)
- `agent_bricks.problem_type` (string | null)
- `agent_bricks.workload_type` (string | null)

## system.billing.list_prices

Source: `/admin/system-tables/pricing`.

| Column | Type |
|---|---|
| `price_start_time` | timestamp |
| `price_end_time` | timestamp (null = currently in effect) |
| `account_id` | string |
| `sku_name` | string |
| `cloud` | string |
| `currency_code` | string (today only `USD`) |
| `usage_unit` | string (`DBU`, `GPU_HOUR`, etc.) |
| `pricing` | struct — see below |

### `pricing` struct

!! Exact paths — the plan's SQL templates use `pricing.default`, which matches
what the docs describe as the base list price.

- `pricing.default` — base list price (string, USD) **← what our SQL uses**
- `pricing.promotional.default` — promotional rate when active
- `pricing.effective_list.default` — resolved effective price after any promo

For our list-price join, `pricing.default` is correct. If we ever want the
"price the customer would actually pay on list" (post-promo), switch to
`pricing.effective_list.default`. `account_prices` is the canonical source for
negotiated prices — see below.

## system.billing.account_prices

!! **Not documented** on the public docs site as of 2026-04-17. Our spec treats
it as a preview table and probes for its existence at runtime (see
`pricing.py`). Assume it is schema-compatible with `list_prices` — same
`sku_name` / `cloud` / `usage_unit` / `currency_code` / `price_start_time` /
`price_end_time` / `pricing` struct shape — since that is what the probe-and-
swap pattern in the design spec requires. Confirm with `DESCRIBE TABLE` once we
have a workspace where it is enabled. Do NOT assume additional fields exist.

## system.billing.budget_policy

!! **Not documented** on the public docs site as of 2026-04-17. The public
"serverless budget policies" page describes the feature but documents linkage
via `custom_tags` and (per `usage_metadata`) `budget_policy_id`, not via a
dedicated system table.

Implication for the budget-status query (currently sketched in the spec):
- Either the table does not exist yet and the budget-status query must be
  re-shaped around `usage_metadata.budget_policy_id` + the Budget Policy REST
  API (not a system table), **or**
- The table exists under a different name / preview path that we discover at
  implementation time via `SHOW TABLES IN system.billing`.

Flagged for a follow-up spike in Phase 2. Do not write the `budget_status.sql`
template blind — verify first.

## system.compute.clusters

Source: `/admin/system-tables/compute`.

| Column | Type |
|---|---|
| `account_id` | string |
| `workspace_id` | string |
| `cluster_id` | string |
| `cluster_name` | string |
| `owned_by` | string |
| `create_time` | timestamp |
| `delete_time` | timestamp |
| `driver_node_type` | string |
| `worker_node_type` | string |
| `worker_count` | bigint |
| `min_autoscale_workers` | bigint |
| `max_autoscale_workers` | bigint |
| `auto_termination_minutes` | bigint |
| `enable_elastic_disk` | boolean |
| `tags` | `map<string,string>` |
| `cluster_source` | string |
| `init_scripts` | `array<string>` |
| `aws_attributes` / `azure_attributes` / `gcp_attributes` | struct |
| `driver_instance_pool_id` | string |
| `worker_instance_pool_id` | string |
| `dbr_version` | string |
| `change_time` | timestamp |
| `change_date` | date |
| `data_security_mode` | string |
| `policy_id` | string |

## system.compute.warehouses

Source: `/admin/system-tables/warehouses` (separate page from `compute.html`,
which only covers clusters / node_types / node_timeline).

| Column | Type |
|---|---|
| `warehouse_id` | string |
| `workspace_id` | string |
| `account_id` | string |
| `warehouse_name` | string |
| `warehouse_type` | string (`CLASSIC` / `PRO` / `SERVERLESS`) |
| `warehouse_channel` | string (`CURRENT` / `PREVIEW`) |
| `warehouse_size` | string (`2X_SMALL` … `5X_LARGE`) |
| `min_clusters` | int |
| `max_clusters` | int |
| `auto_stop_minutes` | int |
| `tags` | `map<string,string>` |
| `change_time` | timestamp |
| `delete_time` | timestamp (null = active) |

!! No `state` / `is_running` column — idle-warehouse audit cannot just read a
flag. Derive uptime from `node_timeline` or from query-history gaps.

## system.compute.node_timeline

Useful alongside `warehouses` for idle detection.

Key columns: `account_id`, `workspace_id`, `cluster_id`, `instance_id`,
`start_time`, `end_time`, `driver` (bool), CPU / mem / network / disk metrics,
`node_type`, `private_ip`.

## system.lakeflow.jobs

Source: `/admin/system-tables/jobs`.

| Column | Type | Notes |
|---|---|---|
| `account_id` | string | |
| `workspace_id` | string | |
| `job_id` | string | |
| `name` | string | !! not `job_name` — it's just `name` |
| `description` | string | |
| `creator_id` | string | |
| `tags` | `map<string,string>` | |
| `change_time` | timestamp | |
| `delete_time` | timestamp | |
| `run_as` | string | |
| `trigger` | struct | |
| `trigger_type` | string | |
| `run_as_user_name` | string | |
| `creator_user_name` | string | |
| `paused` | boolean | |
| `timeout_seconds` | long | |
| `health_rules` | array | |
| `deployment` | struct | |
| `create_time` | timestamp | |

## system.lakeflow.job_run_timeline

| Column | Type |
|---|---|
| `account_id` | string |
| `workspace_id` | string |
| `job_id` | string |
| `run_id` | string |
| `period_start_time` | timestamp |
| `period_end_time` | timestamp |
| `trigger_type` | string |
| `run_type` | string (`JOB_RUN`, `SUBMIT_RUN`, `WORKFLOW_RUN`) |
| `run_name` | string |
| `compute_ids` | `array<string>` |
| `result_state` | string (`SUCCEEDED`, `FAILED`, `SKIPPED`, etc.) |
| `termination_code` | string |
| `job_parameters` | `map<string,string>` |
| `source_task_run_id` | string |
| `root_task_run_id` | string |
| `compute` | array |
| `termination_type` | string |
| `setup_duration_seconds` / `queue_duration_seconds` / `run_duration_seconds` / `cleanup_duration_seconds` / `execution_duration_seconds` | long |

!! To get a job's cost, join `job_run_timeline.job_id` ↔
`usage.usage_metadata.job_id` (and similarly `run_id` ↔
`usage_metadata.job_run_id`), not via `custom_tags`.

## system.lakeflow.pipelines

| Column | Type |
|---|---|
| `account_id` | string |
| `workspace_id` | string |
| `pipeline_id` | string |
| `pipeline_type` | string (`ETL_PIPELINE`, `MATERIALIZED_VIEW`, `STREAMING_TABLE`, `INGESTION_PIPELINE`, `INGESTION_GATEWAY`) |
| `name` | string |
| `created_by` | string |
| `run_as` | string |
| `tags` | `map<string,string>` |
| `settings` | struct (flags: photon, development, continuous, serverless, edition, channel) |
| `configuration` | `map<string,string>` |
| `change_time` / `delete_time` / `create_time` | timestamp |

## system.query.history

Source: `/admin/system-tables/query-history`.

Columns we care about for the idle-warehouse audit:

- `account_id`, `workspace_id`, `statement_id`, `session_id`
- `execution_status` (`FINISHED` / `FAILED` / `CANCELED`)
- `executed_by`, `executed_by_user_id`
- `statement_type`, `statement_text`
- `start_time`, `end_time`, `update_time`
- `total_duration_ms`, `execution_duration_ms`, `compilation_duration_ms`,
  `waiting_for_compute_duration_ms`, `waiting_at_capacity_duration_ms`,
  `result_fetch_duration_ms`
- `read_rows`, `produced_rows`, `read_bytes`, `written_bytes`, `read_files`
- `from_result_cache` (boolean)

### Struct columns

- `compute.type` (`WAREHOUSE` | `SERVERLESS_COMPUTE`), `compute.cluster_id`,
  `compute.warehouse_id` — **use `compute.warehouse_id`** for the idle-warehouse
  join, not a top-level `warehouse_id` column (there isn't one).
- `query_source.job_info.job_id` (bigint), `query_source.job_info.job_run_id`,
  `query_source.job_info.job_task_run_id`; sibling fields `alert_id`,
  `sql_query_id`, `dashboard_id`, `notebook_id`, `legacy_dashboard_id`,
  `genie_space_id`.
- `query_parameters.named_parameters` (`map<string,string>`),
  `query_parameters.pos_parameters` (array), `is_truncated` (bool).
- `query_tags` (`map<string,string>`) — SQL-warehouse queries only.

## system.serving.served_entities

Source: `/ai-gateway/configure-ai-gateway-endpoints#usage-schema` (the
dedicated `serving` page path returns 404; this is the current location).

| Column | Type |
|---|---|
| `served_entity_id` | string |
| `account_id` | string |
| `workspace_id` | string |
| `created_by` | string |
| `endpoint_name` | string |
| `endpoint_id` | string |
| `served_entity_name` | string |
| `entity_type` | string (`FEATURE_SPEC` / `EXTERNAL_MODEL` / `FOUNDATION_MODEL` / `CUSTOM_MODEL`) |
| `entity_name` | string |
| `entity_version` | string |
| `endpoint_config_version` | int |
| `task` | string (`llm/v1/chat` / `llm/v1/completions` / `llm/v1/embeddings`) |
| `external_model_config` / `foundation_model_config` / `custom_model_config` / `feature_spec_config` | struct |
| `change_time` | timestamp |
| `endpoint_delete_time` | timestamp |

## system.serving.endpoint_usage

| Column | Type |
|---|---|
| `account_id` | string |
| `workspace_id` | string |
| `client_request_id` | string |
| `databricks_request_id` | string |
| `requester` | string |
| `status_code` | int |
| `request_time` | timestamp |
| `input_token_count` / `output_token_count` / `input_character_count` / `output_character_count` | long |
| `usage_context` | `map<string,string>` |
| `request_streaming` | boolean |
| `served_entity_id` | string |

Zero-traffic audit: `served_entities LEFT JOIN endpoint_usage ON served_entity_id`
over the last N days, keep rows with `MAX(request_time) IS NULL` or below
threshold.

## system.access.workspaces_latest

!! The spec refers to `system.access.workspaces_latest`. Confirmed path; the
docs page is `/admin/system-tables/workspaces`.

| Column | Type |
|---|---|
| `account_id` | string |
| `workspace_id` | string |
| `workspace_name` | string |
| `workspace_url` | string |
| `create_time` | timestamp |
| `status` | enum (`NOT_PROVISIONED` / `PROVISIONING` / `RUNNING` / `FAILED` / `BANNED`) |

No struct columns. Only covers active workspaces — deleted workspaces will
show up in `billing.usage` by ID with no friendly name. Already acknowledged
in the spec's "Open edges" section.

## Summary of discrepancies vs spec/plan

Two items the spec/plan reference that the public docs do **not** currently
document as system tables:

1. `system.billing.account_prices` — spec treats it as a preview table and
   probes at runtime. Keep that pattern; document the schema assumption
   (mirrors `list_prices`).
2. `system.billing.budget_policy` — spec sketches a budget-status query
   against this table. Not in the docs. Needs a spike before
   `budget_status.sql` is written. The linkage to usage is almost certainly
   via `usage_metadata.budget_policy_id`, not a dedicated policy table.

Column-name references that are correct and do not need spec edits:

- `pricing.default` on `list_prices` — correct.
- `custom_tags['key']` on `usage` — correct (`map<string,string>`).
- `billing_origin_product`, `usage_quantity`, `usage_unit`, `sku_name`,
  `usage_date` on `usage` — all correct.
- `workspaces_latest.workspace_name` — correct.
- `compute.warehouses.tags` (map) — correct.
- `system.lakeflow.job_run_timeline.result_state` — correct.

One phrasing issue in the spec's feature table (line 183): lists
`system.billing.budget_policy + usage` as the source for "Budget limits vs
actuals". Since `budget_policy` is not a documented system table, the spec
should acknowledge this (flagged below in the spec reconciliation).

//! Minimal Databricks REST client: Statement Execution API + Warehouses list.
//!
//! Mirrors the semantics of `sql_exec.py`: submit statement with wait_timeout,
//! then poll GET until terminal state, then return the data_array as rows.

use anyhow::{Context, Result, anyhow};
use serde::{Deserialize, Serialize};
use std::time::Duration;

use crate::config::Profile;

const POLL_INTERVAL: Duration = Duration::from_secs(2);
const POLL_TIMEOUT: Duration = Duration::from_secs(600);

#[derive(Debug, Clone)]
pub struct Client {
    http: reqwest::Client,
    profile: Profile,
}

impl Client {
    pub fn new(profile: Profile) -> Result<Self> {
        let http = reqwest::Client::builder()
            .timeout(Duration::from_secs(120))
            .build()
            .context("build reqwest client")?;
        Ok(Self { http, profile })
    }

    pub fn host(&self) -> &str {
        &self.profile.host
    }

    pub async fn list_warehouses(&self) -> Result<Vec<Warehouse>> {
        #[derive(Deserialize)]
        struct Resp {
            warehouses: Option<Vec<Warehouse>>,
        }
        let url = format!("{}/api/2.0/sql/warehouses", self.profile.host);
        let resp = self
            .http
            .get(&url)
            .bearer_auth(&self.profile.token)
            .send()
            .await
            .context("GET /api/2.0/sql/warehouses")?;
        let status = resp.status();
        let text = resp.text().await.unwrap_or_default();
        if !status.is_success() {
            return Err(anyhow!(
                "list_warehouses HTTP {status}: {}",
                truncate(&text, 500)
            ));
        }
        let parsed: Resp = serde_json::from_str(&text)
            .with_context(|| format!("parsing warehouses: {}", truncate(&text, 300)))?;
        Ok(parsed.warehouses.unwrap_or_default())
    }

    pub async fn query(
        &self,
        warehouse_id: &str,
        statement: &str,
        params: Vec<Param>,
    ) -> Result<QueryResult> {
        let url = format!("{}/api/2.0/sql/statements", self.profile.host);
        let body = ExecRequest {
            statement,
            warehouse_id,
            wait_timeout: "50s",
            parameters: params,
        };
        let resp = self
            .http
            .post(&url)
            .bearer_auth(&self.profile.token)
            .json(&body)
            .send()
            .await
            .context("POST /api/2.0/sql/statements")?;
        let status = resp.status();
        let text = resp.text().await.unwrap_or_default();
        if !status.is_success() {
            return Err(anyhow!(
                "execute_statement HTTP {status}: {}",
                truncate(&text, 500)
            ));
        }
        let mut state: StatementResp = serde_json::from_str(&text)
            .with_context(|| format!("parse statement resp: {}", truncate(&text, 300)))?;

        let started = std::time::Instant::now();
        while matches!(state.status.state.as_str(), "PENDING" | "RUNNING") {
            if started.elapsed() > POLL_TIMEOUT {
                return Err(anyhow!(
                    "statement {} did not reach terminal state in {}s",
                    state.statement_id.as_deref().unwrap_or("?"),
                    POLL_TIMEOUT.as_secs()
                ));
            }
            tokio::time::sleep(POLL_INTERVAL).await;
            let sid = state
                .statement_id
                .clone()
                .ok_or_else(|| anyhow!("no statement_id"))?;
            let poll_url = format!("{}/api/2.0/sql/statements/{sid}", self.profile.host);
            let r = self
                .http
                .get(&poll_url)
                .bearer_auth(&self.profile.token)
                .send()
                .await
                .context("GET statement status")?;
            let ps = r.status();
            let pt = r.text().await.unwrap_or_default();
            if !ps.is_success() {
                return Err(anyhow!("poll HTTP {ps}: {}", truncate(&pt, 400)));
            }
            state = serde_json::from_str(&pt)
                .with_context(|| format!("parse poll resp: {}", truncate(&pt, 300)))?;
        }

        if state.status.state != "SUCCEEDED" {
            let msg = state
                .status
                .error
                .as_ref()
                .and_then(|e| e.message.clone())
                .unwrap_or_else(|| state.status.state.clone());
            return Err(anyhow!("statement ended {}: {msg}", state.status.state));
        }

        let columns = state
            .manifest
            .as_ref()
            .and_then(|m| m.schema.as_ref())
            .map(|s| s.columns.iter().map(|c| c.name.clone()).collect::<Vec<_>>())
            .unwrap_or_default();
        let data = state
            .result
            .and_then(|r| r.data_array)
            .unwrap_or_default();
        Ok(QueryResult { columns, rows: data })
    }
}

fn truncate(s: &str, n: usize) -> String {
    if s.len() <= n {
        s.to_string()
    } else {
        format!("{}…", &s[..n])
    }
}

#[derive(Debug, Clone, Deserialize)]
pub struct Warehouse {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub state: Option<String>,
}

#[derive(Debug, Clone)]
pub struct QueryResult {
    pub columns: Vec<String>,
    /// Rows of the data_array. Each cell is a JSON value; strings are the common case.
    pub rows: Vec<Vec<serde_json::Value>>,
}

#[derive(Serialize)]
struct ExecRequest<'a> {
    statement: &'a str,
    warehouse_id: &'a str,
    wait_timeout: &'a str,
    parameters: Vec<Param>,
}

#[derive(Serialize, Clone, Debug)]
pub struct Param {
    pub name: String,
    pub value: String,
    #[serde(rename = "type", skip_serializing_if = "Option::is_none")]
    pub type_: Option<String>,
}

impl Param {
    pub fn string(name: &str, value: impl Into<String>) -> Self {
        Self {
            name: name.into(),
            value: value.into(),
            type_: None,
        }
    }
    pub fn date(name: &str, value: impl Into<String>) -> Self {
        Self {
            name: name.into(),
            value: value.into(),
            type_: Some("DATE".into()),
        }
    }
}

#[derive(Debug, Deserialize)]
struct StatementResp {
    statement_id: Option<String>,
    status: Status,
    manifest: Option<Manifest>,
    result: Option<ResultBlock>,
}

#[derive(Debug, Deserialize)]
struct Status {
    state: String,
    #[serde(default)]
    error: Option<ErrBody>,
}

#[derive(Debug, Deserialize)]
struct ErrBody {
    message: Option<String>,
}

#[derive(Debug, Deserialize)]
struct Manifest {
    schema: Option<Schema>,
}

#[derive(Debug, Deserialize)]
struct Schema {
    columns: Vec<Column>,
}

#[derive(Debug, Deserialize)]
struct Column {
    name: String,
}

#[derive(Debug, Deserialize)]
struct ResultBlock {
    data_array: Option<Vec<Vec<serde_json::Value>>>,
}

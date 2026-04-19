//! Parse ~/.databrickscfg (INI-style) and look up a profile's host + token.

use anyhow::{Context, Result, anyhow};
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Clone)]
pub struct Profile {
    pub host: String,
    pub token: String,
}

pub fn load_profile(profile: &str) -> Result<Profile> {
    let path = cfg_path()?;
    let text = fs::read_to_string(&path)
        .with_context(|| format!("reading {}", path.display()))?;
    parse_profile(&text, profile)
}

fn cfg_path() -> Result<PathBuf> {
    let home = dirs::home_dir().ok_or_else(|| anyhow!("cannot resolve home directory"))?;
    Ok(home.join(".databrickscfg"))
}

fn parse_profile(text: &str, profile: &str) -> Result<Profile> {
    let mut current: Option<String> = None;
    let mut host: Option<String> = None;
    let mut token: Option<String> = None;

    for raw in text.lines() {
        let line = raw.trim();
        if line.is_empty() || line.starts_with('#') || line.starts_with(';') {
            continue;
        }
        if let Some(stripped) = line.strip_prefix('[').and_then(|s| s.strip_suffix(']')) {
            if current.as_deref() == Some(profile) {
                break;
            }
            current = Some(stripped.trim().to_string());
            host = None;
            token = None;
            continue;
        }
        if current.as_deref() != Some(profile) {
            continue;
        }
        if let Some((k, v)) = line.split_once('=') {
            let k = k.trim().to_ascii_lowercase();
            let v = v.trim().trim_matches('"').to_string();
            match k.as_str() {
                "host" => host = Some(v),
                "token" => token = Some(v),
                _ => {}
            }
        }
    }

    let host = host.ok_or_else(|| anyhow!("profile [{profile}] missing `host`"))?;
    let token = token.ok_or_else(|| anyhow!("profile [{profile}] missing `token`"))?;
    // Normalize host: strip trailing slash.
    let host = host.trim_end_matches('/').to_string();
    Ok(Profile { host, token })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_named_profile() {
        let cfg = "\
[DEFAULT]
host = https://default.cloud.databricks.com
token = t1

[cds-analytics]
host = https://cds.cloud.databricks.com/
token = \"t2\"
";
        let p = parse_profile(cfg, "cds-analytics").unwrap();
        assert_eq!(p.host, "https://cds.cloud.databricks.com");
        assert_eq!(p.token, "t2");
    }

    #[test]
    fn missing_profile_errors() {
        let cfg = "[DEFAULT]\nhost = h\ntoken = t\n";
        assert!(parse_profile(cfg, "nope").is_err());
    }
}

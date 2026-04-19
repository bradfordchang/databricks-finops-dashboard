"""Pre-flight check for the TUI bakeoff. Exits 0 if live Databricks is reachable,
1 if credentials are broken (fail the whole run), 2 if warehouse unreachable
(builders + reviewers fall back to fixture mode).
"""
import sys

from databricks.sdk import WorkspaceClient


def main() -> int:
    try:
        w = WorkspaceClient(profile="cds-analytics")
    except Exception as e:
        print(f"credentials broken: {e}", file=sys.stderr)
        return 1

    warehouse_id = "72ee91bd24dbb082"
    try:
        resp = w.statement_execution.execute_statement(
            statement="SELECT 1 AS pre_warm",
            warehouse_id=warehouse_id,
            wait_timeout="50s",
        )
    except Exception as e:
        print(f"warehouse unreachable: {e}", file=sys.stderr)
        return 2

    state = resp.status.state.value if resp.status and resp.status.state else "UNKNOWN"
    print(f"pre-warm state: {state}")
    if state not in {"SUCCEEDED", "RUNNING", "PENDING"}:
        print("warehouse unexpected state", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

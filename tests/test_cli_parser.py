import pytest

from databricks_finops_dashboard.cli import build_parser


def test_cost_subcommand() -> None:
    p = build_parser()
    args = p.parse_args(["cost", "-p", "prod", "-t", "30"])
    assert args.subcommand == "cost"
    assert args.profile == "prod"
    assert args.time_range == 30


def test_last_month_time_range() -> None:
    p = build_parser()
    args = p.parse_args(["cost", "-t", "last-month"])
    assert args.time_range == "last-month"


def test_audit_checks_multi() -> None:
    p = build_parser()
    args = p.parse_args(["audit", "--checks", "cost_spikes", "failed_jobs"])
    assert args.subcommand == "audit"
    assert args.checks == ["cost_spikes", "failed_jobs"]


def test_configure_subcommand() -> None:
    p = build_parser()
    args = p.parse_args(["configure"])
    assert args.subcommand == "configure"


def test_report_type_validation() -> None:
    p = build_parser()
    with pytest.raises(SystemExit):
        p.parse_args(["cost", "-y", "docx"])


def test_tag_filters_parsed_as_dict() -> None:
    p = build_parser()
    args = p.parse_args(["cost", "--tag", "team=data", "env=prod"])
    assert args.tag == {"team": "data", "env": "prod"}


def test_tag_filter_without_equals_rejected() -> None:
    p = build_parser()
    with pytest.raises(SystemExit):
        p.parse_args(["cost", "--tag", "no-equals-sign"])


def test_group_by_accepts_static_and_tag_forms() -> None:
    p = build_parser()
    for v in ("workspace", "product", "sku", "tag:team"):
        args = p.parse_args(["cost", "--group-by", v])
        assert args.group_by == v


def test_group_by_rejects_unknown() -> None:
    p = build_parser()
    with pytest.raises(SystemExit):
        p.parse_args(["cost", "--group-by", "workspaces"])  # typo

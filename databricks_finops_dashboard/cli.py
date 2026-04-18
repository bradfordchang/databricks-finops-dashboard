"""CLI parser. Keep execution wiring in main()."""

from __future__ import annotations

import argparse
import re
from argparse import Action, ArgumentParser, ArgumentTypeError, Namespace
from collections.abc import Sequence
from typing import Any

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_STATIC_GROUP_BY = {"workspace", "product", "sku"}


def _parse_time_range(v: str) -> int | str:
    if v.lower() == "last-month":
        return "last-month"
    try:
        return int(v)
    except ValueError as e:
        raise ArgumentTypeError("time-range must be int days or 'last-month'") from e


def _parse_group_by(v: str) -> str:
    if v in _STATIC_GROUP_BY:
        return v
    if v.startswith("tag:"):
        key = v[len("tag:") :]
        if _IDENT_RE.match(key):
            return v
    raise ArgumentTypeError(
        f"group-by must be one of {sorted(_STATIC_GROUP_BY)} or 'tag:<identifier>'"
    )


class _TagKVAction(Action):
    """Collect --tag key=value pairs into a dict; reject entries without '='."""

    def __call__(
        self,
        parser: ArgumentParser,
        namespace: Namespace,
        values: str | Sequence[Any] | None,
        option_string: str | None = None,
    ) -> None:
        out: dict[str, str] = getattr(namespace, self.dest, None) or {}
        assert isinstance(values, list)  # nargs="+" guarantees list
        for item in values:
            if "=" not in item:
                parser.error(f"--tag expects key=value pairs; got {item!r}")
            k, _, val = item.partition("=")
            if not _IDENT_RE.match(k):
                parser.error(f"--tag key {k!r} must be a bare identifier")
            out[k] = val
        setattr(namespace, self.dest, out)


def _add_shared(p: argparse.ArgumentParser) -> None:
    p.add_argument("-p", "--profile", default=None)
    p.add_argument("--warehouse-id", default=None)
    p.add_argument("--pricing", choices=["auto", "account", "list"], default="auto")
    p.add_argument("-c", "--config-file", default=None)
    p.add_argument("-w", "--workspaces", nargs="+", default=None)
    p.add_argument("-t", "--time-range", type=_parse_time_range, default=None)
    p.add_argument("-g", "--tag", nargs="+", action=_TagKVAction, default=None)
    p.add_argument("-n", "--report-name", default=None)
    p.add_argument(
        "-y",
        "--report-type",
        nargs="+",
        choices=["csv", "json", "pdf"],
        default=[],
    )
    p.add_argument("-d", "--dir", default=None)
    p.add_argument("--volume", default=None)
    p.add_argument("--slack", default=None)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="databricks-finops")
    sub = p.add_subparsers(dest="subcommand", required=True)

    p_cost = sub.add_parser("cost")
    _add_shared(p_cost)
    p_cost.add_argument("--group-by", type=_parse_group_by, default=None)

    p_trend = sub.add_parser("trend")
    _add_shared(p_trend)
    p_trend.add_argument("--group-by", type=_parse_group_by, default=None)

    p_audit = sub.add_parser("audit")
    _add_shared(p_audit)
    p_audit.add_argument("--checks", nargs="+", default=None)
    p_audit.add_argument("--spike-threshold", type=float, default=25.0)
    p_audit.add_argument("--idle-threshold", type=float, default=24.0)

    p_cfg = sub.add_parser("configure")
    _add_shared(p_cfg)

    return p


def main(argv: list[str] | None = None) -> int:
    """Entry point; delegated wiring added in a later task."""
    from .runner import run  # type: ignore[import-not-found]

    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args)  # type: ignore[no-any-return]

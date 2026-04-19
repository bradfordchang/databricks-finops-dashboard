"""CLI entry point for the Textual TUI prototype.

Wired into pyproject.toml as `databricks-finops-tui`. Accepts only the two
flags the bakeoff spec mandates (section 2.3): `--profile` and `--warehouse-id`.
"""

from __future__ import annotations

import argparse
import sys


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="databricks-finops-tui",
        description="Textual TUI prototype for the databricks-finops-dashboard cost screen.",
    )
    p.add_argument("--profile", default=None, help="Databricks CLI profile to authenticate with.")
    p.add_argument(
        "--warehouse-id",
        default=None,
        help="SQL warehouse id. If omitted, a picker modal runs at launch.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    from .app import build_app

    args = build_parser().parse_args(argv)
    app = build_app(profile=args.profile, warehouse_id=args.warehouse_id)
    result = app.run()
    return int(result or 0)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

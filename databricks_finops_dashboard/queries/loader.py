"""Load .sql templates from the queries directory and perform tiny identifier substitution.

Scope of substitution is intentionally minimal: a fixed set of identifier-shaped
placeholders (`{price_table}`, `{group_select}`, `{group_by}`, `{workspace_filter}`,
`{tag_filter}`). All VALUES go through the Statement Execution API as named bind
parameters — never string substitution. Filter fragments come from `filters.py`,
which enforces the shape (values → named binds, identifier keys → regex-validated).
"""

from __future__ import annotations

import re
from importlib import resources


class QueryError(RuntimeError):
    pass


ALLOWED_PRICE_TABLES = {
    "system.billing.account_prices",
    "system.billing.list_prices",
}

# Static group-by specs. Dynamic tag-key variants are validated structurally below.
ALLOWED_GROUP_SELECT = {
    "workspace_id, product",
    "workspace_id",
    "product",
    "sku_name",
}
ALLOWED_GROUP_BY = {
    "workspace_id, product",
    "workspace_id",
    "product",
    "sku_name",
}

# Accepted dynamic forms:
#   group_select: "custom_tags['<key>'] AS tag_value"
#   group_by:     "custom_tags['<key>']"
_TAG_SELECT_RE = re.compile(r"^custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\] AS tag_value$")
_TAG_GROUP_RE = re.compile(r"^custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\]$")

# Filter fragments must match one of these shapes (or be empty).
# They are produced by filters.py — this is a defense-in-depth check.
_WS_FILTER_RE = re.compile(r"^AND [a-z][a-z0-9_]{0,15}\.workspace_id IN \(:ws_\d+(?:, :ws_\d+)*\)$")
_TAG_FILTER_RE = re.compile(
    r"^AND custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\] = :tag_[a-zA-Z_][a-zA-Z0-9_]*"
    r"(?: AND custom_tags\['[a-zA-Z_][a-zA-Z0-9_\-]{0,127}'\] = :tag_[a-zA-Z_][a-zA-Z0-9_]*)*$"
)


def render_query(name: str, substitutions: dict[str, str]) -> str:
    try:
        text = (resources.files(__package__) / f"{name}.sql").read_text()
    except FileNotFoundError as e:
        raise QueryError(f"No SQL template {name!r}") from e

    if (pt := substitutions.get("price_table")) is not None:
        if pt not in ALLOWED_PRICE_TABLES:
            raise QueryError(f"Disallowed price_table identifier: {pt!r}")
        text = text.replace("{price_table}", pt)

    if (gs := substitutions.get("group_select")) is not None:
        if gs not in ALLOWED_GROUP_SELECT and not _TAG_SELECT_RE.match(gs):
            raise QueryError(f"Disallowed group_select: {gs!r}")
        text = text.replace("{group_select}", gs)

    if (gb := substitutions.get("group_by")) is not None:
        if gb not in ALLOWED_GROUP_BY and not _TAG_GROUP_RE.match(gb):
            raise QueryError(f"Disallowed group_by: {gb!r}")
        text = text.replace("{group_by}", gb)

    if (wf := substitutions.get("workspace_filter")) is not None:
        if wf and not _WS_FILTER_RE.match(wf):
            raise QueryError(f"Malformed workspace_filter: {wf!r}")
        text = text.replace("{workspace_filter}", wf)

    if (tf := substitutions.get("tag_filter")) is not None:
        if tf and not _TAG_FILTER_RE.match(tf):
            raise QueryError(f"Malformed tag_filter: {tf!r}")
        text = text.replace("{tag_filter}", tf)

    return text

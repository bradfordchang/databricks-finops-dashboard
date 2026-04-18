"""Build SQL filter fragments + bind dicts from user inputs.

All user input that would otherwise be string-substituted into SQL is handled here:
- workspace IDs → named binds inside a fixed-shape IN fragment
- tag keys → regex-validated, substituted literally; tag values → named binds
- --group-by → allowlisted pair of (group_select, group_by) substitutions

The loader validates fragment shapes again as defense in depth, but the invariants
are enforced here.
"""

from __future__ import annotations

import re
from collections.abc import Iterable


class FilterError(ValueError):
    pass


_ID_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_\-]{0,127}$")
_WS_ID_RE = re.compile(r"^[a-zA-Z0-9_\-]+$")
_ALIAS_RE = re.compile(r"[a-z][a-z0-9_]{0,15}")


def build_workspace_filter(
    ids: Iterable[str] | None,
    alias: str = "u",
) -> tuple[str, dict[str, str]]:
    if not _ALIAS_RE.fullmatch(alias):
        raise FilterError(f"Invalid alias {alias!r}")
    if not ids:
        return "", {}
    ids_list = list(ids)
    for wid in ids_list:
        if not _WS_ID_RE.match(wid):
            raise FilterError(f"Invalid workspace id: {wid!r}")
    binds = {f"ws_{i}": wid for i, wid in enumerate(ids_list)}
    bind_refs = [f":ws_{i}" for i in range(len(ids_list))]
    return f"AND {alias}.workspace_id IN ({', '.join(bind_refs)})", binds


def build_tag_filter(
    tags: dict[str, str] | None,
) -> tuple[str, dict[str, str]]:
    if not tags:
        return "", {}
    for k in tags:
        if not _ID_RE.match(k):
            raise FilterError(f"Invalid tag key: {k!r}")
    predicates = []
    binds: dict[str, str] = {}
    seen_binds: set[str] = set()
    for k in sorted(tags):
        bind = "tag_" + k.replace("-", "_")
        if bind in seen_binds:
            raise FilterError(
                f"Tag key {k!r} collides with another key after bind-name normalization"
            )
        seen_binds.add(bind)
        predicates.append(f"custom_tags['{k}'] = :{bind}")
        binds[bind] = tags[k]
    return "AND " + " AND ".join(predicates), binds


_STATIC_GROUP_BY = {
    None: ("workspace_id, product", "workspace_id, product"),
    "workspace": ("workspace_id", "workspace_id"),
    "product": ("product", "product"),
    "sku": ("sku_name", "sku_name"),
}


def group_by_substitutions(flag: str | None) -> dict[str, str]:
    """Return {group_select, group_by} substitutions for a --group-by value."""
    if flag in _STATIC_GROUP_BY:
        sel, grp = _STATIC_GROUP_BY[flag]
        return {"group_select": sel, "group_by": grp}
    if flag and flag.startswith("tag:"):
        key = flag[len("tag:") :]
        if not _ID_RE.match(key):
            raise FilterError(f"Invalid tag key in --group-by: {key!r}")
        return {
            "group_select": f"custom_tags['{key}'] AS tag_value",
            "group_by": f"custom_tags['{key}']",
        }
    raise FilterError(f"Unknown --group-by value: {flag!r}")

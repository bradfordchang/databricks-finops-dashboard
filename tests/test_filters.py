import pytest

from databricks_finops_dashboard.filters import (
    FilterError,
    build_tag_filter,
    build_workspace_filter,
    group_by_substitutions,
)


def test_workspace_filter_empty_when_none() -> None:
    frag, binds = build_workspace_filter(None)
    assert frag == ""
    assert binds == {}


def test_workspace_filter_empty_when_empty_list() -> None:
    frag, binds = build_workspace_filter([])
    assert frag == ""
    assert binds == {}


def test_workspace_filter_builds_in_list() -> None:
    frag, binds = build_workspace_filter(["123", "456"])
    assert frag == "AND u.workspace_id IN (:ws_0, :ws_1)"
    assert binds == {"ws_0": "123", "ws_1": "456"}


def test_workspace_filter_rejects_non_digit_ids() -> None:
    with pytest.raises(FilterError):
        build_workspace_filter(["123; DROP"])


def test_build_workspace_filter_custom_alias() -> None:
    frag, binds = build_workspace_filter(["abc"], alias="w")
    assert frag == "AND w.workspace_id IN (:ws_0)"
    assert binds == {"ws_0": "abc"}


def test_build_workspace_filter_invalid_alias_raises() -> None:
    with pytest.raises(FilterError):
        build_workspace_filter(["abc"], alias="u; DROP TABLE")


def test_build_workspace_filter_default_alias_unchanged() -> None:
    frag, binds = build_workspace_filter(["abc"])
    assert frag == "AND u.workspace_id IN (:ws_0)"
    assert binds == {"ws_0": "abc"}


def test_tag_filter_empty_when_none() -> None:
    frag, binds = build_tag_filter(None)
    assert frag == ""
    assert binds == {}


def test_tag_filter_single_key() -> None:
    frag, binds = build_tag_filter({"team": "data"})
    assert frag == "AND custom_tags['team'] = :tag_team"
    assert binds == {"tag_team": "data"}


def test_tag_filter_multiple_keys_sorted() -> None:
    frag, binds = build_tag_filter({"team": "data", "env": "prod"})
    assert frag == "AND custom_tags['env'] = :tag_env AND custom_tags['team'] = :tag_team"
    assert binds == {"tag_env": "prod", "tag_team": "data"}


def test_tag_filter_rejects_bad_key() -> None:
    with pytest.raises(FilterError):
        build_tag_filter({"bad key": "data"})
    with pytest.raises(FilterError):
        build_tag_filter({"'; DROP": "data"})


def test_tag_filter_hyphen_key_sanitizes_bind_name() -> None:
    frag, binds = build_tag_filter({"team-a": "backend"})
    assert frag == "AND custom_tags['team-a'] = :tag_team_a"
    assert binds == {"tag_team_a": "backend"}


def test_tag_filter_detects_bind_name_collision() -> None:
    with pytest.raises(FilterError, match="collides"):
        build_tag_filter({"team-a": "x", "team_a": "y"})


def test_group_by_default_when_none() -> None:
    subs = group_by_substitutions(None)
    assert subs["group_select"] == "workspace_id, product"
    assert subs["group_by"] == "workspace_id, product"


@pytest.mark.parametrize(
    "flag,expected_select,expected_group",
    [
        ("workspace", "workspace_id", "workspace_id"),
        ("product", "product", "product"),
        ("sku", "sku_name", "sku_name"),
    ],
)
def test_group_by_single_dim(flag: str, expected_select: str, expected_group: str) -> None:
    subs = group_by_substitutions(flag)
    assert subs["group_select"] == expected_select
    assert subs["group_by"] == expected_group


def test_group_by_tag_validates_key() -> None:
    subs = group_by_substitutions("tag:team")
    assert subs["group_select"] == "custom_tags['team'] AS tag_value"
    assert subs["group_by"] == "custom_tags['team']"


def test_group_by_tag_rejects_bad_key() -> None:
    with pytest.raises(FilterError):
        group_by_substitutions("tag:bad key")
    with pytest.raises(FilterError):
        group_by_substitutions("tag:'; DROP")


def test_group_by_rejects_unknown_flag() -> None:
    with pytest.raises(FilterError):
        group_by_substitutions("workspaces")

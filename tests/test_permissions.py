import json
import os
import stat

import pytest

from opensky.permissions import MAX_ENTRIES, PermissionAllowList


def test_allow_list_persists_readable_action_type_with_exact_scope(tmp_path):
    allow_list = PermissionAllowList(tmp_path / "allowed-actions.json")
    scope = allow_list.scope("type_text", {"text": "private text", "sensitive": True}, 'field "Message"', "Mail")

    assert allow_list.add(scope)
    assert allow_list.allows(scope)
    assert PermissionAllowList(allow_list.path).allows(scope)  # survives a fresh client/process
    data = json.loads(allow_list.path.read_text(encoding="utf-8"))
    assert data["allowed"][0]["type"] == "type_text"
    assert "field" in data["allowed"][0]["scope"]
    assert "private text" not in allow_list.path.read_text(encoding="utf-8")
    if os.name != "nt":
        assert stat.S_IMODE(allow_list.path.stat().st_mode) == 0o600
    assert "type_text" in allow_list.context()


@pytest.mark.parametrize(
    ("name", "args", "control", "window"),
    [
        ("click", {"x": 5, "y": 5}, 'button "Delete"', "Mail"),
        ("click", {"x": 6, "y": 5}, 'button "Save"', "Editor"),
        ("click", {"x": 5, "y": 5}, 'button "Save"', "Browser"),
        ("terminal", {"command": ["rm", "file"]}, None, "Editor"),
    ],
)
def test_allow_list_does_not_match_different_or_more_dangerous_actions(tmp_path, name, args, control, window):
    allow_list = PermissionAllowList(tmp_path / "allowed-actions.json")
    allow_list.add(allow_list.scope("click", {"x": 5, "y": 5}, 'button "Save"', "Editor"))

    assert not allow_list.allows(allow_list.scope(name, args, control, window))


def test_unlabeled_screen_action_is_bound_to_the_screen_snapshot(tmp_path):
    allow_list = PermissionAllowList(tmp_path / "allowed-actions.json")
    scope = allow_list.scope("press_keys", {"keys": ["enter"]}, window="Mail", scene="screen-a")
    allow_list.add(scope)

    assert allow_list.allows(
        allow_list.scope("press_keys", {"keys": ["enter"]}, window="Mail", scene="screen-a")
    )
    assert not allow_list.allows(
        allow_list.scope("press_keys", {"keys": ["enter"]}, window="Mail", scene="screen-b")
    )


def test_corrupt_allow_list_fails_closed_and_is_not_overwritten(tmp_path):
    path = tmp_path / "allowed-actions.json"
    path.write_text("{broken", encoding="utf-8")
    allow_list = PermissionAllowList(path)
    scope = allow_list.scope("click", {"x": 1, "y": 1})

    assert not allow_list.allows(scope)
    assert "unreadable" in allow_list.context()
    with pytest.raises(ValueError, match="unreadable"):
        allow_list.add(scope)
    assert path.read_text(encoding="utf-8") == "{broken"


def test_symlink_allow_list_fails_closed(tmp_path):
    target = tmp_path / "outside.json"
    target.write_text(json.dumps({"version": 1, "allowed": []}), encoding="utf-8")
    path = tmp_path / "allowed-actions.json"
    path.symlink_to(target)
    allow_list = PermissionAllowList(path)

    assert not allow_list.allows(allow_list.scope("click", {"x": 1, "y": 1}))
    assert "unreadable" in allow_list.context()


def test_allow_list_caps_growth(tmp_path):
    allow_list = PermissionAllowList(tmp_path / "allowed-actions.json")
    scope = allow_list.scope("click", {"x": 1, "y": 1})
    allow_list.path.parent.mkdir(parents=True, exist_ok=True)
    allow_list.path.write_text(json.dumps({
        "version": 1,
        "allowed": [
            {"type": "click", "scope": "x", "fingerprint": f"{i:064x}"}
            for i in range(MAX_ENTRIES)
        ],
    }))

    with pytest.raises(ValueError, match="limited"):
        allow_list.add(scope)

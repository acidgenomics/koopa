"""Tests for the Antigravity hook adapter."""

import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest

KOOPA_ROOT = Path(__file__).resolve().parents[3]
PLUGIN_ROOT = KOOPA_ROOT / "plugins" / "koopa"
DISPATCHER = PLUGIN_ROOT / "hooks" / "antigravity_dispatch.py"
HOOKS_CONFIG = PLUGIN_ROOT / "hooks.json"


def _load_dispatcher() -> ModuleType:
    """Load the standalone hook dispatcher for isolated unit tests."""
    spec = importlib.util.spec_from_file_location("koopa_antigravity_dispatch_test", DISPATCHER)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _dispatch_function(
    module: ModuleType,
) -> Callable[[str, str, tuple[int, int]], dict[str, object]]:
    """Return the standalone dispatcher with its tested call signature."""
    return cast(Callable[[str, str, tuple[int, int]], dict[str, object]], module.dispatch)


def _payload(name: str, args: dict[str, object]) -> dict[str, object]:
    """Build a minimal Antigravity tool-call payload."""
    return {
        "workspacePaths": [str(KOOPA_ROOT)],
        "conversationId": "antigravity-hook-test",
        "toolCall": {"name": name, "args": args},
    }


def _run_dispatcher(event: str, raw_payload: str) -> dict[str, object]:
    """Run the dispatcher as Antigravity would and decide its JSON response."""
    result = subprocess.run(
        [sys.executable, "-B", str(DISPATCHER), event],
        capture_output=True,
        check=True,
        cwd=PLUGIN_ROOT,
        input=raw_payload,
        text=True,
    )
    response = json.loads(result.stdout)
    assert isinstance(response, dict)
    return response


def test_pre_tool_use_denies_tmux_kill_server() -> None:
    """A command rejected by koopa's shell guards is denied by Antigravity."""
    payload = _payload(
        "run_command",
        {"CommandLine": "tmux kill-server", "Cwd": str(KOOPA_ROOT)},
    )

    response = _run_dispatcher("PreToolUse", json.dumps(payload))

    assert response["decision"] == "deny"
    assert "kill-server" in str(response["reason"])


def test_pre_tool_use_allows_benign_command() -> None:
    """A harmless shell command passes through the koopa guards."""
    payload = _payload(
        "run_command",
        {"CommandLine": "printf 'koopa-hook-test\\n'", "Cwd": str(KOOPA_ROOT)},
    )

    assert _run_dispatcher("PreToolUse", json.dumps(payload)) == {"decision": "allow"}


def test_pre_tool_use_preserves_top_level_ask_decision(monkeypatch: pytest.MonkeyPatch) -> None:
    """A guard's alternate harness permission shape still prompts for approval."""
    module = _load_dispatcher()
    dispatch = _dispatch_function(module)
    hooks = {"PreToolUse": [{"matcher": "Bash", "hooks": [{"command": "guard"}]}]}
    monkeypatch.setattr(module, "_load_hooks", lambda: hooks)

    def fake_run_command(
        command: str,
        payload: dict[str, object],
        cwd: str,
        project_dir: str,
    ) -> tuple[int, str, str]:
        return (
            0,
            json.dumps(
                {"permissionDecision": "ask", "permissionDecisionReason": "Review this command"}
            ),
            "",
        )

    monkeypatch.setattr(module, "_run_command", fake_run_command)
    payload = _payload(
        "run_command",
        {"CommandLine": "printf 'koopa-hook-test\\n'", "Cwd": str(KOOPA_ROOT)},
    )

    response = dispatch("PreToolUse", json.dumps(payload), (3, 14))

    assert response == {"decision": "ask", "reason": "Review this command"}


def test_write_to_file_routes_to_file_guards() -> None:
    """File writes to a credential file are denied by koopa's file guards."""
    payload = _payload(
        "write_to_file",
        {"TargetFile": str(KOOPA_ROOT / ".env"), "CodeContent": "KEY=value"},
    )

    response = _run_dispatcher("PreToolUse", json.dumps(payload))

    assert response["decision"] == "deny"
    assert ".env" in str(response["reason"])


def test_multi_replace_checks_every_chunk(monnkeypatch: pytest.MonkeyPatch) -> None:
    """Each replacement chunk is sent through the matching Edit guards."""
    module = _load_dispatcher()
    dispatch = _dispatch_function(module)
    checked: list[dict[str, object]] = []
    hooks = {"PreToolUse": [{"matcher": "Edit", "hooks": [{"command": "guard"}]}]}
    monkeypatch.setattr(module, "_load_hooks", lambda: hooks)

    def fake_run_command(
        command: str, payload: dict[str, object], cwd: str, project_dir: str
    ) -> tuple[int, str, str]:
        checked.append(payload)
        return 0, "", ""

    monkeypatch.setattr(module, "_run_command", fake_run_command)
    payload = _payload(
        "multi_replac_file_content",
        {
            "TargetFile": str(KOOPA_ROOT / "config.py"),
            "ReplacementChunks": [
                {"TargetContent": "old one", "ReplacementContent": "safe value"},
                {"TargetContent": "old two", "ReplacementContent": "another safe value"},
            ],
        },
    )

    response = dispatch("PreToolUse", json.dumps(payload), (3, 14))

    assert response == {"decision": "allow"}
    assert len(checked) == 2
    assert [call["tool_input"] for call in checked] == [
        {
            "file_path": str(KOOPA_ROOT / "config.py"),
            "old_string": "old one",
            "new_string": "safe value",
        },
        {
            "file_path": str(KOOPA_ROOT / "config.py"),
            "old_string": "old two",
            "new_string": "another safe value",
        },
    ]


def test_malformed_pre_tool_use_payload_is_denied() -> None:
    """Unreadable Antigravity payloads fail closed."""
    response = _run_dispatcher("PreToolUse", "{")

    assert response["decision"] == "deny"


def test_pre_tool_use_denies_when_python_is_too_old() -> None:
    """Python below the guards' minimum version returns an explicit denial."""
    dispatch = _dispatch_function(_load_dispatcher())

    response = dispatch("PreToolUse", "{}", (3, 9))

    assert response == {"decision": "deny", "reason": "koopa guards need Python 3.10+"}


def test_session_start_injects_nested_system_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    """SessionStart hook output uses Antigravity's nested injection shape."""
    module = _load_dispatcher()
    dispatch = _dispatch_function(module)
    hooks = {"SessionStart": [{"hooks": [{"command": "ignored"}]}]}
    monkeypatch.setattr(module, "_load_hooks", lambda: hooks)

    def fake_run_command(
        command: str,
        payload: dict[str, object],
        cwd: str,
        project_dir: str,
    ) -> tuple[int, str, str]:
        return 0, "Session context", ""

    monkeypatch.setattr(module, "_run_command", fake_run_command)
    response = dispatch("SessionStart", json.dumps(_payload("view_file", {})), (3, 14))

    assert response == {"injectSteps": [{"systemMessage": {"systemMessage": "Session context"}}]}


def test_plugin_hooks_config_registers_antigravity_events() -> None:
    """The plugin root config exposes PreToolUse and SessionStart only."""
    config = json.loads(HOOKS_CONFIG.read_text(encoding="utf-8"))
    assert set(config) == {"koopa-guards"}
    hooks = config["koopa-guards"]
    assert set(hooks) == {"PreToolUse", "SessionStart"}
    pre_tool_use = hooks["PreToolUse"][0]
    assert pre_tool_use["matcher"] == (
        "^(run_command|write_to_file|replace_file_content|multi_replace_file_content|view_file)$"
    )
    assert pre_tool_use["hooks"][0]["command"].endswith(
        "./hooks/antigravity_dispatch.py PreToolUse"
    )
    assert hooks["SessionStart"][0]["command"].endswith(
        "./hooks/antigravity_dispatch.py SessionStart"
    )

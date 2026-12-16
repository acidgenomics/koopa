#!/usr/bin/env python3
"""Adapt Antigravity hook events to koopa's Claude-format plugin hooks.

The hook launcher selects the plugin's pinned koopa-managed interpreter before
starting this dispatcher.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

_PLUGIN_ROOT = Path(__file__).resolve().parent.parent
_HOOKS_PATH = _PLUGIN_ROOT / "hooks" / "hooks.json"
_TIMEOUT_SECONDS = 30
_DENIAL = {"deny": 2, "ask": 1, "allow": 0}
_TOOLS = {
    "run_command",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "view_file",
}


def _deny(reason: str) -> dict[str, str]:
    """Return a fail-closed Antigravity PreToolUse response."""
    return {"decision": "deny", "reason": reason}


def _workspace_root(payload: dict[str, Any]) -> str:
    """Return Antigravity's first workspace path when available."""
    workspace_paths = payload.get("workspacePaths")
    if isinstance(workspace_paths, list) and workspace_paths:
        path = workspace_paths[0]
        if isinstance(path, str):
            return path
    return ""


def _claude_calls(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Translate an Antigravity tool call into one or more Claude hook payloads."""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        raise ValueError("toolCall must be an object")
    name = tool_call.get("name")
    args = tool_call.get("args")
    if name not in _TOOLS or not isinstance(args, dict):
        raise ValueError("toolCall name or args are invalid")

    workspace_root = _workspace_root(payload)
    if name == "run_command":
        command = args.get("CommandLine")
        cwd = args.get("Cwd", workspace_root)
        if not isinstance(command, str) or not isinstance(cwd, str):
            raise ValueError("run_command requires string CommandLine and Cwd arguments")
        calls = [("Bash", {"command": command}, cwd or workspace_root)]
    elif name == "write_to_file":
        path = args.get("TargetFile")
        content = args.get("CodeContent")
        if not isinstance(path, str) or not isinstance(content, str):
            raise ValueError("write_to_file requires string TargetFile and CodeContent arguments")
        calls = [("Write", {"file_path": path, "content": content}, workspace_root)]
    elif name == "replace_file_content":
        path = args.get("TargetFile")
        old_string = args.get("TargetContent")
        new_string = args.get("ReplacementContent")
        if not all(isinstance(value, str) for value in (path, old_string, new_string)):
            raise ValueError(
                "replace_file_content requires string TargetFile, TargetContent, "
                "and ReplacementContent arguments"
            )
        calls = [
            (
                "Edit",
                {"file_path": path, "old_string": old_string, "new_string": new_string},
                workspace_root,
            )
        ]
    elif name == "multi_replace_file_content":
        path = args.get("TargetFile")
        chunks = args.get("ReplacementChunks")
        if not isinstance(path, str) or not isinstance(chunks, list) or not chunks:
            raise ValueError("multi_replace_file_content requires TargetFile and non-empty chunks")
        calls = []
        for chunk in chunks:
            if not isinstance(chunk, dict):
                raise ValueError("ReplacementChunks entries must be objects")
            old_string = chunk.get("TargetContent")
            new_string = chunk.get("ReplacementContent")
            if not isinstance(old_string, str) or not isinstance(new_string, str):
                raise ValueError("each replacement chunk requires string target and replacement")
            calls.append(
                (
                    "Edit",
                    {"file_path": path, "old_string": old_string, "new_string": new_string},
                    workspace_root,
                )
            )
    else:
        path = args.get("AbsolutePath")
        if not isinstance(path, str):
            raise ValueError("view_file requires a string AbsolutePath")
        calls = [("Read", {"file_path": path}, workspace_root)]

    conversation_id = payload.get("conversationId")
    session_id = conversation_id if isinstance(conversation_id, str) else ""
    return [
        {
            "session_id": session_id,
            "cwd": cwd,
            "hook_event_name": "PreToolUse",
            "tool_name": tool_name,
            "tool_input": tool_input,
        }
        for tool_name, tool_input, cwd in calls
    ]


def _load_hooks() -> dict[str, Any]:
    """Read the existing Claude-format hook registry."""
    config = json.loads(_HOOKS_PATH.read_text(encoding="utf-8"))
    hooks = config.get("hooks") if isinstance(config, dict) else None
    if not isinstance(hooks, dict):
        raise ValueError("koopa hooks/hooks.json has no hooks object")
    return hooks


def _run_command(
    command: str,
    payload: dict[str, Any],
    cwd: str,
    project_dir: str,
) -> tuple[int, str, str]:
    """Run one configured hook with its translated JSON payload."""
    environment = os.environ.copy()
    environment["CLAUDE_PLUGIN_ROOT"] = str(_PLUGIN_ROOT)
    environment["CLAUDE_PROJECT_DIR"] = project_dir
    try:
        result = subprocess.run(
            ["sh", "-c", command],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=True,
            cwd=cwd or None,
            env=environment,
            timeout=_TIMEOUT_SECONDS,
        )
    except subprocess.CalledProcessError as error:
        return error.returncode, error.stdout or "", error.stderr or ""
    except subprocess.TimeoutExpired as error:
        stderr = error.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        return -1, "", stderr or "A koopa guard timed out."
    except OSError as error:
        return -1, "", f"{type(error).__name__}: {error}"
    return result.returncode, result.stdout, result.stderr


def _hook_commands(hooks: dict[str, Any], event: str, tool_name: str) -> list[str]:
    """Return commands in event groups whose matcher covers the Claude tool."""
    commands = []
    groups = hooks.get(event, [])
    if not isinstance(groups, list):
        raise ValueError(f"{event} hook groups must be a list")
    for group in groups:
        if not isinstance(group, dict):
            raise ValueError(f"{event} hook groups must contain objects")
        matcher = group.get("matcher")
        if matcher and not re.fullmatch(matcher, tool_name):
            continue
        handlers = group.get("hooks", [])
        if not isinstance(handlers, list):
            raise ValueError(f"{event} hook handlers must be a list")
        for handler in handlers:
            if not isinstance(handler, dict) or not isinstance(handler.get("command"), str):
                raise ValueError(f"{event} hook handler requires a command")
            commands.append(handler["command"])
    return commands


def _permission(result: str) -> tuple[str, str]:
    """Extract a Claude hook permission and its reason from JSON output."""
    try:
        output = json.loads(result)
    except json.JSONDecodeError, ValueError:
        return "allow", ""
    if not isinstance(output, dict):
        return "allow", ""

    hook_output = output.get("hookSpecificOutput")
    if isinstance(hook_output, dict):
        decision = hook_output.get("permissionDecision")
        reason = hook_output.get("permissionDecisionReason", "")
    else:
        decision = output.get("permissionDecision", output.get("decision"))
        reason = output.get("permissionDecisionReason", output.get("reason", ""))
    if decision == "block":
        decision = "deny"
    if decision not in _DENIAL:
        return "allow", ""
    return decision, reason if isinstance(reason, str) else ""


def _pre_tool_use(payload: dict[str, Any]) -> dict[str, str]:
    """Run the matching koopa guards and combine their decisions."""
    hooks = _load_hooks()
    project_dir = _workspace_root(payload)
    decisions: list[tuple[str, str]] = []
    for call in _claude_calls(payload):
        for command in _hook_commands(hooks, "PreToolUse", call["tool_name"]):
            code, stdout, stderr = _run_command(
                command,
                call,
                call["cwd"],
                project_dir,
            )
            if code != 0:
                decisions.append(
                    ("deny", stderr.strip() or "A koopa guard failed or denied this call.")
                )
            else:
                decisions.append(_permission(stdout))

    decision, reason = max(decisions, key=lambda item: _DENIAL[item[0]], default=("allow", ""))
    response = {"decision": decision}
    if reason:
        response["reason"] = reason
    return response


def _session_start(payload: dict[str, Any]) -> dict[str, Any]:
    """Run SessionStart hooks and inject their text as Antigravity system messages."""
    hooks = _load_hooks()
    project_dir = _workspace_root(payload)
    session_id = payload.get("conversationId")
    claude_payload = {
        "session_id": session_id if isinstance(session_id, str) else "",
        "cwd": project_dir,
        "hook_event_name": "SessionStart",
    }
    messages: list[str] = []
    for command in _hook_commands(hooks, "SessionStart", ""):
        code, stdout, stderr = _run_command(command, claude_payload, project_dir, project_dir)
        if code != 0:
            if stderr.strip():
                print(stderr.strip(), file=sys.stderr)
            continue
        text = stdout.strip()
        if not text:
            continue
        try:
            output = json.loads(text)
        except json.JSONDecodeError, ValueError:
            messages.append(text)
            continue
        hook_output = output.get("hookSpecificOutput") if isinstance(output, dict) else None
        if isinstance(hook_output, dict):
            message = hook_output.get("additionalContext")
            if isinstance(message, str) and message.strip():
                messages.append(message.strip())
    return (
        {"injectSteps": [{"systemMessage": {"systemMessage": message}} for message in messages]}
        if messages
        else {}
    )


def dispatch(
    event: str,
    raw_payload: str,
    python_version: tuple[int, int],
) -> dict[str, Any]:
    """Convert one Antigravity event into an Antigravity JSON response."""
    try:
        version = (_PLUGIN_ROOT / "hooks" / "python-version").read_text().strip()
        if not re.fullmatch(r"3\.\d+", version):
            raise ValueError("invalid koopa hook Python pin")
        major, minor = (int(part) for part in version.split("."))
        if event == "PreToolUse" and python_version < (major, minor):
            return _deny(f"koopa guards need Python {version}+")
        payload = json.loads(raw_payload)
        if not isinstance(payload, dict):
            raise ValueError("hook payload must be a JSON object")
        if event == "PreToolUse":
            return _pre_tool_use(payload)
        if event == "SessionStart":
            return _session_start(payload)
        return {}
    except Exception as error:
        print(
            f"koopa Antigravity hook failed closed: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        if event == "PreToolUse":
            return _deny("koopa could not inspect the Antigravity tool call")
        return {}


def main() -> None:
    """Read one Antigravity event and print its JSON response."""
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        response = dispatch(event, sys.stdin.read(), sys.version_info[:2])
    except Exception as error:
        print(
            f"koopa Antigravity hook failed closed: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        response = (
            _deny("koopa could not inspect the Antigravity tool call")
            if event == "PreToolUse"
            else {}
        )
    print(json.dumps(response))


if __name__ == "__main__":
    main()

"""Tests for the standalone koopa plugin hook launcher."""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3]
_LAUNCHER = _ROOT / "plugins/koopa/hooks/run-hook.sh"


@pytest.fixture
def prefix(tmp_path: Path) -> Path:
    """Provide an isolated prefix with the real koopa timeout utility."""
    timeout = shutil.which("gtimeout")
    if timeout is None:
        pytest.skip("koopa gtimeout is not installed")
    prefix = tmp_path / "koopa with spaces"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin/gtimeout").symlink_to(timeout)
    return prefix


def _interpreter(
    path: Path, label: str, *, valid: bool = True, hang: bool = False, run_hang: bool = False
) -> None:
    """Create a test interpreter that recognizes the launcher's version probe."""
    path.parent.mkdir(parents=True, exist_ok=True)
    probe = "sleep 30" if hang else f"exit {0 if valid else 1}"
    path.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "-I" ]; then {probe}; fi\n'
        + ('sleep 4\nprintf x > "$KOOPA_TEST_MARKER"\n' if run_hang else "")
        + f"printf '%s\\n' '{label}' \"$AGENT_HOOK_HARNESS\" \"$@\"\n"
        "cat\n"
    )
    path.chmod(0o755)


def _run(prefix: Path, bootstrap: Path, mode: str = "--pre") -> tuple[int, str, str]:
    """Run the launcher with a controlled prefix and payload."""
    env = {
        **os.environ,
        "KOOPA_PREFIX": str(prefix),
        "KOOPA_BOOTSTRAP_PREFIX": str(bootstrap),
        "KOOPA_TEST_MARKER": str(prefix / "marker"),
        "AGENT_HOOK_HARNESS": "copilot",
    }
    try:
        result = subprocess.run(
            ["sh", str(_LAUNCHER), mode, "guard with spaces.py", "argument with spaces"],
            env=env,
            input="payload",
            text=True,
            capture_output=True,
            check=True,
            timeout=10,
        )
    except subprocess.CalledProcessError as error:
        return error.returncode, error.stdout, error.stderr
    return result.returncode, result.stdout, result.stderr


def test_launcher_prefers_bootstrap_and_preserves_input(prefix: Path, tmp_path: Path) -> None:
    """A matching bootstrap wins and receives arguments, environment and stdin."""
    bootstrap = tmp_path / "bootstrap"
    _interpreter(bootstrap / "bin/python3", "bootstrap")
    _interpreter(prefix / "bin/python3.15", "app")
    code, stdout, _stderr = _run(prefix, bootstrap)
    assert code == 0
    assert stdout == ("bootstrap\ncopilot\n-B\nguard with spaces.py\nargument with spaces\npayload")


def test_launcher_falls_back_to_matching_app(prefix: Path, tmp_path: Path) -> None:
    """A mismatched bootstrap is skipped in favor of the versioned app."""
    bootstrap = tmp_path / "bootstrap"
    _interpreter(bootstrap / "bin/python3", "bootstrap", valid=False)
    _interpreter(prefix / "bin/python3.15", "app")
    code, stdout, _stderr = _run(prefix, bootstrap)
    assert code == 0
    assert stdout.startswith("app\n")


@pytest.mark.parametrize("broken", [False, True])
def test_launcher_skips_unusable_bootstrap(prefix: Path, tmp_path: Path, broken: bool) -> None:
    """A non-executable or unlaunchable bootstrap cannot prevent app fallback."""
    bootstrap = tmp_path / "bootstrap"
    python = bootstrap / "bin/python3"
    python.parent.mkdir(parents=True)
    python.write_text("#!/nonexistent/koopa-python\n")
    python.chmod(0o755 if broken else 0o644)
    _interpreter(prefix / "bin/python3.15", "app")
    code, stdout, _stderr = _run(prefix, bootstrap)
    assert code == 0
    assert stdout.startswith("app\n")


def test_launcher_denies_missing_interpreters(prefix: Path, tmp_path: Path) -> None:
    """Missing interpreters block the tool call with a diagnostic."""
    code, _stdout, stderr = _run(prefix, tmp_path / "missing")
    assert code == 2
    assert "require Python 3.15" in stderr


def test_launcher_denies_missing_interpreter_for_antigravity(prefix: Path, tmp_path: Path) -> None:
    """Antigravity gets its native denial rather than an unhandled hook error."""
    code, stdout, stderr = _run(prefix, tmp_path / "missing", "--antigravity-pre")
    assert code == 0
    assert '"decision":"deny"' in stdout
    assert "require Python 3.15" in stderr


def test_launcher_bounds_hung_probe(prefix: Path, tmp_path: Path) -> None:
    """A hung interpreter probe is stopped before the Copilot hook deadline."""
    bootstrap = tmp_path / "bootstrap"
    _interpreter(bootstrap / "bin/python3", "bootstrap", hang=True)
    code, _stdout, stderr = _run(prefix, bootstrap)
    assert code == 2
    assert "timed out" in stderr


def test_launcher_bounds_hung_hook(prefix: Path, tmp_path: Path) -> None:
    """A timed-out hook and its child do not continue running after denial."""
    bootstrap = tmp_path / "bootstrap"
    _interpreter(bootstrap / "bin/python3", "bootstrap", run_hang=True)
    code, stdout, stderr = _run(prefix, bootstrap)
    assert code == 2
    assert stdout == ""
    assert "timed out" in stderr
    time.sleep(2)
    assert not (prefix / "marker").exists()


def test_launcher_rejects_missing_watchdog(tmp_path: Path) -> None:
    """A missing watchdog is a denial, not an unbounded execution."""
    prefix = tmp_path / "prefix"
    prefix.mkdir()
    code, _stdout, stderr = _run(prefix, tmp_path / "bootstrap")
    assert code == 2
    assert "gtimeout" in stderr


def test_launcher_discovers_checkout_without_activation(prefix: Path, tmp_path: Path) -> None:
    """A plugin inside a checkout resolves that prefix without KOOPA_PREFIX."""
    hooks = prefix / "plugins/koopa/hooks"
    hooks.mkdir(parents=True)
    shutil.copyfile(_LAUNCHER, hooks / "run-hook.sh")
    (hooks / "python-version").write_text("3.15\n")
    (prefix / ".python-version").write_text("3.15\n")
    bootstrap = tmp_path / "bootstrap"
    _interpreter(bootstrap / "bin/python3", "bootstrap")
    env = {**os.environ, "KOOPA_BOOTSTRAP_PREFIX": str(bootstrap)}
    env.pop("KOOPA_PREFIX", None)
    env["AGENT_HOOK_HARNESS"] = "copilot"
    result = subprocess.run(
        ["sh", str(hooks / "run-hook.sh"), "--pre", "guard.py"],
        env=env,
        input="payload",
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    assert result.stdout.startswith("bootstrap\ncopilot\n-B\n")


def test_launcher_finds_default_prefix_from_copied_plugin(prefix: Path, tmp_path: Path) -> None:
    """A copied plugin uses XDG data when no checkout or environment prefix is available."""
    hooks = tmp_path / "copied plugin/hooks"
    hooks.mkdir(parents=True)
    shutil.copyfile(_LAUNCHER, hooks / "run-hook.sh")
    (hooks / "python-version").write_text("3.15\n")
    data = tmp_path / "data"
    data.mkdir()
    (data / "koopa").symlink_to(prefix)
    bootstrap = Path(f"{prefix}-bootstrap")
    _interpreter(bootstrap / "bin/python3", "bootstrap")
    env = {
        **os.environ,
        "XDG_DATA_HOME": str(data),
        "AGENT_HOOK_HARNESS": "copilot",
    }
    env.pop("KOOPA_PREFIX", None)
    env.pop("KOOPA_BOOTSTRAP_PREFIX", None)
    result = subprocess.run(
        ["sh", str(hooks / "run-hook.sh"), "--pre", "guard.py"],
        env=env,
        input="payload",
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    assert result.stdout.startswith("bootstrap\ncopilot\n-B\n")


def test_launcher_runs_real_python_315(prefix: Path, tmp_path: Path) -> None:
    """The launcher starts the actual versioned Python with the original payload."""
    python = _ROOT / "bin/python3.15"
    if not python.is_file():
        pytest.skip("koopa Python 3.15 is not installed")
    (prefix / "bin/python3.15").symlink_to(python)
    script = tmp_path / "hook.py"
    script.write_text(
        "import sys\nprint('{}.{}'.format(*sys.version_info[:2]))\nprint(sys.stdin.read())\n"
    )
    env = {
        **os.environ,
        "KOOPA_PREFIX": str(prefix),
        "KOOPA_BOOTSTRAP_PREFIX": str(tmp_path / "missing"),
    }
    result = subprocess.run(
        ["sh", str(_LAUNCHER), "--pre", str(script)],
        env=env,
        input="payload",
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    assert result.stdout == "3.15\npayload\n"


def test_launcher_rejects_real_older_bootstrap(prefix: Path, tmp_path: Path) -> None:
    """A real Python 3.14 bootstrap cannot displace the pinned Python 3.15 app."""
    old_python = _ROOT / "bin/python3.14"
    python = _ROOT / "bin/python3.15"
    if not old_python.is_file() or not python.is_file():
        pytest.skip("both koopa Python 3.14 and 3.15 are required")
    bootstrap = tmp_path / "bootstrap"
    (bootstrap / "bin").mkdir(parents=True)
    (bootstrap / "bin/python3").symlink_to(old_python)
    (prefix / "bin/python3.15").symlink_to(python)
    script = tmp_path / "hook.py"
    script.write_text("import sys\nprint('{}.{}'.format(*sys.version_info[:2]))\n")
    env = {
        **os.environ,
        "KOOPA_PREFIX": str(prefix),
        "KOOPA_BOOTSTRAP_PREFIX": str(bootstrap),
    }
    result = subprocess.run(
        ["sh", str(_LAUNCHER), "--pre", str(script)],
        env=env,
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    assert result.stdout == "3.15\n"


@pytest.mark.parametrize("outgoing_app_installed", [False, True])
def test_old_plugin_after_bootstrap_upgrade(
    prefix: Path, tmp_path: Path, outgoing_app_installed: bool
) -> None:
    """An old plugin needs its matching app once bootstrap moves to a newer minor."""
    old_python = _ROOT / "bin/python3.14"
    new_python = _ROOT / "bin/python3.15"
    if not old_python.is_file() or not new_python.is_file():
        pytest.skip("both koopa Python 3.14 and 3.15 are required")
    hooks = tmp_path / "old plugin/hooks"
    hooks.mkdir(parents=True)
    shutil.copyfile(_LAUNCHER, hooks / "run-hook.sh")
    (hooks / "python-version").write_text("3.14\n")
    bootstrap = tmp_path / "bootstrap"
    (bootstrap / "bin").mkdir(parents=True)
    (bootstrap / "bin/python3").symlink_to(new_python)
    if outgoing_app_installed:
        (prefix / "bin/python3.14").symlink_to(old_python)
    env = {
        **os.environ,
        "KOOPA_PREFIX": str(prefix),
        "KOOPA_BOOTSTRAP_PREFIX": str(bootstrap),
    }
    command = [
        "sh",
        str(hooks / "run-hook.sh"),
        "--pre",
        "-c",
        "import sys; print('{}.{}'.format(*sys.version_info[:2]))",
    ]
    if outgoing_app_installed:
        result = subprocess.run(
            command, env=env, text=True, capture_output=True, check=True, timeout=10
        )
        assert result.stdout == "3.14\n"
    else:
        with pytest.raises(subprocess.CalledProcessError) as error:
            subprocess.run(command, env=env, text=True, capture_output=True, check=True, timeout=10)
        assert error.value.returncode == 2
        assert "require Python 3.14" in error.value.stderr


@pytest.mark.parametrize("mode", ["--pre", "--antigravity-pre"])
def test_launcher_denies_crashed_hook(prefix: Path, tmp_path: Path, mode: str) -> None:
    """A crashing hook cannot leak partial output or become an allow decision."""
    python = _ROOT / "bin/python3.15"
    if not python.is_file():
        pytest.skip("koopa Python 3.15 is not installed")
    (prefix / "bin/python3.15").symlink_to(python)
    script = tmp_path / "crash.py"
    script.write_text("print('partial output', flush=True)\nraise RuntimeError('hook crashed')\n")
    env = {
        **os.environ,
        "KOOPA_PREFIX": str(prefix),
        "KOOPA_BOOTSTRAP_PREFIX": str(tmp_path / "missing"),
    }
    if mode == "--pre":
        with pytest.raises(subprocess.CalledProcessError) as error:
            subprocess.run(
                ["sh", str(_LAUNCHER), mode, str(script)],
                env=env,
                text=True,
                capture_output=True,
                check=True,
                timeout=10,
            )
        assert error.value.returncode == 2
        assert error.value.stdout == ""
        assert "hook crashed" in error.value.stderr
    else:
        result = subprocess.run(
            ["sh", str(_LAUNCHER), mode, str(script)],
            env=env,
            text=True,
            capture_output=True,
            check=True,
            timeout=10,
        )
        assert json.loads(result.stdout)["decision"] == "deny"
        assert "hook crashed" in result.stderr


@pytest.mark.parametrize(
    ("config", "root_variable"),
    [
        ("hooks/hooks.json", "CLAUDE_PLUGIN_ROOT"),
        ("com.github.copilot/hooks/hooks.json", "PLUGIN_ROOT"),
    ],
)
def test_registered_hook_runs_and_blocks(config: str, root_variable: str) -> None:
    """The actual registered shell command denies a harmless tmux test payload."""
    plugin = _ROOT / "plugins/koopa"
    registry = json.loads((plugin / config).read_text())
    command = registry["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    env = {**os.environ, root_variable: str(plugin), "KOOPA_PREFIX": str(_ROOT)}
    payload = json.dumps(
        {"tool_name": "Bash", "tool_input": {"command": "tmux -L koopa-hook-test kill-server"}}
    )
    with pytest.raises(subprocess.CalledProcessError) as error:
        subprocess.run(
            ["sh", "-c", command],
            input=payload,
            text=True,
            capture_output=True,
            env=env,
            check=True,
            timeout=10,
        )
    assert error.value.returncode == 2
    assert "kill-server" in error.value.stderr


@pytest.mark.parametrize(
    ("config", "root_variable", "copilot"),
    [
        ("hooks/hooks.json", "CLAUDE_PLUGIN_ROOT", False),
        ("com.github.copilot/hooks/hooks.json", "PLUGIN_ROOT", True),
    ],
)
@pytest.mark.parametrize(("command_text", "decision"), [("uv --version", None), ("uv sync", "ask")])
def test_registered_hook_preserves_allow_and_ask(
    config: str, root_variable: str, copilot: bool, command_text: str, decision: str | None
) -> None:
    """Registered commands preserve allow and each client's native ask response."""
    plugin = _ROOT / "plugins/koopa"
    registry = json.loads((plugin / config).read_text())
    hooks = registry["hooks"]["PreToolUse"][0]["hooks"]
    command = next(hook["command"] for hook in hooks if "block_uv.py" in hook["command"])
    env = {**os.environ, root_variable: str(plugin), "KOOPA_PREFIX": str(_ROOT)}
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command_text}})
    result = subprocess.run(
        ["sh", "-c", command],
        input=payload,
        text=True,
        capture_output=True,
        env=env,
        check=True,
        timeout=10,
    )
    if decision is None:
        assert result.stdout == ""
    else:
        output = json.loads(result.stdout)
        if not copilot:
            output = output["hookSpecificOutput"]
        assert output["permissionDecision"] == decision

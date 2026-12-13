"""Roborev shell activation tests."""

import os
import pty
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("shell", ["sh", "bash", "zsh"])
@pytest.mark.parametrize("cached", [False, True], ids=["source", "cached"])
@pytest.mark.parametrize("inherited", [None, "1"], ids=["unset", "enabled"])
def test_roborev_activation(shell: str, cached: bool, inherited: str | None) -> None:
    """Disable telemetry and export the setting to child processes."""
    executable = shutil.which(shell)
    if executable is None:
        pytest.skip(f"{shell} is not installed")
    source = (
        _REPO / "lang" / shell / "include/functions.sh"
        if cached
        else _REPO / "lang" / shell / "functions/activate/activate-roborev.sh"
    )
    env = os.environ.copy()
    if inherited is None:
        env.pop("ROBOREV_TELEMETRY_ENABLED", None)
    else:
        env["ROBOREV_TELEMETRY_ENABLED"] = inherited
    result = subprocess.run(
        [
            executable,
            "-c",
            '. "$1"; _koopa_activate_roborev; "$2" -c \'printf "%s" "$ROBOREV_TELEMETRY_ENABLED"\'',
            "test-launcher",
            str(source),
            executable,
        ],
        env=env,
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stdout == "0"


def test_roborev_activation_elvish() -> None:
    """Load Elvish's shared function namespace and check the exported value."""
    executable = shutil.which("elvish")
    if executable is None:
        pytest.skip("elvish is not installed")
    functions = _REPO / "lang/elvish/functions"
    parts = ["use path\nuse platform\nuse str\nuse math"]
    for directory in ("core", "prefix", "export", "activate"):
        for path in sorted((functions / directory).glob("*.elv")):
            if path.name not in ("activate-koopa.elv", "activate-color-mode-sync.elv"):
                parts.append(path.read_text())
    parts.append((functions / "activate/activate-koopa.elv").read_text())
    parts.append("activate-roborev\n/usr/bin/printenv ROBOREV_TELEMETRY_ENABLED")
    result = subprocess.run(
        [executable, "-c", "\n".join(parts)],
        env={**os.environ, "ROBOREV_TELEMETRY_ENABLED": "1"},
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stdout.strip() == "0"


def test_roborev_activation_elvish_interactive(tmp_path: Path) -> None:
    """Run the actual Elvish entry point in a terminal and check a child process."""
    executable = shutil.which("elvish")
    if executable is None:
        pytest.skip("elvish is not installed")
    rc = tmp_path / "rc.elv"
    output = tmp_path / "telemetry"
    rc.write_text(
        f"eval (slurp < '{_REPO}/activate.elv')\n"
        f"/usr/bin/printenv ROBOREV_TELEMETRY_ENABLED > '{output}'\n"
        "exit\n"
    )
    env = {
        "HOME": str(tmp_path),
        "PATH": os.environ["PATH"],
        "TERM": "dumb",
        "KOOPA_PREFIX": str(_REPO),
        "KOOPA_FORCE": "1",
        "KOOPA_COLOR_MODE_SYNCING": "1",
        "ROBOREV_TELEMETRY_ENABLED": "1",
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    master, slave = pty.openpty()
    try:
        subprocess.run(
            [executable, "-rc", str(rc)],
            cwd=tmp_path,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            check=True,
            timeout=30,
            start_new_session=True,
        )
    finally:
        os.close(slave)
        os.close(master)
    assert output.read_text().strip() == "0"


@pytest.mark.parametrize(
    ("shell", "arguments", "command"),
    [
        (
            "fish",
            ["--no-config", "-c"],
            f"source '{_REPO}/activate.fish'; /usr/bin/printenv ROBOREV_TELEMETRY_ENABLED",
        ),
        (
            "nu",
            ["--no-config-file", "-c"],
            f"use '{_REPO}/lang/nushell/include/header.nu' *; "
            "_koopa_run_activation; ^/usr/bin/printenv ROBOREV_TELEMETRY_ENABLED",
        ),
        (
            "pwsh",
            ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command"],
            f"$ErrorActionPreference = 'Stop'; . '{_REPO}/activate.ps1'; "
            "& /usr/bin/printenv ROBOREV_TELEMETRY_ENABLED",
        ),
    ],
)
def test_roborev_activation_other_shells(
    tmp_path: Path, shell: str, arguments: list[str], command: str
) -> None:
    """Run full activation and verify a child inherits the telemetry opt-out."""
    executable = shutil.which(shell)
    if executable is None:
        pytest.skip(f"{shell} is not installed")
    env = {
        "HOME": str(tmp_path),
        "PATH": os.environ["PATH"],
        "TERM": "dumb",
        "KOOPA_PREFIX": str(_REPO),
        "KOOPA_FORCE": "1",
        "KOOPA_ACTIVATE": "1",
        "KOOPA_COLOR_MODE_SYNCING": "1",
        "LIG_DISABLE": "1",
        "ROBOREV_TELEMETRY_ENABLED": "1",
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    result = subprocess.run(
        [executable, *arguments, command],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=True,
        text=True,
        timeout=30,
    )
    assert result.stdout.splitlines()[-1] == "0"


@pytest.mark.parametrize(
    ("header", "call"),
    [
        ("lang/sh/include/header.sh", "_koopa_activate_roborev || return 1"),
        ("lang/bash/include/header.sh", "_koopa_activate_roborev || return 1"),
        ("lang/zsh/include/header.sh", "_koopa_activate_roborev || return 1"),
        ("lang/fish/include/header.fish", "_koopa_activate_roborev"),
        ("lang/nushell/include/header.nu", "_koopa_activate_roborev"),
        (
            "lang/nushell/include/header.nu",
            "export use ../functions/activate/activate-roborev.nu *",
        ),
        ("lang/powershell/include/header.ps1", "_koopa_activate_roborev"),
        ("lang/elvish/functions/activate/activate-koopa.elv", "activate-roborev"),
    ],
)
def test_roborev_activation_is_wired(header: str, call: str) -> None:
    """Enable the telemetry opt-out in every shell activation path."""
    lines = [line.strip() for line in (_REPO / header).read_text().splitlines()]
    assert call in lines

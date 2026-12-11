"""Antigravity CLI (agy) shell activation tests."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("shell", ["sh", "bash", "zsh"])
@pytest.mark.parametrize("cached", [False, True], ids=["source", "cached"])
def test_antigravity_activation(shell: str, cached: bool) -> None:
    """Export the value that agy accepts to disable its background auto-updater."""
    executable = shutil.which(shell)
    if executable is None:
        pytest.skip(f"{shell} is not installed")
    env = dict(os.environ)
    env.pop("AGY_CLI_DISABLE_AUTO_UPDATE", None)
    source = (
        _REPO / "lang" / shell / "include/functions.sh"
        if cached
        else _REPO / "lang" / shell / "functions/activate/activate-antigravity-cli.sh"
    )
    result = subprocess.run(
        [
            executable,
            "-c",
            '. "$1"; _koopa_activate_antigravity_cli; '
            + 'printf "%s\\n" "$AGY_CLI_DISABLE_AUTO_UPDATE"',
            "test-launcher",
            str(source),
        ],
        env=env,
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stdout.splitlines() == ["true"]


@pytest.mark.parametrize(
    ("header", "call"),
    [
        ("lang/sh/include/header.sh", "_koopa_activate_antigravity_cli || return 1"),
        ("lang/bash/include/header.sh", "_koopa_activate_antigravity_cli || return 1"),
        ("lang/zsh/include/header.sh", "_koopa_activate_antigravity_cli || return 1"),
        ("lang/fish/include/header.fish", "_koopa_activate_antigravity_cli"),
        ("lang/nushell/include/header.nu", "_koopa_activate_antigravity_cli"),
        ("lang/powershell/include/header.ps1", "_koopa_activate_antigravity_cli"),
        ("lang/elvish/functions/activate/activate-koopa.elv", "activate-antigravity-cli"),
    ],
)
def test_antigravity_activation_is_wired(header: str, call: str) -> None:
    """Call the agy activation from every shell's activation sequence."""
    lines = [line.strip() for line in (_REPO / header).read_text().splitlines()]
    assert call in lines

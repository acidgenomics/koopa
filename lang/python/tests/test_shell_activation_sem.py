"""Sem shell activation tests."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("shell", ["sh", "bash", "zsh"])
@pytest.mark.parametrize("cached", [False, True], ids=["source", "cached"])
def test_sem_activation(shell: str, cached: bool) -> None:
    """Disable telemetry even if an inherited setting tries to enable it."""
    executable = shutil.which(shell)
    if executable is None:
        pytest.skip(f"{shell} is not installed")
    source = (
        _REPO / "lang" / shell / "include/functions.sh"
        if cached
        else _REPO / "lang" / shell / "functions/activate/activate-sem.sh"
    )
    env = {**os.environ, "SEM_NO_TELEMETRY": "0", "SEM_TELEMETRY": "on"}
    result = subprocess.run(
        [
            executable,
            "-c",
            '. "$1"; _koopa_activate_sem; "$2" -c \'printf "%s" "$SEM_NO_TELEMETRY"\'',
            "test-launcher",
            str(source),
            executable,
        ],
        env=env,
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stdout == "1"


@pytest.mark.parametrize(
    ("header", "call"),
    [
        ("lang/sh/include/header.sh", "_koopa_activate_sem || return 1"),
        ("lang/bash/include/header.sh", "_koopa_activate_sem || return 1"),
        ("lang/zsh/include/header.sh", "_koopa_activate_sem || return 1"),
        ("lang/fish/include/header.fish", "_koopa_activate_sem"),
        ("lang/nushell/include/header.nu", "_koopa_activate_sem"),
        ("lang/nushell/include/header.nu", "export use ../functions/activate/activate-sem.nu *"),
        ("lang/powershell/include/header.ps1", "_koopa_activate_sem"),
        ("lang/elvish/functions/activate/activate-koopa.elv", "activate-sem"),
    ],
)
def test_sem_activation_is_wired(header: str, call: str) -> None:
    """Enable the telemetry opt-out in every shell activation path."""
    lines = [line.strip() for line in (_REPO / header).read_text().splitlines()]
    assert call in lines

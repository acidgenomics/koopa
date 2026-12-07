"""Databricks CLI shell activation tests."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parameterize("shell", ["sh", "bash", "zsh"])
@pytest.mark.parameterize("cached", [False, True], ids=["source", "cached"])
def test_databricks_activation(shell: str, cached: bool) -> None:
    """Export the opt-out that turns off the Databricks AI tools auto-install."""
    executable = shutil.which(shell)
    if executable is None:
        pytest.skip(f"{shell} is not installed")
    env = dict(os.environ)
    env.pop("DATABRICKS_AITOOLS_AUTO_INSTALL", None)
    source = (
        _REPO / "lang" / shell / "include/functions.sh"
        if cached
        else _REPO / "lang" / shell / "functions/activate/activate-databricks-cli.sh"
    )
    result = subprocess.run(
        [
            executable,
            "-c",
            '. "$1"; _koopa_activate_databricks_cli; '
            'printf "%s\\n" "$DATABRICKS_AITOOLS_AUTO_INSTALL"',
            "test-launcher",
            str(source),
        ],
        env=env,
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stdout.splitlines() == ["false"]


@pytest.mark.parameterize(
    ("header", "call"),
    [
        ("lang/sh/include/header.sh", "_koopa_activate_databricks_cli || return 1"),
        ("lang/bash/include/header.sh", "_koopa_activate_databricks_cli || return 1"),
        ("lang/zsh/include/header.sh", "_koopa_activate_databricks_cli || return 1"),
        ("lang/fish/include/header.fish", "_koopa_activate_databricks_cli"),
        ("lang/nushell/include/header.nu", "_koopa_activate_databricks_cli"),
        (
            "lang/nushell/include/header.nu",
            "export use ../functions/activate/activate-databricks-cli.nu *",
        ),
        ("lang/powershell/include/header.ps1", "_koopa_activate_databricks_cli"),
        ("lang/elvish/functions/activate/activate-koopa.elv", "activate-databricks-cli"),
    ],
)
def test_databricks_activation_is_wired(header: str, call: str) -> None:
    """Call the Databricks activation from every shell's activation sequence."""
    lines = [line.strip() for line in (_REPO / header).read_text().splitlines()]
    assert call in lines

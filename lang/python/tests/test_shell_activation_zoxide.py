"""Zoxide shell activation tests."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("cached", [False, True], ids=["source", "cached"])
def test_bash_lazy_zoxide_activation_satisfies_doctor(
    cached: bool,
    tmp_path: Path,
) -> None:
    """Run the Bash hook before the first lazy zoxide command."""
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("Bash is not installed")
    prefix = tmp_path / "koopa"
    bin_dir = prefix / "bin"
    bin_dir.mkdir(parents=True)
    zoxide = bin_dir / "zoxide"
    zoxide.write_text(
        """#!/usr/bin/env bash
cat <<'EOF'
__zoxide_hook() {
    __zoxide_hook_ok=1
}
__zoxide_z() {
    if [[ -z ${__zoxide_hook_ok:-} ]]
    then
        printf 'zoxide doctor warning\\n' >&2
    fi
}
alias z=__zoxide_z
EOF
"""
    )
    zoxide.chmod(0o755)
    source = (
        _REPO / "lang/bash/include/functions.sh"
        if cached
        else _REPO / "lang/bash/functions/activate/activate-zoxide.sh"
    )
    env = {
        "HOME": str(tmp_path),
        "KOOPA_PREFIX": str(prefix),
        "PATH": os.environ["PATH"],
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
    }
    result = subprocess.run(
        [
            bash,
            "--noprofile",
            "--norc",
            "-c",
            f"source {source!s}; _koopa_activate_zoxide; __zoxide_z; "
            'printf "hook=%s\\n" "${__zoxide_hook_ok:-0}"',
        ],
        env=env,
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stderr == ""
    assert result.stdout.splitlines() == ["hook=1"]

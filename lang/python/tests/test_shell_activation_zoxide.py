"""Zoxide shell activation tests."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    ("shell", "koopa_shell", "expected_args"),
    [
        ("sh", "/bin/bash", "init posix --hook prompt"),
        ("zsh", "/bin/bash", "init zsh"),
    ],
)
@pytest.mark.parametrize("cached", [False, True], ids=["source", "bundle"])
@pytest.mark.parametrize("nounset", [False, True], ids=["nounset-off", "nounset-on"])
def test_zoxide_initializes_for_shell_family(
    shell: str,
    koopa_shell: str,
    expected_args: str,
    cached: bool,
    nounset: bool,
    tmp_path: Path,
) -> None:
    """Choose the initializer for the shell family and preserve nounset."""
    executable = shutil.which(shell)
    if executable is None:
        pytest.skip(f"{shell} is not installed")
    prefix = tmp_path / "koopa"
    bin_dir = prefix / "bin"
    bin_dir.mkdir(parents=True)
    zoxide = bin_dir / "zoxide"
    zoxide.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$TEST_LOG"\nprintf \'%s\\n\' \'__zoxide_z() { :; }\'\n'
    )
    zoxide.chmod(0o755)
    source = (
        _REPO / "lang" / shell / "include/functions.sh"
        if cached
        else _REPO / "lang" / shell / "functions/activate/activate-zoxide.sh"
    )
    env = {
        "HOME": str(tmp_path),
        "KOOPA_PREFIX": str(prefix),
        "KOOPA_SHELL": koopa_shell,
        "PATH": os.environ["PATH"],
        "TEST_LOG": str(tmp_path / "zoxide.log"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
    }
    command = (
        '. "$1"; _koopa_bin_prefix() { printf "%s/bin\\n" "$KOOPA_PREFIX"; }; '
        f"set {'-u' if nounset else '+u'}; "
        '_koopa_activate_zoxide; case "$-" in *u*) printf "nounset=on\\n" ;; '
        '*) printf "nounset=off\\n" ;; esac; __zoxide_z'
    )
    result = subprocess.run(
        [executable, "-c", command, "test-launcher", str(source)],
        env=env,
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stderr == ""
    assert result.stdout.splitlines() == [f"nounset={'on' if nounset else 'off'}"]
    assert (tmp_path / "zoxide.log").read_text().splitlines() == [expected_args]


@pytest.mark.parametrize("cached", [False, True], ids=["source", "bundle"])
def test_real_bash_zoxide_first_lazy_jump_does_not_warn(
    cached: bool,
    tmp_path: Path,
) -> None:
    """Prime the Bash doctor hook before the first lazy-loaded jump."""
    executable = shutil.which("bash")
    zoxide = _REPO / "bin/zoxide"
    if executable is None or not os.access(zoxide, os.X_OK):
        pytest.skip("Bash and koopa zoxide are required")
    target = tmp_path / "target"
    target.mkdir()
    source = (
        _REPO / "lang/bash/include/functions.sh"
        if cached
        else _REPO / "lang/bash/functions/activate/activate-zoxide.sh"
    )
    env = {
        "HOME": str(tmp_path),
        "KOOPA_PREFIX": str(_REPO),
        "PATH": f"{_REPO / 'bin'}:{os.environ['PATH']}",
        "PS1": "$ ",
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    result = subprocess.run(
        [
            executable,
            "-i",
            "-c",
            '. "$1"; _koopa_activate_zoxide; __zoxide_z "$2"; pwd',
            "test-launcher",
            str(source),
            str(target),
        ],
        env=env,
        capture_output=True,
        check=True,
        text=True,
    )
    assert Path(result.stdout.strip()).resolve() == target.resolve()
    assert "zoxide: detected a possible configuration issue." not in result.stderr


@pytest.mark.parametrize(
    ("shell", "family"),
    [("/bin/bash", "sh"), ("dash", "sh"), ("ksh", "sh"), ("zsh", "zsh")],
)
def test_real_zoxide_first_jump(shell: str, family: str, tmp_path: Path) -> None:
    """The actual zoxide init supports the first jump with each shell family."""
    executable = shutil.which(shell)
    zoxide = _REPO / "bin/zoxide"
    if executable is None or not os.access(zoxide, os.X_OK):
        pytest.skip("Shell and koopa zoxide are required")
    target = tmp_path / "target"
    target.mkdir()
    source = _REPO / "lang" / family / "include/functions.sh"
    env = {
        "HOME": str(tmp_path),
        "KOOPA_PREFIX": str(_REPO),
        "KOOPA_SHELL": shell,
        "PATH": f"{_REPO / 'bin'}:{os.environ['PATH']}",
        "PS1": "$ ",
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    result = subprocess.run(
        [
            executable,
            "-c",
            '. "$1"; _koopa_activate_zoxide; __zoxide_z "$2"; pwd',
            "test-launcher",
            str(source),
            str(target),
        ],
        env=env,
        capture_output=True,
        check=True,
        text=True,
    )
    assert Path(result.stdout.strip()).resolve() == target.resolve()
    assert result.stderr == ""

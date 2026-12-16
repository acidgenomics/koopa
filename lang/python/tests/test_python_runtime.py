"""Tests for preparing a Python runtime migration."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from koopa.python_runtime import prepare_python_runtime


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Create a minimal checkout without touching the live installation."""
    for path in ("etc/koopa", "docs", "bin", "plugins/koopa/hooks"):
        (tmp_path / path).mkdir(parents=True)
    (tmp_path / ".python-version").write_text("3.15\n")
    (tmp_path / "plugins/koopa/hooks/python-version").write_text("3.15\n")
    (tmp_path / "plugins/koopa/hooks/ruff.toml").write_text('target-version = "py315"\n')
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nrequires-python = ">=3.14"\nclassifiers = [\n'
        '  "Programming Language :: Python :: 3.15",\n]\n'
    )
    (tmp_path / "bootstrap.sh").write_text(
        "install_python() {\n    __kvar_version='3.15.3'\n}\n"
        "install_python_uv() {\n    __kvar_uv_version='1.0'\n"
        "    __kvar_python_version='3.15.2'\n}\n"
    )
    text = "[Python](https://www.python.org/) 3.15, which will be bootstrap installed\n"
    (tmp_path / "README.md").write_text(text)
    (tmp_path / "docs/installation.md").write_text(text)
    (tmp_path / "etc/koopa/bootstrap-version.txt").write_text("2026.01.01.0000\n")
    (tmp_path / "etc/koopa/app.json").write_text(
        json.dumps({"python3.16": {"version": "3.16.2"}, "python": {"alias_of": "python3.14"}})
    )
    (tmp_path / "bin/python3.16").touch()
    (tmp_path / "uv.lock").write_text("old lock\n")
    return tmp_path


def test_prepare_runtime_updates_pins_and_lock(checkout: Path) -> None:
    """The next minor updates only the intended pins and preserves the alias."""

    def run(args: list[str], **_kwargs: object) -> None:
        if "lock" in args:
            (checkout / "uv.lock").write_text("new lock\n")

    with (
        patch("koopa.python_runtime.shutil.which", return_value="/usr/bin/uv"),
        patch("koopa.python_runtime.subprocess.run", side_effect=run) as command,
        patch("koopa.python_runtime.time.strftime", return_value="2027.01.01.0000"),
    ):
        prepare_python_runtime(checkout, "3.16")
    assert (checkout / ".python-version").read_text() == "3.16\n"
    assert (checkout / "plugins/koopa/hooks/python-version").read_text() == "3.16\n"
    assert (checkout / "plugins/koopa/hooks/ruff.toml").read_text() == 'target-version = "py316"\n'
    assert (checkout / "bootstrap.sh").read_text().count("3.16.2") == 2
    project = (checkout / "pyproject.toml").read_text()
    assert 'requires-python = ">=3.14"' in project
    assert "Python :: 3.15" in project
    assert "Python :: 3.16" in project
    assert "3.16, which will" in (checkout / "README.md").read_text()
    assert "3.16, which will" in (checkout / "docs/installation.md").read_text()
    assert (checkout / "etc/koopa/bootstrap-version.txt").read_text() == "2027.01.01.0000\n"
    assert (checkout / "uv.lock").read_text() == "new lock\n"
    assert (
        json.loads((checkout / "etc/koopa/app.json").read_text())["python"]["alias_of"]
        == "python3.14"
    )
    assert command.call_args_list[1].args[0] == [
        "/usr/bin/uv",
        "lock",
        "--python",
        str(checkout / "bin/python3.16"),
        "--no-python-downloads",
    ]


def test_prepare_runtime_restores_files_when_lock_fails(checkout: Path) -> None:
    """A failed lock operation leaves all source files and the old lock intact."""
    before = {path: path.read_bytes() for path in checkout.rglob("*") if path.is_file()}

    def run(args: list[str], **_kwargs: object) -> None:
        if "lock" in args:
            (checkout / "uv.lock").write_text("partial lock\n")
            raise subprocess.CalledProcessError(1, args)

    with (
        patch("koopa.python_runtime.shutil.which", return_value="/usr/bin/uv"),
        patch("koopa.python_runtime.subprocess.run", side_effect=run),
        patch("koopa.python_runtime.time.strftime", return_value="2027.01.01.0000"),
        pytest.raises(subprocess.CalledProcessError),
    ):
        prepare_python_runtime(checkout, "3.16")
    assert {path: path.read_bytes() for path in before} == before


@pytest.mark.parametrize("target", ["3.15", "3.17", "3.16.0", "python3.16"])
def test_prepare_runtime_rejects_invalid_target(checkout: Path, target: str) -> None:
    """Invalid or non-adjacent version requests never change the checkout."""
    with pytest.raises(ValueError, match="Expected"):
        prepare_python_runtime(checkout, target)
    assert (checkout / ".python-version").read_text() == "3.15\n"


def test_prepare_runtime_rejects_cooldown(checkout: Path) -> None:
    """A fresh registry pin cannot bypass the uv bootstrap cooldown."""
    with (
        patch("koopa.python_runtime._past_bootstrap_uv_cooldown", return_value=False),
        pytest.raises(ValueError, match="cooldown"),
    ):
        prepare_python_runtime(checkout, "3.16")
    assert (checkout / ".python-version").read_text() == "3.15\n"


def test_prepare_runtime_rejects_mismatched_bootstrap(checkout: Path) -> None:
    """A stale bootstrap minor cannot be silently replaced."""
    bootstrap = checkout / "bootstrap.sh"
    bootstrap.write_text(bootstrap.read_text().replace("3.15.2", "3.14.9"))
    with (
        patch("koopa.python_runtime.shutil.which", return_value="/usr/bin/uv"),
        patch("koopa.python_runtime.subprocess.run"),
        pytest.raises(ValueError, match="does not match"),
    ):
        prepare_python_runtime(checkout, "3.16")
    assert (checkout / ".python-version").read_text() == "3.15\n"


def test_prepare_runtime_rejects_mismatched_hook_pin(checkout: Path) -> None:
    """A stale plugin pin is not silently overwritten during a runtime migration."""
    (checkout / "plugins/koopa/hooks/python-version").write_text("3.14\n")
    with pytest.raises(ValueError, match="Hook Python pin"):
        prepare_python_runtime(checkout, "3.16")
    assert (checkout / ".python-version").read_text() == "3.15\n"


def test_prepare_runtime_rejects_mismatched_hook_ruff_target(checkout: Path) -> None:
    """A stale hook lint target cannot be silently replaced."""
    (checkout / "plugins/koopa/hooks/ruff.toml").write_text('target-version = "py310"\n')
    with pytest.raises(ValueError, match="hook Ruff target"):
        prepare_python_runtime(checkout, "3.16")
    assert (checkout / "plugins/koopa/hooks/python-version").read_text() == "3.15\n"


def test_prepare_runtime_with_real_uv(checkout: Path) -> None:
    """The actual uv command locks a prepared checkout without changing its venv."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is not installed")
    target = f"{sys.version_info.major}.{sys.version_info.minor}"
    old = f"{sys.version_info.major}.{sys.version_info.minor - 1}"
    patch_version = f"{target}.{sys.version_info.micro}"
    (checkout / ".python-version").write_text(f"{old}\n")
    (checkout / "plugins/koopa/hooks/python-version").write_text(f"{old}\n")
    (checkout / "plugins/koopa/hooks/ruff.toml").write_text(
        f'target-version = "py{old.replace(".", "")}"\n'
    )
    (checkout / "pyproject.toml").write_text(
        f'[project]\nname = "koopa-runtime-test"\nversion = "1.0"\n'
        f'requires-python = ">=3.12"\nclassifiers = [\n'
        f'  "Programming Language :: Python :: {old}",\n]\n'
    )
    (checkout / "bootstrap.sh").write_text(
        f"install_python() {{\n    __kvar_version='{old}.0'\n}}\n"
        f"install_python_uv() {{\n    __kvar_uv_version='1.0'\n"
        f"    __kvar_python_version='{old}.0'\n}}\n"
    )
    text = f"[Python](https://www.python.org/) {old}, which will be bootstrap installed\n"
    (checkout / "README.md").write_text(text)
    (checkout / "docs/installation.md").write_text(text)
    (checkout / "etc/koopa/app.json").write_text(
        json.dumps({f"python{target}": {"version": patch_version}})
    )
    python = checkout / "bin" / f"python{target}"
    python.symlink_to(sys.executable)
    (checkout / "uv.lock").unlink()
    with patch("koopa.python_runtime.time.strftime", return_value="2099.01.01.0000"):
        prepare_python_runtime(checkout, target)
    subprocess.run(
        [uv, "lock", "--check", "--python", str(python), "--no-python-downloads"],
        cwd=checkout,
        check=True,
    )
    assert not (checkout / ".venv").exists()


def test_prepare_runtime_handles_current_bootstrap_layout(checkout: Path) -> None:
    """Both pins in the real bootstrap script are upgraded."""
    root = Path(__file__).resolve().parents[3]
    script = (root / "bootstrap.sh").read_text()
    current = (root / ".python-version").read_text().strip()
    target = f"3.{int(current.split('.')[1]) + 1}"
    (checkout / ".python-version").write_text(f"{current}\n")
    (checkout / "plugins/koopa/hooks/python-version").write_text(f"{current}\n")
    (checkout / "plugins/koopa/hooks/ruff.toml").write_text(
        f'target-version = "py{current.replace(".", "")}"\n'
    )
    (checkout / "pyproject.toml").write_text(
        f'[project]\nrequires-python = ">=3.14"\nclassifiers = [\n'
        f'  "Programming Language :: Python :: {current}",\n]\n'
    )
    (checkout / "bootstrap.sh").write_text(script)
    text = f"[Python](https://www.python.org/) {current}, which will be bootstrap installed\n"
    (checkout / "README.md").write_text(text)
    (checkout / "docs/installation.md").write_text(text)
    (checkout / "etc/koopa/app.json").write_text(
        json.dumps({f"python{target}": {"version": f"{target}.1"}})
    )
    (checkout / "bin" / f"python{target}").touch(exist_ok=True)
    with (
        patch("koopa.python_runtime.shutil.which", return_value="/usr/bin/uv"),
        patch("koopa.python_runtime.subprocess.run"),
        patch("koopa.python_runtime.time.strftime", return_value="2099.01.01.0000"),
    ):
        prepare_python_runtime(checkout, target)
    bootstrap = (checkout / "bootstrap.sh").read_text()
    assert f"__kvar_version='{target}.1'" in bootstrap
    assert f"__kvar_python_version='{target}.1'" in bootstrap

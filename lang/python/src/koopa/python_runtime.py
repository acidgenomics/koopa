"""Prepare a koopa Python runtime minor-version migration."""

import json
import re
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

from koopa.version_check import _past_bootstrap_uv_cooldown


def _replace_once(text: str, pattern: str, replacement: str, name: str) -> str:
    result, count = re.subn(pattern, lambda _: replacement, text)
    if count != 1:
        msg = f"Expected exactly one {name}; found {count}."
        raise ValueError(msg)
    return result


def prepare_python_runtime(root: Path, target: str) -> None:
    """Prepare source pins for a validated Python runtime upgrade.

    Parameters
    ----------
    root : Path
        Koopa checkout root.
    target : str
        Next Python minor version, for example ``3.16``.
    """
    if not re.fullmatch(r"3\.\d+", target):
        msg = "Expected a Python minor version such as 3.16."
        raise ValueError(msg)
    version_path = root / ".python-version"
    current = version_path.read_text().strip()
    if not re.fullmatch(r"3\.\d+", current):
        msg = f"Invalid current Python version: {current!r}."
        raise ValueError(msg)
    if int(target.split(".")[1]) != int(current.split(".")[1]) + 1:
        msg = f"Expected the next Python minor after {current}, not {target}."
        raise ValueError(msg)
    hook_version_path = root / "plugins/koopa/hooks/python-version"
    hook_version = hook_version_path.read_text().strip()
    if hook_version != current:
        msg = f"Hook Python pin {hook_version!r} does not match runtime {current}."
        raise ValueError(msg)
    hook_ruff_path = root / "plugins/koopa/hooks/ruff.toml"
    hook_ruff = _replace_once(
        hook_ruff_path.read_text(),
        rf'(?m)^target-version = "py{re.escape(current.replace(".", ""))}"$',
        f'target-version = "py{target.replace(".", "")}"',
        "hook Ruff target",
    )
    registry = json.loads((root / "etc/koopa/app.json").read_text())
    entry = registry.get(f"python{target}")
    if not isinstance(entry, dict):
        msg = f"Missing python{target} registry entry."
        raise ValueError(msg)
    version = entry.get("version")
    if not isinstance(version, str) or not re.fullmatch(rf"{re.escape(target)}\.\d+", version):
        msg = f"Invalid stable version for python{target}: {version!r}."
        raise ValueError(msg)
    if not _past_bootstrap_uv_cooldown(entry.get("date", "")):
        msg = f"python{target} has not cleared the bootstrap uv cooldown."
        raise ValueError(msg)
    python = root / "bin" / f"python{target}"
    if not python.is_file():
        msg = f"Install python{target} before preparing the migration: {python} is missing."
        raise FileNotFoundError(msg)
    expected = tuple(map(int, target.split(".")))
    subprocess.run(
        [str(python), "-c", f"import sys; sys.exit(sys.version_info[:2] != {expected!r})"],
        check=True,
    )
    uv = shutil.which("uv")
    if uv is None:
        msg = "uv is required to regenerate the lockfile."
        raise FileNotFoundError(msg)

    project_path = root / "pyproject.toml"
    project = project_path.read_text()
    metadata = tomllib.loads(project)["project"]
    requirement = metadata["requires-python"]
    if not re.fullmatch(r">=3\.\d+", requirement):
        msg = f"Unsupported requires-python constraint: {requirement!r}."
        raise ValueError(msg)
    if int(requirement.split(".")[1]) > int(current.split(".")[1]):
        msg = f"requires-python {requirement!r} excludes the outgoing Python {current}."
        raise ValueError(msg)
    classifier = f"Programming Language :: Python :: {target}"
    if classifier in metadata["classifiers"]:
        msg = f"Python {target} is already declared in the classifiers."
        raise ValueError(msg)
    old_classifier = f'  "Programming Language :: Python :: {current}",'
    project = _replace_once(
        project,
        re.escape(old_classifier),
        f'{old_classifier}\n  "{classifier}",',
        "current Python classifier",
    )
    bootstrap_path = root / "bootstrap.sh"
    bootstrap = bootstrap_path.read_text()
    for function, variable in (("python", "version"), ("python_uv", "python_version")):
        pattern = (
            rf"install_{function}\(\) \{{\n(?:(?!\}})[^\n]*\n)*?"
            rf"    __kvar_{variable}='([^']+)'"
        )
        matches = list(re.finditer(pattern, bootstrap))
        if len(matches) != 1:
            msg = f"Expected exactly one bootstrap {function} version; found {len(matches)}."
            raise ValueError(msg)
        match = matches[0]
        old = match.group(1)
        if not old.startswith(f"{current}."):
            msg = f"Bootstrap {function} pin {old!r} does not match Python {current}."
            raise ValueError(msg)
        bootstrap = bootstrap[: match.start(1)] + version + bootstrap[match.end(1) :]

    updates = {
        version_path: f"{target}\n",
        hook_version_path: f"{target}\n",
        hook_ruff_path: hook_ruff,
        project_path: project,
        bootstrap_path: bootstrap,
    }
    for path in (root / "README.md", root / "docs/installation.md"):
        old = f"[Python](https://www.python.org/) {current}, which will be bootstrap installed"
        new = f"[Python](https://www.python.org/) {target}, which will be bootstrap installed"
        updates[path] = _replace_once(path.read_text(), re.escape(old), new, str(path))
    stamp_path = root / "etc/koopa/bootstrap-version.txt"
    stamp = time.strftime("%Y.%m.%d.%H%M")
    if stamp <= stamp_path.read_text().strip():
        msg = "Bootstrap version stamp is not newer; retry after the next minute."
        raise ValueError(msg)
    updates[stamp_path] = f"{stamp}\n"
    lock_path = root / "uv.lock"
    originals = {path: path.read_bytes() for path in updates}
    lock_original = lock_path.read_bytes() if lock_path.exists() else None
    try:
        for path, content in updates.items():
            path.write_text(content)
        subprocess.run(
            [uv, "lock", "--python", str(python), "--no-python-downloads"],
            cwd=root,
            check=True,
        )
    except Exception:
        for path, content in originals.items():
            path.write_bytes(content)
        if lock_original is None:
            lock_path.unlink(missing_ok=True)
        else:
            lock_path.write_bytes(lock_original)
        raise
    print(f"Prepared Python {current} -> {target} (bootstrap {version}).")
    print("Validate both Python versions, mirror bootstrap sources, and review before rollout.")

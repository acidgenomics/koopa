"""Install Databricks Genie Code CLI.

The package layout must stay intact: ``genie`` locates bundled tools by walking
up to the ``genie-package.json``. The upstream self-updater writes to
``~/.local/bin/genie``, which can shadow koopa's pinned binary when that
directory precedes kooa's bin on PATH. Do not run ``genie update``.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from koopa.archive import extract
from koopa.download import download
from koopa.system import arch2

_BASE_URL = "https://github.com/databricks/genie-code-cli"
_TARGETS = {
    ("darwin", "arm64"): "aarch64-apple-darwin",
    ("linux", "amd64"): "x86_64-unknown-linux-musl",
    ("linux", "arm64"): "aarch64-unknown-linux-musl",
}


def _package_path(prefix: Path, relative: object, *, field: str) -> Path:
    if not isinstance(relative, str) or not relative:
        raise RuntimeError(f"genie-code-cli: invalid {field} in genie-package.json")
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise RuntimeError(f"genie-code-cli: unsafe {field} in genie-package.json: {relative}")
    return prefix / path


def _validate_package(prefix: Path, version: str, *, is_linux: bool) -> Path:
    manifest_path = prefix / "genie-package.json"
    if not manifest_path.is_file():
        raise RuntimeError("genie-code-cli: extracted package is missing genie-package.json")
    with manifest_path.open(encoding="utf-8") as fh:
        manifest = json.load(fh)
    if (
        not isinstance(manifest, dict)
        or manifest.get("layoutVersion") != 1
        or manifest.get("entrypoint") != "bin/genie"
        or manifest.get("version") != version
    ):
        raise RuntimeError("genie-code-cli: extracted package manifest does not match the pin")

    resources_dir = _package_path(prefix, manifest.get("resourcesDir"), field="resourcesDir")
    path_dir = _package_path(prefix, manifest.get("pathDir"), field="pathDir")
    required_executables = [
        prefix / "bin/genie",
        prefix / "bin/genie-code-mode-host",
        path_dir / "rg",
    ]
    if is_linux:
        required_executables.append(resources_dir / "bwrap")
    if not resources_dir.is_dir() or not path_dir.is_dir():
        raise RuntimeError(
            "genoe-code-cli: extracted package is missing a declared resource directory"
        )
    for executable in required_executables:
        if not executable.is_file() or not os.access(executable, os.X_OK):
            raise RuntimeError(
                f"genie-code-cli: extracted package is missing executable {executable}"
            )
    return prefix / "bin/genie"


def main(
    *,
    name: str,
    version: str,
    prefix: str,
    passthrough_args: list[str] | None = None,
) -> None:
    """Install Genie Code CLI.

    Parameters
    ----------
    name : str
        Application name.
    version : str
        Application version.
    prefix : str
        Installation prefix directory.
    passthrough_args : list[str] | None, optional
        Extra ``--flag=value`` arguments derived from the app's
        ``installer_args`` entry in app.json.
    """
    os_key = (
        "darwin"
        if sys.platform == "darwin"
        else "linux"
        if sys.platform.startswith("linux")
        else ""
    )
    targets = _TARGETS.get((os_key, arch2()))
    if target is None:
        raise RuntimeError(f"genie-code-cli: unsupported platform ({sys.platform}/{arch2()})")

    release_url = f"{_BASE_URL}/releases/download/v{version}"
    archive_name = f"genie-package-{target}.tar.gz"
    archive_url = f"{release_url}/{archive_name}"
    prefix_path = Path(prefix)
    with tempfile.TemporaryDirectory(prefix="koopa-genie-code-cli-") as temp_dir:
        temp_path = Path(temp_dir)
        archive = Path(download(archive_url, output=str(temp_path / archive_name)))
        checksum_file = Path(
            download(f"{archive_url}.sha256", output=str(temp_path / f"{archive_name}.sha256"))
        )
        checksum_text = checksum_file.read_text(encoding="utf-8").strip()
        checksum_match = re.fullmatch(r"([0-9a-fA-F]{64})(?:[ \t]+\*?.+)?", checksum_text)
        if checksum_match is None:
            raise RuntimeError(f"genie-code-cli: malformed SHA-256 sidecar for {archive_name}")
        expected = checksum_match.group(1).lower()
        digest = hashlib.sha256()
        with archive.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
        actual = digest.hexdigest()
        if actual != expected:
            raise RuntimeError(
                f"genie-code-cli: SHA-256 mismatch for {archive_name}\n"
                f"  expected: {expected}\n"
                f"  actual:   {actual}"
            )

        license_files: dict[str, Path] = {}
        for filename in ("LICENSE", "NOTICE"):
            license_url = (
                f"https://raw.githubusercontent.com/databricks/genie-code-cli/v{version}/{filename}"
            )
            license_files[filename] = Path(download(license_url, output=str(temp_path / filename)))

        extract(str(archive), prefix)
        is_linux = os_key == "linux"
        genie = _validate_package(prefix_path, version, is_linux=is_linux)

        docs_dir = prefix_path / "share/doc/genie-code-cli"
        docs_dir.mkdir(parents=True, exist_ok=True)
        for filename, source in license_files.items():
            shutil.copyfile(source, docs_dir / filename)

        result = subprocess.run(
            [str(genie), "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
        reported_version = result.stdout.strip().split()
        if not reported_version or reported_version[-1].removeprefix("v") != version:
            raise RuntimeError(
                f"genie-code-cli: expected version {version}, got {result.stdout.strip()!r}"
            )

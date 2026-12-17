"""Install r-xcode-openmp."""

import shutil
import tarfile
import tempfile
from pathlib import Path

from koopa.download import download


def main(
    *,
    name: str,
    version: str,
    prefix: str,
    passthrough_args: list[str] | None = None,
) -> None:
    """Install r-xcode-openmp.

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
    if not prefix:
        from koopa.install import InstallConfig, install_app

        install_app(InstallConfig(name=name, version=version, platform="macos", deps=False))
        return
    url = f"https://mac.r-project.org/openmp/openmp-{version}-darwin20-Release.tar.gz"
    tar_file = download(url)
    with tempfile.TemporaryDirectory(prefix="koopa-r-openmp-") as tmp:
        with tarfile.open(tar_file, "r:gz") as archive:
            archive.extractall(tmp, filter="data")
        source = Path(tmp) / "usr" / "local"
        for required in ("include/omp.h", "lib/libomp.dylib"):
            if not (source / required).is_file():
                msg = f"OpenMP archive is missing {required}."
                raise RuntimeError(msg)
        for directory in ("include", "lib"):
            shutil.copytree(source / directory, Path(prefix) / directory, dirs_exist_ok=True)

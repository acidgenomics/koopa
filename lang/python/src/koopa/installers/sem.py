"""Install sem.

Keep the upstream release binary: its cloud-login hint has no opt-out in
sem 0.30.1, and disabling telemetry does not suppress it.
"""

import hashlib
import os
import sys

from koopa.archive import extract
from koopa.download import download
from koopa.system import arch2


def main(
    *,
    name: str,
    version: str,
    prefix: str,
    passthrough_args: list[str] | None = None,
) -> None:
    """Install sem from its verified release archive.

    Parameters
    ----------
    name : str
        Application name.
    version : str
        Application version.
    prefix : str
        Installation prefix directory.
    passthrough_args : list[str] | None, optional
        Extra installer arguments.
    """
    machines = {"arm64": "arm64", "amd64": "x86_64"}
    systems = {"darwin": "darwin", "linux": "linux"}
    machine = arch2()
    if sys.platform not in systems or machine not in machines:
        msg = f"Unsupported sem platform: {sys.platform}/{machine}"
        raise RuntimeError(msg)
    artifact = f"sem-{systems[sys.platform]}-{machines[machine]}.tar.gz"
    base = f"https://github.com/Ataraxy-Labs/sem/releases/download/v{version}"
    archive = download(f"{base}/{artifact}")
    checksums = download(f"{base}/checksums.txt")
    with open(checksums) as fh:
        entries = [line.split() for line in fh if line.strip()]
    matches = [fields[0] for fields in entries if len(fields) == 2 and fields[1] == artifact]
    with open(archive, "rb") as fh:
        actual = hashlib.file_digest(fh, "sha256").hexdigest()
    if len(matches) != 1 or matches[0].lower() != actual:
        msg = f"sem: missing or mismatched SHA256 for {artifact}"
        raise RuntimeError(msg)
    extract(archive, os.path.join(prefix, "bin"))

"""Application installation functions.

Converted from Bash functions:
- install-app.sh: Install application in a versioned directory structure.
- install-app-subshell.sh: Install an application in a hardened subshell.
- install-app-from-binary-package.sh: Install from pre-built binary package.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from pathlib import Path

from koopa.app import app_json_bin, app_json_man1, resolve_alias
from koopa.archive import extract
from koopa.download import download
from koopa.exec import run
from koopa.io import app_version, import_app_json
from koopa.prefix import (
    app_prefix,
    bash_completions_prefix,
    bin_prefix,
    fish_completions_prefix,
    koopa_prefix,
    man1_prefix,
    opt_prefix,
    powershell_completions_prefix,
    zsh_completions_prefix,
)
from koopa.system import (
    arch2,
    cpu_count,
    go_network_env,
    is_admin,
    is_linux,
    is_macos,
    is_owner,
    os_slug,
    safe_build_env,
)
from koopa.xdg import xdg_cache_home, xdg_config_home, xdg_data_home

# -- Data classes -------------------------------------------------------------


@dataclass
class InstallConfig:
    """Configuration for application installation."""

    name: str
    version: str = ""
    version_key: str = ""
    prefix: str = ""
    installer: str = ""
    platform: str = "common"
    mode: str = "shared"
    # Boolean flags.
    auto_prefix: bool = False
    binary: bool = False
    copy_log_files: bool = False
    deps: bool = True
    inherit_env: bool = False
    isolate: bool = True
    link_in_bin: bool | None = None
    link_in_man1: bool | None = None
    link_in_opt: bool | None = None
    noninteractive: bool = False
    prefix_check: bool = True
    private: bool = False
    push: bool = False
    quiet: bool = False
    reinstall: bool = False
    reinstall_reason: str = ""
    update_ldconfig: bool = False
    verbose: bool = False
    # Passthrough configuration args (CMake -D style).
    passthrough_args: list[str] = field(default_factory=list)


# -- Helper functions ---------------------------------------------------------


def _is_lmod_active() -> bool:
    return bool(os.environ.get("LOADEDMODULES"))


def _app_json_version(key: str) -> str:
    """Get application version from app.json.

    Parameters
    ----------
    key : str
        App.json key to look up (usually the app name or version key).

    Returns
    -------
    str
        Version string, or an empty string if the key or version is absent.
    """
    from koopa.system import os_id

    data = import_app_json()
    entry = data.get(key, {})
    if isinstance(entry, dict):
        return app_version(entry, os_id())
    return ""


def _app_json_installer(name: str) -> str:
    """Get installer name from app.json, if different from app name.

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    str
        Installer key, or an empty string if not set.
    """
    data = import_app_json()
    entry = data.get(name, {})
    if isinstance(entry, dict):
        return entry.get("installer", "")
    return ""


def _app_dependencies(name: str) -> list[str]:
    """Get application dependencies from app.json.

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    list[str]
        Runtime dependency names.
    """
    from koopa.app import _resolve_dep_dict
    from koopa.system import os_id

    data = import_app_json()
    entry = data.get(name, {})
    if isinstance(entry, dict):
        deps = entry.get("dependencies", [])
        if isinstance(deps, str):
            return [deps]
        if isinstance(deps, dict):
            return _resolve_dep_dict(deps, {"os_id": os_id()})
        if isinstance(deps, list):
            return deps
    return []


def _app_build_dependencies(name: str) -> list[str]:
    """Get application build dependencies from app.json.

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    list[str]
        Build-only dependency names.
    """
    from koopa.app import _resolve_dep_dict
    from koopa.system import os_id

    data = import_app_json()
    entry = data.get(name, {})
    if isinstance(entry, dict):
        deps = entry.get("build_dependencies", [])
        if isinstance(deps, str):
            return [deps]
        if isinstance(deps, dict):
            return _resolve_dep_dict(deps, {"os_id": os_id()})
        if isinstance(deps, list):
            return deps
    return []


def _app_soft_dependencies(name: str) -> list[str]:
    """Get application soft dependencies from app.json.

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    list[str]
        Soft (optional) dependency names.
    """
    from koopa.app import _resolve_dep_dict
    from koopa.system import os_id

    data = import_app_json()
    entry = data.get(name, {})
    if isinstance(entry, dict):
        deps = entry.get("soft_dependencies", [])
        if isinstance(deps, str):
            return [deps]
        if isinstance(deps, dict):
            return _resolve_dep_dict(deps, {"os_id": os_id()})
        if isinstance(deps, list):
            return deps
    return []


def _app_json_revision(name: str) -> int:
    """Get recipe revision from app.json (default 0).

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    int
        Recipe revision number, or 0 if not set.
    """
    data = import_app_json()
    entry = data.get(name, {})
    if isinstance(entry, dict):
        return int(entry.get("revision", 0))
    return 0


def _binary_tarball_basename(name: str, version: str) -> str:
    """Construct S3 tarball filename, including revision suffix when > 0.

    Parameters
    ----------
    name : str
        Application name.
    version : str
        Application version.

    Returns
    -------
    str
        Tarball filename, e.g. ``"1.2.3.tar.gz"`` or ``"1.2.3-r2.tar.gz"``.
    """
    revision = _app_json_revision(name)
    if revision > 0:
        return f"{version}-r{revision}.tar.gz"
    return f"{version}.tar.gz"


def can_build_binary() -> bool:
    """Check if running on a designated builder machine (KOOPA_BUILDER=1).

    Reads '<koopa-root>/.env' as well as the environment. koopa's own '.envrc'
    loads '.env' through direnv, and 'revert_direnv_env' deletes every variable
    direnv added, so an environment-only read made a builder look like a
    consumer inside every koopa process.

    Returns
    -------
    bool
        True if this machine is a designated binary builder.
    """
    from koopa.aws import dotenv_value

    return dotenv_value("KOOPA_BUILDER") == "1"


# Binary tarballs are built with absolute paths (see push_app_build's
# 'tar -Pcz'), so a pushed tarball is only ever extractable back into this
# exact prefix (see install_app_from_binary_package's 'tar -Pxz' and its own
# matching check). Named once here and reused everywhere this rule is
# enforced or asserted, instead of repeating the '/opt/koopa' literal.
_BINARY_PREFIX = "/opt/koopa"


def _require_binary_prefix() -> None:
    """Raise if the current koopa install isn't the canonical binary-build prefix.

    Called at the top of 'push_app_build', the single choke point that creates
    a push tarball, so no caller (including 'koopa develop push-app-build',
    which has its own tar/upload code) can push an absolute-path tarball built
    against the wrong prefix into the shared bucket.
    """
    kp = koopa_prefix()
    if kp != _BINARY_PREFIX:
        msg = (
            f"Binary push is not supported for the koopa install at '{kp}'. "
            f"Tarballs record absolute paths, so they must be built against "
            f"'{_BINARY_PREFIX}'."
        )
        raise RuntimeError(msg)


_warned_flags = {"no_account_id": False, "non_default_prefix": False}


def _has_private_access() -> bool:
    """Check for the acidgenomics profile in ~/.aws/credentials and a usable account ID.

    A machine can retain a stale ``[acidgenomics]`` credentials stanza (e.g. from
    a prior builder setup) after its ``<koopa-root>/.env`` (which carries
    ``AWS_ACCOUNT_ID``) has been lost or never provisioned. Requiring both avoids
    treating that machine as having private access, which previously caused
    binary installs to be attempted and abort with "AWS_ACCOUNT_ID must be set".

    Returns
    -------
    bool
        True if both the AWS credentials profile and account ID are usable.
    """
    credentials = os.path.join(os.path.expanduser("~"), ".aws", "credentials")
    if not os.path.isfile(credentials):
        return False
    import re

    with open(credentials) as f:
        if not re.search(r"^\[acidgenomics\]$", f.read(), re.MULTILINE):
            return False
    from koopa.aws import aws_account_id

    try:
        aws_account_id()
    except RuntimeError:
        if not _warned_flags["no_account_id"]:
            _warned_flags["no_account_id"] = True
            from koopa.alert import alert_note

            alert_note(
                "'AWS_ACCOUNT_ID' is unset; skipping private binary packages and"
                f" building from source. Set it in '{koopa_prefix()}/.env' to"
                " restore binary installs."
            )
        return False
    return True


def _can_install_binary() -> bool:
    """Check if binary installation is available.

    Mirrors koopa_can_install_binary:
    - KOOPA_CAN_INSTALL_BINARY=0 -> deny
    - KOOPA_CAN_INSTALL_BINARY=1 -> allow
    - KOOPA_BUILDER=1 -> deny (builders always build from source)
    - koopa prefix must be /opt/koopa (binaries are built against this path)
    - otherwise: allow if vendor backend can pull, or acidgenomics AWS profile present

    Returns
    -------
    bool
        True if a binary package install is available.
    """
    from koopa.vendor import vendor_can_pull

    flag = os.environ.get("KOOPA_CAN_INSTALL_BINARY", "")
    if flag == "0":
        return False
    if flag == "1":
        return True
    if koopa_prefix() != _BINARY_PREFIX:
        return False
    if can_build_binary():
        return False
    return vendor_can_pull() or _has_private_access()


def _can_push_binary() -> bool:
    """Check if binary push is available.

    Allows push when:
    - KOOPA_BUILDER=1 is set, AND
    - koopa is installed at the canonical '/opt/koopa' prefix (see
      '_BINARY_PREFIX'; a pushed tarball records absolute paths, so a build
      from any other prefix can never be extracted by a puller), AND
    - either the vendor backend can push (vendor.json configured with credentials), OR
    - acidgenomics private AWS access is available and aws CLI is installed

    Note: aws-cli cannot push its own binary during its own post-install
    (aws not yet in PATH at that point). Use 'koopa develop push-app-build
    aws-cli' after installation completes.

    Returns
    -------
    bool
        True if pushing a binary package is available.
    """
    from koopa.vendor import vendor_can_push

    if not can_build_binary():
        return False
    kp = koopa_prefix()
    if kp != _BINARY_PREFIX:
        if not _warned_flags["non_default_prefix"]:
            _warned_flags["non_default_prefix"] = True
            from koopa.alert import alert_note

            alert_note(
                f"Binary push is disabled for the koopa install at '{kp}'. "
                f"Tarballs must be built against '{_BINARY_PREFIX}'."
            )
        return False
    if vendor_can_push():
        return True
    # Fall back to acidgenomics S3 path on designated builders.
    if not _has_private_access():
        return False
    from koopa.build import locate

    try:
        locate("aws")
    except FileNotFoundError:
        return False
    return True


# -- Link helpers -------------------------------------------------------------


def _replace_with_symlink(*, source: str, target: str) -> None:
    """Point 'target' at 'source', replacing whatever currently occupies it.

    A koopa-managed target is normally a symlink, but a self-updater (e.g.
    'agy') can overwrite one in place with a real file, which previously made
    the plain 'os.symlink()' call raise 'FileExistsError' on the next relink.
    Any non-symlink file or broken symlink is unlinked and replaced; a real
    directory is never removed, since that would require an implicit
    'rmtree' the caller never asked for.

    Parameters
    ----------
    source : str
        Path the new symlink should point to.
    target : str
        Path where the symlink is created or replaced.
    """
    if os.path.lexists(target):
        if os.path.isdir(target) and not os.path.islink(target):
            msg = f"Refusing to replace directory with a symlink: {target!r}"
            raise IsADirectoryError(msg)
        if not os.path.islink(target):
            from koopa.alert import alert_note

            alert_note(f"Replacing non-symlink {target!r} with a symlink.")
        os.unlink(target)
    os.symlink(source, target)


def link_in_opt(*, name: str, source: str) -> None:
    """Create symlink in koopa opt/ directory.

    Parameters
    ----------
    name : str
        Name of the symlink to create under opt/.
    source : str
        Path the symlink should point to.
    """
    if not os.path.exists(source):
        msg = f"Link source does not exist: {source!r}"
        raise FileNotFoundError(msg)
    target = os.path.join(opt_prefix(), name)
    target_dir = os.path.dirname(target)
    os.makedirs(target_dir, exist_ok=True)
    _replace_with_symlink(source=source, target=target)


def link_in_bin(*, name: str, source: str) -> None:
    """Create symlink in koopa bin/ directory.

    Parameters
    ----------
    name : str
        Name of the symlink to create under bin/.
    source : str
        Path to the binary the symlink should point to.
    """
    if not os.path.isfile(source):
        msg = f"Binary does not exist: {source!r}"
        raise FileNotFoundError(msg)
    target = os.path.join(bin_prefix(), name)
    target_dir = os.path.dirname(target)
    os.makedirs(target_dir, exist_ok=True)
    _replace_with_symlink(source=source, target=target)


def link_in_man1(*, name: str, source: str) -> None:
    """Create symlink in koopa man1/ directory.

    Parameters
    ----------
    name : str
        Name of the symlink to create under man1/.
    source : str
        Path to the man page the symlink should point to.
    """
    if not os.path.isfile(source):
        msg = f"Man page does not exist: {source!r}"
        raise FileNotFoundError(msg)
    target = os.path.join(man1_prefix(), name)
    target_dir = os.path.dirname(target)
    os.makedirs(target_dir, exist_ok=True)
    _replace_with_symlink(source=source, target=target)


def _find_bash_completion_files(prefix: str) -> list[tuple[str, str]]:
    """Return ``(source_path, filename)`` for bash completion files in an app prefix.

    Scans both the prefix root and prefix/libexec for:
      - share/bash-completion/completions/   (standard)
      - share/bash-completions/completions/  (aws-cli non-standard spelling)
      - etc/bash_completion.d/

    Parameters
    ----------
    prefix : str
        Application installation prefix directory.

    Returns
    -------
    list[tuple[str, str]]
        Pairs of source file path and completion filename.
    """
    results: list[tuple[str, str]] = []
    for root in (prefix, os.path.join(prefix, "libexec")):
        for subdir in (
            os.path.join(root, "share", "bash-completion", "completions"),
            os.path.join(root, "share", "bash-completions", "completions"),
            os.path.join(root, "etc", "bash_completion.d"),
        ):
            if os.path.isdir(subdir):
                for entry in os.listdir(subdir):
                    source = os.path.join(subdir, entry)
                    if os.path.isfile(source):
                        results.append((source, entry))
    return results


def _find_fish_completion_files(prefix: str) -> list[tuple[str, str]]:
    """Return ``(source_path, filename)`` for fish completion files in an app prefix.

    Scans both the prefix root and prefix/libexec for:
      - share/fish/vendor_completions.d/

    Parameters
    ----------
    prefix : str
        Application installation prefix directory.

    Returns
    -------
    list[tuple[str, str]]
        Pairs of source file path and completion filename.
    """
    results: list[tuple[str, str]] = []
    for root in (prefix, os.path.join(prefix, "libexec")):
        subdir = os.path.join(root, "share", "fish", "vendor_completions.d")
        if os.path.isdir(subdir):
            for entry in os.listdir(subdir):
                source = os.path.join(subdir, entry)
                if os.path.isfile(source):
                    results.append((source, entry))
    return results


def _find_zsh_completion_files(prefix: str) -> list[tuple[str, str]]:
    """Return ``(source_path, filename)`` for zsh completion files in an app prefix.

    Scans both the prefix root and prefix/libexec for:
      - share/zsh/site-functions/

    Parameters
    ----------
    prefix : str
        Application installation prefix directory.

    Returns
    -------
    list[tuple[str, str]]
        Pairs of source file path and completion filename.
    """
    results: list[tuple[str, str]] = []
    for root in (prefix, os.path.join(prefix, "libexec")):
        subdir = os.path.join(root, "share", "zsh", "site-functions")
        if os.path.isdir(subdir):
            for entry in os.listdir(subdir):
                source = os.path.join(subdir, entry)
                if os.path.isfile(source):
                    results.append((source, entry))
    return results


def _link_completions(central_dir: str, files: list[tuple[str, str]]) -> None:
    """Symlink a list of completion files into a central directory.

    Parameters
    ----------
    central_dir : str
        Central completions directory to link into.
    files : list[tuple[str, str]]
        Pairs of source file path and completion filename.
    """
    for source, name in files:
        os.makedirs(central_dir, exist_ok=True)
        target = os.path.join(central_dir, name)
        _replace_with_symlink(source=source, target=target)


def link_in_bash_completions(prefix: str) -> None:
    """Symlink bash completion files from an app prefix into the central dir.

    Parameters
    ----------
    prefix : str
        Application installation prefix directory.
    """
    _link_completions(
        bash_completions_prefix(),
        _find_bash_completion_files(prefix),
    )


def link_in_fish_completions(prefix: str) -> None:
    """Symlink fish completion files from an app prefix into the central dir.

    Parameters
    ----------
    prefix : str
        Application installation prefix directory.
    """
    _link_completions(
        fish_completions_prefix(),
        _find_fish_completion_files(prefix),
    )


def link_in_zsh_completions(prefix: str) -> None:
    """Symlink zsh completion files from an app prefix into the central dir.

    Parameters
    ----------
    prefix : str
        Application installation prefix directory.
    """
    _link_completions(
        zsh_completions_prefix(),
        _find_zsh_completion_files(prefix),
    )


def _find_powershell_completion_files(prefix: str) -> list[tuple[str, str]]:
    """Return ``(source_path, filename)`` for PowerShell completion files in an app prefix.

    Scans both the prefix root and prefix/libexec for:
      - share/powershell/completions/

    Parameters
    ----------
    prefix : str
        Application installation prefix directory.

    Returns
    -------
    list[tuple[str, str]]
        Pairs of source file path and completion filename.
    """
    results: list[tuple[str, str]] = []
    for root in (prefix, os.path.join(prefix, "libexec")):
        subdir = os.path.join(root, "share", "powershell", "completions")
        if os.path.isdir(subdir):
            for entry in os.listdir(subdir):
                source = os.path.join(subdir, entry)
                if os.path.isfile(source):
                    results.append((source, entry))
    return results


def link_in_powershell_completions(prefix: str) -> None:
    """Symlink PowerShell completion files from an app prefix into the central dir.

    Parameters
    ----------
    prefix : str
        Application installation prefix directory.
    """
    _link_completions(
        powershell_completions_prefix(),
        _find_powershell_completion_files(prefix),
    )


# -- Binary package installer -------------------------------------------------


def install_app_from_binary_package(*prefixes: str) -> None:
    """Install app from pre-built binary package.

    Downloads a pre-built tarball from the vendor backend (if configured) or
    the private acidgenomics S3 bucket, and extracts it into the target prefix.
    Inspired by Homebrew bottles.

    Parameters
    ----------
    *prefixes : str
        One or more target installation prefix directories.
    """
    from koopa.vendor import vendor_config, vendor_pull_binary, vendor_pull_priority

    if not prefixes:
        msg = "At least one prefix is required."
        raise ValueError(msg)
    arch = arch2()
    from koopa.aws import koopa_s3_bucket

    aws_profile = "acidgenomics"
    kp = koopa_prefix()
    os_str = os_slug()
    s3_bucket = f"s3://{koopa_s3_bucket('artifacts')}/binaries"
    if kp != _BINARY_PREFIX:
        msg = (
            f"Binary package installation not supported for koopa install "
            f"located at '{kp}'. Koopa must be installed at "
            f"default '{_BINARY_PREFIX}' location."
        )
        raise RuntimeError(msg)
    use_vendor = vendor_config() is not None
    vendor_only = use_vendor and vendor_pull_priority() == "vendor_only"
    tmp_dir = tempfile.mkdtemp(prefix="koopa-binary-")
    try:
        for prefix in prefixes:
            prefix_path = os.path.realpath(prefix)
            name = os.path.basename(os.path.dirname(prefix_path))
            version = os.path.basename(prefix_path)
            tarball_name = _binary_tarball_basename(name, version)
            tar_file = os.path.join(tmp_dir, f"{name}-{version}.tar.gz")
            downloaded = False
            if use_vendor:
                try:
                    vendor_pull_binary(os_str, arch, name, tarball_name, tar_file)
                    downloaded = os.path.isfile(tar_file)
                except Exception:
                    downloaded = False
            if not downloaded and not vendor_only:
                tar_url = f"{s3_bucket}/{os_str}/{arch}/{name}/{tarball_name}"
                run(
                    "aws",
                    "s3",
                    "cp",
                    "--only-show-errors",
                    "--profile",
                    aws_profile,
                    tar_url,
                    tar_file,
                )
                downloaded = os.path.isfile(tar_file)
            if not downloaded:
                msg = f"Failed to download binary: {tar_file}"
                raise FileNotFoundError(msg)
            run("tar", "-Pxz", "-f", tar_file)
            # Touch marker file.
            Path(os.path.join(prefix_path, ".koopa-binary")).touch()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# -- Subshell installer -------------------------------------------------------


# -- Push build helper --------------------------------------------------------


def _active_app_version(name: str) -> str | None:
    """Get the version of *name* currently linked under opt/, or None.

    Reads the opt/<name> symlink target rather than sorting sibling version
    directories under app/<name>/ with `sorted()`: that's a string sort, so
    e.g. "3.13.9" sorts after "3.13.15" and would silently be picked as the
    version to push once a single-digit patch release exists alongside a
    two-digit one.

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    str | None
        Currently linked version, or None if not linked.
    """
    link = os.path.join(opt_prefix(), name)
    if not os.path.islink(link):
        return None
    target = os.path.realpath(link)
    if not os.path.isdir(target):
        return None
    return os.path.basename(target)


def push_app_build(name: str, *, quiet: bool = False) -> str:
    """Push completed build to S3 and/or vendor backend.

    Returns the push confirmation message. When *quiet* is False (the
    default), also prints it immediately via ``alert_success``. Callers
    running inside a noninteractive worker process (see
    ``_install_app_worker``) must pass ``quiet=True`` and forward the
    returned message to ``koopa.progress.set_last_push_message`` instead,
    since the worker does not own the terminal and printing directly would
    race with the parent's live spinner.

    Parameters
    ----------
    name : str
        Application name.
    quiet : bool, optional
        If True, suppress the immediate success print.

    Returns
    -------
    str
        Push confirmation message.
    """
    from koopa.alert import alert_success
    from koopa.aws import koopa_s3_bucket
    from koopa.vendor import vendor_config, vendor_push_binary

    _require_binary_prefix()
    arch = arch2()
    os_str = os_slug()
    version = _active_app_version(name)
    if version is None:
        msg = f"'{name}' is not linked under opt/; nothing to push."
        raise FileNotFoundError(msg)
    prefix = os.path.join(app_prefix(), name, version)
    if not os.path.isdir(prefix):
        msg = f"App directory does not exist: {prefix}"
        raise FileNotFoundError(msg)
    s3_bucket = f"s3://{koopa_s3_bucket('artifacts')}/binaries"
    tarball_name = _binary_tarball_basename(name, version)
    fd, tar_file = tempfile.mkstemp(suffix=".tar.gz", prefix="koopa-push-")
    os.close(fd)
    try:
        run("tar", "-Pcz", "-f", tar_file, prefix)
        tar_url = f"{s3_bucket}/{os_str}/{arch}/{name}/{tarball_name}"
        run(
            "aws",
            "s3",
            "cp",
            "--only-show-errors",
            "--profile",
            "acidgenomics",
            tar_file,
            tar_url,
            capture=True,
        )
        if vendor_config() is not None:
            vendor_push_binary(tar_file, os_str, arch, name, tarball_name)
        message = f"Pushed '{name}' {version} to '{tar_url}'."
        if not quiet:
            alert_success(message)
        return message
    finally:
        if os.path.isfile(tar_file):
            os.unlink(tar_file)


def push_missing_app_builds() -> None:
    """Push any installed app builds that are missing from S3.

    Iterates all symlinks in opt/, checks whether the corresponding binary
    tarball exists in the private artifacts S3 bucket via a lightweight
    head-object call, and pushes any that are absent.

    Intended as a post-update sweep to catch apps (e.g. conda, aws-cli) that
    were installed before the aws CLI was available in PATH.
    """
    from koopa.alert import alert, alert_note, alert_success
    from koopa.aws import koopa_s3_bucket, s3_object_exists
    from koopa.text import plural

    arch = arch2()
    os_str = os_slug()
    s3_bucket_bare = koopa_s3_bucket("artifacts")
    opt = opt_prefix()
    aws = shutil.which("aws")
    if aws is None:
        return

    try:
        entries = sorted(os.listdir(opt))
    except OSError:
        return

    missing: list[str] = []
    for entry in entries:
        link = os.path.join(opt, entry)
        if not os.path.islink(link):
            continue
        # Read the linked target directly rather than sorting sibling version
        # dirs under app_dir/<entry>/ -- see _active_app_version.
        prefix = os.path.realpath(link)
        if not os.path.isdir(prefix):
            continue
        version = os.path.basename(prefix)
        # Skip binaries installed from S3 (not built locally).
        if os.path.isfile(os.path.join(prefix, ".koopa-binary")):
            continue
        tarball_name = _binary_tarball_basename(entry, version)
        key = f"binaries/{os_str}/{arch}/{entry}/{tarball_name}"
        if not s3_object_exists(s3_bucket_bare, key):
            missing.append(entry)

    if not missing:
        alert_success("All installed app builds are present on S3.")
        return

    n = len(missing)
    label = "app" if n == 1 else "apps"
    alert(f"Pushing {n} missing {label} to S3: {', '.join(missing)}")
    failed: list[str] = []
    for name in missing:
        try:
            push_app_build(name)
        except Exception as exc:
            alert_note(f"Failed to push '{name}': {exc}")
            failed.append(name)

    if failed:
        import sys as _sys

        n_failed = len(failed)
        print(
            f"Warning: {n_failed} {plural(n_failed, 'app')} failed to push: {', '.join(failed)}",
            file=_sys.stderr,
        )
    else:
        alert_success(f"Pushed {n} missing {label} to S3.")


def _run_python_installer(config: InstallConfig, *, fallback_note: bool = False) -> bool:
    """Resolve and run the Python installer for *config*; False if none exists.

    Resolution order matches app.json: the app name first, then its 'installer'
    key ('python3.12' -> 'python'). The binary-miss fallback used to check only
    the app name, so a missing tarball for any app with an 'installer' key --
    python3.10 through python3.14, openssl3, openssl4 -- raised the raw AWS 404
    instead of building from source.

    Parameters
    ----------
    config : InstallConfig
        Installation configuration.
    fallback_note : bool, optional
        If True, print a note that the install is falling back from a failed
        binary package to a source build.

    Returns
    -------
    bool
        True if a Python installer was found and run.
    """
    from koopa.installers import get_python_installer, has_python_installer

    if has_python_installer(config.name, config.platform, config.mode):
        installer_key = config.name
    else:
        installer_key = _app_json_installer(config.name)
        if not installer_key or not has_python_installer(
            installer_key, config.platform, config.mode
        ):
            return False
    if fallback_note:
        from koopa.alert import alert_info

        alert_info(
            f"Binary package not available for '{config.name}', falling back to source build."
        )
    installer_fn = get_python_installer(installer_key, config.platform, config.mode)
    from koopa.installers._context import set_app_name, set_app_version

    set_app_name(config.name)
    set_app_version(config.version)
    installer_fn(
        name=config.name,
        version=config.version,
        prefix=config.prefix,
        passthrough_args=config.passthrough_args,
    )
    return True


# -- Main install function ----------------------------------------------------


def install_app(  # noqa: C901, PLR0912, PLR0915
    config: InstallConfig,
) -> None:
    """Install application in a versioned directory structure.

    This is the main entry point. It resolves version, handles dependencies,
    manages prefix creation, delegates to the binary or subshell installer,
    and performs post-install linking.

    Parameters
    ----------
    config : InstallConfig
        Installation configuration.
    """
    if not config.name:
        msg = "--name is required."
        raise ValueError(msg)
    config.name = resolve_alias(config.name)
    if config.verbose:
        os.environ["KOOPA_VERBOSE"] = "1"
    # Resolve mode-specific defaults.
    if config.mode != "shared":
        config.deps = False
    if config.mode == "system":
        if is_macos():
            config.platform = "macos"
        elif is_linux():
            config.platform = os_slug()
    if not config.version_key:
        config.version_key = config.name
    # Resolve version from app.json if not provided.
    current_version = ""
    with contextlib.suppress(FileNotFoundError, KeyError, json.JSONDecodeError):
        current_version = _app_json_version(config.version_key)
    if not config.version:
        config.version = current_version
    app_dir = app_prefix()
    # -- Mode-specific configuration ------------------------------------------
    if config.mode == "shared":
        if not is_owner():
            msg = "Only the koopa owner can install shared apps."
            raise PermissionError(msg)
        if not config.prefix:
            config.auto_prefix = True
            v2 = config.version
            # Shorten git commit to 7 characters.
            if len(v2) == 40:
                v2 = v2[:7]
            config.prefix = os.path.join(app_dir, config.name, v2)
        if config.version != current_version:
            config.link_in_bin = False
            config.link_in_man1 = False
            config.link_in_opt = False
        else:
            if config.link_in_bin is None:
                config.link_in_bin = True
            if config.link_in_man1 is None:
                config.link_in_man1 = True
            if config.link_in_opt is None:
                config.link_in_opt = True
    elif config.mode == "system":
        if not is_owner():
            msg = "Only the koopa owner can install system apps."
            raise PermissionError(msg)
        if not is_admin():
            msg = "Admin/root access is required for system installs."
            raise PermissionError(msg)
        config.isolate = False
        config.link_in_bin = False
        config.link_in_man1 = False
        config.link_in_opt = False
        config.prefix_check = False
        config.push = False
        if is_linux():
            config.update_ldconfig = True
    elif config.mode == "user":
        config.link_in_bin = False
        config.link_in_man1 = False
        config.link_in_opt = False
        config.push = False
    # -- Private access check -------------------------------------------------
    if (config.binary or config.private or config.push) and not _has_private_access():
        msg = "Private AWS access is required."
        raise PermissionError(msg)
    # -- Handle existing prefix -----------------------------------------------
    if config.prefix and config.prefix_check and os.path.isdir(config.prefix):
        install_marker = os.path.join(config.prefix, ".install")
        if not os.path.isdir(install_marker):
            config.reinstall = True
        elif not os.path.isfile(os.path.join(install_marker, "info.json")):
            config.reinstall = True
            config.reinstall_reason = config.reinstall_reason or "empty .install directory"
        if config.reinstall:
            shutil.rmtree(config.prefix, ignore_errors=True)
        if os.path.isdir(config.prefix):
            return
    # -- Install dependencies -------------------------------------------------
    _announced = False
    if config.deps:
        build_deps = _app_build_dependencies(config.name)
        deps = _app_dependencies(config.name)
        soft_deps = _app_soft_dependencies(config.name)
        all_deps = list(dict.fromkeys(build_deps + deps + soft_deps))
        if all_deps:
            if config.verbose:
                from koopa.alert import alert_note, styled_name, styled_reason, styled_version

                version_suffix = f" {styled_version(config.version)}" if config.version else ""
                if config.reinstall_reason:
                    reason_suffix = f" {styled_reason(config.reinstall_reason)}"
                else:
                    reason_suffix = ""
                verb = "reinstalling" if config.reinstall else "installing"
                dep_word = "dependency" if len(all_deps) == 1 else "dependencies"
                deps_display = []
                for d in all_deps:
                    resolved = resolve_alias(d)
                    if resolved != d:
                        deps_display.append(f"{styled_name(resolved)} [{d}]")
                    else:
                        deps_display.append(styled_name(d))
                alert_note(
                    f"{styled_name(config.name)}{version_suffix}{reason_suffix}:"
                    f" {verb} with {dep_word}:"
                    f" {', '.join(deps_display)}"
                )
                _announced = True
            for dep in all_deps:
                resolved_dep = resolve_alias(dep)
                dep_opt = os.path.join(opt_prefix(), resolved_dep)
                if os.path.exists(dep_opt):
                    continue
                dep_config = InstallConfig(
                    name=dep,
                    noninteractive=config.noninteractive,
                    passthrough_args=_build_passthrough_args(dep),
                    push=config.push,
                )
                if config.verbose:
                    dep_config.verbose = True
                install_app(dep_config)
    # -- Start install --------------------------------------------------------
    if (
        not config.quiet
        and not _announced
        and config.reinstall
        and config.reinstall_reason
        and config.verbose
    ):
        from koopa.alert import alert_note, styled_name, styled_reason, styled_version

        version_suffix = f" {styled_version(config.version)}" if config.version else ""
        alert_note(
            f"Reinstalling {styled_name(config.name)}{version_suffix}"
            f" {styled_reason(config.reinstall_reason)}."
        )
    # Create prefix directory.
    if config.prefix and not os.path.isdir(config.prefix):
        os.makedirs(config.prefix, exist_ok=True)
    # -- Dispatch to installer ------------------------------------------------
    from koopa.progress import BuildProgress

    orig_cwd = os.getcwd()
    tmp_dir = tempfile.mkdtemp(prefix="koopa-install-")
    os.chdir(tmp_dir)
    _build_env_keys = (
        "PATH",
        "CPPFLAGS",
        "LDFLAGS",
        "LDLIBS",
        "LIBRARY_PATH",
        "PKG_CONFIG_PATH",
        "CMAKE_PREFIX_PATH",
    )
    saved_env = {k: os.environ.get(k) for k in _build_env_keys}
    if _is_lmod_active():
        for var in (
            "CC",
            "CXX",
            "FC",
            "F77",
            "LD_LIBRARY_PATH",
            "LIBRARY_PATH",
            "CPATH",
            "C_INCLUDE_PATH",
            "CPLUS_INCLUDE_PATH",
            "INCLUDE",
            "PKG_CONFIG_PATH",
        ):
            val = os.environ.get(var, "")
            if val:
                os.environ[var] = val
    try:
        with BuildProgress(
            config.name,
            version=config.version,
            noninteractive=config.noninteractive,
            quiet=config.quiet,
            verbose=config.verbose,
        ) as progress:
            if config.binary:
                if config.mode != "shared" or not config.prefix:
                    msg = "Binary install requires shared mode and a prefix."
                    raise RuntimeError(msg)
                try:
                    install_app_from_binary_package(config.prefix)
                except FileNotFoundError, RuntimeError, subprocess.CalledProcessError:
                    if not _run_python_installer(config, fallback_note=True):
                        raise
            elif not _run_python_installer(config):
                msg = f"No Python installer for '{config.name}' ({config.platform}/{config.mode})."
                raise FileNotFoundError(msg)
    except Exception, KeyboardInterrupt:
        if config.prefix and os.path.isdir(config.prefix):
            shutil.rmtree(config.prefix, ignore_errors=True)
            parent = os.path.dirname(config.prefix)
            if os.path.isdir(parent) and not os.listdir(parent):
                os.rmdir(parent)
        raise
    finally:
        os.chdir(orig_cwd)
        shutil.rmtree(tmp_dir, ignore_errors=True)
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    # -- Post-install: linking ------------------------------------------------
    try:
        if config.mode == "shared":
            if config.link_in_opt:
                link_in_opt(name=config.name, source=config.prefix)
            if config.link_in_bin:
                bins = app_json_bin(config.name)
                for b in bins:
                    source = os.path.join(config.prefix, "bin", b)
                    link_in_bin(name=b, source=source)
            if config.link_in_man1:
                man1_names = app_json_man1(config.name)
                for m in man1_names:
                    mf1 = os.path.join(
                        config.prefix,
                        "share",
                        "man",
                        "man1",
                        m,
                    )
                    mf2 = os.path.join(config.prefix, "man", "man1", m)
                    if os.path.isfile(mf1):
                        link_in_man1(name=m, source=mf1)
                    elif os.path.isfile(mf2):
                        link_in_man1(name=m, source=mf2)
            import fcntl

            _clock_path = _completions_lock_path()
            os.makedirs(os.path.dirname(_clock_path), exist_ok=True)
            with open(_clock_path, "w") as _clock_fh:
                fcntl.flock(_clock_fh, fcntl.LOCK_EX)
                link_in_bash_completions(config.prefix)
                link_in_fish_completions(config.prefix)
                link_in_zsh_completions(config.prefix)
                link_in_powershell_completions(config.prefix)
        elif config.mode == "system" and config.update_ldconfig:
            run("ldconfig", sudo=True, check=False)
    except Exception, KeyboardInterrupt:
        opt_link = os.path.join(opt_prefix(), config.name)
        if os.path.islink(opt_link):
            os.unlink(opt_link)
        if config.prefix and os.path.isdir(config.prefix):
            shutil.rmtree(config.prefix, ignore_errors=True)
            parent = os.path.dirname(config.prefix)
            if os.path.isdir(parent) and not os.listdir(parent):
                os.rmdir(parent)
        raise
    # -- Post-install: success marker ------------------------------------------
    # Written after linking so a failed link = failed install = retried.
    if config.prefix:
        install_dir = os.path.join(config.prefix, ".install")
        os.makedirs(install_dir, exist_ok=True)
        revision = _app_json_revision(config.name)
        if revision > 0:
            with open(os.path.join(install_dir, "revision"), "w") as f:
                f.write(str(revision))
        from koopa.install_info import write_install_info

        write_install_info(
            output_file=os.path.join(install_dir, "info.json"),
            name=config.name,
            version=config.version,
        )
        # Push after .install/revision and .install/info.json are written, so
        # the pushed tarball carries build provenance instead of a bare prefix.
        if config.mode == "shared" and config.push:
            push_message = push_app_build(config.name, quiet=config.noninteractive)
            if config.noninteractive:
                from koopa.progress import set_last_push_message

                set_last_push_message(push_message)
        if progress.saved_log_path:
            # The per-app log path is shared, so a concurrent install of the
            # same app may already have moved it. The install itself succeeded.
            with contextlib.suppress(FileNotFoundError):
                shutil.move(progress.saved_log_path, os.path.join(install_dir, "build.log"))
    if not config.quiet and config.verbose:
        from koopa.alert import alert_install_success

        name_with_version = f"{config.name} {config.version}" if config.version else config.name
        alert_install_success(name_with_version, "", progress.elapsed_formatted)


# -- Isolated subshell runner -------------------------------------------------


# -- GNU app installer --------------------------------------------------------


def install_gnu_app(
    *,
    name: str = "",
    version: str = "",
    prefix: str = "",
    compress_ext: str = "gz",
    mirror: str = "https://mirrors.kernel.org/gnu",
    package_name: str = "",
    parent_name: str = "",
    non_gnu_mirror: bool = False,
    extra_urls: list[str] | None = None,
    conf_args: list[str] | None = None,
    jobs: int | None = None,
) -> None:
    """Build and install a GNU package from source.

    Positional arguments are passed to configure script.
    Converted from install-gnu-app.sh.

    Parameters
    ----------
    name : str, optional
        Application name. Defaults to ``KOOPA_INSTALL_NAME``.
    version : str, optional
        Application version. Defaults to ``KOOPA_INSTALL_VERSION``.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    compress_ext : str, optional
        Tarball compression extension (e.g. ``"gz"`` or ``"xz"``).
    mirror : str, optional
        Base GNU mirror URL to download the tarball from.
    package_name : str, optional
        Tarball package name, if different from *name*.
    parent_name : str, optional
        GNU project directory name, if different from *name*.
    non_gnu_mirror : bool, optional
        If True, download from the Savannah non-GNU mirror instead.
    extra_urls : list[str] | None, optional
        Additional fallback URLs to try if the mirror download fails.
    conf_args : list[str] | None, optional
        Extra arguments passed to the ``configure`` script.
    jobs : int | None, optional
        Number of parallel make jobs. Defaults to the CPU count.
    """
    if not name:
        name = os.environ.get("KOOPA_INSTALL_NAME", "")
    if not version:
        version = os.environ.get("KOOPA_INSTALL_VERSION", "")
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    if not package_name:
        package_name = name
    if not parent_name:
        parent_name = name
    if jobs is None:
        jobs = cpu_count()
    if non_gnu_mirror:
        mirror = "https://download.savannah.nongnu.org/releases"
    all_conf_args = list(conf_args or [])
    all_conf_args.append(f"--prefix={prefix}")
    os.environ["FORCE_UNSAFE_CONFIGURE"] = "1"
    from koopa.download import download_with_mirror

    filename = f"{package_name}-{version}.tar.{compress_ext}"
    url = f"{mirror}/{parent_name}/{filename}"
    tarball = download_with_mirror(url, name, filename, extra_urls=extra_urls)
    os.makedirs("src", exist_ok=True)
    run("tar", "-xf", tarball, "-C", "src", "--strip-components=1")
    os.chdir("src")
    if not os.path.isfile("configure") and os.path.isfile("configure.ac"):
        run("autoreconf", "-fi")
    run("./configure", *all_conf_args)
    run("make", f"-j{jobs}")
    run("make", "install")


# -- Go package installer -----------------------------------------------------


def build_go_package(
    *,
    url: str,
    prefix: str = "",
    name: str = "",
    version: str = "",
    bin_name: str = "",
    build_cmd: str = "",
    ldflags: str = "",
    mod: str = "",
    tags: str = "",
) -> None:
    """Build a Go package from source using ``go build``.

    Parameters
    ----------
    url : str
        Source tarball URL to download and build.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    name : str, optional
        Application name. Defaults to ``KOOPA_INSTALL_NAME``.
    version : str, optional
        Application version. Not read directly by this function.
    bin_name : str, optional
        Output binary name, if different from *name*.
    build_cmd : str, optional
        Package or command path to build (passed to ``go build``).
    ldflags : str, optional
        Linker flags passed via ``go build -ldflags``.
    mod : str, optional
        Module mode passed via ``go build -mod``.
    tags : str, optional
        Build tags passed via ``go build -tags``.
    """
    from koopa.build import activate_app, locate

    env = activate_app("go", build_only=True)
    env.apply()
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    if not name:
        name = os.environ.get("KOOPA_INSTALL_NAME", "")
    go = locate("go")
    if not bin_name:
        bin_name = name
    gobin = os.path.join(prefix, "bin")
    gocache = tempfile.mkdtemp(prefix="koopa-gocache-")
    gopath = tempfile.mkdtemp(prefix="koopa-gopath-")
    os.makedirs(gobin, exist_ok=True)
    env = safe_build_env()
    env["GOBIN"] = gobin
    env["GOCACHE"] = gocache
    env["GOPATH"] = gopath
    go_network_env(env)
    build_args: list[str] = []
    if ldflags:
        build_args.extend(["-ldflags", ldflags])
    if mod:
        build_args.extend(["-mod", mod])
    if tags:
        build_args.extend(["-tags", tags])
    build_args.extend(["-o", os.path.join(prefix, "bin", bin_name)])
    if build_cmd:
        build_args.append(build_cmd)
    tarball = download(url)
    extract(tarball, "src")
    os.chdir("src")
    try:
        subprocess.run([go, "build", *build_args], env=env, check=True)
    finally:
        shutil.rmtree(gocache, ignore_errors=True)
        shutil.rmtree(gopath, ignore_errors=True)


def install_go_package(
    *,
    url: str,
    prefix: str = "",
    ldflags: str = "",
    tags: str = "",
) -> None:
    """Install a Go package using ``go install``.

    Converted from install-go-package.sh. Fetches the module through the
    Go module proxy, so it does not depend on GitHub's source archive host.

    Parameters
    ----------
    url : str
        Go module path or URL to install (passed to ``go install``).
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    ldflags : str, optional
        Linker flags passed via ``go install -ldflags``.
    tags : str, optional
        Build tags passed via ``go install -tags``.
    """
    from koopa.build import activate_app, locate

    env = activate_app("go", build_only=True)
    env.apply()
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    go = locate("go")
    gobin = os.path.join(prefix, "bin")
    gocache = tempfile.mkdtemp(prefix="koopa-gocache-")
    gopath = tempfile.mkdtemp(prefix="koopa-gopath-")
    os.makedirs(gobin, exist_ok=True)
    env = safe_build_env()
    env["GOBIN"] = gobin
    env["GOCACHE"] = gocache
    env["GOPATH"] = gopath
    go_network_env(env)
    install_args: list[str] = ["-trimpath"]
    if ldflags:
        install_args.extend(["-ldflags", ldflags])
    if tags:
        install_args.extend(["-tags", tags])
    try:
        subprocess.run([go, "install", *install_args, url], env=env, check=True)
    finally:
        shutil.rmtree(gocache, ignore_errors=True)
        shutil.rmtree(gopath, ignore_errors=True)


# -- Node.js package installer ------------------------------------------------


def install_node_package(
    *,
    name: str = "",
    version: str = "",
    prefix: str = "",
    extra_packages: list[str] | None = None,
    build_env: dict[str, str] | None = None,
) -> None:
    """Install a Node.js package using npm.

    Converted from install-node-package.sh.

    Parameters
    ----------
    name : str, optional
        Package name. Defaults to ``KOOPA_INSTALL_NAME``.
    version : str, optional
        Package version. Defaults to ``KOOPA_INSTALL_VERSION``.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    extra_packages : list[str] | None, optional
        Additional npm package specs to install alongside *name*.
    build_env : dict[str, str] | None, optional
        Extra environment variables merged into the build environment.
    """
    if not name:
        name = os.environ.get("KOOPA_INSTALL_NAME", "")
    if not version:
        version = os.environ.get("KOOPA_INSTALL_VERSION", "")
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    npm = shutil.which("npm")
    if npm is None:
        msg = "npm not found."
        raise FileNotFoundError(msg)
    cache_dir = tempfile.mkdtemp(prefix="koopa-npm-cache-")
    env = safe_build_env()
    env["NPM_CONFIG_PREFIX"] = prefix
    env["NPM_CONFIG_UPDATE_NOTIFIER"] = "false"
    if build_env:
        env.update(build_env)
    install_args = [
        "--build-from-source",
        f"--cache={cache_dir}",
        "--global",
        "--loglevel=silly",
        "--no-audit",
        "--no-fund",
        f"{name}@{version}",
    ]
    if os.getuid() == 0:
        install_args.insert(0, "--unsafe-perm")
    if extra_packages:
        install_args.extend(extra_packages)
    try:
        subprocess.run([npm, "install", *install_args], env=env, check=True)
    finally:
        shutil.rmtree(cache_dir, ignore_errors=True)


# -- Python package installer -------------------------------------------------


PRIVATE_CA_SITECUSTOMIZE = '''"""Koopa compatibility for malformed corporate TLS certificates."""

import functools
import os
import ssl


def _using_private_ca_bundle() -> bool:
    data_home = os.environ.get("XDG_DATA_HOME")
    if not data_home:
        data_home = os.path.expanduser("~/.local/share")
    expected = os.path.realpath(os.path.join(data_home, "ca-certificates", "cacert.pem"))
    configured = os.environ.get("SSL_CERT_FILE")
    return bool(configured) and os.path.realpath(configured) == expected


def _relax_x509_strict(create_default_context):
    @functools.wraps(create_default_context)
    def wrapper(*args, **kwargs):
        context = create_default_context(*args, **kwargs)
        context.verify_flags &= ~_KOOPA_STRICT_FLAG
        return context

    return wrapper


if _using_private_ca_bundle():
    # Captured before the module-level names below are cleared.
    _KOOPA_STRICT_FLAG = getattr(ssl.VerifyFlags, "VERIFY_X509_STRICT", 0)
    # urllib3 (requests) reads these module-level names when building contexts.
    ssl.VERIFY_X509_STRICT = 0
    if hasattr(ssl, "VERIFY_X509_PARTIAL_CHAIN"):
        ssl.VERIFY_X509_PARTIAL_CHAIN = 0
    # ssl.create_default_context() sets the strict flag from the C module, so
    # clearing the name above does not reach it. httpx, aiohttp, and
    # http.client all build contexts through this function.
    if _KOOPA_STRICT_FLAG:
        _koopa_original = ssl.create_default_context
        ssl.create_default_context = _relax_x509_strict(_koopa_original)
        if ssl._create_default_https_context is _koopa_original:
            ssl._create_default_https_context = ssl.create_default_context
'''


def write_private_ca_sitecustomize(site_packages: str) -> None:
    """Write the private CA compatibility ``sitecustomize`` module.

    Python 3.13 and newer enable OpenSSL's strict RFC 5280 checks in default
    client contexts. Some corporate TLS inspection gateways mint otherwise
    trusted leaf certificates without an Authority Key Identifier, which
    strict mode rejects. The generated module relaxes only that structural
    check when koopa's user-managed private CA bundle is active. Certificate
    trust, expiry, and hostname verification remain enabled.

    Parameters
    ----------
    site_packages : str
        Target ``site-packages`` directory.
    """
    os.makedirs(site_packages, exist_ok=True)
    path = os.path.join(site_packages, "sitecustomize.py")
    with open(path, "w") as file:
        file.write(PRIVATE_CA_SITECUSTOMIZE)


def install_python_package(
    *,
    name: str = "",
    version: str = "",
    prefix: str = "",
    pip_name: str = "",
    egg_name: str = "",
    python_version: str = "",
    extra_packages: list[str] | None = None,
    no_binary: bool = False,
    build_env: dict[str, str] | None = None,
) -> None:
    """Install a Python package as a virtual environment application.

    Creates a venv in ``<prefix>/libexec`` and symlinks binaries into
    ``<prefix>/bin``. Converted from install-python-package.sh.

    Parameters
    ----------
    name : str, optional
        Application name. Defaults to ``KOOPA_INSTALL_NAME``.
    version : str, optional
        Package version to install. Defaults to ``KOOPA_INSTALL_VERSION``.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    pip_name : str, optional
        PyPI distribution name, if different from *egg_name*.
    egg_name : str, optional
        Installed package (egg/dist-info) name. Defaults to *pip_name*
        without extras, or to *name* when *pip_name* is not set.
    python_version : str, optional
        Python minor version (e.g. ``"3.12"``) to build the venv with.
    extra_packages : list[str] | None, optional
        Additional pip package specs to install alongside *pip_name*.
    no_binary : bool, optional
        If True, force pip to build from source (``--no-binary :all:``).
    build_env : dict[str, str] | None, optional
        Extra environment variables merged into the pip build environment.
    """
    if not name:
        name = os.environ.get("KOOPA_INSTALL_NAME", "")
    if not version:
        version = os.environ.get("KOOPA_INSTALL_VERSION", "")
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    if not egg_name:
        egg_name = (pip_name or name).split("[", 1)[0].replace("-", "_")
    if not pip_name:
        pip_name = egg_name
    # Resolve python executable from app dependencies when not explicit.
    if not python_version and name:
        deps = _app_dependencies(name)
        for dep in deps:
            if dep == "python" or dep.startswith("python3."):
                resolved = resolve_alias(dep)
                ver = resolved.removeprefix("python")
                if ver:
                    python_version = ver
                break
    python_cmd = f"python{python_version}" if python_version else "python3"
    python: str | None = None
    if python_version:
        opt_python = os.path.join(opt_prefix(), f"python{python_version}", "bin", python_cmd)
        if os.path.isfile(opt_python):
            python = opt_python
    if python is None:
        python = shutil.which(python_cmd)
    if python is None:
        msg = f"{python_cmd} not found."
        raise FileNotFoundError(msg)
    libexec = os.path.join(prefix, "libexec")
    bin_dir = os.path.join(prefix, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    # Create venv.
    subprocess.run([python, "-m", "venv", libexec], check=True)
    # A venv does not inherit the base interpreter's site-packages, so the
    # private CA compatibility module must be written into the venv as well.
    _write_venv_private_ca_sitecustomize(libexec)
    pip_conf = os.path.join(libexec, "pip.conf")
    venv_pip = os.path.join(libexec, "bin", "pip")
    no_binary_args: list[str] = []
    if no_binary:
        no_binary_args = ["--no-binary", ":all:"]
    elif build_env:
        no_binary_args = ["--no-binary", pip_name]
    pip_env: dict[str, str] | None = None
    if build_env:
        pip_env = {**safe_build_env(), **build_env}
    # Phase 1: install the exact, already-vetted app.json pin. A site-level
    # pip.conf (sys.prefix/pip.conf) outranks the user config and, set to an
    # empty value, un-sets any configured dependency cooldown
    # (global.uploaded-prior-to) for this one resolve. A freshly released
    # pin must always install regardless of the cooldown's age.
    with open(pip_conf, "w") as f:
        f.write("[global]\nuploaded-prior-to =\n")
    # `--no-input` on both phases: the progress spinner sends stdout to the
    # build log, so an HTTP 401 credential prompt ("User for <host>:") is
    # invisible and waits on the terminal forever. Fail fast instead.
    subprocess.run(
        [
            venv_pip,
            "install",
            "--no-input",
            "--no-cache-dir",
            "--no-deps",
            *no_binary_args,
            f"{pip_name}=={version}",
        ],
        check=True,
        env=pip_env,
    )
    # Phase 2: resolve dependencies and extra_packages (both unpinned).
    # Removing the site override restores whatever cooldown the user has
    # configured, so transitive dependencies are gated by it. The pin
    # installed in phase 1 already satisfies its own requirement, so pip
    # offers it as a candidate without needing a matching index link.
    os.remove(pip_conf)
    pip_args = [
        venv_pip,
        "install",
        "--no-input",
        "--no-cache-dir",
        *no_binary_args,
        f"{pip_name}=={version}",
    ]
    if extra_packages:
        pip_args.extend(extra_packages)
    subprocess.run(pip_args, check=True, env=pip_env)
    _link_pip_binaries(
        egg_name=egg_name,
        version=version,
        prefix=prefix,
        libexec=libexec,
    )


def _write_venv_private_ca_sitecustomize(libexec: str) -> None:
    """Write the private CA compatibility module into a venv.

    Parameters
    ----------
    libexec : str
        Path to the venv directory.
    """
    venv_python = os.path.join(libexec, "bin", "python3")
    if not os.path.isfile(venv_python):
        return
    result = subprocess.run(
        [venv_python, "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
        capture_output=True,
        text=True,
        check=False,
    )
    site_packages = result.stdout.strip()
    if result.returncode != 0 or not site_packages:
        return
    write_private_ca_sitecustomize(site_packages)


def _find_dist_record(site_packages: str, *, egg_name: str, version: str) -> str | None:
    """Find the RECORD file of an installed distribution.

    Compares ``.dist-info`` directory names after PEP 503 normalization, so
    ``dbt-core``, ``dbt_core``, and ``DBT.Core`` all match the same
    directory. A directory whose version starts with *version* wins over a
    match at any other version.

    Parameters
    ----------
    site_packages : str
        Path to the venv's ``site-packages`` directory.
    egg_name : str
        Installed distribution name, in any PEP 503 equivalent spelling.
    version : str
        Preferred distribution version.

    Returns
    -------
    str | None
        Path to the ``RECORD`` file, or None if no distribution matches.
    """
    from koopa.pypi import _normalize_name

    if not os.path.isdir(site_packages):
        return None
    target = _normalize_name(egg_name)
    fallback: str | None = None
    for entry in sorted(os.listdir(site_packages)):
        stem = entry.removesuffix(".dist-info")
        if stem == entry:
            continue
        dist, _, dist_version = stem.rpartition("-")
        if _normalize_name(dist) != target:
            continue
        record = os.path.join(site_packages, entry, "RECORD")
        if not os.path.isfile(record):
            continue
        if dist_version.startswith(version):
            return record
        if fallback is None:
            fallback = record
    return fallback


def _link_pip_binaries(
    *,
    egg_name: str,
    version: str,
    prefix: str,
    libexec: str,
) -> None:
    """Link binaries from pip venv into prefix/bin using RECORD metadata.

    Parameters
    ----------
    egg_name : str
        Installed package (egg/dist-info) name.
    version : str
        Package version.
    prefix : str
        Installation prefix directory.
    libexec : str
        Path to the venv directory holding the installed package.
    """
    import re

    venv_python = os.path.join(libexec, "bin", "python3")
    result = subprocess.run(
        [venv_python, "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    py_version = result.stdout.strip().split()[-1]
    py_maj_min = ".".join(py_version.split(".")[:2])
    site_packages = os.path.join(libexec, "lib", f"python{py_maj_min}", "site-packages")
    record_file = _find_dist_record(site_packages, egg_name=egg_name, version=version)
    if record_file is None:
        msg = f"No RECORD file found for {egg_name} in {libexec}"
        raise FileNotFoundError(msg)
    bin_pattern = re.compile(r"^\.\./\.\./\.\./bin/([^/,]+),")
    man1_pattern = re.compile(r"^\.\./\.\./\.\./share/man/man1/([^/,]+),")
    bin_names: list[str] = []
    man1_names: list[str] = []
    with open(record_file) as fh:
        for line in fh:
            m = bin_pattern.match(line)
            if m:
                bin_names.append(m.group(1))
                continue
            m = man1_pattern.match(line)
            if m:
                man1_names.append(m.group(1))
    if not bin_names:
        msg = f"No binaries found in RECORD: {record_file}"
        raise RuntimeError(msg)
    libexec_bin = os.path.join(libexec, "bin")
    bin_dir = os.path.join(prefix, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    for bin_name in bin_names:
        src = os.path.join(libexec_bin, bin_name)
        if not os.path.isfile(src):
            continue
        dst = os.path.join(bin_dir, bin_name)
        if os.path.islink(dst):
            os.unlink(dst)
        os.symlink(src, dst)
    if man1_names:
        man1_src_dir = os.path.join(libexec, "share", "man", "man1")
        man1_dst_dir = os.path.join(prefix, "share", "man", "man1")
        for man1_name in man1_names:
            src = os.path.join(man1_src_dir, man1_name)
            if not os.path.isfile(src):
                continue
            os.makedirs(man1_dst_dir, exist_ok=True)
            dst = os.path.join(man1_dst_dir, man1_name)
            if os.path.islink(dst):
                os.unlink(dst)
            os.symlink(src, dst)


# -- Rust package installer ---------------------------------------------------


def install_rust_package(
    *,
    name: str = "",
    version: str = "",
    prefix: str = "",
    features: str = "",
    git_url: str = "",
    tag: str = "",
    with_openssl: bool = False,
    rustflags: str = "",
    jobs: int | None = None,
) -> None:
    """Install a Rust package using ``cargo install``.

    Converted from install-rust-package.sh.

    Parameters
    ----------
    name : str, optional
        Crate name to install. Defaults to ``KOOPA_INSTALL_NAME``.
    version : str, optional
        Crate version to install from crates.io. Defaults to ``KOOPA_INSTALL_VERSION``.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    features : str, optional
        Comma-separated cargo features to enable.
    git_url : str, optional
        Git repository URL to install from, instead of crates.io.
    tag : str, optional
        Git tag to check out when installing from *git_url*. Required with *git_url*.
    with_openssl : bool, optional
        If True, point ``OPENSSL_DIR`` at koopa's own openssl build.
    rustflags : str, optional
        Extra flags passed via the ``RUSTFLAGS`` environment variable.
    jobs : int | None, optional
        Number of parallel build jobs. Defaults to the CPU count.
    """
    if not name:
        name = os.environ.get("KOOPA_INSTALL_NAME", "")
    if not version:
        version = os.environ.get("KOOPA_INSTALL_VERSION", "")
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    if jobs is None:
        jobs = cpu_count()
    if git_url and not tag:
        msg = "A tag is required when installing a Rust package from Git."
        raise ValueError(msg)
    cargo = shutil.which("cargo")
    if cargo is None:
        msg = "cargo not found."
        raise FileNotFoundError(msg)
    cargo_home = tempfile.mkdtemp(prefix="koopa-cargo-")
    env = safe_build_env()
    env["CARGO_HOME"] = cargo_home
    env["CARGO_NET_GIT_FETCH_WITH_CLI"] = "true"
    env["RUST_BACKTRACE"] = "full"
    if rustflags:
        env["RUSTFLAGS"] = rustflags
    if with_openssl:
        openssl_dir = os.path.join(app_prefix(), "openssl")
        if os.path.isdir(openssl_dir):
            env["OPENSSL_DIR"] = openssl_dir
    bin_dir = os.path.join(prefix, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    install_args = [
        cargo,
        "install",
        "--jobs",
        str(jobs),
        "--locked",
        "--root",
        prefix,
        "--verbose",
    ]
    if features:
        install_args.extend(["--features", features])
    if git_url:
        install_args.extend(["--git", git_url])
        install_args.extend(["--tag", tag])
    else:
        install_args.extend(["--version", version])
    install_args.append(name)
    try:
        subprocess.run(install_args, env=env, check=True)
    finally:
        shutil.rmtree(cargo_home, ignore_errors=True)


# -- Ruby package installer ---------------------------------------------------


def install_ruby_package(
    *,
    name: str = "",
    version: str = "",
    prefix: str = "",
    jobs: int | None = None,
) -> None:
    """Install a Ruby package using Bundler.

    Creates a Gemfile in ``<prefix>/libexec`` and runs ``bundle install``
    + ``bundle binstubs``. Converted from install-ruby-package.sh.

    Parameters
    ----------
    name : str, optional
        Gem name to install. Defaults to ``KOOPA_INSTALL_NAME``.
    version : str, optional
        Gem version to install. Defaults to ``KOOPA_INSTALL_VERSION``.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    jobs : int | None, optional
        Number of parallel bundler jobs. Defaults to the CPU count.
    """
    if not name:
        name = os.environ.get("KOOPA_INSTALL_NAME", "")
    if not version:
        version = os.environ.get("KOOPA_INSTALL_VERSION", "")
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    if jobs is None:
        jobs = cpu_count()
    ruby_opt = os.path.join(opt_prefix(), "ruby")
    ruby_bin = os.path.join(os.path.realpath(ruby_opt), "bin") if os.path.isdir(ruby_opt) else None

    def _find(cmd: str) -> str | None:
        if ruby_bin:
            candidate = os.path.join(ruby_bin, cmd)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
        return shutil.which(cmd)

    bundle = _find("bundle")
    ruby = _find("ruby")
    if bundle is None or ruby is None:
        msg = "bundle and ruby are required."
        raise FileNotFoundError(msg)
    libexec = os.path.join(prefix, "libexec")
    os.makedirs(libexec, exist_ok=True)
    gemfile = os.path.join(libexec, "Gemfile")
    gemfile_content = f'source "https://rubygems.org"\ngem "{name}", "{version}"\n'
    Path(gemfile).write_text(gemfile_content)
    bin_dir = os.path.join(prefix, "bin")
    subprocess.run(
        [bundle, "config", "set", "--local", "bin", bin_dir],
        cwd=libexec,
        check=True,
    )
    subprocess.run(
        [bundle, "config", "set", "--local", "path", "bundle"],
        cwd=libexec,
        check=True,
    )
    subprocess.run(
        [
            bundle,
            "install",
            f"--gemfile={gemfile}",
            f"--jobs={jobs}",
            "--no-cache",
            "--retry=3",
            "--standalone",
        ],
        cwd=libexec,
        check=True,
    )
    subprocess.run(
        [
            bundle,
            "binstubs",
            name,
            f"--shebang={ruby}",
            "--standalone",
        ],
        cwd=libexec,
        check=True,
    )


# -- Perl package installer ---------------------------------------------------


def install_perl_package(
    *,
    cpan_path: str,
    version: str = "",
    prefix: str = "",
    version_prefix: str = "",
    dependencies: list[str] | None = None,
    jobs: int | None = None,
) -> None:
    """Install a Perl package using CPAN.

    Converted from install-perl-package.sh.

    Parameters
    ----------
    cpan_path : str
        CPAN distribution path (author/module), without the version suffix.
    version : str, optional
        Package version to install. Defaults to ``KOOPA_INSTALL_VERSION``.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    version_prefix : str, optional
        Prefix inserted before *version* in the tarball filename (e.g. ``"v"``).
    dependencies : list[str] | None, optional
        Additional CPAN distributions to install before *cpan_path*.
    jobs : int | None, optional
        Number of parallel make jobs. Defaults to the CPU count.
    """
    if not version:
        version = os.environ.get("KOOPA_INSTALL_VERSION", "")
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    if jobs is None:
        jobs = cpu_count()
    cpan = shutil.which("cpan")
    perl = shutil.which("perl")
    make = shutil.which("make") or "/usr/bin/make"
    curl = shutil.which("curl") or ""
    if cpan is None or perl is None:
        msg = "cpan and perl are required."
        raise FileNotFoundError(msg)
    tmp_cpan = tempfile.mkdtemp(prefix="koopa-cpan-")
    cpan_config_dir = os.path.join(tmp_cpan, "CPAN")
    os.makedirs(cpan_config_dir, exist_ok=True)
    cpan_config = os.path.join(cpan_config_dir, "MyConfig.pm")
    config_content = f"""$CPAN::Config = {{
  'build_dir' => q[{tmp_cpan}/build],
  'cpan_home' => q[{tmp_cpan}],
  'keep_source_where' => q[{tmp_cpan}/sources],
  'make' => q[{make}],
  'make_arg' => q[-j{jobs}],
  'make_install_arg' => q[-j{jobs}],
  'makepl_arg' => q[INSTALL_BASE={prefix}],
  'mbuildpl_arg' => q[--install_base {prefix}],
  'curl' => q[{curl}],
  'prerequisites_policy' => q[follow],
  'urllist' => [q[http://www.cpan.org/]],
  'use_prompt_default' => q[1],
  'halt_on_failure' => q[1],
}};
1;
__END__
"""
    Path(cpan_config).write_text(config_content)
    # Get perl version for lib path.
    result = subprocess.run(
        [perl, "-e", "print $^V"],
        capture_output=True,
        text=True,
        check=True,
    )
    perl_ver = result.stdout.lstrip("v")
    perl_major = perl_ver.split(".")[0]
    lib_prefix = os.path.join(prefix, "lib", f"perl{perl_major}")
    env = safe_build_env()
    env["PERL5LIB"] = lib_prefix
    try:
        if dependencies:
            subprocess.run(
                [cpan, "-j", cpan_config, *dependencies],
                env=env,
                check=True,
            )
        subprocess.run(
            [cpan, "-j", cpan_config, f"{cpan_path}-{version_prefix}{version}.tar.gz"],
            env=env,
            check=True,
        )
    finally:
        shutil.rmtree(tmp_cpan, ignore_errors=True)


# -- Install lock -------------------------------------------------------------


def _install_lock_path() -> str:
    cache_dir = os.path.join(xdg_cache_home(), "koopa")
    return os.path.join(cache_dir, "install.lock")


def _completions_lock_path() -> str:
    """Lock file to serialise completion-dir symlink operations across processes.

    Returns
    -------
    str
        Path to the completions lock file.
    """
    cache_dir = os.path.join(xdg_cache_home(), "koopa")
    return os.path.join(cache_dir, "completions.lock")


def _acquire_install_lock() -> bool:
    """Acquire the install lock. Returns True if newly acquired, False if already held.

    Returns
    -------
    bool
        True if newly acquired, False if already held by this process.
    """
    path = _install_lock_path()
    if os.path.isfile(path):
        try:
            pid = int(Path(path).read_text().strip())
            if pid == os.getpid():
                return False
            os.kill(pid, 0)
            msg = (
                f"Another install process is running (PID {pid}). "
                "Wait for it to finish or remove "
                f"'{path}' if the process is stale."
            )
            raise RuntimeError(msg)
        except ValueError, ProcessLookupError:
            pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Path(path).write_text(str(os.getpid()))
    return True


def _release_install_lock() -> None:
    path = _install_lock_path()
    try:
        pid = int(Path(path).read_text().strip())
        if pid == os.getpid():
            os.unlink(path)
    except FileNotFoundError:
        return


# -- Conda package installer --------------------------------------------------

_cached_conda_channels: list[str] | None = None


def _get_conda_channels() -> list[str]:
    global _cached_conda_channels  # noqa: PLW0603
    if _cached_conda_channels is not None:
        return _cached_conda_channels
    from koopa.build import locate

    conda = locate("conda")
    result = subprocess.run(
        [conda, "config", "--show", "channels"],
        capture_output=True,
        text=True,
        check=False,
    )
    channels: list[str] = []
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            stripped = line.strip().lstrip("- ")
            if stripped and not stripped.startswith("channels"):
                channels.append(stripped)
    _cached_conda_channels = channels
    return channels


def _resolve_conda_channel_url(channel_name: str) -> str:
    """Resolve conda channel name to configured URL.

    Queries configured channels and matches against the channel name
    (e.g., 'bioconda' or 'conda-forge'). Returns the full URL if a
    custom mirror is configured, otherwise returns the bare channel name.

    Parameters
    ----------
    channel_name : str
        Conda channel name to resolve (e.g. ``"bioconda"``).

    Returns
    -------
    str
        Configured channel URL, or the bare channel name if unconfigured.
    """
    channels = _get_conda_channels()
    for ch in channels:
        if channel_name in ch:
            return ch
    return channel_name


def _app_json_conda_channel(name: str) -> str:
    """Get conda channel for app from app.json (default 'conda-forge').

    Parameters
    ----------
    name : str
        Application name, used as a fallback when no app name is currently set.

    Returns
    -------
    str
        Conda channel name.
    """
    from koopa.installers._context import get_app_name

    app_name = get_app_name() or name
    data = import_app_json()
    entry = data.get(app_name, {})
    if isinstance(entry, dict):
        return entry.get("conda_channel", "conda-forge")
    return "conda-forge"


def install_conda_package(
    *,
    name: str = "",
    version: str = "",
    prefix: str = "",
    yaml_file: str = "",
    post_extract_fn: Callable[[str], None] | None = None,
    app_name: str = "",
) -> None:
    """Install a conda environment as an application.

    Creates a conda env in ``<prefix>/libexec`` and links binaries into
    ``<prefix>/bin``. Uses a single channel resolved from conda config.

    ``post_extract_fn``, when given, runs with the ``libexec`` path after the
    conda env is created and before binaries are linked. It exists for a
    per-app installer (e.g. ``installers/neovim.py``) to patch a known-broken
    package build; the shared conda-package path does not use it.

    Parameters
    ----------
    name : str, optional
        Application name. Defaults to ``KOOPA_INSTALL_NAME``.
    version : str, optional
        Package version to install. Defaults to ``KOOPA_INSTALL_VERSION``.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    yaml_file : str, optional
        Path to a conda environment YAML file, instead of a name/version spec.
    post_extract_fn : Callable[[str], None] | None, optional
        Callback invoked with the ``libexec`` path after environment creation
        and before binaries are linked.
    app_name : str, optional
        Name of the koopa app to look up in app.json, when it differs from
        the conda package name given as ``name`` (e.g. an ``installer_args``
        name remap). Defaults to ``name``.
    """
    if not name:
        name = os.environ.get("KOOPA_INSTALL_NAME", "")
    if not version:
        version = os.environ.get("KOOPA_INSTALL_VERSION", "")
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    from koopa.build import locate

    conda = locate("conda")
    libexec = os.path.join(prefix, "libexec")
    os.makedirs(libexec, exist_ok=True)
    pkg_spec = f"--file={yaml_file}" if yaml_file else f"{name}=={version}"
    channel_name = _app_json_conda_channel(name)
    channel_url = _resolve_conda_channel_url(channel_name)
    create_args = [
        conda,
        "create",
        "--yes",
        "--override-channels",
        f"--prefix={libexec}",
        f"--channel={channel_url}",
        pkg_spec,
    ]
    if channel_name == "bioconda":
        forge_url = _resolve_conda_channel_url("conda-forge")
        create_args.insert(-1, f"--channel={forge_url}")
    tmp_pkg_cache = tempfile.mkdtemp()
    env = safe_build_env()
    env["CONDA_PKGS_DIRS"] = tmp_pkg_cache
    try:
        subprocess.run(create_args, check=True, env=env, timeout=3600)
    except subprocess.CalledProcessError:
        if channel_url.startswith("http"):
            shutil.rmtree(libexec, ignore_errors=True)
            os.makedirs(libexec, exist_ok=True)
            classic_args = create_args.copy()
            classic_args.insert(2, "--solver=classic")
            subprocess.run(classic_args, check=True, env=env, timeout=3600)
        else:
            raise
    except subprocess.TimeoutExpired:
        msg = (
            f"Conda solver timed out after 60 minutes installing '{name}'. "
            "The package dependency resolution may be too complex or the "
            "channel may be unreachable."
        )
        raise RuntimeError(msg) from None
    finally:
        shutil.rmtree(tmp_pkg_cache, ignore_errors=True)
    if post_extract_fn is not None:
        post_extract_fn(libexec)
    _link_conda_binaries(
        name=name, version=version, prefix=prefix, libexec=libexec, app_name=app_name
    )


def _link_conda_binaries(
    *,
    name: str,
    version: str,
    prefix: str,
    libexec: str,
    app_name: str = "",
) -> None:
    """Link binaries from conda env into prefix/bin using conda metadata.

    The ``ldd`` linkage check below only runs against binaries app.json
    declares under ``bin`` for this app. A conda package can ship an
    auxiliary binary in its own ``bin/`` (e.g. emacs's Linux build bundles a
    ``libgccjit`` compiler driver for native compilation) that koopa never
    links into ``<prefix>/bin`` and that may legitimately resolve its shared
    libraries only via its own RUNPATH. Checking it anyway would fail the
    whole install over a binary koopa never exposes.

    A declared binary missing from the primary package's metadata is also
    linked when another installed package owns it. conda-forge splits some
    packages (e.g. ``postgresql`` ships ``pg_dump`` and ``psql`` in its
    ``postgresql-client`` dependency since 19.0 build 3). Undeclared
    dependency binaries are never linked.

    Parameters
    ----------
    name : str
        Application name.
    version : str
        Package version.
    prefix : str
        Installation prefix directory.
    libexec : str
        Path to the conda environment directory holding the installed package.
    app_name : str, optional
        Name of the koopa app to look up in app.json, when it differs from
        the conda package name given as ``name``. Defaults to ``name``.
    """
    import glob as glob_mod

    from koopa.app import app_json_bin
    from koopa.io import extract_conda_bin_names

    conda_meta = os.path.join(libexec, "conda-meta")
    json_pattern = f"{name}-{version}-*.json"
    if name == "snakemake":
        json_pattern = "snakemake-minimal-*.json"
    matches = glob_mod.glob(os.path.join(conda_meta, json_pattern))
    if not matches:
        matches = glob_mod.glob(os.path.join(conda_meta, f"{name}-*.json"))
    if not matches:
        msg = f"No conda metadata found for {name} in {conda_meta}"
        raise FileNotFoundError(msg)
    json_file = matches[0]
    bin_names = extract_conda_bin_names(json_file)
    if not bin_names:
        msg = f"No binaries found in conda metadata: {json_file}"
        raise RuntimeError(msg)
    declared = app_json_bin(app_name or name)
    if declared:
        bin_names.extend(
            _declared_bins_from_other_conda_packages(
                declared=declared,
                primary_bins=bin_names,
                conda_meta=conda_meta,
                primary_json=json_file,
            )
        )
    checked = set(declared) if declared else set(bin_names)
    libexec_bin = os.path.join(libexec, "bin")
    bin_dir = os.path.join(prefix, "bin")
    man1_src_dir = os.path.join(libexec, "share", "man", "man1")
    man1_dst_dir = os.path.join(prefix, "share", "man", "man1")
    os.makedirs(bin_dir, exist_ok=True)
    broken: dict[str, list[str]] = {}
    for bin_name in bin_names:
        src = os.path.join(libexec_bin, bin_name)
        if not os.path.isfile(src):
            msg = f"Binary does not exist: {src!r}"
            raise FileNotFoundError(msg)
        dst = os.path.join(bin_dir, bin_name)
        if os.path.islink(dst):
            os.unlink(dst)
        os.symlink(src, dst)
        man1_src = os.path.join(man1_src_dir, f"{bin_name}.1")
        if os.path.isfile(man1_src):
            os.makedirs(man1_dst_dir, exist_ok=True)
            man1_dst = os.path.join(man1_dst_dir, f"{bin_name}.1")
            if os.path.islink(man1_dst):
                os.unlink(man1_dst)
            os.symlink(man1_src, man1_dst)
        if bin_name not in checked:
            continue
        missing = _missing_shared_libs(src)
        if missing:
            broken[bin_name] = missing
    if broken:
        details = "; ".join(f"{k}: {', '.join(v)}" for k, v in broken.items())
        msg = (
            f"Conda package '{name}' installed binaries with unresolved shared "
            f"library dependencies ({details}). The installed package was "
            "likely linked against a different soname than the one the conda "
            "solver resolved. Check for a newer build of the missing "
            "library's package, or pin it to the version the binary expects."
        )
        raise RuntimeError(msg)


def _declared_bins_from_other_conda_packages(
    *,
    declared: list[str],
    primary_bins: list[str],
    conda_meta: str,
    primary_json: str,
) -> list[str]:
    """Return declared binaries that non-primary conda packages provide.

    Parameters
    ----------
    declared : list[str]
        Binary names app.json declares for the app.
    primary_bins : list[str]
        Binary names listed in the primary package's metadata.
    conda_meta : str
        Path to the environment's ``conda-meta`` directory.
    primary_json : str
        Path to the primary package's metadata file, which is skipped.

    Returns
    -------
    list[str]
        Declared binary names owned by other installed packages, in
        app.json order.
    """
    import glob as glob_mod

    from koopa.io import extract_conda_bin_names

    wanted = [b for b in declared if b not in set(primary_bins)]
    if not wanted:
        return []
    owned: set[str] = set()
    for meta in sorted(glob_mod.glob(os.path.join(conda_meta, "*.json"))):
        if os.path.samefile(meta, primary_json):
            continue
        try:
            owned.update(extract_conda_bin_names(meta))
        except ValueError:
            continue
    return [b for b in wanted if b in owned]


def _is_elf(path: str) -> bool:
    """Return True when the file at path starts with the ELF magic bytes.

    Parameters
    ----------
    path : str
        Path to the file to check.

    Returns
    -------
    bool
        True when the file starts with the ELF magic bytes.
    """
    with open(path, "rb") as fh:
        return fh.read(4) == b"\x7fELF"


def _parse_ldd_missing(output: str) -> list[str]:
    """Parse ldd output and return the sorted, de-duplicated missing libraries.

    Parameters
    ----------
    output : str
        Captured stdout from an ``ldd`` invocation.

    Returns
    -------
    list[str]
        Sorted, de-duplicated names of libraries ``ldd`` could not resolve.
    """
    missing = set()
    for line in output.splitlines():
        if "not found" not in line:
            continue
        missing.add(line.split("=>")[0].strip())
    return sorted(missing)


def _missing_shared_libs(binary: str) -> list[str]:
    """Return shared libraries that ldd cannot resolve for an ELF binary.

    Linux-only: otool -L on macOS does not report a missing library the way
    ldd does, so this is a no-op there. Static ELF executables can make ldd
    exit 1 despite having no shared library dependencies. Accept only the
    recognized static-binary diagnostics; propagate other failures.

    Parameters
    ----------
    binary : str
        Path to the binary to check.

    Returns
    -------
    list[str]
        Names of shared libraries ``ldd`` could not resolve.
    """
    if not is_linux():
        return []
    if shutil.which("ldd") is None:
        return []
    if not _is_elf(binary):
        return []
    try:
        result = subprocess.run(
            ["ldd", binary],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
            env={**os.environ, "LC_ALL": "C"},
        )
    except subprocess.CalledProcessError as exc:
        diagnostic = f"{exc.stdout or ''}{exc.stderr or ''}".strip()
        if exc.returncode == 1 and diagnostic in {
            "not a dynamic executable",
            "statically linked",
        }:
            return []
        raise
    return _parse_ldd_missing(result.stdout)


# -- Haskell package installer ------------------------------------------------


def install_haskell_package(
    *,
    name: str = "",
    version: str = "",
    prefix: str = "",
    ghc_version: str = "9.4.7",
    dependencies: list[str] | None = None,
    extra_packages: list[str] | None = None,
    jobs: int | None = None,
) -> None:
    """Install a Haskell package using Cabal and GHCup.

    Converted from install-haskell-package.sh.

    Parameters
    ----------
    name : str, optional
        Package name to install. Defaults to ``KOOPA_INSTALL_NAME``.
    version : str, optional
        Package version to install. Defaults to ``KOOPA_INSTALL_VERSION``.
    prefix : str, optional
        Installation prefix directory. Defaults to ``KOOPA_INSTALL_PREFIX``.
    ghc_version : str, optional
        GHC compiler version to install via GHCup.
    dependencies : list[str] | None, optional
        Other koopa app names whose include/lib dirs are added to the cabal
        config.
    extra_packages : list[str] | None, optional
        Additional cabal package specs to install alongside *name*.
    jobs : int | None, optional
        Number of parallel build jobs. Defaults to the CPU count.
    """
    if not name:
        name = os.environ.get("KOOPA_INSTALL_NAME", "")
    if not version:
        version = os.environ.get("KOOPA_INSTALL_VERSION", "")
    if not prefix:
        prefix = os.environ.get("KOOPA_INSTALL_PREFIX", "")
    if jobs is None:
        jobs = cpu_count()
    cabal = shutil.which("cabal")
    ghcup = shutil.which("ghcup")
    if cabal is None or ghcup is None:
        msg = "cabal and ghcup are required."
        raise FileNotFoundError(msg)
    cabal_dir = tempfile.mkdtemp(prefix="koopa-cabal-")
    ghcup_prefix = tempfile.mkdtemp(prefix="koopa-ghcup-")
    ghc_prefix = tempfile.mkdtemp(prefix=f"koopa-ghc-{ghc_version}-")
    cabal_store = os.path.join(prefix, "libexec", "cabal", "store")
    os.makedirs(cabal_store, exist_ok=True)
    env = safe_build_env()
    env["CABAL_DIR"] = cabal_dir
    env["GHCUP_INSTALL_BASE_PREFIX"] = ghcup_prefix
    try:
        # Install GHC.
        subprocess.run(
            [ghcup, "install", "ghc", ghc_version, "--isolate", ghc_prefix],
            env=env,
            check=True,
        )
        ghc_bin = os.path.join(ghc_prefix, "bin")
        bin_dir = os.path.join(prefix, "bin")
        os.makedirs(bin_dir, exist_ok=True)
        env["PATH"] = f"{ghc_bin}:{bin_dir}:{env.get('PATH', '')}"
        # Update cabal.
        subprocess.run([cabal, "update"], env=env, check=True)
        # Configure cabal store.
        cabal_config = os.path.join(cabal_dir, "config")
        if os.path.isfile(cabal_config):
            with open(cabal_config, "a") as f:
                f.write(f"store-dir: {cabal_store}\n")
                if dependencies:
                    for dep in dependencies:
                        dep_prefix = os.path.join(app_prefix(), dep)
                        if os.path.isdir(dep_prefix):
                            f.write(f"extra-include-dirs: {dep_prefix}/include\n")
                            f.write(f"extra-lib-dirs: {dep_prefix}/lib\n")
        # Install.
        install_args = [
            cabal,
            "install",
            "--install-method=copy",
            f"--installdir={bin_dir}",
            f"--jobs={jobs}",
            "--verbose",
            f"{name}-{version}",
        ]
        if extra_packages:
            install_args.extend(extra_packages)
        subprocess.run(install_args, env=env, check=True)
    finally:
        shutil.rmtree(cabal_dir, ignore_errors=True)
        shutil.rmtree(ghcup_prefix, ignore_errors=True)
        shutil.rmtree(ghc_prefix, ignore_errors=True)


# -- Batch / meta installers --------------------------------------------------


def install_all_apps() -> None:
    """Install all supported shared apps."""
    install_shared_apps(mode="all")


def install_default_apps() -> None:
    """Install the default recommended app stack."""
    from koopa.alert import alert_note

    alert_note(
        "This installs missing default apps. To update existing apps, use 'koopa update'.",
    )
    install_shared_apps(mode="default")


def install_missing_default_apps(*, verbose: bool = False) -> None:
    """Install any default apps that are not yet present.

    Parameters
    ----------
    verbose : bool, optional
        If True, run installs with verbose build output.
    """
    from koopa.alert import alert, alert_success
    from koopa.app import shared_apps

    if not is_owner():
        return
    app_names = shared_apps(mode="default")
    opt = opt_prefix()
    missing = [a for a in app_names if not os.path.exists(os.path.join(opt, a))]
    if not missing:
        return
    apps_with_reasons = [(a, "missing") for a in missing]
    plan, dep_map = _compute_install_plan(apps_with_reasons)
    apps = [a for a, _ in plan]
    n = len(apps)
    label = "app" if n == 1 else "apps"
    display = ", ".join(apps[:10]) + f", ... and {n - 10} more" if n > 10 else ", ".join(apps)
    alert(f"Installing {n} missing default {label}: {display}.")
    acquired = _acquire_install_lock()
    _binary = _can_install_binary()
    _push = _can_push_binary()
    try:
        _run_install_plan(
            plan,
            dep_map,
            make_config=lambda app, _reason: InstallConfig(
                name=app,
                deps=False,
                verbose=verbose,
                binary=_binary,
                push=_push,
                passthrough_args=_build_passthrough_args(app),
            ),
        )
    finally:
        if acquired:
            _release_install_lock()
    alert_success("All missing default apps installed.")


def install_shared_apps(mode: str = "default") -> None:
    """Build and install shared apps from source.

    Skips apps that are already fully installed (have an install log).
    Use ``koopa update`` to update outdated apps.

    Parameters
    ----------
    mode : str, optional
        Which app set to install: ``"default"`` or ``"all"``.
    """
    if mode not in ("all", "default"):
        msg = f"Invalid mode: {mode!r}."
        raise ValueError(msg)
    if not is_owner():
        msg = "Only the koopa owner can install shared apps."
        raise PermissionError(msg)
    if is_macos() and arch2() == "amd64":
        msg = "No longer supported for Intel Macs."
        raise RuntimeError(msg)
    try:
        import psutil  # type: ignore[import-untyped]  # ty: ignore[import-not-found]

        mem_gb = psutil.virtual_memory().total / (1024**3)
        mem_gb_cutoff = 6
        if mem_gb < mem_gb_cutoff:
            msg = f"{mem_gb_cutoff} GB of RAM is required."
            raise RuntimeError(msg)
    except ImportError:
        pass
    from koopa.alert import alert, alert_success
    from koopa.app import shared_apps

    app_names = shared_apps(mode=mode)
    app_dir = app_prefix()
    missing = []
    for app_name in app_names:
        app_path = os.path.join(app_dir, app_name)
        if os.path.isdir(app_path):
            versions = [d for d in os.listdir(app_path) if os.path.isdir(os.path.join(app_path, d))]
            if any(os.path.isdir(os.path.join(app_path, v, ".install")) for v in versions):
                continue
        missing.append(app_name)
    if not missing:
        alert_success("All shared apps are already installed.")
        return
    apps_with_reasons = [(a, "") for a in missing]
    plan, dep_map = _compute_install_plan(apps_with_reasons)
    apps = [a for a, _ in plan]
    n = len(apps)
    label = "app" if n == 1 else "apps"
    display = ", ".join(apps[:10]) + f", ... and {n - 10} more" if n > 10 else ", ".join(apps)
    alert(f"Installing {n} {label}: {display}.")
    acquired = _acquire_install_lock()
    _binary = _can_install_binary()
    _push = _can_push_binary()
    try:
        _run_install_plan(
            plan,
            dep_map,
            make_config=lambda app, _reason: InstallConfig(
                name=app,
                deps=False,
                binary=_binary,
                push=_push,
                passthrough_args=_build_passthrough_args(app),
            ),
        )
    finally:
        if acquired:
            _release_install_lock()
    alert_success(f"All {mode} apps installed successfully.")


# -- Thin-wrapper install functions -------------------------------------------


def _make_app_installer(
    app_name: str,
    *,
    installer: str = "",
    mode: str = "shared",
    platform: str = "common",
    prefix: str = "",
) -> None:
    """Generic thin-wrapper installer for a named application.

    Most install-*.sh files are simple wrappers around ``koopa_install_app``.
    This function provides the same pattern in Python.

    Parameters
    ----------
    app_name : str
        Application name.
    installer : str, optional
        Installer key, if different from *app_name*.
    mode : str, optional
        Installation mode (e.g. ``"shared"``, ``"system"``, or ``"user"``).
    platform : str, optional
        Operating system platform slug.
    prefix : str, optional
        Installation prefix directory.
    """
    config = InstallConfig(name=app_name, mode=mode, platform=platform)
    if installer:
        config.installer = installer
    if prefix:
        config.prefix = prefix
    config.binary = _can_install_binary()
    config.push = _can_push_binary()
    install_app(config)


def install_system_app(name: str, **kwargs: str) -> None:
    """Install a system-level application.

    Equivalent to ``koopa_install_app --name=<name> --system``.

    Parameters
    ----------
    name : str
        Application name.
    **kwargs : str
        Extra keyword arguments forwarded to ``_make_app_installer``.
    """
    _make_app_installer(name, mode="system", **kwargs)


# -- Koopa self-installer -----------------------------------------------------


def install_koopa(
    *,
    prefix: str = "",
    shared: bool = False,
    verbose: bool = False,
) -> None:
    """Install koopa itself.

    Copies the source tree to the target prefix, optionally as a shared
    (system-wide) install. Converted from install-koopa.sh.

    Parameters
    ----------
    prefix : str, optional
        Installation prefix directory. Defaults to the system or user prefix.
    shared : bool, optional
        If True, install as a shared, system-wide installation.
    verbose : bool, optional
        If True, enable verbose build output.
    """
    from koopa.system import check_platform

    check_platform()
    source_prefix = koopa_prefix()
    system_prefix = "/opt/koopa"
    user_prefix = os.path.join(xdg_data_home(), "koopa")
    if is_admin():
        shared = True
    if not prefix:
        prefix = system_prefix if shared else user_prefix
    if verbose:
        os.environ["KOOPA_VERBOSE"] = "1"
    if os.path.isdir(prefix):
        msg = f"Install prefix already exists: {prefix}"
        raise FileExistsError(msg)
    # Copy source tree to target prefix.
    if shared:
        if not is_admin():
            msg = "Admin permissions required for shared install."
            raise PermissionError(msg)
        run("cp", "-a", source_prefix, prefix, sudo=True)
        uid = str(os.getuid())
        gid = str(os.getgid())
        run(
            "chown",
            "-R",
            f"{uid}:{gid}",
            prefix,
            sudo=True,
        )
    else:
        shutil.copytree(source_prefix, prefix, symlinks=True)
    os.environ["KOOPA_PREFIX"] = prefix
    if shared:
        _xdg_data = xdg_data_home()
        xdg_data_link = os.path.join(_xdg_data, "koopa")
        if not os.path.exists(xdg_data_link):
            os.makedirs(_xdg_data, exist_ok=True)
            os.symlink(prefix, xdg_data_link)
    _update_venv(prefix)


def _zsh_compaudit_set_permissions() -> None:
    """Fix ZSH permissions to ensure compaudit checks pass during compinit."""
    import stat as stat_mod

    uid = os.getuid()
    prefixes = [
        os.path.join(koopa_prefix(), "lang", "zsh"),
        os.path.join(opt_prefix(), "zsh", "share", "zsh"),
    ]
    for prefix in prefixes:
        if not os.path.isdir(prefix):
            continue
        st = os.stat(prefix)
        if st.st_uid != uid:
            run("chown", "-R", str(uid), prefix, sudo=True)
        mode = stat_mod.S_IMODE(st.st_mode)
        access = oct(mode)[-3:]
        if access not in ("700", "744", "755"):
            run("chmod", "-R", "go-w", prefix, sudo=(st.st_uid != uid))


def _cleanup_legacy_config() -> None:
    """Fix legacy ~/.config/koopa/activate symlink and warn about shell profile references."""
    legacy_activate = os.path.join(xdg_config_home(), "koopa", "activate")
    if os.path.islink(legacy_activate):
        target = os.readlink(legacy_activate)
        activate_sh = os.path.join(koopa_prefix(), "activate.sh")
        if target != activate_sh:
            os.unlink(legacy_activate)
            os.symlink(activate_sh, legacy_activate)
            print(
                f"Repointed legacy symlink: {legacy_activate} -> {activate_sh}",
                file=sys.stderr,
            )
    import re
    import shutil

    _legacy_re = re.compile(
        r"__koopa_activate_user_profile\(\).*?^\}[ \t]*\n+__koopa_activate_user_profile[ \t]*\n?",
        re.MULTILINE | re.DOTALL,
    )
    _correct_block = (
        "__koopa_activate_user_profile() {\n"
        '    __kvar_xdg_data_home="${XDG_DATA_HOME:-}"\n'
        '    if [ -z "$__kvar_xdg_data_home" ]\n'
        "    then\n"
        '        __kvar_xdg_data_home="${HOME:?}/.local/share"\n'
        "    fi\n"
        '    __kvar_script="${__kvar_xdg_data_home}/koopa/activate.sh"\n'
        '    if [ -r "$__kvar_script" ]\n'
        "    then\n"
        "        # shellcheck source=/dev/null\n"
        '        . "$__kvar_script"\n'
        "    fi\n"
        "    unset -v __kvar_script __kvar_xdg_data_home\n"
        "    return 0\n"
        "}\n"
        "\n"
        "__koopa_activate_user_profile\n"
    )
    shell_profiles = [
        os.path.join(os.path.expanduser("~"), name)
        for name in (".profile", ".bashrc", ".bash_profile", ".zshrc", ".zprofile")
    ]
    for profile in shell_profiles:
        if not os.path.isfile(profile):
            continue
        try:
            with open(profile) as fh:
                content = fh.read()
        except OSError:
            continue
        match = _legacy_re.search(content)
        if not match:
            continue
        block = match.group(0)
        if "xdg_config_home" not in block and "/.config/koopa/activate" not in block:
            continue
        bak = profile + ".bak"
        shutil.copy2(profile, bak)
        new_content = content[: match.start()] + _correct_block + content[match.end() :]
        try:
            with open(profile, "w") as fh:
                fh.write(new_content)
            print(
                f"Fixed legacy koopa activation in {profile} (backup: {bak})",
                file=sys.stderr,
            )
        except OSError as exc:
            print(f"WARNING: Could not fix {profile}: {exc}", file=sys.stderr)
    legacy_build_times = os.path.join(koopa_prefix(), "etc", "koopa", "build-times.json")
    if os.path.isfile(legacy_build_times):
        os.unlink(legacy_build_times)


def update_koopa(*, verbose: bool = False) -> bool:
    """Update koopa installation via git pull.

    Parameters
    ----------
    verbose : bool, optional
        If True, print the git pull output.

    Returns
    -------
    bool
        True if Python source files under lang/python/src/ changed,
        indicating the caller should restart the process for fresh module
        state.
    """
    from koopa.alert import (
        alert,
        alert_detail,
        alert_info,
        alert_note,
        ansi_escape,
        styled_name,
    )
    from koopa.git import (
        git_branch,
        git_fetch,
        git_last_commit_local,
        git_merge_abort,
        git_pull,
        git_rebase_abort,
        git_reset,
        is_git_repo,
    )

    if os.environ.pop("_KOOPA_UPDATE_PULLED", ""):
        _zsh_compaudit_set_permissions()
        return False
    if verbose:
        os.environ["KOOPA_VERBOSE"] = "1"
    prefix = koopa_prefix()
    if not is_owner():
        uid = os.getuid()
        st = os.stat(prefix)
        if st.st_uid == 0:
            from koopa.alert import warn

            warn(f"koopa prefix '{prefix}' is owned by root. Attempting to repair ownership.")
            gid = os.getgid()
            run("chown", "-R", f"{uid}:{gid}", prefix, sudo=True)
            if not is_owner():
                msg = f"Failed to repair ownership of '{prefix}'."
                raise PermissionError(msg)
        else:
            msg = f"Current user does not own koopa installation at '{prefix}'."
            raise PermissionError(msg)
    if not is_git_repo(prefix):
        release_marker = os.path.join(prefix, ".koopa-release.json")
        updated = False
        if os.path.isfile(release_marker):
            from koopa.release import update_release

            updated = update_release(prefix)
            if updated:
                alert_info("Updated koopa to the latest stable release.")
                _zsh_compaudit_set_permissions()
            else:
                alert_note("koopa is already at the latest stable release.")
        else:
            alert_note(f"Pinned release detected at '{prefix}'.")
        return updated
    branch = git_branch(prefix)
    if branch == "HEAD":
        alert_note(f"Pinned release detected (detached HEAD) at '{prefix}'.")
        return False
    git_merge_abort(prefix)
    git_rebase_abort(prefix)
    commit_before = git_last_commit_local(prefix)
    green = ansi_escape("32")
    reset = ansi_escape("0")
    alert(
        f"Pulling {styled_name('koopa')} on"
        f" {green}{branch}{reset}"
        f" ({green}{commit_before[:7]}{reset})."
    )
    try:
        result = git_pull(prefix, rebase=True, autostash=True, capture=True)
    except Exception:
        try:
            result = subprocess.run(
                ["/usr/bin/git", "pull", "--rebase", "--autostash"],
                cwd=prefix,
                capture_output=True,
                text=True,
                check=True,
            )
        except Exception:
            alert_note("Pull failed (remote may have been force-pushed). Resetting to remote.")
            try:
                git_rebase_abort(prefix)
                fetch_result = git_fetch(prefix, capture=True)
                reset_result = git_reset(prefix, ref=f"origin/{branch}", hard=True, capture=True)
                for proc in (fetch_result, reset_result):
                    if proc is not None:
                        alert_detail((proc.stdout or "") + (proc.stderr or ""))
                result = None
            except Exception as recovery_err:
                from koopa.alert import warn

                warn(f"Failed to update koopa source code: {recovery_err}")
                return False
    commit_after = git_last_commit_local(prefix)
    python_changed = False
    if commit_before != commit_after:
        alert_info(f"Updated: {commit_before[:7]} -> {commit_after[:7]}.")
        diff = subprocess.run(
            [
                "/usr/bin/git",
                "diff",
                "--name-only",
                commit_before,
                commit_after,
                "--",
                "lang/python/src/",
            ],
            cwd=prefix,
            capture_output=True,
            text=True,
            check=False,
        )
        python_changed = bool(diff.stdout.strip())
    stdout = (result.stdout or "").strip() if result else ""
    if verbose and stdout and "Already up to date" not in stdout:
        alert_detail(stdout)
    _zsh_compaudit_set_permissions()
    return python_changed


def _update_venv(prefix: str) -> None:  # noqa: PLR0911
    """Create or update the Python virtual environment with extras.

    Parameters
    ----------
    prefix : str
        Koopa installation prefix directory.
    """
    from koopa.alert import alert, warn

    python_version_file = os.path.join(prefix, ".python-version")
    if not os.path.isfile(python_version_file):
        return
    if not is_owner():
        return
    with open(python_version_file) as f:
        python_version = f.read().strip()
    venv_dir = os.path.join(prefix, ".venv")
    if os.path.isdir(venv_dir):
        pyvenv_cfg = os.path.join(venv_dir, "pyvenv.cfg")
        if os.path.isfile(pyvenv_cfg):
            full_ver = ""
            with open(pyvenv_cfg) as f:
                for line in f:
                    key, _, value = line.partition("=")
                    key = key.strip()
                    if key in ("version", "version_info"):
                        full_ver = value.strip()
                        break
            venv_version = ".".join(full_ver.split(".")[:2])
            if venv_version and venv_version != python_version:
                alert(
                    "Python version changed"
                    f" ({venv_version} -> {python_version})."
                    " Recreating virtual environment."
                )
                shutil.rmtree(venv_dir)
            elif full_ver:
                # The venv symlinks its interpreter, so a patch upgrade of the
                # bootstrap Python changes what runs while 'pyvenv.cfg' keeps
                # the old patch version.
                venv_bin = os.path.join(venv_dir, "bin", "python3")
                res = subprocess.run(
                    [venv_bin, "--version"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                actual = res.stdout.split()[-1] if res.returncode == 0 and res.stdout else ""
                if actual and actual != full_ver:
                    alert(
                        "Python version changed"
                        f" ({full_ver} -> {actual})."
                        " Recreating virtual environment."
                    )
                    shutil.rmtree(venv_dir)
    if not os.path.isdir(venv_dir):
        from koopa.prefix import bootstrap_prefix

        bp = bootstrap_prefix()
        target_python = os.path.join(bp, "bin", "python3")
        if not os.path.isfile(target_python):
            from koopa.system import find_system_python

            found = find_system_python(python_version)
            if found is None:
                warn(
                    f"No Python {python_version} interpreter found.\n"
                    f"  Run bootstrap to install Python {python_version}:\n"
                    f"    sh '{os.path.join(prefix, 'bootstrap.sh')}'"
                )
                return
            target_python = found
        try:
            subprocess.run(
                [target_python, "-m", "venv", "--symlinks", venv_dir],
                check=True,
            )
        except Exception as exc:
            warn(
                f"Failed to create virtual environment: {exc}\n"
                f"  Run bootstrap to install Python {python_version}:\n"
                f"    sh '{os.path.join(prefix, 'bootstrap.sh')}'"
            )
            if os.path.isdir(venv_dir):
                shutil.rmtree(venv_dir)
            return
    venv_python = os.path.join(venv_dir, "bin", "python3")
    if not os.path.isfile(venv_python):
        warn(
            f"Virtual environment python not found at '{venv_python}'.\n"
            f"  Run bootstrap to install Python {python_version}:\n"
            f"    sh '{os.path.join(prefix, 'bootstrap.sh')}'"
        )
        if os.path.isdir(venv_dir):
            shutil.rmtree(venv_dir)
        return
    real_python = os.path.realpath(venv_python)
    app_dir = os.path.join(prefix, "app")
    if real_python.startswith(app_dir + os.sep):
        warn(
            f"Virtual environment resolves to app-managed Python"
            f" ({real_python}). Removing stale venv."
        )
        shutil.rmtree(venv_dir)
        return
    _write_venv_private_ca_sitecustomize(venv_dir)
    revision_file = os.path.join(prefix, "etc", "koopa", "venv-version.txt")
    version_file = os.path.join(venv_dir, "VERSION")
    legacy_stamp = os.path.join(venv_dir, ".stamp")
    if os.path.isfile(legacy_stamp):
        os.unlink(legacy_stamp)
    if os.path.isfile(version_file) and os.path.isfile(revision_file):
        with open(revision_file) as f:
            expected_version = f.read().strip()
        with open(version_file) as f:
            installed_version = f.read().strip()
        if installed_version == expected_version:
            return
    pkg_version = ""
    pyproject_file = os.path.join(prefix, "pyproject.toml")
    if os.path.isfile(pyproject_file):
        with open(pyproject_file) as f:
            for line in f:
                if line.startswith("version"):
                    pkg_version = line.split("=", 1)[1].strip().strip('"')
                    break
    venv_rev = ""
    if os.path.isfile(revision_file):
        with open(revision_file) as f:
            venv_rev = f.read().strip()
    version_parts: list[str] = []
    if pkg_version:
        version_parts.append(f"v{pkg_version}")
    if venv_rev:
        version_parts.append(f"snapshot {venv_rev}")
    version_suffix = f" ({'; '.join(version_parts)})" if version_parts else ""
    verb = "Updating" if os.path.isfile(version_file) else "Installing"
    from koopa.alert import styled_prefix

    alert(f"{verb} virtual environment at {styled_prefix(venv_dir)}{version_suffix}.")
    uv = shutil.which("uv")
    if uv is None:
        warn("uv is not installed; cannot install virtual environment extras.")
        return
    site_packages = os.path.join(venv_dir, "lib", f"python{python_version}", "site-packages")
    if _find_dist_record(site_packages, egg_name="syntactic", version="") is not None:
        subprocess.run(
            [uv, "pip", "uninstall", "--python", venv_python, "syntactic"],
            check=True,
        )
    subprocess.run(
        [
            uv,
            "pip",
            "install",
            "--python",
            venv_python,
            "--editable",
            f"{prefix}[extra]",
            "--upgrade",
            "--reinstall",
            # `acidgenomics-syntactic` is first-party, so a freshly
            # published release must not be held back by the user's dependency
            # cooldown (exclude-newer in ~/.config/uv/uv.toml). Third-party
            # extras such as `tqdm` still resolve under that cooldown.
            "--exclude-newer-package",
            "acidgenomics-syntactic=false",
            # uv bundles its own TLS cert store rather than consulting the OS
            # one. On networks where the OS store trusts a cert uv's bundled
            # store doesn't (observed against python.acidgenomics.com), uv
            # fails with "invalid peer certificate: UnknownIssuer" even
            # though curl and git (both OS-native TLS) reach the same host.
            "--system-certs",
            "--quiet",
        ],
        check=True,
    )
    with open(version_file, "w") as f:
        if os.path.isfile(revision_file):
            with open(revision_file) as rf:
                f.write(rf.read().strip() + "\n")
        else:
            f.write("\n")


# -- Update pipeline ----------------------------------------------------------


def update_bootstrap(*, verbose: bool = False, force: bool = False) -> bool:
    """Update bootstrap if out of date or explicitly forced.

    Parameters
    ----------
    verbose : bool, optional
        If True, run the bootstrap reinstall with verbose output.
    force : bool, optional
        Reinstall even when bootstrap or system Python is already adequate.

    Returns
    -------
    bool
        True if bootstrap was rebuilt, False if already current.
    """
    from koopa.alert import alert, styled_name, styled_prefix
    from koopa.check import check_bootstrap_version
    from koopa.prefix import bootstrap_prefix, koopa_prefix

    bp = bootstrap_prefix()
    bootstrap_absent = not os.path.isdir(bp)
    with open(os.path.join(koopa_prefix(), ".python-version")) as _pvf:
        required_ver = _pvf.read().strip()
    _sys_python = "/usr/bin/python3"
    system_python_adequate = False
    if not force and os.path.isfile(_sys_python):
        _res = subprocess.run(
            [_sys_python, "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        if _res.returncode == 0:
            _ver = _res.stdout.strip().split()[-1]
            system_python_adequate = ".".join(_ver.split(".")[:2]) == required_ver

    # If bootstrap is absent and system Python is adequate, nothing to do.
    if not force and bootstrap_absent and system_python_adequate:
        return False
    # If bootstrap is present and up to date, also verify Python version matches.
    if not force and not bootstrap_absent and check_bootstrap_version():
        python_version_file = os.path.join(koopa_prefix(), ".python-version")
        if os.path.isfile(python_version_file):
            with open(python_version_file) as _f:
                desired_version = _f.read().strip()
            bootstrap_python = os.path.join(bp, "bin", "python3")
            if os.path.isfile(bootstrap_python):
                _res = subprocess.run(
                    [bootstrap_python, "--version"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if _res.returncode == 0:
                    actual = _res.stdout.strip().split()[-1]
                    actual_minor = ".".join(actual.split(".")[:2])
                    if actual_minor == desired_version:
                        return False
                    # Python version mismatch — fall through to rebuild
            else:
                return False
        else:
            return False
    with open(os.path.join(koopa_prefix(), "etc", "koopa", "bootstrap-version.txt")) as _vf:
        expected_ver = _vf.read().strip()
    alert(f"Updating {styled_name('bootstrap')} in {styled_prefix(bp)} ({expected_ver}).")
    config = InstallConfig(
        name="bootstrap",
        mode="user",
        reinstall=True,
        verbose=verbose,
    )
    install_app(config)
    return True


def _is_supported_app(name: str) -> bool:
    """Check if an app is supported on the current platform.

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    bool
        True if the app is supported on the current platform.
    """
    from koopa.system import os_id

    json_data = import_app_json()
    entry = json_data.get(name, {})
    if not isinstance(entry, dict):
        return False
    supported = entry.get("supported", {})
    current_os = os_id()
    return not (current_os in supported and not supported[current_os])


def _compute_install_plan(  # noqa: C901
    apps_with_reasons: list[tuple[str, str]],
) -> tuple[list[tuple[str, str]], dict[str, set[str]]]:
    """Compute ordered install plan with full transitive dep expansion.

    Parameters
    ----------
    apps_with_reasons : list[tuple[str, str]]
        Root apps to install, as (app name, reason) pairs.

    Returns
    -------
    plan : list[tuple[str, str]]
        Ordered (app, reason) tuples in install order (deps first).
    dep_map : dict[str, set[str]]
        For each app in *plan*, its transitive deps also in *plan*.
    """
    from koopa.app import extract_app_deps
    from koopa.system import os_id

    json_data = import_app_json()
    opt_dir = opt_prefix()
    current_os = os_id()
    stale_set = {a for a, _ in apps_with_reasons}
    reason_map: dict[str, str] = {a: r for a, r in apps_with_reasons}

    def _resolve(name: str) -> str:
        entry = json_data.get(name, {})
        if isinstance(entry, dict) and entry.get("alias_of"):
            return entry["alias_of"]
        return name

    def _is_includable(name: str) -> bool:
        entry = json_data.get(name, {})
        if not isinstance(entry, dict):
            return False
        supported = entry.get("supported", {})
        if current_os in supported and not supported[current_os]:
            return False
        return not (entry.get("private") or entry.get("system"))

    # DFS to expand transitive deps and collect missing ones.
    full_set: set[str] = set(stale_set)
    visited: set[str] = set()

    def _expand(name: str) -> None:
        resolved = _resolve(name)
        if resolved in visited:
            return
        visited.add(resolved)
        try:
            deps = extract_app_deps(resolved, json_data)
        except NameError:
            return
        for dep in deps:
            dep_resolved = _resolve(dep)
            if not _is_includable(dep_resolved):
                continue
            if dep_resolved not in stale_set:
                dep_opt = os.path.join(opt_dir, dep_resolved)
                if not os.path.exists(dep_opt):
                    full_set.add(dep_resolved)
                    reason_map.setdefault(dep_resolved, "missing dependency")
                elif _dep_has_broken_rpath(dep_resolved, dep_opt):
                    full_set.add(dep_resolved)
                    reason_map.setdefault(dep_resolved, "broken library paths")
            _expand(dep_resolved)

    for app, _ in apps_with_reasons:
        _expand(app)

    # Build adjacency graph over full_set using transitive deps.
    # For each app in full_set, DFS its entire dep tree to find all
    # transitive deps that are also in full_set (even through non-plan nodes).
    transitive_deps_in_plan: dict[str, set[str]] = {a: set() for a in full_set}

    def _find_plan_deps(name: str, seen: set[str]) -> set[str]:
        """DFS to find all transitive deps of name that are in full_set.

        Parameters
        ----------
        name : str
            Application name to search dependencies from.
        seen : set[str]
            Names already visited in the current traversal, mutated in place.

        Returns
        -------
        set[str]
            Transitive dependency names that are also in ``full_set``.
        """
        result_deps: set[str] = set()
        try:
            deps = extract_app_deps(name, json_data)
        except NameError:
            return result_deps
        for dep in deps:
            dep_resolved = _resolve(dep)
            if dep_resolved in seen:
                continue
            seen.add(dep_resolved)
            if dep_resolved in full_set:
                result_deps.add(dep_resolved)
            result_deps.update(_find_plan_deps(dep_resolved, seen))
        return result_deps

    for app in full_set:
        transitive_deps_in_plan[app] = _find_plan_deps(app, {app})

    in_degree: dict[str, int] = {a: 0 for a in full_set}
    dependents: dict[str, list[str]] = {a: [] for a in full_set}
    for app in full_set:
        for dep in transitive_deps_in_plan[app]:
            if app not in dependents[dep]:
                dependents[dep].append(app)
                in_degree[app] += 1

    # Kahn's algorithm — preserve original order among ties.
    original_order = [a for a, _ in apps_with_reasons]

    def _sort_key(name: str) -> int:
        try:
            return original_order.index(name)
        except ValueError:
            return len(original_order)

    queue = sorted(
        [a for a in full_set if in_degree[a] == 0],
        key=_sort_key,
    )
    result: list[str] = []
    while queue:
        node = queue.pop(0)
        result.append(node)
        for dependent in dependents[node]:
            in_degree[dependent] -= 1
            if in_degree[dependent] == 0:
                queue.append(dependent)
                queue.sort(key=_sort_key)

    # Cycle fallback — append anything missed.
    for app in full_set:
        if app not in result:
            result.append(app)

    plan = [(a, reason_map.get(a, "")) for a in result]
    return plan, transitive_deps_in_plan


def _update_plan_cache_path() -> str:
    return os.path.join(xdg_cache_home(), "koopa", "update-plan.json")


def _installed_after(app: str, cutoff_ts: float) -> bool:
    """Return True if *app*'s recorded install date is newer than *cutoff_ts*.

    *cutoff_ts* is a UTC Unix timestamp. Used to drop apps from a resumed plan
    that were already installed (e.g. by hand, via ``koopa reinstall``) after
    the plan was cached, so a resumed ``koopa update`` doesn't redo work that
    already happened out of band.

    Parameters
    ----------
    app : str
        Application name.
    cutoff_ts : float
        UTC Unix timestamp to compare the recorded install date against.

    Returns
    -------
    bool
        True if *app*'s recorded install date is newer than *cutoff_ts*.
    """
    from datetime import UTC, datetime

    info_file = os.path.join(opt_prefix(), app, ".install", "info.json")
    try:
        with open(info_file) as f:
            info = json.load(f)
    except json.JSONDecodeError, OSError:
        return False
    date_str = info.get("date", "")
    if not date_str:
        return False
    try:
        installed_at = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    except ValueError:
        return False
    return installed_at.timestamp() > cutoff_ts


def _load_pending_plan(source: str = "") -> list[tuple[str, str]]:
    path = _update_plan_cache_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path) as f:
            data = json.load(f)
    except json.JSONDecodeError, OSError:
        return []
    if source and data.get("source", "") != source:
        return []
    created = data.get("created", "")
    cutoff = None
    if created:
        from datetime import UTC, datetime

        try:
            cutoff = datetime.fromisoformat(created)
            if (datetime.now(tz=UTC) - cutoff).total_seconds() > 48 * 3600:
                os.unlink(path)
                return []
        except ValueError:
            cutoff = None
    plan = [(e["app"], e["reason"]) for e in data.get("plan", [])]
    if cutoff is not None:
        cutoff_ts = cutoff.timestamp()
        plan = [(a, r) for a, r in plan if not _installed_after(a, cutoff_ts)]
    return plan


def _obsolete_python_venv_rebuild(app: str, reason: str, registry: dict) -> bool:
    from koopa.venv_rebuild import can_preserve_python_venv

    while reason.startswith("resumed: "):
        reason = reason.removeprefix("resumed: ")
    if reason.startswith("dependency "):
        triggers = reason.removeprefix("dependency ")
    elif reason.startswith("dependencies "):
        triggers = reason.removeprefix("dependencies ")
    else:
        return False
    if not triggers.endswith(" rebuilt"):
        return False
    deps = triggers.removesuffix(" rebuilt").split(", ")
    return bool(deps) and all(
        can_preserve_python_venv(app, registry.get(dep, {}).get("alias_of", dep), registry)
        for dep in deps
    )


def _save_pending_plan(plan: list[tuple[str, str]], source: str = "") -> None:
    path = _update_plan_cache_path()
    if not plan:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    from datetime import UTC, datetime

    data = {
        "created": datetime.now(tz=UTC).isoformat(),
        "source": source,
        "plan": [{"app": a, "reason": r} for a, r in plan],
    }
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def _remove_from_pending_plan(app: str) -> None:
    path = _update_plan_cache_path()
    if not os.path.isfile(path):
        return
    try:
        with open(path) as f:
            data = json.load(f)
    except json.JSONDecodeError, OSError:
        return
    data["plan"] = [e for e in data.get("plan", []) if e["app"] != app]
    if not data["plan"]:
        os.unlink(path)
    else:
        with open(path, "w") as f:
            json.dump(data, f, indent=2)


def _install_app_worker(
    config: InstallConfig,
    pid_map: dict[str, int] | None = None,
) -> tuple[str, str, float, str | None, str | None, str | None]:
    """Run install_app in a child process; return (name, version, elapsed, error, tail, push_msg).

    Must be a module-level function so multiprocessing.spawn can pickle it.
    Sets noninteractive=True so the child captures output to a per-app log
    without touching the terminal; the parent owns all progress output.
    Returns a structured tuple so the parent can surface the log tail on failure
    without embedding multi-line text in an exception message. *push_msg* is the
    S3 push confirmation (if any), stashed via ``set_last_push_message`` instead
    of being printed directly by the child, since the child does not own the
    terminal and a direct print would race with the parent's live spinner.

    When *pid_map* is provided (a Manager dict), the worker registers its PID so
    the parent scheduler can target the process tree for a hard-abort kill.

    Parameters
    ----------
    config : InstallConfig
        Installation configuration for the app to install.
    pid_map : dict[str, int] | None, optional
        Manager-backed dict the worker registers its PID into, keyed by app
        name, so the parent scheduler can target the process tree for a
        hard-abort kill.

    Returns
    -------
    tuple[str, str, float, str | None, str | None, str | None]
        ``(name, version, elapsed, error, tail, push_msg)``: app name,
        version, elapsed seconds, error message (or None on success), log
        tail on failure (or None), and S3 push confirmation message (or
        None).
    """
    import signal
    import time

    from koopa.progress import get_last_failure_tail, get_last_push_message, set_last_push_message

    config.noninteractive = True
    # Reset: a ProcessPoolExecutor worker process handles multiple apps over
    # its lifetime, so a stale message from a prior app must not leak here.
    set_last_push_message(None)
    t0 = time.monotonic()
    # Take SIGINT only while the install runs. The parent forwards Ctrl-C to
    # the worker's process group, so install_app and its build sub-processes
    # stop, and the parent gets an "Interrupted." failure result. Set the
    # handler before the PID is registered: the parent signals only a
    # registered PID.
    previous_sigint = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        # Register only as a process-group leader (see _init_install_worker):
        # the parent uses the PID as a group ID, and a worker that still
        # shared the parent's group would take the parent down with it.
        if pid_map is not None and os.getpgrp() == os.getpid():
            pid_map[config.name] = os.getpid()
        install_app(config)
    except (Exception, KeyboardInterrupt) as exc:
        return (
            config.name,
            config.version,
            time.monotonic() - t0,
            "Interrupted." if isinstance(exc, KeyboardInterrupt) else str(exc),
            get_last_failure_tail(),
            get_last_push_message(),
        )
    finally:
        signal.signal(signal.SIGINT, previous_sigint)
    return (
        config.name,
        config.version,
        time.monotonic() - t0,
        None,
        None,
        get_last_push_message(),
    )


def _io_cap() -> int:
    """Return the max number of concurrent IO-bound installs (KOOPA_INSTALL_JOBS).

    Returns
    -------
    int
        Maximum number of concurrent IO-bound installs.
    """
    try:
        val = int(os.environ.get("KOOPA_INSTALL_JOBS", "4"))
        return max(1, val)
    except ValueError:
        return 4


def _warn_threshold() -> int | None:
    """Return KOOPA_INSTALL_APP_WARN seconds, default 1800 (30 min).

    Set to 0 to disable the slow-app warning entirely.

    Returns
    -------
    int | None
        Slow-app warning threshold in seconds, or None if disabled.
    """
    try:
        val = int(os.environ.get("KOOPA_INSTALL_APP_WARN", "1800"))
        return val if val > 0 else None
    except ValueError:
        return 1800


def _timeout_threshold() -> int | None:
    """Return KOOPA_INSTALL_APP_TIMEOUT seconds, default 3600 (1 hour).

    A running app that exceeds this threshold is killed and the batch is
    aborted.  This is a hard abort: the entire pool is shut down, not just
    the one app, because ProcessPoolExecutor workers cannot be killed in
    isolation without poisoning the pool.  Set to 0 to disable entirely.

    Returns
    -------
    int | None
        Hard-abort timeout threshold in seconds, or None if disabled.
    """
    try:
        val = int(os.environ.get("KOOPA_INSTALL_APP_TIMEOUT", "3600"))
        return val if val > 0 else None
    except ValueError:
        return 3600


_INTERRUPT_GRACE_SECS = 10.0
"""Seconds that in-flight installs get to stop after Ctrl-C before SIGKILL."""


def _init_install_worker() -> None:
    """Prepare a spawned install worker process before it takes an app.

    The worker leads a new session, so the parent can ``os.killpg()`` its
    whole process tree (compilers, linkers, pip) on a timeout or a Ctrl-C.
    The new session also takes the worker out of the terminal's foreground
    process group, so Ctrl-C reaches it only when the parent forwards SIGINT.
    The worker ignores SIGINT while idle, because a signal in the pool's task
    loop would kill the worker with a traceback; ``_install_app_worker``
    takes SIGINT while an app installs.
    """
    import signal

    # os.setsid() raises OSError if the worker already leads a session.
    with contextlib.suppress(OSError):
        os.setsid()
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def _signal_worker_group(pgid: int, sig: int) -> None:
    """Send *sig* to an install worker's process group, if it still exists.

    A worker registers its PID only as a group leader, so the PID is also the
    group ID. The group can outlive the worker: build sub-processes of a
    worker that died stay in it, and this still reaches them.

    Parameters
    ----------
    pgid : int
        Process group ID, which is the registered worker PID.
    sig : int
        Signal number, such as ``signal.SIGINT`` or ``signal.SIGKILL``.
    """
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pgid, sig)


@contextlib.contextmanager
def _count_sigint(presses: list[float]) -> Generator[None]:
    """Record each Ctrl-C in *presses* instead of raising KeyboardInterrupt.

    The previous SIGINT handler comes back on exit. Off the main thread,
    where Python cannot install a signal handler, this does nothing.

    Parameters
    ----------
    presses : list[float]
        List that gets the ``time.monotonic()`` value of each Ctrl-C.

    Yields
    ------
    None
        Control returns to the ``with`` body while the handler is active.
    """
    import signal
    import threading
    import time

    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def _record(_signum: int, _frame: object) -> None:
        presses.append(time.monotonic())

    previous = signal.signal(signal.SIGINT, _record)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)


class InstallPlanError(RuntimeError):
    """Raised when one or more root apps fail during a batch install plan.

    Carries the specific app names that failed at the plan's root (excluding
    apps skipped only because a dependency failed), so a caller can report
    exactly those apps instead of re-deriving the failure set by parsing the
    formatted message text.

    Parameters
    ----------
    message : str
        Human-readable error message.
    failed_apps : list[str]
        Names of root apps that failed.
    """

    def __init__(self, message: str, failed_apps: list[str]) -> None:
        super().__init__(message)
        self.failed_apps = failed_apps


def _run_install_plan(  # noqa: C901, PLR0912, PLR0915
    plan: list[tuple[str, str]],
    dep_map: dict[str, set[str]],
    *,
    make_config: Callable[[str, str], InstallConfig],
    source: str = "",
) -> None:
    """Execute an install plan in parallel using a DAG-aware scheduler.

    IO-bound apps (conda/pip/npm/binary downloads) run up to KOOPA_INSTALL_JOBS
    (default 4) at a time.  CPU-bound apps (source builds) run at most one at a
    time.  A download may overlap the single running source build.

    On the first failure, no new installs are dispatched; in-flight installs
    drain before the error is raised (matches serial break-on-first-failure).

    Parameters
    ----------
    plan : list[tuple[str, str]]
        Ordered (app, reason) tuples in install order, as returned by
        ``_compute_install_plan``.
    dep_map : dict[str, set[str]]
        For each app in *plan*, its transitive deps also in *plan*.
    make_config : Callable[[str, str], InstallConfig]
        Factory building an ``InstallConfig`` from an (app, reason) pair.
    source : str, optional
        Label identifying the caller, used for the pending-plan cache.
    """
    import concurrent.futures
    import multiprocessing
    import signal
    import time
    from typing import cast

    from koopa.alert import _supports_color, alert, alert_success
    from koopa.app import is_cpu_bound_app
    from koopa.io import import_app_json
    from koopa.progress import (
        _SPINNER_FRAMES,
        _fmt_duration,
        _styled_time,
        build_log_path,
        format_completion_line,
    )
    from koopa.text import plural

    json_data = import_app_json()
    cap = _io_cap()

    # Pre-classify every app in the plan.
    # binary flag from the first config call (same for all apps in a batch).
    sample_config = make_config(plan[0][0], plan[0][1])
    use_binary = sample_config.binary
    cpu_bound: dict[str, bool] = {}
    for app, _ in plan:
        if use_binary:
            cpu_bound[app] = False
        else:
            cpu_bound[app] = is_cpu_bound_app(app, json_data)

    # remaining_deps[app] = set of in-plan deps not yet done.
    remaining_deps: dict[str, set[str]] = {app: set(dep_map.get(app, set())) for app, _ in plan}
    # If aws-cli is being rebuilt in this same run its bin/aws symlink is
    # dangling while its prefix is rebuilt.  Any other app that would push or
    # pull a binary through `aws` must therefore wait for aws-cli to finish,
    # regardless of whether the current batch happens to need aws — the next
    # app in the plan might, and the binary check at config-creation time would
    # return False (aws not found yet) and skip the artificial blocker.
    if "aws-cli" in remaining_deps:
        aws_subtree: set[str] = {"aws-cli"}
        stack = ["aws-cli"]
        while stack:
            cur = stack.pop()
            for d in dep_map.get(cur, set()):
                if d not in aws_subtree:
                    aws_subtree.add(d)
                    stack.append(d)
        for app, deps in remaining_deps.items():
            if app not in aws_subtree:
                deps.add("aws-cli")
    plan_order = [app for app, _ in plan]
    started: set[str] = set()
    done: set[str] = set()
    failed: set[str] = set()
    fail_msgs: dict[str, str] = {}

    cpu_busy = False
    io_running = 0
    aborting = False

    # Animate a single aggregate status line when connected to a real tty.
    # In verbose mode children stream to the terminal, so skip animation.
    _plan_verbose = any(
        make_config(app, next(r for a, r in plan if a == app)).verbose for app, _ in plan
    )
    use_live = not _plan_verbose and sys.stderr.isatty() and _supports_color()
    spin_idx = 0

    # Watchdog thresholds (both may be None = disabled).
    _warn_secs = _warn_threshold()
    _timeout_secs = _timeout_threshold()
    # Apps that have already triggered the slow-app warning (fire once per app).
    _warned: set[str] = set()

    _max_visible_apps = 3  # cap how many names fit on one spinner line

    def _redraw(items: list[tuple[str, float]]) -> None:
        """Redraw the aggregate spinner line naming each in-flight app.

        *items* is a list of ``(app_name, dispatch_t0)`` pairs — one per
        currently running future.  Each app is shown with its own elapsed
        time so a stuck app is immediately identifiable::

            | installing 2 apps: python3.12 [12m03s], sqlite [45s]

        Parameters
        ----------
        items : list[tuple[str, float]]
            ``(app_name, dispatch_t0)`` pairs for currently running futures.
        """
        nonlocal spin_idx
        now = time.monotonic()
        frame = _SPINNER_FRAMES[spin_idx % len(_SPINNER_FRAMES)]
        spin_idx += 1
        n = len(items)
        label = "app" if n == 1 else "apps"
        visible = items[:_max_visible_apps]
        parts = []
        for app_name, t0 in visible:
            app_secs = now - t0
            app_elapsed = _fmt_duration(app_secs)
            app_time = _styled_time(app_elapsed, seconds=app_secs)
            parts.append(f"{app_name} {app_time}")
        names_str = ", ".join(parts)
        if n > _max_visible_apps:
            names_str += f" +{n - _max_visible_apps} more"
        sys.stderr.write(f"\r\033[K🐢 {frame} installing {n} {label}: {names_str}")
        sys.stderr.flush()

    def _clear() -> None:
        sys.stderr.write("\r\033[K")
        sys.stderr.flush()

    ctx = multiprocessing.get_context("spawn")
    # Map of app name to worker PID. Each worker leads its own process group
    # (_init_install_worker), so the parent can signal an app's whole process
    # tree on a Ctrl-C or a hard-abort timeout (3c). The Manager server
    # ignores SIGINT, so the map still answers after a Ctrl-C.
    _manager = multiprocessing.Manager()
    # DictProxy[Any, Any] behaves like dict[str, int] at runtime.
    _pid_map = cast("dict[str, int]", _manager.dict())

    # Ctrl-C (3d). The workers lead their own sessions, so the terminal's
    # SIGINT reaches only this process, and a KeyboardInterrupt raised here
    # would leave the workers running: the pool's exit handlers would then
    # block on them. Instead, _count_sigint records each press, and the loop
    # forwards SIGINT to each in-flight app's process group. A second press,
    # or _INTERRUPT_GRACE_SECS with no exit, sends SIGKILL. The loop then
    # drains the pool and raises KeyboardInterrupt after the pool shuts down.
    interrupts: list[float] = []
    stop_announced = False
    sigint_sent: set[str] = set()
    sigkill_sent: set[str] = set()

    def _stop_in_flight() -> None:
        """Forward Ctrl-C to each in-flight app; send SIGKILL when time is up."""
        nonlocal aborting, stop_announced
        aborting = True
        if not stop_announced:
            stop_announced = True
            names = [name for name, _is_cpu, _t0 in running.values()]
            if use_live:
                _clear()
            n_names = len(names)
            alert(
                f"Stopping {n_names} {plural(n_names, 'install')}: {', '.join(names)}."
                " Press Ctrl-C again to stop now."
            )
        force = len(interrupts) > 1 or time.monotonic() - interrupts[0] >= _INTERRUPT_GRACE_SECS
        sent = sigkill_sent if force else sigint_sent
        for name, _is_cpu, _t0 in list(running.values()):
            pid = _pid_map.get(name)
            if name in sent or pid is None:
                continue
            _signal_worker_group(pid, signal.SIGKILL if force else signal.SIGINT)
            sent.add(name)

    def _write_interrupted(name: str, version: str, elapsed: float) -> None:
        """Write the failed completion line for an app that Ctrl-C stopped.

        Parameters
        ----------
        name : str
            Application name.
        version : str
            Application version, or an empty string if unknown.
        elapsed : float
            Seconds that the app ran before it stopped.
        """
        sys.stderr.write(format_completion_line(name, version, failed=True, elapsed_secs=elapsed))
        sys.stderr.flush()

    with (
        _manager,
        _count_sigint(interrupts),
        concurrent.futures.ProcessPoolExecutor(
            mp_context=ctx,
            max_workers=cap + 1,  # +1 for the potential single CPU build
            initializer=_init_install_worker,
        ) as pool,
    ):
        running: dict[concurrent.futures.Future, tuple[str, bool, float]] = {}

        def _dispatch() -> None:
            nonlocal cpu_busy, io_running, aborting
            if aborting or interrupts:
                return
            for app in plan_order:
                if app in started or app in done or app in failed:
                    continue
                if remaining_deps[app] - done:
                    continue  # deps not yet done
                is_cpu = cpu_bound[app]
                if is_cpu:
                    if cpu_busy:
                        continue
                elif io_running >= cap:
                    continue
                config = make_config(app, next(r for a, r in plan if a == app))
                fut = pool.submit(_install_app_worker, config, _pid_map)
                running[fut] = (app, is_cpu, time.monotonic())
                started.add(app)
                if is_cpu:
                    cpu_busy = True
                else:
                    io_running += 1

        def _running_items() -> list[tuple[str, float]]:
            """Return ``[(name, t0), ...]`` for currently running futures."""
            return [(running[f][0], running[f][2]) for f in running]

        _dispatch()
        if use_live and running:
            _redraw(_running_items())

        while running or (len(done) + len(failed) < len(plan)):
            if not running:
                # Nothing in flight but plan not complete — remaining apps all
                # have failed deps. Mark them failed and exit.
                for app in plan_order:
                    if app not in started and app not in done and app not in failed:
                        failed.add(app)
                break

            if interrupts:
                _stop_in_flight()
            finished, _ = concurrent.futures.wait(
                running,
                return_when=concurrent.futures.FIRST_COMPLETED,
                timeout=0.2,
            )
            if not finished and interrupts:
                continue
            if not finished:
                # Timeout — no completions yet; check watchdog thresholds,
                # then redraw the live spinner line.
                now = time.monotonic()
                for _fut, (app_name, _is_cpu, app_t0) in list(running.items()):
                    app_elapsed = now - app_t0
                    # 3b: warn once when an app exceeds the slow-app threshold.
                    if (
                        _warn_secs is not None
                        and app_elapsed >= _warn_secs
                        and app_name not in _warned
                    ):
                        _warned.add(app_name)
                        if use_live:
                            _clear()
                        elapsed_str = _fmt_duration(app_elapsed)
                        log = build_log_path(app_name)
                        alert(
                            f"Warning: {app_name} has been running for"
                            f" {elapsed_str} — possibly stuck."
                            f"\n  Tail the build log to investigate:"
                            f"\n    tail -f {log}"
                        )
                    # 3c: hard-abort when app exceeds the timeout threshold.
                    if _timeout_secs is not None and app_elapsed >= _timeout_secs and not aborting:
                        elapsed_str = _fmt_duration(app_elapsed)
                        if use_live:
                            _clear()
                        alert(
                            f"Timeout: {app_name} exceeded"
                            f" {_timeout_secs}s limit ({elapsed_str} elapsed)."
                            f" Aborting install."
                        )
                        # Kill the stuck app's process group, then abort the
                        # pool. ProcessPoolExecutor workers cannot be killed
                        # in isolation, so this is a whole-batch abort.
                        pid = _pid_map.get(app_name)
                        if pid is not None:
                            _signal_worker_group(pid, signal.SIGKILL)
                        failed.add(app_name)
                        fail_msgs[app_name] = f"Timed out after {elapsed_str}."
                        aborting = True
                if use_live:
                    _redraw(_running_items())
                continue

            for fut in finished:
                app, is_cpu, _t0 = running.pop(fut)
                if is_cpu:
                    cpu_busy = False
                else:
                    io_running -= 1
                try:
                    _app, _ver, _elapsed, _error, _tail, _push_msg = fut.result()
                except (Exception, KeyboardInterrupt) as exc:
                    # Worker crashed (e.g. pickling error or OOM, including
                    # BrokenProcessPool after a hard-abort kill), or a Ctrl-C
                    # reached the worker outside install_app.
                    if use_live:
                        _clear()
                    failed.add(app)
                    if interrupts:
                        # A Ctrl-C SIGKILL: the user knows why this app stopped.
                        fail_msgs[app] = "Interrupted."
                        _write_interrupted(app, "", time.monotonic() - _t0)
                    else:
                        fail_msgs[app] = str(exc)
                        alert(f"Failed to install {app}: {exc}")
                    aborting = True
                    continue
                if _error is not None and interrupts:
                    # Ctrl-C stopped this app; skip its log tail.
                    if use_live:
                        _clear()
                    failed.add(app)
                    fail_msgs[app] = _error
                    _write_interrupted(_app, _ver, _elapsed)
                    aborting = True
                elif _error is not None:
                    if use_live:
                        _clear()
                    failed.add(app)
                    fail_msgs[app] = _error
                    alert(f"Failed to install {app}: {_error}")
                    if _tail:
                        sys.stderr.write(_tail)
                    aborting = True
                else:
                    done.add(app)
                    _remove_from_pending_plan(app)
                    if use_live:
                        _clear()
                    sys.stderr.write(
                        format_completion_line(_app, _ver, failed=False, elapsed_secs=_elapsed)
                    )
                    sys.stderr.flush()
                    if _push_msg:
                        alert_success(_push_msg)

            _dispatch()
            if use_live and running and not interrupts:
                _redraw(_running_items())

    if use_live:
        _clear()

    if interrupts:
        # The pool has shut down, so no install is left running.
        raise KeyboardInterrupt

    if failed:
        root_failures = sorted(fail_msgs)
        skipped = sorted(failed - set(root_failures))
        n_root_failures = len(root_failures)
        parts = [
            f"{n_root_failures} {plural(n_root_failures, 'app')} failed: "
            f"{', '.join(root_failures)}."
        ]
        if skipped:
            parts.append(f"{len(skipped)} skipped (failed deps): {', '.join(skipped)}.")
        not_attempted = [a for a in plan_order if a not in started and a not in failed]
        if not_attempted:
            parts.append(
                f"{len(not_attempted)} not attempted (stopped after first failure): "
                f"{', '.join(not_attempted)}."
            )
        raise InstallPlanError(" ".join(parts), root_failures)
    _save_pending_plan([], source=source)


def _apps_with_missing_runtime_deps() -> list[tuple[str, str]]:
    """Return (app, reason) for installed apps whose runtime deps are absent from opt/.

    Detects apps that depended on a now-removed koopa-managed app so they can
    be scheduled for rebuild during update.  This is a runtime fallback for
    cases where ``koopa develop remove-app`` was not used and no revision bump
    was recorded on the dependent.

    Returns
    -------
    list[tuple[str, str]]
        (app, reason) pairs for apps needing a dependency-triggered rebuild.
    """
    from koopa.app import _resolve_dep_dict, installed_apps, recorded_app_deps
    from koopa.system import os_id

    json_data = import_app_json()
    sys_dict = {"os_id": os_id()}
    opt_dir = opt_prefix()
    result: list[tuple[str, str]] = []
    for name in installed_apps():
        if name not in json_data:
            continue
        entry = json_data[name]
        if entry.get("removed"):
            continue
        # Prefer the dep list actually resolved at install time; re-resolving
        # app.json's dependency dict now can invent a dependency the app never
        # linked against (see recorded_app_deps docstring).
        deps = recorded_app_deps(name)
        if deps is None:
            deps = entry.get("dependencies", [])
            if isinstance(deps, dict):
                deps = _resolve_dep_dict(deps, sys_dict)
        for dep in deps:
            if dep not in json_data:
                continue
            dep_entry = json_data[dep]
            resolved = dep_entry.get("alias_of", dep) if isinstance(dep_entry, dict) else dep
            if not os.path.isdir(os.path.join(opt_dir, resolved)):
                result.append((name, f"dependency {dep} removed"))
                break
    return result


def _dep_has_broken_rpath(name: str, opt_link: str) -> bool:
    """Return True if an installed dep has broken RPATH entries.

    Parameters
    ----------
    name : str
        Application name.
    opt_link : str
        Path to the app's symlink under opt/.

    Returns
    -------
    bool
        True if the installed dep has broken RPATH entries.
    """
    from koopa.build import _extract_rpath

    json_data = import_app_json()
    entry = json_data.get(name, {})
    if isinstance(entry, dict) and entry.get("installer", "").startswith(
        ("conda-package", "node-package", "perl-package", "python-package", "ruby-package")
    ):
        return False
    prefix = os.path.realpath(opt_link)
    bin_path = os.path.join(prefix, "bin", name)
    if not os.path.isfile(bin_path):
        return False
    rpath_dirs = _extract_rpath(bin_path)
    return any(not os.path.isdir(d) for d in rpath_dirs)


def _stale_update_plan() -> tuple[list[tuple[str, str]], dict[str, set[str]], set[str]]:
    """Build the same app plan for system checks and updates.

    Returns
    -------
    plan : list[tuple[str, str]]
        Ordered apps and reasons.
    dep_map : dict[str, set[str]]
        Dependencies between apps in the plan.
    stale_names : set[str]
        Apps explicitly scheduled for reinstall or installation.
    """
    from koopa.check import broken_app_installs, outdated_apps_with_reasons

    outdated = outdated_apps_with_reasons()
    broken = broken_app_installs()
    missing_dep = _apps_with_missing_runtime_deps()
    broken_with_reasons = [(a, "broken install") for a in broken]
    seen: dict[str, str] = {}
    for app, reason in outdated + broken_with_reasons + missing_dep:
        if app not in seen:
            seen[app] = reason
    apps_with_reasons = [(a, r) for a, r in seen.items() if _is_supported_app(a)]
    # Iteratively expand reverse dependencies: if openssl3 is being rebuilt,
    # python3.14 (which links against it) also needs rebuilding, etc.
    if apps_with_reasons:
        from koopa.app import stale_revdep_closure

        seen_names = {a for a, _ in apps_with_reasons}
        revdeps = stale_revdep_closure([a for a, _ in apps_with_reasons], include=_is_supported_app)
        for rd, triggers in revdeps.items():
            label = "dependency" if len(triggers) == 1 else "dependencies"
            apps_with_reasons.append((rd, f"{label} {', '.join(triggers)} rebuilt"))
            seen_names.add(rd)
    else:
        seen_names = set()
    # Include missing default apps so everything installs in one pass.
    from koopa.app import shared_apps

    for app in shared_apps(mode="default"):
        if (
            not os.path.exists(os.path.join(opt_prefix(), app))
            and app not in seen_names
            and _is_supported_app(app)
        ):
            apps_with_reasons.append((app, "not installed"))
            seen_names.add(app)
    # Merge cached plan from a previous aborted run.
    cached_plan = _load_pending_plan(source="update")
    if cached_plan:
        from koopa.app import installed_apps
        from koopa.io import import_app_json

        json_data = import_app_json()
        installed = set(installed_apps())
        for app, reason in cached_plan:
            if (
                app not in seen_names
                and app in json_data
                and app in installed
                and _is_supported_app(app)
                and not _obsolete_python_venv_rebuild(app, reason, json_data)
            ):
                apps_with_reasons.append((app, f"resumed: {reason}"))
                seen_names.add(app)
    if not apps_with_reasons:
        return [], {}, seen_names
    plan, dep_map = _compute_install_plan(apps_with_reasons)
    return plan, dep_map, seen_names


def update_stale_apps(*, verbose: bool = False) -> None:
    """Find and reinstall all outdated or broken shared apps.

    Parameters
    ----------
    verbose : bool, optional
        If True, run installs with verbose build output.
    """
    from koopa.alert import alert, alert_success

    if not is_owner():
        return
    plan, dep_map, stale_set = _stale_update_plan()
    if not plan:
        alert_success("All installed apps are up to date.")
        return
    apps = [a for a, _ in plan]
    n = len(apps)
    label = "app" if n == 1 else "apps"
    verb = "is" if n == 1 else "are"
    alert(f"{n} {label} {verb} stale or missing:")
    from koopa.alert import dl

    for app, reason in sorted(plan):
        dl(app, reason or "missing dependency")
    alert(f"Installing {n} {label}.")
    _save_pending_plan(plan, source="update")
    acquired = _acquire_install_lock()
    _binary = _can_install_binary()
    _push = _can_push_binary()
    try:
        _run_install_plan(
            plan,
            dep_map,
            make_config=lambda app, reason: InstallConfig(
                name=app,
                reinstall=(app in stale_set),
                reinstall_reason=reason if app in stale_set else "",
                deps=False,
                verbose=verbose,
                binary=_binary,
                push=_push,
                passthrough_args=_build_passthrough_args(app),
            ),
            source="update",
        )
    finally:
        if acquired:
            _release_install_lock()
    alert_success("All stale apps updated successfully.")


def repair_app_symlinks() -> None:
    """Re-create missing bin/man1/completion symlinks for installed apps."""
    from koopa.app import installed_apps
    from koopa.io import import_app_json

    json_data = import_app_json()
    opt = opt_prefix()
    bin_dir = bin_prefix()
    man1_dir = man1_prefix()
    for name in installed_apps():
        entry = json_data.get(name)
        if not entry:
            continue
        if entry.get("alias_of"):
            target = entry["alias_of"]
            entry = json_data.get(target, entry)
            name = target  # noqa: PLW2901
        app_link = os.path.join(opt, name)
        if not os.path.islink(app_link) or not os.path.isdir(os.path.realpath(app_link)):
            continue
        prefix = os.path.realpath(app_link)
        for b in entry.get("bin", []):
            link = os.path.join(bin_dir, b)
            if os.path.islink(link) and os.path.exists(link):
                continue
            source = os.path.join(prefix, "bin", b)
            if os.path.isfile(source):
                link_in_bin(name=b, source=source)
        for m in entry.get("man1", []):
            link = os.path.join(man1_dir, m)
            if os.path.islink(link) and os.path.exists(link):
                continue
            mf1 = os.path.join(prefix, "share", "man", "man1", m)
            mf2 = os.path.join(prefix, "man", "man1", m)
            source = mf1 if os.path.isfile(mf1) else mf2 if os.path.isfile(mf2) else None
            if source:
                link_in_man1(name=m, source=source)
        link_in_bash_completions(prefix)
        link_in_fish_completions(prefix)
        link_in_zsh_completions(prefix)
        link_in_powershell_completions(prefix)


def remove_unsupported_apps(*, verbose: bool = False) -> None:
    """Remove installed apps that are no longer in app.json or marked removed.

    Parameters
    ----------
    verbose : bool, optional
        If True, run uninstalls with verbose output.
    """
    from koopa.alert import alert
    from koopa.check import unsupported_apps
    from koopa.uninstall import UninstallConfig, uninstall_app

    if not is_owner():
        return
    apps = unsupported_apps()
    if not apps:
        return
    n_unsupported = len(apps)
    label_unsupported = "app" if n_unsupported == 1 else "apps"
    alert(f"Removing {n_unsupported} unsupported {label_unsupported}: {', '.join(apps)}")
    for app in apps:
        config = UninstallConfig(name=app, verbose=verbose, quiet=True)
        uninstall_app(config)


def remove_alias_app_dirs() -> None:
    """Remove app directories installed under alias names.

    When an alias (e.g., 'openssl') was previously installed, the directory
    lives under the alias name. Since installs now use the resolved name
    (e.g., 'openssl4'), remove the stale alias directories.
    """
    from koopa.alert import alert

    if not is_owner():
        return
    json_data = import_app_json()
    app_dir = app_prefix()
    if not os.path.isdir(app_dir):
        return
    to_remove: list[str] = []
    for name in sorted(os.listdir(app_dir)):
        if not os.path.isdir(os.path.join(app_dir, name)):
            continue
        entry = json_data.get(name, {})
        if isinstance(entry, dict) and entry.get("alias_of"):
            to_remove.append(name)
    if not to_remove:
        return
    n = len(to_remove)
    label = "alias" if n == 1 else "aliases"
    name_label = "old name" if n == 1 else "old names"
    alert(f"Removing {n} app {label} installed under {name_label}: {', '.join(to_remove)}.")
    for name in to_remove:
        path = os.path.join(app_dir, name)
        shutil.rmtree(path, ignore_errors=True)
        opt_link = os.path.join(opt_prefix(), name)
        if os.path.islink(opt_link):
            os.unlink(opt_link)


def resolve_system_update_entries(names: list[str] | None) -> list[tuple[str, str]]:
    """Resolve and validate system-update app names against the registry.

    With ``names=None``, returns every ``update-system`` registry entry
    unfiltered by platform (the sweep case filters platform itself, since an
    unsupported entry there is silently skipped rather than an error).
    With explicit ``names``, raises ``ValueError`` for an unknown app or one
    unsupported on this platform -- an explicit request must not fail silent.

    Parameters
    ----------
    names : list[str] | None
        System app names to resolve, or None to return every registry entry.

    Returns
    -------
    list[tuple[str, str]]
        (name, platform) pairs for the resolved system-update entries.
    """
    from koopa.installers import PYTHON_INSTALLER_MODES

    entries = [
        (name, plat) for name, plat, mode in PYTHON_INSTALLER_MODES if mode == "update-system"
    ]
    if names is None:
        return entries
    by_name: dict[str, list[tuple[str, str]]] = {}
    for name, plat in entries:
        by_name.setdefault(name, []).append((name, plat))
    resolved: list[tuple[str, str]] = []
    for name in names:
        candidates = by_name.get(name)
        if candidates is None:
            valid = ", ".join(sorted(by_name))
            msg = f"Unknown system app: '{name}'. Valid: {valid}."
            raise ValueError(msg)
        matching = [c for c in candidates if _platform_matches(c[1])]
        if not matching:
            plats = ", ".join(plat for _, plat in candidates)
            msg = f"'{name}' is not supported on this platform (requires: {plats})."
            raise ValueError(msg)
        resolved.extend(matching)
    return resolved


def update_system_apps(*, names: list[str] | None = None, verbose: bool = False) -> None:
    """Update system-level apps from the update-system registry.

    Parameters
    ----------
    names : list[str] | None, optional
        System app names to update, or None to update every entry that
        matches the current platform.
    verbose : bool, optional
        If True, run installs with verbose build output.
    """
    from koopa.alert import alert_note

    if not is_admin():
        msg = "'koopa update system' requires admin/sudo access."
        raise PermissionError(msg)
    entries = resolve_system_update_entries(names)
    for name, plat in entries:
        if names is None and not _platform_matches(plat):
            continue
        reason = _run_system_update(name, verbose=verbose)
        if names is not None and reason:
            alert_note(reason)


def _platform_matches(plat: str) -> bool:
    """Check if a platform string from PYTHON_INSTALLER_MODES applies here.

    Parameters
    ----------
    plat : str
        Platform slug (e.g. ``"macos"``, ``"linux"``, ``"debian"``).

    Returns
    -------
    bool
        True if *plat* applies to the current platform.
    """
    from koopa.system import is_debian_like, is_fedora_like

    checks: dict[str, Callable[[], bool]] = {
        "common": lambda: True,
        "macos": is_macos,
        "linux": is_linux,
        "debian": is_debian_like,
        "fedora": is_fedora_like,
        "debian_or_fedora": lambda: is_debian_like() or is_fedora_like(),
    }
    check = checks.get(plat)
    return check() if check is not None else False


def _run_system_update(name: str, *, verbose: bool) -> str | None:
    """Dispatch a single system update by name.

    Parameters
    ----------
    name : str
        System updater name, keyed into ``_SYSTEM_UPDATERS``.
    verbose : bool
        If True, run the update with verbose build output.

    Returns
    -------
    str | None
        A note to display if the update was skipped, otherwise None.
    """
    updater = _SYSTEM_UPDATERS.get(name)
    if updater is None:
        from koopa.alert import warn

        warn(f"No system updater wired up for '{name}'.")
        return None
    return updater(verbose=verbose)


def _update_system_tex_packages(*, verbose: bool = False) -> str | None:
    """Update TeX packages if tlmgr is installed.

    Parameters
    ----------
    verbose : bool, optional
        If True, run the reinstall with verbose build output.

    Returns
    -------
    str | None
        A note if tlmgr is not installed, otherwise None.
    """
    from koopa.alert import alert, warn

    if shutil.which("tlmgr") is None:
        return "tlmgr is not installed."
    alert("Updating TeX packages.")
    try:
        config = InstallConfig(
            name="tex-packages",
            mode="system",
            reinstall=True,
            verbose=verbose,
        )
        install_app(config)
    except Exception as exc:
        warn(f"Failed to update TeX packages: {exc}")
    return None


def _update_system_homebrew(*, verbose: bool = False) -> str | None:
    """Update Homebrew if installed.

    Parameters
    ----------
    verbose : bool, optional
        If True, run the reinstall with verbose build output.

    Returns
    -------
    str | None
        A note if Homebrew is not installed, otherwise None.
    """
    from koopa.alert import alert, warn

    if shutil.which("brew") is None:
        return "Homebrew is not installed."
    alert("Updating Homebrew.")
    try:
        config = InstallConfig(
            name="homebrew",
            mode="system",
            reinstall=True,
            verbose=verbose,
        )
        install_app(config)
    except Exception as exc:
        warn(f"Failed to update Homebrew: {exc}")
    return None


def _update_system_r(*, verbose: bool = False) -> str | None:
    """Update system R if installed and outdated.

    Parameters
    ----------
    verbose : bool, optional
        If True, run the reinstall with verbose build output.

    Returns
    -------
    str | None
        A note if system R is already up to date, otherwise None.
    """
    from koopa.alert import alert, warn
    from koopa.check import check_system_r
    from koopa.system import is_macos

    if check_system_r():
        return "System R is already up to date."
    alert("Updating system R.")
    platform = "macos" if is_macos() else "debian"
    try:
        config = InstallConfig(
            name="r",
            mode="system",
            platform=platform,
            reinstall=True,
            verbose=verbose,
        )
        install_app(config)
    except Exception as exc:
        warn(f"Failed to update system R: {exc}")
    return None


def _update_system_python(*, verbose: bool = False) -> str | None:
    """Update macOS system Python if installed and outdated.

    Parameters
    ----------
    verbose : bool, optional
        If True, run the reinstall with verbose build output.

    Returns
    -------
    str | None
        A note if macOS system Python is already up to date, otherwise None.
    """
    from koopa.alert import alert, warn
    from koopa.check import check_macos_system_python

    if check_macos_system_python():
        return "macOS system Python is already up to date."
    json_data = import_app_json()
    py_keys = sorted(
        (k for k in json_data if k.startswith("python3.")),
        reverse=True,
    )
    if not py_keys:
        return "macOS system Python is already up to date."
    py_name = py_keys[0]
    alert(f"Updating macOS system Python ({py_name}).")
    try:
        config = InstallConfig(
            name=py_name,
            mode="system",
            platform="macos",
            reinstall=True,
            verbose=verbose,
        )
        install_app(config)
    except Exception as exc:
        warn(f"Failed to update system Python: {exc}")
    return None


_SYSTEM_UPDATERS: dict[str, Callable[..., str | None]] = {
    "homebrew": _update_system_homebrew,
    "python": _update_system_python,
    "r": _update_system_r,
    "tex-packages": _update_system_tex_packages,
}


# -- Convenience CLI entry point ----------------------------------------------


def _build_passthrough_args(name: str) -> list[str]:
    """Build passthrough args from app.json installer_args.

    Parameters
    ----------
    name : str
        Application name.

    Returns
    -------
    list[str]
        ``--flag=value`` arguments derived from the app's ``installer_args``
        entry in app.json.
    """
    data = import_app_json()
    entry = data.get(name, {})
    installer_args = entry.get("installer_args", {}) if isinstance(entry, dict) else {}
    if not installer_args:
        return []
    result: list[str] = []
    for key, value in installer_args.items():
        flag = key.replace("_", "-")
        if isinstance(value, dict):
            import json as json_mod

            result.append(f"--{flag}={json_mod.dumps(value)}")
        elif isinstance(value, list):
            for item in value:
                result.append(f"--{flag}={item}")
        else:
            result.append(f"--{flag}={value}")
    return result


def cli_install(
    name: str,
    *,
    reinstall: bool = False,
    reinstall_reason: str = "",
    verbose: bool = False,
) -> None:
    """High-level CLI entry point for installing an app by name.

    This is the Python equivalent of ``koopa install <name>``.

    Parameters
    ----------
    name : str
        Application name.
    reinstall : bool, optional
        If True, force a reinstall even if already installed.
    reinstall_reason : str, optional
        Human-readable reason for the reinstall, shown in progress output.
    verbose : bool, optional
        If True, run the install with verbose build output.
    """
    acquired = _acquire_install_lock()
    try:
        config = InstallConfig(
            name=name,
            reinstall=reinstall,
            reinstall_reason=reinstall_reason,
            verbose=verbose,
            binary=_can_install_binary(),
            push=_can_push_binary(),
            passthrough_args=_build_passthrough_args(name),
        )
        install_app(config)
    finally:
        if acquired:
            _release_install_lock()

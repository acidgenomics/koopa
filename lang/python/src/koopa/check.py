"""System check functions."""

import os
import shutil
import subprocess
from os.path import basename, isdir, isfile, islink, join, realpath

from koopa.app import extract_app_deps, installed_apps
from koopa.io import app_version, import_app_json
from koopa.prefix import (
    bash_completions_prefix,
    bootstrap_prefix,
    fish_completions_prefix,
    koopa_prefix,
    opt_prefix,
    zsh_completions_prefix,
)


def _short_ver(version: str) -> str:
    """Shorten a 40-char git SHA to its 7-char short form; otherwise unchanged.

    Parameters
    ----------
    version : str
        Version string or git SHA to shorten.

    Returns
    -------
    str
        The first 7 characters of *version* if it is a 40-char SHA,
        otherwise *version* unchanged.
    """
    if len(version) == 40:
        return version[:7]
    return version


def _installed_dep_state(
    opt_dir: str,
    dep: str,
    cache: dict[str, tuple[str, int] | None],
) -> tuple[str, int] | None:
    """Return (version, revision) for *dep* as actually linked under opt/.

    Results are memoized in *cache* since a single sweep re-checks the same
    dep across many dependents.

    Parameters
    ----------
    opt_dir : str
        Path to the koopa opt/ prefix containing app symlinks.
    dep : str
        Name of the dependency app to look up.
    cache : dict[str, tuple[str, int] | None]
        Memoization cache mapping dependency name to its resolved state.

    Returns
    -------
    tuple[str, int] | None
        The (version, revision) of *dep* as linked under opt/, or ``None``
        when *dep* has no live opt/ symlink.
    """
    if dep in cache:
        return cache[dep]
    path = join(opt_dir, dep)
    state = None
    if islink(path):
        target = realpath(path)
        if isdir(target):
            version = basename(target)
            revision = 0
            rev_file = join(target, ".install", "revision")
            if isfile(rev_file):
                try:
                    with open(rev_file) as f:
                        revision = int(f.read().strip() or "0")
                except ValueError, OSError:
                    revision = 0
            state = (version, revision)
    cache[dep] = state
    return state


def _installed_dep_date(opt_dir: str, dep: str, cache: dict[str, str]) -> str:
    """Return the recorded install date of *dep* as linked under opt/.

    Parameters
    ----------
    opt_dir : str
        Path to the koopa opt/ prefix containing app symlinks.
    dep : str
        Name of the dependency app to look up.
    cache : dict[str, str]
        Memoization cache mapping dependency name to its install date.

    Returns
    -------
    str
        The ``date`` field of the dep's ``.install/info.json`` (UTC,
        ``YYYY-MM-DD HH:MM:SS``, so dates compare as strings), or an empty
        string when it is not recorded.
    """
    if dep in cache:
        return cache[dep]
    import json

    date = ""
    try:
        with open(join(opt_dir, dep, ".install", "info.json")) as f:
            value = json.load(f).get("date", "")
        date = value if isinstance(value, str) else ""
    except OSError, ValueError:
        date = ""
    cache[dep] = date
    return date


def _iter_installed_app_issues() -> list[tuple[str, str, bool]]:  # noqa: C901, PLR0912, PLR0915
    """Return ``(app_name, reason, actionable)`` for each installed app issue.

    *actionable* is True when the issue can be fixed by reinstalling the app
    (version mismatch, broken symlink).  Unsupported or removed apps are not
    actionable.

    Returns
    -------
    list[tuple[str, str, bool]]
        One tuple per issue found: the app name, a human-readable reason, and
        whether the issue is actionable via reinstall.
    """
    from koopa.prefix import bin_prefix, man1_prefix
    from koopa.venv_rebuild import can_preserve_python_venv

    opt_dir = opt_prefix()
    bin_dir = bin_prefix()
    man1_dir = man1_prefix()
    json_data = import_app_json()
    names = installed_apps()
    issues: list[tuple[str, str, bool]] = []
    dep_state_cache: dict[str, tuple[str, int] | None] = {}
    dep_date_cache: dict[str, str] = {}
    from koopa.system import os_id

    current_os = os_id()
    for name in names:
        if name not in json_data:
            issues.append((name, "unsupported app", False))
            continue
        entry = json_data[name]
        if entry.get("alias_of"):
            target = entry["alias_of"]
            if target in json_data:
                entry = json_data[target]
                name = target  # noqa: PLW2901
            else:
                issues.append(
                    (name, f"alias target '{target}' not found", False),
                )
                continue
        supported = entry.get("supported", {})
        if current_os in supported and not supported[current_os]:
            issues.append((name, f"not supported on {current_os}", False))
            continue
        path = join(opt_dir, name)
        if not islink(path):
            issues.append((name, f"not linked at {path}", True))
            continue
        path = realpath(path)
        if not isdir(path):
            issues.append(
                (name, f"not a directory at {path}", True),
            )
            continue
        assert isdir(path)
        linked_ver = basename(path)
        if json_data[name].get("removed"):
            issues.append((name, "removed app", False))
            continue
        current_ver = app_version(json_data[name], current_os)
        if len(current_ver) == 40:
            current_ver = current_ver[:7]
        if linked_ver != current_ver:
            issues.append(
                (name, f"{linked_ver} -> {current_ver}", True),
            )
            continue
        expected_rev = entry.get("revision", 0)
        if expected_rev > 0:
            rev_file = join(path, ".install", "revision")
            installed_rev = 0
            if isfile(rev_file):
                try:
                    with open(rev_file) as f:
                        installed_rev = int(f.read().strip() or "0")
                except ValueError, OSError:
                    # Treat unreadable/invalid revision metadata as unknown (0).
                    # The mismatch check below will flag this app as actionable.
                    installed_rev = 0
            if installed_rev != expected_rev:
                issues.append(
                    (name, f"revision {installed_rev} -> {expected_rev}", True),
                )
                continue
        # Check if any dependency has been revised or rebuilt at a different
        # version since this app was installed. Compares against what is
        # actually installed under opt/, not app.json's target — otherwise a
        # `git pull` that bumps a dep's app.json entry flags every dependent
        # as stale before the dep itself has been rebuilt.
        # Skip isolated environments (e.g. conda-package apps) where the
        # installer tool updating doesn't break the installed app.
        info_file = join(path, ".install", "info.json")
        installer = entry.get("installer", "")
        if isfile(info_file):
            import json as _json_mod

            try:
                with open(info_file) as _f:
                    _info = _json_mod.load(_f)
            except ValueError, OSError:
                _info = {}
            recorded_dep_revs = _info.get("dep_revisions", {})
            # Prefer the dep list actually resolved at install time (recorded in
            # info.json) over re-resolving app.json's dependency dict now. A
            # firewall_linux/firewall_macos/default split resolves differently
            # depending on KOOPA_BUILDER and firewall state, so re-resolving it in
            # whatever environment this check happens to run in can invent a
            # dependency the app never actually linked against, flagging it stale
            # for no real reason (e.g. a plain-shell reinstall re-checked from a
            # builder shell). Fall back to live re-resolution only for installs
            # that predate this field.
            app_deps = _info.get("dependencies")
            if not isinstance(app_deps, list):
                app_deps = entry.get("dependencies", [])
                if isinstance(app_deps, dict):
                    from koopa.app import _resolve_dep_dict

                    app_deps = _resolve_dep_dict(app_deps, {"os_id": current_os})
            stale_dep = False
            for dep in app_deps:
                if installer.startswith(dep) and installer != "python-package":
                    continue
                resolved_dep = dep
                dep_entry = json_data.get(dep, {})
                if isinstance(dep_entry, dict) and dep_entry.get("alias_of"):
                    resolved_dep = dep_entry["alias_of"]
                state = _installed_dep_state(opt_dir, resolved_dep, dep_state_cache)
                if state is None:
                    # Dep isn't linked in opt/ at all; that's reported
                    # separately by _apps_with_missing_runtime_deps().
                    continue
                _current_ver, current_rev = state
                recorded_rev = recorded_dep_revs.get(resolved_dep, 0)
                if current_rev > recorded_rev:
                    issues.append(
                        (
                            name,
                            f"dependency {resolved_dep} revised: {recorded_rev} -> {current_rev}",
                            True,
                        ),
                    )
                    stale_dep = True
                    break
            if not stale_dep:
                recorded_dep_vers = _info.get("dep_versions", {})
                if recorded_dep_vers or installer == "python-package":
                    for dep in app_deps:
                        if installer.startswith(dep) and installer != "python-package":
                            continue
                        resolved_dep = dep
                        dep_entry = json_data.get(dep, {})
                        if isinstance(dep_entry, dict) and dep_entry.get("alias_of"):
                            resolved_dep = dep_entry["alias_of"]
                        state = _installed_dep_state(opt_dir, resolved_dep, dep_state_cache)
                        if state is None:
                            continue
                        current_ver, _current_rev = state
                        recorded_ver = recorded_dep_vers.get(resolved_dep, "")
                        if (
                            installer == "python-package"
                            and resolved_dep.startswith("python3.")
                            and not recorded_ver
                        ):
                            issues.append(
                                (
                                    name,
                                    "no recorded install-time version for "
                                    f"dependency {resolved_dep}",
                                    True,
                                ),
                            )
                            stale_dep = True
                            break
                        if (
                            recorded_ver
                            and current_ver
                            and _short_ver(recorded_ver) != _short_ver(current_ver)
                        ):
                            issues.append(
                                (
                                    name,
                                    f"dependency {resolved_dep} version"
                                    f" changed: {recorded_ver} -> {current_ver}",
                                    True,
                                ),
                            )
                            stale_dep = True
                            break
            if not stale_dep:
                # A dep rebuilt at the same version and revision (for example
                # libxml2 relinked against a new zlib) changes neither field
                # above, but its install date moves past this app's.
                own_date = _info.get("date", "")
                for dep in app_deps if own_date else []:
                    if installer.startswith(dep) and installer != "python-package":
                        continue
                    resolved_dep = dep
                    dep_entry = json_data.get(dep, {})
                    if isinstance(dep_entry, dict) and dep_entry.get("alias_of"):
                        resolved_dep = dep_entry["alias_of"]
                    dep_date = _installed_dep_date(opt_dir, resolved_dep, dep_date_cache)
                    if dep_date > own_date:
                        if can_preserve_python_venv(name, resolved_dep, json_data):
                            continue
                        issues.append(
                            (name, f"dependency {resolved_dep} rebuilt after this install", True),
                        )
                        stale_dep = True
                        break
            if stale_dep:
                continue
        expected_bins = entry.get("bin", [])
        if expected_bins and not installer.startswith(
            ("conda-package", "node-package", "perl-package", "python-package", "ruby-package")
        ):
            from koopa.build import _extract_rpath

            broken_rpath = False
            for b in expected_bins:
                bin_path = join(path, "bin", b)
                if not isfile(bin_path):
                    continue
                rpath_dirs = _extract_rpath(bin_path)
                missing = [d for d in rpath_dirs if not isdir(d)]
                if missing:
                    issues.append(
                        (name, f"broken RPATH: {missing[0]}", True),
                    )
                    broken_rpath = True
                    break
            if broken_rpath:
                continue
        broken_bin = False
        for b in expected_bins:
            link = join(bin_dir, b)
            if islink(link) and not os.path.exists(link):
                issues.append(
                    (name, f"broken bin symlink: {b}", True),
                )
                broken_bin = True
                break
        if broken_bin:
            continue
        expected_man1 = entry.get("man1", [])
        for m in expected_man1:
            link = join(man1_dir, m)
            if islink(link) and not os.path.exists(link):
                issues.append(
                    (name, f"broken man1 symlink: {m}", True),
                )
                break
        # Check for missing shell completion symlinks (bash, fish, zsh).
        from koopa.install import (
            _find_bash_completion_files,
            _find_fish_completion_files,
            _find_zsh_completion_files,
        )

        for find_fn, central_dir, shell in (
            (_find_bash_completion_files, bash_completions_prefix(), "bash"),
            (_find_fish_completion_files, fish_completions_prefix(), "fish"),
            (_find_zsh_completion_files, zsh_completions_prefix(), "zsh"),
        ):
            for _source, completion_name in find_fn(path):
                link = join(central_dir, completion_name)
                if not islink(link) or not os.path.exists(link):
                    issues.append(
                        (
                            name,
                            f"missing {shell} completion: {completion_name}",
                            True,
                        ),
                    )
                    break
    return issues


def outdated_apps() -> list[str]:
    """Return names of installed apps that need updating.

    Returns
    -------
    list[str]
        Names of installed apps with an actionable issue (version mismatch,
        broken symlink, stale dependency, etc.).
    """
    return [name for name, _reason, actionable in _iter_installed_app_issues() if actionable]


def outdated_apps_with_reasons() -> list[tuple[str, str]]:
    """Return (name, reason) for installed apps that need updating.

    Returns
    -------
    list[tuple[str, str]]
        The app name paired with a human-readable reason it needs updating.
    """
    return [
        (name, reason) for name, reason, actionable in _iter_installed_app_issues() if actionable
    ]


def unsupported_apps() -> list[str]:
    """Return names of installed apps no longer in app.json or marked removed.

    Returns
    -------
    list[str]
        Names of installed apps whose issue is not actionable via reinstall
        (unsupported, removed, or missing from app.json).
    """
    return [name for name, _reason, actionable in _iter_installed_app_issues() if not actionable]


def check_installed_apps() -> bool:
    """Check system integrity.

    Returns
    -------
    bool
        True if no installed app issues were found, False otherwise.
    """
    from koopa.install import _stale_update_plan

    issues = _iter_installed_app_issues()
    for name, reason, _actionable in issues:
        print(f"{name}: {reason}")
    reported = {name for name, _reason, _actionable in issues}
    broken = set(broken_app_installs())
    plan, _dep_map, _stale_names = _stale_update_plan()
    for name, reason in sorted(plan):
        default_reported = reason == "not installed" and not islink(join(opt_prefix(), name))
        if name not in reported and name not in broken and not default_reported:
            print(f"{name}: {reason}")
    return not issues and not plan


def _iter_broken_app_installs() -> list[tuple[str, str]]:
    """Return ``(app_name, reason)`` for each broken app install.

    Returns
    -------
    list[tuple[str, str]]
        The app name paired with a human-readable reason its install is
        broken or incomplete.
    """
    from koopa.prefix import app_prefix as get_app_prefix

    app_dir = get_app_prefix()
    opt_dir = opt_prefix()
    issues: list[tuple[str, str]] = []
    if not isdir(app_dir):
        return issues
    for name in sorted(os.listdir(app_dir)):
        app_path = join(app_dir, name)
        if not isdir(app_path):
            continue
        opt_link = join(opt_dir, name)
        if islink(opt_link) and isdir(realpath(opt_link)):
            linked_path = realpath(opt_link)
            if not isfile(join(linked_path, ".install", "info.json")):
                issues.append(
                    (name, "failed install (empty .install directory)"),
                )
            continue
        versions = [v for v in os.listdir(app_path) if isdir(join(app_path, v))]
        if not versions:
            issues.append((name, "failed install (empty app directory)"))
            continue
        for ver in versions:
            ver_path = join(app_path, ver)
            if isdir(join(ver_path, ".install")):
                if not isfile(join(ver_path, ".install", "info.json")):
                    issues.append(
                        (name, f"failed install at {ver} (empty .install directory)"),
                    )
                else:
                    issues.append(
                        (name, f"{ver} installed but not linked in opt"),
                    )
            else:
                issues.append(
                    (name, f"failed install at {ver} (no .install marker)"),
                )
    return issues


def broken_app_installs() -> list[str]:
    """Return names of apps with broken or incomplete installs.

    Returns
    -------
    list[str]
        Deduplicated names of apps with a broken or incomplete install.
    """
    return list(dict.fromkeys(name for name, _reason in _iter_broken_app_installs()))


def check_broken_app_installs() -> bool:
    """Check for broken app installs.

    Scans app prefix for directories that have no corresponding opt symlink,
    indicating a failed or incomplete install. Reports empty version
    directories that should be cleaned up.

    Skips apps already reported by check_installed_apps to avoid duplicates.

    Returns
    -------
    bool
        True if no broken app installs were found, False otherwise.
    """
    already_reported = {name for name, _r, a in _iter_installed_app_issues() if a}
    issues = [(n, r) for n, r in _iter_broken_app_installs() if n not in already_reported]
    for name, reason in issues:
        print(f"{name}: {reason}")
    return not issues


def check_circular_deps() -> list:
    """Check for circular dependencies in app.json.

    Returns
    -------
    list
        A list of cycles, where each cycle is a list of package names
        forming the loop (e.g. ["curl", "zstd", "cmake", "curl"]).
    """
    json_data = import_app_json()
    names = list(json_data.keys())
    graph = {}
    for name in names:
        try:
            deps = extract_app_deps(name=name, json_data=json_data)
        except NameError:
            deps = []
        graph[name] = deps
    cycles = []
    white = set(names)
    gray = set()
    black = set()

    def _dfs(node: str, path: list) -> None:
        white.discard(node)
        gray.add(node)
        path.append(node)
        for dep in graph.get(node, []):
            if dep in gray:
                cycle_start = path.index(dep)
                cycles.append([*path[cycle_start:], dep])
            elif dep in white:
                _dfs(dep, path)
        path.pop()
        gray.discard(node)
        black.add(node)

    for name in names:
        if name in white:
            _dfs(name, [])
    return cycles


def check_bootstrap_version() -> bool:
    """Check if bootstrap installation is current.

    Compares the installed bootstrap VERSION file against the expected
    version defined in 'etc/koopa/bootstrap-version.txt'.

    Returns
    -------
    bool
        True if versions match or bootstrap is not installed, False otherwise.
    """
    bp = bootstrap_prefix()
    kp = koopa_prefix()
    expected_version_file = join(kp, "etc", "koopa", "bootstrap-version.txt")
    installed_version_file = join(bp, "VERSION")
    if not isfile(expected_version_file):
        return True
    if not isdir(bp):
        return True
    if not isfile(installed_version_file):
        return False
    with open(expected_version_file) as fh:
        expected_version = fh.read().strip()
    with open(installed_version_file) as fh:
        installed_version = fh.read().strip()
    return installed_version == expected_version


def check_venv_version() -> bool:
    """Check if venv installation is current.

    Compares the installed venv VERSION file against the expected
    version defined in 'etc/koopa/venv-version.txt'.

    Returns
    -------
    bool
        True if versions match or venv is not installed, False otherwise.
    """
    kp = koopa_prefix()
    expected_version_file = join(kp, "etc", "koopa", "venv-version.txt")
    venv_dir = join(kp, ".venv")
    installed_version_file = join(venv_dir, "VERSION")
    if not isfile(expected_version_file):
        return True
    if not isdir(venv_dir):
        return True
    if not isfile(installed_version_file):
        return False
    with open(expected_version_file) as fh:
        expected_version = fh.read().strip()
    with open(installed_version_file) as fh:
        installed_version = fh.read().strip()
    if installed_version != expected_version:
        print(f"Venv is out of date ({installed_version} != {expected_version})")
        return False
    return True


def _version_tuple(version: str) -> tuple[int, ...]:
    """Parse a version string into a tuple of integers for comparison.

    Parameters
    ----------
    version : str
        Dot-separated version string (e.g. ``"3.12.1"``).

    Returns
    -------
    tuple[int, ...]
        The leading dot-separated numeric components of *version*, parsed
        as integers. Parsing stops at the first non-numeric component.
    """
    parts = []
    for part in version.split("."):
        try:
            parts.append(int(part))
        except ValueError:
            break
    return tuple(parts)


def _get_version(path: str) -> str:
    """Get version string from a binary.

    Parameters
    ----------
    path : str
        Path to the executable to query with ``--version``.

    Returns
    -------
    str
        The extracted version string, or an empty string if the binary
        could not be run or returned a nonzero exit status.
    """
    from koopa.version import extract_version

    try:
        result = subprocess.run(
            [path, "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return ""
    if result.returncode != 0:
        return ""
    return extract_version(result.stdout or result.stderr)


def check_build_system() -> bool:
    """Check that the current environment supports building from source.

    Returns
    -------
    bool
        True if all required build tools and minimum versions are present.
    """
    from koopa.system import is_linux, is_macos

    ok = True
    if is_macos():
        try:
            result = subprocess.run(
                ["xcrun", "--show-sdk-path"],
                capture_output=True,
                text=True,
                check=False,
            )
            sdk_prefix = result.stdout.strip()
        except FileNotFoundError:
            sdk_prefix = ""
        if not sdk_prefix or not isdir(sdk_prefix):
            from koopa.alert import stop

            stop("Xcode CLT not installed. Run 'xcode-select --install' to resolve.")
    required = {
        "cc": "cc",
        "git": "git",
        "ld": "ld",
        "make": "make",
        "perl": "perl",
        "python": "python3",
    }
    min_versions: dict[str, str] = {
        "git": "1.8",
        "make": "3.8",
        "perl": "5.16",
        "python": "3.6",
    }
    if is_macos():
        min_versions["cc"] = "14.0"
    elif is_linux():
        min_versions["cc"] = "7.0"
    for key, cmd in required.items():
        path = shutil.which(cmd)
        if path is None:
            from koopa.alert import stop

            stop(f"'{cmd}' is not installed.")
        if key == "ld":
            continue
        assert path is not None
        version = _get_version(path)
        if not version:
            continue
        min_ver = min_versions.get(key)
        if min_ver is None:
            continue
        if _version_tuple(version) < _version_tuple(min_ver):
            from koopa.alert import stop

            stop(f"Unsupported {key}: {path} ({version} < {min_ver}).")
    return ok


def check_disk(path: str = "/") -> bool:
    """Check disk usage at a path.

    Parameters
    ----------
    path : str, optional
        Filesystem path to check disk usage for.

    Returns
    -------
    bool
        True if disk usage at *path* is 90% or below, False otherwise.
    """
    from koopa.disk import disk_pct_used

    pct = disk_pct_used(path)
    if pct > 90:
        from koopa.alert import warn

        warn(f"Disk usage at '{path}' is {pct:.0f}%. Free up disk space on '{path}'.")
        return False
    return True


def check_system_r() -> bool:
    """Check if system R is current.

    Returns
    -------
    bool
        True if system R is current, not installed, or the platform is not
        checked; False if an installed system R is out of date.
    """
    from koopa.system import is_admin, is_debian_like, is_macos
    from koopa.version import extract_version

    json_data = import_app_json()
    expected = json_data.get("r", {}).get("version", "")
    if not expected:
        return True
    if is_macos():
        r_bins = (
            "/usr/local/bin/R",
            "/Library/Frameworks/R.framework/Resources/bin/R",
        )
    elif is_debian_like():
        if not is_admin():
            return True
        r_bins = (
            "/usr/bin/R",
            "/usr/local/bin/R",
        )
    else:
        return True
    ok = True
    seen: set[str] = set()
    for r_bin in r_bins:
        if not os.path.isfile(r_bin) or not os.access(r_bin, os.X_OK):
            continue
        real = os.path.realpath(r_bin)
        if real in seen:
            continue
        seen.add(real)
        try:
            result = subprocess.run(
                [r_bin, "--version"],
                capture_output=True,
                text=True,
                check=False,
            )
            installed = extract_version(result.stdout or result.stderr)
        except OSError:
            continue
        if installed and installed != expected:
            from koopa.alert import warn

            warn(f"System R is out of date at '{r_bin}': {installed} != {expected}.")
            ok = False
    return ok


def check_macos_system_python() -> bool:
    """Check if system Python is current on macOS.

    Returns
    -------
    bool
        True if system Python is current, not installed, or its minor
        version differs from the expected release; False if it is out of
        date within the same minor version.
    """
    from koopa.version import extract_version, major_minor_version

    json_data = import_app_json()
    py_keys = sorted(
        (k for k in json_data if k.startswith("python3.")),
        reverse=True,
    )
    if not py_keys:
        return True
    latest_key = py_keys[0]
    expected = json_data[latest_key].get("version", "")
    if not expected:
        return True
    ok = True
    seen: set[str] = set()
    for python_bin in (
        "/usr/local/bin/python3",
        "/Library/Frameworks/Python.framework/Versions/Current/bin/python3",
    ):
        if not os.path.isfile(python_bin) or not os.access(python_bin, os.X_OK):
            continue
        real = os.path.realpath(python_bin)
        if real in seen:
            continue
        seen.add(real)
        try:
            result = subprocess.run(
                [python_bin, "--version"],
                capture_output=True,
                text=True,
                check=False,
            )
            installed = extract_version(result.stdout or result.stderr)
        except OSError:
            continue
        if not installed:
            continue
        inst_mm = major_minor_version(installed)
        exp_mm = major_minor_version(expected)
        if inst_mm != exp_mm:
            continue
        if installed != expected:
            from koopa.alert import warn

            warn(f"System Python is out of date at '{python_bin}': {installed} != {expected}.")
            ok = False
    return ok


def _macos_xcode_clt_sdk_current() -> bool | None:
    """Check whether the installed CLT SDK is current.

    Returns
    -------
    bool | None
        ``True`` if current, ``False`` if out of date (already warned), or
        ``None`` if no SDK data is available to compare.
    """
    import json
    import platform

    sdk_settings = "/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk/SDKSettings.json"
    if not isfile(sdk_settings):
        return None
    try:
        with open(sdk_settings) as f:
            data = json.load(f)
    except OSError, json.JSONDecodeError:
        return None
    sdk_version = data.get("Version", "")
    if not sdk_version:
        return None
    macos_version = platform.mac_ver()[0]
    if not macos_version:
        return None
    sdk_major = _version_tuple(sdk_version)[:1]
    os_major = _version_tuple(macos_version)[:1]
    if sdk_major < os_major:
        from koopa.alert import warn

        warn(
            f"Xcode CLT SDK is out of date ({sdk_version})"
            f" for macOS {macos_version}."
            " Run 'xcode-select --install' to update."
        )
        return False
    return True


def _macos_xcode_clt_installed() -> bool:
    """Check whether a CLT package identifier is installed via `pkgutil`/`xcode-select`.

    Returns
    -------
    bool
        True if a Command Line Tools package identifier or path is
        detected, False otherwise.
    """
    import re
    import subprocess

    try:
        # Check for an installed CLT package identifier.
        pkg = subprocess.run(
            ["/usr/sbin/pkgutil", "--pkg-info", "com.apple.pkg.CLTools_Executables"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except FileNotFoundError, subprocess.TimeoutExpired:
        pkg = None
    if pkg and pkg.returncode == 0 and pkg.stdout:
        # pkgutil output contains a 'version: ' line when installed.
        return re.search(r"version:\s*(\S+)", pkg.stdout) is not None
    # Fallback: xcode-select -p returns a path when either Xcode or CLT installed.
    try:
        xs = subprocess.run(
            ["/usr/bin/xcode-select", "-p"],
            capture_output=True,
            text=True,
            check=False,
            timeout=3,
        )
    except FileNotFoundError, subprocess.TimeoutExpired:
        return False
    return xs.returncode == 0 and bool(xs.stdout.strip())


def _macos_xcode_clt_update_available() -> bool:
    """Check whether `softwareupdate` reports an available CLT update.

    By default skip the slow `softwareupdate --list` query to avoid delaying
    `koopa system check`. Only run it when explicitly opted in via the
    environment variable `KOOPA_ALLOW_MACOS_SOFTWARE_UPDATE=1`.

    Returns
    -------
    bool
        True if `softwareupdate --list` reports an available Command Line
        Tools update, False otherwise (including when the check is skipped).
    """
    import re
    import subprocess

    if os.environ.get("KOOPA_ALLOW_MACOS_SOFTWARE_UPDATE") != "1":
        return False
    try:
        sw = subprocess.run(
            ["/usr/sbin/softwareupdate", "--list"],
            capture_output=True,
            text=True,
            check=False,
            timeout=3,
        )
        su_out = (sw.stdout or "") + "\n" + (sw.stderr or "")
    except FileNotFoundError, subprocess.TimeoutExpired:
        su_out = ""
    return bool(su_out) and bool(
        re.search(
            r"command line tools|command-line tools|CLTools|Command Line Tools for Xcode",
            su_out,
            re.IGNORECASE,
        )
    )


def check_macos_xcode_clt() -> bool:
    """Check if Xcode Command Line Tools SDK is current on macOS.

    Returns
    -------
    bool
        True if the CLT SDK is current, installed, and no update is
        pending; False otherwise.
    """
    sdk_current = _macos_xcode_clt_sdk_current()
    if sdk_current is False:
        return False
    if sdk_current is None:
        return True
    # Additional checks: detect whether CLT are missing or whether
    # softwareupdate reports an available CLT update. Some macOS
    # prompts offer a newer CLT package even when the SDK file exists,
    # so consult `pkgutil`/`xcode-select` and `softwareupdate` too.
    if _macos_xcode_clt_update_available():
        from koopa.alert import warn

        warn(
            "A Command Line Tools update is available via Software Update."
            " Run 'softwareupdate --list' or 'xcode-select --install' to update."
        )
        return False
    if not _macos_xcode_clt_installed():
        from koopa.alert import warn

        warn("Xcode Command Line Tools not detected. Install with 'xcode-select --install'.")
        return False
    return True


def check_macos_icloud_drive() -> bool:
    """Check iCloud Drive Desktop & Documents sync is enabled on macOS.

    Returns
    -------
    bool
        True if iCloud Drive is disabled or Desktop & Documents sync is
        enabled; False if iCloud Drive is enabled but sync is disabled.
    """
    import subprocess

    def _read_bool(key: str) -> int | None:
        result = subprocess.run(
            ["defaults", "read", "com.apple.finder", key],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return None
        try:
            return int(result.stdout.strip())
        except ValueError:
            return None

    enabled = _read_bool("FXICloudDriveEnabled")
    if not enabled:
        return True
    desktop = _read_bool("FXICloudDriveDesktop")
    documents = _read_bool("FXICloudDriveDocuments")
    if desktop == 0 or documents == 0:
        from koopa.alert import warn

        warn(
            "iCloud Drive Desktop & Documents sync is disabled."
            " Re-enable in System Settings > Apple ID > iCloud > iCloud Drive."
        )
        return False
    return True


def check_broken_symlinks() -> bool:
    """Check for broken symlinks in bin, opt, and man1 directories.

    Returns
    -------
    bool
        True if no broken symlinks were found, False otherwise.
    """
    from koopa.file_ops import find_broken_symlinks
    from koopa.prefix import bin_prefix, man1_prefix, opt_prefix

    counts: dict[str, int] = {}
    for prefix in (bin_prefix(), opt_prefix(), man1_prefix()):
        if not isdir(prefix):
            continue
        broken = find_broken_symlinks(prefix)
        if broken:
            label = basename(prefix)
            counts[label] = counts.get(label, 0) + len(broken)
    if not counts:
        return True
    parts = [f"{n} in {d}/" for d, n in counts.items()]
    print(f"broken symlinks: {', '.join(parts)}")
    return False


def prune_broken_symlinks() -> None:
    """Remove broken symlinks from bin, opt, and man1 directories."""
    from koopa.file_ops import delete_broken_symlinks
    from koopa.prefix import bin_prefix, man1_prefix, opt_prefix

    for prefix in (bin_prefix(), opt_prefix(), man1_prefix()):
        if not isdir(prefix):
            continue
        delete_broken_symlinks(prefix)


def _print_update_plan() -> None:
    """Print the full list of apps that 'koopa update' will install."""
    from koopa.app import stale_revdep_closure

    outdated = outdated_apps_with_reasons()
    broken = broken_app_installs()
    seen: dict[str, str] = {}
    for app, reason in outdated:
        if app not in seen:
            seen[app] = reason
    for app in broken:
        if app not in seen:
            seen[app] = "broken install"
    if not seen:
        return
    direct = set(seen)
    for rd, triggers in stale_revdep_closure(list(seen)).items():
        label = "dependency" if len(triggers) == 1 else "dependencies"
        seen[rd] = f"{label} {', '.join(triggers)} rebuilt"
    revdeps = sorted(set(seen) - direct)
    apps = sorted(seen)
    if revdeps:
        print(
            f"Update will install {len(apps)} apps"
            f" ({len(direct)} outdated + {len(revdeps)} reverse deps):"
            f" {', '.join(apps)}."
        )
    else:
        print(f"Update will install {len(apps)} apps: {', '.join(apps)}.")


def check_missing_default_apps() -> bool:
    """Check whether all default apps are installed.

    Returns
    -------
    bool
        True if every default app is installed, False otherwise.
    """
    from koopa.app import shared_apps

    opt = opt_prefix()
    app_names = shared_apps(mode="default")
    missing = [a for a in app_names if not os.path.islink(os.path.join(opt, a))]
    if not missing:
        return True
    n = len(missing)
    label = "app" if n == 1 else "apps"
    print(f"{n} default {label} not installed: {', '.join(missing)}.")
    return False


def check_dracula_pro_layout() -> bool:
    """Check whether an installed Dracula Pro bundle uses a supported file layout.

    Returns
    -------
    bool
        True if no Dracula Pro version is on record, or the installed
        version meets koopa's minimum. False if an older, unsupported
        version is installed.
    """
    from koopa.dracula_pro import installed_version, is_outdated_layout, required_version

    if not is_outdated_layout():
        return True
    print(
        f"Dracula Pro {installed_version()} is installed; koopa's theme "
        f"support requires {required_version()} or newer. Download the "
        "current bundle from your Gumroad library, then run "
        "'koopa app dracula-pro install --zip <path>'."
    )
    return False


def check_tmux_server_stale() -> bool:
    """Check whether the running tmux server predates the on-disk bundled binary.

    Emits a warning with the kill-server remedy when stale.

    Returns
    -------
    bool
        True when the server is current or absent, False when stale.
    """
    from koopa.tmux import warn_tmux_stale

    return warn_tmux_stale()


def check_system(*, include_disk: bool = True) -> bool:
    """Run all system checks.

    Parameters
    ----------
    include_disk : bool, optional
        Whether to include the disk-space advisory check.

    Returns
    -------
    bool
        True if every system check passed, False if any check failed.
    """
    from koopa.alert import alert_note, alert_success
    from koopa.system import is_debian_like, is_macos

    needs_update = False
    needs_system_update = False
    needs_disk_space = False
    needs_tmux_restart = False
    needs_dracula_pro_update = False
    check_build_system()
    if not check_bootstrap_version():
        needs_update = True
    if not check_venv_version():
        needs_update = True
    if not check_installed_apps():
        needs_update = True
    if not check_broken_app_installs():
        needs_update = True
    if not check_broken_symlinks():
        needs_update = True
    if not check_missing_default_apps():
        needs_update = True
    if include_disk and not check_disk("/"):
        needs_disk_space = True
    if not check_tmux_server_stale():
        needs_tmux_restart = True
    if not check_dracula_pro_layout():
        needs_dracula_pro_update = True
    if (is_macos() or is_debian_like()) and not check_system_r():
        needs_system_update = True
    if is_macos():
        if not check_macos_system_python():
            needs_system_update = True
        if not check_macos_xcode_clt():
            needs_system_update = True
        # iCloud Drive Desktop & Documents sync is not a reliable system check for
        # our macOS environment, so do not fail `koopa system check` on this.
    if (
        needs_update
        or needs_system_update
        or needs_disk_space
        or needs_tmux_restart
        or needs_dracula_pro_update
    ):
        if needs_update:
            alert_note("Run 'koopa sync' to resolve local installation issues.")
        if needs_system_update:
            alert_note("Run 'koopa update system' to resolve system application issues.")
        return False
    alert_success("System passed all checks.")
    return True

"""Upstream version checking for apps in app.json."""

import base64
import importlib
import inspect
import json
import netrc
import os
import re
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from koopa.installers import PIP_VERSIONED_INSTALLERS, PYTHON_INSTALLERS
from koopa.io import export_app_json, import_app_json
from koopa.prefix import koopa_prefix
from koopa.version import PRERELEASE_MARKERS, sanitize_version
from koopa.xdg import xdg_cache_home


@dataclass
class VersionCheckResult:
    """Result of checking one app's upstream version."""

    name: str
    current_version: str
    latest_version: str | None
    source: str
    error: str | None = None

    @property
    def is_outdated(self) -> bool:
        """Return whether the latest upstream version is newer than the current pinned version.

        Returns
        -------
        bool
            True if the latest version is newer than the current pinned version.
        """
        if self.latest_version is None or self.current_version == self.latest_version:
            return False
        if re.match(r"^[0-9a-f]{40}$", self.latest_version):
            return self.latest_version != self.current_version
        try:
            cur = _version_key(sanitize_version(self.current_version))
            lat = _version_key(sanitize_version(self.latest_version))
            return lat > cur
        except ValueError, AttributeError:
            return self.current_version != self.latest_version

    @property
    def is_pinned_too_high(self) -> bool:
        """Return whether the pinned version is higher than the latest stable upstream.

        Returns
        -------
        bool
            True if the current pinned version is higher than the latest stable version.
        """
        if self.latest_version is None or self.current_version == self.latest_version:
            return False
        if re.match(r"^[0-9a-f]{40}$", self.latest_version):
            return False
        try:
            cur = _version_key(sanitize_version(self.current_version))
            lat = _version_key(sanitize_version(self.latest_version))
            return cur > lat
        except ValueError, AttributeError:
            return False


class _VersionCache:
    def __init__(self, ttl_hours: int = 6) -> None:
        self._ttl = ttl_hours * 3600
        cache_dir = os.path.join(xdg_cache_home(), "koopa")
        self._path = os.path.join(cache_dir, "version-check.json")
        self._data: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        try:
            with open(self._path) as f:
                self._data = json.load(f)
        except FileNotFoundError, json.JSONDecodeError, OSError:
            self._data = {}

    def get(self, name: str, source: str | None = None) -> str | None:
        entry = self._data.get(name)
        if entry is None:
            return None
        if source is not None and entry.get("source") != source:
            return None
        if time.time() - entry.get("ts", 0) > self._ttl:
            return None
        return entry.get("latest_version")

    def put(self, name: str, latest_version: str, source: str) -> None:
        self._data[name] = {
            "latest_version": latest_version,
            "source": source,
            "ts": time.time(),
        }

    def reset(self, names: list[str] | None = None) -> None:
        if names is None:
            self._data = {}
        else:
            for name in names:
                self._data.pop(name, None)

    def save(self) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        with open(self._path, "w") as f:
            json.dump(self._data, f)


class _RateLimiter:
    def __init__(self, requests_per_second: float) -> None:
        self._interval = 1.0 / requests_per_second
        self._last: float = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            gap = self._interval - (now - self._last)
            self._last = now + max(gap, 0)
        if gap > 0:
            time.sleep(gap)


def _resolve_github_token() -> str | None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token
    import shutil
    import subprocess

    if shutil.which("gh"):
        try:
            result = subprocess.run(
                ["gh", "auth", "token"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except subprocess.TimeoutExpired, OSError:
            # Public GitHub requests can proceed without a token.
            return None
    return None


_github_token: str | None = _resolve_github_token()
_rate_github = _RateLimiter(1.2)
_rate_default = _RateLimiter(5.0)
# freedesktop.org and x.org mirrors reset or refuse bursts of parallel requests.
_rate_freedesktop = _RateLimiter(1.0)
_FREEDESKTOP_HOSTS = ("freedesktop.org", "x.org")
_ca_bundle = os.environ.get("CURL_CA_BUNDLE") or os.environ.get("SSL_CERT_FILE")
if _ca_bundle and not os.path.isfile(_ca_bundle):
    _ca_bundle = None
_ssl_ctx: ssl.SSLContext | None = (
    ssl.create_default_context(cafile=_ca_bundle) if _ca_bundle else None
)
del _ca_bundle

_INSTALLER_MODULE_RE = re.compile(r"koopa\.installers\.(_\w+)")
_GITHUB_REPO_RE = re.compile(r"github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git|/|\"|\"|'|$)")
_VERSION_RE = re.compile(r"^\d[\d.\-+a-zA-Z]*$")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_PRERELEASE_RE = re.compile(
    rf"(?: (?<![a-zA-Z])(?:{PRERELEASE_MARKERS})(?![a-zA-Z]) | (?<=\d)(?:[ab])(?=\d)(?![a-zA-Z]) )",
    re.IGNORECASE | re.VERBOSE,
)


def _short_sha(version: str, length: int = 7) -> str:
    """Shorten a full-length git commit SHA for display purposes.

    Parameters
    ----------
    version : str
        Version string, which may be a full 40-character git commit SHA.
    length : int
        Number of leading characters to keep for a shortened SHA.

    Returns
    -------
    str
        The original string, or a truncated form if it is a full SHA.
    """
    if _SHA_RE.match(version):
        return version[:length]
    return version


def _version_key(version: str) -> tuple[int, ...]:
    """Parse version string into a comparable int tuple, handling trailing letters.

    Parameters
    ----------
    version : str
        Version string to parse.

    Returns
    -------
    tuple[int, ...]
        Comparable representation of the version, suitable for sorting.
    """
    nums = []
    for part in re.split(r"[.\-]", version):
        m = re.match(r"(\d+)([a-zA-Z]?)(\d*)", part)
        if m:
            nums.append(int(m.group(1)))
            if m.group(2):
                nums.append(ord(m.group(2).lower()))
            if m.group(3):
                nums.append(int(m.group(3)))
    return tuple(nums)


def _is_excluded(version: str, excluded: tuple[str, ...]) -> bool:
    """Return whether a version is on an app's ``version_exclude`` list.

    Parameters
    ----------
    version : str
        Version string to check.
    excluded : tuple[str, ...]
        App's ``version_exclude`` list from app.json.

    Returns
    -------
    bool
        True if ``version`` matches an entry in ``excluded``.
    """
    if version in excluded:
        return True
    san = sanitize_version(version)
    return any(san == sanitize_version(x) for x in excluded)


def _stale_version_exclude(info: dict[str, Any]) -> bool:
    """Return whether every excluded version is safely below the current pin.

    Parameters
    ----------
    info : dict[str, Any]
        App registry entry.

    Returns
    -------
    bool
        True only for comparable numeric versions entirely below the pin.
    """
    if info.get("alias_of") or info.get("removed", False):
        return False
    version = info.get("version")
    excluded = info.get("version_exclude")
    if not isinstance(version, str) or not isinstance(excluded, list) or not excluded:
        return False
    versions = [version, *excluded]
    if not all(
        isinstance(v, str) and re.fullmatch(r"[vV]?\d+(?:\.\d+)*", v) and not _SHA_RE.fullmatch(v)
        for v in versions
    ):
        return False
    keys = [_version_key(sanitize_version(v)) for v in versions]
    width = max(len(key) for key in keys)
    current_key, *excluded_keys = (key + (0,) * (width - len(key)) for key in keys)
    return all(key < current_key for key in excluded_keys)


def _audit_version_excludes(json_data: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Audit each app's ``version_exclude`` list against its current pin.

    Returns ``(contradictions, stale_holds)``. A contradiction is a pin that is
    itself excluded. A stale hold is an exclusion list entirely below the
    current pin, meaning the hold no longer does anything and can be removed.
    Holds with unorderable version strings are excluded from the stale-hold
    audit because their relative order cannot be determined safely.

    Parameters
    ----------
    json_data : dict[str, Any]
        Parsed app.json data, keyed by app name.

    Returns
    -------
    tuple[list[str], list[str]]
        ``(contradictions, stale_holds)`` messages, one string per finding.
    """
    contradictions: list[str] = []
    stale_holds: list[str] = []
    for app_name, info in sorted(json_data.items()):
        if info.get("alias_of") or info.get("removed", False):
            continue
        excluded = tuple(info.get("version_exclude", ()))
        version = info.get("version", "")
        if not (excluded and version):
            continue
        if _is_excluded(version, excluded):
            contradictions.append(f"{app_name}: current pin {version} is itself excluded")
            continue
        if _stale_version_exclude(info):
            stale_holds.append(
                f"{app_name}: version_exclude {list(excluded)} is below the "
                f"current pin {version}; safe to remove"
            )
    return contradictions, stale_holds


def _remove_stale_version_excludes(data: dict[str, Any]) -> list[str]:
    """Remove stale exclusion lists and return descriptions of the removals.

    Parameters
    ----------
    data : dict[str, Any]
        App registry data to update in place.

    Returns
    -------
    list[str]
        Descriptions of removed exclusion lists.
    """
    removed = []
    for name, info in sorted(data.items()):
        if _stale_version_exclude(info):
            excluded = info.pop("version_exclude")
            removed.append(f"{name}: removed stale version_exclude {excluded}")
    return removed


def _print_version_exclude_audit(contradictions: list[str], stale_holds: list[str]) -> None:
    """Print version_exclude health findings from _audit_version_excludes.

    Parameters
    ----------
    contradictions : list[str]
        Messages for pins that are themselves excluded.
    stale_holds : list[str]
        Messages for exclusion lists that no longer affect the current pin.
    """
    for msg in contradictions:
        print(f"Warning: {msg}", file=sys.stderr)
    if stale_holds:
        print(f"Stale holds ({len(stale_holds)}):", file=sys.stderr)
        for msg in stale_holds:
            print(f"  {msg}", file=sys.stderr)


def _held_message(
    app_name: str,
    current: str,
    latest: str,
    excluded: tuple[str, ...],
    gran: str | None,
) -> str | None:
    """Return a hold message if ``latest`` should not be written, else None.

    Parameters
    ----------
    app_name : str
        Application name.
    current : str
        Currently pinned version.
    latest : str
        Latest version detected upstream.
    excluded : tuple[str, ...]
        App's ``version_exclude`` list from app.json.
    gran : str | None
        App's ``version_granularity`` setting (e.g. ``"minor"``), or None.

    Returns
    -------
    str | None
        A hold message, an empty string for a silent Apache Arrow hold, or
        None if the bump should proceed.
    """
    if _is_excluded(latest, excluded):
        return f"{app_name}: {latest} available upstream; excluded, pin held at {current}"
    if gran == "minor" and not (_SHA_RE.match(latest) or _SHA_RE.match(current)):
        try:
            latest_key = _version_key(sanitize_version(latest))[:2]
            current_key = _version_key(sanitize_version(current))[:2]
        except ValueError, AttributeError:
            return None
        if latest_key == current_key:
            return (
                f"{app_name}: {latest} available upstream; not a minor bump, pin held at {current}"
            )
    return None


def _hold_reason(
    app_name: str,
    current: str,
    latest: str,
    excluded: tuple[str, ...],
    gran: str | None,
    info: dict[str, Any],
) -> str | None:
    """Return a hold message from either hold mechanism, or None if the bump should proceed.

    Combines `_held_message` (the static `version_exclude`/`version_granularity`
    holds) and `_pip_index_hold_message` (the dynamic pip-index-availability
    hold) into the single decision point that both the fresh-check and
    cache-hit code paths in `check_app_versions` call, so neither path can
    apply one hold while skipping the other.

    Parameters
    ----------
    app_name : str
        Application name.
    current : str
        Currently pinned version.
    latest : str
        Latest version detected upstream (or read from cache).
    excluded : tuple[str, ...]
        App's ``version_exclude`` list from app.json.
    gran : str | None
        App's ``version_granularity`` setting (e.g. ``"minor"``), or None.
    info : dict[str, Any]
        App's entry from app.json.

    Returns
    -------
    str | None
        A hold message, an empty string for a silent hold, or None if the bump
        should proceed.
    """
    held = _held_message(app_name, current, latest, excluded, gran)
    if held is not None:
        return held
    held = _src_url_hold_message(app_name, current, latest, info)
    if held is not None:
        return held
    held = _pip_index_hold_message(app_name, current, latest, info)
    if held is not None:
        return held
    return _github_sha_hold_message(app_name, current, latest, info)


def _is_prerelease(version: str) -> bool:
    """Return whether a version string denotes a pre-release.

    Detects explicit pre-release markers (alpha, beta, rc, dev, pre, preview,
    snapshot, nightly, canary), including glued forms such as ``1.92.0.beta1``
    and ``1.2.0alpha``. A bare single trailing letter (e.g. ``1.1.1w``,
    ``1.2.3a``) is a stable release and is intentionally not matched.

    Parameters
    ----------
    version : str
        Version string to inspect.

    Returns
    -------
    bool
        True if the version looks like a pre-release.
    """
    version = version.strip()
    if _SHA_RE.fullmatch(version):
        return False
    return bool(_PRERELEASE_RE.search(version))


def _is_retryable_network_error(exc: BaseException) -> bool:
    """Return whether a network exception is transient and worth retrying.

    Covers 5xx server errors, 429/403 rate-limit responses, and URL/connection
    errors whose underlying reason is an SSL, reset, or timeout condition.

    Parameters
    ----------
    exc : BaseException
        Exception to inspect.

    Returns
    -------
    bool
        True if the request should be retried.
    """
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500 or exc.code in (403, 429)
    if isinstance(exc, urllib.error.URLError):
        return isinstance(exc.reason, (ssl.SSLError, ConnectionResetError, TimeoutError))
    return isinstance(exc, (ssl.SSLError, ConnectionResetError, TimeoutError))


def _http_get_json(
    url: str,
    *,
    github: bool = False,
    timeout: int = 15,
    _retries: int = 2,
) -> Any:  # noqa: ANN401
    limiter = _rate_github if github else _rate_default
    limiter.wait()
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "koopa-version-checker")
    if github:
        req.add_header("Accept", "application/vnd.github+json")
        if _github_token:
            req.add_header("Authorization", f"Bearer {_github_token}")
    last_exc: ssl.SSLError | ConnectionResetError | urllib.error.URLError | TimeoutError | None = (
        None
    )
    for attempt in range(_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx) as resp:
                return json.loads(resp.read().decode())
        except (ssl.SSLError, ConnectionResetError, urllib.error.URLError, TimeoutError) as exc:
            if not _is_retryable_network_error(exc):
                raise
            last_exc = exc
            if attempt < _retries:
                time.sleep(2 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


def _is_freedesktop_url(url: str) -> bool:
    host = urllib.parse.urlparse(url).hostname or ""
    return any(host == h or host.endswith(f".{h}") for h in _FREEDESKTOP_HOSTS)


def _http_get_text(
    url: str, *, timeout: int = 15, encoding: str = "utf-8", _retries: int = 2
) -> str:
    freedesktop = _is_freedesktop_url(url)
    if freedesktop:
        _retries = max(_retries, 4)
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "koopa-version-checker")
    last_exc: (
        ssl.SSLError | ConnectionResetError | OSError | urllib.error.URLError | TimeoutError | None
    ) = None
    for attempt in range(_retries + 1):
        (_rate_freedesktop if freedesktop else _rate_default).wait()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx) as resp:
                return resp.read().decode(encoding)
        except (ssl.SSLError, ConnectionResetError, urllib.error.URLError, TimeoutError) as exc:
            transient = _is_retryable_network_error(exc) or (
                freedesktop
                and isinstance(exc, urllib.error.URLError)
                and not isinstance(exc, urllib.error.HTTPError)
            )
            if not transient:
                raise
            last_exc = exc
            if attempt < _retries:
                time.sleep(2 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


def _http_url_exists(url: str, *, timeout: int = 10) -> bool:
    req = urllib.request.Request(url, method="HEAD")
    req.add_header("User-Agent", "koopa-version-checker")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx) as resp:
            return resp.status == 200
    except urllib.error.HTTPError, urllib.error.URLError, TimeoutError:
        return False


def _http_url_missing(url: str, *, timeout: int = 10) -> bool:
    """Return whether a URL is confirmed absent, not merely unreachable.

    Parameters
    ----------
    url : str
        URL to probe with an HTTP ``HEAD`` request.
    timeout : int, optional
        Request timeout in seconds.

    Returns
    -------
    bool
        True only when the server responds with 404 or 410. A timeout,
        connection failure, or any other status returns False, since those
        do not confirm the file is absent.
    """
    req = urllib.request.Request(url, method="HEAD")
    req.add_header("User-Agent", "koopa-version-checker")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx):
            return False
    except urllib.error.HTTPError as exc:
        return exc.code in (404, 410)
    except urllib.error.URLError, TimeoutError:
        return False


# ── Individual checkers ───────────────────────────────────────────────


def _sanitize_github_tag(tag: str, repo: str) -> str:
    tag = tag.strip()
    repo_lower = repo.lower().rstrip("/")
    tag_lower = tag.lower()
    for prefix in (
        f"{repo_lower}-",
        f"{repo_lower}_",
        f"{repo_lower}",
        "release-",
        "release_",
    ):
        if tag_lower.startswith(prefix) and len(tag) > len(prefix):
            tag = tag[len(prefix) :]
            break
    tag = tag.replace("_", ".")
    return sanitize_version(tag)


def _check_github(owner: str, repo: str) -> str:
    repo = repo.rstrip("/")
    try:
        data = _http_get_json(
            f"https://api.github.com/repos/{owner}/{repo}/releases/latest",
            github=True,
        )
        tag = data["tag_name"]
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            tags = _http_get_json(
                f"https://api.github.com/repos/{owner}/{repo}/tags?per_page=1",
                github=True,
            )
            if not tags:
                raise
            tag = tags[0]["name"]
        else:
            raise
    return _sanitize_github_tag(tag, repo)


def _check_codeberg(owner: str, repo: str) -> str:
    data = _http_get_json(f"https://codeberg.org/api/v1/repos/{owner}/{repo}/releases/latest")
    return _sanitize_github_tag(data["tag_name"], repo)


def _check_pypi(package: str) -> str:
    """Return the newest stable, non-yanked PyPI release.

    A pre-release (alpha, beta, rc, dev, ...) is never eligible, so it can
    never win `max()` over an older stable release. Without this, a package
    with a recent alpha/beta/rc upload would report that pre-release as the
    latest version forever, even after the pin has already drifted onto a
    pre-release itself.

    No age-based cooldown is applied here: app.json pins track direct
    application releases, while dependency age gates belong to the install
    resolver.

    Parameters
    ----------
    package : str
        PyPI package name.

    Returns
    -------
    str
        Newest eligible stable version string.
    """
    data = _http_get_json(f"https://pypi.org/pypi/{package}/json")
    eligible: list[str] = []
    for version, files in data.get("releases", {}).items():
        if _is_prerelease(version):
            continue
        if any(not f.get("yanked", False) for f in files):
            eligible.append(version)
    if eligible:
        return max(eligible, key=lambda v: _version_key(sanitize_version(v)))
    return data["info"]["version"]


_conda_semaphore = threading.Semaphore(2)


def _conda_exe() -> str | None:
    import shutil

    return os.environ.get("CONDA_EXE") or shutil.which("conda")


def _check_conda(
    package: str,
    channel: str = "conda-forge",
    *,
    subdirs: tuple[str, ...] = ("linux-64",),
    require_all: bool = False,
) -> str:
    exe = _conda_exe()
    versions_per_subdir: list[str] = []
    common_versions: set[str] | None = None
    if exe:
        for subdir in subdirs:
            with _conda_semaphore:
                try:
                    result = subprocess.run(
                        [
                            exe,
                            "search",
                            package,
                            f"--channel={channel}",
                            "--override-channels",
                            f"--subdir={subdir}",
                            "--json",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=True,
                    )
                except subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError:
                    result = None
            if result is not None and result.returncode == 0:
                try:
                    data = json.loads(result.stdout)
                    versions = [e["version"] for e in data.get(package, [])]
                    if versions:
                        best = max(versions, key=_version_key)
                        versions_per_subdir.append(best)
                        common_versions = (
                            set(versions)
                            if common_versions is None
                            else common_versions & set(versions)
                        )
                except ValueError as exc:
                    msg = f"Invalid conda search output for {channel}/{package} ({subdir}): {exc}"
                    raise RuntimeError(msg) from exc
    if require_all:
        if len(versions_per_subdir) != len(subdirs) or not common_versions:
            msg = f"Cannot determine a common conda version for {channel}/{package} in {subdirs}"
            raise RuntimeError(msg)
        return max(common_versions, key=_version_key)
    if versions_per_subdir:
        return min(versions_per_subdir, key=_version_key)
    try:
        data = _http_get_json(
            f"https://api.anaconda.org/package/{channel}/{package}",
            timeout=5,
            _retries=0,
        )
    except (urllib.error.URLError, OSError) as exc:
        raise _NetworkUnavailableError(f"conda {channel}/{package}: {exc}") from exc
    version = data.get("latest_version", "")
    if not version:
        msg = f"No version found via Anaconda API for {channel}/{package}"
        raise RuntimeError(msg)
    return version


def _check_conda_configured(
    package: str,
    channel: str = "conda-forge",
    *,
    subdirs: tuple[str, ...] = ("linux-64",),
) -> str:
    """Return the newest conda version from the channel this machine installs from.

    ``_check_conda`` given a bare channel name searches public conda-forge.
    The installer resolves that name to the configured mirror URL. A mirror can
    lag public conda-forge, so a pin from the public channel can name a build
    that the install step cannot find. This check resolves the channel the same
    way as the installer.

    Parameters
    ----------
    package : str
        Conda package name.
    channel : str
        Conda channel name to resolve, such as ``"conda-forge"``.
    subdirs : tuple[str, ...]
        Platform subdirectories to search.

    Returns
    -------
    str
        Newest version present in every searched subdirectory.
    """
    from koopa.install import _resolve_conda_channel_url

    return _check_conda(
        package, _resolve_conda_channel_url(channel), subdirs=subdirs, require_all=True
    )


class _NetworkUnavailableError(RuntimeError):
    """Raised when all network sources for a check are unreachable.

    E.g., SSL/timeout in corporate env.
    """


def _raise_network_unavailable(exc: Exception | None) -> None:
    msg = f"Network unavailable: {exc}"
    raise _NetworkUnavailableError(msg) from exc


def _urlerror_message(exc: urllib.error.URLError) -> str:
    """Map a URLError's underlying reason to a friendly message.

    Parameters
    ----------
    exc : urllib.error.URLError
        The exception whose ``.reason`` is inspected.

    Returns
    -------
    str
        A human-readable failure label.
    """
    reason = exc.reason
    if isinstance(reason, (ssl.SSLError, TimeoutError)):
        return "check failed (network timeout)"
    if isinstance(reason, ConnectionResetError):
        return "check failed (connection reset)"
    if isinstance(reason, OSError):
        return "check failed (network error)"
    return "check failed (connection error)"


def _friendly_network_error(exc: Exception) -> str | None:
    """Return a clean message for network exceptions, or None if not network-related.

    Parameters
    ----------
    exc : Exception
        Exception to inspect.

    Returns
    -------
    str | None
        Human-readable failure message, or None if ``exc`` is not network-related.
    """
    # HTTPError is a URLError subclass whose .reason is a status-phrase string; it never
    # matches the typed reason branches below, so surface the HTTP status code explicitly.
    if isinstance(exc, urllib.error.HTTPError):
        return f"check failed (HTTP {exc.code})"
    if isinstance(exc, ssl.SSLError):
        return (
            "check failed (network timeout)"
            if "timed out" in str(exc).lower()
            else "check failed (SSL error)"
        )
    if isinstance(exc, TimeoutError):
        return "check failed (network timeout)"
    if isinstance(exc, ConnectionResetError):
        return "check failed (connection reset)"
    if isinstance(exc, urllib.error.URLError):
        return _urlerror_message(exc)
    return None


def _check_1password_cli() -> str:
    """Check 1Password CLI version via the AgileBits update API.

    Returns
    -------
    str
        Latest 1Password CLI version string.
    """
    data = _http_get_json("https://app-updates.agilebits.com/check/1/0/CLI2/en/2.0.0/N")
    return data["version"]


def _check_antigravity_cli() -> str:
    """Check Antigravity CLI version via the Google auto-updater manifest.

    Returns
    -------
    str
        Latest Antigravity CLI version string.
    """
    base = "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests"
    data = _http_get_json(f"{base}/darwin_arm64.json")
    return data["version"]


def _fetch_antigravity_cli_extra_fields() -> dict[str, Any]:
    """Fetch build_id and per-platform sha512 hashes from the auto-updater manifests.

    Returns
    -------
    dict[str, Any]
        Mapping with ``build_id`` and a per-platform ``sha512`` dict.
    """
    base = "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests"
    platforms = ("darwin_arm64", "darwin_amd64", "linux_amd64", "linux_arm64")
    sha512: dict[str, str] = {}
    build_id: str = ""
    for platform in platforms:
        manifest = _http_get_json(f"{base}/{platform}.json")
        sha512[platform] = manifest["sha512"]
        if not build_id:
            # build_id is embedded in the GCS URL path: .../<version>-<build_id>/...
            url: str = manifest["url"]
            segment = url.split("/antigravity-cli/", 1)[-1].split("/", 1)[0]
            build_id = segment.split("-", 1)[-1]
    return {"build_id": build_id, "sha512": sha512}


def _automake_bin_names(version: str) -> dict[str, Any]:
    """Recompute automake's version-suffixed bin names for a new pin.

    automake names two of its binaries after its own ``APIVERSION`` (the
    release's major.minor, e.g. ``aclocal-1.19`` for version ``1.19.2``), not
    the full pinned version. Bumping the pin without updating these leaves
    app.json pointing at a binary the new release doesn't ship.

    Parameters
    ----------
    version : str
        Newly pinned automake version.

    Returns
    -------
    dict[str, Any]
        Mapping with the full ``bin`` list for the new pin.
    """
    match = re.match(r"(\d+\.\d+)", version)
    api_version = match.group(1) if match else version
    return {"bin": ["aclocal", f"aclocal-{api_version}", "automake", f"automake-{api_version}"]}


def _check_repology(project: str) -> str:
    """Check latest upstream version via repology.org API.

    Parameters
    ----------
    project : str
        Repology project name.

    Returns
    -------
    str
        Latest version marked ``"newest"`` on repology.
    """
    data = _http_get_json(f"https://repology.org/api/v1/project/{project}")
    newest = [e["version"] for e in data if e.get("status") == "newest"]
    if not newest:
        msg = f"No newest version on repology for {project}"
        raise RuntimeError(msg)
    return max(newest, key=_version_key)


# GNU project's own hosts (ftpmirror.gnu.org, ftp.gnu.org) and Savannah's own hosts
# (download.savannah.nongnu.org, download-mirror.savannah.gnu.org) are unreachable
# from behind some corporate firewalls. These third-party mirrors were verified
# reachable and serve identical directory listings.
_GNU_DIR_BASES = (
    "https://mirrors.kernel.org/gnu/{name}/",
    "https://ftp.wayne.edu/gnu/{name}/",
    "https://mirrors.ocf.berkeley.edu/gnu/{name}/",
    "https://mirror.csclub.uwaterloo.ca/gnu/{name}/",
)
_NONGNU_DIR_BASES = (
    "https://mirror.csclub.uwaterloo.ca/nongnu/{name}/",
    "https://mirrors.ocf.berkeley.edu/nongnu/{name}/",
    "https://nongnu.uib.no/{name}/",
    "https://download.savannah.nongnu.org/releases/{name}/",
)

# Hosts that have already timed out this process. A host that is firewalled stays
# firewalled for the run's duration, so once one attempt times out there is no
# reason to spend another timeout on it for the next 30+ apps. Only populated on
# connect/handshake timeouts, never on HTTP error responses (a 404 for one package
# says nothing about the host's reachability for another).
_dead_hosts: set[str] = set()
_dead_hosts_lock = threading.Lock()


def _is_dead_host(base: str) -> bool:
    with _dead_hosts_lock:
        return urlparse(base).hostname in _dead_hosts


def _mark_dead_host(base: str) -> None:
    hostname = urlparse(base).hostname
    if hostname is None:
        return
    with _dead_hosts_lock:
        _dead_hosts.add(hostname)


def _fetch_first_reachable(bases: list[str]) -> str:
    """Fetch the first base URL that resolves, skipping hosts already marked dead.

    Parameters
    ----------
    bases : list[str]
        Candidate base URLs to try, in order.

    Returns
    -------
    str
        Response body text of the first URL that resolves.
    """
    last_exc: Exception | None = None
    for base in bases:
        if _is_dead_host(base):
            continue
        try:
            return _http_get_text(base, timeout=8, _retries=1)
        except TimeoutError as exc:
            _mark_dead_host(base)
            last_exc = exc
        except (urllib.error.URLError, OSError) as exc:
            if isinstance(exc, urllib.error.URLError) and isinstance(
                exc.reason, (TimeoutError, ssl.SSLError)
            ):
                _mark_dead_host(base)
            last_exc = exc
    _raise_network_unavailable(last_exc)
    raise AssertionError("unreachable")  # for type checker


def _check_nongnu(package: str) -> str:
    """Check version from a Savannah non-GNU mirror, with repology fallback.

    Parameters
    ----------
    package : str
        Non-GNU package name.

    Returns
    -------
    str
        Latest version found in the mirror's tarball listing.
    """
    bases = [b.format(name=package) for b in _NONGNU_DIR_BASES]
    try:
        html = _fetch_first_reachable(bases)
    except _NetworkUnavailableError:
        # All nongnu mirrors unreachable — fall back to repology.
        try:
            return _check_repology(package)
        except (urllib.error.URLError, OSError) as exc:
            _raise_network_unavailable(exc)
            raise AssertionError("unreachable") from exc
    pattern = re.compile(rf"{re.escape(package)}[_-]([\d]+(?:\.[\d]+)*)\.tar\.(?:gz|xz|bz2|lz)")
    versions = pattern.findall(html)
    if not versions:
        msg = f"No versions found for {package}"
        raise RuntimeError(msg)
    return max(versions, key=lambda v: tuple(int(x) for x in v.split(".")))


def _check_gnu(package: str, *, parent: str = "", non_gnu_mirror: bool = False) -> str:
    name = parent or package
    bases = [b.format(name=name) for b in (_NONGNU_DIR_BASES if non_gnu_mirror else _GNU_DIR_BASES)]
    html = _fetch_first_reachable(bases)
    pattern = re.compile(rf"{re.escape(package)}[_-]([\d]+(?:\.[\d]+)*)\.tar\.(?:gz|xz|bz2|lz)")
    versions: list[str] = pattern.findall(html)
    if not versions:
        msg = f"No versions found for GNU {package}"
        raise RuntimeError(msg)
    best = max(versions, key=lambda v: tuple(int(x) for x in v.split(".")))
    return best


def _check_npm(package: str) -> str:
    """Return the newest npm version that is not marked deprecated.

    No age-based cooldown here: koopa's npm apps are single-vendor CLIs
    (Anthropic, OpenAI, Google, GitHub) tracked at the latest release. The
    deprecated-version skip is pure hygiene, not a delay.

    Parameters
    ----------
    package : str
        Npm package name.

    Returns
    -------
    str
        Newest non-deprecated version, or the ``dist-tags`` latest if all
        versions are deprecated.
    """
    data = _http_get_json(f"https://registry.npmjs.org/{package}")
    versions = data.get("versions", {})
    eligible = [v for v, info in versions.items() if not info.get("deprecated")]
    if eligible:
        return max(eligible, key=lambda v: _version_key(sanitize_version(v)))
    return data["dist-tags"]["latest"]


def _check_crates(crate: str) -> str:
    data = _http_get_json(f"https://crates.io/api/v1/crates/{crate}")
    return data["crate"]["max_stable_version"]


def _check_rubygems(gem: str) -> str:
    """Return the newest RubyGems release.

    No age-based cooldown is applied here: app.json pins track direct
    application releases, while dependency age gates belong to the install
    resolver.

    Parameters
    ----------
    gem : str
        RubyGems gem name.

    Returns
    -------
    str
        Newest release version string.
    """
    data = _http_get_json(f"https://rubygems.org/api/v1/versions/{gem}.json")
    versions = [release["number"] for release in data if release.get("number")]
    return max(versions, key=lambda v: _version_key(sanitize_version(v)))


def _check_metacpan(distribution: str) -> str:
    data = _http_get_json(f"https://fastapi.metacpan.org/v1/release/{distribution}")
    return sanitize_version(data["version"])


def _check_directory_listing(
    url: str,
    tarball_prefix: str,
    *,
    case_sensitive: bool = True,
    timeout: int = 15,
) -> str:
    html = _http_get_text(url, timeout=timeout)
    flags = 0 if case_sensitive else re.IGNORECASE
    pattern = re.compile(
        rf"{re.escape(tarball_prefix)}[_-]([\d]+(?:\.[\d]+)*(?:-\d+)?)"
        rf"(?:\.tar\.(?:gz|xz|bz2|lz)|\.tgz|\.zip)",
        flags,
    )
    versions: list[str] = pattern.findall(html)
    if not versions:
        msg = f"No versions found at {url} for {tarball_prefix}"
        raise RuntimeError(msg)
    best = max(
        set(versions),
        key=lambda v: tuple(int(x) for x in re.split(r"[.\-]", v)),
    )
    return best


def _check_openssl_series(major: str) -> str:
    """Return the newest release in a major series still listed upstream.

    The downloads table lists only supported branches (the LTS and the
    latest feature releases), so openssl3 tracks the 3.5 LTS line.

    Parameters
    ----------
    major : str
        OpenSSL major version series, e.g. "3" or "4".

    Returns
    -------
    str
        Newest version string in the series.
    """
    html = _http_get_text("https://openssl-library.org/source/")
    pattern = re.compile(rf"openssl-({re.escape(major)}\.\d+\.\d+)\.tar\.gz")
    versions = set(pattern.findall(html))
    if not versions:
        msg = f"No OpenSSL {major}.x versions found"
        raise RuntimeError(msg)
    return max(versions, key=lambda v: tuple(int(x) for x in v.split(".")))


def _check_directory_version_dirs(url: str, prefix: str = "") -> str:
    html = _http_get_text(url)
    pattern = re.compile(rf">{re.escape(prefix)}([\d]+(?:\.[\d]+)*)/?\s*<")
    versions: list[str] = pattern.findall(html)
    if not versions:
        msg = f"No version directories found at {url}"
        raise RuntimeError(msg)
    best = max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )
    return best


def _check_sourceforge_versions(
    project_path: str,
    filename_template: str | None = None,
    *,
    max_candidates: int = 5,
) -> str:
    """Return the newest SourceForge version directory that holds its release tarball.

    A SourceForge project can create a release's numbered directory before
    the release itself ships, populated only with release-candidate
    artifacts (e.g. ``tcl9.1.0rc0-src.tar.gz`` inside a directory named
    ``9.1.0``). The directory name alone does not confirm a real release, so
    when `filename_template` is given, this walks candidate directories
    newest-first and accepts the first one whose listing actually contains
    the expected filename.

    Parameters
    ----------
    project_path : str
        SourceForge project path, e.g. ``"tcl/files/Tcl/"``.
    filename_template : str | None, optional
        ``src_url``-style filename template (e.g. ``"tcl{version}-src.tar.gz"``)
        to verify inside each candidate directory. If None, the newest
        directory name is returned without verification.
    max_candidates : int, optional
        Maximum number of newest directories to check when verifying.

    Returns
    -------
    str
        Newest version confirmed to hold its release tarball, or the newest
        directory name if `filename_template` is None.
    """
    url = f"https://sourceforge.net/projects/{project_path}"
    html = _http_get_text(url)
    pattern = re.compile(r'title="([\d]+(?:\.[\d]+)+)"')
    versions: list[str] = pattern.findall(html)
    if not versions:
        msg = f"No versions found at {url}"
        raise RuntimeError(msg)
    ordered = sorted(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
        reverse=True,
    )
    if filename_template is None:
        return ordered[0]
    for version in ordered[:max_candidates]:
        filename = _expand_src_url(filename_template, version)
        listing = _http_get_text(f"{url}{version}/")
        if filename in listing:
            return version
    msg = f"No version at {url} has a published '{filename_template}' tarball"
    raise RuntimeError(msg)


def _check_xorg(subdir: str, tarball_prefix: str) -> str:
    url = f"https://xorg.freedesktop.org/archive/individual/{subdir}/"
    try:
        return _check_directory_listing(url, tarball_prefix)
    except (urllib.error.URLError, TimeoutError) as exc:
        msg = f"Network unavailable: {exc}"
        raise _NetworkUnavailableError(msg) from exc


def _check_pkg_config() -> str:
    try:
        return _check_directory_listing("https://pkgconfig.freedesktop.org/releases/", "pkg-config")
    except (urllib.error.URLError, TimeoutError) as exc:
        msg = f"Network unavailable: {exc}"
        raise _NetworkUnavailableError(msg) from exc


def _check_bcl_convert() -> str:
    url = "https://support.illumina.com/sequencing/sequencing_software/bcl-convert.html"
    html = _http_get_text(url)
    pattern = re.compile(r"bcl-convert-v([\d]+(?:-[\d]+)+)-installers")
    versions: list[str] = pattern.findall(html)
    if not versions:
        msg = f"No bcl-convert version found at {url}"
        raise RuntimeError(msg)
    best = max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split("-")),
    )
    return best.replace("-", ".")


def _check_gnupg(package: str) -> str:
    url = f"https://gnupg.org/ftp/gcrypt/{package}/"
    return _check_directory_listing(url, package)


def _check_python_org(minor: str) -> str:
    url = "https://www.python.org/ftp/python/"
    html = _http_get_text(url)
    pattern = re.compile(rf">{minor}\.([\d]+)/")
    patches: list[str] = pattern.findall(html)
    if not patches:
        msg = f"No versions found for Python {minor}"
        raise RuntimeError(msg)
    for patch in sorted(set(int(p) for p in patches), reverse=True):
        version = f"{minor}.{patch}"
        dir_html = _http_get_text(f"{url}{version}/")
        if f"Python-{version}.tar.xz" in dir_html or f"Python-{version}.tgz" in dir_html:
            return version
    msg = f"No stable release found for Python {minor}"
    raise RuntimeError(msg)


def _gitlab_get_json(url: str, *, retries: int = 2, delay: float = 2.0) -> Any:  # noqa: ANN401
    last_exc: urllib.error.HTTPError | None = None
    for attempt in range(1 + retries):
        if attempt > 0:
            time.sleep(delay)
        try:
            return _http_get_json(url)
        except urllib.error.HTTPError as exc:
            if exc.code >= 500:
                last_exc = exc
                continue
            raise
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("Exceeded retries without capturing an exception")


def _check_gitlab(domain: str, project_path: str) -> str:
    encoded = project_path.replace("/", "%2F")
    base = f"https://{domain}/api/v4/projects/{encoded}"
    try:
        data = _gitlab_get_json(f"{base}/releases?per_page=1")
    except urllib.error.HTTPError:
        data = None
    if not data:
        try:
            data = _gitlab_get_json(f"{base}/repository/tags?per_page=1")
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            _raise_network_unavailable(exc)
        if not data:
            msg = f"No releases/tags for {project_path} on {domain}"
            raise RuntimeError(msg)
        tag = data[0]["name"]
    else:
        tag = data[0].get("tag_name", data[0].get("name", ""))
    return sanitize_version(tag)


def _check_man_db() -> str:
    """Check man-db via GitLab, falling back to repology on network failure.

    Returns
    -------
    str
        Latest man-db version string.
    """
    try:
        return _check_gitlab("gitlab.com", "man-db/man-db")
    except urllib.error.URLError, OSError, _NetworkUnavailableError:
        return _check_repology("man-db")


# ── Installer source file GitHub repo extraction ──────────────────────

_installer_github_cache: dict[str, str | None] = {}


def _extract_github_repo_from_installer(module_path: str) -> str | None:
    if module_path in _installer_github_cache:
        return _installer_github_cache[module_path]
    result = None
    try:
        mod = importlib.import_module(module_path)
        source_file = inspect.getfile(mod)
        source = Path(source_file).read_text()
        match = _GITHUB_REPO_RE.search(source)
        if match:
            result = match.group(1)
    except Exception:
        pass
    _installer_github_cache[module_path] = result
    return result


def _extract_github_repo_from_urls(urls: list[str]) -> str | None:
    for url in urls:
        match = re.match(
            r"https?://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git|/|$)",
            url,
        )
        if match:
            return match.group(1)
    return None


# ── Classification ────────────────────────────────────────────────────

_GENERIC_INSTALLER_MAP: dict[str, str] = {
    "._conda": "conda",
    "._python_pkg": "pypi",
    "._python_plugin": "pypi",
    "._gnu": "gnu",
    "._node_pkg": "npm",
    "._rust_pkg": "crates",
    "._ruby_pkg": "rubygems",
    "._perl_pkg": "metacpan",
    "._haskell_pkg": "hackage",
}


@dataclass
class _AppCheckSpec:
    source: str
    check_fn: Callable[..., str]
    args: tuple
    batch_size: int | None = None
    extra_fields_fn: Callable[[str], dict[str, Any]] | None = None


def classify_app(name: str, info: dict) -> _AppCheckSpec | None:  # noqa: PLR0911
    """Classify an app into a version-check strategy.

    Parameters
    ----------
    name : str
        Application name.
    info : dict
        App's entry from app.json.

    Returns
    -------
    _AppCheckSpec | None
        Version-check strategy for the app, or None if unsupported.
    """
    module_path = PYTHON_INSTALLERS.get(name, "")
    args = info.get("installer_args", {})
    urls = info.get("url", [])
    version = info.get("version", "")
    spec = _SPECIAL_CASES.get(name)
    if spec is not None:
        return spec
    if name == "oracle-instant-client" and version:
        return _AppCheckSpec(
            "dirlist",
            lambda v=version: _check_oracle_instant_client(v),
            (),
        )
    if len(version) == 40:
        return None
    for suffix, source in _GENERIC_INSTALLER_MAP.items():
        if module_path.endswith(suffix):
            result = _classify_generic(source, name, info, args, urls)
            if result is not None:
                return result
            break
    gh_repo = _extract_github_repo_from_urls(urls)
    if gh_repo:
        owner, repo = gh_repo.split("/", 1)
        return _AppCheckSpec("github", _check_github, (owner, repo))
    if module_path:
        gh_repo = _extract_github_repo_from_installer(module_path)
        if gh_repo:
            owner, repo = gh_repo.split("/", 1)
            return _AppCheckSpec("github", _check_github, (owner, repo))
    spec = _classify_by_known_pattern(name, info)
    if spec:
        return spec
    spec = _classify_by_registry_url(name, args, urls)
    if spec:
        return spec
    return None


# ── X.org tarball prefix mapping ──────────────────────────────────────

_XORG_MAP: dict[str, tuple[str, str]] = {
    "xorg-libice": ("lib", "libICE"),
    "xorg-libpthread-stubs": ("lib", "libpthread-stubs"),
    "xorg-libsm": ("lib", "libSM"),
    "xorg-libx11": ("lib", "libX11"),
    "xorg-libxau": ("lib", "libXau"),
    "xorg-libxcb": ("lib", "libxcb"),
    "xorg-libxdmcp": ("lib", "libXdmcp"),
    "xorg-libxext": ("lib", "libXext"),
    "xorg-libxrandr": ("lib", "libXrandr"),
    "xorg-libxrender": ("lib", "libXrender"),
    "xorg-libxt": ("lib", "libXt"),
    "xorg-xcb-proto": ("proto", "xcb-proto"),
    "xorg-xorgproto": ("proto", "xorgproto"),
    "xorg-xtrans": ("lib", "xtrans"),
}

# ── GnuPG ecosystem package names ────────────────────────────────────

_GNUPG_NAMES: dict[str, str] = {
    "gnupg": "gnupg",
    "libassuan": "libassuan",
    "libgcrypt": "libgcrypt",
    "libgpg-error": "libgpg-error",
    "libksba": "libksba",
    "npth": "npth",
    "pinentry": "pinentry",
}

# ── GitLab project mappings ──────────────────────────────────────────

_GITLAB_MAP: dict[str, tuple[str, str]] = {
    "cairo": ("gitlab.freedesktop.org", "cairo/cairo"),
    "glib": ("gitlab.gnome.org", "GNOME/glib"),
    "graphviz": ("gitlab.com", "graphviz/graphviz"),
    "libpipeline": ("gitlab.com", "libpipeline/libpipeline"),
    "libxml2": ("gitlab.gnome.org", "GNOME/libxml2"),
    "libxslt": ("gitlab.gnome.org", "GNOME/libxslt"),
    "man-db": ("gitlab.com", "man-db/man-db"),
}

# ── Directory listing mappings for miscellaneous apps ────────────────
# (url, tarball_prefix)

_DIR_LISTING_MAP: dict[str, tuple[str, str]] = {
    "apr": (
        "https://dlcdn.apache.org/apr/",
        "apr",
    ),
    "armadillo": (
        "https://sourceforge.net/projects/arma/files/",
        "armadillo",
    ),
    "apr-util": (
        "https://dlcdn.apache.org/apr/",
        "apr-util",
    ),
    "bzip2": (
        "https://sourceware.org/pub/bzip2/",
        "bzip2",
    ),
    "convmv": (
        "https://www.j3e.de/linux/convmv/",
        "convmv",
    ),
    "fontconfig": (
        "https://www.freedesktop.org/software/fontconfig/release/",
        "fontconfig",
    ),
    "gmp": (
        "https://gmplib.org/download/gmp/",
        "gmp",
    ),
    "gnutls": (
        "https://www.gnupg.org/ftp/gcrypt/gnutls/v3.8/",
        "gnutls",
    ),
    "isl": (
        "https://libisl.sourceforge.io/",
        "isl",
    ),
    "ldns": (
        "https://nlnetlabs.nl/downloads/ldns/",
        "ldns",
    ),
    "libarchive": (
        "https://www.libarchive.org/downloads/",
        "libarchive",
    ),
    "libpcap": (
        "https://www.tcpdump.org/release/",
        "libpcap",
    ),
    "libssh2": (
        "https://www.libssh2.org/download/",
        "libssh2",
    ),
    "libtermkey": (
        "https://www.leonerd.org.uk/code/libtermkey/",
        "libtermkey",
    ),
    "libtiff": (
        "https://download.osgeo.org/libtiff/",
        "tiff",
    ),
    "lzo": (
        "https://www.oberhumer.com/opensource/lzo/download/",
        "lzo",
    ),
    "ncurses": (
        "https://mirrors.kernel.org/gnu/ncurses/",
        "ncurses",
    ),
    "pcre": (
        "https://sourceforge.net/projects/pcre/files/pcre/",
        "pcre",
    ),
    "pigz": (
        "https://zlib.net/pigz/",
        "pigz",
    ),
    "pixman": (
        "https://cairographics.org/releases/",
        "pixman",
    ),
    "pkg-config": (
        "https://pkgconfig.freedesktop.org/releases/",
        "pkg-config",
    ),
    # NOTE: pkg-config is overridden in _SPECIAL_CASES to handle SSL failures gracefully.
    "serf": (
        "https://dlcdn.apache.org/serf/",
        "serf",
    ),
    "subversion": (
        "https://dlcdn.apache.org/subversion/",
        "subversion",
    ),
    "zlib": (
        "https://www.zlib.net/",
        "zlib",
    ),
}


def _classify_by_known_pattern(  # noqa: PLR0911
    name: str,
    info: dict,
) -> _AppCheckSpec | None:
    if name in _XORG_MAP:
        subdir, prefix = _XORG_MAP[name]
        return _AppCheckSpec("xorg", _check_xorg, (subdir, prefix))
    if name in _GNUPG_NAMES:
        pkg = _GNUPG_NAMES[name]
        return _AppCheckSpec("gnupg", _check_gnupg, (pkg,))
    if name in _GITLAB_MAP:
        domain, project = _GITLAB_MAP[name]
        return _AppCheckSpec("gitlab", _check_gitlab, (domain, project))
    m = re.match(r"python(\d+\.\d+)$", name)
    if m:
        minor = m.group(1)
        return _AppCheckSpec("python.org", _check_python_org, (minor,))
    if name in _DIR_LISTING_MAP:
        url, prefix = _DIR_LISTING_MAP[name]
        return _AppCheckSpec(
            "dirlist",
            lambda u=url, p=prefix: _check_directory_listing(u, p),
            (),
        )
    if info.get("installer") == "gnu-app":
        args = info.get("installer_args", {})
        pkg_name = _get_str(args, "package_name") or name
        parent = _get_str(args, "parent_name") or ""
        non_gnu = _get_str(args, "non_gnu_mirror") == "true"
        return _AppCheckSpec(
            "gnu",
            lambda p=pkg_name, pa=parent, ng=non_gnu: _check_gnu(p, parent=pa, non_gnu_mirror=ng),
            (),
        )
    return None


def _check_elfutils() -> str:
    html = _http_get_text("https://sourceware.org/elfutils/ftp/")
    versions = re.findall(r'href="(0\.\d+)/"', html)
    if not versions:
        msg = "No elfutils version directories found"
        raise RuntimeError(msg)
    return max(set(versions), key=lambda v: tuple(int(x) for x in v.split(".")))


def _check_expat() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/libexpat/libexpat/releases/latest",
        github=True,
    )
    tag = data["tag_name"]
    tag = re.sub(r"^R[_.]?", "", tag)
    return tag.replace("_", ".")


def _check_ghostscript() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/ArtifexSoftware/ghostpdl-downloads/releases/latest",
        github=True,
    )
    tag = data["tag_name"]
    m = re.match(r"gs(\d+)", tag)
    if not m:
        msg = f"Cannot parse ghostscript tag: {tag}"
        raise RuntimeError(msg)
    digits = m.group(1)
    if len(digits) == 4:
        major = digits[:2].lstrip("0") or "0"
        minor = digits[2:].lstrip("0") or "0"
        return f"{major}.{minor}"
    if len(digits) == 5:
        major = digits[:2].lstrip("0") or "0"
        minor = digits[2:4]
        patch = digits[4:].lstrip("0") or "0"
        return f"{major}.{minor}.{patch}"
    return sanitize_version(digits)


def _check_ca_certificates() -> str:
    html = _http_get_text("https://curl.se/docs/caextract.html")
    dates = re.findall(r"cacert-(\d{4}-\d{2}-\d{2})", html)
    if not dates:
        msg = "No ca-certificates versions found"
        raise RuntimeError(msg)
    return max(dates)


def _check_libedit() -> str:
    html = _http_get_text("https://thrysoee.dk/editline/")
    versions = re.findall(r"libedit-(\d{8}-\d+\.\d+)", html)
    if not versions:
        msg = "No libedit versions found"
        raise RuntimeError(msg)
    return max(versions)


def _check_mpdecimal() -> str:
    html = _http_get_text("https://www.bytereef.org/mpdecimal/download.html")
    versions = re.findall(r"mpdecimal-([\d]+(?:\.[\d]+)*)", html)
    if not versions:
        msg = "No mpdecimal versions found"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_llvm() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/llvm/llvm-project/releases/latest",
        github=True,
    )
    tag = data["tag_name"]
    m = re.match(r"llvmorg-([\d]+(?:\.[\d]+)*)", tag)
    if not m:
        msg = f"Cannot parse LLVM tag: {tag}"
        raise RuntimeError(msg)
    return m.group(1)


def _check_libsolv() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/openSUSE/libsolv/tags?per_page=20",
        github=True,
    )
    versions: list[str] = []
    for tag in data:
        m = re.match(r"([\d]+(?:\.[\d]+)+)$", tag["name"])
        if m:
            versions.append(m.group(1))
    if not versions:
        msg = "No libsolv version tags found"
        raise RuntimeError(msg)
    return max(
        versions,
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_julia() -> str:
    """Return the latest stable Julia release, ignoring the parallel LTS train.

    GitHub's ``/releases/latest`` picks whichever non-prerelease was published
    most recently, with no concept of version ordering. Julia tags LTS patches
    (e.g. 1.10.x) and regular stable releases (e.g. 1.12.x) as independent
    trains, so an LTS patch published after a newer stable release makes
    ``/releases/latest`` return the older LTS version instead. Fetch a page of
    tags instead and pick the highest by semver among clean ``vX.Y.Z`` tags,
    which reflects the true latest stable release regardless of channel.

    Returns
    -------
    str
        Latest stable Julia version string.
    """
    data = _http_get_json(
        "https://api.github.com/repos/JuliaLang/julia/tags?per_page=30",
        github=True,
    )
    versions: list[str] = []
    for tag in data:
        m = re.match(r"v(\d+\.\d+\.\d+)$", tag["name"])
        if m:
            versions.append(m.group(1))
    if not versions:
        msg = "No julia version tags found"
        raise RuntimeError(msg)
    return max(versions, key=lambda v: tuple(int(x) for x in v.split(".")))


def _check_msgpack() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/msgpack/msgpack-c/releases/latest",
        github=True,
    )
    tag = data["tag_name"]
    m = re.match(r"c(?:pp)?-([\d]+(?:\.[\d]+)*)", tag)
    if not m:
        msg = f"Cannot parse msgpack tag: {tag}"
        raise RuntimeError(msg)
    return m.group(1)


def _check_openssh() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/openssh/openssh-portable/tags?per_page=10",
        github=True,
    )
    for tag in data:
        m = re.match(r"V_(\d+)_(\d+)(?:_P(\d+))?$", tag["name"])
        if m:
            major, minor = m.group(1), m.group(2)
            portable = m.group(3) or ""
            suffix = f"p{portable}" if portable else ""
            return f"{major}.{minor}{suffix}"
    msg = "No openssh version tags found"
    raise RuntimeError(msg)


def _check_staden_io_lib() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/jkbonfield/io_lib/releases/latest",
        github=True,
    )
    tag = data["tag_name"]
    m = re.match(r"io_lib-([\d]+(?:-[\d]+)*)", tag)
    if not m:
        msg = f"Cannot parse staden-io-lib tag: {tag}"
        raise RuntimeError(msg)
    return m.group(1).replace("-", ".")


def _check_clickhouse() -> str:
    """Check clickhouse, tracking the latest stable release line.

    Returns
    -------
    str
        Latest stable ClickHouse version string.
    """
    data = _http_get_json(
        "https://api.github.com/repos/ClickHouse/ClickHouse/tags?per_page=100",
        github=True,
    )
    versions: list[str] = []
    for tag in data:
        m = re.match(r"v([\d.]+)-stable$", tag["name"])
        if m:
            versions.append(m.group(1))
    if not versions:
        msg = "No clickhouse stable tags found"
        raise RuntimeError(msg)
    return max(versions, key=_version_key)


def _check_glib() -> str:
    """Check glib, restricting to GNOME stable (even-minor) releases.

    Returns
    -------
    str
        Latest stable glib version string.
    """
    base = "https://gitlab.gnome.org/api/v4/projects/GNOME%2Fglib"
    data = _gitlab_get_json(f"{base}/releases?per_page=20")
    versions: list[str] = []
    for rel in data:
        v = sanitize_version(rel.get("tag_name", rel.get("name", "")))
        parts = v.split(".")
        if len(parts) >= 2 and int(parts[1]) % 2 == 0:
            versions.append(v)
    if not versions:
        msg = "No stable glib releases found"
        raise RuntimeError(msg)
    return max(versions, key=_version_key)


def _check_temurin() -> str:
    info = _http_get_json("https://api.adoptium.net/v3/info/available_releases")
    lts = info.get("most_recent_lts")
    if not lts:
        msg = "Cannot determine most recent Temurin LTS"
        raise RuntimeError(msg)
    data = _http_get_json(
        "https://api.adoptium.net/v3/info/release_names"
        "?heap_size=normal&image_type=jdk"
        "&os=linux&page=0&page_size=1"
        "&project=jdk&release_type=ga"
        "&semver=false&sort_method=DEFAULT"
        "&sort_order=DESC&vendor=eclipse"
        f"&version=%5B{lts}%2C{lts + 1})"
    )
    if not data.get("releases"):
        msg = f"No Temurin JDK {lts} releases found"
        raise RuntimeError(msg)
    tag = data["releases"][0]
    m = re.match(r"jdk-(\d+(?:\.\d+)*(?:\+\d+)?)", tag)
    if not m:
        msg = f"Cannot parse Temurin tag: {tag}"
        raise RuntimeError(msg)
    return m.group(1)


def _liblinear_tag_to_version(tag: str) -> str | None:
    """Translate a liblinear git tag (e.g. 'v250') to a version (e.g. '2.50').

    Parameters
    ----------
    tag : str
        Git tag name.

    Returns
    -------
    str | None
        Translated version string, or None if the tag cannot be parsed.
    """
    digits = tag.lstrip("vV")
    if "." in digits:
        return digits
    if digits.isdigit() and len(digits) == 3:
        return f"{digits[0]}.{digits[1:]}"
    return None


def _check_liblinear() -> str:
    """Check liblinear version from GitHub tags, falling back to upstream HTML.

    Returns
    -------
    str
        Latest liblinear version string.
    """
    try:
        tags = _http_get_json(
            "https://api.github.com/repos/cjlin1/liblinear/tags?per_page=100",
            github=True,
        )
        versions = [v for v in (_liblinear_tag_to_version(t["name"]) for t in tags) if v]
        if versions:
            return max(versions, key=_version_key)
    except urllib.error.URLError, OSError:
        # Fall back to the upstream page when GitHub is unavailable.
        pass
    # Upstream page is not valid UTF-8, so decode as latin-1.
    html = _http_get_text(
        "https://www.csie.ntu.edu.tw/~cjlin/liblinear/",
        encoding="latin-1",
    )
    m = re.search(r"Version\s+(\d+\.\d+)", html)
    if not m:
        msg = "No liblinear version found"
        raise RuntimeError(msg)
    return m.group(1)


def _check_github_head(owner: str, repo: str, *, branch: str | None = None) -> str:
    branches = (branch,) if branch else ("main", "master")
    for b in branches:
        try:
            data = _http_get_json(
                f"https://api.github.com/repos/{owner}/{repo}/commits/{b}",
                github=True,
            )
            return data["sha"]
        except urllib.error.HTTPError:
            continue
    msg = f"Cannot determine HEAD for {owner}/{repo}"
    raise RuntimeError(msg)


def _check_anaconda() -> str:
    html = _http_get_text("https://repo.anaconda.com/archive/")
    versions = re.findall(r"Anaconda3-(\d{4}\.\d+(?:-\d+)?)-", html)
    if not versions:
        msg = "No Anaconda versions found"
        raise RuntimeError(msg)
    return max(set(versions))


def _check_apache_dirlist(project: str) -> str:
    url = f"https://dlcdn.apache.org/{project}/"
    html = _http_get_text(url)
    pattern = re.compile(rf"{re.escape(project)}-([\d]+(?:\.[\d]+)*)")
    versions = pattern.findall(html)
    if not versions:
        msg = f"No versions found for Apache {project}"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_dash() -> str:
    html = _http_get_text("https://git.kernel.org/pub/scm/utils/dash/dash.git/refs/tags")
    versions = re.findall(r">v([\d]+\.[\d]+(?:\.[\d]+)*)<", html)
    if not versions:
        msg = "No dash versions found"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_ensembl() -> str:
    page = 1
    best = 0
    while True:
        data = _http_get_json(
            f"https://api.github.com/repos/Ensembl/ensembl/branches?per_page=100&page={page}",
            github=True,
        )
        if not data:
            break
        for b in data:
            m = re.match(r"release/(\d+)$", b["name"])
            if m:
                best = max(best, int(m.group(1)))
        page += 1
    if not best:
        msg = "No Ensembl release branches found"
        raise RuntimeError(msg)
    return str(best)


def _check_fltk() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/fltk/fltk/releases/latest",
        github=True,
    )
    tag = data["tag_name"]
    m = re.match(r"release-([\d]+(?:\.[\d]+)*)", tag)
    if not m:
        msg = f"Cannot parse FLTK tag: {tag}"
        raise RuntimeError(msg)
    return m.group(1)


def _check_jpeg() -> str:
    _rate_default.wait()
    req = urllib.request.Request("https://www.ijg.org/files/")
    req.add_header("User-Agent", "koopa-version-checker")
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode("latin-1")
    versions = re.findall(r"jpegsrc\.v(\d+[a-z]?)\.tar", html)
    if not versions:
        msg = "No JPEG versions found"
        raise RuntimeError(msg)
    return max(versions)


def _check_krb5() -> str:
    html = _http_get_text("https://kerberos.org/dist/krb5/")
    dirs = re.findall(r"href=\"([\d]+\.[\d]+)/?\"", html)
    if not dirs:
        msg = "No krb5 version directories found"
        raise RuntimeError(msg)
    latest_dir = max(
        set(dirs),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )
    html2 = _http_get_text(f"https://kerberos.org/dist/krb5/{latest_dir}/")
    versions = re.findall(r"krb5-([\d]+(?:\.[\d]+)*)\.tar", html2)
    if not versions:
        msg = f"No krb5 tarballs found in {latest_dir}"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_sqlite() -> str:
    html = _http_get_text("https://www.sqlite.org/download.html")
    fvs = re.findall(r"sqlite-autoconf-(\d{7,})\.tar", html)
    if not fvs:
        msg = "No SQLite versions found"
        raise RuntimeError(msg)
    fv = max(set(fvs))
    major = fv[0]
    minor = str(int(fv[1:3]))
    patch = str(int(fv[3:5]))
    return f"{major}.{minor}.{patch}"


def _check_perl() -> str:
    html = _http_get_text("https://www.cpan.org/src/5.0/")
    pattern = re.compile(r"perl-([\d]+(?:\.[\d]+)*)\.tar\.(?:gz|xz|bz2)")
    versions = pattern.findall(html)
    if not versions:
        msg = "No Perl versions found"
        raise RuntimeError(msg)
    stable = [v for v in versions if int(v.split(".")[1]) % 2 == 0]
    if not stable:
        msg = "No stable Perl versions found"
        raise RuntimeError(msg)
    return max(
        set(stable),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_r_devel() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/r-devel/r-svn/commits?sha=trunk&per_page=1",
        github=True,
    )
    msg_text = data[0]["commit"]["message"]
    m = re.search(r"git-svn-id:.*@(\d+)", msg_text)
    if not m:
        msg = "Cannot determine R-devel SVN revision"
        raise RuntimeError(msg)
    return m.group(1)


def _check_rstudio_server() -> str:
    data = _http_get_json(
        "https://api.github.com/repos/rstudio/rstudio/tags?per_page=1",
        github=True,
    )
    if not data:
        msg = "No rstudio-server tags found"
        raise RuntimeError(msg)
    tag = data[0]["name"]
    tag = tag.lstrip("vV")
    return tag


def _check_r_gfortran() -> str:
    html = _http_get_text("https://mac.r-project.org/tools/")
    versions = re.findall(r"gfortran-(\d+\.\d+)-universal", html)
    if not versions:
        msg = "No r-gfortran versions found"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_r_xcode_openmp() -> str:
    html = _http_get_text("https://mac.r-project.org/openmp/")
    versions = re.findall(r"openmp-(\d+(?:\.\d+)*)-darwin", html)
    if not versions:
        msg = "No r-xcode-openmp versions found"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_ont_guppy() -> str:
    html = _http_get_text(
        "https://nanoporetech.com/software/other/guppy/history",
        timeout=30,
    )
    versions = re.findall(r'"(\d+\.\d+\.\d+)"', html)
    versions = [v for v in versions if not v.startswith(("44", "26"))]
    if not versions:
        msg = "No ONT Guppy versions found"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_aspera_connect() -> str:
    html = _http_get_text(
        "https://www.ibm.com/products/aspera/downloads",
        timeout=30,
    )
    versions = re.findall(r"aspera-connect_(\d+\.\d+\.\d+\.\d+)", html)
    if not versions:
        msg = "No Aspera Connect versions found"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )


def _check_illumina_ica_cli() -> str:
    html = _http_get_text(
        "https://help.ica.illumina.com/command-line-interface/cli-releasehistory",
        timeout=30,
    )
    versions = re.findall(r"cli/(\d+\.\d+\.\d+)/ica-linux-amd64\.zip", html)
    if not versions:
        msg = "No Illumina ICA CLI versions found"
        raise RuntimeError(msg)
    sorted_versions = sorted(
        set(versions),
        key=lambda v: tuple(int(x) for x in v.split(".")),
        reverse=True,
    )
    for version in sorted_versions:
        url = (
            "https://stratus-documentation-us-east-1-public.s3.amazonaws.com"
            f"/cli/{version}/ica-linux-amd64.zip"
        )
        if _http_url_exists(url):
            return version
    msg = "No downloadable Illumina ICA CLI version found"
    raise RuntimeError(msg)


def _check_miniconda() -> str:
    html = _http_get_text("https://repo.anaconda.com/miniconda/")
    versions = re.findall(r"Miniconda3-py\d+_(\d+\.\d+\.\d+-\d+)-", html)
    if not versions:
        msg = "No Miniconda versions found"
        raise RuntimeError(msg)
    return max(
        set(versions),
        key=lambda v: tuple(int(x) for x in re.split(r"[.\-]", v)),
    )


def _check_oracle_instant_client(current_version: str) -> str:
    major = current_version.split(".", maxsplit=1)[0]
    html = _http_get_text(
        "https://www.oracle.com/database/technologies/instant-client/linux-x86-64-downloads.html",
        timeout=30,
    )
    versions = re.findall(r"Version\s+(\d+(?:\.\d+)+)", html)
    if not versions:
        msg = "No Oracle Instant Client versions found"
        raise RuntimeError(msg)
    matched = [v for v in versions if v.startswith(f"{major}.")]
    if not matched:
        msg = f"No Oracle Instant Client {major}.x versions found"
        raise RuntimeError(msg)
    best = max(
        set(matched),
        key=lambda v: tuple(int(x) for x in v.split(".")),
    )
    return f"{best}-1"


def _make_dirlist_spec(url: str, prefix: str) -> _AppCheckSpec:
    return _AppCheckSpec(
        "dirlist",
        lambda u=url, p=prefix: _check_directory_version_dirs(u, p),
        (),
    )


def _make_openssl_spec(major: str) -> _AppCheckSpec:
    return _AppCheckSpec("dirlist", lambda m=major: _check_openssl_series(m), ())


def _apply_batch_version(latest: str, current: str, batch_size: int) -> str:
    """Floor latest version's patch component to the nearest batch boundary.

    Returns the floored version if it is strictly greater than the current
    version, otherwise returns the current version (no-op / no downgrade).

    Parameters
    ----------
    latest : str
        Latest version detected upstream.
    current : str
        Currently pinned version.
    batch_size : int
        Patch-component batch boundary to floor to.

    Returns
    -------
    str
        Floored version, or ``current`` if the floored version would not be
        an increase.
    """

    def _parts(v: str) -> tuple[int, ...]:
        return tuple(int(x) for x in v.split("."))

    m = re.match(r"^(\d+\.\d+\.)(\d+)$", latest)
    if m:
        prefix = m.group(1)
        patch = int(m.group(2))
        floored_patch = (patch // batch_size) * batch_size
        floored = f"{prefix}{floored_patch:04d}"
        if _parts(floored) <= _parts(current):
            return current
        return floored
    m = re.match(r"^(\d+)$", latest)
    if m:
        floored = str((int(latest) // batch_size) * batch_size)
        if _parts(floored) <= _parts(current):
            return current
        return floored
    return latest


def _check_freetype() -> str:
    """Check the latest FreeType release tag from its official GitHub mirror.

    Returns
    -------
    str
        Latest FreeType version.
    """
    tags = _http_get_json(
        "https://api.github.com/repos/freetype/freetype/tags?per_page=100",
        github=True,
    )
    versions: list[str] = []
    for tag in tags:
        m = re.match(r"VER-(\d+)-(\d+)-(\d+)$", tag["name"])
        if m:
            versions.append(f"{m.group(1)}.{m.group(2)}.{m.group(3)}")
    if not versions:
        msg = "No freetype version tags found"
        raise RuntimeError(msg)
    return max(versions, key=lambda v: tuple(int(x) for x in v.split(".")))


def _check_nmap() -> str:
    """Check the latest Nmap release tag from its official GitHub mirror.

    Returns
    -------
    str
        Latest Nmap version.
    """
    tags = _http_get_json(
        "https://api.github.com/repos/nmap/nmap/tags?per_page=100",
        github=True,
    )
    versions = [
        match.group(1)
        for tag in tags
        if (match := re.fullmatch(r"v(\d+(?:\.\d+)+)", tag.get("name", "")))
    ]
    if not versions:
        msg = "No Nmap release tags found"
        raise RuntimeError(msg)
    return max(versions, key=_version_key)


def _check_boost() -> str:
    """Check the latest Boost release tag from its official GitHub mirror.

    Returns
    -------
    str
        Latest Boost version.
    """
    data = _http_get_json(
        "https://api.github.com/repos/boostorg/boost/releases/latest",
        github=True,
    )
    tag = data["tag_name"]
    return re.sub(r"^boost-", "", tag)


def _check_dracula_pro() -> str:
    """Check the latest known Dracula Pro package version from its public changelog.

    Returns
    -------
    str
        Latest Dracula Pro package version.
    """
    from koopa.dracula_pro import latest_version

    return latest_version()


_SPECIAL_CASES: dict[str, _AppCheckSpec] = {
    "1password-cli": _AppCheckSpec("agilebits", _check_1password_cli, ()),
    "antigravity-cli": _AppCheckSpec(
        "google",
        _check_antigravity_cli,
        (),
        extra_fields_fn=lambda _version: _fetch_antigravity_cli_extra_fields(),
    ),
    "automake": _AppCheckSpec(
        "gnu",
        lambda: _check_gnu("automake"),
        (),
        extra_fields_fn=_automake_bin_names,
    ),
    "c-ares": _AppCheckSpec("github", _check_github, ("c-ares", "c-ares")),
    "clickhouse": _AppCheckSpec("github", _check_clickhouse, ()),
    "dracula-pro": _AppCheckSpec("dracula-pro", _check_dracula_pro, ()),
    "glib": _AppCheckSpec("gitlab", _check_glib, ()),
    "attr": _AppCheckSpec(
        "dirlist",
        lambda: _check_nongnu("attr"),
        (),
    ),
    "curl": _AppCheckSpec("github", _check_github, ("curl", "curl")),
    "google-cloud-sdk": _AppCheckSpec(
        "conda",
        lambda: _check_conda("google-cloud-sdk", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "flac": _AppCheckSpec("github", _check_github, ("xiph", "flac")),
    "haskell-ghcup": _AppCheckSpec("codeberg", _check_codeberg, ("haskell", "ghcup-hs")),
    "hdf5": _AppCheckSpec("github", _check_github, ("HDFGroup", "hdf5")),
    "icu4c": _AppCheckSpec("github", _check_github, ("unicode-org", "icu")),
    "inspect": _AppCheckSpec("github", _check_github, ("Ataraxy-Labs", "inspect")),
    "isl": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing("https://libisl.sourceforge.io/", "isl"),
        (),
    ),
    "libfido2": _AppCheckSpec("github", _check_github, ("Yubico", "libfido2")),
    "lig": _AppCheckSpec("github", _check_github, ("KevenGoncalves", "lig")),
    "libtool": _AppCheckSpec("gnu", lambda: _check_gnu("libtool"), ()),
    "libyaml": _AppCheckSpec("github", _check_github, ("yaml", "libyaml")),
    "lzip": _AppCheckSpec(
        "dirlist",
        lambda: _check_nongnu("lzip"),
        (),
    ),
    "man-db": _AppCheckSpec("gitlab", _check_man_db, ()),
    "ninja": _AppCheckSpec("github", _check_github, ("ninja-build", "ninja")),
    "nmap": _AppCheckSpec("github", _check_nmap, ()),
    "neovim": _AppCheckSpec(
        "conda",
        lambda: _check_conda_configured(
            "nvim", "conda-forge", subdirs=("linux-64", "linux-aarch64", "osx-arm64")
        ),
        (),
    ),
    "tar": _AppCheckSpec("gnu", lambda: _check_gnu("tar"), ()),
    "aws-azure-login": _AppCheckSpec("npm", _check_npm, ("aws-azure-login",)),
    "aws-cli": _AppCheckSpec(
        "conda",
        lambda: _check_conda("awscli", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "vim": _AppCheckSpec(
        "conda",
        lambda: _check_conda_configured("vim", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "boost": _AppCheckSpec("github", _check_boost, ()),
    "bash": _AppCheckSpec(
        "gnu",
        lambda: _check_gnu("bash"),
        (),
    ),
    "ca-certificates": _AppCheckSpec("dirlist", _check_ca_certificates, ()),
    "elfutils": _AppCheckSpec(
        "dirlist",
        _check_elfutils,
        (),
    ),
    "expat": _AppCheckSpec("github", _check_expat, ()),
    "gcc": _make_dirlist_spec("https://mirrors.kernel.org/gnu/gcc/", "gcc-"),
    "ghostscript": _AppCheckSpec(
        "conda",
        lambda: _check_conda("ghostscript", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "git": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing(
            "https://mirrors.edge.kernel.org/pub/software/scm/git/",
            "git",
        ),
        (),
    ),
    "go": _make_dirlist_spec("https://go.dev/dl/", "go"),
    "imagemagick": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing(
            "https://imagemagick.org/archive/releases/",
            "ImageMagick",
        ),
        (),
    ),
    "hadolint": _AppCheckSpec("github", _check_github, ("hadolint", "hadolint")),
    "libedit": _AppCheckSpec("dirlist", _check_libedit, ()),
    "libidn": _AppCheckSpec(
        "gnu",
        lambda: _check_gnu("libidn2", parent="libidn"),
        (),
    ),
    "libpng": _AppCheckSpec(
        "dirlist",
        lambda: _check_sourceforge_versions("libpng/files/libpng16/", "libpng-{version}.tar.xz"),
        (),
    ),
    "nano": _AppCheckSpec("gnu", lambda: _check_gnu("nano"), ()),
    "openssl3": _make_openssl_spec("3"),
    "openssl4": _make_openssl_spec("4"),
    "perl": _AppCheckSpec("dirlist", _check_perl, ()),
    "postgresql": _AppCheckSpec(
        "conda",
        lambda: _check_conda("postgresql", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "r": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing(
            "https://cloud.r-project.org/src/base/R-4/",
            "R",
        ),
        (),
    ),
    "ruby": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing(
            "https://cache.ruby-lang.org/pub/ruby/4.0/",
            "ruby",
        ),
        (),
    ),
    "rsync": _AppCheckSpec("github", _check_github, ("RsyncProject", "rsync")),
    "sox-ng": _AppCheckSpec("codeberg", _check_codeberg, ("sox_ng", "sox_ng")),
    "rust": _AppCheckSpec("github", _check_github, ("rust-lang", "rust")),
    "pkg-config": _AppCheckSpec("dirlist", _check_pkg_config, ()),
    "screen": _AppCheckSpec("gnu", lambda: _check_gnu("screen"), ()),
    "swig": _AppCheckSpec("github", _check_github, ("swig", "swig")),
    "tcl-tk": _AppCheckSpec(
        "dirlist",
        lambda: _check_sourceforge_versions("tcl/files/Tcl/", "tcl{version}-src.tar.gz"),
        (),
    ),
    "liblinear": _AppCheckSpec("github", _check_liblinear, ()),
    "libheif": _AppCheckSpec("github", _check_github, ("strukturag", "libheif")),
    "libsolv": _AppCheckSpec("github", _check_libsolv, ()),
    "julia": _AppCheckSpec("github", _check_julia, ()),
    "llvm": _AppCheckSpec(
        "conda",
        lambda: _check_conda("llvm", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "mpdecimal": _AppCheckSpec("dirlist", _check_mpdecimal, ()),
    "msgpack": _AppCheckSpec("github", _check_msgpack, ()),
    "openjpeg": _AppCheckSpec("github", _check_github, ("uclouvain", "openjpeg")),
    "openssh": _AppCheckSpec(
        "conda",
        lambda: _check_conda("openssh", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "r-devel": _AppCheckSpec("svn", _check_r_devel, (), batch_size=100),
    "staden-io-lib": _AppCheckSpec("github", _check_staden_io_lib, ()),
    "taglib": _AppCheckSpec("github", _check_github, ("taglib", "taglib")),
    "temurin": _AppCheckSpec("adoptium", _check_temurin, ()),
    "uv": _AppCheckSpec("pypi", _check_pypi, ("uv",)),
    "wget2": _AppCheckSpec(
        "gnu",
        lambda: _check_gnu("wget2", parent="wget"),
        (),
    ),
    "woff2": _AppCheckSpec(
        "conda",
        lambda: _check_conda("woff2", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "anaconda": _AppCheckSpec("dirlist", _check_anaconda, ()),
    "apache-arrow": _AppCheckSpec(
        "github",
        lambda: _sanitize_github_tag(
            _http_get_json(
                "https://api.github.com/repos/apache/arrow/releases/latest",
                github=True,
            )["tag_name"],
            "apache-arrow",
        ),
        (),
    ),
    "apache-spark": _AppCheckSpec(
        "dirlist",
        lambda: _check_apache_dirlist("spark"),
        (),
    ),
    "bfg": _AppCheckSpec("github", _check_github, ("rtyley", "bfg-repo-cleaner")),
    "cloudbiolinux": _AppCheckSpec(
        "github",
        lambda: _check_github_head("chapmanb", "cloudbiolinux"),
        (),
    ),
    "conda": _AppCheckSpec("dirlist", _check_miniconda, ()),
    "dash": _AppCheckSpec("dirlist", _check_dash, ()),
    "doom-emacs": _AppCheckSpec(
        "github",
        lambda: _check_github_head("doomemacs", "doomemacs"),
        (),
    ),
    "dotfiles": _AppCheckSpec(
        "github",
        lambda: _check_github_head("acidgenomics", "dotfiles"),
        (),
    ),
    "ensembl-perl-api": _AppCheckSpec("github", _check_ensembl, ()),
    "fltk": _AppCheckSpec("github", _check_fltk, ()),
    "freetype": _AppCheckSpec("github", _check_freetype, ()),
    "haskell-cabal": _AppCheckSpec(
        "github",
        lambda: _sanitize_github_tag(
            _http_get_json(
                "https://api.github.com/repos/haskell/cabal/releases/latest",
                github=True,
            )["tag_name"],
            "cabal-install",
        ),
        (),
    ),
    "jpeg": _AppCheckSpec("dirlist", _check_jpeg, ()),
    "krb5": _AppCheckSpec("dirlist", _check_krb5, ()),
    "lame": _AppCheckSpec(
        "conda",
        lambda: _check_conda("lame", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "libev": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing(
            "http://dist.schmorp.de/libev/",
            "libev",
        ),
        (),
    ),
    "libvterm": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing(
            "https://www.leonerd.org.uk/code/libvterm/",
            "libvterm",
        ),
        (),
    ),
    "luajit": _AppCheckSpec(
        "github",
        lambda: _check_github_head("LuaJIT", "LuaJIT"),
        (),
    ),
    "nim": _AppCheckSpec(
        "conda",
        lambda: _check_conda("nim", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "openldap": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing(
            "https://www.openldap.org/software/download/OpenLDAP/openldap-release/",
            "openldap",
        ),
        (),
    ),
    "password-store": _AppCheckSpec("github", _check_github, ("zx2c4", "password-store")),
    "pbzip2": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing(
            "https://launchpad.net/pbzip2/+download",
            "pbzip2",
            timeout=30,
        ),
        (),
    ),
    "emacs-prelude": _AppCheckSpec(
        "github",
        lambda: _check_github_head("bbatsov", "prelude"),
        (),
    ),
    "readline": _AppCheckSpec(
        "gnu",
        lambda: _check_gnu("readline"),
        (),
    ),
    "spacemacs": _AppCheckSpec(
        "github",
        lambda: _check_github_head("syl20bnr", "spacemacs", branch="develop"),
        (),
    ),
    "sqlite": _AppCheckSpec("dirlist", _check_sqlite, ()),
    "udunits": _AppCheckSpec("github", _check_github, ("Unidata", "UDUNITS-2")),
    "aspera-connect": _AppCheckSpec("dirlist", _check_aspera_connect, ()),
    "autodock-adfr": _AppCheckSpec(
        "dirlist",
        lambda: "1.0",
        (),
    ),
    "bcl2fastq": _AppCheckSpec(
        "dirlist",
        lambda: "2.20",
        (),
    ),
    "illumina-ica-cli": _AppCheckSpec("dirlist", _check_illumina_ica_cli, ()),
    "pkgconf": _AppCheckSpec(
        "conda",
        lambda: _check_conda("pkgconf", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "ont-guppy": _AppCheckSpec("dirlist", _check_ont_guppy, ()),
    "cellranger": _AppCheckSpec("github", _check_github, ("10XGenomics", "cellranger")),
    "r-gfortran": _AppCheckSpec("dirlist", _check_r_gfortran, ()),
    "r-xcode-openmp": _AppCheckSpec("dirlist", _check_r_xcode_openmp, ()),
    "rstudio-server": _AppCheckSpec("github", _check_rstudio_server, ()),
    "shiny-server": _AppCheckSpec("github", _check_github, ("rstudio", "shiny-server")),
    "unzip": _AppCheckSpec(
        "dirlist",
        lambda: "6.0",
        (),
    ),
    "zip": _AppCheckSpec(
        "dirlist",
        lambda: _check_sourceforge_versions(
            "infozip/files/Zip%203.x%20%28latest%29/", "zip{version_nodot}.tar.gz"
        ),
        (),
    ),
    "bcl-convert": _AppCheckSpec("dirlist", _check_bcl_convert, ()),
    "cloud-sql-proxy": _AppCheckSpec(
        "conda",
        lambda: _check_conda("cloud-sql-proxy", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "dask": _AppCheckSpec("pypi", _check_pypi, ("dask",)),
    "datafusion": _AppCheckSpec(
        "conda",
        lambda: _check_conda("datafusion", "conda-forge", subdirs=("linux-64", "osx-arm64")),
        (),
    ),
    "zsh": _AppCheckSpec(
        "dirlist",
        lambda: _check_directory_listing("https://www.zsh.org/pub/", "zsh"),
        (),
    ),
}


def _classify_generic(  # noqa: PLR0911
    source: str,
    name: str,
    info: dict,
    args: dict,
    urls: list[str],
) -> _AppCheckSpec | None:
    if source == "conda":
        pkg = _get_str(args, "name") or name
        channel = _infer_conda_channel(name, urls)
        supported = info.get("supported", {})
        subdirs = ("linux-64", "osx-arm64") if supported.get("macos-arm64", True) else ("linux-64",)
        return _AppCheckSpec(
            "conda",
            lambda p=pkg, c=channel, s=subdirs: _check_conda(p, c, subdirs=s),
            (),
        )
    if source == "pypi":
        pkg = _resolve_pypi_name(name, args, urls)
        return _AppCheckSpec("pypi", _check_pypi, (pkg,))
    if source == "gnu":
        pkg_name = _get_str(args, "package_name") or name
        parent = _get_str(args, "parent_name") or ""
        non_gnu = _get_str(args, "non_gnu_mirror") == "true"
        return _AppCheckSpec(
            "gnu",
            lambda p=pkg_name, pa=parent, ng=non_gnu: _check_gnu(p, parent=pa, non_gnu_mirror=ng),
            (),
        )
    if source == "npm":
        pkg = _get_str(args, "name") or name
        return _AppCheckSpec("npm", _check_npm, (pkg,))
    if source == "crates":
        return _AppCheckSpec("crates", _check_crates, (name,))
    if source == "rubygems":
        return _AppCheckSpec("rubygems", _check_rubygems, (name,))
    if source == "metacpan":
        cpan_path = _get_str(args, "cpan_path")
        if cpan_path:
            dist = cpan_path.split("/")[-1]
            return _AppCheckSpec("metacpan", _check_metacpan, (dist,))
        return None
    return None


def _get_str(d: dict, key: str) -> str:
    val = d.get(key, "")
    if isinstance(val, list):
        return val[0] if val else ""
    return val


def _infer_conda_channel(name: str, urls: list[str]) -> str:
    data = import_app_json()
    entry = data.get(name, {})
    if isinstance(entry, dict):
        ch = entry.get("conda_channel")
        if ch:
            return ch
    for url in urls:
        if "bioconda" in url:
            return "bioconda"
    return "conda-forge"


def _resolve_pypi_name(name: str, args: dict, urls: list[str]) -> str:
    pip_name = _get_str(args, "pip_name")
    if pip_name:
        return re.sub(r"\[.*\]", "", pip_name)
    egg_name = _get_str(args, "egg_name")
    if egg_name:
        return egg_name.replace("_", "-")
    for url in urls:
        m = re.search(r"pypi\.org/project/([^/]+)", url)
        if m:
            return m.group(1)
    return name


def _classify_by_registry_url(name: str, args: dict, urls: list[str]) -> _AppCheckSpec | None:
    """Classify by a package-registry URL, as a last resort.

    Catches apps with a bespoke installer module (so the ``_GENERIC_INSTALLER_MAP``
    suffix match never fires) but whose ``url`` list still points at a public
    registry, e.g. playwright: a dedicated installer downloads its Chromium build
    after the pip install, so it doesn't route through ``_python_pkg``.

    Parameters
    ----------
    name : str
        Application name.
    args : dict
        App's ``installer_args`` entry from app.json.
    urls : list[str]
        App's ``url`` list from app.json.

    Returns
    -------
    _AppCheckSpec | None
        A pypi version-check strategy if a PyPI project URL is found, else None.
    """
    for url in urls:
        if "pypi.org/project/" in url:
            pkg = _resolve_pypi_name(name, args, urls)
            return _AppCheckSpec("pypi", _check_pypi, (pkg,))
    return None


def _cache_hit_result(
    app_name: str,
    version: str,
    cached: str,
    spec: _AppCheckSpec,
    excluded: tuple[str, ...],
    gran: str | None,
    info: dict[str, Any],
) -> tuple[VersionCheckResult, str | None] | None:
    """Resolve a cached latest-version lookup into a result, or None on a cache miss.

    Mirrors the terminal branches of `_run_check` for a value already in
    `_VersionCache`: a hold from `_hold_reason`, a SHA match, or a semver
    match. Returns None when none of those apply, so the caller falls
    through to a fresh network check.

    Parameters
    ----------
    app_name : str
        Application name.
    version : str
        Currently pinned version.
    cached : str
        Latest version read from the on-disk cache.
    spec : _AppCheckSpec
        App's version-check strategy, used only for its ``source``.
    excluded : tuple[str, ...]
        App's ``version_exclude`` list from app.json.
    gran : str | None
        App's ``version_granularity`` setting (e.g. ``"minor"``), or None.
    info : dict[str, Any]
        App's entry from app.json.

    Returns
    -------
    tuple[VersionCheckResult, str | None] | None
        A ``(result, hold_message)`` pair if the cached value resolves the
        app, else None on a cache miss. The message is empty for a silent hold.
    """
    # Only a genuine change is eligible for a hold, mirroring the same guard in
    # _run_check: a cached value equal to the pin has nothing to hold, and
    # would otherwise mis-trigger version_granularity.
    if sanitize_version(cached) != sanitize_version(version):
        held = _hold_reason(app_name, version, cached, excluded, gran, info)
        if held is not None:
            return VersionCheckResult(app_name, version, version, spec.source, None), held
    if _SHA_RE.match(cached) or _VERSION_RE.match(cached):
        return VersionCheckResult(app_name, version, cached, spec.source, None), None
    return None


# ── Orchestrator ──────────────────────────────────────────────────────


def check_app_versions(  # noqa: C901, PLR0915
    *,
    source_filter: str | None = None,
    name_filter: list[str] | None = None,
    max_workers: int = 16,
    reset_cache: bool = False,
) -> list[VersionCheckResult]:
    """Check upstream versions for all apps in app.json.

    Parameters
    ----------
    source_filter : str | None, optional
        Only check apps whose classified source matches this value.
    name_filter : list[str] | None, optional
        Only check apps whose name is in this list.
    max_workers : int, optional
        Maximum number of concurrent version-check threads.
    reset_cache : bool, optional
        If True, discard cached results for the apps being checked.

    Returns
    -------
    list[VersionCheckResult]
        One result per app considered, including unsupported and cached apps.
    """
    from koopa.text import plural

    if _github_token is None:
        msg = (
            "GitHub token is not available."
            "\nChecked: GITHUB_TOKEN, GH_TOKEN, and 'gh auth token'."
            "\nEither set GITHUB_TOKEN or authenticate the GitHub CLI:"
            "\n    gh auth login"
        )
        raise RuntimeError(msg)
    json_data = import_app_json()
    # Report every version_exclude hold's health up front, regardless of name_filter,
    # so a dead or contradictory hold surfaces on every run, not just when the held
    # app itself is in scope.
    _print_version_exclude_audit(*_audit_version_excludes(json_data))
    cache = _VersionCache()
    specs: list[tuple[str, str, _AppCheckSpec]] = []
    unsupported: list[VersionCheckResult] = []
    holds: dict[str, tuple[str, ...]] = {}
    granularity: dict[str, str | None] = {}
    infos: dict[str, dict[str, Any]] = {}
    for app_name, info in sorted(json_data.items()):
        if name_filter and app_name not in name_filter:
            continue
        if info.get("alias_of"):
            continue
        if info.get("removed", False):
            continue
        if info.get("version_pin", False):
            continue
        version = info.get("version", "")
        if not version:
            unsupported.append(VersionCheckResult(app_name, "", None, "none", "no version"))
            continue
        spec = classify_app(app_name, info)
        if spec is None:
            unsupported.append(VersionCheckResult(app_name, version, None, "unsupported", None))
            continue
        if source_filter and spec.source != source_filter:
            continue
        holds[app_name] = tuple(info.get("version_exclude", ()))
        granularity[app_name] = info.get("version_granularity")
        infos[app_name] = info
        specs.append((app_name, version, spec))
    results: list[VersionCheckResult] = list(unsupported)
    if not specs:
        return results
    if reset_cache:
        names = [name for name, _, _ in specs] if name_filter or source_filter else None
        cache.reset(names)
    to_check: list[tuple[str, str, _AppCheckSpec]] = []
    hold_messages: list[str] = []
    for app_name, version, spec in specs:
        if cache is not None:
            cached = cache.get(app_name, spec.source)
            if cached is not None and not (_is_prerelease(cached) and not _is_prerelease(version)):
                hit = _cache_hit_result(
                    app_name,
                    version,
                    cached,
                    spec,
                    holds.get(app_name, ()),
                    granularity.get(app_name),
                    infos.get(app_name, {}),
                )
                if hit is not None:
                    result, held = hit
                    if held:
                        hold_messages.append(held)
                    results.append(result)
                    continue
        to_check.append((app_name, version, spec))
    cached_count = len(specs) - len(to_check)
    total = len(to_check)
    if not to_check:
        for held in sorted(hold_messages):
            print(held, file=sys.stderr)
        if cached_count:
            print(
                f"All {cached_count} apps resolved from cache.",
                file=sys.stderr,
            )
        results.sort(key=lambda r: r.name)
        return results

    try:
        from tqdm import tqdm  # pyright: ignore[reportMissingModuleSource]

        pbar = tqdm(
            total=total,
            desc=f"Checking ({cached_count} cached)",
            unit="app",
            dynamic_ncols=True,
        )
    except ModuleNotFoundError:
        pbar = None
        n_uncached = len(to_check)
        msg = f"Checking {n_uncached} {plural(n_uncached, 'app')}..."
        if cached_count:
            msg += f" ({cached_count} cached)"
        print(msg, file=sys.stderr)

    def _run_check(
        app_name: str, current: str, spec: _AppCheckSpec
    ) -> tuple[VersionCheckResult, str | None]:
        try:
            latest = spec.check_fn(*spec.args)
            if not (_VERSION_RE.match(latest) or _SHA_RE.match(latest)):
                msg = f"Invalid version string for {app_name}: {latest!r}"
                raise RuntimeError(msg)
            if spec.batch_size is not None:
                latest = _apply_batch_version(latest, current, spec.batch_size)
            # Suppress an upstream pre-release (e.g. a beta published as GitHub's
            # "latest") unless this app is itself pinned to a pre-release. Do not
            # cache it, and report no update so is_outdated stays False.
            if _is_prerelease(latest) and not _is_prerelease(current):
                return VersionCheckResult(app_name, current, current, spec.source, None), None
            current_san = sanitize_version(current)
            latest_san = sanitize_version(latest)
            # Only a genuine change is eligible for a hold: current_san == latest_san
            # already means nothing would be written, so there is nothing to hold.
            if current_san != latest_san:
                held = _hold_reason(
                    app_name,
                    current,
                    latest,
                    holds.get(app_name, ()),
                    granularity.get(app_name),
                    infos.get(app_name, {}),
                )
                if held is not None:
                    return VersionCheckResult(app_name, current, current, spec.source, None), held
            if cache is not None:
                cache.put(app_name, latest, spec.source)
            # No live "name: old -> new" message here: print_report already lists
            # every outdated and pinned-too-high app, sorted, with its source.
            return VersionCheckResult(app_name, current, latest, spec.source, None), None
        except _NetworkUnavailableError:
            return VersionCheckResult(
                app_name, current, None, spec.source, "check failed (network unavailable)"
            ), None
        except Exception as exc:
            friendly = _friendly_network_error(exc)
            error_str = friendly if friendly else str(exc)
            return VersionCheckResult(app_name, current, None, spec.source, error_str), None

    completed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_run_check, app_name, version, spec): app_name
            for app_name, version, spec in to_check
        }
        for future in as_completed(futures):
            result, msg = future.result()
            results.append(result)
            if msg:
                hold_messages.append(msg)
            if pbar is not None:
                pbar.update(1)
            else:
                completed += 1
                if completed % 50 == 0 or completed == total:
                    print(
                        f"  [{completed}/{total}] checked...",
                        file=sys.stderr,
                    )
    if pbar is not None:
        pbar.close()
    for held in sorted(hold_messages):
        print(held, file=sys.stderr)
    if cache is not None:
        cache.save()
    results.sort(key=lambda r: r.name)
    return results


# ── Reporting ─────────────────────────────────────────────────────────


def print_report(results: list[VersionCheckResult]) -> None:
    """Print a human-readable version check report.

    Parameters
    ----------
    results : list[VersionCheckResult]
        Version check results to report on.
    """
    outdated = [r for r in results if r.is_outdated]
    pinned_too_high = [r for r in results if r.is_pinned_too_high]
    current = [
        r
        for r in results
        if r.latest_version is not None and not r.is_outdated and not r.is_pinned_too_high
    ]
    failed = [r for r in results if r.error is not None and r.source != "unsupported"]
    unsupported = [r for r in results if r.source in ("unsupported", "none")]
    print()
    if outdated:
        print(f"Outdated ({len(outdated)}):")
        display = {
            r.name: (_short_sha(r.current_version), _short_sha(r.latest_version or ""))
            for r in outdated
        }
        name_w = max(len(r.name) for r in outdated)
        cur_w = max(len(display[r.name][0]) for r in outdated)
        for r in sorted(outdated, key=lambda x: x.name):
            cur, latest = display[r.name]
            print(f"  {r.name:<{name_w}}  {cur:>{cur_w}}  ->  {latest}  ({r.source})")
        print()
    if pinned_too_high:
        print(f"Pinned too high ({len(pinned_too_high)}):")
        display = {
            r.name: (_short_sha(r.current_version), _short_sha(r.latest_version or ""))
            for r in pinned_too_high
        }
        name_w = max(len(r.name) for r in pinned_too_high)
        cur_w = max(len(display[r.name][0]) for r in pinned_too_high)
        for r in sorted(pinned_too_high, key=lambda x: x.name):
            cur, latest = display[r.name]
            print(f"  {r.name:<{name_w}}  {cur:>{cur_w}}  (latest stable: {latest})  ({r.source})")
        print()
    if failed:
        print(f"Failed ({len(failed)}):")
        for r in sorted(failed, key=lambda x: x.name):
            print(f"  {r.name}: {r.error}")
        print()
    if unsupported:
        print(f"Unsupported ({len(unsupported)}):")
        for r in sorted(unsupported, key=lambda x: x.name):
            print(f"  {r.name}: {r.current_version}")
        print()
    print(f"Up to date: {len(current)}")
    print(f"Outdated: {len(outdated)}")
    print(f"Pinned too high: {len(pinned_too_high)}")
    print(f"Failed: {len(failed)}")
    print(f"Unsupported: {len(unsupported)}")


def print_json_report(results: list[VersionCheckResult]) -> None:
    """Print a JSON-formatted version check report.

    Parameters
    ----------
    results : list[VersionCheckResult]
        Version check results to report on.
    """
    outdated = [asdict(r) for r in results if r.is_outdated]
    pinned_too_high = [asdict(r) for r in results if r.is_pinned_too_high]
    current = [
        asdict(r)
        for r in results
        if r.latest_version is not None and not r.is_outdated and not r.is_pinned_too_high
    ]
    failed = [asdict(r) for r in results if r.error is not None and r.source != "unsupported"]
    unsupported = [asdict(r) for r in results if r.source in ("unsupported", "none")]
    print(
        json.dumps(
            {
                "outdated": outdated,
                "pinned_too_high": pinned_too_high,
                "up_to_date": current,
                "failed": failed,
                "unsupported": unsupported,
            },
            indent=2,
        )
    )


# ── app.json updater ─────────────────────────────────────────────────


def _has_acidgenomics_aws() -> bool:
    """Return True if the acidgenomics AWS profile is present in ~/.aws/credentials.

    Returns
    -------
    bool
        True if an ``[acidgenomics]`` section exists in the credentials file.
    """
    import re

    credentials = os.path.join(os.path.expanduser("~"), ".aws", "credentials")
    if not os.path.isfile(credentials):
        return False
    with open(credentials) as f:
        return bool(re.search(r"^\[acidgenomics\]$", f.read(), re.MULTILINE))


def _expand_src_url(template: str, version: str) -> str:
    """Expand a src_url template with version components.

    Parameters
    ----------
    template : str
        ``src_url`` template string with ``{version}``-style placeholders.
    version : str
        Version to substitute into the template.

    Returns
    -------
    str
        Expanded URL.
    """
    import datetime

    parts = version.split(".")
    major = parts[0] if len(parts) > 0 else ""
    minor = parts[1] if len(parts) > 1 else ""
    patch = parts[2] if len(parts) > 2 else ""
    major_minor = f"{major}.{minor}" if minor else major
    version_underscore = version.replace(".", "_")
    version_nodot = version.replace(".", "")
    version_kebab = version.replace(".", "-")
    try:
        file_version = f"{major}{int(minor):02d}{int(patch):02d}00"
    except ValueError:
        file_version = ""
    year = str(datetime.datetime.now(tz=datetime.UTC).year)
    return template.format(
        version=version,
        major=major,
        minor=minor,
        patch=patch,
        major_minor=major_minor,
        version_underscore=version_underscore,
        version_nodot=version_nodot,
        version_kebab=version_kebab,
        year=year,
        file_version=file_version,
    )


def _missing_src_urls(entry: dict[str, Any], version: str) -> list[str]:
    """Return which of an app's expanded source URLs are confirmed absent.

    Checks the app's ``src_url`` and every ``extra_src_urls`` entry, expanded
    for the given version, against the upstream server.

    Parameters
    ----------
    entry : dict[str, Any]
        App's app.json entry.
    version : str
        Version to check for.

    Returns
    -------
    list[str]
        Expanded URLs confirmed missing (HTTP 404 or 410). Empty if every
        templated URL is present.
    """
    templates = [entry.get("src_url", ""), *entry.get("extra_src_urls", [])]
    return [
        url
        for url in (_expand_src_url(t, version) for t in templates if t)
        if _http_url_missing(url)
    ]


def _mirror_src_to_s3(
    name: str, version: str, src_url_template: str, *, strict: bool = False, quiet: bool = False
) -> None:
    """Download source tarball and upload to the private koopa S3 src/ mirror.

    Also upload and/or vendor.

    Parameters
    ----------
    name : str
        Application name.
    version : str
        Version to mirror.
    src_url_template : str
        ``src_url`` template string to expand and download from.
    strict : bool, optional
        If True, raise on download or upload failure instead of warning.
    quiet : bool, optional
        If True, suppress success messages.
    """
    import tempfile
    import time

    from koopa.download import _derive_filename, download_with_mirror
    from koopa.vendor import vendor_config, vendor_push_src

    url = _expand_src_url(src_url_template, version)
    filename = _derive_filename(url)
    from koopa.aws import koopa_s3_bucket

    s3_key = f"s3://{koopa_s3_bucket('koopa')}/src/{name}/{filename}"
    with tempfile.TemporaryDirectory() as tmp:
        local = os.path.join(tmp, filename)
        try:
            # Always quiet: curl's progress table and the temp-path "Downloading"
            # line are noise here, independent of whether the caller wants the
            # "Uploaded" success message below (that is what `quiet` controls).
            download_with_mirror(
                url,
                name,
                filename,
                output=local,
                quiet=True,
                skip_koopa_mirror=True,
                max_time=None,
            )
        except Exception as exc:
            if strict:
                raise RuntimeError(f"Download failed for '{name}': {exc}") from exc
            print(f"  Mirror upload skipped for '{name}': download failed: {exc}", file=sys.stderr)
            return
        max_attempts = 3
        result = subprocess.CompletedProcess(args=[], returncode=1)
        for attempt in range(1, max_attempts + 1):
            result = subprocess.run(
                ["aws", "s3", "cp", local, s3_key, "--profile", "acidgenomics"],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode == 0:
                if not quiet:
                    print(f"  Uploaded '{name}' source to {s3_key}", file=sys.stderr)
                break
            if attempt < max_attempts:
                time.sleep(2**attempt)
        else:
            msg = f"S3 upload failed for '{name}': {result.stderr.strip()}"
            if strict:
                raise RuntimeError(msg)
            print(f"  {msg}", file=sys.stderr)
            return
        if vendor_config() is not None:
            try:
                vendor_push_src(local, name, filename)
                if not quiet:
                    print(f"  Uploaded '{name}' source to vendor mirror.", file=sys.stderr)
            except Exception as exc:
                msg = f"Vendor upload failed for '{name}': {exc}"
                if strict:
                    raise RuntimeError(msg) from exc
                print(f"  {msg}", file=sys.stderr)


@lru_cache(maxsize=1)
def _pip_index_url() -> str:
    """Return the configured pip index URL, defaulting to public PyPI.

    Checks ``PIP_INDEX_URL`` first, then falls back to ``pip config get
    global.index-url``. Public PyPI is the default when neither is set, so
    every pip-installed app is checked against the same index that pip will
    use during installation.

    Returns
    -------
    str
        Configured pip index URL, or public PyPI if none is configured.
    """
    url = os.environ.get("PIP_INDEX_URL")
    if not url:
        try:
            result = subprocess.run(
                ["pip", "config", "get", "global.index-url"],
                capture_output=True,
                text=True,
                check=True,
            )
        except subprocess.CalledProcessError, OSError:
            return "https://pypi.org/simple"
        url = result.stdout.strip()
    if not url:
        return "https://pypi.org/simple"
    return url


def _index_has_version(index_url: str, package: str, version: str) -> bool:
    """Return whether *version* of *package* is present on a PEP 503 index.

    Fails open (returns True) on any network or HTTP error, since a hold
    caused by the index blinking is worse than the stale-pin bug this gate
    fixes.

    Parameters
    ----------
    index_url : str
        Base URL of the PEP 503 index.
    package : str
        Package name to look up.
    version : str
        Version to check for.

    Returns
    -------
    bool
        True if ``version`` is present on the index, or if the index could
        not be queried.
    """
    return _index_version_link(index_url, package, version)[0]


def _index_version_link(index_url: str, package: str, version: str) -> tuple[bool, str | None]:
    """Return whether a version is listed and its first matching file URL.

    Network errors fail open. A version listed without a downloadable link is
    still considered present, leaving the download probe to fail open too.

    Parameters
    ----------
    index_url : str
        Base URL of the PEP 503 index.
    package : str
        Package name to look up.
    version : str
        Version to look up.

    Returns
    -------
    has_version : bool
        Whether the version is listed.
    file_url : str | None
        First matching file URL, if one is listed.
    """
    normalized = re.sub(r"[-_.]+", "-", package).lower()
    page_url = f"{index_url.rstrip('/')}/{normalized}/"
    try:
        body = _http_get_text(page_url)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
        print(f"Warning: could not query pip index for {package!r}: {exc}", file=sys.stderr)
        return True, None
    name_pattern = "[-_.]+".join(re.escape(part) for part in normalized.split("-"))
    escaped = re.escape(version)
    pattern = re.compile(rf"{name_pattern}[-_]{escaped}(?:[-_.]|\.tar|\.whl|\.zip)", re.IGNORECASE)
    link_matches = re.finditer(r"""<a\b[^>]*\bhref\s*=\s*['"]([^'"]+)['"]""", body, re.I)
    for match in link_matches:
        href = match.group(1)
        if pattern.search(urllib.parse.unquote(href)):
            return True, urllib.parse.urljoin(page_url, href)
    return False, None


def _netrc_authorization(url: str) -> str | None:
    """Return Basic authorization for an exact-host entry in the user's netrc.

    Parameters
    ----------
    url : str
        Package file URL whose host must match a netrc machine entry exactly.

    Returns
    -------
    str | None
        Basic authorization header, or None when no exact-host credentials exist.
    """
    host = urllib.parse.urlparse(url).hostname
    if not host:
        return None
    path = os.path.expanduser(os.environ.get("NETRC", "~/.netrc"))
    try:
        credentials = netrc.netrc(path).hosts.get(host.lower())
    except FileNotFoundError:
        return None
    except OSError, netrc.NetrcParseError:
        print(
            "Warning: could not read netrc credentials; download probe will be unauthenticated.",
            file=sys.stderr,
        )
        return None
    if credentials is None:
        return None
    login, _account, password = credentials
    if login is None or password is None:
        return None
    value = base64.b64encode(f"{login}:{password}".encode()).decode("ascii")
    return f"Basic {value}"


def _index_download_status(url: str) -> int | None:
    """Probe a package-index file URL with a single ranged request.

    Network errors and server errors other than 401/403/404 fail open.

    Parameters
    ----------
    url : str
        Package file URL taken from the configured index's simple page.

    Returns
    -------
    int | None
        HTTP status, or None when the request failed for a non-availability reason.
    """
    req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
    req.add_header("User-Agent", "koopa-version-checker")
    authorization = _netrc_authorization(url)
    if authorization:
        req.add_header("Authorization", authorization)
    _rate_default.wait()
    try:
        with urllib.request.urlopen(req, timeout=15, context=_ssl_ctx) as resp:
            resp.read(1)
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code if exc.code in (401, 403, 404) else None
    except urllib.error.URLError, OSError:
        return None


def _src_url_hold_message(
    app_name: str, current: str, latest: str, info: dict[str, Any]
) -> str | None:
    """Return a hold message if `latest`'s source tarball is not yet published.

    Mirrors `_pip_index_hold_message`, but for a hold discovered by probing
    the app's `src_url` and `extra_src_urls`, expanded for `latest`, instead
    of querying a pip index. Checking this before `is_outdated` is computed
    keeps an app whose upstream release directory exists but whose tarball
    does not out of the "Outdated" report, instead of re-reporting the same
    unpublished bump on every run.

    Parameters
    ----------
    app_name : str
        Application name.
    current : str
        Currently pinned version.
    latest : str
        Latest version detected upstream.
    info : dict[str, Any]
        App's entry from app.json.

    Returns
    -------
    str | None
        Hold message explaining why the pin was not bumped, or None if the
        bump should proceed.
    """
    if not _missing_src_urls(info, latest):
        return None
    if app_name == "apache-arrow":
        return ""
    return f"{app_name}: {latest} available upstream; source not published, pin held at {current}"


def _pip_index_hold_message(
    app_name: str, current: str, latest: str, info: dict[str, Any]
) -> str | None:
    """Return a hold message if `latest` is not yet on the pip index.

    Mirrors `_held_message`, but for a hold discovered by querying the
    configured pip index instead of a static `version_exclude` list. Checking
    this before `is_outdated` is computed keeps a pip-installed app that the
    index has not caught up to out of the "Outdated" report, instead of
    re-reporting the same unreachable bump on every run.

    Parameters
    ----------
    app_name : str
        Application name.
    current : str
        Currently pinned version.
    latest : str
        Latest version detected upstream.
    info : dict[str, Any]
        App's entry from app.json.

    Returns
    -------
    str | None
        Hold message explaining why the pin was not bumped, or None if the
        bump should proceed.
    """
    if PYTHON_INSTALLERS.get(app_name, "") not in PIP_VERSIONED_INSTALLERS:
        return None
    index_url = _pip_index_url()
    pkg = _resolve_pypi_name(app_name, info.get("installer_args", {}), info.get("url", []))
    has_version, file_url = _index_version_link(index_url, pkg, latest)
    if not has_version:
        return (
            f"{app_name}: {latest} available upstream; not on the "
            f"configured pip index, pin held at {current}"
        )
    if file_url is None:
        return None
    status = _index_download_status(file_url)
    if status in (401, 403, 404):
        return (
            f"{app_name}: {latest} is listed on the configured pip index but not downloadable "
            f"(HTTP {status}), pin held at {current}"
        )
    return None


def _github_sha_hold_message(
    app_name: str, current: str, latest: str, info: dict[str, Any]
) -> str | None:
    """Return a hold message if the pinned commit is not behind the upstream HEAD.

    A SHA-pinned app tracks the default branch of its GitHub repo. A pin
    taken from another branch (e.g. ``develop``) can sit ahead of that
    branch, and ``VersionCheckResult.is_outdated`` treats any different SHA
    as newer, so the check would otherwise write a downgrade. Asks the GitHub
    compare API whether `current` is behind `latest`. A failed request does
    not hold the pin.

    Parameters
    ----------
    app_name : str
        Application name.
    current : str
        Currently pinned commit SHA.
    latest : str
        Latest commit SHA detected upstream.
    info : dict[str, Any]
        App's entry from app.json.

    Returns
    -------
    str | None
        Hold message explaining why the pin was not bumped, or None if the
        bump should proceed.
    """
    if not (_SHA_RE.match(current) and _SHA_RE.match(latest)):
        return None
    for url in info.get("url", []):
        m = re.match(r"^https://github\.com/([^/]+)/([^/]+?)/?$", url)
        if m is None:
            continue
        owner, repo = m.groups()
        try:
            data = _http_get_json(
                f"https://api.github.com/repos/{owner}/{repo}/compare/{latest}...{current}",
                github=True,
            )
        except urllib.error.HTTPError:
            return None
        status = data.get("status")
        if status == "ahead":
            return f"{app_name}: pin {current[:7]} is ahead of upstream {latest[:7]}; pin held"
        if status == "diverged":
            return (
                f"{app_name}: pin {current[:7]} has diverged from upstream {latest[:7]}; pin held"
            )
        return None
    return None


def update_app_json(results: list[VersionCheckResult], *, s3_upload: bool = False) -> int:
    """Update app.json with latest versions and return count of changes.

    Parameters
    ----------
    results : list[VersionCheckResult]
        Version check results to apply.
    s3_upload : bool, optional
        If True, warn when source-tarball mirroring is skipped because the
        ``acidgenomics`` AWS profile is unavailable.

    Returns
    -------
    int
        Number of apps whose pinned version was updated.
    """
    outdated = [r for r in results if r.is_outdated]
    json_path = Path(koopa_prefix()) / "etc" / "koopa" / "app.json"
    data = json.loads(json_path.read_text())
    if not outdated:
        print("All versions are up to date.", file=sys.stderr)
        removed = _remove_stale_version_excludes(data)
        if removed:
            export_app_json(data)
            for message in removed:
                print(message, file=sys.stderr)
        # A bootstrap pin held for the cooldown must still sync once it clears,
        # even when no app.json pin changed in this run.
        bootstrap_count = update_bootstrap(data)
        if bootstrap_count > 0:
            print(
                f"Updated {bootstrap_count} versions in bootstrap.sh.",
                file=sys.stderr,
            )
        return 0
    from koopa.app import installer_artifact_key
    from koopa.install import _has_private_access

    today = time.strftime("%Y-%m-%d")

    # version_match: apps that must move in lockstep with another app (e.g. an
    # xorg proto package that must match its library's version). Bump the whole
    # group only when every member agrees on the same target version.
    outdated_by_name = {r.name: r for r in outdated}
    lockstep_groups: dict[str, set[str]] = {}
    for name, info in data.items():
        leader = info.get("version_match")
        if leader:
            lockstep_groups.setdefault(leader, {leader}).add(name)
    held_by_match: set[str] = set()
    for members in lockstep_groups.values():
        targets = {
            outdated_by_name[m].latest_version
            if m in outdated_by_name
            else data.get(m, {}).get("version", "")
            for m in members
        }
        if len(targets) > 1:
            print(
                f"version_match group ({', '.join(sorted(members))}) disagrees "
                "on the latest version; pins held",
                file=sys.stderr,
            )
            held_by_match |= members

    count = 0
    bumped: list[VersionCheckResult] = []
    for r in outdated:
        if r.name not in data or not r.latest_version:
            continue
        if r.name in held_by_match:
            continue
        excluded = tuple(data[r.name].get("version_exclude", []))
        if _is_excluded(r.latest_version, excluded):
            print(
                f"{r.name}: {r.latest_version} available upstream; excluded, "
                f"pin held at {r.current_version}",
                file=sys.stderr,
            )
            continue
        # The pip-index availability gate now runs earlier, in check_app_versions's
        # _run_check (via _pip_index_hold_message), so a held app never reaches
        # this loop with is_outdated still True. No belt-and-braces re-check here.
        artifact_key = installer_artifact_key(r.name, r.latest_version)
        if artifact_key is not None:
            private = _has_private_access()
            staged = False
            current_staged = False
            if private:
                from koopa.aws import koopa_s3_bucket, s3_object_exists

                bucket = koopa_s3_bucket("artifacts")
                staged = s3_object_exists(bucket, artifact_key)
                current_key = installer_artifact_key(r.name, r.current_version)
                if not staged and current_key is not None:
                    current_staged = s3_object_exists(bucket, current_key)
            if not staged:
                # Hold only to protect a working install. When the current pin's
                # artifact is not staged either, holding protects nothing.
                if current_staged or not private:
                    print(
                        f"{r.name}: {r.latest_version} available upstream; "
                        f"artifact not staged, pin held at {r.current_version}",
                        file=sys.stderr,
                    )
                    continue
                print(
                    f"{r.name}: {r.latest_version} artifact not staged either; pin bumped "
                    "(stage with koopa develop push-installer)",
                    file=sys.stderr,
                )
        missing = _missing_src_urls(data[r.name], r.latest_version)
        if missing:
            if r.name != "apache-arrow":
                print(
                    f"{r.name}: {r.latest_version} available upstream; "
                    f"source not published, pin held at {r.current_version}",
                    file=sys.stderr,
                )
            continue
        data[r.name]["version"] = r.latest_version
        data[r.name]["date"] = today
        data[r.name].pop("revision", None)
        spec = _SPECIAL_CASES.get(r.name)
        if spec is not None and spec.extra_fields_fn is not None:
            extra = spec.extra_fields_fn(r.latest_version)
            data[r.name].update(extra)
        bumped.append(r)
        count += 1
    removed = _remove_stale_version_excludes(data)
    export_app_json(data)
    for message in removed:
        print(message, file=sys.stderr)
    print(f"Updated {count} app versions in app.json.", file=sys.stderr)
    bootstrap_count = update_bootstrap(data)
    if bootstrap_count > 0:
        print(
            f"Updated {bootstrap_count} versions in bootstrap.sh.",
            file=sys.stderr,
        )
    update_venv_version(outdated)
    from koopa.vendor import vendor_can_push
    from koopa.vendor import vendor_config as _vendor_config

    _do_mirror = _has_acidgenomics_aws() or (_vendor_config() is not None and vendor_can_push())
    if _do_mirror:
        from koopa.text import plural

        src_tarballs: list[tuple[str, str, str]] = []
        for r in bumped:
            if r.latest_version is None:
                continue
            src_url = data[r.name].get("src_url", "")
            if not src_url:
                continue
            src_tarballs.append((r.name, r.latest_version, src_url))
            src_tarballs.extend(
                (r.name, r.latest_version, extra_tmpl)
                for extra_tmpl in data[r.name].get("extra_src_urls", [])
            )
        n_tarballs = len(src_tarballs)
        if n_tarballs:
            print(
                f"Uploading {n_tarballs} source {plural(n_tarballs, 'tarball')} to mirror storage.",
                file=sys.stderr,
            )
        else:
            print("No source tarballs to upload to mirror storage.", file=sys.stderr)
        for name, version, src_url in src_tarballs:
            _mirror_src_to_s3(name, version, src_url)
    elif s3_upload:
        print("S3 upload skipped: 'acidgenomics' AWS profile not available.", file=sys.stderr)
    return count


_BOOTSTRAP_UV_PYTHON_COOLDOWN_DAYS = 3


def _past_bootstrap_uv_cooldown(pinned_date: str) -> bool:
    """Return whether an app.json pin date has cleared the uv-path cooldown.

    install_python_uv()'s fast path fetches a prebuilt CPython from
    python-build-standalone, which cuts its own release on a schedule
    separate from (and often behind) python.org's. Syncing bootstrap.sh's
    pin the same day app.json bumps can request a patch version
    python-build-standalone has no download for yet, forcing every host to
    fall back to a full source build. Holding the sync back for a few days
    gives python-build-standalone time to publish a matching build, the
    same way `~/.config/uv/uv.toml`'s `exclude-newer` holds back unpinned
    dependency installs.

    Parameters
    ----------
    pinned_date : str
        App.json ``date`` field (``YYYY-MM-DD``) for the pin under test.

    Returns
    -------
    bool
        True if the date is missing or unparseable (fail open), or old
        enough to clear the cooldown.
    """
    if not pinned_date:
        return True
    try:
        pinned = date.fromisoformat(pinned_date)
    except ValueError:
        return True
    return (date.today() - pinned).days >= _BOOTSTRAP_UV_PYTHON_COOLDOWN_DAYS


def _bootstrap_app_map() -> dict[str, str]:
    py_ver = (Path(koopa_prefix()) / ".python-version").read_text().strip()
    return {
        "bzip2": "bzip2",
        "libffi": "libffi",
        "openssl": "openssl3",
        "perl": "perl",
        "python": f"python{py_ver}",
        "xz": "xz",
        "zlib": "zlib",
    }


def update_bootstrap(app_data: dict[str, Any]) -> int:
    """Sync bootstrap.sh versions with app.json and bump bootstrap version.

    Parameters
    ----------
    app_data : dict[str, Any]
        Parsed app.json data, keyed by app name.

    Returns
    -------
    int
        Number of versions changed in bootstrap.sh.
    """
    bootstrap_path = Path(koopa_prefix()) / "bootstrap.sh"
    version_path = Path(koopa_prefix()) / "etc" / "koopa" / "bootstrap-version.txt"
    if not bootstrap_path.is_file():
        return 0
    text = bootstrap_path.read_text()
    count = 0
    for func_name, app_key in _bootstrap_app_map().items():
        entry = app_data.get(app_key, {})
        if not isinstance(entry, dict):
            continue
        new_version = entry.get("version", "")
        if not new_version:
            continue
        pattern = re.compile(
            rf"(install_{re.escape(func_name)}\(\) \{{\n"
            rf"    __kvar_version=')([^']+)(')",
        )
        match = pattern.search(text)
        if match and match.group(2) != new_version:
            text = pattern.sub(rf"\g<1>{new_version}\g<3>", text)
            count += 1
            label = "python (source build)" if func_name == "python" else func_name
            print(
                f"  bootstrap.sh {label}: {match.group(2)} -> {new_version}",
                file=sys.stderr,
            )
    py_app_key = _bootstrap_app_map().get("python", "")
    py_entry = app_data.get(py_app_key, {})
    if isinstance(py_entry, dict):
        py_version = py_entry.get("version", "")
        if py_version and _past_bootstrap_uv_cooldown(py_entry.get("date", "")):
            uv_pattern = re.compile(
                r"(install_python_uv\(\) \{\n"
                r"    __kvar_uv_version='[^']+'\n"
                r"    __kvar_python_version=')([^']+)(')"
            )
            uv_match = uv_pattern.search(text)
            if uv_match and uv_match.group(2) != py_version:
                text = uv_pattern.sub(rf"\g<1>{py_version}\g<3>", text)
                count += 1
                print(
                    f"  bootstrap.sh python (via uv): {uv_match.group(2)} -> {py_version}",
                    file=sys.stderr,
                )
        elif py_version:
            held_match = re.search(
                r"install_python_uv\(\) \{\n"
                r"    __kvar_uv_version='[^']+'\n"
                r"    __kvar_python_version='([^']+)'",
                text,
            )
            if held_match and held_match.group(1) != py_version:
                print(
                    f"  bootstrap.sh python (via uv): {held_match.group(1)} kept, "
                    f"{py_version} held for {_BOOTSTRAP_UV_PYTHON_COOLDOWN_DAYS}-day cooldown "
                    f"(pinned {py_entry.get('date', 'unknown')})",
                    file=sys.stderr,
                )
    uv_entry = app_data.get("uv", {})
    uv_updated = False
    if isinstance(uv_entry, dict):
        uv_version = uv_entry.get("version", "")
        if uv_version:
            uv_ver_pattern = re.compile(
                r"(install_python_uv\(\) \{\n"
                r"    __kvar_uv_version=')([^']+)(')"
            )
            uv_ver_match = uv_ver_pattern.search(text)
            if uv_ver_match and uv_ver_match.group(2) != uv_version:
                text = uv_ver_pattern.sub(rf"\g<1>{uv_version}\g<3>", text)
                uv_updated = True
                print(
                    f"  bootstrap.sh uv: {uv_ver_match.group(2)} -> {uv_version}",
                    file=sys.stderr,
                )
    if count > 0:
        bootstrap_path.write_text(text)
        today = time.strftime("%Y.%m.%d.%H%M")
        version_path.write_text(today + "\n")
        print(f"  bootstrap version: {today}", file=sys.stderr)
    elif uv_updated:
        bootstrap_path.write_text(text)
    return count


def update_venv_version(outdated: list[VersionCheckResult]) -> None:
    """Bump venv-version.txt if the Python interpreter version changed.

    Parameters
    ----------
    outdated : list[VersionCheckResult]
        Version check results considered outdated.
    """
    py_ver = (Path(koopa_prefix()) / ".python-version").read_text().strip()
    python_key = f"python{py_ver}"
    if not any(r.name == python_key for r in outdated):
        return
    version_path = Path(koopa_prefix()) / "etc" / "koopa" / "venv-version.txt"
    today = time.strftime("%Y.%m.%d.%H%M")
    version_path.write_text(today + "\n")
    print(f"  venv-version: {today}", file=sys.stderr)

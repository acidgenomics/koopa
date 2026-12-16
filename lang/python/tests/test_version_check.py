"""Unit tests for version_check internals.

Covers _is_prerelease, _friendly_network_error, and _is_retryable_network_error.
"""

import base64
import http.client
import json
import os
import ssl
import subprocess
import sys
import urllib.error
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from koopa.version import sanitize_version
from koopa.version_check import (
    VersionCheckResult,
    _AppCheckSpec,
    _audit_version_excludes,
    _automake_bin_names,
    _cache_hit_result,
    _check_conda,
    _check_conda_configured,
    _check_nmap,
    _check_npm,
    _check_pypi,
    _check_rubygems,
    _check_sourceforge_versions,
    _dead_hosts,
    _fetch_first_reachable,
    _friendly_network_error,
    _github_sha_hold_message,
    _held_message,
    _hold_reason,
    _index_download_status,
    _index_has_version,
    _is_prerelease,
    _is_retryable_network_error,
    _liblinear_tag_to_version,
    _NetworkUnavailableError,
    _past_bootstrap_uv_cooldown,
    _pip_index_hold_message,
    _pip_index_url,
    _src_url_hold_message,
    _VersionCache,
    check_app_versions,
    classify_app,
    print_report,
    update_app_json,
    update_bootstrap,
)


@pytest.fixture(autouse=True)
def _no_src_mirror(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep update_app_json off the network on a host with mirror credentials."""
    monkeypatch.setattr("koopa.version_check._has_acidgenomics_aws", lambda: False)
    monkeypatch.setattr("koopa.vendor.vendor_config", lambda: None)


# ── _is_prerelease ─────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "version",
    [
        "1.92.0.beta1",
        "1.92.0-rc1",
        "1.2.0alpha",
        "3.0.0-dev",
        "2.0.0.rc2",
        "1.0.0-preview",
        "2.0.0.snapshot",
        "1.0.0-nightly",
        "0.1.0canary",
        "1.0.0-pre",
        "1.0.0.rc",
        "2.0.0-BETA1",
        "1.0.0.RC3",
    ],
)
def test_is_prerelease_matches(version: str) -> None:
    """Pre-release markers are detected in a variety of positions."""
    assert _is_prerelease(version) is True


@pytest.mark.parametrize(
    "version",
    [
        "1.1.1w",
        "1.2.3a",
        "2.55.0",
        "1.91.0-1",
        "1.2.3",
        "1.91.0",
        "2.40.1",
        "10.0.0",
        "a0b1c2d3e4f5a0b1c2d3e4f5a0b1c2d3e4f5a0b1",  # 40-char SHA
    ],
)
def test_is_prerelease_rejects(version: str) -> None:
    """Stable versions (including single-letter suffixes) are not treated as pre-release."""
    assert _is_prerelease(version) is False


@pytest.mark.parametrize(
    "version",
    [
        "3.15.0beta2",
        "3.14.0rc1",
        "1.2.0alpha",
        "1.92.0.beta1",
    ],
)
def test_is_prerelease_survives_sanitize_version(version: str) -> None:
    """A pre-release marker must still be detected after sanitize_version().

    Regression test: sanitize_version() previously truncated pre-release
    suffixes down to a single letter (e.g. '3.15.0beta2' -> '3.15.0b'), which
    made this same _is_prerelease() check fail open in
    check_app_versions()._run_check(), letting a geos beta land in app.json.
    """
    assert _is_prerelease(sanitize_version(version)) is True


# ── _friendly_network_error ────────────────────────────────────────────────


def _make_http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("http://x", code, "phrase", http.client.HTTPMessage(), None)


@pytest.mark.parametrize("code", [429, 403, 404, 500])
def test_friendly_network_error_http_status(code: int) -> None:
    """HTTPError reports its status code."""
    assert _friendly_network_error(_make_http_error(code)) == f"check failed (HTTP {code})"


def test_friendly_network_error_timeout() -> None:
    """TimeoutError maps to network timeout."""
    assert _friendly_network_error(TimeoutError()) == "check failed (network timeout)"


def test_friendly_network_error_connection_reset() -> None:
    """ConnectionResetError maps to connection reset."""
    assert _friendly_network_error(ConnectionResetError()) == "check failed (connection reset)"


def test_friendly_network_error_ssl_timed_out() -> None:
    """SSLError containing 'timed out' maps to network timeout."""
    exc = ssl.SSLError("the connection timed out")
    assert _friendly_network_error(exc) == "check failed (network timeout)"


def test_friendly_network_error_ssl_other() -> None:
    """SSLError without 'timed out' maps to SSL error."""
    exc = ssl.SSLError("certificate verify failed")
    assert _friendly_network_error(exc) == "check failed (SSL error)"


def test_friendly_network_error_urlerror_oserror() -> None:
    """URLError wrapping an OSError maps to network error."""
    assert _friendly_network_error(urllib.error.URLError(OSError("dns failure"))) == (
        "check failed (network error)"
    )


def test_friendly_network_error_urlerror_string() -> None:
    """URLError with a string reason maps to connection error."""
    assert _friendly_network_error(urllib.error.URLError("unknown")) == (
        "check failed (connection error)"
    )


def test_friendly_network_error_non_network() -> None:
    """Non-network exceptions return None."""
    assert _friendly_network_error(ValueError("bad input")) is None


# ── _is_retryable_network_error ────────────────────────────────────────────


@pytest.mark.parametrize("code", [429, 403, 500, 503])
def test_is_retryable_http_retryable(code: int) -> None:
    """429, 403, and 5xx HTTP errors are retryable."""
    assert _is_retryable_network_error(_make_http_error(code)) is True


@pytest.mark.parametrize("code", [400, 404])
def test_is_retryable_http_not_retryable(code: int) -> None:
    """4xx errors other than 429/403 are not retryable."""
    assert _is_retryable_network_error(_make_http_error(code)) is False


def test_is_retryable_urlerror_timeout() -> None:
    """URLError wrapping a TimeoutError is retryable."""
    assert _is_retryable_network_error(urllib.error.URLError(TimeoutError())) is True


def test_is_retryable_urlerror_oserror() -> None:
    """URLError wrapping a plain OSError is not retryable."""
    assert _is_retryable_network_error(urllib.error.URLError(OSError())) is False


def test_is_retryable_ssl_error() -> None:
    """A bare SSLError is retryable."""
    assert _is_retryable_network_error(ssl.SSLError()) is True


def test_is_retryable_connection_reset() -> None:
    """A bare ConnectionResetError is retryable."""
    assert _is_retryable_network_error(ConnectionResetError()) is True


def test_is_retryable_bare_timeout_error() -> None:
    """A bare TimeoutError (e.g. a read timeout not wrapped in URLError) is retryable."""
    assert _is_retryable_network_error(TimeoutError()) is True


def test_is_retryable_value_error() -> None:
    """A non-network exception is not retryable."""
    assert _is_retryable_network_error(ValueError()) is False


# ── _check_nmap ─────────────────────────────────────────────────────────────


def test_check_nmap_returns_newest_stable_release_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nmap version checks use release tags from the official GitHub mirror."""

    def mock_http_get_json(url: str, *, github: bool = False) -> list[dict[str, str]]:
        assert url == "https://api.github.com/repos/nmap/nmap/tags?per_page=100"
        assert github is True
        return [{"name": "master"}, {"name": "v7.991"}, {"name": "v7.992"}, {"name": "v7.993rc1"}]

    monkeypatch.setattr("koopa.version_check._http_get_json", mock_http_get_json)
    assert _check_nmap() == "7.992"


# ── _check_pypi ──────────────────────────────────────────────────────────────


def _pypi_file(*, yanked: bool = False) -> dict:
    return {"yanked": yanked}


def test_check_pypi_returns_newest_stable_release(monkeypatch: pytest.MonkeyPatch) -> None:
    """A stable app release is eligible immediately. No age-based cooldown applies."""
    data = {
        "info": {"version": "2.0.0"},
        "releases": {
            "1.0.0": [_pypi_file()],
            "2.0.0": [_pypi_file()],
        },
    }
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    assert _check_pypi("example") == "2.0.0"


def test_check_pypi_ignores_yanked_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """A release whose only file is yanked is excluded from eligibility."""
    data = {
        "info": {"version": "2.0.0"},
        "releases": {
            "1.0.0": [_pypi_file(yanked=True)],
            "2.0.0": [_pypi_file()],
        },
    }
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    assert _check_pypi("example") == "2.0.0"


def test_check_pypi_skips_prerelease_releases(monkeypatch: pytest.MonkeyPatch) -> None:
    """A newer alpha/beta/rc release is never proposed over an older stable one.

    Regression: dbt and jupyterlab both got their pins walked forward through
    a 2.x alpha/beta series (e.g. 2.0.0b1 -> 2.0.0b2) because pre-releases
    were never excluded from the candidate pool.
    """
    data = {
        "info": {"version": "1.0.0"},
        "releases": {
            "1.0.0": [_pypi_file()],
            "2.0.0a1": [_pypi_file()],
            "2.0.0b1": [_pypi_file()],
            "2.0.0b2": [_pypi_file()],
        },
    }
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    assert _check_pypi("example") == "1.0.0"


def test_check_pypi_ignores_a_current_pin_stuck_on_a_prerelease(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pin already drifted onto a pre-release is not treated as eligible.

    Once a pin is stuck on e.g. `2.0.0b1`, the checker must recommend the
    latest *stable* release (so `is_pinned_too_high` can flag it), not
    another pre-release from the same series.
    """
    data = {
        "info": {"version": "1.0.0"},
        "releases": {
            "1.0.0": [_pypi_file()],
            "2.0.0b1": [_pypi_file()],
            "2.0.0b2": [_pypi_file()],
        },
    }
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    assert _check_pypi("example") == "1.0.0"


# ── _check_npm (deprecated-version skip) ─────────────────────────────────────


def test_check_npm_returns_newest_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """With nothing deprecated, the newest version wins."""
    data = {
        "dist-tags": {"latest": "2.0.0"},
        "versions": {
            "1.0.0": {},
            "2.0.0": {},
        },
    }
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    assert _check_npm("example") == "2.0.0"


def test_check_npm_skips_deprecated_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """A deprecated release is skipped in favor of the next-newest one."""
    data = {
        "dist-tags": {"latest": "2.0.0"},
        "versions": {
            "1.0.0": {},
            "2.0.0": {"deprecated": "compromised, see advisory"},
        },
    }
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    assert _check_npm("example") == "1.0.0"


def test_check_npm_falls_back_when_all_versions_deprecated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If every version is deprecated, the dist-tags latest is still returned."""
    data = {
        "dist-tags": {"latest": "2.0.0"},
        "versions": {
            "1.0.0": {"deprecated": "old"},
            "2.0.0": {"deprecated": "compromised, see advisory"},
        },
    }
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    assert _check_npm("example") == "2.0.0"


# ── _check_rubygems ───────────────────────────────────────────────────────────


def test_check_rubygems_returns_newest_release(monkeypatch: pytest.MonkeyPatch) -> None:
    """The newest release wins. No age-based cooldown gates an app's own pin."""
    data = [
        {"number": "2.0.0"},
        {"number": "1.0.0"},
    ]
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    assert _check_rubygems("example") == "2.0.0"


# ── _check_sourceforge_versions ──────────────────────────────────────────────


def test_check_sourceforge_versions_skips_a_directory_with_no_release_tarball(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A newer directory holding only rc artifacts is skipped for an older, real release.

    Regression test for tcl-tk 9.1.0: SourceForge created the ``9.1.0``
    directory ahead of the release, populated only with
    ``tcl9.1.0rc0-src.tar.gz``. The directory-name scrape alone (no
    ``filename_template``) would pick ``9.1.0``, laundering the rc marker out
    of the version string. Verifying the expected filename per directory
    catches this.
    """

    def fake_get(url: str, **_kwargs: object) -> str:
        if url.endswith("/Tcl/"):
            return '<a title="9.0.4">9.0.4</a> <a title="9.1.0">9.1.0</a>'
        if url.endswith("/9.1.0/"):
            return "tcl9.1.0rc0-src.tar.gz"
        if url.endswith("/9.0.4/"):
            return "tcl9.0.4-src.tar.gz"
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr("koopa.version_check._http_get_text", fake_get)
    version = _check_sourceforge_versions("tcl/files/Tcl/", "tcl{version}-src.tar.gz")
    assert version == "9.0.4"


def test_check_sourceforge_versions_returns_newest_directory_when_unverified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no filename_template, the newest directory name is returned unverified."""
    html = '<a title="1.6.57">1.6.57</a> <a title="1.6.58">1.6.58</a>'
    monkeypatch.setattr("koopa.version_check._http_get_text", lambda _url, **_k: html)
    assert _check_sourceforge_versions("libpng/files/libpng16/") == "1.6.58"


def test_check_sourceforge_versions_raises_when_no_directory_has_the_tarball(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A RuntimeError is raised when no candidate directory holds the expected filename."""

    def fake_get(url: str, **_kwargs: object) -> str:
        if url.endswith("/Tcl/"):
            return '<a title="9.1.0">9.1.0</a>'
        return "tcl9.1.0rc0-src.tar.gz"

    monkeypatch.setattr("koopa.version_check._http_get_text", fake_get)
    with pytest.raises(RuntimeError, match="No version"):
        _check_sourceforge_versions("tcl/files/Tcl/", "tcl{version}-src.tar.gz")


# ── _fetch_first_reachable (dead-host circuit breaker) ──────────────────────


@pytest.fixture(autouse=True)
def _reset_dead_hosts() -> None:
    """Clear the module-level dead-host set so tests don't leak state."""
    _dead_hosts.clear()


def test_nano_check_uses_gnu_mirror_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nano's check uses GNU release mirrors and falls through on a timeout."""
    calls: list[str] = []

    def fake_get(url: str, **_kwargs: int) -> str:
        calls.append(url)
        if len(calls) == 1:
            raise TimeoutError("simulated connect timeout")
        return "nano-9.2.tar.xz nano-9.10.tar.xz nano-9.9.tar.xz"

    monkeypatch.setattr("koopa.version_check._http_get_text", fake_get)
    spec = classify_app("nano", {"version": "9.2", "url": []})
    assert spec is not None
    assert spec.check_fn(*spec.args) == "9.10"
    assert calls == [
        "https://mirrors.kernel.org/gnu/nano/",
        "https://ftp.wayne.edu/gnu/nano/",
    ]


def test_fetch_first_reachable_falls_through_to_working_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A timeout on the first base falls through to the next base, which succeeds."""
    calls: list[str] = []

    def fake_get(base: str, **_kwargs: int) -> str:
        calls.append(base)
        if "blocked" in base:
            raise TimeoutError("simulated connect timeout")
        return f"<html>{base}</html>"

    monkeypatch.setattr("koopa.version_check._http_get_text", fake_get)
    html = _fetch_first_reachable(["https://blocked.example/sed/", "https://good.example/sed/"])
    assert html == "<html>https://good.example/sed/</html>"
    assert calls == ["https://blocked.example/sed/", "https://good.example/sed/"]


def test_fetch_first_reachable_skips_previously_dead_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A host that timed out on a prior call is skipped entirely on the next call.

    Regression test: _check_gnu() used to re-probe every unreachable GNU/Savannah
    mirror host once per app, burning a full timeout per app across 30+ apps. The
    circuit breaker records a dead host after one timeout and skips it on
    subsequent calls within the same process.
    """
    calls: list[str] = []

    def fake_get(base: str, **_kwargs: int) -> str:
        calls.append(base)
        if "blocked" in base:
            raise TimeoutError("simulated connect timeout")
        return f"<html>{base}</html>"

    monkeypatch.setattr("koopa.version_check._http_get_text", fake_get)
    _fetch_first_reachable(["https://blocked.example/sed/", "https://good.example/sed/"])

    calls.clear()
    html = _fetch_first_reachable(["https://blocked.example/gzip/", "https://good.example/gzip/"])
    assert html == "<html>https://good.example/gzip/</html>"
    assert calls == ["https://good.example/gzip/"]


def test_fetch_first_reachable_does_not_blacklist_on_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An HTTP error response (e.g. 404) does not mark the host dead.

    A 404 for one package says nothing about the host's reachability for
    another package; only connect/handshake timeouts should trip the breaker.
    """
    calls: list[str] = []

    def fake_get(base: str, **_kwargs: int) -> str:
        calls.append(base)
        if "notfound" in base:
            raise urllib.error.HTTPError(base, 404, "Not Found", http.client.HTTPMessage(), None)
        return f"<html>{base}</html>"

    monkeypatch.setattr("koopa.version_check._http_get_text", fake_get)
    _fetch_first_reachable(["https://host.example/notfound/", "https://host.example/good/"])

    calls.clear()
    html = _fetch_first_reachable(["https://host.example/notfound/", "https://host.example/good/"])
    assert html == "<html>https://host.example/good/</html>"
    # The 404'd URL is still tried on the second call: 404 is not a dead-host signal.
    assert calls == ["https://host.example/notfound/", "https://host.example/good/"]


def test_fetch_first_reachable_raises_network_unavailable_when_all_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All bases timing out raises _NetworkUnavailableError."""

    def fake_get(_base: str, **_kwargs: int) -> str:
        raise TimeoutError("simulated connect timeout")

    monkeypatch.setattr("koopa.version_check._http_get_text", fake_get)
    with pytest.raises(_NetworkUnavailableError):
        _fetch_first_reachable(["https://a.example/sed/", "https://b.example/sed/"])


@pytest.mark.parametrize("progress_bar", [True, False])
def test_check_app_versions_defers_messages_until_progress_finishes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    progress_bar: bool,
) -> None:
    """Failures appear only in the report, and cached and fresh holds follow progress."""

    def fail() -> str:
        raise TimeoutError("timed out")

    progress_options: list[dict[str, object]] = []

    class Progress:
        def __init__(self, **kwargs: object) -> None:
            progress_options.append(kwargs)

        def update(self, _n: int) -> None:
            pass

        def close(self) -> None:
            print("progress finished", file=sys.stderr)

    specs = {
        "cached": _AppCheckSpec("test", lambda: "2.0", ()),
        "fresh": _AppCheckSpec("test", lambda: "2.0", ()),
        "failed": _AppCheckSpec("test", fail, ()),
    }
    monkeypatch.setattr("koopa.version_check._github_token", "test")
    monkeypatch.setattr(
        "koopa.version_check.import_app_json",
        lambda: {name: {"version": "1.0"} for name in specs},
    )
    monkeypatch.setattr("koopa.version_check.classify_app", lambda name, _info: specs[name])
    monkeypatch.setattr(
        "koopa.version_check._VersionCache.get",
        lambda _self, name, _source: "2.0" if name == "cached" else None,
    )
    monkeypatch.setattr("koopa.version_check._VersionCache.save", lambda _self: None)
    monkeypatch.setattr(
        "koopa.version_check._hold_reason",
        lambda name, *_args: f"{name}: held",
    )
    if progress_bar:
        monkeypatch.setitem(sys.modules, "tqdm", SimpleNamespace(tqdm=Progress))
    else:
        monkeypatch.setitem(sys.modules, "tqdm", None)
    results = check_app_versions()
    print_report(results)
    captured = capsys.readouterr()
    end = "progress finished" if progress_bar else "[2/2] checked..."
    assert captured.err.index(end) < captured.err.index("cached: held")
    assert captured.err.index(end) < captured.err.index("fresh: held")
    assert "failed:" not in captured.err
    assert "Failed (1):\n  failed: check failed (network timeout)" in captured.out
    if progress_bar:
        assert progress_options[0]["desc"] == "Checking (1 cached)"
        assert progress_options[0]["total"] == 2
    else:
        assert "(1 cached)" in captured.err


def test_version_cache_expires_after_six_hours(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Persisted version results remain cached for six hours, then expire."""
    monkeypatch.setattr("koopa.version_check.xdg_cache_home", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.version_check.time.time", lambda: 100_000.0)
    cache = _VersionCache()
    cache.put("app", "1.0", "test")
    cache.save()

    cache = _VersionCache()
    monkeypatch.setattr("koopa.version_check.time.time", lambda: 100_000.0 + 6 * 3600)
    assert cache.get("app") == "1.0"
    monkeypatch.setattr("koopa.version_check.time.time", lambda: 100_001.0 + 6 * 3600)
    assert cache.get("app") is None


@pytest.mark.parametrize("filter_by", ["name", "source", "all"])
def test_reset_cache_preserves_unselected_entries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, filter_by: str
) -> None:
    """A filtered reset evicts only selected entries, including failed lookups."""

    def fail() -> str:
        raise TimeoutError("timed out")

    monkeypatch.setattr("koopa.version_check.xdg_cache_home", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.version_check._github_token", "test")
    monkeypatch.setitem(sys.modules, "tqdm", None)
    monkeypatch.setattr(
        "koopa.version_check.import_app_json",
        lambda: {"selected": {"version": "1.0"}, "other": {"version": "1.0"}},
    )
    specs = {
        "selected": _AppCheckSpec("first", fail, ()),
        "other": _AppCheckSpec("second", lambda: "1.0", ()),
    }
    monkeypatch.setattr("koopa.version_check.classify_app", lambda name, _info: specs[name])
    cache = _VersionCache()
    cache.put("selected", "1.0", "first")
    cache.put("other", "1.0", "second")
    cache.put("unrelated", "1.0", "third")
    cache.save()

    results = check_app_versions(
        reset_cache=True,
        name_filter=["selected"] if filter_by == "name" else None,
        source_filter="first" if filter_by == "source" else None,
    )
    cache = _VersionCache()
    assert cache.get("selected") is None
    assert next(result for result in results if result.name == "selected").error is not None
    assert cache.get("other") == "1.0"
    assert cache.get("unrelated") == (None if filter_by == "all" else "1.0")


@pytest.mark.parametrize(
    ("name", "url", "listing", "expected"),
    [
        ("apr", "https://dlcdn.apache.org/apr/", "apr-1.7.6.tar.gz", "1.7.6"),
        ("apr-util", "https://dlcdn.apache.org/apr/", "apr-util-1.6.6.tar.gz", "1.6.6"),
        ("serf", "https://dlcdn.apache.org/serf/", "serf-1.3.10.tar.bz2", "1.3.10"),
        (
            "subversion",
            "https://dlcdn.apache.org/subversion/",
            "subversion-1.15.0.tar.gz",
            "1.15.0",
        ),
        ("apache-spark", "https://dlcdn.apache.org/spark/", "spark-4.3.0/", "4.3.0"),
    ],
)
def test_apache_release_checks_use_current_distribution(
    monkeypatch: pytest.MonkeyPatch, name: str, url: str, listing: str, expected: str
) -> None:
    """Apache checks parse current releases from the distribution server."""

    def get_text(actual_url: str, **_kwargs: object) -> str:
        assert actual_url == url
        return listing

    monkeypatch.setattr("koopa.version_check._http_get_text", get_text)
    spec = classify_app(name, {"version": "1.0", "url": []})
    assert spec is not None
    assert spec.check_fn(*spec.args) == expected


def test_rsync_uses_upstream_github_release(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rsync checks the upstream stable GitHub release instead of the unavailable mirror."""
    monkeypatch.setattr(
        "koopa.version_check._http_get_json",
        lambda url, **_kwargs: (
            {"tag_name": "v3.5.2"}
            if url == "https://api.github.com/repos/RsyncProject/rsync/releases/latest"
            else {}
        ),
    )
    spec = classify_app("rsync", {"version": "1.0", "url": []})
    assert spec is not None
    assert spec.check_fn(*spec.args) == "3.5.2"


@pytest.mark.parametrize(
    ("name", "repo", "tag", "expected"),
    [
        ("haskell-ghcup", "haskell/ghcup-hs", "v0.2.7.0", "0.2.7.0"),
        ("sox-ng", "sox_ng/sox_ng", "sox_ng-14.8.1", "14.8.1"),
    ],
)
def test_codeberg_release_checks(
    monkeypatch: pytest.MonkeyPatch, name: str, repo: str, tag: str, expected: str
) -> None:
    """Codeberg checks resolve upstream release tags for both projects."""

    def get_json(url: str) -> dict[str, str]:
        assert url == f"https://codeberg.org/api/v1/repos/{repo}/releases/latest"
        return {"tag_name": tag}

    monkeypatch.setattr("koopa.version_check._http_get_json", get_json)
    spec = classify_app(name, {"version": "1.0", "url": []})
    assert spec is not None
    assert spec.check_fn(*spec.args) == expected


# ── _automake_bin_names (extra_fields_fn: version-suffixed bin names) ──────


def test_automake_bin_names_uses_major_minor_api_version() -> None:
    """A patch-level version is truncated to automake's major.minor APIVERSION.

    Regression test: automake's own APIVERSION (and therefore its
    aclocal-X.Y/automake-X.Y binary names) is the release's major.minor, not
    the full pinned version. A prior manual edit left these bin names at
    "1.18" after the pin moved to "1.19", which broke the install because
    the new release never shipped an "aclocal-1.18".
    """
    assert _automake_bin_names("1.19.2") == {
        "bin": ["aclocal", "aclocal-1.19", "automake", "automake-1.19"]
    }


def test_automake_bin_names_handles_a_bare_major_minor_version() -> None:
    """A version with no patch component is used as-is."""
    assert _automake_bin_names("1.19") == {
        "bin": ["aclocal", "aclocal-1.19", "automake", "automake-1.19"]
    }


def test_update_app_json_refreshes_automake_bin_names_on_bump(tmp_path: Path) -> None:
    """A real automake bump rewrites `bin` via the registered extra_fields_fn."""
    json_data = {
        "automake": {
            "bin": ["aclocal", "aclocal-1.18", "automake", "automake-1.18"],
            "version": "1.18.1",
            "installer": "gnu-app",
            "url": ["https://mirrors.kernel.org/gnu/automake/?C=M;O=D"],
        },
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("automake", "1.18.1", "1.19.2", "gnu", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.version_check._has_acidgenomics_aws", return_value=False),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["automake"]["version"] == "1.19.2"
    assert written["automake"]["bin"] == ["aclocal", "aclocal-1.19", "automake", "automake-1.19"]
    assert count == 1


@pytest.mark.parametrize(
    ("extra_src_urls", "message"),
    [
        ([], "Uploading 1 source tarball to mirror storage."),
        (
            ["https://example.com/automake-extra-{version}.tar.gz"],
            "Uploading 2 source tarballs to mirror storage.",
        ),
    ],
)
def test_update_app_json_reports_source_tarball_upload_count(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    extra_src_urls: list[str],
    message: str,
) -> None:
    """The upload status reports the number of source tarballs with correct pluralization."""
    json_data = {
        "automake": {
            "version": "1.18.1",
            "src_url": "https://example.com/automake-{version}.tar.gz",
            "extra_src_urls": extra_src_urls,
        },
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("automake", "1.18.1", "1.19.2", "gnu", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json"),
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.version_check._has_acidgenomics_aws", return_value=True),
        patch("koopa.version_check._http_url_missing", return_value=False),
        patch("koopa.version_check._mirror_src_to_s3") as mock_mirror,
    ):
        update_app_json(results)
    assert capsys.readouterr().err.splitlines()[-1] == message
    assert mock_mirror.call_count == len(extra_src_urls) + 1


def test_update_app_json_reports_when_no_source_tarballs_are_available(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The upload status clarifies when there are no source tarballs to upload."""
    json_data = {"automake": {"version": "1.18.1"}}
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("automake", "1.18.1", "1.19.2", "gnu", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json"),
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.version_check._has_acidgenomics_aws", return_value=True),
        patch("koopa.version_check._mirror_src_to_s3") as mock_mirror,
    ):
        update_app_json(results)
    assert capsys.readouterr().err.splitlines()[-1] == (
        "No source tarballs to upload to mirror storage."
    )
    mock_mirror.assert_not_called()


# ── update_app_json artifact gate ────────────────────────────────────────────


def _write_app_json(tmp_path: Path, data: dict) -> None:
    etc_dir = tmp_path / "etc" / "koopa"
    etc_dir.mkdir(parents=True)
    (etc_dir / "app.json").write_text(json.dumps(data))


def test_ca_certificate_date_updates_fresh_and_cached(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Newer CA bundle dates are reported and written on both lookup paths."""
    data = {"ca-certificates": {"version": "2026-03-19"}}
    _write_app_json(tmp_path, data)
    monkeypatch.setattr("koopa.version_check.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.io.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.version_check.xdg_cache_home", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.version_check._github_token", "test")
    monkeypatch.setattr("koopa.version_check.import_app_json", lambda: data)
    monkeypatch.setattr(
        "koopa.version_check._http_get_text",
        lambda _url: "cacert-2026-03-19.pem cacert-2026-11-05.pem",
    )
    monkeypatch.setattr("koopa.version_check.update_venv_version", lambda _results: None)
    monkeypatch.setattr("koopa.version_check.update_bootstrap", lambda _data: 0)
    monkeypatch.setattr("koopa.app.import_app_json", lambda: data)

    fresh = check_app_versions(name_filter=["ca-certificates"])
    cached = check_app_versions(name_filter=["ca-certificates"])
    assert fresh[0].is_outdated
    assert cached[0].is_outdated
    assert cached[0].latest_version == "2026-11-05"
    assert update_app_json(cached) == 1
    written = json.loads((tmp_path / "etc" / "koopa" / "app.json").read_text())
    assert written["ca-certificates"]["version"] == "2026-11-05"


@pytest.mark.parametrize(
    ("current", "latest", "outdated", "too_high"),
    [
        ("2026-03-19", "2026-11-05", True, False),
        ("2026-11-05", "2026-03-19", False, True),
        ("2026-11-05", "2026-11-05", False, False),
        ("2025-12-31", "2026-01-01", True, False),
    ],
)
def test_date_version_ordering(current: str, latest: str, outdated: bool, too_high: bool) -> None:
    """Compare date versions across months, years, and downgrades."""
    result = VersionCheckResult("ca-certificates", current, latest, "dirlist")
    assert result.is_outdated is outdated
    assert result.is_pinned_too_high is too_high


def test_update_app_json_holds_pin_when_artifact_not_staged(tmp_path: Path) -> None:
    """A gated app's pin is held, and reported, when its artifact isn't staged."""
    json_data = {
        "cellranger": {
            "version": "7.2.0",
            "installer_artifact": "installers/cellranger/{version}.tar.xz",
            "url": ["https://example.test/cellranger"],
        },
        "ripgrep": {"version": "14.0.0"},
    }
    _write_app_json(tmp_path, json_data)
    results = [
        VersionCheckResult("cellranger", "7.2.0", "10.0.0", "github", None),
        VersionCheckResult("ripgrep", "14.0.0", "14.1.0", "github", None),
    ]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.install._has_private_access", return_value=False),
        patch("koopa.version_check._has_acidgenomics_aws", return_value=False),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["cellranger"]["version"] == "7.2.0"
    assert written["ripgrep"]["version"] == "14.1.0"
    assert count == 1


def test_update_app_json_bumps_when_artifact_staged(tmp_path: Path) -> None:
    """A gated app's pin is bumped once its artifact is confirmed staged."""
    json_data = {
        "cellranger": {
            "version": "7.2.0",
            "installer_artifact": "installers/cellranger/{version}.tar.xz",
            "url": ["https://example.test/cellranger"],
        },
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("cellranger", "7.2.0", "10.0.0", "github", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.install._has_private_access", return_value=True),
        patch("koopa.version_check._has_acidgenomics_aws", return_value=False),
        patch("koopa.aws.koopa_s3_bucket", return_value="artifacts-000000000000-us-east-1-an"),
        patch("koopa.aws.s3_object_exists", return_value=True),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["cellranger"]["version"] == "10.0.0"
    assert count == 1


def _artifact_gate_run(tmp_path: Path, staged_versions: set[str]) -> tuple[dict, int]:
    json_data = {
        "bcl-convert": {
            "version": "4.5.4",
            "installer_artifact": "installers/bcl-convert/{version}.tar.xz",
            "url": ["https://example.test/bcl-convert"],
        },
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("bcl-convert", "4.5.4", "4.6.2", "dirlist", None)]

    def _exists(_bucket: str, key: str) -> bool:
        return any(f"/{v}." in key for v in staged_versions)

    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.install._has_private_access", return_value=True),
        patch("koopa.version_check._has_acidgenomics_aws", return_value=False),
        patch("koopa.aws.koopa_s3_bucket", return_value="artifacts-000000000000-us-east-1-an"),
        patch("koopa.aws.s3_object_exists", side_effect=_exists),
    ):
        count = update_app_json(results)
    return mock_export.call_args[0][0], count


def test_update_app_json_holds_pin_when_only_current_artifact_staged(tmp_path: Path) -> None:
    """The pin is held when the current version's artifact works and the new one is missing."""
    written, count = _artifact_gate_run(tmp_path, {"4.5.4"})
    assert written["bcl-convert"]["version"] == "4.5.4"
    assert count == 0


def test_update_app_json_bumps_when_no_artifact_staged_at_all(tmp_path: Path) -> None:
    """Holding protects nothing when the current artifact is missing too, so the pin bumps."""
    written, count = _artifact_gate_run(tmp_path, set())
    assert written["bcl-convert"]["version"] == "4.6.2"
    assert count == 1


# ── _github_sha_hold_message (pin ahead of the tracked branch) ──────────────

_SHA_PIN = "9" * 40
_SHA_HEAD = "5" * 40
_DOTFILES_INFO = {"url": ["https://github.com/acidgenomics/dotfiles/"]}


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("ahead", "dotfiles: pin 9999999 is ahead of upstream 5555555; pin held"),
        ("diverged", "dotfiles: pin 9999999 has diverged from upstream 5555555; pin held"),
        ("behind", None),
        ("identical", None),
    ],
)
def test_github_sha_hold_message_by_compare_status(status: str, expected: str | None) -> None:
    """Only a pin that is ahead of, or diverged from, upstream HEAD is held."""
    with patch("koopa.version_check._http_get_json", return_value={"status": status}) as mock_get:
        held = _github_sha_hold_message("dotfiles", _SHA_PIN, _SHA_HEAD, _DOTFILES_INFO)
    assert held == expected
    assert mock_get.call_args[0][0].endswith(f"/compare/{_SHA_HEAD}...{_SHA_PIN}")


def test_github_sha_hold_message_skips_non_sha_versions() -> None:
    """A tagged version never triggers a compare request."""
    with patch("koopa.version_check._http_get_json", side_effect=AssertionError("no request")):
        held = _github_sha_hold_message("ripgrep", "14.0.0", "14.1.0", _DOTFILES_INFO)
    assert held is None


def test_github_sha_hold_message_does_not_hold_on_http_error() -> None:
    """A failed compare request keeps the old behavior: the bump proceeds."""
    with patch("koopa.version_check._http_get_json", side_effect=_make_http_error(404)):
        held = _github_sha_hold_message("dotfiles", _SHA_PIN, _SHA_HEAD, _DOTFILES_INFO)
    assert held is None


# ── _pip_index_hold_message (pip-index gate, checked before is_outdated) ────
#
# This gate runs inside check_app_versions's _run_check, before a
# VersionCheckResult is built, so a held app's `latest_version` never
# diverges from `current_version` and `is_outdated` is False. Holding it
# here -- instead of in update_app_json, after the "Outdated" report has
# already printed -- is what stops a permanently-held pip-installed app
# (e.g. dbt, pyright) from being re-reported as newly outdated on every run.


def test_pip_index_hold_message_holds_pin_when_index_lacks_version() -> None:
    """A hold message is returned when the configured pip index lacks the latest version.

    ``pyright`` resolves to ``koopa.installers.pyright`` in the real
    ``PYTHON_INSTALLERS`` registry, which is in ``PIP_VERSIONED_INSTALLERS`` --
    gating must key off that module, not a check's source label (see the next
    test).
    """
    info = {"url": ["https://pypi.org/project/pyright/"]}
    with (
        patch("koopa.version_check._pip_index_url", return_value="https://example.test/simple"),
        patch("koopa.version_check._index_version_link", return_value=(False, None)),
    ):
        held = _pip_index_hold_message("pyright", "1.1.411", "1.1.412", info)
    assert held == (
        "pyright: 1.1.412 available upstream; not on the configured pip index, pin held at 1.1.411"
    )


def test_pip_index_hold_message_ignores_non_pip_installed_app() -> None:
    """The pip-index gate never applies to an app with no pip-versioned installer module.

    Regression test: pyright's real classify_app() source is "github" (its
    url list has a github.com entry that wins classify_app's priority order
    over its pypi.org entry), yet it is still a pip install and must be
    gated. Keying the gate off `PYTHON_INSTALLERS`/`PIP_VERSIONED_INSTALLERS`
    instead of a source label is what makes that possible; this app has no
    entry in either registry, so the gate must skip it without ever
    consulting the index.
    """
    info = {"url": ["https://github.com/BurntSushi/ripgrep"]}
    with (
        patch("koopa.version_check._pip_index_url", return_value="https://example.test/simple"),
        patch(
            "koopa.version_check._index_version_link",
            side_effect=AssertionError("must not be called for a non-pip-installed app"),
        ),
    ):
        held = _pip_index_hold_message("ripgrep", "14.0.0", "14.1.0", info)
    assert held is None


def test_pip_index_url_defaults_to_public_pypi() -> None:
    """Public PyPI is checked when pip has no configured index."""
    _pip_index_url.cache_clear()
    with (
        patch.dict(os.environ, {}, clear=True),
        patch(
            "koopa.version_check.subprocess.run",
            side_effect=subprocess.CalledProcessError(1, ["pip"]),
        ),
    ):
        assert _pip_index_url() == "https://pypi.org/simple"
    _pip_index_url.cache_clear()


def test_pip_index_hold_message_holds_pin_when_public_pypi_lacks_version() -> None:
    """Public PyPI availability is checked before scheduling a pip install."""
    info = {"url": ["https://pypi.org/project/pyright/"]}
    with (
        patch("koopa.version_check._pip_index_url", return_value="https://pypi.org/simple"),
        patch("koopa.version_check._index_version_link", return_value=(False, None)),
    ):
        held = _pip_index_hold_message("pyright", "1.1.411", "1.1.412", info)
    assert held == (
        "pyright: 1.1.412 available upstream; not on the configured pip index, pin held at 1.1.411"
    )


def test_pip_index_hold_message_allows_bump_when_file_is_downloadable() -> None:
    """No hold is returned when the configured index can serve the package file."""
    info = {"url": ["https://pypi.org/project/pyright/"]}
    with (
        patch("koopa.version_check._pip_index_url", return_value="https://example.test/simple"),
        patch(
            "koopa.version_check._index_version_link",
            return_value=(True, "https://example.test/files/pyright-1.1.412.whl"),
        ),
        patch("koopa.version_check._index_download_status", return_value=206),
    ):
        held = _pip_index_hold_message("pyright", "1.1.411", "1.1.412", info)
    assert held is None


@pytest.mark.parametrize("status", [401, 403, 404])
def test_pip_index_hold_message_holds_pin_when_file_is_unavailable(status: int) -> None:
    """A listed file that returns an authorization or missing-file error is held."""
    info = {"url": ["https://pypi.org/project/pyright/"]}
    with (
        patch("koopa.version_check._pip_index_url", return_value="https://example.test/simple"),
        patch(
            "koopa.version_check._index_version_link",
            return_value=(True, "https://example.test/files/pyright-1.1.412.whl"),
        ),
        patch("koopa.version_check._index_download_status", return_value=status),
    ):
        held = _pip_index_hold_message("pyright", "1.1.411", "1.1.412", info)
    assert held == (
        f"pyright: 1.1.412 is listed on the configured pip index but not downloadable "
        f"(HTTP {status}), pin held at 1.1.411"
    )


def test_pip_index_hold_message_fails_open_on_download_network_error() -> None:
    """A transient download-probe error does not hold a package version."""
    info = {"url": ["https://pypi.org/project/pyright/"]}
    with (
        patch("koopa.version_check._pip_index_url", return_value="https://example.test/simple"),
        patch(
            "koopa.version_check._index_version_link",
            return_value=(True, "https://example.test/files/pyright-1.1.412.whl"),
        ),
        patch("koopa.version_check._index_download_status", return_value=None),
    ):
        held = _pip_index_hold_message("pyright", "1.1.411", "1.1.412", info)
    assert held is None


def test_src_url_hold_message_holds_pin_when_tarball_is_missing() -> None:
    """A hold message is returned when the latest version's source tarball 404s upstream.

    Regression test for tcl-tk 9.1.0: SourceForge published the release
    directory before the final tarball, so the directory-listing scraper
    picked a version with nothing to download.
    """
    info = {
        "src_url": "https://x/{version}/tcl{version}-src.tar.gz",
        "extra_src_urls": ["https://x/{version}/tk{version}-src.tar.gz"],
    }
    with patch("koopa.version_check._http_url_missing", return_value=True):
        held = _src_url_hold_message("tcl-tk", "9.0.4", "9.1.0", info)
    assert held == "tcl-tk: 9.1.0 available upstream; source not published, pin held at 9.0.4"


def test_src_url_hold_message_silently_holds_apache_arrow() -> None:
    """Apache Arrow's missing source archive silently keeps the current pin."""
    info = {"src_url": "https://x/{version}/apache-arrow-{version}.tar.gz"}
    with patch("koopa.version_check._http_url_missing", return_value=True):
        held = _src_url_hold_message("apache-arrow", "26.0.0", "26.0.1", info)
    assert held == ""


def test_src_url_hold_message_allows_bump_when_tarball_is_present() -> None:
    """No hold is returned once the latest version's source tarball resolves upstream."""
    info = {"src_url": "https://x/{version}/tcl{version}-src.tar.gz"}
    with patch("koopa.version_check._http_url_missing", return_value=False):
        held = _src_url_hold_message("tcl-tk", "9.0.4", "9.1.0", info)
    assert held is None


def test_src_url_hold_message_ignores_an_app_with_no_src_url() -> None:
    """The src_url gate never applies to an app with no src_url, and never probes the network."""
    with patch(
        "koopa.version_check._http_url_missing",
        side_effect=AssertionError("must not be called for an app with no src_url"),
    ):
        held = _src_url_hold_message("node", "26.6.0", "26.9.0", {})
    assert held is None


def test_hold_reason_suppresses_outdated_status_for_a_missing_tarball() -> None:
    """A missing source tarball keeps a real bump out of the "Outdated" report, not just the write.

    Regression test: holding the write in ``update_app_json`` alone is not
    enough. Unless the check phase itself also holds, ``is_outdated`` stays
    True and the same unpublished bump re-appears in the "Outdated" report on
    every single run, indefinitely.
    """
    info = {"src_url": "https://x/{version}/tcl{version}-src.tar.gz"}
    with patch("koopa.version_check._http_url_missing", return_value=True):
        held = _hold_reason("tcl-tk", "9.0.4", "9.1.0", (), None, info)
    assert held == "tcl-tk: 9.1.0 available upstream; source not published, pin held at 9.0.4"


# ── _cache_hit_result (cache-hit path must apply the same holds as fresh) ───


def test_cache_hit_result_holds_pin_when_index_lacks_version() -> None:
    """A cached latest version is held the same way a fresh check would be.

    Regression test for the recurring dbt/pyright report: the cache-hit path
    in `check_app_versions` used to apply only the `version_exclude` hold,
    never the pip-index hold, so a value the previous run had already cached
    (and already held out of app.json) came back as newly "outdated" on
    every subsequent run within the cache's 6-hour TTL.
    """
    info = {"url": ["https://pypi.org/project/pyright/"]}
    spec = _AppCheckSpec("github", lambda: "", ())
    with (
        patch("koopa.version_check._pip_index_url", return_value="https://example.test/simple"),
        patch("koopa.version_check._index_version_link", return_value=(False, None)),
    ):
        hit = _cache_hit_result("pyright", "1.1.411", "1.1.412", spec, (), None, info)
    assert hit is not None
    result, held = hit
    assert result.current_version == "1.1.411"
    assert result.latest_version == "1.1.411"
    assert result.is_outdated is False
    assert held == (
        "pyright: 1.1.412 available upstream; not on the configured pip index, pin held at 1.1.411"
    )


def test_cache_hit_result_returns_none_on_a_cache_miss() -> None:
    """A cached value that is neither a SHA nor a semver falls through to a fresh check."""
    spec = _AppCheckSpec("github", lambda: "", ())
    hit = _cache_hit_result("widget", "1.0.0", "not-a-version", spec, (), None, {})
    assert hit is None


def test_pip_versioned_installers_registry_matches_source() -> None:
    """`PIP_VERSIONED_INSTALLERS` must list every installer module that pip-installs a pin.

    A module added later that starts calling `install_python_package()` (or
    building its own `pip install <name>==<version>`), without being added to
    this registry, would silently skip the pip-index availability gate --
    exactly the bug that let `pyright` slip past `r.source == "pypi"` gating.
    """
    import koopa.installers as installers_pkg

    installers_dir = Path(installers_pkg.__file__).parent
    found = {
        f"koopa.installers.{path.stem}"
        for path in installers_dir.glob("*.py")
        if path.stem != "__init__"
        and ("install_python_package(" in path.read_text() or "pip_name}==" in path.read_text())
    }
    assert found == set(installers_pkg.PIP_VERSIONED_INSTALLERS)


def test_index_has_version_fails_open_on_network_error() -> None:
    """`_index_has_version` returns True (never holds the pin) on a network error."""
    with patch(
        "koopa.version_check._http_get_text",
        side_effect=urllib.error.URLError("connection refused"),
    ):
        assert _index_has_version("https://example.test/simple", "pyright", "1.1.412") is True


def test_index_has_version_true_when_version_present() -> None:
    """`_index_has_version` finds an exact version among sibling versions on the index page."""
    html = (
        "<a href='pyright-1.1.411-py3-none-any.whl'>pyright-1.1.411-py3-none-any.whl</a>\n"
        "<a href='pyright-1.1.412-py3-none-any.whl'>pyright-1.1.412-py3-none-any.whl</a>\n"
    )
    with patch("koopa.version_check._http_get_text", return_value=html):
        assert _index_has_version("https://example.test/simple", "pyright", "1.1.412") is True
        assert _index_has_version("https://example.test/simple", "pyright", "1.1.413") is False


def test_index_has_version_matches_underscore_filename_for_hyphenated_package() -> None:
    """A hyphenated package name matches an underscore-separated filename.

    Regression test: dbt, pyproject-fmt, and 16 other pip-installed apps were
    held at every version, forever, because a PEP 503 index page for
    "pyproject-fmt" links to filenames like
    "pyproject_fmt-2.28.1-py3-none-any.whl" -- a literal hyphen never matches
    the underscore in the filename. The existing tests above only exercise
    "pyright", a single-word name with no separator, so they never caught
    this.
    """
    html = (
        "<a href='pyproject_fmt-2.28.1-py3-none-any.whl'>pyproject_fmt-2.28.1-py3-none-any.whl</a>"
    )
    with patch("koopa.version_check._http_get_text", return_value=html):
        assert _index_has_version("https://example.test/simple", "pyproject-fmt", "2.28.1") is True
        assert _index_has_version("https://example.test/simple", "pyproject-fmt", "2.29.0") is False


def test_index_download_status_uses_exact_host_netrc_credentials(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The ranged probe sends Basic auth only for the target host's netrc entry."""
    netrc_file = tmp_path / "netrc"
    netrc_file.write_text("machine example.test login tester password token-value\n")
    netrc_file.chmod(0o600)
    monkeypatch.setenv("NETRC", str(netrc_file))
    response = MagicMock()
    response.__enter__.return_value.status = 206
    with patch("koopa.version_check.urllib.request.urlopen", return_value=response) as urlopen:
        status = _index_download_status("https://example.test/files/package.whl")
    req = urlopen.call_args.args[0]
    assert status == 206
    assert req.get_header("Range") == "bytes=0-0"
    expected = base64.b64encode(b"tester:token-value").decode("ascii")
    assert req.get_header("Authorization") == f"Basic {expected}"


# ── version_exclude / version_granularity holds (_held_message) ─────────────


def test_held_message_holds_an_excluded_version() -> None:
    """A latest version on the exclusion list is held, not written."""
    msg = _held_message("node", "26.6.0", "26.8.0", ("26.8.0",), None)
    assert msg is not None
    assert "excluded" in msg
    assert "26.6.0" in msg


def test_held_message_allows_a_non_excluded_version() -> None:
    """A latest version not on the exclusion list bumps normally."""
    msg = _held_message("node", "26.6.0", "26.9.0", ("26.8.0",), None)
    assert msg is None


def test_held_message_minor_granularity_holds_a_patch_bump() -> None:
    """A patch-only bump is held when version_granularity is 'minor'."""
    msg = _held_message("hugo", "0.165.0", "0.165.1", (), "minor")
    assert msg is not None
    assert "not a minor" in msg


def test_held_message_minor_granularity_allows_a_minor_bump() -> None:
    """A minor bump is written when version_granularity is 'minor'."""
    msg = _held_message("hugo", "0.165.0", "0.166.0", (), "minor")
    assert msg is None


# ── version_exclude audit (_audit_version_excludes) ──────────────────────────


def test_audit_version_excludes_flags_a_stale_hold() -> None:
    """An exclusion list entirely below the current pin is reported as stale."""
    json_data = {"node": {"version": "26.9.0", "version_exclude": ["26.8.0"]}}
    contradictions, stale_holds = _audit_version_excludes(json_data)
    assert contradictions == []
    assert len(stale_holds) == 1
    assert "node" in stale_holds[0]


def test_audit_version_excludes_flags_a_contradiction() -> None:
    """A pin that is itself excluded is reported as a contradiction."""
    json_data = {"node": {"version": "26.8.0", "version_exclude": ["26.8.0"]}}
    contradictions, stale_holds = _audit_version_excludes(json_data)
    assert stale_holds == []
    assert len(contradictions) == 1
    assert "node" in contradictions[0]


def test_audit_version_excludes_is_silent_for_an_active_hold() -> None:
    """A hold that is neither stale nor contradictory raises nothing."""
    json_data = {"node": {"version": "26.6.0", "version_exclude": ["26.8.0"]}}
    contradictions, stale_holds = _audit_version_excludes(json_data)
    assert contradictions == []
    assert stale_holds == []


def test_update_app_json_removes_only_clearly_stale_holds(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Clean stale holds without changing pins, overrides, or ambiguous exclusions."""
    data = {
        "vim": {
            "version": "9.2.1448",
            "version_exclude": ["9.2.1293"],
            "version_overrides": {"macos-arm64": "9.2.1054"},
        },
        "mixed": {"version": "2.0", "version_exclude": ["1.0", "3.0"]},
        "contradiction": {"version": "2.0", "version_exclude": ["2.0"]},
        "ambiguous": {"version": "2.0", "version_exclude": ["1.0-rc1"]},
        "equivalent": {"version": "2.0", "version_exclude": ["2"]},
        "sha": {"version": "a" * 40, "version_exclude": ["1" * 40]},
    }
    _write_app_json(tmp_path, data)
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.io.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.update_bootstrap", return_value=0),
    ):
        assert update_app_json([]) == 0
    written = json.loads((tmp_path / "etc/koopa/app.json").read_text())
    assert "version_exclude" not in written["vim"]
    assert written["vim"]["version"] == "9.2.1448"
    assert written["vim"]["version_overrides"] == {"macos-arm64": "9.2.1054"}
    for name in ("mixed", "contradiction", "ambiguous", "equivalent", "sha"):
        assert written[name] == data[name]
    assert "vim" in capsys.readouterr().err


def test_update_app_json_cleans_hold_after_version_bump(tmp_path: Path) -> None:
    """A hold becomes stale on the same run that advances past it."""
    data = {"node": {"version": "26.6.0", "version_exclude": ["26.8.0"], "url": ["https://x"]}}
    _write_app_json(tmp_path, data)
    results = [VersionCheckResult("node", "26.6.0", "26.9.0", "conda", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as export,
        patch("koopa.version_check.update_bootstrap", return_value=0),
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=data),
    ):
        assert update_app_json(results) == 1
    assert "version_exclude" not in export.call_args[0][0]["node"]


# ── update_app_json: version_exclude / version_match write-time gates ───────


def test_update_app_json_holds_pin_when_version_excluded(tmp_path: Path) -> None:
    """An excluded latest version is held at write time, even if it reaches here."""
    json_data = {
        "node": {"version": "26.6.0", "version_exclude": ["26.8.0"], "url": ["https://x"]},
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("node", "26.6.0", "26.8.0", "conda", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["node"]["version"] == "26.6.0"
    assert count == 0


def test_update_app_json_bumps_when_version_not_excluded(tmp_path: Path) -> None:
    """A latest version off the exclusion list bumps normally, proving the hold self-heals."""
    json_data = {
        "node": {"version": "26.6.0", "version_exclude": ["26.8.0"], "url": ["https://x"]},
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("node", "26.6.0", "26.9.0", "conda", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["node"]["version"] == "26.9.0"
    assert count == 1


def test_update_app_json_holds_a_version_match_group_on_disagreement(tmp_path: Path) -> None:
    """A version_match group is held whole when its members disagree on the latest version."""
    json_data = {
        "xorg-libxcb": {"version": "1.17.0", "url": ["https://x"]},
        "xorg-xcb-proto": {
            "version": "1.17.0",
            "version_match": "xorg-libxcb",
            "url": ["https://x"],
        },
    }
    _write_app_json(tmp_path, json_data)
    results = [
        VersionCheckResult("xorg-libxcb", "1.17.0", "1.18.0", "dirlist", None),
        VersionCheckResult("xorg-xcb-proto", "1.17.0", "1.17.1", "dirlist", None),
    ]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["xorg-libxcb"]["version"] == "1.17.0"
    assert written["xorg-xcb-proto"]["version"] == "1.17.0"
    assert count == 0


def test_update_app_json_bumps_a_version_match_group_on_agreement(tmp_path: Path) -> None:
    """A version_match group bumps together when its members agree on the latest version."""
    json_data = {
        "xorg-libxcb": {"version": "1.17.0", "url": ["https://x"]},
        "xorg-xcb-proto": {
            "version": "1.17.0",
            "version_match": "xorg-libxcb",
            "url": ["https://x"],
        },
    }
    _write_app_json(tmp_path, json_data)
    results = [
        VersionCheckResult("xorg-libxcb", "1.17.0", "1.18.0", "dirlist", None),
        VersionCheckResult("xorg-xcb-proto", "1.17.0", "1.18.0", "dirlist", None),
    ]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["xorg-libxcb"]["version"] == "1.18.0"
    assert written["xorg-xcb-proto"]["version"] == "1.18.0"
    assert count == 2


# ── _past_bootstrap_uv_cooldown ───────────────────────────────────────────────


def test_past_bootstrap_uv_cooldown_holds_a_fresh_pin() -> None:
    """A pin dated today has not cleared the cooldown."""
    assert _past_bootstrap_uv_cooldown(date.today().isoformat()) is False


def test_past_bootstrap_uv_cooldown_clears_an_old_pin() -> None:
    """A pin older than the cooldown window has cleared it."""
    old = (date.today() - timedelta(days=20)).isoformat()
    assert _past_bootstrap_uv_cooldown(old) is True


def test_past_bootstrap_uv_cooldown_fails_open_on_missing_or_bad_date() -> None:
    """A missing or unparseable date never blocks the sync forever."""
    assert _past_bootstrap_uv_cooldown("") is True
    assert _past_bootstrap_uv_cooldown("not-a-date") is True


# ── update_bootstrap: uv-path python-version cooldown ────────────────────────


def _write_bootstrap_fixture(prefix: Path, *, python_version: str, uv_python_version: str) -> None:
    (prefix / ".python-version").write_text("3.14\n")
    etc_dir = prefix / "etc" / "koopa"
    etc_dir.mkdir(parents=True, exist_ok=True)
    (etc_dir / "bootstrap-version.txt").write_text("2026.01.01.0000\n")
    (prefix / "bootstrap.sh").write_text(
        "install_python() {\n"
        f"    __kvar_version='{python_version}'\n"
        "}\n"
        "install_python_uv() {\n"
        "    __kvar_uv_version='0.12.21'\n"
        f"    __kvar_python_version='{uv_python_version}'\n"
        "}\n"
    )


def test_update_bootstrap_holds_uv_python_pin_during_cooldown(tmp_path: Path) -> None:
    """A same-day app.json python bump does not sync the uv-path pin yet."""
    _write_bootstrap_fixture(tmp_path, python_version="3.14.6", uv_python_version="3.14.6")
    app_data = {"python3.14": {"version": "3.14.8", "date": date.today().isoformat()}}
    with patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)):
        update_bootstrap(app_data)
    text = (tmp_path / "bootstrap.sh").read_text()
    assert "__kvar_python_version='3.14.6'" in text
    # The source-build pin, which has no python-build-standalone lag, syncs
    # immediately and is unaffected by the uv-path cooldown.
    assert "__kvar_version='3.14.8'" in text


def test_update_bootstrap_cooldown_message_names_kept_and_held_versions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The held message says which pin, which version stays, and which is held."""
    _write_bootstrap_fixture(tmp_path, python_version="3.14.8", uv_python_version="3.14.8")
    today = date.today().isoformat()
    app_data = {"python3.14": {"version": "3.14.9", "date": today}}
    with patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)):
        update_bootstrap(app_data)
    err = capsys.readouterr().err
    assert "bootstrap.sh python (source build): 3.14.8 -> 3.14.9" in err
    assert (
        "bootstrap.sh python (via uv): 3.14.8 kept, 3.14.9 held for 3-day cooldown "
        f"(pinned {today})"
    ) in err


def test_update_bootstrap_syncs_uv_python_pin_after_cooldown(tmp_path: Path) -> None:
    """An app.json python bump old enough to clear the cooldown does sync."""
    _write_bootstrap_fixture(tmp_path, python_version="3.14.8", uv_python_version="3.14.6")
    old_date = (date.today() - timedelta(days=20)).isoformat()
    app_data = {"python3.14": {"version": "3.14.8", "date": old_date}}
    with patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)):
        count = update_bootstrap(app_data)
    text = (tmp_path / "bootstrap.sh").read_text()
    assert "__kvar_python_version='3.14.8'" in text
    assert count == 1


def test_update_app_json_syncs_held_bootstrap_pin_when_nothing_outdated(tmp_path: Path) -> None:
    """A uv pin held for the cooldown syncs once it clears, with no app bump."""
    _write_bootstrap_fixture(tmp_path, python_version="3.14.8", uv_python_version="3.14.7")
    old_date = (date.today() - timedelta(days=20)).isoformat()
    app_json = {"python3.14": {"version": "3.14.8", "date": old_date}}
    (tmp_path / "etc" / "koopa" / "app.json").write_text(json.dumps(app_json))
    with patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)):
        count = update_app_json([VersionCheckResult("python3.14", "3.14.8", "3.14.8", "x", None)])
    assert count == 0
    assert "__kvar_python_version='3.14.8'" in (tmp_path / "bootstrap.sh").read_text()


# ── update_app_json: missing src_url write-time gate ─────────────────────────


def test_update_app_json_holds_pin_when_src_url_is_missing(tmp_path: Path) -> None:
    """A latest version whose source tarball 404s upstream is held at write time."""
    json_data = {
        "tcl-tk": {
            "version": "9.0.4",
            "src_url": "https://x/{version}/tcl{version}-src.tar.gz",
            "extra_src_urls": ["https://x/{version}/tk{version}-src.tar.gz"],
            "url": ["https://x"],
        },
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("tcl-tk", "9.0.4", "9.1.0", "dirlist", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.version_check._http_url_missing", return_value=True),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["tcl-tk"]["version"] == "9.0.4"
    assert count == 0


def test_update_app_json_bumps_when_src_url_is_present(tmp_path: Path) -> None:
    """A latest version whose source tarball resolves upstream bumps normally."""
    json_data = {
        "tcl-tk": {
            "version": "9.0.4",
            "src_url": "https://x/{version}/tcl{version}-src.tar.gz",
            "extra_src_urls": ["https://x/{version}/tk{version}-src.tar.gz"],
            "url": ["https://x"],
        },
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("tcl-tk", "9.0.4", "9.1.0", "dirlist", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.version_check._http_url_missing", return_value=False),
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["tcl-tk"]["version"] == "9.1.0"
    assert count == 1


def test_update_app_json_skips_src_url_probe_when_app_has_none(tmp_path: Path) -> None:
    """An app with no src_url never calls the missing-URL probe."""
    json_data = {
        "node": {"version": "26.6.0", "url": ["https://x"]},
    }
    _write_app_json(tmp_path, json_data)
    results = [VersionCheckResult("node", "26.6.0", "26.9.0", "conda", None)]
    with (
        patch("koopa.version_check.koopa_prefix", return_value=str(tmp_path)),
        patch("koopa.version_check.export_app_json") as mock_export,
        patch("koopa.version_check.update_venv_version"),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.version_check._http_url_missing") as mock_missing,
    ):
        count = update_app_json(results)
    written = mock_export.call_args[0][0]
    assert written["node"]["version"] == "26.9.0"
    assert count == 1
    mock_missing.assert_not_called()


# ── classify_app ─────────────────────────────────────────────────────────────


def test_classify_app_registry_url_fallback_for_bespoke_installer() -> None:
    """An app with a dedicated installer module still classifies via its PyPI URL."""
    info = {
        "installer": "playwright",
        "url": ["https://playwright.dev/", "https://pypi.org/project/playwright"],
        "version": "1.62.0",
    }
    spec = classify_app("playwright", info)
    assert spec is not None
    assert spec.source == "pypi"
    assert spec.args == ("playwright",)


def test_classify_app_lig_uses_github_releases() -> None:
    """Lig's unrelated crates.io name must not override its GitHub releases."""
    from koopa.io import import_app_json

    spec = classify_app("lig", import_app_json()["lig"])
    assert spec is not None
    assert spec.source == "github"
    assert spec.args == ("KevenGoncalves", "lig")


def test_classify_app_inspect_uses_github_releases() -> None:
    """Inspect installs a Git tag, not the unrelated crates.io package."""
    from koopa.io import import_app_json

    spec = classify_app("inspect", import_app_json()["inspect"])
    assert spec is not None
    assert spec.source == "github"
    assert spec.args == ("Ataraxy-Labs", "inspect")


def test_git_version_check_uses_installer_source(monkeypatch: pytest.MonkeyPatch) -> None:
    """Git's version listing and all installer archives use the working source."""
    from koopa.io import import_app_json

    entry = import_app_json()["git"]
    base = "https://www.kernel.org/pub/software/scm/git/"

    def get_text(url: str, *, timeout: int) -> str:
        assert url == base
        assert timeout > 0
        return "git-2.56.0.tar.xz git-2.56.1.tar.xz"

    monkeypatch.setattr("koopa.version_check._http_get_text", get_text)
    spec = classify_app("git", entry)
    assert spec is not None
    assert spec.check_fn(*spec.args) == "2.56.1"
    assert all(url.startswith(base) for url in [entry["src_url"], *entry["extra_src_urls"]])


def test_conda_rejects_malformed_platform_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Malformed output from one platform must not yield a partial result."""
    monkeypatch.setattr("koopa.version_check._conda_exe", lambda: "conda")

    def run(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        output = '{"nvim": [{"version": "0.12.5"}]}'
        if args[-2] == "--subdir=osx-arm64":
            output = "{malformed"
        return subprocess.CompletedProcess(args, 0, stdout=output)

    monkeypatch.setattr("koopa.version_check.subprocess.run", run)
    with pytest.raises(RuntimeError, match=r"Invalid conda search output.*osx-arm64"):
        _check_conda("nvim", subdirs=("linux-64", "osx-arm64"))


def test_neovim_checks_configured_conda_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neovim tracks the package it installs, rather than GitHub releases."""
    from koopa.io import import_app_json

    calls = []

    def check(package: str, channel: str, *, subdirs: tuple[str, ...]) -> str:
        calls.append((package, channel, subdirs))
        return "0.12.6"

    monkeypatch.setattr("koopa.version_check._check_conda_configured", check)
    spec = classify_app("neovim", import_app_json()["neovim"])
    assert spec is not None
    assert spec.source == "conda"
    assert spec.check_fn(*spec.args) == "0.12.6"
    assert calls == [("nvim", "conda-forge", ("linux-64", "linux-aarch64", "osx-arm64"))]


@pytest.mark.parametrize("missing", [False, True])
def test_configured_conda_requires_common_version(
    monkeypatch: pytest.MonkeyPatch, missing: bool
) -> None:
    """The configured channel must supply the same version on every platform."""
    monkeypatch.setattr("koopa.install._resolve_conda_channel_url", lambda _channel: "mirror")
    monkeypatch.setattr("koopa.version_check._conda_exe", lambda: "conda")

    def run(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        if args[-2] == "--subdir=osx-arm64" and missing:
            raise subprocess.CalledProcessError(1, args)
        versions = ["0.12.5", "0.12.7"] if args[-2] == "--subdir=linux-64" else ["0.12.5", "0.12.6"]
        return subprocess.CompletedProcess(
            args, 0, stdout=json.dumps({"nvim": [{"version": v} for v in versions]})
        )

    monkeypatch.setattr("koopa.version_check.subprocess.run", run)
    if missing:
        with pytest.raises(RuntimeError, match="common conda version"):
            _check_conda_configured("nvim", subdirs=("linux-64", "osx-arm64"))
    else:
        assert _check_conda_configured("nvim", subdirs=("linux-64", "osx-arm64")) == "0.12.5"


def test_version_cache_rejects_changed_source(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A previously cached GitHub release cannot become a conda result."""
    monkeypatch.setattr("koopa.version_check.xdg_cache_home", lambda: str(tmp_path))
    cache = _VersionCache()
    cache.put("neovim", "0.12.7", "github")
    assert cache.get("neovim", "conda") is None
    assert cache.get("neovim", "github") == "0.12.7"


def test_classify_app_python_plugin_uses_pypi_not_monorepo_github() -> None:
    """A `python-plugin` installer classifies via PyPI, not a shared GitHub repo.

    Regression guard: dbt adapters (dbt-postgres, dbt-redshift, dbt-bigquery,
    dbt-snowflake) install via `python-plugin` and list the shared
    `dbt-labs/dbt-adapters` monorepo as their only GitHub URL. That repo's
    GitHub Releases are stale (latest release tag v1.10.4, from 2024), so
    falling through to the `github` classifier produced a version far
    older than the package's real PyPI releases.
    """
    info = {
        "installer": "python-plugin",
        "installer_args": {"parent_app": "dbt"},
        "url": ["https://docs.getdbt.com", "https://github.com/dbt-labs/dbt-adapters"],
        "version": "1.11.0",
    }
    spec = classify_app("dbt-postgres", info)
    assert spec is not None
    assert spec.source == "pypi"


def test_classify_app_pypi_special_case_calls_check_fn_unwrapped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A hardcoded `_SPECIAL_CASES` pypi entry (e.g. "uv") calls `_check_pypi` directly.

    `classify_app` applies no cooldown wrap: it returns the spec as classified,
    so `check_fn(*args)` is a plain `_check_pypi(package)` call.
    """
    data = {
        "info": {"version": "1.0.0"},
        "releases": {
            "2.0.5": [{"yanked": False}],
        },
    }
    monkeypatch.setattr("koopa.version_check._http_get_json", lambda _url: data)
    spec = classify_app("uv", {"version": "2.0.5"})
    assert spec is not None
    assert spec.source == "pypi"
    assert spec.args == ("uv",)
    assert spec.check_fn(*spec.args) == "2.0.5"


def test_classify_dracula_pro_checks_public_changelog(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dracula Pro uses its public changelog as a special-case version source."""
    monkeypatch.setattr("koopa.dracula_pro.latest_version", lambda: "2.2.5")
    spec = classify_app("dracula-pro", {"version": "2.2.4"})
    assert spec is not None
    assert spec.source == "dracula-pro"
    assert spec.check_fn(*spec.args) == "2.2.5"


def test_classify_app_no_unsupported_apps_in_registry() -> None:
    """Every supported app in the real app.json classifies to a check strategy.

    Regression guard: a bespoke installer module with no GitHub URL and no
    matching known pattern silently fell through to `None` (reported as
    'Unsupported'). Any future app hitting the same gap should fail this test
    instead of only showing up in a 'koopa develop check-app-versions' run.
    """
    from koopa.app import import_app_json

    json_data = import_app_json()
    unsupported = []
    for name, entry in json_data.items():
        if not isinstance(entry, dict):
            continue
        if entry.get("alias_of") or entry.get("removed") or entry.get("version_pin"):
            continue
        if not entry.get("version"):
            continue
        if classify_app(name, entry) is None:
            unsupported.append(name)
    assert unsupported == []


# ── _liblinear_tag_to_version ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("v250", "2.50"),
        ("v134", "1.34"),
        ("v2.51", "2.51"),
        ("vX", None),
        ("v1000", None),
    ],
)
def test_liblinear_tag_to_version(tag: str, expected: str | None) -> None:
    """Test translation of a liblinear git tag to a version string."""
    assert _liblinear_tag_to_version(tag) == expected

"""Install module unit tests."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

if TYPE_CHECKING:
    import concurrent.futures
    from collections.abc import Callable

    from koopa.install import InstallConfig


def test_release_install_lock_reports_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lock that cannot be removed is not silently left behind."""
    from koopa.install import _release_install_lock

    lock = tmp_path / "install.lock"
    lock.write_text(str(os.getpid()))
    monkeypatch.setattr("koopa.install._install_lock_path", lambda: str(lock))
    with (
        patch("koopa.install.os.unlink", side_effect=PermissionError("permission denied")),
        pytest.raises(PermissionError, match="permission denied"),
    ):
        _release_install_lock()
    assert lock.exists()


def test_release_install_lock_handles_missing_and_other_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing locks are harmless and another process's lock is retained."""
    from koopa.install import _release_install_lock

    lock = tmp_path / "install.lock"
    monkeypatch.setattr("koopa.install._install_lock_path", lambda: str(lock))
    _release_install_lock()
    lock.write_text(str(os.getpid() + 1))
    _release_install_lock()
    assert lock.exists()


def test_release_install_lock_rejects_invalid_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A malformed lock is reported instead of silently retained."""
    from koopa.install import _release_install_lock

    lock = tmp_path / "install.lock"
    lock.write_text("invalid")
    monkeypatch.setattr("koopa.install._install_lock_path", lambda: str(lock))
    with pytest.raises(ValueError, match="invalid literal for int"):
        _release_install_lock()


def _make_app_json(installed_name: str, dep_name: str) -> dict:
    """Build a minimal app.json with one app that depends on dep_name."""
    return {
        installed_name: {
            "version": "1.0",
            "dependencies": [dep_name],
        },
        dep_name: {
            "version": "2.0",
        },
    }


def test_apps_with_missing_runtime_deps_clean(tmp_path: Path) -> None:
    """No results when all runtime deps are present in opt/."""
    from koopa.install import _apps_with_missing_runtime_deps

    opt_dir = tmp_path / "opt"
    (opt_dir / "openssl3").mkdir(parents=True)

    json_data = _make_app_json("curl", "openssl3")

    with (
        patch("koopa.install.import_app_json", return_value=json_data),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.app.koopa_opt_prefix", return_value=str(opt_dir)),
        patch("koopa.app.installed_apps", return_value=["curl"]),
        patch("koopa.app.os_id", return_value="macos-arm64"),
        patch("koopa.app.import_app_json", return_value=json_data),
    ):
        result = _apps_with_missing_runtime_deps()

    assert result == []


def test_apps_with_missing_runtime_deps_missing(tmp_path: Path) -> None:
    """Dependent is flagged when its runtime dep is absent from opt/."""
    from koopa.install import _apps_with_missing_runtime_deps

    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()
    # openssl3 is NOT present in opt/

    json_data = _make_app_json("curl", "openssl3")

    with (
        patch("koopa.install.import_app_json", return_value=json_data),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.app.koopa_opt_prefix", return_value=str(opt_dir)),
        patch("koopa.app.installed_apps", return_value=["curl"]),
        patch("koopa.app.os_id", return_value="macos-arm64"),
        patch("koopa.app.import_app_json", return_value=json_data),
    ):
        result = _apps_with_missing_runtime_deps()

    assert result == [("curl", "dependency openssl3 removed")]


def test_apps_with_missing_runtime_deps_skips_removed(tmp_path: Path) -> None:
    """Apps marked removed: true are not reported as needing rebuild."""
    from koopa.install import _apps_with_missing_runtime_deps

    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()

    json_data = {
        "curl": {
            "version": "1.0",
            "removed": True,
            "dependencies": ["openssl3"],
        },
        "openssl3": {"version": "2.0"},
    }

    with (
        patch("koopa.install.import_app_json", return_value=json_data),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.app.koopa_opt_prefix", return_value=str(opt_dir)),
        patch("koopa.app.installed_apps", return_value=["curl"]),
        patch("koopa.app.os_id", return_value="macos-arm64"),
        patch("koopa.app.import_app_json", return_value=json_data),
    ):
        result = _apps_with_missing_runtime_deps()

    assert result == []


def test_apps_with_missing_runtime_deps_alias_resolved(tmp_path: Path) -> None:
    """Alias-of entries are resolved before checking opt/."""
    from koopa.install import _apps_with_missing_runtime_deps

    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()
    # The canonical name openssl4 IS present; the alias openssl is not.
    (opt_dir / "openssl4").mkdir()

    json_data = {
        "curl": {
            "version": "1.0",
            "dependencies": ["openssl"],
        },
        "openssl": {"alias_of": "openssl4"},
        "openssl4": {"version": "3.0"},
    }

    with (
        patch("koopa.install.import_app_json", return_value=json_data),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.app.koopa_opt_prefix", return_value=str(opt_dir)),
        patch("koopa.app.installed_apps", return_value=["curl"]),
        patch("koopa.app.os_id", return_value="macos-arm64"),
        patch("koopa.app.import_app_json", return_value=json_data),
    ):
        result = _apps_with_missing_runtime_deps()

    # openssl4 exists in opt/, so curl should NOT be flagged.
    assert result == []


# -- _run_install_plan scheduler tests ----------------------------------------
# These tests use a fake ProcessPoolExecutor backed by threads so the scheduler
# logic can be exercised without spawning real child processes.


class _FakePoolExecutor:
    """Fake ProcessPoolExecutor that runs work on a thread pool instead of processes.

    The *initializer* is accepted but never run: the real one calls
    ``os.setsid()``, which must not run in the test process.
    """

    def __init__(
        self,
        *,
        mp_context: object = None,
        max_workers: int = 1,
        initializer: Callable[[], None] | None = None,
    ) -> None:
        import concurrent.futures

        _ = mp_context, initializer
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)

    def submit(self, fn: Callable, *args: object, **kwargs: object) -> concurrent.futures.Future:
        """Submit a callable to the underlying thread pool."""
        return self._pool.submit(fn, *args, **kwargs)

    def __enter__(self) -> _FakePoolExecutor:
        self._pool.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Delegate to the underlying thread pool."""
        self._pool.__exit__(exc_type, exc_val, exc_tb)


def _make_scheduler_config(
    app: str,
    _reason: str,
    *,
    is_binary: bool = True,
) -> InstallConfig:
    """Build a mock InstallConfig for scheduler tests."""
    from koopa.install import InstallConfig

    return InstallConfig(name=app, binary=is_binary, deps=False)


def _noop_worker(
    config: InstallConfig,
    pid_map: dict[str, int] | None = None,
) -> tuple[str, str, float, None, None, None]:
    """Worker that succeeds immediately."""
    return config.name, config.version, 0.0, None, None, None


def _fail_worker(
    config: InstallConfig,
    pid_map: dict[str, int] | None = None,
) -> tuple[str, str, float, str, None, None]:
    """Worker that always returns a structured failure tuple."""
    return config.name, config.version, 0.0, f"injected failure: {config.name}", None, None


def test_run_install_plan_single_app() -> None:
    """A single-app plan uses the turtle spinner and completes successfully."""
    import io

    from koopa.install import _run_install_plan

    class _TTY(io.StringIO):
        def isatty(self) -> bool:
            return True

    plan = [("myapp", "update")]
    dep_map: dict = {}
    calls: list[str] = []
    stderr = _TTY()

    def _worker(config, pid_map=None):  # noqa: ANN001, ANN202
        calls.append(config.name)
        return config.name, config.version, 0.0, None, None, None

    with (
        patch("concurrent.futures.ProcessPoolExecutor", _FakePoolExecutor),
        patch("koopa.install._install_app_worker", _worker),
        patch("koopa.io.import_app_json", return_value={"myapp": {}}),
        patch("koopa.install._remove_from_pending_plan"),
        patch("koopa.install._save_pending_plan"),
        patch("koopa.install.sys.stderr", stderr),
        patch("koopa.alert._supports_color", return_value=True),
    ):
        _run_install_plan(plan, dep_map, make_config=_make_scheduler_config)

    assert calls == ["myapp"]
    assert "🐢 | installing 1 app: myapp" in stderr.getvalue()


def test_run_install_plan_dep_order() -> None:
    """A dependent app is not dispatched until its dep completes."""
    from koopa.install import _run_install_plan

    plan = [("dep", ""), ("app", "")]
    dep_map = {"app": {"dep"}}
    dispatch_order: list[str] = []
    dep_done = threading.Event()

    def _worker(config, pid_map=None):  # noqa: ANN001, ANN202
        if config.name == "dep":
            dispatch_order.append("dep")
            dep_done.set()
            return config.name, config.version, 0.0, None, None, None
        dep_done.wait(timeout=5)
        dispatch_order.append("app")
        return config.name, config.version, 0.0, None, None, None

    with (
        patch("concurrent.futures.ProcessPoolExecutor", _FakePoolExecutor),
        patch("koopa.install._install_app_worker", _worker),
        patch("koopa.io.import_app_json", return_value={"dep": {}, "app": {}}),
        patch("koopa.install._remove_from_pending_plan"),
        patch("koopa.install._save_pending_plan"),
    ):
        _run_install_plan(plan, dep_map, make_config=_make_scheduler_config)

    assert dispatch_order.index("dep") < dispatch_order.index("app")


def test_run_install_plan_cpu_serialized() -> None:
    """At most one CPU-bound install runs at a time."""
    from koopa.install import InstallConfig, _run_install_plan

    plan = [("gcc", ""), ("llvm", "")]
    dep_map: dict = {}
    concurrent_cpu: list[int] = [0]
    max_concurrent: list[int] = [0]
    lock = threading.Lock()

    def _make(app: str, _reason: str) -> InstallConfig:
        return InstallConfig(name=app, binary=False, deps=False)

    def _worker(config, pid_map=None):  # noqa: ANN001, ANN202
        import time

        with lock:
            concurrent_cpu[0] += 1
            max_concurrent[0] = max(max_concurrent[0], concurrent_cpu[0])
        time.sleep(0.05)
        with lock:
            concurrent_cpu[0] -= 1
        return config.name, config.version, 0.05, None, None, None

    # Both are CPU-bound (gnu-app installer)
    json_data = {"gcc": {"installer": "gnu-app"}, "llvm": {"installer": "gnu-app"}}

    with (
        patch("concurrent.futures.ProcessPoolExecutor", _FakePoolExecutor),
        patch("koopa.install._install_app_worker", _worker),
        patch("koopa.io.import_app_json", return_value=json_data),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.install._remove_from_pending_plan"),
        patch("koopa.install._save_pending_plan"),
    ):
        _run_install_plan(plan, dep_map, make_config=_make)

    assert max_concurrent[0] == 1, f"Expected max 1 concurrent CPU build, got {max_concurrent[0]}"


def test_run_install_plan_io_parallel() -> None:
    """Up to KOOPA_INSTALL_JOBS IO-bound installs run concurrently."""
    import os

    from koopa.install import InstallConfig, _run_install_plan

    plan = [(f"app{i}", "") for i in range(4)]
    dep_map: dict = {}
    max_concurrent: list[int] = [0]
    current: list[int] = [0]
    lock = threading.Lock()

    def _make(app: str, _reason: str) -> InstallConfig:
        return InstallConfig(name=app, binary=True, deps=False)

    def _worker(config, pid_map=None):  # noqa: ANN001, ANN202
        import time

        with lock:
            current[0] += 1
            max_concurrent[0] = max(max_concurrent[0], current[0])
        time.sleep(0.05)
        with lock:
            current[0] -= 1
        return config.name, config.version, 0.05, None, None, None

    json_data = {f"app{i}": {} for i in range(4)}

    with (
        patch.dict(os.environ, {"KOOPA_INSTALL_JOBS": "4"}),
        patch("concurrent.futures.ProcessPoolExecutor", _FakePoolExecutor),
        patch("koopa.install._install_app_worker", _worker),
        patch("koopa.io.import_app_json", return_value=json_data),
        patch("koopa.app.import_app_json", return_value=json_data),
        patch("koopa.install._remove_from_pending_plan"),
        patch("koopa.install._save_pending_plan"),
    ):
        _run_install_plan(plan, dep_map, make_config=_make)

    assert max_concurrent[0] > 1, "Expected parallel IO installs"


def test_run_install_plan_failure_aborts() -> None:
    """A failing app stops dispatch and raises RuntimeError."""
    import pytest
    from koopa.install import _run_install_plan

    plan = [("bad", ""), ("good", "")]
    dep_map: dict = {}

    def _worker(config, pid_map=None):  # noqa: ANN001, ANN202
        if config.name == "bad":
            return config.name, config.version, 0.0, "injected", None, None
        return config.name, config.version, 0.0, None, None, None

    with (
        patch("concurrent.futures.ProcessPoolExecutor", _FakePoolExecutor),
        patch("koopa.install._install_app_worker", _worker),
        patch("koopa.io.import_app_json", return_value={"bad": {}, "good": {}}),
        patch("koopa.install._remove_from_pending_plan"),
        patch("koopa.install._save_pending_plan"),
        patch("koopa.alert.alert"),
        pytest.raises(RuntimeError, match=r"app.*failed"),
    ):
        _run_install_plan(plan, dep_map, make_config=_make_scheduler_config)


def test_run_install_plan_ctrl_c_stops_in_flight_installs() -> None:
    """Ctrl-C forwards SIGINT to in-flight apps, stops dispatch, then re-raises.

    The workers lead their own sessions, so the terminal's SIGINT reaches only
    the parent. Before this fix, the parent raised KeyboardInterrupt at once,
    the workers kept installing, and the pool's exit handlers blocked on them
    until more Ctrl-C presses printed shutdown tracebacks.
    """
    import io
    import signal

    from koopa.install import _run_install_plan

    plan = [("slow", ""), ("next", "")]
    dep_map = {"next": {"slow"}}
    sent: list[tuple[int, int]] = []
    stopped = threading.Event()
    calls: list[str] = []
    stderr = io.StringIO()

    def _record_signal(pgid: int, sig: int) -> None:
        sent.append((pgid, sig))
        stopped.set()

    def _worker(
        config: InstallConfig,
        pid_map: dict[str, int] | None = None,
    ) -> tuple[str, str, float, str, str, None]:
        calls.append(config.name)
        assert pid_map is not None
        pid_map[config.name] = 424242
        signal.raise_signal(signal.SIGINT)  # The handler runs in the main thread.
        assert stopped.wait(timeout=5), "parent did not forward SIGINT"
        return config.name, config.version, 0.0, "Interrupted.", "log tail\n", None

    handler_before = signal.getsignal(signal.SIGINT)
    with (
        patch("concurrent.futures.ProcessPoolExecutor", _FakePoolExecutor),
        patch("koopa.install._install_app_worker", _worker),
        patch("koopa.install._signal_worker_group", _record_signal),
        patch("koopa.io.import_app_json", return_value={"slow": {}, "next": {}}),
        patch("koopa.install._remove_from_pending_plan"),
        patch("koopa.install._save_pending_plan"),
        patch("koopa.install.sys.stderr", stderr),
        pytest.raises(KeyboardInterrupt),
    ):
        _run_install_plan(plan, dep_map, make_config=_make_scheduler_config)

    assert calls == ["slow"], "no new app may start after Ctrl-C"
    assert sent == [(424242, signal.SIGINT)]
    assert signal.getsignal(signal.SIGINT) is handler_before
    out = stderr.getvalue()
    assert "Stopping 1 install: slow." in out
    assert "log tail" not in out, "an interrupted app must not dump its log tail"


def test_install_app_worker_reports_ctrl_c_as_failure() -> None:
    """A Ctrl-C during install_app returns a failure result, not an exception.

    The worker takes SIGINT only while install_app runs, and restores the
    previous handler afterward, so an idle pool worker ignores Ctrl-C.
    """
    import signal

    from koopa.install import InstallConfig, _install_app_worker

    def _interrupted(_config: InstallConfig) -> None:
        assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        with patch("koopa.install.install_app", _interrupted):
            result = _install_app_worker(InstallConfig(name="myapp"))
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, previous)

    assert result[0] == "myapp"
    assert result[3] == "Interrupted."


def test_check_platform_support_appends_unsupported_note() -> None:
    """The gate error includes the app's unsupported_note when set."""
    import pytest
    from koopa.cli_main import _check_platform_support, _os_id

    app_meta = {
        "supported": {_os_id(): False},
        "unsupported_note": "Use a Linux x86_64 host instead.",
    }

    with pytest.raises(RuntimeError, match=r"Use a Linux x86_64 host instead\."):
        _check_platform_support("illumina-ica-cli", app_meta)


def test_check_platform_support_no_note() -> None:
    """The gate error is bare when unsupported_note is absent."""
    import pytest
    from koopa.cli_main import _check_platform_support, _os_id

    app_meta = {"supported": {_os_id(): False}}

    with pytest.raises(RuntimeError) as exc_info:
        _check_platform_support("some-app", app_meta)

    assert "\n" not in str(exc_info.value)


# -- _load_pending_plan resume-validation tests -------------------------------


def _write_pending_plan(cache_path: Path, created: str) -> None:
    import json as json_mod

    cache_path.write_text(
        json_mod.dumps(
            {
                "created": created,
                "source": "update",
                "plan": [{"app": "stale-app", "reason": "outdated"}],
            },
        ),
    )


def test_load_pending_plan_drops_app_installed_after_cache(tmp_path: Path) -> None:
    """An app installed (e.g. by hand) after the plan was cached is dropped."""
    import json as json_mod
    from datetime import UTC, datetime, timedelta

    from koopa.install import _load_pending_plan

    cache_path = tmp_path / "update-plan.json"
    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()

    created = datetime.now(tz=UTC) - timedelta(hours=1)
    _write_pending_plan(cache_path, created.isoformat())

    info_dir = opt_dir / "stale-app" / ".install"
    info_dir.mkdir(parents=True)
    installed_at = datetime.now(tz=UTC) - timedelta(minutes=30)  # after `created`
    info_dir.joinpath("info.json").write_text(
        json_mod.dumps({"date": installed_at.strftime("%Y-%m-%d %H:%M:%S")}),
    )

    with (
        patch("koopa.install._update_plan_cache_path", return_value=str(cache_path)),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
    ):
        plan = _load_pending_plan(source="update")

    assert plan == []


def test_load_pending_plan_keeps_app_installed_before_cache(tmp_path: Path) -> None:
    """An app whose install predates the cached plan is kept for resume."""
    import json as json_mod
    from datetime import UTC, datetime, timedelta

    from koopa.install import _load_pending_plan

    cache_path = tmp_path / "update-plan.json"
    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()

    created = datetime.now(tz=UTC) - timedelta(hours=1)
    _write_pending_plan(cache_path, created.isoformat())

    info_dir = opt_dir / "stale-app" / ".install"
    info_dir.mkdir(parents=True)
    installed_at = datetime.now(tz=UTC) - timedelta(hours=2)  # before `created`
    info_dir.joinpath("info.json").write_text(
        json_mod.dumps({"date": installed_at.strftime("%Y-%m-%d %H:%M:%S")}),
    )

    with (
        patch("koopa.install._update_plan_cache_path", return_value=str(cache_path)),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
    ):
        plan = _load_pending_plan(source="update")

    assert plan == [("stale-app", "outdated")]


def test_load_pending_plan_keeps_app_with_no_info_json(tmp_path: Path) -> None:
    """An app not (yet) installed at all is kept for resume."""
    from datetime import UTC, datetime, timedelta

    from koopa.install import _load_pending_plan

    cache_path = tmp_path / "update-plan.json"
    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()
    # No opt/stale-app directory at all.

    created = datetime.now(tz=UTC) - timedelta(hours=1)
    _write_pending_plan(cache_path, created.isoformat())

    with (
        patch("koopa.install._update_plan_cache_path", return_value=str(cache_path)),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
    ):
        plan = _load_pending_plan(source="update")

    assert plan == [("stale-app", "outdated")]


# ── push_app_build / push_missing_app_builds ─────────────────────────────────


def _link_python_versions(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    """Build app/python3.13/{3.13.9,3.13.15} with opt/python3.13 -> 3.13.15.

    3.13.9 sorts *after* 3.13.15 as a string, so a `sorted(listdir)[-1]` version
    pick lands on the wrong (unlinked) directory.
    """
    app_dir = tmp_path / "app"
    opt_dir = tmp_path / "opt"
    linked = app_dir / "python3.13" / "3.13.15"
    older = app_dir / "python3.13" / "3.13.9"
    linked.mkdir(parents=True)
    older.mkdir(parents=True)
    opt_dir.mkdir()
    (opt_dir / "python3.13").symlink_to(linked)
    return app_dir, opt_dir, linked, older


def test_push_app_build_uses_linked_version_not_string_max(tmp_path: Path) -> None:
    """push_app_build tars the version linked under opt/, not the string-max sibling."""
    from koopa.install import push_app_build

    app_dir, opt_dir, linked, older = _link_python_versions(tmp_path)
    json_data = {"python3.13": {"version": "3.13.15"}}

    with (
        patch("koopa.install.koopa_prefix", return_value="/opt/koopa"),
        patch("koopa.install.app_prefix", return_value=str(app_dir)),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.install.arch2", return_value="arm64"),
        patch("koopa.install.os_slug", return_value="macos"),
        patch("koopa.install.import_app_json", return_value=json_data),
        patch("koopa.aws.koopa_s3_bucket", return_value="artifacts-bucket"),
        patch("koopa.vendor.vendor_config", return_value=None),
        patch("koopa.install.run") as mock_run,
    ):
        push_app_build("python3.13")

    tar_args = mock_run.call_args_list[0].args
    assert tar_args[-1] == str(linked)
    assert str(older) not in tar_args

    cp_args = mock_run.call_args_list[1].args
    assert cp_args[-1].endswith("python3.13/3.13.15.tar.gz")


def test_push_app_build_raises_when_not_linked(tmp_path: Path) -> None:
    """push_app_build refuses to guess a version when opt/<name> isn't linked."""
    from koopa.install import push_app_build

    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()

    with (
        patch("koopa.install.koopa_prefix", return_value="/opt/koopa"),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        pytest.raises(FileNotFoundError),
    ):
        push_app_build("python3.13")


def test_push_missing_app_builds_checks_linked_version(tmp_path: Path) -> None:
    """push_missing_app_builds queries S3 for the linked version, not the string-max sibling.

    Pins ``import_app_json`` to a fixed revision rather than reading the real
    ``app.json`` -- the live python3.13 ``revision`` changes over time as the
    registry gets bumped, which previously made this test's hardcoded
    ``-r1`` suffix go stale on its own with no code regression involved.
    """
    from koopa.install import push_missing_app_builds

    _app_dir, opt_dir, _linked, _older = _link_python_versions(tmp_path)
    json_data = {"python3.13": {"version": "3.13.15", "revision": 1}}

    with (
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.install.arch2", return_value="arm64"),
        patch("koopa.install.os_slug", return_value="macos"),
        patch("koopa.install.import_app_json", return_value=json_data),
        patch("shutil.which", return_value="/usr/bin/aws"),
        patch("koopa.aws.koopa_s3_bucket", return_value="artifacts-bucket"),
        patch("koopa.aws.s3_object_exists", return_value=True) as mock_exists,
    ):
        push_missing_app_builds()

    key = mock_exists.call_args.args[1]
    assert key.endswith("python3.13/3.13.15-r1.tar.gz")
    assert "3.13.9" not in key


def test_can_push_binary_denies_private_non_builder_hosts() -> None:
    """Private acidgenomics hosts cannot push unless KOOPA_BUILDER=1."""
    from koopa.install import _can_push_binary

    with (
        patch("koopa.install.can_build_binary", return_value=False),
        patch("koopa.vendor.vendor_can_push", return_value=False),
        patch("koopa.install._has_private_access", return_value=True),
        patch("koopa.build.locate", return_value="/usr/bin/aws"),
    ):
        assert _can_push_binary() is False


def test_can_push_binary_allows_private_builder_hosts() -> None:
    """Private acidgenomics builders can push when aws CLI is available."""
    from koopa.install import _can_push_binary

    with (
        patch("koopa.install.can_build_binary", return_value=True),
        patch("koopa.install.koopa_prefix", return_value="/opt/koopa"),
        patch("koopa.vendor.vendor_can_push", return_value=False),
        patch("koopa.install._has_private_access", return_value=True),
        patch("koopa.build.locate", return_value="/usr/bin/aws"),
    ):
        assert _can_push_binary() is True


def test_can_push_binary_requires_aws_cli_for_private_path() -> None:
    """Private push path is disabled when aws CLI is unavailable."""
    from koopa.install import _can_push_binary

    with (
        patch("koopa.install.can_build_binary", return_value=False),
        patch("koopa.vendor.vendor_can_push", return_value=False),
        patch("koopa.install._has_private_access", return_value=True),
        patch("koopa.build.locate", side_effect=FileNotFoundError),
    ):
        assert _can_push_binary() is False


def test_can_push_binary_denies_non_default_prefix() -> None:
    """A builder with private access still can't push from a non-'/opt/koopa' prefix.

    Pushed tarballs record absolute paths ('tar -Pcz'), so a tarball built
    against any other prefix can never be extracted by a puller.
    """
    from koopa.install import _can_push_binary

    with (
        patch("koopa.install.can_build_binary", return_value=True),
        patch("koopa.install.koopa_prefix", return_value="/home/u/.local/share/koopa"),
        patch("koopa.vendor.vendor_can_push", return_value=False),
        patch("koopa.install._has_private_access", return_value=True),
        patch("koopa.build.locate", return_value="/usr/bin/aws"),
    ):
        assert _can_push_binary() is False


def test_can_build_binary_reads_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    """A builder flag set only in '.env' is still recognized.

    Regression test: koopa's own '.envrc' loads '<koopa-root>/.env' through
    direnv, and 'revert_direnv_env' deletes every variable direnv added, so an
    environment-only read demoted a '.env'-configured builder to a consumer.
    """
    from koopa.install import can_build_binary

    monkeypatch.delenv("KOOPA_BUILDER", raising=False)
    with patch("koopa.aws._parse_dotenv", return_value={"KOOPA_BUILDER": "1"}):
        assert can_build_binary() is True


def test_can_build_binary_environment_zero_overrides_dotenv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit 'KOOPA_BUILDER=0' in the environment still wins over '.env'."""
    from koopa.install import can_build_binary

    monkeypatch.setenv("KOOPA_BUILDER", "0")
    with patch("koopa.aws._parse_dotenv", return_value={"KOOPA_BUILDER": "1"}):
        assert can_build_binary() is False


def test_builder_never_gets_install_and_push_both_true() -> None:
    """A '.env'-configured builder can push but never attempts a binary install.

    Regression test for the evaluation-order trap: '_can_install_binary()' used
    to read 'can_build_binary()' before anything triggered a '.env' re-read, so
    a builder whose flag lived only in '.env' got 'binary=True' and (correctly)
    'push=True' at once -- the exact combination '_can_install_binary()' exists
    to prevent.
    """
    from koopa.install import _can_install_binary, _can_push_binary

    with (
        patch("koopa.install.koopa_prefix", return_value="/opt/koopa"),
        patch("koopa.install.can_build_binary", return_value=True),
        patch("koopa.vendor.vendor_can_pull", return_value=False),
        patch("koopa.vendor.vendor_can_push", return_value=False),
        patch("koopa.install._has_private_access", return_value=True),
        patch("koopa.build.locate", return_value="/usr/bin/aws"),
    ):
        assert _can_install_binary() is False
        assert _can_push_binary() is True


def test_run_python_installer_resolves_via_app_json_installer_key() -> None:
    """A binary miss for e.g. 'python3.12' falls back through its 'installer' key.

    Regression test for the binary-miss fallback, which used to check only
    'has_python_installer(config.name, ...)'. 'python3.12' has no direct
    registry entry, only 'installer: python' in app.json, so the fallback
    re-raised the original binary-download error instead of building from
    source.
    """
    from koopa.install import InstallConfig, _run_python_installer

    config = InstallConfig(
        name="python3.12", version="3.12.14", prefix="/opt/koopa/app/python3.12/3.12.14"
    )
    calls: list[dict] = []

    def _fake_installer(**kwargs):  # noqa: ANN003, ANN202
        calls.append(kwargs)

    with (
        patch(
            "koopa.installers.has_python_installer",
            side_effect=lambda name, *_a, **_kw: name == "python",
        ),
        patch("koopa.installers.get_python_installer", return_value=_fake_installer),
        patch("koopa.install._app_json_installer", return_value="python"),
    ):
        result = _run_python_installer(config, fallback_note=True)

    assert result is True
    assert calls == [
        {
            "name": "python3.12",
            "version": "3.12.14",
            "prefix": "/opt/koopa/app/python3.12/3.12.14",
            "passthrough_args": [],
        }
    ]


def test_run_python_installer_returns_false_when_no_installer_exists() -> None:
    """No installer anywhere resolves to False, not an exception.

    The caller ('install_app') decides how to fail: re-raise the original
    binary error, or raise 'FileNotFoundError' on the non-binary path.
    """
    from koopa.install import InstallConfig, _run_python_installer

    config = InstallConfig(name="totally-unregistered-app")

    with (
        patch("koopa.installers.has_python_installer", return_value=False),
        patch("koopa.install._app_json_installer", return_value=""),
    ):
        assert _run_python_installer(config) is False


def test_push_app_build_rejects_non_default_prefix(tmp_path: Path) -> None:
    """push_app_build refuses to build a tarball outside '/opt/koopa'."""
    from koopa.install import push_app_build

    _app_dir, opt_dir, _linked, _older = _link_python_versions(tmp_path)

    with (
        patch("koopa.install.koopa_prefix", return_value="/home/u/.local/share/koopa"),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        pytest.raises(RuntimeError, match="/opt/koopa"),
    ):
        push_app_build("python3.13")


def test_link_in_bin_replaces_non_symlink_file(tmp_path: Path) -> None:
    """A self-updater (e.g. agy) can clobber a koopa-managed link with a real file.

    Regression test: this previously raised 'FileExistsError' from 'os.symlink()'
    on the next 'koopa update', aborting the whole run.
    """
    from koopa.install import link_in_bin

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    source = tmp_path / "app" / "agy"
    source.parent.mkdir()
    source.write_text("#!/bin/sh\n")
    target = bin_dir / "agy"
    target.write_bytes(b"not a symlink")

    with patch("koopa.install.bin_prefix", return_value=str(bin_dir)):
        link_in_bin(name="agy", source=str(source))

    assert target.is_symlink()
    assert Path(target).resolve() == source.resolve()


def test_link_in_bin_replaces_broken_symlink(tmp_path: Path) -> None:
    """A stale symlink to a removed app version is replaced, not left dangling."""
    from koopa.install import link_in_bin

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    source = tmp_path / "app" / "tool"
    source.parent.mkdir()
    source.write_text("#!/bin/sh\n")
    target = bin_dir / "tool"
    target.symlink_to(tmp_path / "app" / "gone")

    with patch("koopa.install.bin_prefix", return_value=str(bin_dir)):
        link_in_bin(name="tool", source=str(source))

    assert target.resolve() == source.resolve()


def test_link_in_opt_refuses_to_replace_a_real_directory(tmp_path: Path) -> None:
    """A real directory at the target is never implicitly removed."""
    from koopa.install import link_in_opt

    opt_dir = tmp_path / "opt"
    source = tmp_path / "app" / "curl" / "8.0"
    source.mkdir(parents=True)
    target_dir = opt_dir / "curl"
    target_dir.mkdir(parents=True)

    with (
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        pytest.raises(IsADirectoryError),
    ):
        link_in_opt(name="curl", source=str(source))


def test_parse_ldd_missing_reports_broken_soname() -> None:
    """A 'not found' line yields the library name before the '=>'."""
    from koopa.install import _parse_ldd_missing

    output = (
        "\tlibluv.so.1 => /opt/koopa/app/neovim/0.12.5/libexec/lib/libluv.so.1\n"
        "\tlibunibilium.so.. => not found\n"
        "\tlibm.so.6 => /lib/x86_64-linux-gnu/libm.so.6\n"
    )

    assert _parse_ldd_missing(output) == ["libunibilium.so.."]


def test_parse_ldd_missing_clean_output() -> None:
    """No 'not found' lines yields an empty list."""
    from koopa.install import _parse_ldd_missing

    output = "\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6\n"

    assert _parse_ldd_missing(output) == []


def test_parse_ldd_missing_non_dynamic_executable() -> None:
    """Ldd's 'not a dynamic executable' message is not mistaken for a miss."""
    from koopa.install import _parse_ldd_missing

    assert _parse_ldd_missing("\tnot a dynamic executable\n") == []


def test_is_elf_true_for_elf_magic(tmp_path: Path) -> None:
    """A file starting with the ELF magic bytes is detected as ELF."""
    from koopa.install import _is_elf

    binary = tmp_path / "nvim"
    binary.write_bytes(b"\x7fELF" + b"\x00" * 12)

    assert _is_elf(str(binary)) is True


def test_is_elf_false_for_script(tmp_path: Path) -> None:
    """A shebang script is not mistaken for an ELF binary."""
    from koopa.install import _is_elf

    script = tmp_path / "age-keygen"
    script.write_text("#!/bin/sh\necho hi\n")

    assert _is_elf(str(script)) is False


def test_missing_shared_libs_noop_on_macos(tmp_path: Path) -> None:
    """The check is Linux-only; otool does not report missing libs like ldd."""
    from koopa.install import _missing_shared_libs

    binary = tmp_path / "nvim"
    binary.write_bytes(b"\x7fELF" + b"\x00" * 12)

    with patch("koopa.install.is_linux", return_value=False):
        assert _missing_shared_libs(str(binary)) == []


@pytest.mark.parametrize("diagnostic", ["not a dynamic executable", "statically linked"])
@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_missing_shared_libs_accepts_static_elf(diagnostic: str, stream: str) -> None:
    """Static ELF executables can make ldd exit 1 without missing libraries."""
    from koopa.install import _missing_shared_libs

    error = subprocess.CalledProcessError(
        1,
        ["ldd", "pandoc"],
        output=f"\t{diagnostic}\n" if stream == "stdout" else "",
        stderr=f"\t{diagnostic}\n" if stream == "stderr" else "",
    )
    with (
        patch("koopa.install.is_linux", return_value=True),
        patch("koopa.install.shutil.which", return_value="/usr/bin/ldd"),
        patch("koopa.install._is_elf", return_value=True),
        patch("koopa.install.subprocess.run", side_effect=error) as run,
    ):
        assert _missing_shared_libs("pandoc") == []
    assert run.call_args.kwargs["env"]["LC_ALL"] == "C"


@pytest.mark.parametrize(
    ("returncode", "diagnostic"),
    [(1, "invalid ELF header"), (1, ""), (2, "not a dynamic executable")],
)
def test_missing_shared_libs_propagates_ldd_failure(returncode: int, diagnostic: str) -> None:
    """Unrecognized ldd failures still abort the installation."""
    from koopa.install import _missing_shared_libs

    error = subprocess.CalledProcessError(returncode, ["ldd", "pandoc"], stderr=diagnostic)
    with (
        patch("koopa.install.is_linux", return_value=True),
        patch("koopa.install.shutil.which", return_value="/usr/bin/ldd"),
        patch("koopa.install._is_elf", return_value=True),
        patch("koopa.install.subprocess.run", side_effect=error),
        pytest.raises(subprocess.CalledProcessError) as raised,
    ):
        _missing_shared_libs("pandoc")
    assert raised.value is error


def test_missing_shared_libs_reports_unresolved_dependency() -> None:
    """Successful ldd invocations still report unresolved shared libraries."""
    from koopa.install import _missing_shared_libs

    result = subprocess.CompletedProcess(
        ["ldd", "nvim"], 0, stdout="\tlibunibilium.so.4 => not found\n", stderr=""
    )
    with (
        patch("koopa.install.is_linux", return_value=True),
        patch("koopa.install.shutil.which", return_value="/usr/bin/ldd"),
        patch("koopa.install._is_elf", return_value=True),
        patch("koopa.install.subprocess.run", return_value=result),
    ):
        assert _missing_shared_libs("nvim") == ["libunibilium.so.4"]


def test_link_conda_binaries_raises_on_broken_linkage(tmp_path: Path) -> None:
    """A binary with an unresolved shared library fails the install loudly."""
    from koopa.install import _link_conda_binaries

    prefix = tmp_path / "app" / "neovim" / "0.12.5"
    libexec = prefix / "libexec"
    libexec_bin = libexec / "bin"
    libexec_bin.mkdir(parents=True)
    (libexec_bin / "nvim").write_bytes(b"\x7fELF" + b"\x00" * 12)
    conda_meta = libexec / "conda-meta"
    conda_meta.mkdir()
    (conda_meta / "nvim-0.12.5-h5d254f0_0.json").write_text('{"files": ["bin/nvim"]}')

    with (
        patch(
            "koopa.install._missing_shared_libs",
            return_value=["libunibilium.so.."],
        ),
        pytest.raises(RuntimeError, match=r"libunibilium\.so\.\."),
    ):
        _link_conda_binaries(
            name="nvim",
            version="0.12.5",
            prefix=str(prefix),
            libexec=str(libexec),
        )


def test_link_conda_binaries_ignores_undeclared_bin(tmp_path: Path) -> None:
    """A broken binary app.json does not declare under 'bin' does not fail the install.

    Regression test: emacs's Linux conda package bundles a libgccjit
    compiler driver in its own bin/ for native compilation. koopa never
    links that driver into <prefix>/bin (app.json's 'bin' list for emacs is
    only emacs/emacsclient/etags), and the driver resolves its shared
    libraries via its own RUNPATH rather than the env's top-level lib/.
    """
    from koopa.install import _link_conda_binaries

    prefix = tmp_path / "app" / "emacs" / "31.1"
    libexec = prefix / "libexec"
    libexec_bin = libexec / "bin"
    libexec_bin.mkdir(parents=True)
    (libexec_bin / "emacs").write_bytes(b"\x7fELF" + b"\x00" * 12)
    (libexec_bin / "x86_64-conda-linux-gnu-gcc-15.3.0").write_bytes(b"\x7fELF" + b"\x00" * 12)
    conda_meta = libexec / "conda-meta"
    conda_meta.mkdir()
    (conda_meta / "emacs-31.1-h2ad1345_0.json").write_text(
        '{"files": ["bin/emacs", "bin/x86_64-conda-linux-gnu-gcc-15.3.0"]}'
    )

    def _fake_missing(binary: str) -> list[str]:
        if binary.endswith("x86_64-conda-linux-gnu-gcc-15.3.0"):
            return ["libiconv.so.2"]
        return []

    with (
        patch("koopa.install._missing_shared_libs", side_effect=_fake_missing),
        patch(
            "koopa.app.import_app_json",
            return_value={"emacs": {"bin": ["emacs", "emacsclient", "etags"]}},
        ),
    ):
        _link_conda_binaries(
            name="emacs",
            version="31.1",
            prefix=str(prefix),
            libexec=str(libexec),
            app_name="emacs",
        )

    assert (prefix / "bin" / "emacs").is_symlink()
    assert (prefix / "bin" / "x86_64-conda-linux-gnu-gcc-15.3.0").is_symlink()


def test_link_conda_binaries_raises_on_declared_bin_broken(tmp_path: Path) -> None:
    """A broken binary app.json does declare under 'bin' still fails the install."""
    from koopa.install import _link_conda_binaries

    prefix = tmp_path / "app" / "emacs" / "31.1"
    libexec = prefix / "libexec"
    libexec_bin = libexec / "bin"
    libexec_bin.mkdir(parents=True)
    (libexec_bin / "emacs").write_bytes(b"\x7fELF" + b"\x00" * 12)
    (libexec_bin / "x86_64-conda-linux-gnu-gcc-15.3.0").write_bytes(b"\x7fELF" + b"\x00" * 12)
    conda_meta = libexec / "conda-meta"
    conda_meta.mkdir()
    (conda_meta / "emacs-31.1-h2ad1345_0.json").write_text(
        '{"files": ["bin/emacs", "bin/x86_64-conda-linux-gnu-gcc-15.3.0"]}'
    )

    def _fake_missing(binary: str) -> list[str]:
        if binary.endswith("/emacs"):
            return ["libgtk-3.so.0"]
        return []

    with (
        patch("koopa.install._missing_shared_libs", side_effect=_fake_missing),
        patch(
            "koopa.app.import_app_json",
            return_value={"emacs": {"bin": ["emacs", "emacsclient", "etags"]}},
        ),
        pytest.raises(RuntimeError, match=r"libgtk-3\.so\.0"),
    ):
        _link_conda_binaries(
            name="emacs",
            version="31.1",
            prefix=str(prefix),
            libexec=str(libexec),
            app_name="emacs",
        )


# ── failed root app reporting ───────────────────────────────────────────────


def test_run_install_plan_reports_failed_root_app() -> None:
    """A failed root app is reported in InstallPlanError.failed_apps."""
    from koopa.install import InstallPlanError, _run_install_plan

    def _worker(config, pid_map=None):  # noqa: ANN001, ANN202
        return (
            config.name,
            config.version,
            0.0,
            "Command '[...]' returned non-zero exit status 1.",
            "ERROR: No matching distribution found for pyright==1.1.412\n",
            None,
        )

    with (
        patch("concurrent.futures.ProcessPoolExecutor", _FakePoolExecutor),
        patch("koopa.install._install_app_worker", _worker),
        patch("koopa.io.import_app_json", return_value={"pyright": {}}),
        patch("koopa.install._remove_from_pending_plan"),
        patch("koopa.install._save_pending_plan"),
        pytest.raises(InstallPlanError) as exc_info,
    ):
        _run_install_plan([("pyright", "")], {}, make_config=_make_scheduler_config)

    assert exc_info.value.failed_apps == ["pyright"]


def test_install_python_package_two_phase_pip_install(tmp_path: Path) -> None:
    """The app.json pin installs unpinned-by-age; its dependencies do not.

    Phase 1 installs the exact pin with `--no-deps` while a site pip.conf
    suppresses any configured dependency cooldown. Phase 2 removes that
    file before resolving dependencies and `extra_packages`, so a
    user-configured cooldown (global.uploaded-prior-to) governs them.
    """
    import os

    from koopa.install import install_python_package

    prefix = tmp_path / "prefix"
    libexec = str(prefix / "libexec")
    pip_conf = os.path.join(libexec, "pip.conf")
    calls: list[list[str]] = []
    pip_conf_present_at_call: list[bool] = []

    def fake_run(args: list[str], **_kwargs: object) -> None:
        calls.append(args)
        if args[1:3] == ["-m", "venv"]:
            os.makedirs(os.path.join(args[3], "bin"), exist_ok=True)
        if args[1:2] == ["install"]:
            pip_conf_present_at_call.append(os.path.isfile(pip_conf))

    with (
        patch("koopa.install.subprocess.run", side_effect=fake_run),
        patch("koopa.install._link_pip_binaries"),
    ):
        install_python_package(
            pip_name="example",
            egg_name="example",
            version="2.0.0",
            prefix=str(prefix),
            extra_packages=["extra-dep"],
        )

    pip_calls = [c for c in calls if c[1:2] == ["install"]]
    assert len(pip_calls) == 2
    phase1, phase2 = pip_calls
    assert "--no-deps" in phase1
    assert "example==2.0.0" in phase1
    assert "extra-dep" not in phase1
    assert "--no-deps" not in phase2
    assert "example==2.0.0" in phase2
    assert "extra-dep" in phase2
    assert pip_conf_present_at_call == [True, False]
    assert not os.path.isfile(pip_conf)
    # A hidden credential prompt (stdout goes to the build log) must fail
    # fast, not wait on the terminal.
    assert "--no-input" in phase1
    assert "--no-input" in phase2


def test_install_python_package_derives_egg_name_from_pip_name(tmp_path: Path) -> None:
    """Without `egg_name`, the RECORD lookup uses `pip_name`, not the app name.

    The `dbt` app installs the `dbt-core` distribution, so the lookup must
    search for `dbt_core`. Extras are not part of the dist-info name.
    """
    import os

    from koopa.install import install_python_package

    def fake_run(args: list[str], **_kwargs: object) -> None:
        if args[1:3] == ["-m", "venv"]:
            os.makedirs(os.path.join(args[3], "bin"), exist_ok=True)

    with (
        patch("koopa.install.subprocess.run", side_effect=fake_run),
        patch("koopa.install._app_dependencies", return_value=[]),
        patch("koopa.install._link_pip_binaries") as link,
    ):
        install_python_package(
            name="dbt",
            pip_name="dbt-core[extra]",
            version="1.12.6",
            prefix=str(tmp_path / "prefix"),
        )

    assert link.call_args.kwargs["egg_name"] == "dbt_core"


def test_find_dist_record_normalizes_names(tmp_path: Path) -> None:
    """The RECORD lookup matches PEP 503 equivalent dist-info names only."""
    from koopa.install import _find_dist_record

    for entry in (
        "dbt_core-1.12.6.dist-info",
        "dbt_core_experimental_parser-2.0.11.dist-info",
        "PyYAML-6.0.2.dist-info",
    ):
        (tmp_path / entry).mkdir()
        (tmp_path / entry / "RECORD").touch()
    site = str(tmp_path)
    dbt_record = str(tmp_path / "dbt_core-1.12.6.dist-info" / "RECORD")

    assert _find_dist_record(site, egg_name="dbt-core", version="1.12.6") == dbt_record
    assert _find_dist_record(site, egg_name="DBT.Core", version="1.12.6") == dbt_record
    assert _find_dist_record(site, egg_name="pyyaml", version="6.0.2") == str(
        tmp_path / "PyYAML-6.0.2.dist-info" / "RECORD"
    )
    assert _find_dist_record(site, egg_name="dbt", version="1.12.6") is None


def test_find_dist_record_prefers_matching_version(tmp_path: Path) -> None:
    """A dist-info at the requested version wins; otherwise any match is used."""
    from koopa.install import _find_dist_record

    for entry in ("example-1.0.0.dist-info", "example-2.0.0.dist-info"):
        (tmp_path / entry).mkdir()
        (tmp_path / entry / "RECORD").touch()
    site = str(tmp_path)

    assert _find_dist_record(site, egg_name="example", version="2.0.0") == str(
        tmp_path / "example-2.0.0.dist-info" / "RECORD"
    )
    assert _find_dist_record(site, egg_name="example", version="3.0.0") == str(
        tmp_path / "example-1.0.0.dist-info" / "RECORD"
    )


def test_update_venv_uv_extras_exempts_first_party_from_cooldown(tmp_path: Path) -> None:
    """Koopa's venv extras install exempts first-party syntactic from cooldown.

    A configured dependency cooldown (exclude-newer in ~/.config/uv/uv.toml)
    must still govern third-party extras, so no global override is passed.
    """
    from koopa.install import _update_venv

    prefix = tmp_path
    (prefix / ".python-version").write_text("3.14\n")
    venv_dir = prefix / ".venv"
    (venv_dir / "bin").mkdir(parents=True)
    (venv_dir / "bin" / "python3").touch()
    (venv_dir / "pyvenv.cfg").write_text("version = 3.14.0\n")

    captured: list[list[str]] = []

    def fake_run(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        if args[-1] == "--version":
            return subprocess.CompletedProcess(args, 0, stdout="Python 3.14.0\n")
        if "-c" in args:
            return subprocess.CompletedProcess(args, 0, stdout=str(venv_dir / "site-packages"))
        captured.append(args)
        return subprocess.CompletedProcess(args, 0)

    with (
        patch("koopa.install.is_owner", return_value=True),
        patch("koopa.install.shutil.which", return_value="/usr/bin/uv"),
        patch("koopa.install.subprocess.run", side_effect=fake_run),
    ):
        _update_venv(str(prefix))

    assert len(captured) == 1
    assert "--exclude-newer" not in captured[0]
    idx = captured[0].index("--exclude-newer-package")
    assert captured[0][idx + 1] == "acidgenomics-syntactic=false"


def test_update_venv_removes_legacy_syntactic_before_install(tmp_path: Path) -> None:
    """Remove the old distribution before installing its renamed replacement."""
    from koopa.install import _update_venv

    (tmp_path / ".python-version").write_text("3.14\n")
    venv_dir = tmp_path / ".venv"
    (venv_dir / "bin").mkdir(parents=True)
    (venv_dir / "bin" / "python3").touch()
    (venv_dir / "pyvenv.cfg").write_text("version = 3.14.0\n")
    dist = venv_dir / "lib" / "python3.14" / "site-packages" / "syntactic-0.1.0.dist-info"
    dist.mkdir(parents=True)
    (dist / "RECORD").touch()

    captured: list[list[str]] = []

    def fake_run(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        if args[-1] == "--version":
            return subprocess.CompletedProcess(args, 0, stdout="Python 3.14.0\n")
        if "-c" in args:
            return subprocess.CompletedProcess(args, 0, stdout=str(venv_dir / "site-packages"))
        captured.append(args)
        return subprocess.CompletedProcess(args, 0)

    with (
        patch("koopa.install.is_owner", return_value=True),
        patch("koopa.install.shutil.which", return_value="/usr/bin/uv"),
        patch("koopa.install.subprocess.run", side_effect=fake_run),
    ):
        _update_venv(str(tmp_path))

    assert [args[2] for args in captured] == ["uninstall", "install"]
    assert captured[0][-1] == "syntactic"


def test_update_venv_recreates_on_patch_version_change(tmp_path: Path) -> None:
    """A venv whose interpreter moved to a new patch version is recreated.

    The venv symlinks the bootstrap Python, so a patch upgrade changes what
    runs while pyvenv.cfg keeps the old patch version.
    """
    from koopa.install import _update_venv

    (tmp_path / ".python-version").write_text("3.14\n")
    venv_dir = tmp_path / ".venv"
    (venv_dir / "bin").mkdir(parents=True)
    (venv_dir / "bin" / "python3").touch()
    (venv_dir / "pyvenv.cfg").write_text("version = 3.14.7\n")

    class _RecreatedError(Exception):
        pass

    def fake_run(args, **_kwargs: object):  # noqa: ANN001, ANN202
        return subprocess.CompletedProcess(args, 0, stdout="Python 3.14.8\n")

    with (
        patch("koopa.install.is_owner", return_value=True),
        patch("koopa.install.subprocess.run", side_effect=fake_run),
        patch("koopa.install.shutil.rmtree", side_effect=_RecreatedError) as rmtree,
        pytest.raises(_RecreatedError),
    ):
        _update_venv(str(tmp_path))

    rmtree.assert_called_once_with(str(venv_dir))


def test_update_venv_recreates_for_new_minor(tmp_path: Path) -> None:
    """A minor upgrade recreates the venv using the bootstrap interpreter."""
    from koopa.install import _update_venv

    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    old_minor = sys.version_info.minor - 1
    (tmp_path / ".python-version").write_text(f"{version}\n")
    venv_dir = tmp_path / ".venv"
    venv_dir.mkdir()
    (venv_dir / "pyvenv.cfg").write_text(f"version = {sys.version_info.major}.{old_minor}.0\n")
    (venv_dir / "old-marker").touch()
    bootstrap_bin = tmp_path / "bootstrap" / "bin"
    bootstrap_bin.mkdir(parents=True)
    (bootstrap_bin / "python3").symlink_to(sys.executable)

    with (
        patch("koopa.install.is_owner", return_value=True),
        patch("koopa.prefix.bootstrap_prefix", return_value=str(bootstrap_bin.parent)),
        patch("koopa.install.shutil.which", return_value=None),
    ):
        _update_venv(str(tmp_path))

    assert not (venv_dir / "old-marker").exists()
    result = subprocess.run(
        [str(venv_dir / "bin" / "python3"), "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.startswith(f"Python {version}.")

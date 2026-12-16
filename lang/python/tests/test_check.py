"""Check module unit tests."""

from pathlib import Path
from unittest.mock import patch

import pytest


def _write_json(path: Path, data: dict) -> None:
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def _link_app(opt_dir: Path, app_dir: Path, name: str, version: str) -> Path:
    """Create app/<name>/<version> and symlink opt/<name> to it. Returns the version dir."""
    version_dir = app_dir / name / version
    version_dir.mkdir(parents=True)
    (opt_dir / name).symlink_to(version_dir)
    return version_dir


def _dep_issue(
    tmp_path: Path,
    dep_version: str,
    dep_revision: str | None,
    info: dict,
    *,
    dep_info: dict | None = None,
    installer: str = "",
) -> list:
    """Set up myapp -> dep and return actionable issues for myapp.

    myapp is linked at version 1.0 with the given .install/info.json and
    *installer*. dep is linked at *dep_version*, optionally with a
    .install/revision file and a .install/info.json of *dep_info*.
    """
    from koopa.check import _iter_installed_app_issues

    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()
    app_dir = tmp_path / "app"
    app_dir.mkdir()

    myapp_dir = _link_app(opt_dir, app_dir, "myapp", "1.0")
    _write_json(myapp_dir / ".install" / "info.json", info)

    dep_dir = _link_app(opt_dir, app_dir, "dep", dep_version)
    if dep_revision is not None:
        (dep_dir / ".install").mkdir()
        (dep_dir / ".install" / "revision").write_text(dep_revision)
    if dep_info is not None:
        _write_json(dep_dir / ".install" / "info.json", dep_info)

    json_data = {
        "myapp": {"version": "1.0", "dependencies": ["dep"], "installer": installer},
        "dep": {"version": "9.9"},  # app.json target; must never be consulted for staleness
    }

    with (
        patch("koopa.check.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.check.import_app_json", return_value=json_data),
        patch("koopa.check.installed_apps", return_value=["myapp"]),
        patch("koopa.system.os_id", return_value="macos-arm64"),
    ):
        issues = _iter_installed_app_issues()

    return [(n, r) for n, r, actionable in issues if n == "myapp" and actionable]


def test_dep_version_bumped_in_app_json_only_not_flagged(tmp_path: Path) -> None:
    """A dep bumped in app.json but not yet rebuilt on disk doesn't flag dependents.

    Regression test: app.json's target dep version ("9.9" here) must never be
    compared against the recorded value. Only the installed dep (2.0) matters.
    """
    issues = _dep_issue(
        tmp_path,
        dep_version="2.0",
        dep_revision=None,
        info={"dep_versions": {"dep": "2.0"}, "dep_revisions": {}},
    )
    assert issues == []


def test_dep_version_changed_on_disk_flagged(tmp_path: Path) -> None:
    """A dep installed at a different version than recorded flags the dependent."""
    issues = _dep_issue(
        tmp_path,
        dep_version="3.0",
        dep_revision=None,
        info={"dep_versions": {"dep": "2.0"}, "dep_revisions": {}},
    )
    assert len(issues) == 1
    assert issues[0][1] == "dependency dep version changed: 2.0 -> 3.0"


def test_python_alias_change_reports_missing_install_time_version(tmp_path: Path) -> None:
    """A Python alias promotion explains that the target lacks recorded metadata."""
    from koopa.check import _iter_installed_app_issues

    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    package_dir = _link_app(opt_dir, app_dir, "myapp", "1.0")
    _write_json(
        package_dir / ".install" / "info.json",
        {
            "dependencies": ["python"],
            "dep_versions": {"python3.14": "3.14.11"},
            "dep_revisions": {},
        },
    )
    _link_app(opt_dir, app_dir, "python3.15", "3.15.3")
    registry = {
        "myapp": {"version": "1.0", "installer": "python-package"},
        "python": {"alias_of": "python3.15"},
        "python3.15": {"version": "3.15.3"},
    }

    with (
        patch("koopa.check.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.check.import_app_json", return_value=registry),
        patch("koopa.check.installed_apps", return_value=["myapp"]),
        patch("koopa.system.os_id", return_value="macos-arm64"),
    ):
        issues = _iter_installed_app_issues()

    assert issues == [("myapp", "no recorded install-time version for dependency python3.15", True)]


def test_dep_revision_bumped_on_disk_flagged(tmp_path: Path) -> None:
    """A dep rebuilt at a higher revision (same version) flags the dependent."""
    issues = _dep_issue(
        tmp_path,
        dep_version="2.0",
        dep_revision="2",
        info={"dep_versions": {"dep": "2.0"}, "dep_revisions": {"dep": 1}},
    )
    assert len(issues) == 1
    assert issues[0][1] == "dependency dep revised: 1 -> 2"


def test_dep_rebuilt_after_install_at_same_version_flagged(tmp_path: Path) -> None:
    """A dep rebuilt at the same version and revision after myapp flags myapp.

    Regression test: libxml2 2.15.4 was rebuilt against a new zlib, but
    libxslt, built earlier against it, kept loading the old zlib.
    """
    issues = _dep_issue(
        tmp_path,
        dep_version="2.0",
        dep_revision=None,
        info={"date": "2026-11-01 15:52:19", "dep_versions": {"dep": "2.0"}},
        dep_info={"date": "2026-11-05 16:46:01"},
    )
    assert issues == [("myapp", "dependency dep rebuilt after this install")]


def test_dep_installed_before_app_not_flagged(tmp_path: Path) -> None:
    """A dep installed before myapp, and unchanged since, does not flag myapp."""
    issues = _dep_issue(
        tmp_path,
        dep_version="2.0",
        dep_revision=None,
        info={"date": "2026-11-05 16:46:01", "dep_versions": {"dep": "2.0"}},
        dep_info={"date": "2026-11-01 15:52:19"},
    )
    assert issues == []


def test_isolated_installer_runtime_rebuild_not_flagged(tmp_path: Path) -> None:
    """A rebuilt runtime of an isolated installer (python for python-package) is skipped."""
    issues = _dep_issue(
        tmp_path,
        dep_version="2.0",
        dep_revision=None,
        info={"date": "2026-11-01 15:52:19", "dep_versions": {"dep": "2.0"}},
        dep_info={"date": "2026-11-05 16:46:01"},
        installer="dep-package",
    )
    assert issues == []


def test_recorded_empty_deps_not_flagged_by_firewall_dict_reresolution(
    tmp_path: Path,
) -> None:
    """A dict-typed dependency re-resolved under a different context isn't flagged.

    Regression test: myapp was installed under a plain shell, where a
    firewall_linux/firewall_macos/default dependency dict resolved to an empty
    "default" list (recorded in info.json). Re-running the check from a builder
    shell (or behind a firewall) re-resolves the *same* dict to the
    firewall branch and invents a "dep" dependency myapp never linked against.
    Since myapp's recorded dependency list ([]) is authoritative, "dep" being
    revised on disk must not flag myapp.
    """
    from koopa.check import _iter_installed_app_issues

    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()
    app_dir = tmp_path / "app"
    app_dir.mkdir()

    myapp_dir = _link_app(opt_dir, app_dir, "myapp", "1.0")
    _write_json(
        myapp_dir / ".install" / "info.json",
        {"dependencies": [], "dep_versions": {}, "dep_revisions": {}},
    )

    dep_dir = _link_app(opt_dir, app_dir, "dep", "1.0")
    (dep_dir / ".install").mkdir()
    (dep_dir / ".install" / "revision").write_text("2")

    json_data = {
        "myapp": {
            "version": "1.0",
            "dependencies": {"default": [], "firewall_linux": ["dep"], "firewall_macos": ["dep"]},
        },
        "dep": {"version": "1.0", "revision": 2},
    }

    with (
        patch("koopa.check.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.check.import_app_json", return_value=json_data),
        patch("koopa.check.installed_apps", return_value=["myapp"]),
        patch("koopa.system.os_id", return_value="macos-arm64"),
        patch("koopa.system.has_firewall", return_value=True),
    ):
        issues = _iter_installed_app_issues()

    actionable = [(n, r) for n, r, actionable in issues if n == "myapp" and actionable]
    assert actionable == []


def test_dep_sha_version_normalized_before_compare(tmp_path: Path) -> None:
    """A recorded 40-char SHA and an installed 7-char dir are treated as equal."""
    sha = "a" * 40
    issues = _dep_issue(
        tmp_path,
        dep_version=sha[:7],
        dep_revision=None,
        info={"dep_versions": {"dep": sha}, "dep_revisions": {}},
    )
    assert issues == []


def test_system_check_reports_transitive_update_plan(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Direct issues and all planned reverse dependencies appear exactly once."""
    from koopa.check import check_installed_apps
    from koopa.install import _stale_update_plan

    registry = {"python": {}, "library": {}, "tool": {}, "unsupported": {}}
    dependencies = {
        "python": [],
        "library": ["python"],
        "tool": ["library"],
        "unsupported": ["python"],
    }
    direct = [("python", "dependency openssl version changed: 1 -> 2", True)]
    with (
        patch("koopa.check._iter_installed_app_issues", return_value=direct),
        patch("koopa.check.broken_app_installs", return_value=[]),
        patch("koopa.install._apps_with_missing_runtime_deps", return_value=[]),
        patch("koopa.install._load_pending_plan", return_value=[]),
        patch("koopa.install._is_supported_app", side_effect=lambda n: n != "unsupported"),
        patch("koopa.app.shared_apps", return_value=[]),
        patch("koopa.app.import_app_json", return_value=registry),
        patch("koopa.app.installed_apps", return_value=list(registry)),
        patch("koopa.app.recorded_app_deps", side_effect=lambda n: dependencies[n]),
        patch("koopa.venv_rebuild.can_preserve_python_venv", return_value=False),
        patch("koopa.install._compute_install_plan", side_effect=lambda apps: (apps, {})),
    ):
        plan, _, _ = _stale_update_plan()
        assert check_installed_apps() is False

    assert dict(plan) == {
        "python": "dependency openssl version changed: 1 -> 2",
        "library": "dependency python rebuilt",
        "tool": "dependency library rebuilt",
    }
    assert capsys.readouterr().out.splitlines() == [
        "python: dependency openssl version changed: 1 -> 2",
        "library: dependency python rebuilt",
        "tool: dependency library rebuilt",
    ]


def test_system_check_reports_pending_update_without_direct_issues(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A resumed update plan remains visible even when direct checks pass."""
    from koopa.check import check_installed_apps

    with (
        patch("koopa.check._iter_installed_app_issues", return_value=[]),
        patch("koopa.check.broken_app_installs", return_value=[]),
        patch(
            "koopa.install._stale_update_plan",
            return_value=([("tool", "resumed: dependency library rebuilt")], {}, {"tool"}),
        ),
    ):
        assert check_installed_apps() is False
    assert capsys.readouterr().out == "tool: resumed: dependency library rebuilt\n"


def test_check_dracula_pro_layout_outdated_fails() -> None:
    """Warns and fails when an installed Dracula Pro bundle predates the supported layout."""
    from koopa.check import check_dracula_pro_layout

    with (
        patch("koopa.dracula_pro.is_outdated_layout", return_value=True),
        patch("koopa.dracula_pro.installed_version", return_value="2.2.2"),
    ):
        assert check_dracula_pro_layout() is False


def test_check_dracula_pro_layout_current_passes() -> None:
    """Passes when no outdated Dracula Pro bundle is installed."""
    from koopa.check import check_dracula_pro_layout

    with patch("koopa.dracula_pro.is_outdated_layout", return_value=False):
        assert check_dracula_pro_layout() is True

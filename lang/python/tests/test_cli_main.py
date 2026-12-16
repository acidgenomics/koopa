"""CLI entry point unit tests."""

from __future__ import annotations

import argparse
from pathlib import Path
from unittest.mock import patch

import pytest
from koopa import cli_main


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_develop_help_lists_registered_commands(
    flag: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Develop help lists the actual commands and their descriptions."""
    from koopa.cli_develop import _DEVELOP_HANDLERS

    with pytest.raises(SystemExit) as exc_info:
        cli_main._build_parser().parse_args(["develop", flag])
    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    assert "Regenerate shell tab-completion scripts." in output
    assert all(f"  {name} " in output for name in _DEVELOP_HANDLERS)


def test_install_help_describes_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    """Install help explains the default and installer passthrough."""
    with pytest.raises(SystemExit) as exc_info:
        cli_main._build_parser().parse_args(["install", "--help"])
    assert exc_info.value.code == 0
    output = capsys.readouterr().out
    assert "without app names, install the defaults" in output
    assert "without its leading --" in output


def test_reinstall_rebuilds_stale_revdeps_in_dependency_order(tmp_path: Path) -> None:
    """Every stale level is rebuilt, each app after the apps it links against.

    The closure lists libxslt first, but libxslt links against libxml2, so the
    plan must rebuild libxml2 before it.
    """
    from types import SimpleNamespace

    opt_dir = tmp_path / "opt"
    opt_dir.mkdir()
    for name in ("zlib", "libxml2", "libxslt"):
        (tmp_path / name).mkdir()
        (opt_dir / name).symlink_to(tmp_path / name)
    json_data = {
        "zlib": {},
        "libxml2": {"dependencies": ["zlib"]},
        "libxslt": {"dependencies": ["libxml2"]},
    }
    built: list[tuple[str, bool, str]] = []

    def fake_config(name: str, *, reinstall: bool = False, verbose: bool = False) -> object:
        del verbose
        return SimpleNamespace(name=name, reinstall=reinstall, reinstall_reason="")

    def fake_install(config: SimpleNamespace) -> None:
        built.append((config.name, config.reinstall, config.reinstall_reason))

    closure = {"libxslt": ["libxml2"], "libxml2": ["zlib"]}
    with (
        patch("koopa.app.stale_revdep_closure", return_value=closure),
        patch("koopa.install.import_app_json", return_value=json_data),
        patch("koopa.install.opt_prefix", return_value=str(opt_dir)),
        patch("koopa.install._dep_has_broken_rpath", return_value=False),
        patch("koopa.install.install_app", side_effect=fake_install),
        patch("koopa.install._remove_from_pending_plan"),
        patch.object(cli_main, "_build_install_config", side_effect=fake_config),
    ):
        cli_main._reinstall_stale_revdeps(["zlib"])

    assert built == [
        ("libxml2", True, "dependency zlib rebuilt"),
        ("libxslt", True, "dependency libxml2 rebuilt"),
    ]


def test_handle_update_skips_system_updates_by_default(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Default update should not trigger system upgrades."""
    from koopa.alert import alert

    monkeypatch.setattr(cli_main, "_require_supported_platform", lambda: None)
    monkeypatch.setattr(cli_main, "_require_git_managed_install", lambda: None)
    monkeypatch.setattr(cli_main, "_require_slurm_allocation", lambda: None)
    monkeypatch.setattr(cli_main, "_koopa_prefix", lambda: "/tmp/koopa")
    monkeypatch.setattr("koopa.alert._supports_color", lambda: False)

    with (
        patch("koopa.agent_plugins.update_agent_plugins"),
        patch("koopa.install._acquire_install_lock", return_value=True),
        patch("koopa.install._cleanup_legacy_config"),
        patch("koopa.install._release_install_lock"),
        patch("koopa.install._update_venv"),
        patch("koopa.install.install_missing_default_apps"),
        patch("koopa.install.remove_alias_app_dirs"),
        patch("koopa.install.remove_unsupported_apps"),
        patch("koopa.install.repair_app_symlinks"),
        patch(
            "koopa.install.update_bootstrap",
            side_effect=lambda *, verbose: alert("Updating bootstrap."),
        ),
        patch(
            "koopa.install.update_koopa",
            side_effect=lambda *, verbose: alert("Pulling koopa."),
        ),
        patch("koopa.install.update_stale_apps"),
        patch("koopa.app.prune_apps"),
        patch("koopa.install.update_system_apps") as update_system_apps,
    ):
        cli_main._handle_update(argparse.Namespace(mode=None, apps=[], verbose=False, system=False))

    update_system_apps.assert_not_called()
    output = capsys.readouterr().err
    assert "=> Pulling koopa." in output
    assert "=> Updating bootstrap." in output
    assert "🐢" not in output


@pytest.mark.parametrize("bootstrap_rebuilt", [False, True, None])
def test_update_koopa_updates_bootstrap_before_venv(
    monkeypatch: pytest.MonkeyPatch, bootstrap_rebuilt: bool | None
) -> None:
    """A source-only update switches bootstrap before rebuilding the venv."""
    for name in (
        "_require_supported_platform",
        "_require_git_managed_install",
        "_require_slurm_allocation",
        "_revert_direnv_env",
    ):
        monkeypatch.setattr(cli_main, name, lambda **_kwargs: None)
    monkeypatch.setattr(cli_main, "_koopa_prefix", lambda: "/test/koopa")
    with (
        patch("koopa.install._acquire_install_lock", return_value=True),
        patch("koopa.install._release_install_lock") as release,
        patch("koopa.install.update_koopa", return_value=False),
        patch(
            "koopa.install.update_bootstrap",
            return_value=bootstrap_rebuilt,
            side_effect=RuntimeError("bootstrap failed") if bootstrap_rebuilt is None else None,
        ) as bootstrap,
        patch("koopa.install._update_venv") as venv,
        patch("koopa.agent_plugins.update_agent_plugins"),
        patch.object(cli_main, "_exec_restart_with_bootstrap", side_effect=SystemExit) as restart,
    ):
        args = argparse.Namespace(mode="koopa", apps=[], verbose=False)
        if bootstrap_rebuilt is None:
            with pytest.raises(RuntimeError, match="bootstrap failed"):
                cli_main._handle_update(args)
            release.assert_called_once()
            restart.assert_not_called()
            venv.assert_not_called()
        elif bootstrap_rebuilt:
            with pytest.raises(SystemExit):
                cli_main._handle_update(args)
            release.assert_called_once()
            restart.assert_called_once()
            venv.assert_not_called()
        else:
            cli_main._handle_update(args)
            restart.assert_not_called()
            venv.assert_called_once_with("/test/koopa")
        bootstrap.assert_called_once_with(verbose=False)


def test_handle_update_reports_failed_app_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed app is reported in the final summary and never retried."""
    from koopa import install
    from koopa.install import InstallPlanError

    assert not hasattr(install, "retry_failed_apps")
    monkeypatch.setattr(cli_main, "_require_supported_platform", lambda: None)
    monkeypatch.setattr(cli_main, "_require_git_managed_install", lambda: None)
    monkeypatch.setattr(cli_main, "_require_slurm_allocation", lambda: None)
    monkeypatch.setattr(cli_main, "_koopa_prefix", lambda: "/tmp/koopa")
    failure = InstallPlanError("1 app failed: databricks-cli.", ["databricks-cli"])

    with (
        patch("koopa.agent_plugins.update_agent_plugins"),
        patch("koopa.install._acquire_install_lock", return_value=True),
        patch("koopa.install._cleanup_legacy_config"),
        patch("koopa.install._release_install_lock"),
        patch("koopa.install._update_venv"),
        patch("koopa.install.install_missing_default_apps"),
        patch("koopa.install.remove_alias_app_dirs"),
        patch("koopa.install.remove_unsupported_apps"),
        patch("koopa.install.repair_app_symlinks"),
        patch("koopa.install.update_bootstrap", return_value=False),
        patch("koopa.install.update_koopa", return_value=False),
        patch("koopa.install.update_stale_apps", side_effect=failure),
        patch("koopa.install._run_install_plan") as run_install_plan,
        patch("koopa.app.prune_apps") as prune_apps,
        patch("koopa.alert.stop", side_effect=SystemExit(1)) as stop,
        pytest.raises(SystemExit),
    ):
        cli_main._handle_update(argparse.Namespace(mode=None, apps=[], verbose=False, system=False))

    run_install_plan.assert_not_called()
    prune_apps.assert_not_called()
    stop.assert_called_once_with("koopa update failed: 1 app failed: databricks-cli.")


def test_update_parser_accepts_system_mode() -> None:
    """The CLI should support an explicit system-update mode."""
    parser = cli_main._build_parser()
    args = parser.parse_args(["update", "system"])

    assert args.command == "update"
    assert args.mode == "system"


def test_sync_parser_accepts_default_apps_and_dry_run() -> None:
    """Sync accepts the default-apps target and its preview flag."""
    parser = cli_main._build_parser()
    args = parser.parse_args(["sync", "default-apps", "--dry-run"])

    assert args.command == "sync"
    assert args.target == "default-apps"
    assert args.dry_run is True


def test_sync_parser_allows_bare_sync() -> None:
    """Bare sync repairs the current local installation."""
    parser = cli_main._build_parser()
    args = parser.parse_args(["sync"])

    assert args.target is None


def test_handle_sync_dry_run_checks_without_repairing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bare dry run reports system-check findings without mutating state."""
    for name in (
        "_require_supported_platform",
        "_require_git_managed_install",
        "_require_slurm_allocation",
        "_revert_direnv_env",
    ):
        monkeypatch.setattr(cli_main, name, lambda **_kwargs: None)
    with (
        patch("koopa.check.check_system") as check_system,
        patch.object(cli_main, "_sync_local_installation") as sync_local,
    ):
        cli_main._handle_sync(
            argparse.Namespace(target=None, dry_run=True, yes=False, verbose=False)
        )

    check_system.assert_called_once()
    sync_local.assert_not_called()


def test_sync_local_installation_repairs_without_updating_koopa(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bare sync repairs local state and never pulls koopa or checks remote versions."""
    monkeypatch.setattr(cli_main, "_koopa_prefix", lambda: "/tmp/koopa")
    with (
        patch("koopa.install._acquire_install_lock", return_value=True),
        patch("koopa.install._release_install_lock") as release_lock,
        patch("koopa.install._cleanup_legacy_config") as cleanup,
        patch("koopa.install.update_bootstrap", return_value=False) as update_bootstrap,
        patch("koopa.install._update_venv") as update_venv,
        patch("koopa.install.remove_alias_app_dirs") as remove_aliases,
        patch("koopa.install.remove_unsupported_apps") as remove_unsupported,
        patch("koopa.check.prune_broken_symlinks") as prune_broken,
        patch("koopa.install.repair_app_symlinks") as repair_links,
        patch("koopa.install.update_stale_apps") as update_stale,
        patch("koopa.app.prune_apps") as prune_apps,
        patch("koopa.alert.alert_success"),
    ):
        cli_main._sync_local_installation(verbose=True)

    cleanup.assert_called_once()
    update_bootstrap.assert_called_once_with(verbose=True)
    update_venv.assert_called_once_with("/tmp/koopa")
    remove_aliases.assert_called_once()
    remove_unsupported.assert_called_once_with(verbose=True)
    prune_broken.assert_called_once()
    repair_links.assert_called_once()
    update_stale.assert_called_once_with(verbose=True)
    prune_apps.assert_called_once_with(verbose=True)
    release_lock.assert_called_once()


def test_uninstall_parser_rejects_removed_non_default_flag() -> None:
    """The legacy non-default uninstall interface is no longer available."""
    parser = cli_main._build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(["uninstall", "--non-default"])


def test_require_git_managed_install_permits_pinned_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pinned-release (tarball, no '.git') koopa tree still permits app management.

    Regression test: the gate used to require a git repo on a non-detached
    branch, which also rejected a tarball-extracted pinned release -- exactly
    what 'koopa.acidgenomics.com/install --version=X' produces.
    """
    (tmp_path / "lang" / "python" / "src").mkdir(parents=True)
    monkeypatch.setattr("koopa.prefix.koopa_prefix", lambda: str(tmp_path))

    cli_main._require_git_managed_install()  # must not raise or exit


def test_require_git_managed_install_refuses_packaged_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A site-packages/conda install (no 'lang/python/src' tree) is refused."""
    monkeypatch.setattr("koopa.prefix.koopa_prefix", lambda: str(tmp_path))

    with pytest.raises(SystemExit):
        cli_main._require_git_managed_install()


def test_require_slurm_allocation_refuses_bare_login_shell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Slurm submit host with no active job allocation is refused."""
    monkeypatch.delenv("KOOPA_ALLOW_SLURM_SUBMIT_HOST", raising=False)
    monkeypatch.setattr("koopa.system.is_slurm_submit_host", lambda: True)
    monkeypatch.setattr("koopa.system.in_slurm_allocation", lambda: False)

    with pytest.raises(SystemExit):
        cli_main._require_slurm_allocation()


def test_require_slurm_allocation_permits_inside_allocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A shell started via 'salloc'/'srun'/'sbatch' is never blocked."""
    monkeypatch.delenv("KOOPA_ALLOW_SLURM_SUBMIT_HOST", raising=False)
    monkeypatch.setattr("koopa.system.is_slurm_submit_host", lambda: True)
    monkeypatch.setattr("koopa.system.in_slurm_allocation", lambda: True)

    cli_main._require_slurm_allocation()  # must not raise or exit


def test_require_slurm_allocation_permits_non_slurm_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A workstation with no Slurm tooling is never blocked."""
    monkeypatch.delenv("KOOPA_ALLOW_SLURM_SUBMIT_HOST", raising=False)
    monkeypatch.setattr("koopa.system.is_slurm_submit_host", lambda: False)
    monkeypatch.setattr("koopa.system.in_slurm_allocation", lambda: False)

    cli_main._require_slurm_allocation()  # must not raise or exit


def test_require_slurm_allocation_env_override_short_circuits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """'KOOPA_ALLOW_SLURM_SUBMIT_HOST=1' bypasses the check without probing Slurm."""
    monkeypatch.setenv("KOOPA_ALLOW_SLURM_SUBMIT_HOST", "1")

    def _unexpected_call() -> bool:
        raise AssertionError("is_slurm_submit_host should not be called under the override")

    monkeypatch.setattr("koopa.system.is_slurm_submit_host", _unexpected_call)

    cli_main._require_slurm_allocation()  # must not raise or exit


def test_revert_direnv_env_reports_count_when_verbose(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """A verbose note names the project dir and reports how many vars were reverted."""
    monkeypatch.setenv("DIRENV_DIR", "-/Users/someuser/some-project")
    with patch("koopa.system.revert_direnv_env", return_value=["FOO", "BAR"]):
        cli_main._revert_direnv_env(verbose=True)

    err = capsys.readouterr().err
    assert "/Users/someuser/some-project" in err
    assert "2" in err


def test_revert_direnv_env_reports_project_dir_when_it_is_itself_reverted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """The note still names the project dir when 'DIRENV_DIR' is one of the reverted vars.

    'DIRENV_DIR' is itself absent from direnv's pre-'.envrc' state, so the real
    'revert_direnv_env' removes it from 'os.environ' along with every other var
    direnv set. A mock that doesn't reproduce that removal (see
    'test_revert_direnv_env_reports_count_when_verbose') can't catch a read
    that happens after the removal instead of before it.
    """
    monkeypatch.setenv("DIRENV_DIR", "-/Users/someuser/some-project")

    def _fake_revert() -> list[str]:
        monkeypatch.delenv("DIRENV_DIR", raising=False)
        return ["DIRENV_DIR", "FOO"]

    with patch("koopa.system.revert_direnv_env", side_effect=_fake_revert):
        cli_main._revert_direnv_env(verbose=True)

    err = capsys.readouterr().err
    assert "/Users/someuser/some-project" in err
    assert "2" in err


def test_revert_direnv_env_silent_by_default(capsys: pytest.CaptureFixture) -> None:
    """No message prints without '--verbose', even when vars were reverted."""
    with patch("koopa.system.revert_direnv_env", return_value=["FOO"]):
        cli_main._revert_direnv_env(verbose=False)

    assert capsys.readouterr().err == ""


def test_revert_direnv_env_silent_when_nothing_reverted(
    capsys: pytest.CaptureFixture,
) -> None:
    """No message prints under '--verbose' when direnv wasn't active."""
    with patch("koopa.system.revert_direnv_env", return_value=[]):
        cli_main._revert_direnv_env(verbose=True)

    assert capsys.readouterr().err == ""

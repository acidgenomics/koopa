"""Primary CLI entry point for koopa.

Dispatches all ``koopa`` subcommands to the Python orchestrator.
Reads app metadata from ``app.json`` to resolve installer, platform, and
passthrough arguments -- eliminating the need for per-app Bash wrappers.
"""

import argparse
import json
import os
import platform
import sys
from typing import TYPE_CHECKING, Any

from koopa.agent_mode import is_agent_session, is_gated, refusal_message

if TYPE_CHECKING:
    from koopa.install import InstallConfig


def _koopa_prefix() -> str:
    """Return koopa installation prefix.

    Returns
    -------
    str
        Absolute path to the koopa installation prefix, or an empty
        string if ``KOOPA_PREFIX`` is not set.
    """
    return os.environ.get("KOOPA_PREFIX", "")


def _import_app_json() -> dict[str, Any]:
    """Import app.json data.

    Returns
    -------
    dict[str, Any]
        Parsed app.json contents, keyed by application name.
    """
    json_path = os.path.join(_koopa_prefix(), "etc", "koopa", "app.json")
    with open(json_path) as f:
        return json.load(f)


def _os_id() -> str:
    """Return platform-architecture ID (e.g. 'macos-arm64').

    Mirrors koopa.system.arch2() mapping but avoids importing koopa.*
    at module level since cli_main.py must work before the venv is ready.

    Returns
    -------
    str
        Platform-architecture identifier, such as ``"macos-arm64"`` or
        ``"linux-amd64"``.
    """
    machine = platform.machine()
    arch_map = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
    arch = arch_map.get(machine, machine)
    if sys.platform == "darwin":
        return f"macos-{arch}"
    return f"linux-{arch}"


def _require_supported_platform() -> None:
    """Abort if running on an unsupported platform."""
    from koopa.system import check_platform

    try:
        check_platform()
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


def _require_git_managed_install() -> None:
    """Abort if koopa was not installed via the native installer.

    App install/uninstall/update write into koopa's own prefix and
    self-update it via 'git pull' (see 'koopa.install.update_koopa'), which
    conflicts with a package manager's (e.g. conda) relocatable, externally-
    managed prefix. A pinned release installed by the native installer (a
    tarball extraction, no '.git') still owns a full koopa tree and must be
    allowed to manage apps; only a site-packages/conda install -- detected
    the same way 'koopa.prefix.koopa_prefix()' detects the packaged-data
    fallback -- is refused.
    """
    from koopa.prefix import koopa_prefix

    prefix = koopa_prefix()
    if os.path.isdir(os.path.join(prefix, "lang", "python", "src")):
        return
    print(
        "Error: app management is unavailable in this koopa install.\n"
        "Use the native installer instead:"
        " https://koopa.acidgenomics.com/install",
        file=sys.stderr,
    )
    sys.exit(1)


def _require_slurm_allocation() -> None:
    """Abort if this is a Slurm submit host and no job allocation is active.

    A login/head node also runs the scheduler and is shared by every user of
    the cluster; building apps there competes with both. Inside 'salloc',
    'srun --pty', or an 'sbatch' script this is a no-op -- only a bare login
    shell on a submit host is refused. Set 'KOOPA_ALLOW_SLURM_SUBMIT_HOST=1'
    to override.
    """
    if os.environ.get("KOOPA_ALLOW_SLURM_SUBMIT_HOST") == "1":
        return
    from koopa.system import in_slurm_allocation, is_slurm_submit_host

    if in_slurm_allocation() or not is_slurm_submit_host():
        return
    print(
        "Error: refusing to run on a Slurm submit host outside a job allocation.\n"
        "Request an allocation first, then re-run, for example:\n"
        "  srun --pty bash\n"
        "Set KOOPA_ALLOW_SLURM_SUBMIT_HOST=1 to override.",
        file=sys.stderr,
    )
    sys.exit(1)


def _revert_direnv_env(*, verbose: bool = False) -> None:
    """Undo an active direnv project's '.envrc' mutations to this process's env.

    A project-scoped credential or proxy setting loaded by direnv would
    otherwise reach every subprocess koopa spawns that doesn't route through
    'koopa.system.safe_build_env' -- most of them. Reverting in-process (see
    'koopa.system.revert_direnv_env') removes the exposure outright instead of
    warning about it. Silent by default; reports a count under '--verbose'.

    Parameters
    ----------
    verbose : bool, optional
        Print a note reporting how many environment variables were reverted.
    """
    from koopa.system import revert_direnv_env

    # Read 'DIRENV_DIR' before reverting: it's itself one of the vars direnv
    # sets on entering a project, so it's absent from the pre-'.envrc' state
    # and 'revert_direnv_env' removes it -- reading it afterward always gets ''.
    project_dir = os.environ.get("DIRENV_DIR", "").removeprefix("-")
    reverted = revert_direnv_env()
    if reverted and verbose:
        from koopa.alert import alert_note
        from koopa.text import plural

        n = len(reverted)
        alert_note(
            f"Reverted {n} direnv-loaded environment {plural(n, 'variable')} from '{project_dir}'.",
        )


def _exec_restart_with_bootstrap() -> None:
    """Replace the current process with a fresh koopa invocation.

    Called after bootstrap is rebuilt so the rest of the update pipeline
    runs under the new Python interpreter rather than the stale one.
    """
    from koopa.prefix import bootstrap_prefix

    bp = bootstrap_prefix()
    new_python = os.path.join(bp, "bin", "python3")
    if not os.path.isfile(new_python):
        return  # nothing to restart with; let the caller continue best-effort
    koopa_prefix = _koopa_prefix()
    main_module = os.path.join(koopa_prefix, "lang", "python", "src", "koopa", "cli_main.py")
    # Ensure the koopa source tree is on PYTHONPATH so the restarted
    # process can import koopa (the .venv is stale after bootstrap rebuild).
    src = os.path.join(koopa_prefix, "lang", "python", "src")
    existing = os.environ.get("PYTHONPATH", "")
    if src not in existing.split(os.pathsep):
        os.environ["PYTHONPATH"] = f"{src}{os.pathsep}{existing}".rstrip(os.pathsep)
    # Ensure bootstrap lib dir is on LD_LIBRARY_PATH so the new Python can
    # find its openssl/zlib on Linux (macOS uses rpath baked at build time).
    bp_lib = os.path.join(bp, "lib")
    ld_path = os.environ.get("LD_LIBRARY_PATH", "")
    if bp_lib not in ld_path.split(":"):
        os.environ["LD_LIBRARY_PATH"] = f"{bp_lib}:{ld_path}".rstrip(":")
    os.execv(new_python, [new_python, main_module, *sys.argv[1:]])


def _exec_restart_after_pull() -> None:
    """Replace the current process after Python source changed via git pull.

    Ensures installer modules updated in the pull run with fresh code.
    Sets _KOOPA_UPDATE_PULLED so the restarted process skips the git pull.
    """
    os.environ["_KOOPA_UPDATE_PULLED"] = "1"
    koopa_prefix = _koopa_prefix()
    src = os.path.join(koopa_prefix, "lang", "python", "src")
    existing = os.environ.get("PYTHONPATH", "")
    if src not in existing.split(os.pathsep):
        os.environ["PYTHONPATH"] = f"{src}{os.pathsep}{existing}".rstrip(os.pathsep)
    os.execv(sys.executable, [sys.executable, "-m", "koopa.cli_main", *sys.argv[1:]])


def _check_platform_support(name: str, app_meta: dict[str, Any]) -> None:
    """Abort if the app is not supported on the current platform.

    Parameters
    ----------
    name : str
        Application name.
    app_meta : dict[str, Any]
        The app's metadata entry from app.json.
    """
    supported = app_meta.get("supported", {})
    os_key = _os_id()
    if os_key in supported and not supported[os_key]:
        msg = f"'{name}' is not supported on {os_key}."
        note = app_meta.get("unsupported_note", "")
        if note:
            msg += f"\n{note}"
        raise RuntimeError(msg)


def _build_passthrough_args(app_meta: dict[str, Any]) -> list[str]:
    """Build passthrough -D args from app.json installer_args.

    Parameters
    ----------
    app_meta : dict[str, Any]
        The app's metadata entry from app.json.

    Returns
    -------
    list[str]
        ``--flag=value`` strings derived from the app's ``installer_args``
        mapping, suitable for passing through to the installer.
    """
    import json as json_mod

    installer_args = app_meta.get("installer_args", {})
    if not installer_args:
        return []
    result: list[str] = []
    for key, value in installer_args.items():
        flag = key.replace("_", "-")
        if isinstance(value, dict):
            result.append(f"--{flag}={json_mod.dumps(value)}")
        elif isinstance(value, list):
            for item in value:
                result.append(f"--{flag}={item}")
        else:
            result.append(f"--{flag}={value}")
    return result


def _build_install_config(
    name: str,
    *,
    mode: str = "shared",
    reinstall: bool = False,
    verbose: bool = False,
    deps: bool = True,
    extra_passthrough: list[str] | None = None,
) -> InstallConfig:
    """Build an InstallConfig from app.json metadata.

    Parameters
    ----------
    name : str
        Application name.
    mode : str, optional
        Installation mode (e.g. ``"shared"`` or ``"system"``).
    reinstall : bool, optional
        True if this is a reinstall of an already-installed app.
    verbose : bool, optional
        Enable verbose installer output.
    deps : bool, optional
        True to also install the app's dependencies.
    extra_passthrough : list[str] | None, optional
        Extra ``--flag=value`` arguments to append to those derived from
        app.json's ``installer_args``.

    Returns
    -------
    InstallConfig
        Configuration object ready to pass to ``koopa.install.install_app``.
    """
    from koopa.install import InstallConfig, _can_install_binary, _can_push_binary

    app_data = _import_app_json()
    app_meta = app_data.get(name, {})
    _check_platform_support(name, app_meta)
    installer = app_meta.get("installer", "")
    installer_platform = app_meta.get("installer_platform", "common")
    is_private = app_meta.get("private", False)
    passthrough = _build_passthrough_args(app_meta)
    if extra_passthrough:
        passthrough.extend(extra_passthrough)
    note = app_meta.get("install_note", "")
    if note and not reinstall:
        print(f"Note: {note}", file=sys.stderr)
    successor = app_meta.get("successor", "")
    if successor and not reinstall:
        print(
            f"Note: '{name}' has a recommended successor: '{successor}'.\n"
            f"      Consider installing '{successor}' instead.",
            file=sys.stderr,
        )
    return InstallConfig(
        name=name,
        mode=mode,
        installer=installer,
        platform=installer_platform,
        deps=deps,
        private=is_private,
        reinstall=reinstall,
        verbose=verbose,
        binary=_can_install_binary(),
        push=_can_push_binary(),
        passthrough_args=passthrough,
    )


# -- Argument parser ----------------------------------------------------------


def _add_common_flags(parser: argparse.ArgumentParser) -> None:
    """Add flags shared across subcommands.

    Parameters
    ----------
    parser : argparse.ArgumentParser
        Subcommand parser to add the shared flags to.
    """
    parser.add_argument(
        "--verbose", action="store_true", default=False, help="Show verbose output."
    )


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for koopa CLI.

    Returns
    -------
    argparse.ArgumentParser
        Parser configured with all koopa subcommands and their flags.
    """
    parser = argparse.ArgumentParser(
        prog="koopa",
        description="Shell bootloader for data science.",
    )
    subparsers = parser.add_subparsers(dest="command")

    # -- install --------------------------------------------------------------
    install_p = subparsers.add_parser(
        "install",
        description=(
            "Install applications; without app names, install the defaults. "
            "Use 'koopa install user bootstrap' to install bootstrap Python."
        ),
    )
    install_p.add_argument("apps", nargs="*", metavar="app", help="Application names to install.")
    install_p.add_argument(
        "--all", action="store_true", default=False, help="Install all supported applications."
    )
    install_p.add_argument(
        "--no-dependencies", action="store_true", default=False, help="Skip dependencies."
    )
    install_p.add_argument(
        "--reinstall", action="store_true", default=False, help="Reinstall already installed apps."
    )
    install_p.add_argument(
        "-D",
        dest="passthrough",
        action="append",
        default=[],
        metavar="OPTION",
        help="Pass an option to the installer, without its leading --; may be repeated.",
    )
    _add_common_flags(install_p)

    # -- reinstall ------------------------------------------------------------
    reinstall_p = subparsers.add_parser(
        "reinstall", description="Use 'koopa reinstall user bootstrap' to rebuild bootstrap Python."
    )
    reinstall_p.add_argument("apps", nargs="*", metavar="app")
    reinstall_p.add_argument("--all", action="store_true", default=False)
    reinstall_p.add_argument("--all-revdeps", action="store_true", default=False)
    reinstall_p.add_argument("--no-revdeps", action="store_true", default=False)
    reinstall_p.add_argument("--only-revdeps", action="store_true", default=False)
    _add_common_flags(reinstall_p)

    # -- uninstall ------------------------------------------------------------
    uninstall_p = subparsers.add_parser(
        "uninstall",
        description="Use 'koopa uninstall user bootstrap' to remove unused bootstrap Python.",
    )
    uninstall_p.add_argument("apps", nargs="*")
    uninstall_p.add_argument("--no-revdeps", action="store_true", default=False)
    uninstall_p.add_argument("--yes", "-y", action="store_true", default=False)
    _add_common_flags(uninstall_p)

    # -- sync -----------------------------------------------------------------
    sync_p = subparsers.add_parser(
        "sync",
        description="Repair local installation state from the current registry.",
    )
    sync_p.add_argument("target", choices=["default-apps"], nargs="?")
    sync_p.add_argument("--dry-run", action="store_true", default=False)
    sync_p.add_argument("--yes", "-y", action="store_true", default=False)
    _add_common_flags(sync_p)

    # -- update ---------------------------------------------------------------
    update_p = subparsers.add_parser(
        "update",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Update koopa and installed applications.",
        epilog=(
            "usage:\n"
            "  koopa update                       Pull koopa, then update stale apps\n"
            "  koopa update koopa                 Pull the koopa repo only\n"
            "  koopa update system [<app>...]     Update system apps (requires admin)\n"
            "\n"
            "system apps:\n"
            "  homebrew       Homebrew (lighter alternative: 'koopa app brew upgrade')\n"
            "  python         macOS system Python (macOS only)\n"
            "  r              System R (macOS, Debian)\n"
            "  tex-packages   TeX Live packages via tlmgr"
        ),
    )
    update_p.add_argument(
        "mode",
        nargs="?",
        choices=["system", "koopa"],
        default=None,
    )
    update_p.add_argument("apps", nargs="*", metavar="app")
    _add_common_flags(update_p)

    # -- configure ------------------------------------------------------------
    configure_p = subparsers.add_parser(
        "configure",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Configure installed applications.",
        epilog=(
            "usage:\n"
            "  koopa configure system <app> [<app>...]   Configure as system admin\n"
            "  koopa configure user <app> [<app>...]     Configure for current user\n"
            "\n"
            "modes:\n"
            "  system    Requires admin/root. System-wide configuration.\n"
            "  user      Current user only. Must not be root."
        ),
    )
    configure_p.add_argument("apps", nargs="*", metavar="app")
    _add_common_flags(configure_p)

    # -- app ------------------------------------------------------------------
    app_p = subparsers.add_parser(
        "app",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Application-specific utilities.",
        epilog=(
            "usage: koopa app <name> <subcommand> [args...]\n"
            "\n"
            "available apps:\n"
            "  aws, bioconda, bowtie2, brew, conda, current, docker, file,\n"
            "  ftp, git, gpg, hisat2, jekyll, kallisto, md5sum, miso, photos,\n"
            "  r, rnaeditingindexer, rsem, salmon, sra, ssh, star, sys, wget"
        ),
    )
    app_p.add_argument("remainder", nargs=argparse.REMAINDER)

    # -- list -----------------------------------------------------------------
    list_p = subparsers.add_parser("list")
    list_p.add_argument("--all", action="store_true", default=False)

    # -- system ---------------------------------------------------------------
    system_p = subparsers.add_parser(
        "system",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="System information and koopa management.",
        epilog=(
            "subcommands:\n"
            "  check              Run system checks\n"
            "  hostname           Print system hostname\n"
            "  info               Show system information\n"
            "  list               List system info (app-versions, launch-agents, path-priority)\n"
            "  os-slug            Print OS identifier slug\n"
            "  prefix             Print installation prefix\n"
            "  prune-apps         Remove stale app versions\n"
            "  switch-to-develop  Switch to development branch\n"
            "  version            Print app version\n"
            "  which              Print real path of app"
        ),
    )
    system_p.add_argument("remainder", nargs=argparse.REMAINDER)

    # -- admin ----------------------------------------------------------------
    admin_p = subparsers.add_parser(
        "admin",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="System administration commands (require sudo).",
        epilog=(
            "subcommands:\n"
            "  clean-launch-services        Clean Launch Services database (macOS)\n"
            "  delete-cache                  Delete cache/log/tmp files (Linux)\n"
            "  disable-passwordless-sudo     Disable passwordless sudo\n"
            "  disable-touch-id-sudo         Disable Touch ID for sudo (macOS)\n"
            "  enable-passwordless-sudo      Enable passwordless sudo\n"
            "  enable-touch-id-sudo          Enable Touch ID for sudo (macOS)\n"
            "  fix-sudo-setrlimit-error      Fix sudo setrlimit error (Linux)\n"
            "  flush-dns                     Flush DNS cache (macOS)\n"
            "  force-eject                   Force eject a volume (macOS)\n"
            "  reload-autofs                 Reload autofs daemon (macOS)\n"
            "  zsh-compaudit-set-permissions Fix Zsh compaudit permissions"
        ),
    )
    admin_p.add_argument("remainder", nargs=argparse.REMAINDER)

    # -- develop --------------------------------------------------------------
    from koopa.cli_develop import _DEVELOP_HANDLERS
    from koopa.cli_docs import DEVELOP_DESCRIPTIONS

    commands = sorted(_DEVELOP_HANDLERS)
    width = max(map(len, commands))
    develop_p = subparsers.add_parser(
        "develop",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Developer and maintenance utilities.",
        epilog="subcommands:\n"
        + "\n".join(
            f"  {name:<{width}}  {DEVELOP_DESCRIPTIONS.get(name, '')}" for name in commands
        ),
    )
    develop_p.add_argument(
        "remainder", nargs=argparse.REMAINDER, metavar="command", help="Command and its arguments."
    )

    # -- run ------------------------------------------------------------------
    run_p = subparsers.add_parser("run")
    run_p.add_argument("remainder", nargs=argparse.REMAINDER)

    # -- simple commands ------------------------------------------------------
    header_p = subparsers.add_parser("header")
    header_p.add_argument("remainder", nargs=argparse.REMAINDER)

    return parser


def _resolve_apps_and_mode(
    args: argparse.Namespace,
) -> tuple[list[str], str]:
    """Resolve apps and mode from positional args.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments containing an ``apps`` list.

    Returns
    -------
    tuple[list[str], str]
        Remaining app names and the install mode (``"shared"`` or
        ``"system"``), with a leading ``"system"`` token stripped from
        ``apps`` if present.
    """
    apps = list(args.apps) if args.apps else []
    mode = "shared"
    if apps and apps[0] in ("system",):
        mode = apps[0]
        apps = apps[1:]
    return apps, mode


# -- Subcommand handlers ------------------------------------------------------


def _is_user_bootstrap(args: argparse.Namespace) -> bool:
    """Require an explicit, standalone user scope for bootstrap.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed installation or removal command.

    Returns
    -------
    bool
        Whether the command targets the user's bootstrap.
    """
    apps = args.apps or []
    if "bootstrap" not in apps and "user" not in apps:
        return False
    if (
        apps != ["user", "bootstrap"]
        or getattr(args, "all", False)
        or getattr(args, "all_revdeps", False)
        or getattr(args, "only_revdeps", False)
        or getattr(args, "passthrough", None)
    ):
        print(f"Error: use 'koopa {args.command} user bootstrap' alone.", file=sys.stderr)
        sys.exit(1)
    return True


def _handle_install(args: argparse.Namespace) -> None:
    """Handle ``koopa install`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``install`` subcommand.
    """
    _require_supported_platform()
    _require_git_managed_install()
    _require_slurm_allocation()
    _revert_direnv_env(verbose=args.verbose)

    if _is_user_bootstrap(args):
        _install_bootstrap(verbose=args.verbose, force=args.reinstall)
        return
    apps, mode = _resolve_apps_and_mode(args)
    if args.all:
        if apps:
            print("Error: --all cannot be combined with app names.", file=sys.stderr)
            sys.exit(1)
        if args.reinstall:
            print(
                "Error: --all cannot be combined with --reinstall."
                " Use 'koopa reinstall --all' instead.",
                file=sys.stderr,
            )
            sys.exit(1)
        from koopa.install import install_all_apps

        install_all_apps()
        return
    if not apps:
        from koopa.install import install_default_apps

        install_default_apps()
        return
    from koopa.install import (
        _acquire_install_lock,
        _release_install_lock,
        _remove_from_pending_plan,
        install_app,
        install_koopa,
    )

    if apps == ["koopa"]:
        install_koopa(verbose=args.verbose)
        return
    acquired = _acquire_install_lock()
    try:
        extra = [f"--{p}" for p in args.passthrough] if args.passthrough else []
        for app in apps:
            config = _build_install_config(
                app,
                mode=mode,
                deps=not args.no_dependencies,
                reinstall=args.reinstall,
                verbose=args.verbose,
                extra_passthrough=extra,
            )
            install_app(config)
            _remove_from_pending_plan(app)
    finally:
        if acquired:
            _release_install_lock()


def _handle_reinstall(args: argparse.Namespace) -> None:
    """Handle ``koopa reinstall`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``reinstall`` subcommand.
    """
    _require_supported_platform()
    _require_git_managed_install()
    _require_slurm_allocation()
    _revert_direnv_env(verbose=args.verbose)
    from koopa.install import (
        _acquire_install_lock,
        _release_install_lock,
        _remove_from_pending_plan,
        install_app,
    )

    if _is_user_bootstrap(args):
        _install_bootstrap(verbose=args.verbose, force=True)
        return
    apps = list(args.apps) if args.apps else []
    if args.all:
        if apps:
            print("Error: --all cannot be combined with app names.", file=sys.stderr)
            sys.exit(1)
        _reinstall_all(verbose=args.verbose)
        return
    if not apps:
        print("Error: no apps specified.", file=sys.stderr)
        sys.exit(1)
    acquired = _acquire_install_lock()
    try:
        if args.all_revdeps:
            _reinstall_with_revdeps(apps, mode="all", verbose=args.verbose)
            return
        if args.only_revdeps:
            _reinstall_with_revdeps(apps, mode="only", verbose=args.verbose)
            return
        for app in apps:
            config = _build_install_config(app, reinstall=True, verbose=args.verbose)
            install_app(config)
            _remove_from_pending_plan(app)
        if not args.no_revdeps:
            _reinstall_stale_revdeps(apps, verbose=args.verbose)
    finally:
        if acquired:
            _release_install_lock()


def _install_bootstrap(*, force: bool, verbose: bool = False) -> None:
    """Install bootstrap, restart once after a build, and refresh the runtime venv.

    Parameters
    ----------
    force : bool
        Rebuild even when the installed bootstrap is current.
    verbose : bool, optional
        Stream installer output instead of capturing it.
    """
    from koopa.alert import alert_success
    from koopa.install import (
        _acquire_install_lock,
        _release_install_lock,
        _update_venv,
        update_bootstrap,
    )
    from koopa.prefix import bootstrap_prefix

    resumed = os.environ.pop("_KOOPA_BOOTSTRAP_REINSTALLED", "") == "1"
    acquired = _acquire_install_lock()
    try:
        if not resumed:
            missing = not os.path.isfile(os.path.join(bootstrap_prefix(), "bin", "python3"))
            if not update_bootstrap(verbose=verbose, force=force or missing):
                alert_success("Bootstrap is already current.")
                return
            if acquired:
                _release_install_lock()
                acquired = False
            os.environ["_KOOPA_BOOTSTRAP_REINSTALLED"] = "1"
            try:
                _exec_restart_with_bootstrap()
            finally:
                os.environ.pop("_KOOPA_BOOTSTRAP_REINSTALLED", None)
            raise RuntimeError("Cannot restart with the rebuilt bootstrap interpreter.")
        _update_venv(_koopa_prefix())
    finally:
        if acquired:
            _release_install_lock()
    alert_success("Bootstrap installed successfully.")


def _reinstall_stale_revdeps(apps: list[str], *, verbose: bool = False) -> None:
    """Reinstall every installed app that a rebuild of *apps* makes stale.

    Follows reverse dependencies through every level, not only the first:
    after a zlib rebuild, libxml2 is rebuilt, and then libxslt, which links
    against both. Apps are rebuilt in dependency order, using the same plan
    as ``koopa update``.

    Parameters
    ----------
    apps : list[str]
        Application names that were just reinstalled.
    verbose : bool, optional
        Enable verbose installer output.
    """
    from koopa.app import stale_revdep_closure
    from koopa.install import (
        _compute_install_plan,
        _is_supported_app,
        _remove_from_pending_plan,
        install_app,
    )

    stale = stale_revdep_closure(apps, include=_is_supported_app)
    if not stale:
        return
    print(f"Stale reverse dependencies: {', '.join(stale)}", file=sys.stderr)
    reasons = [
        (rd, f"{'dependency' if len(t) == 1 else 'dependencies'} {', '.join(t)} rebuilt")
        for rd, t in stale.items()
    ]
    plan, _ = _compute_install_plan(reasons)
    for app, reason in plan:
        config = _build_install_config(app, reinstall=app in stale, verbose=verbose)
        if app in stale:
            config.reinstall_reason = reason
        install_app(config)
        _remove_from_pending_plan(app)


def _reinstall_all(*, verbose: bool = False) -> None:
    """Reinstall all installed apps and install any missing defaults.

    Parameters
    ----------
    verbose : bool, optional
        Enable verbose installer output.
    """
    from koopa.alert import alert, alert_success
    from koopa.app import installed_apps
    from koopa.install import (
        InstallConfig,
        _acquire_install_lock,
        _can_install_binary,
        _can_push_binary,
        _compute_install_plan,
        _is_supported_app,
        _load_pending_plan,
        _release_install_lock,
        _remove_from_pending_plan,
        _save_pending_plan,
        install_app,
        install_missing_default_apps,
    )
    from koopa.install import _build_passthrough_args as _build_passthrough_args_by_name

    cached_plan = _load_pending_plan(source="reinstall-all")
    if cached_plan:
        cached_apps = {a for a, _ in cached_plan}
        still_installed = {app for app in installed_apps() if _is_supported_app(app)}
        apps_with_reasons = [
            (app, f"resumed: {reason}") for app, reason in cached_plan if app in still_installed
        ]
        if apps_with_reasons:
            alert(f"Resuming previous reinstall ({len(cached_apps)} apps remaining).")
    else:
        installed = installed_apps()
        apps_with_reasons = [(app, "rebuild all") for app in installed if _is_supported_app(app)]
    if not apps_with_reasons:
        alert_success("No installed apps to rebuild.")
    else:
        plan, dep_map = _compute_install_plan(apps_with_reasons)
        apps = [a for a, _ in plan]
        n = len(apps)
        label = "app" if n == 1 else "apps"
        display = ", ".join(apps[:100]) + ", ..." if n > 100 else ", ".join(apps)
        alert(f"Reinstalling {n} {label}: {display}.")
        _save_pending_plan(plan, source="reinstall-all")
        acquired = _acquire_install_lock()
        failed: set[str] = set()
        try:
            for app, reason in plan:
                app_deps_in_plan = dep_map.get(app, set())
                if app_deps_in_plan & failed:
                    failed.add(app)
                    continue
                try:
                    config = InstallConfig(
                        name=app,
                        reinstall=True,
                        reinstall_reason=reason,
                        deps=False,
                        verbose=verbose,
                        binary=_can_install_binary(),
                        push=_can_push_binary(),
                        passthrough_args=_build_passthrough_args_by_name(app),
                    )
                    install_app(config)
                    _remove_from_pending_plan(app)
                except Exception as exc:
                    alert(f"Failed to install {app}: {exc}")
                    failed.add(app)
                    break
        finally:
            if acquired:
                _release_install_lock()
        if failed:
            msg = f"Build failed: {', '.join(sorted(failed))}."
            raise SystemExit(msg)
        _save_pending_plan([], source="reinstall-all")
        alert_success("All apps reinstalled successfully.")
    install_missing_default_apps(verbose=verbose)


def _reinstall_with_revdeps(
    apps: list[str],
    *,
    mode: str,
    verbose: bool = False,
) -> None:
    """Reinstall apps with reverse dependency handling.

    Parameters
    ----------
    apps : list[str]
        Application names to reinstall.
    mode : str
        Reverse dependency scope: ``"all"`` reinstalls the given apps plus
        their reverse dependencies, ``"only"`` reinstalls only the reverse
        dependencies.
    verbose : bool, optional
        Enable verbose installer output.
    """
    from koopa.app import app_revdeps
    from koopa.install import _remove_from_pending_plan, install_app

    all_targets: list[str] = []
    if mode != "only":
        all_targets.extend(apps)
    # Collect the union of revdeps across ALL input apps before reinstalling,
    # so shared reverse dependencies are only rebuilt once.
    for app in apps:
        revdeps = app_revdeps(app, mode="all")
        for rd in revdeps:
            if rd not in all_targets:
                all_targets.append(rd)
    if not all_targets:
        msg = "No reverse dependencies found."
        raise RuntimeError(msg)
    for app in all_targets:
        config = _build_install_config(app, reinstall=True, verbose=verbose)
        install_app(config)
        _remove_from_pending_plan(app)


def _confirm_destructive(prompt: str, yes: bool) -> bool:
    """Prompt the user to confirm a destructive action.

    When ``yes`` is True or stdin is not a TTY the prompt is skipped and
    the function returns True unconditionally (scripted / CI use).
    The default answer is **no** — the user must type ``y`` or ``yes``
    explicitly to continue.

    Parameters
    ----------
    prompt : str
        Question to display to the user before the ``[y/N]`` suffix.
    yes : bool
        True to skip the prompt and confirm automatically.

    Returns
    -------
    bool
        True if the action should proceed, False if aborted.
    """
    if yes or not sys.stdin.isatty():
        return True
    answer = input(f"{prompt} [y/N] ").strip().lower()
    return answer in ("y", "yes")


def _handle_uninstall(args: argparse.Namespace) -> None:
    """Handle ``koopa uninstall`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``uninstall`` subcommand.
    """
    _require_git_managed_install()
    from koopa.app import app_revdeps, installed_apps
    from koopa.install import _acquire_install_lock, _release_install_lock
    from koopa.uninstall import UninstallConfig, uninstall_app, uninstall_koopa

    if _is_user_bootstrap(args):
        from koopa.prefix import bootstrap_prefix
        from koopa.uninstall import uninstall_bootstrap

        if not args.yes and not sys.stdin.isatty():
            raise RuntimeError("Uninstalling bootstrap without a terminal requires --yes.")
        if not _confirm_destructive(f"Uninstall bootstrap at '{bootstrap_prefix()}'?", args.yes):
            print("Aborted.", file=sys.stderr)
            return
        acquired = _acquire_install_lock()
        try:
            uninstall_bootstrap()
        finally:
            if acquired:
                _release_install_lock()
        return
    apps, mode = _resolve_apps_and_mode(args)
    if not apps:
        apps = ["koopa"]
    if apps == ["koopa"]:
        if not _confirm_destructive(
            "Uninstall koopa itself? This is irreversible.",
            getattr(args, "yes", False),
        ):
            print("Aborted.", file=sys.stderr)
            return
        uninstall_koopa()
        return
    # Block uninstall of apps that have installed reverse dependencies.
    if not args.no_revdeps:
        installed = set(installed_apps())
        blocked: dict[str, list[str]] = {}
        for app in apps:
            revdeps = [r for r in app_revdeps(app, mode="all") if r in installed and r not in apps]
            if revdeps:
                blocked[app] = revdeps
        if blocked:
            lines = ["Cannot uninstall — the following apps have installed reverse dependencies:"]
            for app, revdeps in sorted(blocked.items()):
                lines.append(f"  {app}: required by {', '.join(revdeps)}")
            lines.append(
                "Uninstall the dependent apps first, or use"
                " 'koopa uninstall --no-revdeps' to override."
            )
            print("\n".join(lines), file=sys.stderr)
            sys.exit(1)
    app_list = ", ".join(apps)
    if not _confirm_destructive(
        f"Uninstall {app_list}?",
        getattr(args, "yes", False),
    ):
        print("Aborted.", file=sys.stderr)
        return
    acquired = _acquire_install_lock()
    try:
        for app in apps:
            config = UninstallConfig(name=app, mode=mode, verbose=args.verbose)
            uninstall_app(config)
    finally:
        if acquired:
            _release_install_lock()


def _handle_sync(args: argparse.Namespace) -> None:
    """Handle ``koopa sync`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``sync`` subcommand.
    """
    _require_supported_platform()
    _require_git_managed_install()
    _require_slurm_allocation()
    _revert_direnv_env(verbose=args.verbose)
    if args.target == "default-apps":
        from koopa.uninstall import sync_default_apps

        sync_default_apps(
            dry_run=args.dry_run,
            yes=args.yes,
            verbose=args.verbose,
        )
        return
    if args.dry_run:
        from koopa.check import check_system

        check_system(include_disk=False)
        return
    _sync_local_installation(verbose=args.verbose)


def _sync_local_installation(*, verbose: bool = False) -> None:
    """Repair local installation state without checking for updates.

    Parameters
    ----------
    verbose : bool, optional
        Enable verbose output from repair operations.
    """
    from koopa.alert import alert_success, styled_name, warn
    from koopa.app import prune_apps
    from koopa.check import prune_broken_symlinks
    from koopa.install import (
        InstallPlanError,
        _acquire_install_lock,
        _cleanup_legacy_config,
        _release_install_lock,
        _update_venv,
        remove_alias_app_dirs,
        remove_unsupported_apps,
        repair_app_symlinks,
        update_bootstrap,
        update_stale_apps,
    )

    acquired = _acquire_install_lock()
    try:
        _cleanup_legacy_config()
        if update_bootstrap(verbose=verbose):
            _release_install_lock()
            acquired = False
            _exec_restart_with_bootstrap()
        _update_venv(_koopa_prefix())
        remove_alias_app_dirs()
        try:
            remove_unsupported_apps(verbose=verbose)
        except Exception as exc:
            warn(f"Removing unsupported apps failed: {exc}")
        prune_broken_symlinks()
        try:
            repair_app_symlinks()
        except Exception as exc:
            warn(f"Repairing app symlinks failed: {exc}")
        try:
            update_stale_apps(verbose=verbose)
        except InstallPlanError as exc:
            from koopa.alert import stop

            stop(f"koopa sync failed: {_failed_apps_summary(exc.failed_apps)}")
        prune_apps(verbose=verbose)
        alert_success(f"{styled_name('koopa')} sync was successful.")
    finally:
        if acquired:
            _release_install_lock()


def _failed_apps_summary(failed: list[str]) -> str | None:
    """Return the one-line summary reported at the end of an update with failures.

    Parameters
    ----------
    failed : list[str]
        Names of root apps that failed during the update.

    Returns
    -------
    str | None
        ``"N app(s) failed: a, b."`` when *failed* is non-empty, else None.
    """
    from koopa.text import plural

    if not failed:
        return None
    n = len(failed)
    return f"{n} {plural(n, 'app')} failed: {', '.join(sorted(failed))}."


def _handle_update(args: argparse.Namespace) -> None:
    """Handle ``koopa update`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``update`` subcommand.
    """
    _require_supported_platform()
    _require_git_managed_install()
    _require_slurm_allocation()
    _revert_direnv_env(verbose=args.verbose)
    from koopa.agent_plugins import update_agent_plugins
    from koopa.install import (
        InstallPlanError,
        _acquire_install_lock,
        _cleanup_legacy_config,
        _release_install_lock,
        _update_venv,
        install_missing_default_apps,
        remove_alias_app_dirs,
        remove_unsupported_apps,
        resolve_system_update_entries,
        update_bootstrap,
        update_koopa,
        update_stale_apps,
        update_system_apps,
    )

    mode = args.mode
    apps = args.apps
    if apps and mode != "system":
        print(
            "Error: app names are only valid with 'koopa update system'.",
            file=sys.stderr,
        )
        sys.exit(1)
    if mode == "system":
        try:
            resolve_system_update_entries(apps or None)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(1)
    try:
        acquired = _acquire_install_lock()
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    try:
        if mode == "koopa":
            python_changed = update_koopa(verbose=args.verbose)
            if update_bootstrap(verbose=args.verbose):
                _release_install_lock()
                acquired = False
                _exec_restart_with_bootstrap()
            if python_changed:
                _release_install_lock()
                acquired = False
                _exec_restart_after_pull()
            _update_venv(_koopa_prefix())
            update_agent_plugins(verbose=args.verbose)
            return
        if mode == "system":
            update_system_apps(names=apps or None, verbose=args.verbose)
            return
        from koopa.alert import alert_success, stop, styled_name, warn
        from koopa.app import prune_apps
        from koopa.check import prune_broken_symlinks
        from koopa.install import repair_app_symlinks

        _cleanup_legacy_config()
        python_changed = update_koopa(verbose=args.verbose)
        try:
            bootstrap_rebuilt = update_bootstrap(verbose=args.verbose)
        except Exception as exc:
            print(
                f"Error: Failed to update bootstrap: {exc}",
                file=sys.stderr,
            )
            sys.exit(1)
        if bootstrap_rebuilt:
            _release_install_lock()
            acquired = False
            _exec_restart_with_bootstrap()
        if python_changed:
            _release_install_lock()
            acquired = False
            _exec_restart_after_pull()
        _update_venv(_koopa_prefix())
        update_agent_plugins(verbose=args.verbose)
        remove_alias_app_dirs()
        try:
            remove_unsupported_apps(verbose=args.verbose)
        except Exception as exc:
            warn(f"Removing unsupported apps failed: {exc}")
        prune_broken_symlinks()
        try:
            repair_app_symlinks()
        except Exception as exc:
            warn(f"Repairing app symlinks failed: {exc}")
        install_error: str | None = None
        root_failures: list[str] = []
        try:
            update_stale_apps(verbose=args.verbose)
        except InstallPlanError as exc:
            root_failures = list(exc.failed_apps)
        except Exception as exc:
            install_error = str(exc)
        try:
            install_missing_default_apps(verbose=args.verbose)
        except InstallPlanError as exc:
            root_failures = sorted(set(root_failures) | set(exc.failed_apps))
        except Exception as exc:
            if install_error is None:
                install_error = str(exc)
        if install_error is None:
            install_error = _failed_apps_summary(root_failures)
        if install_error is not None:
            stop(f"koopa update failed: {install_error}")
        try:
            prune_apps(verbose=args.verbose)
        except (ValueError, OSError) as exc:
            warn(f"Prune failed: {exc}")
        alert_success(f"{styled_name('koopa')} update was successful.")
    finally:
        if acquired:
            _release_install_lock()


def _handle_configure(args: argparse.Namespace) -> None:
    """Handle ``koopa configure`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``configure`` subcommand.
    """
    _require_supported_platform()
    _revert_direnv_env(verbose=args.verbose)
    from koopa.configure import ConfigureConfig, configure_app

    apps = list(args.apps) if args.apps else []
    if not apps or apps[0] not in ("system", "user"):
        print("Error: mode required ('system' or 'user').", file=sys.stderr)
        sys.exit(1)
    mode = apps[0]
    apps = apps[1:]
    if not apps:
        print("Error: no apps specified.", file=sys.stderr)
        sys.exit(1)
    for app in apps:
        config = ConfigureConfig(
            name=app,
            mode=mode,
            verbose=args.verbose,
        )
        configure_app(config)


def _handle_app(args: argparse.Namespace) -> None:
    """Handle ``koopa app`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``app`` subcommand.
    """
    from koopa.cli_app import handle_app

    handle_app(args.remainder)


def _handle_list(args: argparse.Namespace) -> None:
    """Handle ``koopa list`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``list`` subcommand.
    """
    from koopa.cli import print_shared_apps

    if args.all:
        print_shared_apps(mode="all")
    else:
        print_shared_apps(mode="default")


def _handle_system(args: argparse.Namespace) -> None:
    """Handle ``koopa system`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``system`` subcommand.
    """
    from koopa.cli_system import handle_system

    handle_system(args.remainder)


def _handle_admin(args: argparse.Namespace) -> None:
    """Handle ``koopa admin`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``admin`` subcommand.
    """
    from koopa.cli_system import handle_admin

    handle_admin(args.remainder)


def _handle_develop(args: argparse.Namespace) -> None:
    """Handle ``koopa develop`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``develop`` subcommand.
    """
    from koopa.cli_develop import handle_develop

    handle_develop(args.remainder)


def _handle_run(args: argparse.Namespace) -> None:
    """Handle ``koopa run`` subcommand.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed CLI arguments for the ``run`` subcommand.
    """
    from koopa.cli_bin import _HANDLERS

    remainder = args.remainder
    if not remainder:
        print("Available commands:", file=sys.stderr)
        for name in sorted(_HANDLERS.keys()):
            print(f"  {name}", file=sys.stderr)
        sys.exit(1)
    script_name = remainder[0]
    handler = _HANDLERS.get(script_name)
    if handler is None:
        print(f"Error: unknown run command '{script_name}'.", file=sys.stderr)
        sys.exit(1)
    handler(remainder[1:])


def _handle_header(_args: argparse.Namespace) -> None:
    """Handle ``koopa header`` subcommand.

    Parameters
    ----------
    _args : argparse.Namespace
        Parsed CLI arguments for the ``header`` subcommand (unused).
    """
    from koopa.prefix import bash_prefix

    print(os.path.join(bash_prefix(), "include", "deprecated-header.sh"))


# -- Entry point --------------------------------------------------------------


def _prepend_koopa_bin_to_path() -> None:
    """Prepend koopa bin/ to PATH if not already present.

    When koopa is invoked directly (e.g. /opt/koopa/bin/koopa) without the
    shell activation scripts having run, PATH does not include koopa's own
    bin/ directory. This means koopa-managed tools such as aws, conda, and
    git are invisible to shutil.which() and subprocess.run(). Prepending
    here mirrors what the shell activation scripts do and ensures all
    downstream code can locate koopa-managed executables.
    """
    prefix = _koopa_prefix()
    if not prefix:
        return
    koopa_bin = os.path.join(prefix, "bin")
    if not os.path.isdir(koopa_bin):
        return
    path = os.environ.get("PATH", "")
    parts = path.split(os.pathsep) if path else []
    if koopa_bin not in parts:
        os.environ["PATH"] = koopa_bin + os.pathsep + path if path else koopa_bin


def main() -> None:
    """Primary CLI entry point."""
    _prepend_koopa_bin_to_path()
    argv = sys.argv[1:]
    if argv and argv[0] in ("--version", "-V", "-v"):
        from koopa.version import koopa_version

        print(koopa_version())
        return
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        sys.exit(1)
    if is_agent_session(os.environ) and is_gated(args.command, getattr(args, "remainder", [])):
        print(refusal_message(argv), file=sys.stderr, end="")
        sys.exit(2)
    handlers = {
        "install": _handle_install,
        "reinstall": _handle_reinstall,
        "uninstall": _handle_uninstall,
        "sync": _handle_sync,
        "update": _handle_update,
        "configure": _handle_configure,
        "list": _handle_list,
        "app": _handle_app,
        "run": _handle_run,
        "system": _handle_system,
        "admin": _handle_admin,
        "develop": _handle_develop,
        "header": _handle_header,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        sys.exit(1)
    try:
        handler(args)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        if getattr(args, "verbose", False) or "--verbose" in sys.argv:
            import traceback

            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

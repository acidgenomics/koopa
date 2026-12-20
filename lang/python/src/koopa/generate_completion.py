"""Generate shell TAB completion files for koopa.

Auto-generates per-shell completion files from the Python dispatch tables,
``app.json``, and AST-extracted argparse flags.

Output files:
    share/bash-completion/completions/koopa
    share/fish/vendor_completions.d/koopa.fish
    share/zsh/site-functions/_koopa
    share/powershell/completions/koopa.ps1
    share/elvish/completions/koopa.elv
    share/nushell/completions/koopa.nu

Usage::

    koopa develop generate-completion
"""

import ast
import json
import os
from datetime import date
from typing import Any, cast

# ---------------------------------------------------------------------------
# Static data: commands that cannot be introspected from Python dispatch
# tables.  Each entry is (name, platform) where platform is None (all),
# "linux", "macos", "debian", "fedora", or "debian_or_fedora".
# ---------------------------------------------------------------------------

_SYSTEM_COMMANDS: list[tuple[str, str | None]] = [
    ("check", None),
    ("hostname", None),
    ("info", None),
    ("list", None),
    ("os-slug", None),
    ("prefix", None),
    ("prune-apps", None),
    ("switch-to-develop", None),
    ("version", None),
    ("which", None),
]

_ADMIN_COMMANDS: list[tuple[str, str | None]] = [
    ("disable-passwordless-sudo", None),
    ("enable-passwordless-sudo", None),
    ("zsh-compaudit-set-permissions", None),
    ("add-group", "linux"),
    ("add-user", "linux"),
    ("apk-install", "linux"),
    ("apk-remove", "linux"),
    ("apk-update", "linux"),
    ("apt-install", "linux"),
    ("apt-list-installed", "linux"),
    ("apt-remove", "linux"),
    ("apt-update", "linux"),
    ("apt-upgrade", "linux"),
    ("configure-lmod", "linux"),
    ("configure-sshd", "linux"),
    ("delete-cache", "linux"),
    ("delete-user", "linux"),
    ("dnf-install", "linux"),
    ("dnf-remove", "linux"),
    ("dnf-update", "linux"),
    ("fix-sudo-setrlimit-error", "linux"),
    ("install-app", "linux"),
    ("os-version", "linux"),
    ("pacman-install", "linux"),
    ("pacman-remove", "linux"),
    ("pacman-update", "linux"),
    ("proc-cmdline", "linux"),
    ("systemctl-disable", "linux"),
    ("systemctl-restart", "linux"),
    ("systemctl-status", "linux"),
    ("systemctl-stop", "linux"),
    ("uninstall-app", "linux"),
    ("zypper-install", "linux"),
    ("zypper-remove", "linux"),
    ("zypper-update", "linux"),
    ("clean-launch-services", "macos"),
    ("disable-touch-id-sudo", "macos"),
    ("enable-touch-id-sudo", "macos"),
    ("flush-dns", "macos"),
    ("force-eject", "macos"),
    ("reload-autofs", "macos"),
]

_SYSTEM_LIST: list[tuple[str, str | None]] = [
    ("app-versions", None),
    ("path-priority", None),
    ("launch-agents", "macos"),
]

_SYNC_TARGETS = ["default-apps"]


def _get_main_command_flags() -> dict[str, list[str]]:
    """Derive flags for top-level subcommands from argparse parser.

    Returns
    -------
    dict[str, list[str]]
        Mapping of top-level subcommand name to its sorted ``--flag`` strings.
    """
    import argparse

    from koopa.cli_main import _build_parser

    parser = _build_parser()
    subparsers_action = next(
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    )
    result: dict[str, list[str]] = {}
    for name, subparser in subparsers_action.choices.items():
        if name not in _TOP_CMDS:
            continue
        flags = ["--help"]
        subparser = cast(argparse.ArgumentParser, subparser)
        for action in subparser._actions:
            for opt in action.option_strings:
                if opt.startswith("--"):
                    flags.append(opt)
        if flags:
            result[name] = sorted(set(flags))
    return result


def _get_installer_mode_apps() -> dict[str, list[tuple[str, str | None]]]:
    """Derive install/update subcommands from installer modes registry.

    Returns
    -------
    dict[str, list[tuple[str, str | None]]]
        Mapping of installer mode (``"system-install"``, ``"system"``,
        ``"user"``, or ``"update-system"``) to a list of ``(name, platform)``
        app entries.
    """
    from koopa.installers import PYTHON_INSTALLER_MODES, PYTHON_PLATFORM_INSTALLERS

    result: dict[str, list[tuple[str, str | None]]] = {
        "system-install": [],
        "system": [],
        "user": [],
        "update-system": [],
    }
    seen: dict[str, set[tuple[str, str | None]]] = {k: set() for k in result}
    for name, platform, mode in PYTHON_INSTALLER_MODES:
        plat: str | None = None if platform == "common" else platform
        entry = (name, plat)
        if entry not in seen[mode]:
            seen[mode].add(entry)
            result[mode].append(entry)
    for name, platform, mode in PYTHON_PLATFORM_INSTALLERS:
        if mode == "system":
            plat: str | None = None if platform == "common" else platform
            entry = (name, plat)
            if entry not in seen["system"]:
                seen["system"].add(entry)
                result["system"].append(entry)
    return result


def _get_private_apps() -> list[tuple[str, str | None]]:
    """Derive private app list from app.json.

    Returns
    -------
    list[tuple[str, str | None]]
        Sorted ``(name, platform)`` entries for apps marked ``private`` in
        app.json.
    """
    from koopa.io import import_app_json

    data = import_app_json()
    result: list[tuple[str, str | None]] = []
    for name, meta in sorted(data.items()):
        if meta.get("private"):
            plat = meta.get("installer_platform")
            result.append((name, plat))
    return result


def _get_configure_apps() -> tuple[list[tuple[str, str | None]], list[tuple[str, str | None]]]:
    """Derive configure subcommands from PYTHON_CONFIGURERS registry.

    Returns
    -------
    tuple[list[tuple[str, str | None]], list[tuple[str, str | None]]]
        The ``(system_apps, user_apps)`` lists of ``(name, platform)``
        entries.
    """
    from koopa.configurers import PYTHON_CONFIGURERS

    system_apps: list[tuple[str, str | None]] = []
    user_apps: list[tuple[str, str | None]] = []
    seen_system: set[str] = set()
    seen_user: set[str] = set()
    for name, platform, mode in PYTHON_CONFIGURERS:
        plat: str | None = None if platform == "common" else platform
        if mode in ("system", "shared"):
            if name not in seen_system:
                seen_system.add(name)
                system_apps.append((name, plat))
        elif mode == "user" and name not in seen_user:
            seen_user.add(name)
            user_apps.append((name, plat))
    return system_apps, user_apps


# ---------------------------------------------------------------------------
# Data loaders
# ---------------------------------------------------------------------------


def _load_app_tree() -> dict[str, Any]:
    from koopa.cli_app import _APP_TREE

    return _APP_TREE


def _load_develop_commands() -> list[str]:
    from koopa.cli_develop import _DEVELOP_HANDLERS

    return sorted(_DEVELOP_HANDLERS.keys())


def _load_run_commands() -> list[str]:
    from koopa.cli_bin import _HANDLERS

    return sorted(_HANDLERS.keys())


def _load_app_names() -> tuple[list[str], list[str], list[str]]:
    """Return (common, linux_only, macos_only) app name lists.

    Returns
    -------
    tuple[list[str], list[str], list[str]]
        The ``(common, linux_only, macos_only)`` app name lists.
    """
    from koopa.io import import_app_json

    data = import_app_json()
    common: list[str] = []
    linux: list[str] = []
    macos: list[str] = []
    for name, meta in sorted(data.items()):
        plat = meta.get("installer_platform", "common")
        if plat == "linux":
            linux.append(name)
        elif plat == "macos":
            macos.append(name)
        else:
            common.append(name)
    return common, linux, macos


# ---------------------------------------------------------------------------
# AST flag extraction
# ---------------------------------------------------------------------------


def _extract_handler_flags(filepath: str) -> dict[str, list[str]]:
    """AST-parse a Python file and extract ``--flags`` from handlers.

    Parameters
    ----------
    filepath : str
        Path to the Python source file to parse.

    Returns
    -------
    dict[str, list[str]]
        Mapping of function names (e.g. ``_handle_aws_s3_sync``) to their
        list of ``--flag`` strings.
    """
    with open(filepath) as f:
        tree = ast.parse(f.read())
    result: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        if not node.name.startswith("_handle_"):
            continue
        flags: list[str] = []
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                func = child.func
                if not (isinstance(func, ast.Attribute) and func.attr == "add_argument"):
                    continue
                if not child.args:
                    continue
                arg0 = child.args[0]
                if (
                    isinstance(arg0, ast.Constant)
                    and isinstance(arg0.value, str)
                    and arg0.value.startswith("--")
                ):
                    flags.append(arg0.value)
            elif isinstance(child, ast.Compare):
                if (
                    isinstance(child.left, ast.Constant)
                    and isinstance(child.left.value, str)
                    and child.left.value.startswith("--")
                    and any(isinstance(op, ast.In) for op in child.ops)
                ):
                    flags.append(child.left.value)
                elif any(isinstance(op, ast.Eq) for op in child.ops):
                    for cmp_node in [child.left, *child.comparators]:
                        if (
                            isinstance(cmp_node, ast.Constant)
                            and isinstance(cmp_node.value, str)
                            and cmp_node.value.startswith("--")
                        ):
                            flags.append(cmp_node.value)
        if flags:
            result[node.name] = flags
    return result


def _extract_handler_key_to_func(filepath: str) -> dict[str, str]:
    """AST-parse handler dicts to map handler keys to function names.

    Handles direct references, lambdas wrapping calls, and call expressions
    (factory functions).

    Parameters
    ----------
    filepath : str
        Path to the Python source file to parse.

    Returns
    -------
    dict[str, str]
        Mapping of handler dict key to the resolved function name.
    """
    with open(filepath) as f:
        tree = ast.parse(f.read())
    result: dict[str, str] = {}
    _target_names = ("_PYTHON_HANDLERS", "_DEVELOP_HANDLERS")
    for node in ast.walk(tree):
        target_name = ""
        value: ast.expr | None = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_name = node.target.id
            value = node.value
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    target_name = t.id
            value = node.value
        if target_name not in _target_names or not isinstance(value, ast.Dict):
            continue
        for key_node, val_node in zip(value.keys, value.values, strict=True):
            if not isinstance(key_node, ast.Constant) or not isinstance(key_node.value, str):
                continue
            handler_key: str = key_node.value
            if isinstance(val_node, ast.Name):
                result[handler_key] = val_node.id
            elif isinstance(val_node, ast.Lambda):
                body = val_node.body
                if isinstance(body, ast.Call) and isinstance(body.func, ast.Name):
                    result[handler_key] = body.func.id
            elif isinstance(val_node, ast.Call) and isinstance(val_node.func, ast.Name):
                result[handler_key] = val_node.func.id
    return result


# ---------------------------------------------------------------------------
# Flag map builder
# ---------------------------------------------------------------------------


def _build_flag_map(
    app_tree: dict[str, Any],
    key_to_func: dict[str, str],
    handler_flags: dict[str, list[str]],
    *,
    prefix: tuple[str, ...] = (),
) -> dict[str, list[str]]:
    """Walk ``_APP_TREE`` and build a ``path -> flags`` mapping.

    Parameters
    ----------
    app_tree : dict[str, Any]
        Nested app command tree (``_APP_TREE`` or a subtree of it).
    key_to_func : dict[str, str]
        Mapping of handler dict key to the resolved function name.
    handler_flags : dict[str, list[str]]
        Mapping of function name to its list of ``--flag`` strings.
    prefix : tuple[str, ...], optional
        Path segments accumulated from the recursive walk so far.

    Returns
    -------
    dict[str, list[str]]
        Mapping of ``"app/..."`` path string to its ``--help``-prefixed
        flags.
    """
    result: dict[str, list[str]] = {}
    for key, value in sorted(app_tree.items()):
        path = (*prefix, key)
        if isinstance(value, str):
            func_name = key_to_func.get(value, "")
            flags = handler_flags.get(func_name, [])
            if flags:
                path_str = "app/" + "/".join(path)
                result[path_str] = ["--help", *flags]
        elif isinstance(value, dict):
            result.update(_build_flag_map(value, key_to_func, handler_flags, prefix=path))
    return result


# ---------------------------------------------------------------------------
# Shell emission helpers
# ---------------------------------------------------------------------------

_I = "    "


def _emit_platform_block(
    entries: list[tuple[str, str | None]],
    indent: str,
) -> list[str]:
    """Emit args+= lines with platform conditionals.

    Parameters
    ----------
    entries : list[tuple[str, str | None]]
        ``(name, platform)`` pairs, where platform is ``None`` (all
        platforms), ``"linux"``, ``"macos"``, ``"debian"``, ``"fedora"``,
        or ``"debian_or_fedora"``.
    indent : str
        Leading whitespace to prepend to each emitted line.

    Returns
    -------
    list[str]
        Bash lines that append the entries to the ``args`` array, guarded
        by platform conditionals where needed.
    """
    lines: list[str] = []
    common = sorted(e[0] for e in entries if e[1] is None)
    linux = sorted(e[0] for e in entries if e[1] == "linux")
    macos = sorted(e[0] for e in entries if e[1] == "macos")
    debian = sorted(e[0] for e in entries if e[1] == "debian")
    fedora = sorted(e[0] for e in entries if e[1] == "fedora")
    debian_or_fedora = sorted(e[0] for e in entries if e[1] == "debian_or_fedora")
    if common:
        lines.extend(_emit_args_array(common, indent))
    if linux:
        lines.append(f"{indent}if _koopa_is_linux")
        lines.append(f"{indent}then")
        lines.extend(_emit_args_array(linux, f"{indent}{_I}"))
        lines.append(f"{indent}fi")
    if macos:
        lines.append(f"{indent}if _koopa_is_macos")
        lines.append(f"{indent}then")
        lines.extend(_emit_args_array(macos, f"{indent}{_I}"))
        lines.append(f"{indent}fi")
    if debian_or_fedora:
        lines.append(f"{indent}if grep -q 'debian' /etc/os-release 2>/dev/null || \\")
        lines.append(f"{indent}   grep -q 'fedora' /etc/os-release 2>/dev/null")
        lines.append(f"{indent}then")
        lines.extend(_emit_args_array(debian_or_fedora, f"{indent}{_I}"))
        lines.append(f"{indent}fi")
    if debian:
        lines.append(f"{indent}if grep -q 'debian' /etc/os-release 2>/dev/null")
        lines.append(f"{indent}then")
        lines.extend(_emit_args_array(debian, f"{indent}{_I}"))
        lines.append(f"{indent}fi")
    if fedora:
        lines.append(f"{indent}if grep -q 'fedora' /etc/os-release 2>/dev/null")
        lines.append(f"{indent}then")
        lines.extend(_emit_args_array(fedora, f"{indent}{_I}"))
        lines.append(f"{indent}fi")
    return lines


def _emit_args_array(names: list[str], indent: str) -> list[str]:
    """Emit a shell ``args+=( ... )`` block.

    Parameters
    ----------
    names : list[str]
        Values to add to the ``args`` array.
    indent : str
        Leading whitespace to prepend to each emitted line.

    Returns
    -------
    list[str]
        Bash lines forming the ``args+=(...)`` block, or an empty list if
        ``names`` is empty.
    """
    if not names:
        return []
    if len(names) == 1:
        return [f"{indent}args+=('{names[0]}')"]
    lines = [f"{indent}args+=("]
    for name in sorted(names):
        lines.append(f"{indent}{_I}'{name}'")
    lines.append(f"{indent})")
    return lines


def _emit_case_entry(
    pattern: str,
    body_lines: list[str],
    indent: str,
) -> list[str]:
    """Emit a single case pattern with body.

    Parameters
    ----------
    pattern : str
        The ``case`` pattern text (e.g. ``"'app')"``).
    body_lines : list[str]
        Lines to place inside the case entry's body.
    indent : str
        Leading whitespace to prepend to the pattern line.

    Returns
    -------
    list[str]
        The pattern line, the body lines, and a closing ``;;`` line.
    """
    lines = [f"{indent}{pattern}"]
    lines.extend(body_lines)
    lines.append(f"{indent}{_I};;")
    return lines


# ---------------------------------------------------------------------------
# Tree walking for app subcommands
# ---------------------------------------------------------------------------


def _collect_app_depth_2(tree: dict[str, Any]) -> list[str]:
    """Return sorted top-level keys of ``_APP_TREE`` (COMP_CWORD=3).

    Parameters
    ----------
    tree : dict[str, Any]
        The app command tree (``_APP_TREE`` or a subtree of it).

    Returns
    -------
    list[str]
        Sorted top-level namespace names.
    """
    return sorted(tree.keys())


def _collect_app_depth_3(
    tree: dict[str, Any],
) -> dict[str, list[str]]:
    """Return mapping of parent -> sorted children at depth 3 (COMP_CWORD=4).

    Only includes parents whose value is a dict (branch nodes).

    Parameters
    ----------
    tree : dict[str, Any]
        The app command tree (``_APP_TREE`` or a subtree of it).

    Returns
    -------
    dict[str, list[str]]
        Mapping of parent namespace name to its sorted child names.
    """
    result: dict[str, list[str]] = {}
    for key, value in sorted(tree.items()):
        if isinstance(value, dict):
            result[key] = sorted(value.keys())
    return result


def _collect_app_depth_4(
    tree: dict[str, Any],
) -> dict[tuple[str, str], list[str]]:
    """Return mapping of (grandparent, parent) -> sorted children at depth 4.

    Only for nodes three levels deep (COMP_CWORD=5).

    Parameters
    ----------
    tree : dict[str, Any]
        The app command tree (``_APP_TREE`` or a subtree of it).

    Returns
    -------
    dict[tuple[str, str], list[str]]
        Mapping of ``(grandparent, parent)`` namespace names to their sorted
        child names.
    """
    result: dict[tuple[str, str], list[str]] = {}
    for gp_key, gp_val in sorted(tree.items()):
        if not isinstance(gp_val, dict):
            continue
        for p_key, p_val in sorted(gp_val.items()):
            if isinstance(p_val, dict):
                result[(gp_key, str(p_key))] = sorted(str(k) for k in p_val)
    return result


# ---------------------------------------------------------------------------
# Fish completion generator
# ---------------------------------------------------------------------------

_TOP_CMDS = [
    "admin",
    "app",
    "configure",
    "develop",
    "install",
    "list",
    "reinstall",
    "run",
    "sync",
    "system",
    "uninstall",
    "update",
]

_TOP_CMD_DESCS = {
    "admin": "System administration (requires sudo)",
    "app": "Application management",
    "configure": "Configure system",
    "develop": "Development utilities",
    "install": "Install apps",
    "list": "List available apps",
    "reinstall": "Reinstall an app",
    "run": "Run a utility command",
    "sync": "Synchronize apps",
    "system": "System information and management",
    "uninstall": "Uninstall an app",
    "update": "Update installed apps",
}


def _generate_fish_completion(
    app_tree: dict[str, Any],
    develop_cmds: list[str],
    common_apps: list[str],
    linux_apps: list[str],
    macos_apps: list[str],
    flag_map: dict[str, list[str]],
    today: str,
    update_system_apps: list[tuple[str, str | None]],
) -> str:
    """Generate fish shell completion for koopa.

    Parameters
    ----------
    app_tree : dict[str, Any]
        Nested app command tree (``_APP_TREE``).
    develop_cmds : list[str]
        Sorted ``koopa develop`` subcommand names.
    common_apps : list[str]
        App names installable on every platform.
    linux_apps : list[str]
        App names installable only on Linux.
    macos_apps : list[str]
        App names installable only on macOS.
    flag_map : dict[str, list[str]]
        Mapping of ``"app/..."`` or top-level command path to its flags.
    today : str
        Current date string used in the generated file's header comment.
    update_system_apps : list[tuple[str, str | None]]
        ``(name, platform)`` entries eligible for ``koopa update system``.

    Returns
    -------
    str
        The complete fish completion script.
    """
    lines: list[str] = []
    top_seen = " ".join(_TOP_CMDS)
    app_ns = sorted(app_tree.keys())
    app_ns_seen = " ".join(app_ns)

    lines += [
        "#!/usr/bin/env fish",
        "# Koopa fish shell completions.",
        f"# @note Updated {today}.",
        "# @note Auto-generated by 'koopa develop generate-completion'.",
        "",
        "complete -c koopa -f",
        "",
        "# Level 1: top-level flags.",
        f"complete -c koopa -n 'not __fish_seen_subcommand_from {top_seen}' -l help -d 'Show help'",
        "complete -c koopa -n 'not __fish_seen_subcommand_from"
        f" {top_seen}' -l version -d 'Show version'",
        "",
        "# Level 1: top-level subcommands.",
    ]
    for cmd in _TOP_CMDS:
        desc = _TOP_CMD_DESCS.get(cmd, "")
        desc_part = f" -d '{desc}'" if desc else ""
        lines.append(
            f"complete -c koopa -n 'not __fish_seen_subcommand_from"
            f" {top_seen}' -a '{cmd}'{desc_part}"
        )

    lines += ["", "# Level 2: app subcommands."]
    for ns in app_ns:
        lines.append(
            f"complete -c koopa"
            f" -n '__fish_seen_subcommand_from app;"
            f" and not __fish_seen_subcommand_from {app_ns_seen}'"
            f" -a '{ns}'"
        )

    lines += ["", "# Level 3+: app sub-subcommands."]
    for ns, val in sorted(app_tree.items()):
        if not isinstance(val, dict):
            continue
        sub_cmds = sorted(val.keys())
        sub_seen = " ".join(sub_cmds)
        lines.append(f"# app {ns}")
        for sub in sub_cmds:
            lines.append(
                f"complete -c koopa"
                f" -n '__fish_seen_subcommand_from app;"
                f" and __fish_seen_subcommand_from {ns};"
                f" and not __fish_seen_subcommand_from {sub_seen}'"
                f" -a '{sub}'"
            )
            sub_val = val[sub]
            if isinstance(sub_val, dict):
                for leaf in sorted(sub_val.keys()):
                    lines.append(
                        f"complete -c koopa"
                        f" -n '__fish_seen_subcommand_from app;"
                        f" and __fish_seen_subcommand_from {ns};"
                        f" and __fish_seen_subcommand_from {sub}'"
                        f" -a '{leaf}'"
                    )

    dev_seen = " ".join(develop_cmds)
    lines += ["", "# develop subcommands."]
    for cmd in develop_cmds:
        lines.append(
            f"complete -c koopa"
            f" -n '__fish_seen_subcommand_from develop;"
            f" and not __fish_seen_subcommand_from {dev_seen}'"
            f" -a '{cmd}'"
        )

    run_cmds = _load_run_commands()
    run_seen = " ".join(run_cmds)
    lines += ["", "# run subcommands."]
    for cmd in run_cmds:
        lines.append(
            f"complete -c koopa"
            f" -n '__fish_seen_subcommand_from run;"
            f" and not __fish_seen_subcommand_from {run_seen}'"
            f" -a '{cmd}'"
        )

    system_cmds = sorted(e[0] for e in _SYSTEM_COMMANDS)
    system_seen = " ".join(system_cmds)
    lines += ["", "# system subcommands."]
    for cmd in system_cmds:
        lines.append(
            f"complete -c koopa"
            f" -n '__fish_seen_subcommand_from system;"
            f" and not __fish_seen_subcommand_from {system_seen}'"
            f" -a '{cmd}'"
        )

    admin_cmds = sorted(e[0] for e in _ADMIN_COMMANDS)
    admin_seen = " ".join(admin_cmds)
    lines += ["", "# admin subcommands."]
    for cmd in admin_cmds:
        lines.append(
            f"complete -c koopa"
            f" -n '__fish_seen_subcommand_from admin;"
            f" and not __fish_seen_subcommand_from {admin_seen}'"
            f" -a '{cmd}'"
        )

    all_apps = sorted(set(common_apps + linux_apps + macos_apps))
    lines += ["", "# install/reinstall/uninstall: app names."]
    for install_cmd in ("install", "reinstall", "uninstall"):
        lines.append(
            f"complete -c koopa -n '__fish_seen_subcommand_from {install_cmd}; "
            "and __fish_seen_subcommand_from user' -a bootstrap"
        )
        for app in ["user", *all_apps]:
            lines.append(
                f"complete -c koopa -n '__fish_seen_subcommand_from {install_cmd}' -a '{app}'"
            )

    lines += ["", "# update: mode completions."]
    for mode in ("koopa", "system"):
        lines.append(f"complete -c koopa -n '__fish_seen_subcommand_from update' -a '{mode}'")

    lines += ["", "# sync targets."]
    for target in _SYNC_TARGETS:
        lines.append(f"complete -c koopa -n '__fish_seen_subcommand_from sync' -a '{target}'")

    lines += ["", "# update system: app names."]
    for app in sorted({name for name, _plat in update_system_apps}):
        lines.append(
            "complete -c koopa"
            " -n '__fish_seen_subcommand_from update;"
            " and __fish_seen_subcommand_from system'"
            f" -a '{app}'"
        )

    lines += ["", "# Per-command flag completions."]
    for path_key in sorted(flag_map):
        parts = path_key.split("/")
        flags = flag_map[path_key]
        conditions = " and ".join(f"__fish_seen_subcommand_from {p}" for p in parts)
        condition = f"'{conditions}'"
        for flag in sorted(flags):
            long_name = flag.lstrip("-")
            lines.append(f"complete -c koopa -n {condition} -l {long_name}")

    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Zsh native completion generator
# ---------------------------------------------------------------------------


def _zsh_app_namespace_completions(
    app_tree: dict[str, Any],
    lines: list[str],
) -> None:
    """Generate per-namespace sub-dispatchers for zsh completion.

    Parameters
    ----------
    app_tree : dict[str, Any]
        Nested app command tree (``_APP_TREE``).
    lines : list[str]
        Output line buffer; appended to in place with generated zsh
        function definitions.
    """
    for ns, val in sorted(app_tree.items()):
        if not isinstance(val, dict):
            continue
        fn = ns.replace("-", "_")
        sub_cmds = sorted(val.keys())
        has_deep = any(isinstance(val[s], dict) for s in sub_cmds)

        if has_deep:
            lines += [
                f"_koopa_app_{fn}() {{",
                "    local context state line",
                "    typeset -A opt_args",
                "    _arguments -C \\",
                f"        '1: :_koopa_app_{fn}_cmds' \\",
                "        '*:: :->subcmd'",
                "    [[ $state == subcmd ]] || return 0",
                "    case $words[1] in",
            ]
            for sub in sub_cmds:
                sub_fn = sub.replace("-", "_")
                if isinstance(val[sub], dict):
                    lines.append(f"        {sub}) _koopa_app_{fn}_{sub_fn} ;;")
                else:
                    lines.append(f"        {sub}) return 0 ;;")
            lines += ["    esac", "}", ""]
        else:
            lines += [
                f"_koopa_app_{fn}() {{",
                "    local -a cmds",
                "    cmds=(",
            ]
            for sub in sub_cmds:
                lines.append(f"        '{sub}'")
            lines += [
                "    )",
                f"    _describe -t commands '{ns} command' cmds",
                "}",
                "",
            ]

        if has_deep:
            lines += [f"_koopa_app_{fn}_cmds() {{", "    local -a cmds", "    cmds=("]
            for sub in sub_cmds:
                lines.append(f"        '{sub}'")
            lines += [
                "    )",
                f"    _describe -t commands '{ns} command' cmds",
                "}",
                "",
            ]

        for sub, sub_val in sorted(val.items()):
            if not isinstance(sub_val, dict):
                continue
            sub_fn = str(sub).replace("-", "_")
            leaves = sorted(cast(dict[str, Any], sub_val).keys())
            lines += [
                f"_koopa_app_{fn}_{sub_fn}() {{",
                "    local -a cmds",
                "    cmds=(",
            ]
            for leaf in leaves:
                lines.append(f"        '{leaf}'")
            lines += [
                "    )",
                f"    _describe -t commands '{ns} {sub} command' cmds",
                "}",
                "",
            ]


def _zsh_subcmd_completion(
    subcmd: str,
    cmds: list[str],
    flag_map: dict[str, list[str]],
    lines: list[str],
) -> None:
    """Generate zsh completion for a subcommand group (develop/run).

    Parameters
    ----------
    subcmd : str
        Subcommand group name (e.g. ``"develop"`` or ``"run"``).
    cmds : list[str]
        Command names belonging to the subcommand group.
    flag_map : dict[str, list[str]]
        Mapping of ``"<subcmd>/<cmd>"`` path to its flags.
    lines : list[str]
        Output line buffer; appended to in place with generated zsh
        function definitions.
    """
    flags = {k.split("/", 1)[1]: v for k, v in flag_map.items() if k.startswith(f"{subcmd}/")}
    if flags:
        lines += [
            f"_koopa_{subcmd}() {{",
            "    local context state line",
            "    typeset -A opt_args",
            "    _arguments -C \\",
            f"        '1: :_koopa_{subcmd}_cmds' \\",
            "        '*:: :->subcmd'",
            "    [[ $state == subcmd ]] || return 0",
            "    case $words[1] in",
        ]
        for cmd in sorted(flags):
            flags_str = " ".join(f"'*{f}[{f}]'" for f in sorted(flags[cmd]))
            lines.append(f"        {cmd}) _arguments {flags_str} ;;")
        lines += ["    esac", "}", ""]
        lines += [f"_koopa_{subcmd}_cmds() {{", "    local -a cmds", "    cmds=("]
        for cmd in cmds:
            lines.append(f"        '{cmd}'")
        lines += [
            "    )",
            f"    _describe -t commands '{subcmd} command' cmds",
            "}",
            "",
        ]
    else:
        lines += [f"_koopa_{subcmd}() {{", "    local -a cmds", "    cmds=("]
        for cmd in cmds:
            lines.append(f"        '{cmd}'")
        lines += ["    )", f"    _describe -t commands '{subcmd} command' cmds", "}", ""]


def _generate_zsh_completion(
    app_tree: dict[str, Any],
    develop_cmds: list[str],
    common_apps: list[str],
    linux_apps: list[str],
    macos_apps: list[str],
    flag_map: dict[str, list[str]],
    today: str,
    update_system_apps: list[tuple[str, str | None]],
) -> str:
    """Generate native zsh completion for koopa using _arguments/_describe.

    Parameters
    ----------
    app_tree : dict[str, Any]
        Nested app command tree (``_APP_TREE``).
    develop_cmds : list[str]
        Sorted ``koopa develop`` subcommand names.
    common_apps : list[str]
        App names installable on every platform.
    linux_apps : list[str]
        App names installable only on Linux.
    macos_apps : list[str]
        App names installable only on macOS.
    flag_map : dict[str, list[str]]
        Mapping of ``"app/..."`` or top-level command path to its flags.
    today : str
        Current date string used in the generated file's header comment.
    update_system_apps : list[tuple[str, str | None]]
        ``(name, platform)`` entries eligible for ``koopa update system``.

    Returns
    -------
    str
        The complete zsh completion script.
    """
    lines: list[str] = []
    app_ns = sorted(app_tree.keys())
    all_apps = sorted(set(common_apps + linux_apps + macos_apps))

    lines += [
        "#compdef koopa",
        "# Koopa zsh completions.",
        f"# @note Updated {today}.",
        "# @note Auto-generated by 'koopa develop generate-completion'.",
        "",
    ]

    # -- Main dispatcher ------------------------------------------------------
    lines += [
        "_koopa() {",
        "    local context state line",
        "    typeset -A opt_args",
        "    _arguments -C \\",
        "        '(- :)--help[Show help]' \\",
        "        '(- :)--version[Show version]' \\",
        "        '1: :_koopa_cmds' \\",
        "        '*:: :->subcmd'",
        "    [[ $state == subcmd ]] || return 0",
        "    case $words[1] in",
    ]
    for cmd in _TOP_CMDS:
        if cmd == "app":
            lines.append(f"        {cmd}) _koopa_app ;;")
        elif cmd == "develop":
            lines.append(f"        {cmd}) _koopa_develop ;;")
        elif cmd == "run":
            lines.append(f"        {cmd}) _koopa_run ;;")
        elif cmd == "sync":
            lines.append(f"        {cmd}) _koopa_sync ;;")
        elif cmd in ("install", "reinstall", "uninstall"):
            lines.append(f"        {cmd}) _koopa_install ;;")
        elif cmd == "update":
            lines.append(f"        {cmd}) _koopa_update ;;")
        else:
            lines.append(f"        {cmd}) return 0 ;;")
    lines += ["    esac", "}", ""]

    # -- Top-level commands ---------------------------------------------------
    lines += ["_koopa_cmds() {", "    local -a cmds", "    cmds=("]
    for cmd in _TOP_CMDS:
        desc = _TOP_CMD_DESCS.get(cmd, "")
        lines.append(f"        '{cmd}:{desc}'")
    lines += ["    )", "    _describe -t commands 'koopa command' cmds", "}", ""]

    # -- app dispatcher -------------------------------------------------------
    lines += [
        "_koopa_app() {",
        "    local context state line",
        "    typeset -A opt_args",
        "    _arguments -C \\",
        "        '1: :_koopa_app_cmds' \\",
        "        '*:: :->subcmd'",
        "    [[ $state == subcmd ]] || return 0",
        "    case $words[1] in",
    ]
    for ns in app_ns:
        val = app_tree[ns]
        fn = ns.replace("-", "_")
        if isinstance(val, dict):
            lines.append(f"        {ns}) _koopa_app_{fn} ;;")
        else:
            lines.append(f"        {ns}) return 0 ;;")
    lines += ["    esac", "}", ""]

    # -- app namespace list ---------------------------------------------------
    lines += ["_koopa_app_cmds() {", "    local -a cmds", "    cmds=("]
    for ns in app_ns:
        lines.append(f"        '{ns}'")
    lines += ["    )", "    _describe -t commands 'app command' cmds", "}", ""]

    # -- per-namespace sub-dispatchers ----------------------------------------
    _zsh_app_namespace_completions(app_tree, lines)

    # -- develop --------------------------------------------------------------
    _zsh_subcmd_completion("develop", develop_cmds, flag_map, lines)

    # -- run ------------------------------------------------------------------
    run_cmds = _load_run_commands()
    _zsh_subcmd_completion("run", run_cmds, flag_map, lines)

    # -- install/reinstall/uninstall ------------------------------------------
    lines += [
        "_koopa_install() {",
        "    if [[ $words[2] == user ]] && (( CURRENT > 2 )); then",
        "        (( CURRENT == 3 )) && compadd bootstrap",
        "        return",
        "    fi",
        "    local -a apps",
        "    apps=(user",
    ]
    for app in all_apps:
        lines.append(f"        '{app}'")
    lines += ["    )", "    _describe -t apps 'app name' apps", "}", ""]

    # -- sync -----------------------------------------------------------------
    sync_flags_zsh = sorted(flag_map.get("sync", []))
    lines += [
        "_koopa_sync() {",
        "    local context state line",
        "    typeset -A opt_args",
        "    _arguments -C \\",
    ]
    for flag in sync_flags_zsh:
        lines.append(f"        '{flag}[{flag}]' \\")
    lines += [
        "        '1: :_koopa_sync_targets'",
        "}",
        "",
        "_koopa_sync_targets() {",
        "    local -a targets",
        "    targets=(",
    ]
    for target in _SYNC_TARGETS:
        lines.append(f"        '{target}'")
    lines += ["    )", "    _describe -t targets 'sync target' targets", "}", ""]

    # -- update ---------------------------------------------------------------
    update_flags_zsh = sorted(flag_map.get("update", []))
    lines += [
        "_koopa_update() {",
        "    local context state line",
        "    typeset -A opt_args",
        "    _arguments -C \\",
    ]
    for flag in update_flags_zsh:
        lines.append(f"        '{flag}[{flag}]' \\")
    lines += [
        "        '1: :_koopa_update_modes' \\",
        "        '*:: :->subcmd'",
        "    [[ $state == subcmd ]] || return 0",
        "    case $words[1] in",
        "        system) _koopa_update_system ;;",
        "        *) return 0 ;;",
        "    esac",
        "}",
        "",
        "_koopa_update_modes() {",
        "    local -a modes",
        "    modes=(koopa system)",
        "    _describe -t modes 'update mode' modes",
        "}",
        "",
        "_koopa_update_system() {",
        "    local -a apps",
        "    apps=(",
    ]
    for app in sorted({name for name, _plat in update_system_apps}):
        lines.append(f"        '{app}'")
    lines += ["    )", "    _describe -t apps 'system app' apps", "}", ""]

    lines.append('_koopa "$@"')
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# PowerShell completion generator
# ---------------------------------------------------------------------------


def _ps_array(items: list[str]) -> str:
    """Format a list as a PowerShell array of single-quoted strings.

    Parameters
    ----------
    items : list[str]
        Values to format.

    Returns
    -------
    str
        Comma-separated, single-quoted values suitable for a PowerShell
        ``@(...)`` array literal.
    """
    return ", ".join(f"'{item}'" for item in items)


def _generate_powershell_completion(
    app_tree: dict[str, Any],
    develop_cmds: list[str],
    common_apps: list[str],
    linux_apps: list[str],
    macos_apps: list[str],
    flag_map: dict[str, list[str]],
    today: str,
    update_system_apps: list[tuple[str, str | None]],
) -> str:
    """Generate PowerShell tab completion for koopa via Register-ArgumentCompleter.

    Parameters
    ----------
    app_tree : dict[str, Any]
        Nested app command tree (``_APP_TREE``).
    develop_cmds : list[str]
        Sorted ``koopa develop`` subcommand names.
    common_apps : list[str]
        App names installable on every platform.
    linux_apps : list[str]
        App names installable only on Linux.
    macos_apps : list[str]
        App names installable only on macOS.
    flag_map : dict[str, list[str]]
        Mapping of ``"app/..."`` or top-level command path to its flags.
    today : str
        Current date string used in the generated file's header comment.
    update_system_apps : list[tuple[str, str | None]]
        ``(name, platform)`` entries eligible for ``koopa update system``.

    Returns
    -------
    str
        The complete PowerShell completion script.
    """
    lines: list[str] = []
    app_ns = sorted(app_tree.keys())
    all_apps = sorted(set(common_apps + linux_apps + macos_apps))
    top_cmds = sorted(_TOP_CMDS)
    _system_cmds_ps = _ps_array(sorted(e[0] for e in _SYSTEM_COMMANDS if e[1] is None))
    _admin_cmds_ps = _ps_array(sorted(e[0] for e in _ADMIN_COMMANDS if e[1] is None))
    _update_system_apps_ps = _ps_array(sorted({name for name, _plat in update_system_apps}))

    lines += [
        "# Koopa PowerShell completions.",
        f"# @note Updated {today}.",
        "# @note Auto-generated by 'koopa develop generate-completion'.",
        "",
        "Register-ArgumentCompleter -Native -CommandName koopa -ScriptBlock {",
        "    param($wordToComplete, $commandAst, $cursorPosition)",
        "",
        "    # Collect completed tokens (skip 'koopa' and the word being typed).",
        "    $all = @($commandAst.CommandElements | ForEach-Object { $_.ToString() })",
        "    $tokens = @($all | Select-Object -Skip 1)",
        "    if ($wordToComplete -and $tokens.Count -and $tokens[-1] -eq $wordToComplete) {",
        "        $tokens = @($tokens | Select-Object -SkipLast 1)",
        "    }",
        "    $depth = $tokens.Count",
        "    $completions = @()",
        "",
        "    switch ($depth) {",
        "        0 {",
        f"            $completions = @({_ps_array(['--help', '--version', *top_cmds])})",
        "        }",
        "        1 {",
        "            switch ($tokens[0]) {",
        f"                'admin'     {{ $completions = @({_admin_cmds_ps}) }}",
        f"                'app'       {{ $completions = @({_ps_array(app_ns)}) }}",
        "                'configure' { $completions = @('system', 'user') }",
        f"                'develop'   {{ $completions = @({_ps_array(develop_cmds)}) }}",
        f"                'run'       {{ $completions = @({_ps_array(_load_run_commands())}) }}",
        f"                'install'   {{ $completions = @('user', {_ps_array(all_apps)}) }}",
        f"                'reinstall' {{ $completions = @('user', {_ps_array(all_apps)}) }}",
        f"                'sync'      {{ $completions = @({_ps_array(_SYNC_TARGETS)}) }}",
        f"                'uninstall' {{ $completions = @('user', {_ps_array(all_apps)}) }}",
        f"                'system'    {{ $completions = @({_system_cmds_ps}) }}",
        f"                'update'    {{ $completions = @({_ps_array(['koopa', 'system'])}) }}",
        "            }",
        "        }",
        "        2 {",
        "            if ($tokens[0] -eq 'app') {",
        "                switch ($tokens[1]) {",
    ]

    # depth=2: app namespace -> subcommands
    for ns, val in sorted(app_tree.items()):
        if isinstance(val, dict):
            children = sorted(val.keys())
            lines.append(
                f"                    '{ns}' {{ $completions = @({_ps_array(children)}) }}"
            )

    lines += [
        "                }",
        "            } elseif ($tokens[0] -in 'install', 'reinstall', 'uninstall' "
        "-and $tokens[1] -eq 'user') {",
        "                $completions = @('bootstrap')",
        "            } elseif ($tokens[0] -eq 'update' -and $tokens[1] -eq 'system') {",
        f"                $completions = @({_update_system_apps_ps})",
        "            }",
        "        }",
        "        3 {",
        "            if ($tokens[0] -eq 'app') {",
        "                switch ($tokens[1]) {",
    ]

    # depth=3: app namespace -> sub -> sub-subcommands
    for ns, val in sorted(app_tree.items()):
        if not isinstance(val, dict):
            continue
        # Only emit if the sub-namespace has its own dict children.
        deep_subs = {sub: sub_val for sub, sub_val in val.items() if isinstance(sub_val, dict)}
        if not deep_subs:
            continue
        lines.append(f"                    '{ns}' {{")
        lines.append("                        switch ($tokens[2]) {")
        for sub, sub_val in sorted(deep_subs.items()):
            leaves = sorted(sub_val.keys())
            lines.append(
                f"                            '{sub}' {{ $completions = @({_ps_array(leaves)}) }}"
            )
        lines.append("                        }")
        lines.append("                    }")

    lines += [
        "                }",
        "            }",
        "        }",
        "    }",
        "",
        "    # Flag completion: when the current word starts with '-'.",
        "    if ($wordToComplete -like '-*') {",
        "        $path = ($tokens -join '/')",
        "        $flagMap = @{",
    ]
    for path_key in sorted(flag_map):
        flags_str = _ps_array(sorted(flag_map[path_key]))
        lines.append(f"            '{path_key}' = @({flags_str})")
    lines += [
        "        }",
        "        if ($flagMap.ContainsKey($path)) {",
        "            $completions = $flagMap[$path]",
        "        }",
        "    }",
        "",
        '    $completions | Where-Object { $_ -like "$wordToComplete*" } | ForEach-Object {',
        "        [System.Management.Automation.CompletionResult]::new(",
        "            $_, $_, 'ParameterValue', $_)",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Elvish completion generator
# ---------------------------------------------------------------------------


def _generate_elvish_completion(
    app_tree: dict[str, Any],
    develop_cmds: list[str],
    common_apps: list[str],
    linux_apps: list[str],
    macos_apps: list[str],
    flag_map: dict[str, list[str]],
    today: str,
    update_system_apps: list[tuple[str, str | None]],
) -> str:
    """Generate elvish shell completion for koopa.

    Parameters
    ----------
    app_tree : dict[str, Any]
        Nested app command tree (``_APP_TREE``).
    develop_cmds : list[str]
        Sorted ``koopa develop`` subcommand names.
    common_apps : list[str]
        App names installable on every platform.
    linux_apps : list[str]
        App names installable only on Linux.
    macos_apps : list[str]
        App names installable only on macOS.
    flag_map : dict[str, list[str]]
        Mapping of ``"app/..."`` or top-level command path to its flags.
    today : str
        Current date string used in the generated file's header comment.
    update_system_apps : list[tuple[str, str | None]]
        ``(name, platform)`` entries eligible for ``koopa update system``.

    Returns
    -------
    str
        The complete elvish completion script.
    """
    lines: list[str] = []
    app_ns = sorted(app_tree.keys())
    all_apps = sorted(set(common_apps + linux_apps + macos_apps))
    run_cmds = _load_run_commands()
    system_cmds = sorted(e[0] for e in _SYSTEM_COMMANDS)
    admin_cmds = sorted(e[0] for e in _ADMIN_COMMANDS)
    update_system_app_names = sorted({name for name, _plat in update_system_apps})

    lines += [
        "# Koopa elvish completions.",
        f"# @note Updated {today}.",
        "# @note Auto-generated by 'koopa develop generate-completion'.",
        "",
        "use str",
        "",
        "set edit:completion:arg-completer[koopa] = {|@args|",
        "    var n = (count $args)",
        "    var last = $args[-1]",
        "",
        "    # Flag completions.",
        "    if (str:has-prefix $last '-') {",
    ]

    # Build flag lookup per depth path.
    lines.append("        var path = ''")
    lines.append("        if (>= $n 3) {")
    lines.append("            set path = $args[1]")
    lines.append("        }")
    lines.append("        if (>= $n 4) {")
    lines.append("            set path = $path'/'$args[2]")
    lines.append("        }")
    lines.append("        if (>= $n 5) {")
    lines.append("            set path = $path'/'$args[3]")
    lines.append("        }")

    # Emit flag map as elvish conditionals.
    first = True
    for path_key in sorted(flag_map):
        flags = sorted(flag_map[path_key])
        keyword = "if" if first else "} elif"
        lines.append(f"        {keyword} (eq $path '{path_key}') {{")
        lines.append(f"            put {' '.join(flags)}")
        first = False
    if not first:
        lines.append("        }")
    lines += [
        "    } elif (== $n 2) {",
        "        # Top-level subcommands.",
        f"        put --help --version {' '.join(_TOP_CMDS)}",
        "    } elif (== $n 3) {",
        "        # Depth 1: subcommands of top-level.",
    ]

    # Per-top-level-command dispatch at depth 1.
    lines.append("        if (eq $args[1] 'app') {")
    lines.append(f"            put {' '.join(app_ns)}")
    lines.append("        } elif (eq $args[1] 'develop') {")
    lines.append(f"            put {' '.join(develop_cmds)}")
    lines.append("        } elif (eq $args[1] 'run') {")
    lines.append(f"            put {' '.join(run_cmds)}")
    lines.append("        } elif (eq $args[1] 'system') {")
    lines.append(f"            put {' '.join(system_cmds)}")
    lines.append("        } elif (eq $args[1] 'admin') {")
    lines.append(f"            put {' '.join(admin_cmds)}")
    for cmd in ("install", "reinstall", "uninstall"):
        lines.append(f"        }} elif (eq $args[1] '{cmd}') {{")
        lines.append(f"            put user {' '.join(all_apps)}")
    lines.append("        } elif (eq $args[1] 'sync') {")
    lines.append(f"            put {' '.join(_SYNC_TARGETS)}")
    lines.append("        } elif (eq $args[1] 'update') {")
    lines.append("            put koopa system")
    lines.append("        } elif (eq $args[1] 'configure') {")
    lines.append("            put system user")
    lines.append("        }")

    # Depth 2: app namespace subcommands.
    lines += [
        "    } elif (== $n 4) {",
        "        # Depth 2: app namespace subcommands.",
        "        if (eq $args[1] 'app') {",
    ]
    first_ns = True
    for ns in app_ns:
        val = app_tree[ns]
        if isinstance(val, dict):
            children = sorted(val.keys())
            keyword = "if" if first_ns else "} elif"
            lines.append(f"            {keyword} (eq $args[2] '{ns}') {{")
            lines.append(f"                put {' '.join(children)}")
            first_ns = False
    if not first_ns:
        lines.append("            }")
    for cmd in ("install", "reinstall", "uninstall"):
        lines.append(f"        }} elif (eq $args[1] '{cmd}') {{")
        lines.append("            if (eq $args[2] 'user') { put bootstrap }")
    lines.append("        } elif (eq $args[1] 'update') {")
    lines.append("            if (eq $args[2] 'system') {")
    lines.append(f"                put {' '.join(update_system_app_names)}")
    lines.append("            }")
    lines.append("        }")

    # Depth 3: app sub-namespace subcommands (depth 4 in tree).
    lines += [
        "    } elif (== $n 5) {",
        "        # Depth 3: app sub-namespace subcommands.",
        "        if (eq $args[1] 'app') {",
    ]
    depth4 = _collect_app_depth_4(app_tree)
    first_d4 = True
    for (gp, p), leaves in sorted(depth4.items()):
        keyword = "if" if first_d4 else "} elif"
        lines.append(f"            {keyword} (and (eq $args[2] '{gp}') (eq $args[3] '{p}')) {{")
        lines.append(f"                put {' '.join(leaves)}")
        first_d4 = False
    if not first_d4:
        lines.append("            }")
    lines.append("        }")

    lines += [
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Nushell completion generator
# ---------------------------------------------------------------------------


def _generate_nushell_completion(
    app_tree: dict[str, Any],
    develop_cmds: list[str],
    common_apps: list[str],
    linux_apps: list[str],
    macos_apps: list[str],
    flag_map: dict[str, list[str]],
    today: str,
    update_system_apps: list[tuple[str, str | None]],
) -> str:
    """Generate nushell completion for koopa.

    Parameters
    ----------
    app_tree : dict[str, Any]
        Nested app command tree (``_APP_TREE``).
    develop_cmds : list[str]
        Sorted ``koopa develop`` subcommand names.
    common_apps : list[str]
        App names installable on every platform.
    linux_apps : list[str]
        App names installable only on Linux.
    macos_apps : list[str]
        App names installable only on macOS.
    flag_map : dict[str, list[str]]
        Mapping of ``"app/..."`` or top-level command path to its flags.
    today : str
        Current date string used in the generated file's header comment.
    update_system_apps : list[tuple[str, str | None]]
        ``(name, platform)`` entries eligible for ``koopa update system``.

    Returns
    -------
    str
        The complete nushell completion script.
    """
    lines: list[str] = []
    app_ns = sorted(app_tree.keys())
    all_apps = sorted(set(common_apps + linux_apps + macos_apps))
    run_cmds = _load_run_commands()
    system_cmds = sorted(e[0] for e in _SYSTEM_COMMANDS)
    admin_cmds = sorted(e[0] for e in _ADMIN_COMMANDS)
    update_system_app_names = sorted({name for name, _plat in update_system_apps})

    lines += [
        "# Koopa nushell completions.",
        f"# @note Updated {today}.",
        "# @note Auto-generated by 'koopa develop generate-completion'.",
        "",
    ]

    # Completer functions.
    _nu_completer(lines, "koopa_app_names", all_apps)
    _nu_completer(lines, "koopa_user_apps", ["bootstrap"])
    _nu_completer(lines, "koopa_app_namespaces", app_ns)
    _nu_completer(lines, "koopa_develop_cmds", develop_cmds)
    _nu_completer(lines, "koopa_run_cmds", run_cmds)
    _nu_completer(lines, "koopa_system_cmds", system_cmds)
    _nu_completer(lines, "koopa_admin_cmds", admin_cmds)
    _nu_completer(lines, "koopa_update_modes", ["koopa", "system"])
    _nu_completer(lines, "koopa_update_system_apps", update_system_app_names)
    _nu_completer(lines, "koopa_sync_targets", _SYNC_TARGETS)
    _nu_completer(lines, "koopa_configure_modes", ["system", "user"])

    # Per-namespace completers for app sub-tree.
    for ns in app_ns:
        val = app_tree[ns]
        if isinstance(val, dict):
            children = sorted(val.keys())
            fn_name = f"koopa_app_{ns.replace('-', '_')}_cmds"
            _nu_completer(lines, fn_name, children)
            # Depth 3: sub-namespace completers.
            for sub, sub_val in sorted(val.items()):
                if isinstance(sub_val, dict):
                    leaves = sorted(cast(dict[str, Any], sub_val).keys())
                    sub_fn = f"koopa_app_{ns.replace('-', '_')}_{str(sub).replace('-', '_')}_cmds"
                    _nu_completer(lines, sub_fn, leaves)

    # Top-level extern.
    lines += [
        "# Top-level command.",
        'extern "koopa" [',
        "    --help",
        "    --version",
        "    ...args",
        "]",
        "",
    ]

    # install/reinstall/uninstall externs.
    for cmd in ("install", "reinstall", "uninstall"):
        cmd_flags = sorted(flag_map.get(cmd, []))
        lines.append(f'extern "koopa {cmd}" [')
        for f in cmd_flags:
            lines.append(f"    {f}")
        lines.append("    app_name: string@koopa_app_names")
        lines.append("]")
        lines.append("")
        lines.append(f'extern "koopa {cmd} user" [')
        for f in cmd_flags:
            lines.append(f"    {f}")
        lines.append("    app_name: string@koopa_user_apps")
        lines.append("]")
        lines.append("")

    # sync extern.
    sync_flags = sorted(flag_map.get("sync", []))
    lines.append('extern "koopa sync" [')
    for f in sync_flags:
        lines.append(f"    {f}")
    lines.append("    target: string@koopa_sync_targets")
    lines.append("]")
    lines.append("")

    # update extern.
    update_flags = sorted(flag_map.get("update", []))
    lines.append('extern "koopa update" [')
    for f in update_flags:
        lines.append(f"    {f}")
    lines.append("    mode: string@koopa_update_modes")
    lines.append("    ...app: string@koopa_update_system_apps")
    lines.append("]")
    lines.append("")

    # configure extern.
    lines += [
        'extern "koopa configure" [',
        "    mode: string@koopa_configure_modes",
        "]",
        "",
    ]

    # develop extern.
    dev_flags_all: list[str] = []
    for key, flags in sorted(flag_map.items()):
        if key.startswith("develop/"):
            dev_flags_all.extend(flags)
    lines.append('extern "koopa develop" [')
    lines.append("    cmd: string@koopa_develop_cmds")
    lines.append("]")
    lines.append("")

    # Per-develop-command externs with flags.
    for cmd in develop_cmds:
        flags = flag_map.get(f"develop/{cmd}", [])
        if flags:
            lines.append(f'extern "koopa develop {cmd}" [')
            for f in sorted(flags):
                lines.append(f"    {f}")
            lines.append("]")
            lines.append("")

    # run extern.
    lines += [
        'extern "koopa run" [',
        "    cmd: string@koopa_run_cmds",
        "]",
        "",
    ]

    # system extern.
    lines += [
        'extern "koopa system" [',
        "    cmd: string@koopa_system_cmds",
        "]",
        "",
    ]

    # admin extern.
    lines += [
        'extern "koopa admin" [',
        "    cmd: string@koopa_admin_cmds",
        "]",
        "",
    ]

    # app extern (top-level namespace).
    lines += [
        'extern "koopa app" [',
        "    namespace: string@koopa_app_namespaces",
        "]",
        "",
    ]

    # Per-namespace app externs.
    for ns in app_ns:
        val = app_tree[ns]
        if isinstance(val, dict):
            fn_name = f"koopa_app_{ns.replace('-', '_')}_cmds"
            lines.append(f'extern "koopa app {ns}" [')
            lines.append(f"    cmd: string@{fn_name}")
            lines.append("]")
            lines.append("")
            # Sub-namespace externs.
            for sub, sub_val in sorted(val.items()):
                if isinstance(sub_val, dict):
                    sub_fn = f"koopa_app_{ns.replace('-', '_')}_{str(sub).replace('-', '_')}_cmds"
                    lines.append(f'extern "koopa app {ns} {sub}" [')
                    lines.append(f"    cmd: string@{sub_fn}")
                    lines.append("]")
                    lines.append("")

    return "\n".join(lines)


def _nu_completer(lines: list[str], name: str, items: list[str]) -> None:
    """Emit a nushell completer function.

    Parameters
    ----------
    lines : list[str]
        Output line buffer; appended to in place with the generated
        ``def <name> [] { [...] }`` completer function.
    name : str
        Name of the nushell completer function to define.
    items : list[str]
        Values the completer function returns as candidates.
    """
    items_str = ", ".join(f'"{item}"' for item in items)
    lines.append(f"def {name} [] {{ [{items_str}] }}")
    lines.append("")


def _generate_lig_completion(
    app_tree: dict[str, Any],
    develop_cmds: list[str],
    flag_map: dict[str, list[str]],
) -> str:
    """Generate a Lig spec from the same command sources as shell completions.

    Parameters
    ----------
    app_tree : dict[str, Any]
        Nested app command tree.
    develop_cmds : list[str]
        Developer subcommand names.
    flag_map : dict[str, list[str]]
        Mapping of command paths to flags.

    Returns
    -------
    str
        JSON-formatted Lig completion spec.
    """
    import argparse

    from koopa.cli_docs import DEVELOP_DESCRIPTIONS, TOP_COMMANDS
    from koopa.cli_main import _build_parser

    def tree_entries(tree: dict[str, Any], path: str) -> list[dict[str, Any]]:
        entries = []
        for name, value in sorted(tree.items()):
            key = f"{path}/{name}"
            entry: dict[str, Any] = {"name": name}
            if isinstance(value, dict):
                entry["subcommands"] = tree_entries(value, key)
            entry["options"] = [{"name": flag} for flag in sorted(set(flag_map.get(key, [])))]
            entries.append(entry)
        return entries

    parser = _build_parser()
    subparsers = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    descriptions = {name: desc for name, _, desc in TOP_COMMANDS}
    commands: list[dict[str, Any]] = []
    for name, subparser in subparsers.choices.items():
        entry: dict[str, Any] = {"name": name, "description": descriptions.get(name, "")}
        options: list[dict[str, Any]] = []
        for action in subparser._actions:
            if not action.option_strings:
                continue
            option: dict[str, Any] = {"name": action.option_strings}
            if action.help and action.help != argparse.SUPPRESS:
                option["description"] = action.help
            if action.nargs != 0:
                option["args"] = {"name": action.metavar or action.dest}
            options.append(option)
        entry["options"] = options
        if name == "develop":
            entry["subcommands"] = [
                {
                    "name": cmd,
                    "description": DEVELOP_DESCRIPTIONS.get(cmd, ""),
                    "options": [
                        {"name": flag} for flag in sorted(set(flag_map.get(f"develop/{cmd}", [])))
                    ],
                }
                for cmd in develop_cmds
            ]
        elif name == "app":
            entry["subcommands"] = tree_entries(app_tree, "app")
        elif name == "run":
            entry["subcommands"] = [{"name": cmd} for cmd in _load_run_commands()]
        elif name in ("system", "admin"):
            source = _SYSTEM_COMMANDS if name == "system" else _ADMIN_COMMANDS
            entry["subcommands"] = [{"name": cmd} for cmd, _ in sorted(source)]
        elif name in ("install", "reinstall", "uninstall"):
            entry["subcommands"] = [
                {"name": "user", "args": {"name": "app", "suggestions": ["bootstrap"]}}
            ]
            entry["args"] = {
                "name": "app",
                "isVariadic": True,
                "generators": {"script": ["koopa", "list", "--all"]},
            }
        elif name == "configure":
            system_apps, user_apps = _get_configure_apps()
            entry["subcommands"] = [
                {
                    "name": mode,
                    "args": {
                        "name": "app",
                        "isVariadic": True,
                        "suggestions": sorted({app for app, _ in apps}),
                    },
                }
                for mode, apps in (("system", system_apps), ("user", user_apps))
            ]
        elif name == "update":
            update_apps = _get_installer_mode_apps()["update-system"]
            entry["subcommands"] = [
                {"name": "koopa"},
                {
                    "name": "system",
                    "args": {
                        "name": "app",
                        "isVariadic": True,
                        "suggestions": sorted({app for app, _ in update_apps}),
                    },
                },
            ]
        elif name == "sync":
            entry["args"] = {"name": "target", "suggestions": _SYNC_TARGETS}
        commands.append(entry)
    return (
        json.dumps(
            {
                "name": "koopa",
                "description": "Shell bootloader for data science.",
                "options": [
                    {"name": ["-h", "--help"], "description": "Show help."},
                    {"name": ["-V", "-v", "--version"], "description": "Show version."},
                ],
                "subcommands": commands,
            },
            indent=2,
        )
        + "\n"
    )


# ---------------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------------


def generate_completion() -> None:  # noqa: PLR0915
    """Generate the ``koopa.sh`` bash completion file."""
    from koopa.prefix import koopa_prefix

    src_dir = os.path.join(koopa_prefix(), "lang", "python", "src", "koopa")
    cli_app_path = os.path.join(src_dir, "cli_app.py")
    cli_develop_path = os.path.join(src_dir, "cli_develop.py")

    app_tree = _load_app_tree()
    develop_cmds = _load_develop_commands()
    common_apps, linux_apps, macos_apps = _load_app_names()

    app_handler_flags = _extract_handler_flags(cli_app_path)
    dev_handler_flags = _extract_handler_flags(cli_develop_path)
    app_key_to_func = _extract_handler_key_to_func(cli_app_path)
    dev_key_to_func = _extract_handler_key_to_func(cli_develop_path)

    flag_map = _build_flag_map(app_tree, app_key_to_func, app_handler_flags)
    for dev_key, dev_func in dev_key_to_func.items():
        flags = dev_handler_flags.get(dev_func, [])
        if flags:
            flag_map[f"develop/{dev_key}"] = ["--help", *flags]
    flag_map.update(_get_main_command_flags())

    installer_modes = _get_installer_mode_apps()
    private_apps = _get_private_apps()
    configure_system, configure_user = _get_configure_apps()

    today = date.today().strftime("%Y-%m-%d")
    i2 = _I * 2
    i3 = _I * 3
    i4 = _I * 4
    i5 = _I * 5
    i6 = _I * 6

    lines: list[str] = []

    # -- Header ---------------------------------------------------------------
    lines.append("#!/usr/bin/env bash")
    lines.append("# shellcheck disable=SC2207")
    lines.append("")
    lines.append("_koopa_complete() {")
    lines.append(f'{_I}# """')
    lines.append(f"{_I}# Bash/Zsh TAB completion for primary 'koopa' program.")
    lines.append(f"{_I}# @note Updated {today}.")
    lines.append(f"{_I}# @note Auto-generated by 'koopa develop generate-completion'.")
    lines.append(f'{_I}# """')
    lines.append(f"{_I}local args")
    lines.append(f"{_I}COMPREPLY=()")

    # -- Flags associative array ----------------------------------------------
    lines.append(f"{_I}local -A _flags")
    lines.append(f"{_I}_flags=(")
    for path_key in sorted(flag_map):
        flags_str = " ".join(flag_map[path_key])
        lines.append(f"{i2}['{path_key}']='{flags_str}'")
    lines.append(f"{_I})")

    # -- COMP_CWORD case ------------------------------------------------------
    lines.append(f'{_I}case "${{COMP_CWORD:-}}" in')

    # ---- COMP_CWORD=1: top-level -------------------------------------------
    lines.append(f"{i2}'1')")
    lines.extend(
        _emit_args_array(
            [
                "--help",
                "--version",
                "admin",
                "app",
                "configure",
                "develop",
                "install",
                "list",
                "reinstall",
                "run",
                "system",
                "uninstall",
                "update",
            ],
            i3,
        )
    )
    lines.append(f"{i3};;")

    # ---- COMP_CWORD=2 ------------------------------------------------------
    lines.append(f"{i2}'2')")
    lines.append(f'{i3}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')

    # app
    app_top = _collect_app_depth_2(app_tree)
    lines.extend(
        _emit_case_entry(
            "'app')",
            _emit_args_array(app_top, i5),
            i4,
        )
    )

    # configure
    lines.extend(
        _emit_case_entry(
            "'configure')",
            [f"{i5}args+=('system' 'user')"],
            i4,
        )
    )

    # develop
    lines.extend(
        _emit_case_entry(
            "'develop')",
            _emit_args_array(develop_cmds, i5),
            i4,
        )
    )

    # run
    run_cmds = _load_run_commands()
    lines.extend(
        _emit_case_entry(
            "'run')",
            _emit_args_array(run_cmds, i5),
            i4,
        )
    )

    # install | reinstall | uninstall
    install_body: list[str] = []
    install_body.extend(_emit_args_array(common_apps, i5))
    if linux_apps:
        install_body.append(f"{i5}if _koopa_is_linux")
        install_body.append(f"{i5}then")
        install_body.extend(_emit_args_array(linux_apps, i6))
        install_body.append(f"{i5}fi")
    if macos_apps:
        install_body.append(f"{i5}if _koopa_is_macos")
        install_body.append(f"{i5}then")
        install_body.extend(_emit_args_array(macos_apps, i6))
        install_body.append(f"{i5}fi")
    install_body.append(f'{i5}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')
    install_body.append(f"{i6}'install' | \\")
    install_body.append(f"{i6}'uninstall')")
    install_body.append(f"{i6}{_I}args+=('system' 'user')")
    install_body.append(f"{i6}{_I};;")
    install_body.append(f"{i6}'reinstall')")
    install_body.append(f"{i6}{_I}args+=('user' '--all-revdeps' '--no-revdeps' '--only-revdeps')")
    install_body.append(f"{i6}{_I};;")
    install_body.append(f"{i5}esac")
    lines.extend(
        _emit_case_entry(
            "'install' | \\",
            [f"{i4}'reinstall' | \\", f"{i4}'uninstall')", *install_body],
            i4,
        )
    )

    # admin
    lines.extend(
        _emit_case_entry(
            "'admin')",
            _emit_platform_block(_ADMIN_COMMANDS, i5),
            i4,
        )
    )

    # system
    lines.extend(
        _emit_case_entry(
            "'system')",
            _emit_platform_block(_SYSTEM_COMMANDS, i5),
            i4,
        )
    )

    # update
    update_items = ["koopa", "system"]
    update_items_str = " ".join(f"'{x}'" for x in update_items)
    lines.extend(
        _emit_case_entry(
            "'update')",
            [f"{i5}args+=({update_items_str})"],
            i4,
        )
    )

    # sync
    sync_items_str = " ".join(f"'{x}'" for x in _SYNC_TARGETS)
    lines.extend(
        _emit_case_entry(
            "'sync')",
            [f"{i5}args+=({sync_items_str})"],
            i4,
        )
    )

    # wildcard
    lines.append(f"{i4}*)")
    lines.append(f"{i5};;")
    lines.append(f"{i3}esac")
    lines.append(f"{i3};;")

    # ---- COMP_CWORD=3 ------------------------------------------------------
    lines.append(f"{i2}'3')")
    lines.append(f'{i3}case "${{COMP_WORDS[COMP_CWORD-2]}}" in')

    # configure
    lines.append(f"{i4}'configure')")
    lines.append(f'{i5}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')
    lines.extend(
        _emit_case_entry(
            "'system')",
            _emit_platform_block(configure_system, i6 + _I),
            i6,
        )
    )
    lines.extend(
        _emit_case_entry(
            "'user')",
            _emit_platform_block(configure_user, i6 + _I),
            i6,
        )
    )
    lines.append(f"{i6}esac")
    lines.append(f"{i4};;")

    # install | reinstall | uninstall
    lines.append(f"{i4}'reinstall')")
    lines.append(f'{i5}if [[ "${{COMP_WORDS[2]}}" == user ]]')
    lines.append(f"{i5}then")
    lines.append(f"{i6}args+=('bootstrap')")
    lines.append(f"{i5}fi")
    lines.append(f"{i5};;")
    lines.append(f"{i4}'install' | \\")
    lines.append(f"{i4}'uninstall')")
    lines.append(f'{i5}case "${{COMP_WORDS[COMP_CWORD-2]}}" in')
    lines.append(f"{i6}'install')")
    lines.append(f'{i6}{_I}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')
    lines.extend(
        _emit_case_entry(
            "'system')",
            _emit_platform_block(installer_modes["system-install"], i6 + _I * 3 + _I),
            i6 + _I * 3,
        )
    )
    lines.append(f"{i6}{_I}{_I}esac")
    lines.append(f"{i6}{_I};;")
    lines.append(f"{i5}esac")

    lines.append(f'{i5}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')
    lines.extend(
        _emit_case_entry(
            "'private')",
            _emit_platform_block(private_apps, i6 + _I),
            i6,
        )
    )
    lines.extend(
        _emit_case_entry(
            "'system')",
            _emit_platform_block(installer_modes["system"], i6 + _I),
            i6,
        )
    )
    lines.extend(_emit_case_entry("'user')", [f"{i6}{_I}args+=('bootstrap')"], i6))
    lines.append(f"{i6}esac")
    lines.append(f"{i6};;")

    # update
    lines.append(f"{i4}'update')")
    lines.append(f'{i5}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')
    lines.extend(
        _emit_case_entry(
            "'system')",
            _emit_platform_block(installer_modes["update-system"], i6 + _I),
            i6,
        )
    )
    lines.append(f"{i6}esac")
    lines.append(f"{i6};;")

    # system
    lines.append(f"{i4}'system')")
    lines.append(f'{i5}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')
    lines.extend(
        _emit_case_entry(
            "'list')",
            _emit_platform_block(_SYSTEM_LIST, i6 + _I),
            i6,
        )
    )
    lines.append(f"{i6}esac")
    lines.append(f"{i6};;")

    # app at depth 3
    lines.append(f"{i4}'app')")
    lines.append(f'{i5}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')
    app_d3 = _collect_app_depth_3(app_tree)
    for parent, children in sorted(app_d3.items()):
        # Check if multiple parents share the same children set.
        lines.extend(
            _emit_case_entry(
                f"'{parent}')",
                _emit_args_array(children, i6 + _I),
                i6,
            )
        )
    # Also emit leaf-only parents that have string values (no sub-levels
    # but are themselves a category like 'rnaeditingindexer').
    for key, value in sorted(app_tree.items()):
        if isinstance(value, str) and key not in app_d3:
            pass
    lines.append(f"{i5}esac")
    lines.append(f"{i5};;")

    lines.append(f"{i3}esac")
    lines.append(f"{i3};;")

    # ---- COMP_CWORD=4 ------------------------------------------------------
    lines.append(f"{i2}'4')")
    lines.append(f'{i3}case "${{COMP_WORDS[COMP_CWORD-3]}}" in')
    lines.append(f"{i4}'app')")
    lines.append(f'{i5}case "${{COMP_WORDS[COMP_CWORD-2]}}" in')
    app_d4 = _collect_app_depth_4(app_tree)
    # Group by grandparent where children are the same.
    gp_groups: dict[str, dict[str, list[str]]] = {}
    for (gp, parent), children in sorted(app_d4.items()):
        if gp not in gp_groups:
            gp_groups[gp] = {}
        gp_groups[gp][parent] = children
    for gp in sorted(gp_groups):
        lines.append(f"{i6}'{gp}')")
        lines.append(f'{i6}{_I}case "${{COMP_WORDS[COMP_CWORD-1]}}" in')
        for parent, children in sorted(gp_groups[gp].items()):
            lines.extend(
                _emit_case_entry(
                    f"'{parent}')",
                    _emit_args_array(children, i6 + _I * 3),
                    i6 + _I * 2,
                )
            )
        lines.append(f"{i6}{_I}esac")
        lines.append(f"{i6}{_I};;")
    lines.append(f"{i5}esac")
    lines.append(f"{i5};;")
    lines.append(f"{i3}esac")
    lines.append(f"{i3};;")

    # Close COMP_CWORD case.
    lines.append(f"{_I}esac")

    # -- Flag completion block ------------------------------------------------
    lines.append(f"{_I}# Flag completion: when the current word starts with '-', or when no")
    lines.append(f"{_I}# subcommand candidates were found (leaf command), look up flags.")
    lines.append(f'{_I}if [[ "${{COMP_WORDS[COMP_CWORD]}}" == -* ]] || [[ -z "${{args[*]}}" ]]')
    lines.append(f"{_I}then")
    lines.append(f"{i2}local _path=''")
    lines.append(f"{i2}local _i")
    lines.append(f"{i2}for (( _i=1; _i < COMP_CWORD; _i++ ))")
    lines.append(f"{i2}do")
    lines.append(f'{i3}case "${{COMP_WORDS[_i]}}" in')
    lines.append(f"{i4}--*)")
    lines.append(f"{i5};;")
    lines.append(f"{i4}*)")
    lines.append(f'{i5}if [[ -z "$_path" ]]')
    lines.append(f"{i5}then")
    lines.append(f'{i6}_path="${{COMP_WORDS[_i]}}"')
    lines.append(f"{i5}else")
    lines.append(f'{i6}_path="${{_path}}/${{COMP_WORDS[_i]}}"')
    lines.append(f"{i5}fi")
    lines.append(f"{i5};;")
    lines.append(f"{i3}esac")
    lines.append(f"{i2}done")
    lines.append(f'{i2}local _try_path="$_path"')
    lines.append(f'{i2}while [[ -n "$_try_path" ]]')
    lines.append(f"{i2}do")
    lines.append(f'{i3}if [[ -n "${{_flags[$_try_path]+x}}" ]]')
    lines.append(f"{i3}then")
    lines.append(f'{i4}local _available="${{_flags[$_try_path]}}"')
    lines.append(f"{i4}for (( _i=1; _i < COMP_CWORD; _i++ ))")
    lines.append(f"{i4}do")
    lines.append(f'{i5}if [[ "${{COMP_WORDS[_i]}}" == --* ]]')
    lines.append(f"{i5}then")
    lines.append(f'{i6}_available="${{_available//${{COMP_WORDS[_i]}}/}}"')
    lines.append(f"{i5}fi")
    lines.append(f"{i4}done")
    lines.append(f"{i4}# shellcheck disable=SC2086")
    lines.append(f"{i4}args+=($_available)")
    lines.append(f"{i4}break")
    lines.append(f"{i3}fi")
    lines.append(f'{i3}local _prev="$_try_path"')
    lines.append(f'{i3}_try_path="${{_try_path%/*}}"')
    lines.append(f'{i3}[[ "$_try_path" == "$_prev" ]] && break')
    lines.append(f"{i2}done")
    lines.append(f"{_I}fi")

    # -- Footer ---------------------------------------------------------------
    lines.append("    # Quoting inside the array doesn't work for Bash, but does for Zsh.")
    lines.append('    COMPREPLY=($(compgen -W "${args[*]}" -- "${COMP_WORDS[COMP_CWORD]}"))')
    lines.append(f"{_I}return 0")
    lines.append("}")
    lines.append("")
    lines.append("complete -F _koopa_complete koopa")
    lines.append("")

    content = "\n".join(lines)

    # Write bash completion to the central bash-completion directory.
    bash_path = os.path.join(koopa_prefix(), "share", "bash-completion", "completions", "koopa")
    os.makedirs(os.path.dirname(bash_path), exist_ok=True)
    with open(bash_path, "w") as f:
        f.write(content)

    # Write fish completion.
    fish_content = _generate_fish_completion(
        app_tree,
        develop_cmds,
        common_apps,
        linux_apps,
        macos_apps,
        flag_map,
        today,
        installer_modes["update-system"],
    )
    fish_path = os.path.join(koopa_prefix(), "share", "fish", "vendor_completions.d", "koopa.fish")
    os.makedirs(os.path.dirname(fish_path), exist_ok=True)
    with open(fish_path, "w") as f:
        f.write(fish_content)

    # Write zsh native completion.
    zsh_content = _generate_zsh_completion(
        app_tree,
        develop_cmds,
        common_apps,
        linux_apps,
        macos_apps,
        flag_map,
        today,
        installer_modes["update-system"],
    )
    zsh_path = os.path.join(koopa_prefix(), "share", "zsh", "site-functions", "_koopa")
    os.makedirs(os.path.dirname(zsh_path), exist_ok=True)
    with open(zsh_path, "w") as f:
        f.write(zsh_content)

    # Write PowerShell completion.
    ps_content = _generate_powershell_completion(
        app_tree,
        develop_cmds,
        common_apps,
        linux_apps,
        macos_apps,
        flag_map,
        today,
        installer_modes["update-system"],
    )
    ps_path = os.path.join(koopa_prefix(), "share", "powershell", "completions", "koopa.ps1")
    os.makedirs(os.path.dirname(ps_path), exist_ok=True)
    with open(ps_path, "w") as f:
        f.write(ps_content)

    # Write elvish completion.
    elvish_content = _generate_elvish_completion(
        app_tree,
        develop_cmds,
        common_apps,
        linux_apps,
        macos_apps,
        flag_map,
        today,
        installer_modes["update-system"],
    )
    elvish_path = os.path.join(koopa_prefix(), "share", "elvish", "completions", "koopa.elv")
    os.makedirs(os.path.dirname(elvish_path), exist_ok=True)
    with open(elvish_path, "w") as f:
        f.write(elvish_content)

    # Write nushell completion.
    nushell_content = _generate_nushell_completion(
        app_tree,
        develop_cmds,
        common_apps,
        linux_apps,
        macos_apps,
        flag_map,
        today,
        installer_modes["update-system"],
    )
    nushell_path = os.path.join(koopa_prefix(), "share", "nushell", "completions", "koopa.nu")
    os.makedirs(os.path.dirname(nushell_path), exist_ok=True)
    with open(nushell_path, "w") as f:
        f.write(nushell_content)

    lig_path = os.path.join(koopa_prefix(), "etc", "koopa", "lig", "koopa.json")
    os.makedirs(os.path.dirname(lig_path), exist_ok=True)
    with open(lig_path, "w") as f:
        f.write(_generate_lig_completion(app_tree, develop_cmds, flag_map))

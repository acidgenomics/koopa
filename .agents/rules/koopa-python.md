---
paths:
  - "**/*.py"
  - "**/pyproject.toml"
trigger: glob
globs: "**/*.py, **/pyproject.toml"
---

# koopa Python Conventions

These are koopa-specific rules. Generic Python style (PEP 8, type hints) is
covered by the user-global `~/.agents/rules/dotfiles-python.md`.

## subprocess

Always `subprocess.run(..., check=True)`. Never `check=False`: ruff warns
`PLW1510`. The correct fix is always `check=True`, not `check=False` and not
suppressing the warning.

Linux `ldd` can exit 1 for static ELF executables; accept only recognized
static-binary diagnostics, not every nonzero exit from an ELF file.

## Exception handlers

Do not list `TimeoutError` alongside `OSError` in an exception tuple:
`TimeoutError` is an `OSError` subclass, so pyrefly flags it as unreachable.

## Sudo checks

`koopa.system.has_sudo()` is the single function for checking passwordless sudo.
Do not add new helpers (`_has_sudo`, `can_sudo`, `check_sudo`, etc.); import and
reuse `has_sudo` from `koopa.system`.

## Python-version floor vs. runtime version

`[tool.ruff] target-version` (currently `py314`) is separate from
`requires-python` (currently `3.15`) and `tool.pyright.pythonVersion` (currently
`3.14`). Older updaters can load new source before switching interpreters:
v0.42.0's Git `koopa update koopa` restarts on the outgoing Python after
pulling. Source on that path must remain parseable and importable by the
outgoing interpreter. The rolling-release policy does not guarantee upgrades
from older Python 3.12 installations. A bridge release alone does not protect
hosts that skip it: released Git clients pull the branch tip. Reassess the
supported outgoing floor before raising it again.

Ruff's target does not prove import-time compatibility. Import every module
under the floor interpreter as well:

```sh
PYTHONPATH=lang/python/src <floor-python> -c "
import importlib, pkgutil, koopa
for m in pkgutil.walk_packages(koopa.__path__, prefix='koopa.'):
    importlib.import_module(m.name)
"
```

## Dev tools

Tools like `ruff`, `ty`, `pyright`, `pyrefly`, `pytest`, `numpydoc` are
standalone koopa apps installed to PATH, NOT dependencies in `.venv` or
`[project.optional-dependencies]`. Never suggest adding them via
`uv pip install` into the venv.

## XDG base directories

Use `from koopa.xdg import xdg_config_home, xdg_data_home`; never hardcode
`~/.config` or `~/.local/share`. In standalone scripts (no koopa import):

```python
xdg_config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
```

## CLI dispatch tiers

koopa has three tiers; pick the lightest one that fits:

| Tier                | Invocation                 | Register in                                                                                         | When to use                                                                 |
| ------------------- | -------------------------- | --------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `koopa run X`       | `koopa run reset-terminal` | `cli_bin.py:_HANDLERS`                                                                              | Self-contained utility; no group needed; auto-discovered by completions     |
| `koopa system X`    | `koopa system info`        | `cli_system.py:handle_system`                                                                       | System-info / admin ops that don't fit the install/configure/develop groups |
| Top-level `koopa X` | `koopa install`            | `cli_main.py:_build_parser` + `handlers` dict + `_TOP_CMDS` in 8 places in `generate_completion.py` | Major lifecycle commands only; adding one is invasive                       |

Default to `koopa run` for new utilities: zero parser changes, completion
auto-discovers via `_load_run_commands()` reading `_HANDLERS.keys()`.

## CLI completions

Adding, renaming, or removing a CLI command in `cli_*.py` requires running
`koopa develop generate-completion` afterward; completions are generated, not
hand-maintained.

## Color-mode apply paths

`configurers/dotfiles.py`, `configurers/color_mode.py`, `opt/dotfiles/install`:

- Derive `KOOPA_COLOR_MODE` from `os_appearance_mode()` at apply time, never
  from `os.environ` (session env is stale in long-running processes).
- Re-apply all trees in order: main → work → private. Each non-main tree needs
  its own `--config=<prefix>/chezmoi.toml` when that file exists: the work tree
  sets a non-default `persistentState` (and age encryption), so omitting
  `--config` reads the wrong state DB. `color_mode.py` applies each tree
  independently (own discovery, own `chezmoi managed` probe, own `--config`); it
  never delegates to `dotfiles.py`'s `main()` and never invokes any tree's
  `install` script.
- A discovered `chezmoi apply` target must be filtered against
  `_chezmoi_managed()` output, never `os.path.exists()`. `chezmoi apply` aborts
  entirely if any one target argument is unmanaged: one
  `.chezmoiignore`'d-but-on-disk file blocks every other target in the same
  call. In a multi-tree apply, warn about a dropped target only once no tree has
  claimed it; a target one tree drops may be legitimately managed by a later
  tree.

See skill `koopa-color-mode` for full context.

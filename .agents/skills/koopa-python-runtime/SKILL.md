---
name: koopa-python-runtime
description: >-
  Use when upgrading koopa's Python runtime, running bump-python-runtime,
  testing a new Python minor, or migrating its bootstrap and venv.
---

# Koopa Python Runtime Migration

The koopa runtime pin in `.python-version` is separate from the generic `python`
alias and from registry app defaults. An approved runtime upgrade does not
authorize an early alias promotion. For example, 3.14 -> 3.15 can proceed while
the alias remains on 3.14 until its January cooldown ends. See
`koopa-app-registry` for registry entries and alias promotion policy.

1. Add and install the next `python3.X` registry entry first. Verify the stable
   source release, the installed target interpreter, and the availability of its
   python-build-standalone build. The separate bootstrap uv pin has a three-day
   cooldown from the registry entry's `date`.
2. Review Python's official What's New/porting guidance and validate koopa and
   its runtime dependencies on both the outgoing and target interpreters. The
   outgoing interpreter must still import the source and execute the update
   path; do not raise the Ruff syntax floor or type-checker targets to the new
   runtime just because the runtime pin changes. v0.42.0's Git `koopa update
   koopa` restarts on the outgoing Python after pulling new source. A bridge
   release alone cannot protect a host that skips it and pulls a later branch
   tip. The rolling-release policy currently excludes Python 3.12-era hosts;
   reassess the supported outgoing floor before dropping compatibility.
3. Run `koopa develop bump-python-runtime 3.16`, substituting the next minor. It
   requires the next minor, a stable registry version, an installed
   `bin/python3.X`, `uv`, and an elapsed bootstrap uv cooldown. It updates
   `.python-version`, both Python pins in `bootstrap.sh`, the bootstrap
   revision, the Python classifier, the plugin hook Python pin and Ruff target,
   the installation requirements in README and docs, and runs `uv lock`. It
   preserves the core compatibility floor, type-checker targets, app registry
   and generic alias. It does not update the live
   bootstrap or venv. If locking fails, it restores its edited files and the
   previous lockfile; `uv.lock` may be locally Git-ignored.
4. Review the diff and verify that the Python requirements in `README.md` and
   `docs/installation.md` both match `.python-version` before release. Run the
   focused migration tests and quality gate, and test both interpreters.
   `bin/pytest` is a standalone app with its own interpreter:
   invoking it directly does not test the target interpreter. The procedure in
   `docs/installation.md` runs the target interpreter with pytest's installed
   site-packages via `PYTHONPATH`; this is provisional if native plugins or
   extensions are incompatible. Do not install pytest into koopa's venv. Report
   pre-existing failures separately rather than hiding them or claiming a clean
   suite.
5. Before release, ensure the outgoing versioned Python app remains available
   while old plugin copies may still run after bootstrap is rebuilt. Ensure the
   bootstrap source tarball is present in the source
   mirror. Publish through the normal release workflow; hosts migrate through
   `koopa update`, which rebuilds bootstrap and restarts before recreating the
   venv. A local live migration changes shared installation state: use the
   normal locked updater and verify bootstrap, venv and CLI afterwards; don't
   run a Git pull over unrelated worktree changes.

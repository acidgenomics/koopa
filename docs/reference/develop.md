# koopa develop

Develop commands require `KOOPA_DEVELOP=1` in the environment or the active koopa checkout's gitignored `.env`. A nonempty environment value takes precedence; only `1` enables the commands. This is separate from `KOOPA_BUILDER` and is an accidental-use guard, not a security boundary.

Enable it on development hosts and in CI. The checkout's pre-push quality gate also requires the opt-in. Group help and completions remain available everywhere; supported subcommands also accept an exact `--help` or `-h` without enabling development mode. The legacy `koopa system switch-to-develop` alias is also restricted.

(koopa-develop-activation-fork-audit)=
## `develop activation-fork-audit`

Static analysis of subprocess forks in the shell activation path.

- `--threshold-bash`
- `--threshold-zsh`
- `--verbose`

(koopa-develop-activation-speed-test)=
## `develop activation-speed-test`

Measure shell activation time and check against thresholds.

- `--runs`
- `--shells`
- `--threshold-bash`
- `--threshold-fish`
- `--threshold-zsh`
- `--verbose`

(koopa-develop-app-deps)=
## `develop app-deps name`

List the dependencies of an app.

(koopa-develop-app-revdeps)=
## `develop app-revdeps name [--all]`

List the reverse dependencies of an app.

- `--all`

(koopa-develop-audit-python)=
## `develop audit-python --output file | --replay file [--python interpreter] [--app name]`

Review Python wheel resolution on the native platform and capture or replay evidence.

- `--registry`
- `--python`
- `--output`
- `--app`
- `--replay`

(koopa-develop-audit-src-mirror)=
## `develop audit-src-mirror`

Audit S3 source mirror for missing or stale tarballs.

(koopa-develop-bump-bootstrap)=
## `develop bump-bootstrap`

Bump the bootstrap version, marking existing bootstraps as stale.

(koopa-develop-bump-python-runtime)=
## `develop bump-python-runtime version`

Prepare a Python runtime minor-version migration, including the plugin hook interpreter pin and Ruff target. Keep the outgoing versioned Python app installed while older plugin copies may still be running.

(koopa-develop-bump-revision)=
## `develop bump-revision name...`

Bump the revision of one or more apps in app.json.

(koopa-develop-bump-venv-version)=
## `develop bump-venv-version`

Bump the Python venv version.

(koopa-develop-cache-functions)=
## `develop cache-functions`

Regenerate the cached Bash function library.

(koopa-develop-check)=
## `develop check`

Run the full quality gate: agent config, ruff, Markdown lint for .agents/ and plugins/, pyright, ty, pyrefly, numpydoc, activation speed, and pytest. Ruff's lint and format checks also cover .agents/ and plugins/.

(koopa-develop-check-app-versions)=
## `develop check-app-versions`

Check upstream versions for all apps in app.json.

- `--json`
- `--source`
- `--no-update`
- `--s3-upload`
- `--reset-cache`

(koopa-develop-check-skills)=
## `develop check-skills [path...]`

Validate SKILL.md frontmatter for cross-CLI compatibility.

(koopa-develop-circular-dependencies)=
## `develop circular-dependencies`

Detect circular dependency chains in app.json.

(koopa-develop-color-mode-audit)=
## `develop color-mode-audit`

Detect dark/light color-mode thrash in the sync log.

- `--threshold`
- `--log`
- `--verbose`

(koopa-develop-conda-candidates)=
## `develop conda-candidates`

Find source-built apps that are available on conda-forge or bioconda.

- `--verify`

(koopa-develop-edit-app-json)=
## `develop edit-app-json`

Open app.json in the default editor.

(koopa-develop-find-ignored-bin-files)=
## `develop find-ignored-bin-files`

Find files in bin/ that are ignored by git.

(koopa-develop-format-app-json)=
## `develop format-app-json`

Sort and format app.json.

(koopa-develop-generate-agent-config)=
## `develop generate-agent-config [--check]`

Regenerate Copilot instructions and plugin manifests from .agents/ and plugins/koopa/plugin.json.

- `--check`

(koopa-develop-generate-completion)=
## `develop generate-completion`

Regenerate shell tab-completion scripts.

(koopa-develop-generate-docs)=
## `develop generate-docs`

Regenerate the Sphinx CLI reference pages under docs/reference/.

(koopa-develop-generate-man)=
## `develop generate-man`

Regenerate the koopa(1) man page.

(koopa-develop-log)=
## `develop log`

View the latest temporary log file.

(koopa-develop-mirror-src)=
## `develop mirror-src name...`

Mirror source tarballs to S3.

- `--prune`
- `--help`

(koopa-develop-numpydoc)=
## `develop numpydoc`

Run the numpydoc docstring validator on the Python source tree.

(koopa-develop-orphan-apps)=
## `develop orphan-apps`

Find apps in app.json that no other app depends on.

- `--all`

(koopa-develop-prune-app-binaries)=
## `develop prune-app-binaries`

Remove stale application binaries from the cache.

(koopa-develop-prune-stale-docs)=
## `develop prune-stale-docs [--no-dryrun]`

Remove stale S3 keys left over from a previous docs build.

- `--no-dryrun`

(koopa-develop-publish-docs)=
## `develop publish-docs [--no-invalidate] [--dry-run]`

Build and publish the koopa Sphinx docs site to koopa.acidgenomics.com.

- `--no-invalidate`
- `--dry-run`

(koopa-develop-publish-release)=
## `develop publish-release tag [--pr number]`

Publish a stable archive; with --pr, complete the merged release locally.

- `--pr`

(koopa-develop-push-all-app-builds)=
## `develop push-all-app-builds`

Push all application builds to the binary cache.

(koopa-develop-push-app-build)=
## `develop push-app-build name...`

Push a specific application build to the binary cache.

(koopa-develop-push-app-builds)=
## `develop push-app-builds`

Push all stale application builds to the binary cache.

(koopa-develop-push-installer)=
## `develop push-installer app file [--version version] [--force]`

Stage a downloaded vendor installer tarball to the artifacts bucket.

- `--version`
- `--force`

(koopa-develop-pyrefly)=
## `develop pyrefly`

Run the pyrefly type checker on the Python source tree.

(koopa-develop-pyright)=
## `develop pyright`

Run the pyright type checker on the Python source tree.

(koopa-develop-pytest)=
## `develop pytest`

Run the Python test suite.

(koopa-develop-remove-app)=
## `develop remove-app name`

Tombstone an app entry in app.json.

- `--revdeps`

(koopa-develop-reset-revisions)=
## `develop reset-revisions`

Remove the revision key from all apps in app.json.

(koopa-develop-scrub-install-info)=
## `develop scrub-install-info [name...] [--dry-run]`

Rewrite .install/info.json environ blocks down to the allowlist.

- `--dry-run`

(koopa-develop-shellcheck)=
## `develop shellcheck`

Run shellcheck on all shell scripts.

(koopa-develop-switch-to-develop)=
## `develop switch-to-develop`

Fetch origin/develop, switch to develop, and fast-forward it. Requires a clean tracked worktree and an available origin; divergent commits are preserved.

(koopa-develop-switch-to-main)=
## `develop switch-to-main`

Fetch origin/main, switch to main, and fast-forward it. Requires a clean tracked worktree and an available origin; divergent commits are preserved.

(koopa-develop-ty)=
## `develop ty`

Run the ty type checker on the Python source tree.

(koopa-develop-update-docs)=
## `develop update-docs`

Update generated documentation files.


# Changelog

## koopa 0.43.0 (2026-12-15)

Major changes:

- Upgraded koopa's Python runtime to 3.15 while retaining compatibility with
  the outgoing 3.14 runtime during updates.
- Added `koopa develop bump-python-runtime` to prepare future runtime upgrades,
  including bootstrap, plugin hook, and installation requirement updates.
- Added `koopa develop audit-python` for native-platform wheel compatibility
  reviews with captured dependency hashes and replay verification.
- Improved agent plugin safeguards and expanded the development quality gate
  to lint plugin and agent configuration files.

Minor changes:

- Fixed zsh builds with PCRE2 10.50 and ncurses.
- Pinned Apache Airflow and ToolUniverse to Python 3.14 because their current
  releases or dependencies do not support Python 3.15.
- Promoted the generic Python alias to 3.15 after a cross-platform wheel-only
  review, while retaining Python 3.14 for apps that require it.
- Clarified stale Python dependency reports when an app has no recorded
  install-time version for the promoted interpreter.
- Fixed Git and nano version checks and switched Git's source archives to the
  official kernel.org host.
- Improved Bash zoxide initialization and disabled roborev telemetry during
  full shell activation.
- Reported malformed conda search output and installation lock errors instead
  of silently ignoring them.
- Refreshed routine application versions.

## koopa 0.42.0 (2026-12-10)

Major changes:

- Added Genie Code CLI, Inspect, and Sem app support. These tools cover
  Databricks AI coding, entity-level code review, and semantic Git analysis.
- Added improved shell activation support for Databricks, Antigravity, Sem,
  Lig, zoxide, and SSH terminal resets across supported shells.
- Expanded dotfiles and color-mode handling across main, work, and private
  chezmoi repositories, including Neovim and tmux configuration updates.
- Improved app and source validation, private installer handling, and push-gate
  safeguards for destructive Git operations and untrusted environments.

Minor changes:

- Hardened Python virtual environment rebuilds and installer cancellation
  handling, and fixed tmux block and uv environment edge cases.
- Improved CLI documentation generation and completion handling.
- Refreshed the default application stack and routine application versions.

New apps:

- Added genie-code-cli 0.5.1, Databricks Genie Code AI coding agent CLI (CLI,
  non-default).
- Added inspect 0.1.1, entity-level code review and risk analysis (CLI,
  non-default).
- Added sem 0.30.1, semantic code analysis and entity-level Git diffs (CLI,
  non-default).

## koopa 0.41.1 (2026-11-14)

Major changes:

- Added a local post-merge release workflow to `koopa develop publish-release`
  with `--pr`, automating checks, tagging, archive and website publication,
  and GitHub release management. The archive-only form remains available.
- Lig now reloads theme changes in running sessions. Koopa builds a patched,
  pinned Lig release from verified source instead of upstream binaries.

Minor changes:

- Fixed source downloads from kernel.org and Codeberg that rejected the
  browser-like user agent, restoring mirroring for dash and sox-ng.

## koopa 0.41.0 (2026-11-14)

Major changes:

- Added Lig to the default application stack, with shell integration for
  interactive Bash, Zsh, fish, and PowerShell sessions. Koopa installs Lig
  from verified upstream release binaries when available, with a Cargo
  fallback, and supports opting out with `LIG_DISABLE=1`.

Minor changes:

- Improved CLI completion and command handling, app download and version checks,
  and shell activation performance checks.
- Updated the applications guide with Lig installation and shell integration
  details, and refreshed routine application versions.

New apps:

- Added lig 1.3.0, IDE-style autocomplete for the terminal (CLI, default).

## koopa 0.40.0 (2026-11-12)

Major changes:

- Added an experimental stable release archive channel for installations
  without GitHub. Release installations can update from koopa's domain while
  preserving installed apps and protecting locally modified files.
- App pruning rebuilds apps that reference old versions, then checks again
  before removing them. References can be build metadata rather than runtime
  linkage; Go packages installed from modules now use `-trimpath` to avoid
  embedding toolchain paths. `koopa system prune-apps --dry-run` previews
  changes without deleting files.
- Reinstall and update plans now follow stale reverse dependencies
  transitively, and system checks detect dependencies rebuilt at the same
  version.

Minor changes:

- Added `koopa develop switch-to-main` and `switch-to-develop` for
  Git-managed installations, with checks for tracked local changes.
- Updated the website's installation, activation, and dotfiles guides, added an
  agentic coding guide, and moved the applications guide to `/apps.html`.
- Koopa's Python environment now installs `acidgenomics-syntactic` from PyPI
  instead of the legacy private-index distribution.
- Fixed Python package executable linking for normalized distribution names
  and removed obsolete interpreter pins from several apps.
- Moved the koopa site publishing and stale-doc pruning commands under
  `koopa develop`.
- The koopa website publisher now accepts `--dry-run`; the existing `--dryrun`
  spelling remains available.
- Updated the default application stack and refreshed routine app versions.

## koopa 0.39.0 (2026-11-09)

Major changes:

- Added `koopa run background-tasks` to coordinate scheduled macOS appearance
  changes, color-mode synchronization, today-bucket links, and screenshot
  organization. Tasks run with mutual exclusion, and a failure does not block
  the remaining tasks.
- Color-mode updates now re-render mode-aware files across the main, work, and
  private chezmoi trees, and update Claude Code's Dracula Pro auto theme in
  place.
- Added `koopa run organize-screenshots` to rename screenshots and recordings
  to 24-hour timestamps and move them into dated directories, with recursive,
  dry-run, and collision-safe handling.
- Version checks now filter prereleases and hold updates when a release tarball
  or configured package index lacks the candidate. Scoped cache resets now
  preserve cached results for unselected apps.

Minor changes:

- Removed unsupported app entries, including `mcp-atlassian`, `rmate`, and
  `ronn-ng`, and retired the legacy SoX entry.
- Improved yt-dlp installation dependencies and refreshed bootstrap and
  routine application versions.

New apps:

- Added sox-ng 14.8.1, a maintained fork of SoX (CLI, non-default).

## koopa 0.38.0 (2026-11-03)

Major changes:

- App registry entries can now pin different versions by platform, and
  installation and installed-version checks honor those overrides.
- Vim installs from conda-forge again. On macOS arm64, koopa pins Vim to
  9.2.1054 because the newer conda-forge build crashes due to its Homebrew-linked
  pixman dependency; other platforms use 9.2.1286.

Minor changes:

- Existing koopa Python virtual environments now repair the private CA
  compatibility shim during updates, even when the environment itself is
  otherwise current.
- OpenSSL version checks now follow the official supported-download listings.
- Dotfiles configuration no longer reports the intentional `.gnupg/gpg.conf`
  overlap between the main and private trees as a conflict.
- Reworked the README with direct links to installation, CLI reference, and
  usage guides, and clarified platform requirements.
- Refreshed bootstrap and routine application registry versions.

## koopa 0.37.0 (2026-10-31)

Major changes:

- Go-based application installers now install directly from Go modules in an
  isolated, koopa-managed Go build environment. This avoids dependence on
  GitHub source archives and supports required linker flags and build tags.
- Databricks CLI and JFrog CLI now install upstream prebuilt releases rather
  than compiling from source.
- Vim now builds from source instead of using Conda's Homebrew-linked binary,
  avoiding a broken dependency on macOS.

Minor changes:

- Static Linux ELF executables no longer fail shared-library validation when
  `ldd` correctly reports that they are not dynamically linked.
- `koopa develop check` now runs the Python test suite in parallel using all
  available CPU cores.
- Refreshed the bootstrap `uv` and Python versions and routine application
  registry pins.

New apps:

- Added pnpm 12.17.0, a fast disk-space-efficient JavaScript package manager
  (CLI, non-default).

## koopa 0.36.0 (2026-10-26)

Major changes:

- koopa now detects coding-agent environments and refuses system-changing
  commands, including installs, updates, configuration, and administration.
  Read-only commands remain available, and users can explicitly opt out for
  commands they run themselves.
- Added `koopa sync` to repair actionable local installation issues reported by
  `koopa system check` without pulling koopa or checking for upstream app
  releases. `koopa sync default-apps` restores the default app stack, first
  installing any missing defaults and then removing non-default apps. Both
  modes support a non-mutating `--dry-run` preview.

Minor changes:

- Added `koopa app copilot archive-plans`, which archives old
  `.copilot/plans/*.md` files into `archive/YYYY/MM/DD/`. It shares its
  implementation with `koopa app claude archive-plans`.
- `koopa develop check` reports only the first failing phase, with the full
  failure output, so inexpensive checks stop the gate before slower ones run.
- Refreshed the bootstrap environment and routine application registry pins.

New apps:

- Added markdownlint-cli2 0.24.0, a non-default configuration-based Markdown
  linter.

## koopa 0.35.1 (2026-10-19)

Minor changes:

- `block_uv.py` and `guard_installs.py` now ask for explicit user approval on
  dependency-changing `uv`/`uvx` and install commands instead of hard-blocking
  them outright. Read-only probes (`uv --version`, `uv pip list`,
  `uv tree --frozen`, `uv lock --check`, `pip show`, `npm ls`, `brew info`, and
  similar) still pass with no prompt. `uv_command_scan.py` and
  `guard_installs_scan.py` were updated to distinguish a dependency-changing
  verdict from a read-only one. Documented in `plugins/koopa/README.md` and the
  `koopa-agent-guards` skill.

## koopa 0.35.0 (2026-10-18)

Major changes:

- Added `koopa app obsidian bookmark`, which appends a link to the dated
  `YYYY/MM/DD/bookmarks.md` note in the Obsidian vault. The vault resolves from
  `KOOPA_BUCKET`, then `OBSIDIAN_VAULT_DIR`, then Obsidian's registry, and is
  symlink-resolved with `realpath`.
- Added Python 3.15 (3.15.0) as a default interpreter and 7-Zip 26.04 as the
  default archiver. The unmaintained `p7zip`, `pcre`, `screen`, `cheat`,
  `pup`, `diff-so-fancy` and `autodock-adfr` installers were removed.
- Go builds now set `GOPROXY` to fall back to `direct` on any error and use
  HTTP/1.1, so module downloads survive networks that return 403 or break
  HTTP/2. An existing `GOPROXY` or `GODEBUG` setting is respected.
- Dotfiles configuration protects user-owned files from `.chezmoiremove`, and
  the Doom Emacs wrappers re-sync when the install path changes.
- Homebrew cask upgrades skip casks that Homebrew reports as disabled.
- Version checking is more robust, and the installer machinery was
  simplified and hardened.

Minor changes:

- Added `pyrefly` to the `koopa develop check` gate.

- Added the `koopa-obsidian` agent skill covering the Obsidian CLI, vault
  configuration, bookmark mechanisms, and Bases and Dataview views.
- The `koopa-env` skill now explains that `KOOPA_BUCKET` is symlink-resolved, so
  compare it to other vault paths with `realpath`.
- The `block_destructive_git.py` agent hook also blocks commands that capture or
  discard another agent session's work in a shared checkout: `git add -A`, `-u`,
  `.` and `:/`; `git commit -a`; a whole-tree `git stash` and `stash pop`, `drop`
  and `clear`; `git restore .`; `git checkout .`; and `git worktree remove` and
  `prune`. Pushes that update `main` or `master` without naming it (`--all`,
  `--branches`, `--mirror`, a bare `:` refspec, a glob, `refs/heads/main`) are
  blocked too. `git stash push -- <path>` and `git rebase` stay allowed.
- A repository can switch off one named git rule with
  `git config --add koopa.allowGitRules "<rule name>"`, for example a mirror whose
  workflow pushes `main`. Only the user sets it.
- Added the opt-in `push_gate.py` agent hook. Once a repository's own check script
  records receipts in `$(git rev-parse --git-path koopa-push-gate)`, it blocks an
  agent's `git push` of any commit with no receipt. It is inert in every other
  repository, and it fails open on a git error.
- Added two Claude Code only session hooks. `session_compact_snapshot.py` saves
  the branch, HEAD, recent commits, and `git status` before a context compaction
  and prints them after it. `session_local_time.py` states the local time zone at
  session start.
- `guard_report_path.py` now fails open on an internal error, like the other
  convenience guards. Before, a crash allowed the write under Claude Code and
  denied it under Copilot.
- The `koopa-agent-guards` skill documents what each guard does when it crashes,
  the new rules and hooks, and the `koopa.allowGitRules` key.

## koopa 0.34.0 (2026-10-01)

Major changes:

- Python package environments now relax OpenSSL's strict X.509 verification
  when using koopa-managed private CA bundles, preserving certificate and
  hostname verification for clients such as Synapse, httpx, and aiohttp.
- Python package installation now handles private CA certificates through a
  shared sitecustomize shim, including environments created by uv and venv.
- macOS activation now adds the Visual Studio Code command-line tools to
  `PATH` in Bash, POSIX sh, and Zsh.
- PostgreSQL installations now consistently expose `pg_dump` and `pg_restore`
  through the expected koopa-managed links.

Minor changes:

- Updated the bootstrap Python and OpenSSL versions and refreshed routine
  application registry pins.

## koopa 0.33.0 (2026-09-27)

Major changes:

- Added Dracula Pro management. `koopa app dracula-pro install` installs a
  user-provided archive and reapplies dotfiles, while the explicit `check`
  command compares it with the live changelog feed. `koopa system check`
  instead uses the version pinned in `app.json`, so it detects an outdated
  local bundle without a network request.
- Added `koopa app sys linker-check` to audit installed applications for
  unresolved, foreign, or stale native-library links and dangling pkg-config
  paths on macOS and Linux.
- Dotfiles configuration now protects user-owned files from
  `.chezmoiremove`. Files that do not match chezmoi's last-applied state are
  temporarily shielded and restored instead of being deleted.
- Added `koopa run check-release-notifications`, which compares authenticated
  GitHub release notifications with `app.json`, resolves authoritative release
  tags, and reports outdated, untracked, and removed applications.
- Version checking now holds a pin when an upstream version directory exists
  before its source archive is published. SourceForge checks likewise verify
  the expected archive rather than trusting the newest directory name.
- Added Claude configuration auditing with per-file character and token
  estimates, path-scoped totals, and a warning when always-loaded instructions
  exceed Claude Code's 150,000-character limit.

Minor changes:

- `koopa develop check` now runs its quality phases from cheapest to most
  expensive, hides successful output, stops at the first failure, and runs
  automatically through the repository's pre-push hook.
- R documentation publishing now builds under an isolated temporary home and
  refuses to upload generated files that expose the operator's home path.
- Updated the rsync build for 3.5.1 by disabling unavailable IDN support and
  enabling zstd consistently across platforms.
- Routine upstream version bumps across the app registry (52 apps).

New apps:

- `bcftools` 1.24: utilities for manipulating VCF/BCF files
  (CLI, non-default).
- `cloc` 2.10: counts lines of code across many programming languages
  (CLI, default).
- `cuttlefish` 3.0.3: compacted de Bruijn graph construction
  (CLI, non-default).
- `dracula-pro` 2.2.3: paid color theme bundle installed from a user-provided
  archive (library, non-default).
- `genrich` 0.6.2: peak calling for ChIP-seq, ATAC-seq, and related assays
  (CLI, non-default).
- `kraken2` 2.17.2: taxonomic classification for metagenomic sequences
  (CLI, non-default).
- `kubectl` 1.37.1: command-line tool for controlling Kubernetes clusters
  (CLI, non-default).
- `macs3` 3.0.4: model-based analysis of ChIP-seq peak calling
  (CLI, non-default).
- `mgatk` 0.9.0: mitochondrial genome analysis toolkit for single-cell data
  (CLI, non-default).
- `scc` 4.1.0: fast source-code line counter with complexity estimation
  (CLI, default).
- `somalier` 0.3.5: sample relatedness checks from sequencing data
  (CLI, non-default).

## koopa 0.32.0 (2026-09-20)

Major changes:

- App version checks now select the newest stable, non-yanked PyPI and RubyGems
  release immediately. The release-age cooldown now applies only to unpinned
  dependency resolution, rather than delaying a direct application pin.
- Python-package installation now installs the exact vetted app pin first, then
  resolves its dependencies and extra packages with the user's configured
  cooldown. koopa's own unpinned venv extras likewise honor the user's uv
  cooldown.
- Shell activation disables Copilot CLI's startup auto-updater whenever koopa's
  managed Copilot CLI is installed, across Bash, POSIX sh, Zsh, Fish, Elvish,
  Nushell, and PowerShell.
- Today-bucket activation now exports its resolved `KOOPA_BUCKET` path, allowing
  Obsidian vault detection and other child tools to use the canonical bucket
  location.

Minor changes:

- Routine upstream version bumps across the app registry (54 apps).

## koopa 0.31.0 (2026-09-13)

Major changes:

- Shell activation now reverts a direnv environment inherited from a parent
  process. A long-lived parent, such as an editor started with `code .` inside a
  project, previously exported that project's variables into every child shell
  in any directory, including secrets loaded by `.envrc`. New
  `_koopa_deactivate_inherited_direnv` runs as the first step of koopa
  activation in Bash, POSIX, and Zsh.
- Bash sessions now register direnv's hook in `precmd_functions` instead of
  leaving it behind bash-preexec's dispatcher in `PROMPT_COMMAND`. Starship no
  longer renders the previous directory's environment one prompt cycle late.
- The `git` installer no longer hangs. Its HTML-docs and man-pages downloads now
  pass `connect_timeout=10`, `speed_limit=1000`, and `speed_time=30`, so a
  stalled mirror fails fast and retries instead of blocking for minutes.
- Version checking now matches distribution filenames that escape a hyphenated
  package name with underscores, and it checks every pip-installed app against
  the index that pip will actually use. Eighteen pip-installed apps, including
  `dbt` and `pyproject-fmt`, were held at every version before this fix.
- An `automake` version bump now rewrites the API-versioned `bin` entries
  (`aclocal-1.19`, `automake-1.19`), so the registry no longer points at
  binaries the new release does not ship.
- Homebrew output is quieter. Activation exports
  `HOMEBREW_NO_UPDATE_REPORT_NEW=1`, and `brew_upgrade()` calls
  `brew update --quiet`, so unrelated outdated casks are no longer reported.

Minor changes:

- `koopa develop check-app-versions` now prints `name: old -> new` for each bump
  as it happens, uploads source tarballs only for apps actually written to
  `app.json`, and reports each mirror upload separately.
- The stale-app update plan now lists apps alphabetically.
- Bootstrap now installs `xz` 5.8.4, matching the app registry.
- Bumped the `dotfiles` pin, which brings the Obsidian Dracula Pro theme
  contrast fixes, and the `doom-emacs` pin.
- Routine upstream version bumps across the app registry (52 apps), including
  major jumps for `automake`, `bioconda-utils`, `deeptools`, and `tokei`.

New apps:

- `mcp-atlassian` 0.23.1: MCP server for Atlassian Jira and Confluence
  (CLI, non-default).

## koopa 0.30.0 (2026-09-05)

Major changes:

- On shared Linux and HPC hosts where a user's login shell cannot be changed,
  koopa now hands interactive POSIX shell sessions to Bash when it is
  available. POSIX activation also locates a user installation in
  `$XDG_DATA_HOME/koopa`; set `KOOPA_NO_SHELL_UPGRADE=1` to opt out.
- Conda app installation now checks shared-library linkage only for binaries
  declared in the app registry, avoiding failures from auxiliary bundled
  binaries that koopa never exposes (such as Emacs's `libgccjit` driver).
- Downloads from freedesktop.org now use curl's default user agent, avoiding
  its Anubis bot check and allowing Emacs and fontconfig installations to
  complete.
- Pyright now always uses and verifies its bundled, pinned engine rather than
  triggering a fragile npm download on its first run.

Minor changes:

- Added `numpydoc` and made the existing `spacevim` documentation tool
  default-installed.
- Routine upstream version bumps across the app registry.

New apps:

- `numpydoc` 1.10.0: validates NumPy-style Python docstrings
  (CLI, default).

## koopa 0.29.0 (2026-09-02)

Major changes:

- `koopa app python publish` now publishes to both public PyPI and
  python.acidgenomics.com. New `--no-pypi` and `--pypi-only` modes support
  private-only publishing and recovery from a failed public upload without
  rebuilding or replacing the private artifacts.
- Version checking now ignores unreleased, deprecated, and very recent package
  releases; supports durable excluded versions, minor-only holds, and lockstep
  version matching; and audits invalid or stale holds before updating
  `app.json`. It also checks PyPI/RubyGems release age and can use a configured
  private package index to avoid pins that are unavailable to an installation.
- `koopa update` distinguishes permanent installation failures from transient
  ones, reports failures that cannot succeed on retry, and retries only
  recoverable root-app failures after the update plan completes.
- Added Linux fixes for conda-installed Neovim and a Doom Emacs early-init
  shim that redirects configuration and local state to koopa's XDG paths.
- Homebrew upgrades now create the user completion directories that sandboxed
  casks cannot create themselves; `koopa app brew fix-completion-dirs` exposes
  that repair independently.
- GnuPG source downloads now use mirrored download locations, improving
  installation reliability when the upstream host is unavailable.

Minor changes:

- Added a dedicated Pyright installer which verifies the installed CLI, and
  added a per-environment `pip.conf` when installing Python packages.
- Corrected the completion activation documentation and ignore generated
  `reports/` output.
- Routine upstream version bumps across the app registry.

New apps:

- `poppler` 26.07.0: PDF rendering library and command-line utilities
  (conda-package, non-default).

## koopa 0.28.0 (2026-08-28)
Major changes:

- `koopa app aws ec2 stop` with no instance IDs or profile now stops the EC2
  instance it runs on using that instance's IMDS identity and region, rather
  than an ambient local AWS profile that could target a different account.
  Explicit instance IDs and `--profile` retain their existing behavior.
- `koopa app r check` now builds a package source tarball before running
  `R CMD check --as-cran`, matching the CRAN check workflow and avoiding
  checks directly against an unbuilt source tree.
- Cell Ranger installation now recognizes the upstream archive layout that
  contains one nested `.tar` file, extracting it before checking for `bin/`.
- Shell activation now prepends the path of a dotfiles repository to `PATH`
  across bash, zsh, sh, fish, elvish, nushell, and PowerShell.
- `koopa run update-today-bucket` now maintains independent `~/today` and
  `~/Documents/today` dated symlinks, resolving their bucket target to its
  real path so they never point through one another.
- Python package-index reindexing now selects each package's newest wheel for
  the generated landing-page summary rather than the first (and possibly
  oldest) wheel returned by object storage.

Minor changes:

- Reverse-dependency rebuild messages now identify the exact dependency or
  dependencies that made each installed app stale.
- Added test coverage for the EC2 instance-identity path, reverse-dependency
  triggers, Cell Ranger's nested archive layout, R package checks, and
  latest-wheel summary selection.
- Routine upstream version bumps across 55 apps.

## koopa 0.27.0 (2026-08-21)

Major changes:

- Added a Claude Code / Copilot CLI plugin under `plugins/koopa/`, shipped via
  a new `.claude-plugin/marketplace.json`. It ships three skills --
  `koopa-cli` (command syntax), `koopa-env` (why a tool resolves from koopa
  vs. Homebrew or the system, and `KOOPA_AUTO_ACTIVATE` for non-interactive
  sessions), and `koopa-troubleshoot` (`koopa system check`/`info`, install
  logs) -- and deliberately no commands, agents, or hooks. `koopa develop
  check-skills` now also scans `plugins/*/skills` by default, and
  `.gitattributes` gained a note explaining why `plugins/` ships in release
  tarballs even though `.claude/` does not.
- `koopa install`, `koopa reinstall`, and `koopa update` now refuse to run on
  a Slurm submit host outside a job allocation. A login/head node also runs
  the scheduler and is shared by every cluster user; building apps there
  competes with both. The new `is_slurm_submit_host()` and
  `in_slurm_allocation()` checks in `system.py` are a no-op inside `salloc`,
  `srun --pty`, or an `sbatch` script; only a bare login shell on a submit
  host is refused. Set `KOOPA_ALLOW_SLURM_SUBMIT_HOST=1` to override.
- `koopa app python publish` now refuses to overwrite an already-published
  version's artifact with different content, and always creates and pushes a
  matching `v{version}` git tag after a successful publish. Both fixes trace
  to a real incident: acidgenomes 0.2.0 was rebuilt from an unmerged branch
  and silently overwrote the original 0.2.0 wheel/sdist with different
  content, with no tag and no CHANGELOG change to mark it. The collision
  check compares SHA-256 of the local build against the published object and
  raises unless they match; pass the new `--force` flag for a deliberate,
  already-decided in-place update.
- `_cloudfront_distribution_id()` in `pypi.py`, `cran.py`, and `site.py` no
  longer falls back to a generic `AWS_CLOUDFRONT_DISTRIBUTION_ID` when the
  site-specific variable (`_PYTHON`, `_R`, `_KOOPA`) is unset. That fallback
  could silently invalidate the wrong, or no-longer-relevant, distribution on
  a machine whose `.env` had a stale generic value, leaving the real site
  serving a stale cached index with no error surfaced. Each site now requires
  its own variable and fails loudly if it is missing.
- `tmux` now builds against `jemalloc` on macOS. Upstream's `configure`
  hard-errors on Darwin unless one of `--enable-jemalloc` or
  `--disable-jemalloc` is passed, since macOS `calloc(3)` does not always
  zero memory correctly; koopa now builds with jemalloc there, matching
  Homebrew. `jemalloc` returns as a real, installable app (it was previously
  a `removed: true` stub).
- `koopa check-app-versions`' liblinear check now reads GitHub tags first,
  falling back to scraping the upstream HTML page only if that fails. The
  upstream page is not valid UTF-8; `_http_get_text()` gained an `encoding`
  parameter so the HTML fallback can still decode it as latin-1.

Minor changes:

- Added a `plural()` helper to `text.py` and applied it across `brew.py`,
  `cli_app.py`, `cli_develop.py`, `cli_main.py`, `configurers/color_mode.py`,
  `configurers/dotfiles.py`, `cran.py`, `install.py`, `site.py`, and
  `version_check.py`, replacing informal `(s)` count suffixes with correct
  singular/plural noun forms.
- Fixed the plugin marketplace owner URL to point at
  `https://koopa.acidgenomics.com` instead of the bare marketing site.
- Added roughly 34 new tests covering the Slurm guard, the CloudFront
  fallback removal, the publish safety checks, `plural()`, the liblinear tag
  parser, and the platform-keyed `tmux` dependency on jemalloc.
- Routine upstream version bumps across 47 apps.

New apps:

- `claude-replay` 0.10.0: converts AI coding agent session transcripts into
  HTML replays (node-package, non-default).
- `jemalloc` 5.3.1: general-purpose malloc implementation with profiling
  support (build_tool dependency for macOS `tmux`, non-default).

## koopa 0.26.0 (2026-08-16)

Major changes:

- Fixed koopa's nushell activation being a near-total no-op. None of
  `_koopa_export_env`, the `_koopa_activate_*` functions,
  `_koopa_activate_koopa`, or `_koopa_run_activation` were declared
  `def --env`, and nushell only lets an `$env` mutation escape into the
  caller's scope when every function in the call chain carries that flag --
  so `KOOPA_SHELL`, `KOOPA_CPU_COUNT`, `XDG_*`, `EDITOR`,
  `KOOPA_COLOR_MODE`, and everything else activation was supposed to set was
  silently discarded the moment each function returned, with no error and no
  visible symptom short of inspecting `$env` after the fact. Separately,
  `header.nu` never `export use`'d the `is-light-mode.nu` /
  `terminal-is-light-background.nu` helpers that `_koopa_export_env` already
  called, so the color-mode block crashed outright with a hard
  "Command not found" once the `def --env` fix let activation actually reach
  it.
- CPU-count detection used for parallel build jobs (`make --jobs`, `cargo`,
  etc.) now honors an explicit Slurm allocation and clamps to the process's
  CPU affinity mask, across bash, zsh, POSIX sh, fish, elvish, nushell,
  PowerShell, and `koopa.system.cpu_count()`. Precedence: `SLURM_CPUS_PER_TASK`,
  then `SLURM_CPUS_ON_NODE`, then a possibly stale inherited
  `KOOPA_CPU_COUNT`, then an affinity-aware bare `nproc` probe (not
  `--all`), then `getconf`/`sysctl`/Python as a last resort -- whichever
  value wins is still clamped to the affinity-aware probe, since koopa must
  never spawn more build jobs than the CPU allocation actually available.
  `SLURM_JOB_CPUS_PER_NODE` is deliberately never read, since its compressed
  multi-node form (e.g. `'4(x2)'`) would otherwise reach `--jobs` verbatim.
  Several from-source installers (`boost`, `lua`, `p7zip`, and others) were
  switched from a bare `os.cpu_count()` call to this shared helper.
- Fixed color-mode targets moved out of the main chezmoi tree (via
  `.chezmoiignore`) into a "work" or "private" overlay tree being permanently
  reported "not managed by the main tree; skipping" on every dark/light flip,
  since `color_mode.py`'s discovery only ever scanned the main tree.
  `main()` now loops over main, work, and private trees in turn, accumulating
  candidates and applied targets across all three and deferring the
  "not managed" warning until every tree has had a chance to claim a target.
  The main tree stays required (a probe or apply failure there aborts the run
  without writing the applied-marker); work/private trees are non-required,
  so a broken overlay tree only warns and continues rather than permanently
  wedging every future shell's re-apply attempt.
- `koopa update` now automatically retries, once, any app that failed to
  install or update earlier in the same run: a new `InstallPlanError` carries
  the failed app names up from `update_stale_apps()` /
  `install_missing_default_apps()`, and a new `retry_failed_apps()`
  reinstalls just those apps unconditionally (unlike the normal missing-apps
  path, which skips anything whose `opt/` symlink already exists). This
  matters because a binary pull can 404 transiently -- a brand-new OS/arch
  slug with no binary pushed yet, or a dependency still rebuilding earlier in
  the same run -- and succeed on a second attempt. Separately,
  `push_app_build()` no longer prints its S3 confirmation directly from a
  noninteractive worker process, which would race the parent's live progress
  spinner; the message is now returned and stashed via
  `koopa.progress.set_last_push_message()`/`get_last_push_message()` for the
  parent to display.
- Added a Neovim configurer. `koopa configure user neovim` runs
  `nvim --headless +'Lazy! sync' +qa`, installing any plugin lazy.nvim hasn't
  fetched yet and removing ones whose spec was deleted (lazy.nvim
  auto-installs on startup but never auto-cleans). It then diffs the deployed
  `~/.config/nvim/lazy-lock.json` against the chezmoi source copy and prints
  a reminder to `chezmoi re-add` and commit the lockfile if they differ, so a
  version bump the sync picks up doesn't silently go untracked.
- Generalized vendor mirroring beyond koopa's own src/binary tarballs.
  `vendor.json`'s backend was renamed to a vendor-neutral `"http"` (with
  `HTTP_ACCESS_TOKEN`) -- existing `vendor.json` files need updating -- and
  gained a `remotes` map from upstream hostname (exact match, or a
  leading-dot suffix like `.gnu.org`) to a named remote-proxy repo on the
  vendor server. A new `vendor_rewrite_url()` rewrites any matched upstream
  URL (GitHub releases, python.org, GNU mirrors, koopa's own docs/binary
  bucket) through that proxy, preserving the original path and query string,
  and is now consulted by `download.py`'s fallback chain for every download,
  not just koopa's own artifacts. `bootstrap.sh` gained a full shell port of
  this logic (`vendor_load()`, `vendor_rewrite_url()`, `vendor_curl_config()`,
  etc.), since it previously had no vendor-mirror awareness at all, even
  though it's the very first thing to run, before koopa's own Python tooling
  exists.
- Build and install subprocesses no longer inherit a raw copy of the calling
  shell's environment. A new `koopa.system.safe_build_env()` filters it down
  to an explicit allowlist (compiler flags, locale, proxy/TLS vars, XDG dirs,
  language-toolchain homes, plus any `KOOPA_`/`HOMEBREW_`/`CARGO_`/
  `NPM_CONFIG_`-prefixed name) before handing it to a build subprocess, so a
  project-scoped secret loaded by direnv into the interactive shell can no
  longer leak into a compiler invocation. `koopa install`/`reinstall`/
  `update` also gained `_revert_direnv_env()`, which decodes direnv's own
  `DIRENV_DIFF` payload and actively restores `os.environ` to its
  pre-`.envrc` state before running, replacing a previous helper that only
  printed a warning and left the environment untouched. A same-week
  follow-up fix corrected `_revert_direnv_env()` reading `DIRENV_DIR` after
  the revert had already cleared it (always empty) instead of before.
- Hardened Homebrew cask/formula installs against an indefinite hang:
  Homebrew's own `curl` sets `--retry` but no connect/stall timeout, so a
  connection through a corporate TLS-inspecting proxy or flaky network that
  never delivers bytes never triggers a retry at all. `brew.py` now sets
  `HOMEBREW_CURLRC` (which Homebrew's curl reads) to the user's own
  `~/.curlrc` if one exists -- reusing the stall-guard settings koopa's own
  dotfiles already ship there -- or else to a new koopa-managed fallback,
  `etc/koopa/homebrew-curlrc` (`connect-timeout = 10`, `speed-limit = 1000`,
  `speed-time = 30`, matching koopa's own download defaults).
  `brew_upgrade_casks()` also runs `sudo -v` up front and keeps the sudo
  timestamp alive with a background `sudo -n -v` every 50 seconds for the
  duration of a multi-cask upgrade, so the default 5-minute sudo cache can't
  expire mid-run and force a second password prompt; it now also reinstalls
  all outdated casks in a single batched `brew reinstall --cask` call
  instead of one subprocess per cask, which also fixes the previous loop
  aborting the entire remaining list on the first single-cask failure.
- Removed the draft (never-submitted) conda-forge recipe added as
  groundwork in the previous release. koopa self-manages its own install
  prefix -- writing into `app/`, creating roughly 450 `bin/` symlinks, and
  self-updating via `git pull` -- which structurally conflicts with a
  package manager's externally-managed, relocatable prefix; the only
  workaround (a "seed" package that copies its payload out to
  `$XDG_DATA_HOME/koopa` on install) creates a silent-divergence bug where
  `conda update koopa` refreshes the staged copy while the already-extracted
  live tree never changes. `docs/installation.md` documents the offline/
  pinned-install path instead: fetch a tagged release's `git archive`
  tarball from GitHub, extract it, and source `activate.sh`, which already
  works today since `_require_git_managed_install()` only checks for
  `lang/python/src` in the prefix and `update_koopa()` cleanly no-ops with
  "Pinned release detected." A new `.gitattributes` adds `export-ignore`
  rules for `.claude/`, `.agents/`, `.idea/`, `.github/`, `CLAUDE.md`,
  `AGENTS.md`, and `todo.org`, so a tag-tarball download excludes
  contributor/agent tooling.

Minor changes:

- Bumped the bootstrap Python interpreter from 3.12 to 3.14. `.python-version`
  and the two pinned versions in `bootstrap.sh` (`install_python()` and
  `install_python_uv()`) now track `etc/koopa/app.json`'s `python3.14` entry
  (3.14.7), and `pyproject.toml`'s `requires-python`, classifier, and
  `tool.pyright.pythonVersion` all move to 3.14 in lockstep.
  `tool.ruff.target-version` stays at `py312`: a stale host's `koopa update`
  runs under its outgoing interpreter, and that is the only path that
  installs the new one, so koopa's own source must stay parseable and
  importable on the previous pin. Raising the ruff floor to 3.14 alongside
  this bump would have bricked every host still on 3.12 -- `koopa --version`
  and `koopa update` both fail immediately, since the 3.14-only source
  (42 unparenthesized `except A, B:` clauses across 15 modules, plus three
  unquoted forward references relying on PEP 649 deferred evaluation, in
  `progress.py`, `cli_main.py`, and `installers/_build_helper.py`) can no
  longer be parsed or imported. The `_build_helper.py` one alone broke every
  installer module, since all of them import it.
- Fixed `bin/koopa` picking a mismatched-but-passable `.venv` or bootstrap
  Python over a version-matching one. Both are now checked against
  `.python-version` first, with the previous mismatch-tolerant fallback kept
  last so a broken host can still self-heal.
- Fixed `koopa update` prompting for a sudo password on a shared `/opt/koopa`
  install whenever bootstrap needed a rebuild. `bootstrap.sh` decided it
  needed sudo by testing write permission on the bootstrap prefix's *parent*
  (root-owned `/opt`), even though the prefix itself is owned by the
  installing user. `main()` now calls a new `stage_init()`/`stage_commit()`
  pair that swaps the prefix's *children* in place when the parent isn't
  writable but the prefix is, which needs no elevated permission at all. A
  single sudo call remains for the one case that still needs it: taking
  ownership of a brand-new prefix on its very first create.
- Fixed Python-package app installs and the venv self-upgrade path
  (`koopa update`) failing with `invalid peer certificate: UnknownIssuer`
  against `python.acidgenomics.com` on networks where the OS trust store
  includes a certificate `uv`'s own bundled store doesn't. Both
  `installers/python_app.py`'s `uv pip install` invocation and
  `install.py`'s `_update_venv()` now pass `--system-certs`, telling `uv` to
  defer to the OS certificate store.
- `bin/koopa`'s last-resort system-Python check -- used only when neither
  `.venv` nor the bootstrap prefix has a `.python-version`-matching
  interpreter -- now also tries `python<version>` (e.g. `python3.14`) and
  bare `python3` resolved via `PATH`, not just the hardcoded
  `/usr/bin/python3`, so an already-installed matching interpreter from
  Homebrew or a system package manager is used instead of unconditionally
  falling through to a slow `bootstrap.sh` build.
- `koopa check-app-versions` no longer requires acidgenomics AWS access just
  to check `isl`'s upstream version. The check itself only reads
  `libisl.sourceforge.io`'s public directory listing and needs no
  credentials; the AWS-access gate belonged to a separate, unrelated
  tarball-mirroring step and was mistakenly applied to the version check too.
- `bootstrap.sh`'s own downloads (it runs before any dotfiles, including
  `~/.curlrc`, exist) now retry with `--retry 2 --retry-delay 5` on both the
  generic fallback-download path and the `uv`-based CPython tarball fetch,
  so a stalling proxy connection doesn't abort the whole bootstrap on one
  transient timeout.
- Fixed `bootstrap.sh`'s `install_python_uv()` sometimes copying nothing and
  silently falling through to the much slower source build. It located the
  freshly-installed CPython directory with
  `find "$dir" -mindepth 1 -maxdepth 1 -type d | head -1`, but `uv`'s
  `--install-dir` also creates hidden housekeeping entries (`.lock`,
  `.temp`, `.gitignore`); `find` gives no ordering guarantee, so `head -1`
  could select the empty `.temp` directory instead of the real
  `cpython-<version>-...` one. Fixed by excluding dotfile entries
  (`! -name '.*'`).
- `bootstrap.sh` now always attempts the fast `uv`-based Python install path
  first, regardless of firewall detection. The previous `has_firewall()`
  veto (skip straight to the slow source build unless a vendor mirror or an
  explicit `UV_PYTHON_INSTALL_MIRROR` was set) was unnecessary, since
  `install_python_uv()` already fails cleanly and falls through to the
  source build on any failure. A new `UV_HTTP_TIMEOUT=60` bounds the attempt
  so a network that silently drops packets rather than actively refusing
  them can't hang instead of failing fast.
- Fixed spurious "needs rebuild" flags from `koopa check`. `stale_revdeps()`
  now reads an app's actually-resolved dependency list from its own
  `.install/info.json` (via a new `recorded_app_deps()`) instead of
  re-resolving app.json's dependency dict against the *current* environment
  -- a dict-typed dependency entry can resolve differently depending on
  `KOOPA_BUILDER`/firewall state, so re-resolving it later for an app
  installed under different conditions produced a phantom dependency that
  was never actually linked.
- Added two maintainer-only `koopa develop` subcommands. `push-installer
  <app> <file> [--version] [--force]` stages a manually-downloaded,
  EULA-gated vendor tarball (`cellranger`, `bcl-convert`) to the private
  artifacts bucket at the key app.json's `installer_artifact` template
  declares, auto-detecting the version from the filename and transparently
  recompressing to match. `scrub-install-info [--dry-run] [<name>...]`
  retroactively strips any non-allowlisted key out of an already-installed
  app's `.install/info.json` "environ" block, for prefixes installed before
  that allowlist existed -- necessary because `push-app-build(s)` tars the
  whole prefix, `.install/` included, into the shared bucket. `bcl_convert.py`
  and `cellranger.py` now resolve their vendor tarball's S3 key via a new
  `installer_artifact_key()` with an existence pre-check, raising a clear
  error pointing at `push-installer` instead of a raw 404; `cellranger.py`
  additionally verifies the extracted archive has a top-level `bin/`
  directory before linking.
- Fixed `push_app_build()`/`push_missing_app_builds()` picking the wrong
  "latest" installed version via a plain lexical sort of
  `os.listdir(app_dir)` -- `"3.13.9"` sorts after `"3.13.15"`, so a
  two-digit patch release could be silently skipped in favor of an older
  one. Both now read the `opt/<name>` symlink target directly. Separately,
  the push inside `install_app()` now runs after `.install/revision` and
  `.install/info.json` are written, so a pushed tarball carries build
  provenance instead of a bare prefix.
- Hardened `koopa develop push-app-build`'s eligibility checks. The S3
  fallback path no longer requires `AWS_CLOUDFRONT_DISTRIBUTION_ID` -- that
  variable only matters for docs-publishing cache invalidation, and
  requiring it produced false negatives on builder hosts with working AWS
  credentials but no CloudFront ID configured. A new
  `_require_binary_prefix()` (checking a `_BINARY_PREFIX = "/opt/koopa"`
  constant) is now enforced at both push call sites -- `install.py`'s
  `push_app_build()` and `cli_develop.py`'s separate maintainer tar/upload
  path -- since tarballs are archived with `tar -Pcz` (absolute paths) and
  can never be extracted by a puller if built from any other prefix. Also
  fixed a silent-success bug: `aws s3 cp --only-show-errors` suppresses all
  output on success, so a successful push looked identical to a no-op;
  `push_app_build()` now calls `alert_success()` explicitly afterward.
- The Sphinx docs theme koopa publishes to every Acid Genomics Python/R
  package is now a proper theme package instead of one CSS file bolted onto
  Sphinx's default theme. `koopa app python sync-docs-theme
  <package_dirs...> [--check]` (replacing the old `publish-assets`) copies
  koopa's tracked `assets/sphinx_theme/` (`layout.html` +
  `static/acidgenomics.css` + `theme.toml`) into each target package's
  `docs/_themes/acidgenomics/`, so every consumer -- including koopa's own
  docs build -- gets an identical, offline copy instead of fetching a single
  CSS file over the network at build time. `--check` compares byte-for-byte
  instead of writing, for CI drift detection.
- `update_koopa()`'s force-push recovery path (`git fetch` + `git reset
  --hard` against the remote branch, when a normal pull fails because the
  remote history was rewritten) previously ran with output inherited
  straight to the terminal, unformatted. `git.py`'s `git_fetch()` and
  `git_reset()` gained a `capture` option, routed through a new
  `koopa.alert.alert_detail()` (indented, one line per update,
  carriage-return-aware) alongside the rest of `update_koopa()`'s output.
- The five pinned CPython build entries (3.10-3.14) in app.json now carry
  an explicit `revision` field, and their `dependencies` keys moved from the
  old `default`/`firewall_linux`/`firewall_macos` scheme to
  `macos-arm64`/`noarch` (with `libxcrypt` reclassified from Linux-only to
  shared). The binary tarball naming now encodes the revision suffix (e.g.
  `3.13.15-r1.tar.gz`), so a dependency-only rebuild no longer collides with
  the previous binary's cache key.
- `koopa develop generate-completion` now emits real per-app completions for
  `koopa update system <app>` across fish, zsh, PowerShell, elvish, and
  nushell, and drops a phantom `update user` mode from the PowerShell and
  elvish completions that didn't correspond to any real CLI mode.
- The dotfiles configurer now warns about an otherwise-unresolvable class of
  drift between overlapping chezmoi trees: if a "work" or "private" tree's
  `.chezmoiremove` deletes a path the main tree still manages via `chezmoi
  managed`, every `chezmoi apply` would loop forever (the main tree
  recreates the file, the later tree deletes it again). A new
  `_chezmoiremove_targets()` renders `.chezmoiremove` through `chezmoi
  execute-template` (required since it supports Go template conditionals)
  and `_warn_remove_manage_conflict()` cross-checks the result against the
  main tree's managed set by directory-ancestor prefix, not just exact path
  equality.

New apps:

- `cyto` 0.4.6: ultra high-throughput 10x Flex single-cell processing
  (conda-package via bioconda, non-default). Started this cycle as a
  `rust-package` built with `-C target-cpu=native` (requiring a whole
  native-CPU-build push/pull exemption in `install.py`), then was switched
  to the bioconda recipe instead, making that exemption dead code -- it was
  added and fully removed again within the same cycle, so the shipped
  behavior is the plain conda-package path.
- `playwright` 1.62.0: browser automation library and CLI (custom
  `playwright` installer, non-default). A new `installers/playwright.py`
  runs `install_python_package()` then a dedicated Chromium install step
  that sets `PLAYWRIGHT_BROWSERS_PATH` to the app's own koopa-managed prefix
  (`<prefix>/libexec/browsers`) instead of the shared `~/.cache/ms-playwright`
  default.
- `roborev` 0.64.0: continuous code review for AI coding agents
  (conda-package via conda-forge, non-default). First example under a new
  app-registry policy carve-out for "agent-adjacent" tooling (drives or
  reviews agent-CLI output rather than being an agent CLI itself),
  vendor-agnostic by design.
- `synapseclient` 4.13.0: command-line client for the Synapse research data
  platform (conda-package via bioconda, non-default; bin name `synapse`).
  Scoped to downloads only -- `synapse get -r <synID>` works, but `synapse
  sync` (upload) and the curator subcommands don't, since the bioconda
  recipe carries no `pandas` dependency.
- `tooluniverse` 1.4.1: scientific tool ecosystem and MCP server for AI
  agents (python-package, non-default, pinned to python3.13 via
  `python_version_pin`). Pinned below 3.14 because a base dependency,
  `markitdown[all]`, requires `youtube-transcript-api~=1.0.0`, which
  excludes Python 3.14+; ships eight bin entries including `tu`,
  `tooluniverse-mcp`, and `tooluniverse-smcp-stdio` (the last added in a
  same-day follow-up fix after the initial entry missed it).

## koopa 0.25.0 (2026-08-08)

Major changes:

- Added a full Sphinx-generated CLI reference docs site, published to
  `koopa.acidgenomics.com` via `koopa develop`. `cli_docs.py` is a shared
  source of truth for command descriptions and argument synopses, consumed
  by both the new Sphinx reference (`generate_docs.py`) and the existing
  `koopa.1` man page (`generate_man.py`), so the two no longer drift
  independently. `site.py` handles the build/publish/prune pipeline; the
  bucket root also serves `/install` and `/src/<app>/<tarball>` (the
  bootstrap source mirror), so the docs sync never uses a blanket
  `--delete` — stale-content pruning is a separate, explicit,
  dry-run-by-default step that skips both reserved prefixes.
- CRAN/R package publishing now automatically cleans up superseded
  versions: uploading a new binary deletes any other binary tarball for
  that package (contrib dirs mirror CRAN convention and hold only the
  current version), and a new source tarball moves the prior version to
  `Archive/<pkg>/` instead of leaving it in the live contrib listing.
- GNU and Savannah's own infrastructure (`ftpmirror.gnu.org`,
  `ftp.gnu.org`, `download.savannah.nongnu.org`,
  `download-mirror.savannah.gnu.org`) is unreliable from many corporate
  networks — outright firewalled, or subject to intermittent SSL handshake
  timeouts under concurrent load. Version checks and source downloads now
  both route through verified-reachable third-party mirrors first
  (`mirrors.kernel.org`, `ftp.wayne.edu`, `mirrors.ocf.berkeley.edu`,
  `mirror.csclub.uwaterloo.ca`, `nongnu.uib.no`), with a dead-host circuit
  breaker in `version_check.py` so a single blocked host doesn't burn a
  full timeout on every one of the 30+ GNU-installer apps in a
  `check-app-versions` run. `download.py`'s mirror-fallback URLs are now
  derived from the primary URL's own path rather than assumed flat, fixing
  apps whose real tarball lives in a versioned subdirectory (`gcc`) or
  under a different parent name (`wget2`). `mirror.rit.edu` was dropped
  entirely — its TLS cert doesn't match its own hostname.
- `koopa` now has draft (unsubmitted) conda-forge and bioconda recipe
  groundwork: the packaged-install gate (`_require_git_managed_install`)
  now permits app management on any tree containing `lang/python/src`,
  not just a git checkout, so a pinned-release tarball install works
  correctly; `vendor_only` mirror priority now skips public hosts entirely
  instead of trying them first; and `conda-build`/`rattler-build` are new
  koopa-managed apps for exercising the recipe locally.

Minor changes:

- `koopa system check` no longer runs the macOS iCloud Drive sync check,
  which produced a spurious warning unrelated to koopa's own health.
- The TeX Live installer now points at a reliable CTAN mirror, updates the
  local package database before installing, and skips packages already
  present instead of unconditionally reinstalling every package on every
  run.
- `aws-azure-login`'s installer pre-seeds puppeteer's bundled Chromium
  using koopa's own `download()` (which has stall detection and retries)
  instead of puppeteer's postinstall downloader, which has no socket
  timeout and hangs forever behind a corporate proxy that silently drops
  the connection.
- `brew_upgrade_casks()` no longer repeatedly reinstalls versionless casks
  (e.g. `font-fira-mono`) that Homebrew reports as outdated even though the
  installed and current versions are identical.
- Removed the unused `website_prefix()` helper (superseded by the new docs
  site pipeline).

New apps:

- `conda-build` 26.7.0 — tools for building conda packages (non-default)
- `rattler-build` 0.72.2 — universal conda package builder (non-default)

## koopa 0.24.0 (2026-08-04)

Major changes:

- Moved the private Python package index from the bare domain root to
  `/simple/` (PEP 503 convention) and consolidated Python and R docs onto
  the same domain convention: `publish-docs` now syncs to
  `python.acidgenomics.com/<name>/` and the new `koopa app r publish-docs`
  syncs to `r.acidgenomics.com/<name>/` (moved from `/packages/<name>/`,
  with a 301 `RoutingRule` for old paths). The R move fixes a live bug
  where `AcidDevTools::pkgdownDeployToAws()` defaulted to a legacy bucket
  holding zero objects, silently writing every pkgdown deploy into a void;
  `AcidDevTools::publish()` now delegates to the new koopa command.
- Both `python.acidgenomics.com` and `r.acidgenomics.com` landing pages are
  now generated by `reindex`/`publish` instead of hand-edited, via a shared
  `render_landing()` in `landing.py`. The R page's category groupings
  surface any uncategorized package under a new "Infrastructure" section
  with a warning instead of silently vanishing (8 previously-hidden
  packages), and fixes a stale footer that claimed AGPLv3 instead of
  Apache 2.0. A shared acidgenomics CSS theme (`css/sphinx.css`) matches
  Sphinx docs to the site's existing pkgdown look; `koopa app python
  publish-assets` publishes it.
- Non-interactive shells (`ssh host cmd`, CI steps, agentic harnesses) no
  longer activate koopa by default, since activation can source `.envrc`
  files, secrets, and other side effects that are unsafe to run unattended.
  Opt in with `KOOPA_AUTO_ACTIVATE=1`. Interactive activation is unaffected.
- direnv activation is now bounded by `gtimeout` at both the shell-startup
  and `PROMPT_COMMAND` call sites, so a pathological `.envrc` (e.g. a hang)
  can no longer wedge the shell. Set `KOOPA_DIRENV_TIMEOUT=0` to disable.
- Fixed color-mode detection on headless Linux hosts: the XDG desktop
  portal query is now gated on an actual graphical session, avoiding a
  ~28s D-Bus activation stall on SSH/CI/SLURM hosts with no desktop, and a
  digit-matching bug that could misread the portal's `color-scheme` value.
  Color-mode activation also re-derives from the tmux server on every
  attach instead of trusting a stale inherited value.
- koopa can now run from a packaged (non-git) install prefix: `koopa_prefix()`
  honors `KOOPA_PREFIX` and falls back to `sys.prefix` for data files when no
  git-checkout tree is present, and `koopa_version()` falls back to installed
  package metadata. App install/reinstall/uninstall/update now refuse
  cleanly on such an install, since they self-update koopa via `git pull`.
  A draft (unsubmitted) conda-forge recipe exercises this groundwork.

Minor changes:

- `_koopa_check_multiple_users` and `_koopa_activate_today_bucket` now skip
  in non-interactive shells; both printed to stdout, which could corrupt
  `scp`/`rsync` output over SSH.
- Dotfiles configurer now raises on a broken (dangling) tree symlink instead
  of silently skipping that tree's install script.
- Python configurer platform resolution (`common` vs. a concrete OS id/family)
  is now consistent between `has_python_configurer` and
  `get_python_configurer`.
- AWS CLI errors now include stderr in the raised exception message.
- Download fallbacks (curl → `/usr/bin/curl` → urllib) now report why each
  attempt failed before retrying.
- `import_app_json()` raises `FileNotFoundError` instead of asserting on a
  missing `app.json`.
- Refactored the Xcode Command Line Tools check into three smaller helpers;
  behavior unchanged.
- Bumped bootstrap `uv` pin to 0.12.1.
- 66 app version bumps.

New apps:

- `actionlint` 1.7.12: static linter for GitHub Actions workflow files
  (conda-forge, non-default).
- `shfmt` 3.13.1: shell parser, formatter, and interpreter (conda-forge,
  non-default).

## koopa 0.23.0 (2026-07-26)

Major changes:

- Enhanced `koopa update` logic and improved platform checks on Debian.
- Improved Homebrew and uv shell activation, and reworked completion-support
  handling.
- Fixed color-mode handling and restored progress-status output.
- Improved upstream version checks for glib and clickhouse, and optimized the
  git build.

New apps:

- `pixi` (0.73.0, non-default) -- cross-platform, multi-language package
  management tool.
- `pyproject-fmt` (2.25.3, non-default) -- applies a consistent format to
  pyproject.toml files; the project's own `pyproject.toml` was reformatted
  with it.
- `zed` (1.12.0, non-default) -- high-performance, multiplayer code editor.

Minor changes:

- Fixed the isl/libisl installer and updated its version.
- Fixed the doom-emacs install.
- Fixed `ty` linter errors and corrected app-version metadata.
- Added a note documenting the Homebrew `update` hang.
- Updated app versions across the registry and refreshed dotfiles.

## koopa 0.22.0 (2026-06-20)

Major changes:

- Added cloud-native R package repository management for r.acidgenomics.com,
  replacing the local drat/git approach. New `cran.py` treats S3 as the source
  of truth: tarballs upload directly and PACKAGES manifests regenerate by
  streaming each tarball's DESCRIPTION, using S3 ETags as checksums. Exposed
  via `koopa app r publish`, `publish-from-github`, `reindex`, `archive`,
  `deploy`, and `clean-orphan-binaries`. Only sonoma-arm64 carries active
  binaries; older macOS arm64 prefixes get empty skeleton manifests so clients
  fall back to source silently. CloudFront manifest paths are invalidated after
  each publish.
- Added private PyPI index management for python.acidgenomics.com. New
  `pypi.py` publishes Acid Genomics Python packages to an S3 + CloudFront
  PEP 503 index served at the domain root, via `koopa app python publish`,
  `publish-docs`, and `reindex`.
- Moved AWS account ID and private S3 bucket names out of source code into
  `.env`, loaded lazily via helpers in `aws.py` (`aws_account_id()`,
  `koopa_s3_bucket()`). All installers and `cran.py`/`pypi.py` now resolve
  these at call time rather than at import.

Minor changes:

- Improved antigravity-cli installer and updated its version-check logic to
  use the Google auto-updater manifest.
- Put `.luarc.json` under version control (LuaLS configuration for VS Code).
- Normalized the Apache-2.0 `LICENSE` text to the canonical upstream wording.
- Updated app versions across the registry, bumped the bootstrap version, and
  refreshed shell completions.
- Reorganized bundled Claude Code skills and rules (internal tooling).

## koopa 0.21.0 (2026-06-19)

Major changes:

- Switched the license from AGPL-3.0 to Apache-2.0. The `LICENSE` file was
  rewritten and `pyproject.toml` now declares `license = "Apache-2.0"`.
- Added graceful handling of stale tmux servers over SSH. New `tmux.py` module
  compares the running server's binary version against the on-disk bundled
  `tmux` and, when they differ, `warn_tmux_stale()` emits the exact
  `tmux kill-server` remedy — it never auto-kills sessions.
  `reload_tmux_config()` hot-reloads config via `source-file`, pushing
  `KOOPA_COLOR_MODE` into the server's global environment first so the
  initial-palette `if-shell` block picks up the current mode.
- Improved cross-shell configuration parity and eliminated interactive-shell
  startup lag. Reworked elvish, nushell, fish, and PowerShell configuration;
  fixed fish color-mode detection and PowerShell starship activation.
  Eliminated lag introduced by the `is-aws-ec2` hostname check executing on
  every interactive bash and zsh login.
- Expanded upstream version checking. `version_check.py` gained a
  `repology.org` fallback for the Savannah non-GNU mirror and `man-db` (so
  a single mirror outage no longer fails the check), plus dedicated version
  checks for the 1Password CLI (AgileBits update API) and Antigravity CLI
  (Google auto-updater manifest).

Minor changes:

- Improved `atuin` configuration and promoted `bash-preexec` to a first-class
  managed app (the preexec/precmd hook mechanism atuin relies on in bash).
- Improved chezmoi configuration handling.
- Reorganized the bundled Claude Code configuration — split inline lessons into
  dedicated skills and path-scoped rules to reduce always-loaded token cost.
- Updated app versions across the registry and refreshed shell completions.
- Fixed an empty-`except` block flagged in code review.

New apps:

- `antigravity-cli` (1.0.10) — Google Antigravity AI agent CLI, the successor
  to Gemini CLI. Installs the `agy` binary from content-addressed GCS
  artifacts with per-platform SHA-512 verification. Non-default.
- `bash-preexec` (0.6.0) — preexec/precmd functions for bash. Default.

## koopa 0.20.0 (2026-06-13)

Major changes:

- Hardened 1Password CLI (`op`) support. The `_1password_cli` installer now
  generates vendor shell completions (bash, zsh, fish, powershell) offline at
  install time via `op completion <shell>`, writing them into the app prefix's
  `share`/`etc` completion dirs. Completion generation is best-effort — a
  failure never aborts the install. Added `link_in_powershell_completions` in
  `install.py` to symlink PowerShell completions into a central directory
  (wired into `install_app` and `repair_app_symlinks`), a new
  `activate-completions.ps1` to auto-source them at shell startup, and new
  `activate-op` functions across bash, zsh, fish, and POSIX sh.
- Added `koopa app claude audit-tokens`. Reports the approximate token cost
  of always-loaded Claude config (`~/.claude/CLAUDE.md` and
  `~/.claude/rules/**/*.md`), separating always-loaded files from path-scoped
  rules (those with `paths:` YAML frontmatter, which load only when matching
  files are open). Accepts `--max-tokens N` to exit non-zero when the
  always-loaded subtotal exceeds the threshold.
- Improved shell parity for fish and PowerShell. Added matching `activate-*`
  functions for bat, dircolors, docker, julia, lesspipe, micromamba, pipx,
  pyenv, pyright, python, rbenv, ripgrep, ruby, and tealdeer, plus
  `add-to-manpath-start` / `add-to-manpath-end` core helpers, bringing fish
  and PowerShell closer to the bash/zsh activation feature set.
- Gated color mode correctly inside tmux. `is-light-mode` now reads the live
  `KOOPA_COLOR_MODE` value from `tmux show-environment -g` (authoritative
  per-server state) before falling back to the `~/.cache/koopa/color-mode`
  file, and `activate-color-mode` unconditionally re-derives the mode whenever
  `$TMUX` is set. Added a cache-file fallback to `_os_appearance_mode_linux`
  for headless Linux hosts where no desktop portal or gsettings endpoint
  answers.
- Switched `gget` from the conda-package installer to the python-package
  installer (PyPI). The `python` runtime is now a direct dependency, and
  `linux-arm64` support is added.

Minor changes:

- Hardened bash completion activation: unset `BASH_COMPLETION_VERSINFO` before
  sourcing koopa's framework so it wins over a system bash-completion already
  sourced at login, ensuring the 2.12 `_comp_initialize` API matches the
  completion files on `BASH_COMPLETION_USER_DIR`.
- Fixed zsh `compinit` stale-cache bug: the fast path (`compinit -C`, reuse
  dump) now checks whether any file in koopa's central `site-functions` dir is
  newer than `.zcompdump`, and falls back to a full `compinit` if so. A
  newly-linked completion is picked up in the next zsh session rather than
  waiting up to 24 hours.
- Removed `mise` and `television` shell activation functions across bash, zsh,
  fish, and PowerShell (both are non-default apps; the activation stubs were
  unused).
- Updated app versions across the registry and refreshed shell completions.

## koopa 0.19.0 (2026-06-07)

Major changes:

- Built zsh from source (5.9.1) for reproducible, version-pinned installs.
  Zsh is no longer installed by default; use `koopa install zsh` if needed.
- Introduced `soft_dependencies` field in `app.json` to distinguish optional
  from required dependencies, allowing flexible app configurations without
  forcing transitive installs.
- Overhauled automatic dark/light color-mode switching. Added a new
  `koopa configure user color-mode` command that detects the OS appearance at
  call time (never trusts inherited environment), then runs the full
  main → work → private dotfiles apply sequence (with `KOOPA_DOTFILES_SKIP_PULL`
  set) and hot-reloads any running tmux server. Fixed a shared-cache race in the
  macOS launchd watcher where new shells writing `~/.cache/koopa/color-mode`
  before the agent fired caused it to exit early without re-rendering templates;
  the watcher now guards on a separate `color-mode-applied` marker. Hardened
  `configure user dotfiles` and `opt/dotfiles/install` to always derive
  `KOOPA_COLOR_MODE` from the OS before every `chezmoi apply`, so stale
  long-running processes can no longer clobber rendered files. Extended the zsh
  `precmd` hook to re-source the Dracula Pro palette on appearance changes so
  already-open shells get live syntax-highlight and autosuggestion color updates.
  Added a Linux systemd user service (`koopa-color-mode-sync.service`) that
  subscribes to the XDG portal `SettingChanged` signal (with a `gsettings
  monitor` fallback) and invokes `koopa configure user color-mode` on appearance
  changes. Interactive shells now invoke `koopa configure user color-mode`
  synchronously when the cached mode is stale, so file-driven theme consumers
  (bat, starship, delta) are re-rendered before they read their config files;
  non-interactive shells keep the original background spawn. A
  `KOOPA_COLOR_MODE_SYNCING` guard prevents re-entrant sync.
- Improved dark/light color mode detection for VS Code, Posit Workbench, and
  Positron. Added a `TERM_PROGRAM=vscode` guard to skip the OSC 11 terminal
  background query in xterm.js-based terminals, where the response leaks
  `^[\` (the String Terminator) into terminal output. Falls back to the
  cached `~/.cache/koopa/color-mode` value, consistent with the tmux path.
- Added support for parallel app installs. Multiple apps can now be installed
  concurrently across worker processes. Child processes run in a new
  `noninteractive` mode that captures output to a per-app log without touching
  the terminal, leaving the parent in full control of progress rendering.
  Failures are reported structurally — the failing app's log tail is surfaced
  directly without embedding multi-line text in exception messages — and the
  run aborts on first failure. Worker crashes (pickling errors, OOM) are caught
  and surfaced gracefully.
- Migrated binary package hosting to `artifacts.acidgenomics.com`.
- Added `atuin` as the recommended shell history tool, bound to Ctrl+R.
  `mcfly` is now deprecated with `atuin` as its successor.

Minor changes:

- Improved progress bar display for `koopa develop check-app-versions`.
- Fixed `dotfiles` installer handling and configuration.
- Improved version checks across managed apps.
- Updated app installers.
- Scoped AI agentic coding tools to major vendors only (Anthropic, Google,
  OpenAI, Microsoft, Amazon). Community OSS tools are out of scope.
- Updated Claude Code configuration, primarily in `dotfiles`.
- Removed mcfly color-handling activation code (`activate-mcfly`,
  `activate-mcfly-colors`) across bash, zsh, and fish now that `atuin` is the
  default history tool and `mcfly` is deprecated.
- Added `koopa develop color-mode-audit` — parses the color-mode sync log and
  exits non-zero when it detects light↔dark thrash (configurable `--threshold`,
  default 4 consecutive alternating applies). Supports both the macOS log file
  and Linux `journalctl`.

New apps:

- `1password-cli`.
- `age`.
- `ansible-core`.
- `ast-grep`.
- `atuin`.
- `bcl-convert` (replaces `bcl2fastq`).
- `choose`.
- `clickhouse`.
- `dask`.
- `datafusion`.
- `dbt` (plus adapters: `dbt-bigquery`, `dbt-databricks`, `dbt-postgres`,
  `dbt-redshift`, `dbt-snowflake`).
- `fastfetch` (replaces `neofetch`).
- `helix`.
- `jj`.
- `just`.
- `lazygit`.
- `mise`.
- `rustqc`.
- `television`.
- `topgrade`.
- `valkey`.
- `yazi`.

## koopa 0.18.0 (2026-05-31)

Major changes:

- Overhauled color mode handling across all supported shells (Bash, Zsh, Fish,
  Elvish, Nushell, PowerShell, POSIX sh). Color mode detection now uses
  `COLORFGBG` and terminal-query approaches with a new
  `terminal-is-light-background` helper, and the `is-light-mode` function is
  available in all shell languages. Added `activate-color-mode-sync` for
  reactive color updates and `activate-mcfly-colors` for mcfly theme
  synchronization.
- Optimized shell activation speed by eliminating subshell forks from the
  activation path. Replaced `_koopa_boolean_nounset` with inline `[[ -o
  nounset ]]`, inlined `add-to-path-start` deduplication logic fork-free,
  replaced `_koopa_bin_prefix`/`_koopa_opt_prefix` calls with direct variable
  expansion, and optimized `duration-start`/`duration-stop` functions.
- Reworked Homebrew code: consolidated brew helper functions into `brew.py`,
  simplified the Homebrew installer, and improved sudo handling for brew
  operations.
- Hardened bash and zsh activation for Ghostty terminal, adding proper
  `TERM_PROGRAM` detection in shell headers.

Minor changes:

- Improved consistency of `has_sudo` checks across the codebase; consolidated
  admin detection logic in `system.py`.
- Improved Dracula color theme configuration for macOS user preferences.
- Removed broken BBEdit preference writing for BBEdit 16+ (macOS sandboxing
  prevents external writes to app containers).
- Fixed `bumpver` version bump logic.
- Improved version checks and run updates.
- Modernized R configuration handling.
- Resolved RStudio configuration issues.
- Updated JupyterLab app version.
- Updated GitHub Copilot CLI instructions.
- Added `koopa app claude archive-plans` subcommand for archiving claude plan
  files by date.
- Added `activation-fork-audit` and `activation-speed-test` developer commands
  with pytest integration.
- Added `sshd` configurer.

New apps:

- `bat` (now installed by default).
- `github-copilot-cli`.

## koopa 0.17.0 (2026-05-23)

Major changes:

- Added shell activation functions for Elvish, Nushell, PowerShell, and Fish:
  `activate-ca-certificates`, `activate-conda`, and `activate-direnv`, improving
  parity with Bash/Zsh.
- Heavily hardened the bootstrap system: added `libffi` to the bootstrap chain
  (Python `_ctypes` module now verified at build time), added Perl
  build-from-source fallback when system Perl is missing `IPC::Cmd`, added
  return-code checking on all `make`/`./configure` steps, improved Lmod-aware
  PATH handling, and improved RHEL 8 support.
- Added standalone `uninstall.sh` script that removes koopa without requiring
  the Python runtime.
- Added Xcode Command Line Tools version checks and improved broken RPATH
  detection in `koopa check`.
- Added vendor backend support for downloading and pushing source mirrors and
  binary packages from private infrastructure (custom S3 buckets or a generic
  HTTP(S) repository). Configure via `etc/koopa/vendor.json`. Supports
  `vendor_first` and `vendor_only` pull strategies.
- Reworked Emacs distribution support. `spacemacs`, `doom-emacs`, and
  `emacs-prelude` are now installed as shared apps under `app/` with wrapper
  scripts, replacing the per-user install model. Each distribution stores
  mutable data (packages, builds) in `$XDG_DATA_HOME` rather than inside the
  managed app tree.
- Converted all Emacs shell functions (activation, aliases, prefix lookups) to
  Python. Removed 40+ Bash/Zsh/POSIX shell function files across
  `lang/bash/`, `lang/sh/`, and `lang/zsh/`.
- Added `koopa configure user` support for `spacemacs`, `doom-emacs`, and
  `emacs-prelude`. First-launch configuration is triggered automatically from
  the wrapper scripts.
- Spacemacs installer now patches the `.lock` file to use MELPA-only archives
  (GNU ELPA is network-blocked in corporate environments). The configurer
  creates `compat` and `spinner` stub packages so MELPA dependencies that
  declare GNU ELPA shims are satisfied.
- Doom emacs wrapper now sets `DOOMLOCALDIR` to `$XDG_DATA_HOME/doom`, keeping
  all mutable state outside the immutable git-cloned source tree.
- Added `koopa app brew install-bundle` subcommand for installing from the
  user's Brewfile (`$XDG_CONFIG_HOME/homebrew/brewfile`).

Minor changes:

- Improved `koopa system info` platform output.
- Improved runtime dependency cleanup for removed apps (with unit tests).
- Reworked R configuration handling; removed from-source R and Ruby app
  installers in favor of system/package-manager installs.
- Removed `cloudbiolinux` app support.
- Fixed `pyenv`, `gnupg`, and STAR version-key installers.
- Increased conda timeout.
- Improved `koopa configure` CLI and `format-app-json` developer command.
- Ensured Ruby and Perl version bumps are tracked in `app.json`.
- Added detached HEAD detection.
- Reworked app dependency handling in install scripts.
- Improved RPATH detection and stale app trigger logic.
- Added `etc/koopa/app-categories.json` for app categorization.
- Fixed fontconfig build failures.
- Fixed Perl rename regression.
- Fixed transitive recursive linkage bug.
- Fixed git install issue.
- Fixed `homebrew-bundle` installer (`--no-lock` flag removed, not valid for
  `brew bundle install`).
- Improved conda environment resolution on slow file systems (NFS).
- Hardened cleanup logic for old app versions on NFS.
- Improved `mirror-src` cleanup and caching.
- Increased download timeout for slow mirrors.
- Improved generation-completion and `update-docs` developer commands.
- Fixed `mirror-src` and Perl package handling.
- Ensured Python venv is preferred when available, with `tqdm` fallback for
  progress display.
- Removed `spacevim` installer (deprecated in favor of spacemacs).
- Removed `prelude-emacs` installer (replaced by `emacs-prelude`).
- Removed `vim` source installer (now uses conda-forge package).
- Removed `_go_pkg.py` and `bootstrap.py` dead installer modules.

New apps:

- `emacs-prelude`.

## koopa 0.16.0 (2026-05-09)

Major changes:

- Completed migration of all CLI dispatch from Bash to native Python. The
  `koopa app`, `koopa system`, and `koopa develop` command trees are now
  100% Python with zero Bash fallback.
- Reduced the Bash function library to 182 activation-critical functions
  (down from ~1,400). Removed all non-activation functions that have been
  ported to the Python `koopa` package.
- Removed the unused `env.py` module (28 Bash activation functions that had
  no callers in the Python package) and `shell/find.py`.
- Made `lang/bash` fully isolated from `lang/sh` — Bash now has its own
  copies of all activation functions and does not depend on POSIX shell.
- Reworked Bash function library from a flat alphabetical layout (`common/a/`,
  `common/b/`, etc.) to a semantic directory structure (`activate/`, `alias/`,
  `assert/`, `core/`, `export/`, `is/`, `locate/`, `macos/`, `prefix/`,
  `xdg/`).
- Reworked POSIX shell (`lang/sh`) function library to use semantic layout.
- Made Zsh function library (`lang/zsh`) independent from POSIX shell. Zsh now
  has its own `functions.sh` cache file and no longer depends on `lang/sh`.
- Optimized shell activation and function caching. Split the monolithic
  `activate.sh` file into individual function files.
- Build output is now hidden by default behind a spinner with elapsed timer.
  The last 100 lines of the build log are shown on failure. Use `--verbose`
  to see full build output. CMake/ninja and meson builds display
  `[current/total]` step progress when output is captured.
- Added archive validation via magic bytes (gzip, bzip2, xz, zstd) to catch
  corrupt or HTML-masquerading downloads from mirrors.
- Added GNU and Savannah mirror fallback system — automatically retries with
  canonical mirrors when `ftpmirror.gnu.org` or Savannah mirrors return
  invalid archives.
- Added recipe revision system for forcing rebuilds when build recipes change
  without a version bump. Uses `"revision"` key in `app.json` and
  `.install/revision` marker file.
- Added `--all-system` flag to `koopa update` for opt-in system-level updates
  requiring admin access. System updates are no longer run by default.
- Added `koopa run` subcommand. All 46 standalone utility scripts previously
  in `bin/` (e.g., `find-and-replace`, `download`, `extract`, `ip-address`)
  are now dispatched via `koopa run <command>`.
- Deprecated `koopa header bash`. Scripts using
  `source "$(koopa header bash)"` must be updated — the command now errors
  with a deprecation message.
- Added Nushell and Fish shell activation support (`lang/nushell/`,
  `lang/fish/`) with direnv, fzf, starship, and zoxide integration.
- Version source of truth moved from `VERSION` file to `pyproject.toml`.
  The `VERSION` file has been removed.
- `openssl` is now an alias of `openssl4` (version 4.0.0).

New apps:

- `bumpver`.
- `elvish`.
- `powershell`.

Minor changes:

- Installer framework now runs in a temporary directory, preventing build
  artifacts from being left in the user's working directory.
- Failed installs now clean up their prefix directory automatically, preventing
  stale empty directories from blocking retry attempts.
- Failed binary linkage (missing expected binaries after build) now cleans up
  the prefix directory and opt symlink, ensuring the app is detected as
  not installed on the next update.
- Dependency checks now verify the `opt/` symlink (created on successful
  install) rather than the `app/` directory, which can exist from failed
  installs.
- Added `check_broken_app_installs()` to `koopa system check`, which detects
  app directories with missing opt symlinks or empty prefixes from failed
  installs.
- Added `--all` flag to `koopa reinstall` for rebuilding all installed apps.
- Added `--non-default` flag to `koopa uninstall` for removing all
  non-default apps at once.
- Added `--no-revdeps` flag to `koopa reinstall` to skip automatic stale
  reverse dependency rebuilds.
- Extended process locking to `koopa uninstall`, preventing concurrent
  install/uninstall operations.
- Hardened `_update_venv()` against missing venv python, added ownership
  checks, and cleanup on failure.
- Shell bootstrap now validates that the Python interpreter actually works
  (imports `lzma` and `subprocess`) rather than just checking the executable
  bit.
- `activate_app()` now resolves `alias_of` from `app.json`, fixing activation
  of aliased apps like `python` -> `python3.14` in all installers.
- Added `.editorconfig` to enforce project indentation conventions (2-space
  for JSON, 4-space for Python and shell).
- Fixed `download_extract_cd` to descend into the single extracted
  subdirectory, matching the `--strip-components=1` behavior.
- Fixed `install_ruby_package` to prefer koopa-installed Ruby over system Ruby.
- Fixed Python 2 style `except` syntax in `download.py` that prevented the
  urllib fallback from triggering on curl failures.
- Fixed Perl version checker to filter out odd minor versions (development
  releases), only tracking stable even-minor releases.
- Fixed readline build error where `pkg-config --libs ncurses` was not
  receiving the build environment with `PKG_CONFIG_PATH`.
- Fixed pkg-config build failure on newer Apple Clang due to
  `-Wint-conversion` error.
- Fixed libidn download by specifying correct `package_name="libidn2"`.
- Fixed man-db build by adding `--disable-setuid` and `--program-prefix=g`
  to installer args.
- Removed `corepack` from node binary list (dropped in Node.js 25).
- Fixed bootstrap script reliability with atomic install and improved
  fallback Python discovery.
- Removed defunct `list-dotfiles` and `list-programs` system list subcommands.
- Added `PYTHON_BUILD_MIRROR_URL` support in `install-app`.
- Improved header consistency across shell includes.
- Optimized OS handling in completion logic.
- Added `koopa develop shellcheck` support for linting shell scripts.
- Added `koopa develop conda-candidates`, `reset-revisions`, `orphan-apps`,
  and `push-all-app-builds` developer subcommands.
- Auto-generated `koopa.1` man page from the Python CLI tree, replacing the
  hand-maintained ronn file.
- Added `src_url` field to `app.json` for all source-built apps, enabling
  standardized source mirroring.
- `ty` is now a default app (installed automatically).
- Switched `vim` and `duckdb` from source builds to conda-forge packages.
- App pruning messages are now summarized by default; use `--verbose` to see
  individual paths.
- Added automated app version checking system for tracking upstream releases.
- Added broken symlink detection and cleanup to system checks.
- Reworked cache handling for improved reliability.
- Completely reworked shell completion system — pre-built Bash, Zsh, and Fish
  completion scripts are now generated from the Python CLI tree and distributed
  in `share/`. Completion files are loaded at shell activation rather than
  generated at runtime.
- Fixed homebrew updater.
- Fixed macOS system R and Python framework cleanup.
- Improved Debian configuration and admin detection consistency.
- Added `description` field to all entries in `app.json`.
- Added `reason` field to outdated app output in `koopa system check`,
  explaining why an app is considered outdated.
- Added mirror-src caching support to `koopa develop` for faster
  offline/repeated source uploads.
- Improved download timeout handling with per-request timeouts and better
  retry logic.
- Reduced CMake build parallelism to avoid OOM kills on memory-constrained
  systems.
- Hardened `koopa install` against attempted use on Windows platforms.
- Improved NGS library batch alignment handling.
- Removed 57 apps that are no longer needed (build-only dependencies replaced
  by conda packages, deprecated tools, or unused libraries). Notable removals
  include `armadillo`, `gdal`, `graphviz`, `harfbuzz`, `imagemagick`,
  `libgit2`, `libheif`, `mold`, `tree-sitter`, and `udunits`.
- Fixed `man1` binary linkage in `app.json`.

App version updates:

- `ack` 3.9.0.
- `air` 0.9.0.
- `apache-spark` 4.2.0.
- `apr` 1.7.6.
- `aspell` 0.60.8.2.
- `aspera-connect` 4.2.19.956.
- `autoconf` 2.73.
- `autodock-vina` 1.2.6.
- `automake` 1.18.1.
- `aws-cli` 2.34.41.
- `aws-mountpoint-s3` 1.22.3.
- `azure-cli` 2.85.0.
- `bc` 1.08.2.
- `binutils` 2.46.0.
- `bioconda-utils` 4.4.0.
- `blast` 2.17.0.
- `boost` 1.91.0.
- `bottom` 0.12.2.
- `btop` 1.4.7.
- `bustools` 0.45.1.
- `c-ares` 1.34.6.
- `claude-code` 2.1.126.
- `commitizen` 4.13.10.
- `conda` 26.3.2-2.
- `convmv` 2.06.
- `coreutils` 9.11.
- `curl` 8.20.0.
- `dash` 0.5.13.3.
- `databricks-cli` 0.299.0.
- `difftastic` 0.69.0.
- `du-dust` 1.2.4.
- `ed` 1.22.5.
- `elfutils` 0.195.
- `ensembl-perl-api` 116.
- `entrez-direct` 25.3.
- `exiftool` 13.55.
- `expat` 2.8.0.
- `ffmpeg` 8.0.1.
- `flac` 1.5.0.
- `fontconfig` 2.16.0.
- `freetype` 2.14.3.
- `gatk` 4.6.2.0.
- `gawk` 5.4.0.
- `gcc` 16.1.0.
- `gdbm` 1.26.
- `gemini-cli` 0.40.1.
- `genomepy` 0.16.3.
- `gentropy` 3.2.0.
- `gettext` 1.0.
- `gffutils` 0.14.
- `gget` 0.29.0.
- `ghostscript` 10.7.0.
- `git-lfs` 3.7.1.
- `gitui` 0.28.1.
- `glib` 2.88.1.
- `gnupg` 2.5.19.
- `gnutls` 3.8.13.
- `go` 1.26.2.
- `grep` 3.12.
- `groff` 1.24.1.
- `gzip` 1.14.
- `htseq` 2.1.2.
- `huggingface-hub` 1.13.0.
- `hugo` 0.161.1.
- `icu4c` 78.3.
- `illumina-ica-cli` 2.45.0.
- `ipython` 9.13.0.
- `jfrog-cli` 2.103.0.
- `jupyterlab` 4.5.7.
- `krb5` 1.22.2.
- `latch` 2.71.2.
- `ldns` 1.9.0.
- `less` 700.
- `libassuan` 3.0.2.
- `libcbor` 0.13.0.
- `libedit` 20251016-3.1.
- `libfido2` 1.17.0.
- `libgcrypt` 1.12.2.
- `libgpg-error` 1.60.
- `libiconv` 1.19.
- `libidn` 2.3.8.
- `libksba` 1.6.8.
- `liblinear` 2.50.
- `libpcap` 1.10.6.
- `libpng` 1.6.58.
- `libtasn1` 4.21.0.
- `libtiff` 4.7.1.
- `libunistring` 1.4.2.
- `libxml2` 2.15.3.
- `libxslt` 1.1.45.
- `llvm` 22.1.4.
- `lsd` 1.1.5.
- `lzip` 1.26.
- `m4` 1.4.21.
- `mamba` 2.6.0.
- `man-db` 2.13.1.
- `marimo` 0.23.4.
- `mdcat` 2.7.1.
- `mpc` 1.4.1.
- `mpdecimal` 4.0.1.
- `mpfr` 4.2.2.
- `mypy` 1.20.2.
- `nano` 9.0.
- `ncbi-sra-tools` 3.4.1.
- `neovim` 0.12.2.
- `nettle` 4.0.
- `nextflow` 26.04.0.
- `nim` 2.2.10.
- `ninja` 1.13.2.
- `nmap` 7.99.
- `node` 25.8.2.
- `openssh` 10.3p1.
- `oracle-instant-client` 21.21.0.0.0-1.
- `parallel` 20260422.
- `patch` 2.8.
- `pcre2` 10.47.
- `perl` 5.43.10.
- `pinentry` 1.3.2.
- `pixman` 0.46.4.
- `postgresql` 18.3.
- `pymol` 3.1.0.
- `pyrefly` 0.63.1.
- `pyright` 1.1.409.
- `quarto` 1.9.37.
- `r` 4.6.0.
- `r-devel` 89993.
- `r-xcode-openmp` 19.1.5.
- `rbenv` 1.3.2.
- `rclone` 1.74.0.
- `ripgrep-all` 0.10.10.
- `rmate` 1.5.9.
- `rstudio-server` 2026.04.0-526.
- `rsync` 3.4.2.
- `ruby` 4.0.3.
- `scalene` 2.2.1.
- `scanpy` 1.12.1.
- `screen` 5.0.1.
- `sd` 1.0.0.
- `sed` 4.10.
- `shellcheck` 0.11.0.
- `snakefmt` 1.1.0.
- `snakemake` 9.20.0.
- `sqlfluff` 4.1.0.
- `sqlite` 3.53.0.
- `star-fusion` 1.15.1.
- `starship` 1.25.1.
- `subread` 2.1.1.
- `swig` 4.4.1.
- `tcl-tk` 9.0.4.
- `tealdeer` 1.8.1.
- `temurin` 25.0.3+9.
- `texinfo` 7.3.
- `tqdm` 4.67.3.
- `tree` 2.3.2.
- `ty` 0.0.34.
- `units` 2.27.
- `vim` 9.2.0433.
- `which` 2.23.
- `xorg-libsm` 1.2.6.
- `xorg-libx11` 1.8.13.
- `xorg-libxext` 1.3.7.
- `xorg-xorgproto` 2025.1.
- `xorg-xtrans` 1.6.0.
- `xsra` 0.2.28.
- `zenith` 0.14.3.

## koopa 0.15.1 (2026-04-29)

New apps:

- `gemini-cli`.

Minor changes:

- Switched `google-cloud-sdk` installer to Conda.
- Improved `nextflow` installer to correctly define Java path.
- Fixed OpenSSL 4 build errors with `openldap`.
- Improved error catching from Python scripts.
- Hardened Python against spurious `SyntaxWarning` messages triggered by the
  AWS CLI.
- Wired in Python and R system checks.
- Improved bootstrap messaging and version tracking.

App version updates:

- `asdf` 0.19.0.
- `claude-code` 2.1.123.
- `cmake` 4.3.2.
- `fzf` 0.72.0.
- `gdal` 3.12.4.
- `gh` 2.92.0.
- `google-cloud-sdk` 566.0.0.
- `gseapy` 1.2.1.
- `htop` 3.5.1.
- `hugo` 0.161.0.
- `lesspipe` 2.25.
- `nextflow` 25.10.4.
- `openblas` 0.3.33.
- `openldap` 2.6.13.
- `perl` 5.42.2.
- `py-spy` 0.4.2.
- `pyenv` 2.6.28.
- `ruff` 0.15.12.
- `streamlit` 1.57.0.
- `ty` 0.0.33.
- `uv` 0.11.8.
- `wget` 1.25.0.
- `wget2` 2.2.1.
- `zlib` 1.3.2.

## koopa 0.15.0 (2026-04-24)

Major changes:

- Significantly streamlined the app catalog, reducing from 308 to 162 managed
  apps. Removed many rarely used and specialized apps (e.g., `anaconda`,
  `apache-airflow`, `apache-spark`, `azure-cli`, `emacs`, `gcc`, `julia`,
  `llvm`, `rust`, `salmon`, `samtools`, and many others) to focus on a curated
  core set of tools.
- Ported core Bash functions to a new Python package (`koopa`), located under
  `lang/python/src/koopa/`. This includes modules for app management, system
  checks, configuration, installation, downloads, and more.
- Added `pyproject.toml` with Python 3.14 as the minimum required version.
- Restructured app installer definitions from
  `lang/bash/include/install/common/shared/` into a top-level `app/` directory,
  with each app in its own versioned subdirectory.
- Removed support for macOS Intel (x86_64). ARM64 (Apple Silicon) is now the
  only supported macOS architecture.
- Added a bootstrap install mode for initial system setup.
- Reworked the system bootstrap approach for improved reliability.
- Migrated from `openssl3` to `openssl` as the primary OpenSSL build, with
  initial `openssl4` build support.
- Updated default Python from 3.11 to 3.14, with migration through 3.12 and
  3.13 intermediate versions.
- Reworked Python installer to use `uv` for package management.
- Removed `chemacs` dependency; reworked Emacs distribution handling.

New apps:

- `aws-azure-login`, `bandit`, `bash-completion`, `bash-language-server`,
  `bpytop`, `btop`, `claude-code`, `commitizen`, `databricks-cli`,
  `difftastic`, `direnv`, `du-dust`, `eza`, `fd-find`, `gdc-client`, `gitui`,
  `gperf`, `httpx`, `huggingface-hub`, `ipython`, `jupyterlab`, `m4`, `mcfly`,
  `mosaicml-cli`, `mypy`, `openssl`, `poetry`, `postgresql`, `pyflakes`,
  `pylint`, `pyrefly`, `pyright`, `pytest`, `python3.13`, `python3.14`,
  `radian`, `ruff`, `snakefmt`, `sphinx`, `sqlfluff`, `tealdeer`, `tqdm`, `ty`,
  `uv`, and `zoxide`.

Minor changes:

- Hardened direnv activation for macOS VS Code.
- Improved starship shell activation.
- Improved conditional firewall handling for environments with restricted
  network access.
- Added self-healing support for stale app installations.
- Built `databricks-cli` with Go instead of Python.
- Reworked `kallisto` build to compile from source.
- Fixed `os_id` error that led to incorrect platform-specific app filtering.
- Reworked Node.js to build using bundled dependencies; pinned to LTS version
  for better Linux support.
- Improved `hdf5` to provide pkg-config files.
- Reworked `gfortran` support for macOS.
- Migrated some Rust apps to Conda where possible.
- Switched Perl installer to updated URL.
- Added `direnv` support for project environments.
- Added Python virtual environment pinning.
- Reworked dotfiles configuration and integration.
- Numerous app version updates across the entire catalog.

## koopa 0.14.0 (2023-09-01)

Major changes:

- New apps: `gitui`, `libconfig`, `luigi`, `openldap`, `pbzip2`, and `walk`
  (renamed from `llama`).
- Removed apps: `llama` (renamed to `walk`) and `visual-studio-code-cli`.
- Reworked language / package manager-specific installers: Conda packages,
  GNU apps, Go packages, Haskell packages, Node packages, Python packages,
  Ruby packages, and Rust packages.
- App installer function now sets `LIBRARY_PATH`, which can be picked up in
  `make` install scripts. Note that this needs to be unset when installing GCC.
- `koopa_decompress` and `koopa_extract` now attempt to use pbzip2 (for bzip2)
  and pigz (for gz) for parallel processing when possible.

Minor changes:

- App updates: `ack`, `apache-airflow`, `apache-spark`, `armadillo`, `aws-cli`,
  `azure-cli`, `bashcov`, `binutils`, `bioconda-utils`, `blast`, `boost`,
  `bottom`, `broot`, `brotli`, `bustools`, `ca-certificates`, `chezmoi`,
  `cmake`, `coreutils`, `csvtk`, `deeptools`, `difftastic`, `doom-emacs`,
  `ensembl-perl-api`, `flac`, `flake8`, `fmt`, `fqtk`, `freetype`, `gcc`,
  `gettext`, `gffutils`, `gget`, `gh`, `git`, `git-lfs`, `glib`, `gmp`, `gnupg`,
  `gnutls`, `google-cloud-sdk`, `googletest`, `graphviz`, `grex`, `groff`,
  `gseapy`, `gzip`, `hdf5`, `hexyl`, `hugo`, `icu4c`, `imagemagick`, `ipython`,
  `julia`, `krb5`, `latch`, `ldc`, `less`, `libassuan`, `libconfig`, `libedit`,
  `libidn`, `libksba`, `libluv`, `libpng`, `libssh2`, `libtiff`, `libxcrypt`,
  `libxml2`, `libzip`, `lmod`, `lsd`, `luigi`, `mamba`, `miller`, `mpfr`,
  `ncbi-sra-tools`, `ncbi-vdb`, `nghttp2`, `nim`, `nushell`, `openbb`,
  `openldap`, `openssh`, `oracle-instant-client`, `pandoc`, `parallel`,
  `pbzip2`, `pigz`, `poetry`, `prettier`, `pycodestyle`, `pyenv`, `pyflakes`,
  `python3.11`, `r-devel`, `radian`, `ripgrep-all`, `rstudio-server`, `ruff`,
  `ruff-lsp`, `rust`, `sambamba`, `scalene`, `screen`, `seqkit`, `spacemacs`,
  `spacevim`, `sqlite`, `star`, `subread`, `tar`, `temurin`, `tree`, `vim`,
  `vulture`, `walk`, `wget2`, `xorg-libpthread-stubs`, `xorg-libx11`,
  `xorg-libxcb`, `xorg-xcb-proto`, `xorg-xorgproto`, `xxhash`, `xz`, `yaml-cpp`,
  `yapf`, `zellij`, and `zlib`.
- Added app locator functions for `CC`, `CXX`, pbzip2, and pigz.
- Reworked app subshell handling.
- Reworked temporary CMake build location to be consistency out of the source
  directory in `koopa_cmake_build` install calls.
- Reworked `koopa_docker_prune_all_images` to not list `buildx` images.
- Improved linkage when installing `ncbi-sra-tools`.

## koopa 0.13.5 (2023-08-15)

Minor changes:

- App updates: `anaconda`, `aws-cli`, `black`, `chezmoi`, `csvtk`, `curl`,
  `doom-emacs`, `dotfiles`, `emacs`, `fmt`, `go`, `gtop`, `harfbuzz`, `hugo`,
  `jupyterlab`, `latch`, `libarchive`, `libgit2`, `lmod`, `meson`, `mold`,
  `multiqc`, `nextflow`, `node`, `nushell`, `ont-bonito`, `ont-dorado`,
  `openssl3`, `pandoc`, `pyenv`, `pygments`, `quarto`, `ruff`, `snakemake`,
  `spacemacs`, `starship`, `vulture`, `yq`, `zoxide`.
- Added support to deparallelize builds in `koopa_cmake_build`.
- Updated GNU FTP mirror back to canonical URL, now that Emacs update has
  successfully propagated.
- Increased the number of `X` characters in `koopa_mktemp`, to avoid warnings
  seen with Ubuntu 22.
- The `black` installer now includes `blackd`, which is very useful for live
  code formatting in PyCharm.
- System R installer now includes pandoc on Debian.
- The tbb installer deparallizes CMake to avoid issues on Linux.

## koopa 0.13.4 (2023-07-28)

Major changes:

- Removed support for `python3.10`. Updated `google-cloud-sdk` and `latch` to
  depend on `python3.11`.
- Improved internal consistency of `aws` cli command syntax and JSON return.

Minor changes:

- Updated apps: `anaconda`, `aws-cli`, `broot`, `chezmoi`, `conda`,
  `difftastic`, `gh`, `google-cloud-sdk`, `gum`, `htslib`, `latch`,
  `libarchive`, `lmod`, `multiqc`, `node`, `nushell`, `openbb`, `pandoc`,
  `pyenv`, `rclone`, `ruff`, `samtools`, `snakemake`, `tbb`, and `visidata`.
- Reverted `prettier` from 3.0.0 back to 2.8.8 to avoid breaking changes with
  JSON sorting plugin.
- Renamed `koopa_aws_ec2_suspend` to `koopa_aws_ec2_stop`, matching the current
  syntax conventions of AWS CLI.
- Add notes on GENCODE handling during salmon indexing and quant. We're working
  on improving the sanitization of GENCODE FASTA files to avoid identifier
  issues related to usage of the non-standard `|` delimiter instead of spaces,
  which will be deployed in a pending `r-acidgenomes` package update.

New functions:

- `koopa_aws_ec2_list_running_instances`: List currently running EC2 instances.
- `koopa_aws_ec2_map_instance_ids_to_names`: New convenience function that
  returns mappings of AWS EC2 instance identifiers to defined human-friendly
  names (aliases).

## koopa 0.13.3 (2023-07-17)

New apps: `blast`, `jless`, `ronn-ng`, and `wget2`.

New binaries:

- `ip-info`: Detailed information on current IP address, including city,
  organization, and timezone. Returned in JSON format.

Major changes:

- `koopa_download` function has been overhauled and simplified to only wrap
  `curl`. Support for `wget` engine has been dropped from this function.
- Improved R system configuration.
- Improved cross-platform and cross-shell compatibility of some convenience
  aliases, most notably `conda` and `z` (for zoxide).

Minor changes:

- Fixed typo in `koopa_aws_s3_delete_versioned_glacier_objects` name.
- The `koopa install` command now supports positional arguments with `--all`
  and `--all-binary` flags set.
- Definition lists are no longer bold by default.
- `koopa_docker_run` now allows unauthenticated pulls from AWS ECR. To enable
  authenticated pulls, ensure that `AWS_ECR_ACCOUNT_ID`, `AWS_ECR_PROFILE`, and
  `AWS_ECR_REGION` environment variables are defined.
- Binaries are now only pushed consistently when `--push` flag is set.
- Relaxed apt configuration for new Debian 12 instances.

## koopa 0.13.2 (2023-06-28)

Major changes:

- Added support for salmon quantification directly from BAM files. Using this
  code to process Nanopore output aligned with minimap2.
- Improved handling of FASTQ symlinks in kallisto and salmon functions.
- Improved parameterization of `koopa_sub`, ensuring that both regex and fixed
  modes work as expected.
- Apps that depend on Node no longer attempt to burn in module path.

Minor changes:

- Updated Posit package manager (for R) snapshot to 2023-06-23.
- Reworked `ont-dorado` install support, using pre-built binaries instead of
  attempting to install from source using CMake.
- Simplified and reworked file rename functions: `koopa_rename_camel_case`,
  `koopa_rename_kebab_case`, `koopa_rename_snake_case`.
- Removed support for `curl7`, now that we can convince R that `curl` 8 is OK.
- `extract` and `find`: Improved handling of hidden dot files when using GNU
  find, which we detected when attempting to install `ont-dorado` inside a Linux
  Docker instance.
- Export of `EDITOR` value now only defines koopa vim when it is installed.
- `koopa_is_ssh_enabled` no longer errors if `ssh` is not installed.
- Fixed cryptic R build error seen on macOS (4.3.1) that was due to usage of
  GNU binutils `ar` instead of system `ar`.
- Added support for locating `gunzip` and `minimap2`.
- Relaxed Renviron PATH checks for directory paths that may not exist.
- Homebrew updater now untaps deprecated `homebrew/cask-drivers` tap.
- Our `koopa_dot_clean` function now uses `koopa_find` internally.
- R system configuration now removes legacy `Makevars.site` file on Linux.

New installers:

- Added install support for `libaec`, which is now a dependency for `hdf5`.
- Added install support for `mold`.

## koopa 0.13.1 (2023-06-02)

Major changes:

- Reworked `decompress` and `extract` functions. Added support for additional
  compression formats, including brotli, lz4, lzip, and zstd.

Minor changes:

- Removed `decompress` from koopa bin. We recommend using `extract` instead,
  which supports multiple archive formats, including compressed files.
- Removed install support for `yarn`, which is now bundled inside of `node`.
- Renamed `defaults` configuration to `preferences` on macOS.
- Renamed `defaults` configuration to `base` on Debian.
- Added `ca-certificates` activation function.
- Improved time zone configuration handling on Debian systems not booted with
  systemd (e.g. Latch Pods).
- Hardened extraction steps inside of installers, where applicable.

New installers:

- Added support for `apache-arrow`, `krb5`, `ldns`, `libcbor`, `libfido2`,
  `libxcrypt`, `p7zip`.

## koopa 0.13.0 (2023-05-25)

This is a big update, with thousands of changes since our prelease stable
0.12.1 release in 2021. Documentation explaining these changes in more detail
will be added to the main koopa website in the next few months.

Major changes:

- Added install support for hundreds of commonly used programs.
- Added application-specific functionality in the CLI under `koopa app`.
- Dotfiles are now version pinned. These can be configured by first installing
  with `koopa install dotfiles` and then configuring using
  `koopa configure user dotfiles`.
- Renamed and reorganized internal function library. Bash scripts are now
  consistently prefixed with `koopa_`. Note that POSIX shell scripts are
  prefixed with `_koopa_`.

Major changes:

- Removed automatic dotfiles installation from main installer.

## koopa 0.12.1 (2021-10-05)

Major changes:

- Improved internal subshell handling, which now avoids the duplicate tmux
  session messages seen on EC2 instances.
- Internal `install_app` function now provides better support for non-default
  `--prefix` handling, which is useful for configuration on AWS EC2 instances.
  In particular, this is useful for installing large programs onto internal
  volumes, such as bcbio-nextgen.
- `aws_s3_sync`: Improved array handling of `--exclude` patterns.
- `generate_ssh_key`: Defaulting back to `id_rsa` instead of `id_ed25119`, which
  still has better general compatibility support on AWS, in particular with
  regard to CodeCommit. May revert back in a future update, but now is not
  the time.
- Improved the consistency (i.e. standardized) the configuration of language-
  specific package libarries, including Julia, Nim, Node, Perl, Python, R,
  Ruby, and Rust.
- Improved Docker install support on Debian 10 and Ubuntu 20.

Minor changes:

- Simplified Homebrew activation and R configuration on Linux.
- Updated RSPM CRAN snapshot to 2021-10-05.
- Added installation and auto-completion support for `nim` and `nim-packages`.
- Homebrew link fixes for `nghttp2`/`libnghttp2` and `python@3.9`.
- Miscellaneous package version updates in `variables.txt`.
- Updated conda recipe versions and added `mirdeep2` to bioinfo recipes.
- `python_get_pkg_versions`: Split out this function, which is shared in
  pip installer calls during standard Python package install, and in our
  `r-reticulate` virtualenv generator.
- `init_dir`: Improved detection and handling of input containing user home
  directory abbreviated as `~`.
- Emacs needs to be in path for our Doom Emacs updater.
- Improved consistency of kallisto and salmon output directory handling in
  their respective `index` functions.
- Simplifed Emacs locator function approach on macOS.
- Shared profile configuration file in `zzz-koopa.sh` should use `.` instead
  of `source` in the call, which is POSIX-compliant.
- Improved support for Prelude Emacs.

## koopa 0.12.0 (2021-09-21)

Major changes:

- All functions supporting long flag arguments (e.g. `--argument=VALUE`) now
  also support the `--argument VALUE` positional variant, which are easier to
  code inside Python/R wrapper functions.
- Added single-end sample processing support for kallisto and salmon.
- Improved Homebrew (Linuxbrew) support for Linux. Split out the brewfiles into
  separate files that we can share across Linux and macOS. This is still a bit
  of a work in progress, and may change in the future. In particular, support
  for Homebrew on ARM Linux is currently quite poor and helps development help.
- Reworked and improved AWS CLI utility functions. In particular, `aws_s3_ls`
  is improved to better pick out directories and files, using `awk` now
  internally. All AWS functions now support non-default CLI profiles, either
  using `AWS_PROFILE` global variable, or `--profile` argument.
- Hardened `PATH` and `PKG_CONFIG_PATH` inside of install and update function
  calls, where applicable.
- Reverted use of `_koopa_conda_alias` back to full conda activation inside of
  interactive shells. Use of this approach was resulting in weird behavior on
  Debian 11 ARM test AWS AMI image.

Minor changes:

- `run-kallisto` is now a symlink to `run-kallisto-paired-end`, and
  `run-salmon` is now a symlink to `run-salmon-paired-end`.
- Our default `condarc` file inherited by conda now uses capitalized `True`
  and `False` values, recommended by Bioconda. Also disabling auto update of
  conda in this config by default.
- Improved auto-completion support for main `koopa` program.
- Improved conda detection support inside of active R session.
  See `Rprofile.site` file for details.
- Updated RSPM snapshot from 2021-07-01 to 2021-09-21.
- Increased default timeout in R configuration.
- Improved configuration when handing off to r-koopa package.
  See `header.R` file for details.
- All case switch statement arguments are now quoted, where applicable.
- Improved CLI handoff to r-koopa.
- Renamed `is_git` function to `is_git_repo`.
- Added draft support for Debian 11 Bullseye release.
- Reorganized installer functions, adding an additional level of nesting in
  directory hierarchy.
- Internal koopa coreutils functions now support long `--sudo` argument instead
  of simply using `-S`, which is more readable.
- Added more internal program locator functions.
- Improved functions that extract program versions.
- Miscellaneous improvements to non-interactive and interactive shell activation
  functions.
- Improved handling of Emacs configuration on macOS.

Removed functions:

- Removed `indrops-i5-sample-index-counts`, which has been migrated to r-koopa
  package instead.

## koopa 0.11.1 (2021-07-12)

Minor changes:

- Updated Python dependencies. Also updated other versions as recommended by
  latest Homebrew update.
- Updated r-koopa dependency to 0.1.20.
- Updated RStudio Package Manager (RSPM) to 2021-07-01.

## koopa 0.11.0 (2021-06-28)

This is a significant release that overhauls a number of functions in the Bash
library, with the intent to improve standardization of app configuration.

Major changes:

- Overhauled and significantly improved completion support for main `koopa`
  script on Bash and Zsh. Added support for nested completion of `install`
  and `uninstall` here, which is very useful for quickly identifying which
  install scripts are supported for a specific platform (e.g. macOS or Linux).
  Internally reduced the complexity by simplifying the number of calls to
  `COMPREPLY`.
- Reworked main shell activation script defined in `activate` file. This now
  defines some standard POSIX functions internally, and then hands off to
  POSIX shell library inside of POSIX header file to complete the activation
  process. This helps improve configuration consistency when `koopa` is
  called externally outside of our Bash or Zsh configuration files.
- Improved standardization (and consistency) of installer functions by
  using new `install_app` and `uninstall_app` wrapper functions. These help
  improve the consistency of linking into `app/` and `opt/` subdirectories
  inside of koopa installation.
- Hardened coreutils and other commonly used external programs with function
  wrappers, with the intent to improve consistency across platforms. This
  applies primarily to GNU coreutils, which can be distributed instead as
  BSD variants on some platforms (e.g. macOS, Busybox). These wrappers are
  named with `locate_*` prefix internally in the Bash library.
- Added initial support for Julia package management with
  `koopa install julia-packages`.
- Reworked `julia-packages`, `perl-packages`, `r-packages`, `ruby-packages`,
  and `rust-packages` structure in `app/`. These now contain versioned
  subdirectories consistently, similar to installed apps. The latest version
  is now linked into `opt/`.

Minor changes:

- Added support for new Rocky Linux distribution, which aims to replace
  CentOS 8 for HPC configurations.
- Updated multiple dependency version checks. Refer to `include/variables.txt`
  for a diff of all specific changes.
- Updated R RSPM CRAN shapshot for Linux to 2021-06-16 in `Rprofile.site` file.
- Hardened R CRAN binary check on macOS in `Rprofile.site` file.
- Renamed `current-bioc-version` to `current-bioconductor-version`.
- Renamed `current-bcbio-version` to `current-bcbio-nextgen-version`.
- Removed `tldr` custom code, in favor of using Rust `tealdeer` to manage
  tldr look-ups.
- Prefixed all `venv-*` exported scripts and functions with `python-*`.
- Removed `goalie::isCleanSystemLibrary` check inside of R script header,
  which can be overly strict. This check currently fails on Debian/Ubuntu
  CRAN binaries for R 4.1.0.
- Simplified conda environment handling in `activate_conda_env` function.
- Initial commit of `koopa_find` internal function, which attempts to use
  Rust `fd` instead of GNU `find` when possible.
- Improved support for multiple Emacs configurations (e.g. Spacemacs,
  Doom Emacs, etc.) using chemacs2 approach.
- Reorganized R configuration files, to better support new 4.1 release.
- Reworked some linter checks that are called by `koopa system test`.
  Some of these checks will migrate to new AcidLinter package in the future.

## koopa 0.10.2 (2021-05-18)

Minor changes:

- R configuration updates to provide compatibility with R 4.1. Refer to
  `Renviron.site` files for configuration changes. Note that R configuration
  defined in `etc/` is now versioned to support 4.1 in addition to 4.0, 3.6,
  and devel releases.

## koopa 0.10.1 (2021-05-16)

Major changes:

- Reworked shell detection and export of `KOOPA_SHELL`, `SHELL` variables
  during activation. This now should consistently return the full path to the
  current shell application, including in subshells.
- Improved consistency of Miniconda (default) and Anaconda installs.
- The `koopa_downloader` function now calls `wget` instead of `curl` when
  under qemu emulation (e.g. ARM Docker image running on x86 Intel machine).
  This is not common but helps avoid edge case issues with curl currently
  crashing with a segfault for some HTTPS URLs that fail specifically when
  called in qemu emulation environment. This was noted to happen with the
  `repo.anaconda.com` server, for example.

Minor changes:

- Updated the dependency versions for recommended conda bioinfo environments.
- Reworked the `conda_create_bioinfo_envs` function to use a dictionary
  approach, which better supports a lot of variables in use. Added some more
  tools potentially useful for enrichment (i.e. MIME Suite) and for single-cell
  and spatial analysis.
- Now wrapping calls to `conda` in a variable, in case we want to dynamically
  switch to using mamba when mamba is installed.
- Potentially empty arrays have been appended with `:-`, to avoid some potential
  issues with Bash running in `-u` (no unbound variable) mode.
- Reverted Docker builds to check for builds older than 7 days instead of 30
  by default.
- The `docker_run` function now supports a `--bind` argument, enabling bind
  mode of the current working directory.
- Internal `*has_sudo` functions have been renamed to `*is_admin` instead,
  which makes more sense for a root user.
- Improved error message when attempting to install on macOS with ancient Bash.
- Updated Conda installer to use Python 3.9, which now also provides initial
  support for aarch64 (ARM) platform in addition to x86.

## koopa 0.10.0 (2021-05-11)

Major changes:

- This release introduces a overhaul to the internal app install engine defined
  in the `koopa_install_app` function. Primarily this helps improve app
  installation consistency into `app/<version>/<name>` with subsequent
  unversioned links in `opt/<name>`, similar to the current approach used in
  the Homebrew package manager.
- Migrated all app installer code from `include/install` into the main Bash
  function library. These get defined internally (as `__koopa_install_bash`,
  for example). Then they are called from `koopa_install_bash`, which
  subsequently hand off to `koopa_install_app` for improved linkage and
  permission consistency.
- The main `koopa_install_app` installer function now hardens `PATH`,
  `PKG_CONFIG_PATH` and other variables for improved installation handling.
- App installs now rely on koopa opt (e.g. `/opt/koopa/opt/<name>`) and
  Homebrew opt (e.g. `/usr/local/opt/<name>`) for app installs. This really
  helps improve installation recipes to build successfully on macOS.
- Reworked the Perl, Python, R, Ruby, and Rust package configuration. Now all
  of these link consistently into koopa opt (e.g. `/opt/koopa/opt/r-packages`
  for R; `/opt/koopa/opt/python-packages` for Python). Packages should never
  get installed into the system site libraries and/or inside Homebrew.
- R site configuration has been updated to use the same path for `R_LIBS_SITE`
  and `R_LIBS_USER`. If `R_LIBS_USER` is not the same, RStudio Server will now
  create an unwanted user package directory. This is not the case with base R
  or the RStudio app on macOS.
- Added macOS dark/light mode detection support. The shell session now sets
  the `KOOPA_COLOR_MODE` variable, which can get picked up in supported iTerm2
  and Vim configurations. We currently recommend using Dracula for dark mode
  and Solarized Light for light mode where possible. This currently applies to
  our Vim and Spacemacs (Emacs) configurations.
- Reworked main activation script.
- Improved completion handling support for Bash.

Minor changes:

- Multiple updates to dependency package versions.
- Updated r-koopa check to v0.1.18.
- Improved consistency of `--reinstall` flag handling for app installs.
- Improved dircolors handling on macOS.
- Removed some exported apps in `PATH` that are not frequently used.
- Improved architecture support (i.e. x86, ARM) in some install scripts.
- GDAL installer no longer attempts to install Python code, which links into
  system site library, no matter the Python configuration.
- Hardened internal downloader function (`koopa_download`) to ignore manual
  user cURL configuration defined in `~/.curlrc`.

## koopa 0.9.4 (2021-04-09)

Major changes:

- Reworked activation of GNU coreutils on macOS, significantly speeding up
  the loading time.
- Useful GNU utitiles on macOS from Homebrew are now defined as aliases
  (e.g. 'gcp' is aliased to 'cp'). The original BSD variants are consistently
  prefixed with 'bsd' (e.g. 'bsdcp' for 'cp').

Minor changes:

- Updated system dependency checks. Now intentionally errors when attempting
  to run inside a Docker image.
- Shared `Rprofile.site` configuration is now respectful of quiet mode,
  defined with either '--quiet', '-q', or '--silent' flags.

## koopa 0.9.3 (2021-03-31)

Minor changes:

- Improved activation speed of Homebrew GNU utilities on macOS.
- Updated dependency versions.

## koopa 0.9.2 (2021-03-30)

Major changes:

- Improved support for 64-bit ARM (AArch) in addition to x86. Installers and
  other platform-specific scripts now use `koopa_arch` function internally
  when applicable. Note that ARM is still not well supported in some
  bioinformatic workflows, RStudio installers, and conda.

Minor changes:

- Updated package versions supported by installers.
- Improved shared R profile configuration to suppress messages regarding manual
  CRAN configuration that now pop up with the BiocManager update.

## koopa 0.9.1 (2021-03-01)

Minor changes:

- Reorganized some internal Bash functions.
- Improved and hardened functions that can enable passwordless sudo or sudo
  via Touch ID on macOS.
- Updated package version checks to support more libraries, such as cairo,
  harfbuzz, and imagemagick. These checks are defined in the r-koopa package.

## koopa 0.9.0 (2021-02-16)

- Installer now defaults to `/opt/koopa` instead of `/usr/local/koopa`.
- Reworked organization of "cellar" and "app" prefixes. Removing the usage of
  "cellar", since this is a Homebrew-specific idiom. Instead koopa will now
  use "app" for versioned installed, and a nested "opt" directory for
  unversioned symlinks, similar to the approach used by Homebrew.
- Removed autojump activation support in favor of zoxide, which is faster.
- Massive rework of internal shell script function library, which is now
  defined inside `lang/shell` (see `bash` and `posix` subdirectories).
- Offloaded some functionality to koopa R package, which can be installed
  if necessary with `koopa install r-koopa`.

## koopa 0.8.9 (2020-10-09)

Minor changes:

- Improved internal code that checks for unstaged changes in current Git repo.
- Updated r-koopa dependencies.
- Updated RSPM snapshot to 2020-10-06.

## koopa 0.8.8 (2020-10-06)

Minor changes:

- Upgraded Python from 3.8.5 to 3.9.0.
- Upgraded GDAL from 3.1.2 to 3.1.3.

## koopa 0.8.7 (2020-10-05)

Minor changes:

- Updated RSPM to 2020-10-01 snapshot.
- Updated check against Ruby version.

## koopa 0.8.6 (2020-09-22)

Minor changes:

- Updated bcbio-nextgen version to 1.2.4.

## koopa 0.8.5 (2020-09-18)

Minor changes:

- `koopa header`: Added support for R. Input is no longer case sensitive.
- Improved broot activation support on macOS.
- Updated OpenJDK to 15.
- Updated RStudio Package Manager (RSPM) snapshot to 2020-09-16.
- Updated GDAL, Go, and htop versions.

## koopa 0.8.4 (2020-09-09)

Minor changes:

- Improved `install-rust-packages`, pinning to specific Rust versions.
  User can define custom packages to install as positional arguments, following
  the conventions used for `install-python-packages`.
- Activation fix for broot on macOS. The location of the br activation script
  has changed recently.
- broot configuration is now under Git in the dotfiles repo.

## koopa 0.8.3 (2020-09-08)

New software recipes:

- Added install support for bpytop.

Minor changes:

- Updated r-koopa dependency to 0.0.7 from 0.0.4.
- Updated htop installer to use new forked repo.
- Updated RStudio Package Manager (RSPM) snapshot to 2020-09-01.
- Miscellaneous software version updates: Aspera Connect, GDAL, PROJ.

## koopa 0.8.2 (2020-09-02)

New software recipes:

- Added taglib cellar recipe. Also added dependency support for Debian,
  Fedora, and RHEL.

Minor changes:

- Added support for `koopa fix-zsh-permissions`.
- Miscellaneous software dependency version updates.

## koopa 0.8.1 (2020-08-25)

Minor changes:

- Updated r-koopa dependency from 0.0.1 to 0.0.4.
- Use single quotes in shell when possilble, to pass lintr checks.
- Cleaned up comments in `Rprofile.site` file.
- Draft support for pytaglib installation.
- `drat`: Switched default path to `~/monorepo/drat`.
- Updated pinned `pip` dependency version.

## koopa 0.8.0 (2020-08-18)

This release migrates all internal Bash code to functions in a shared library.

Major changes:

- Repackaged all internal Bash code inside exported scripts to function library
  in `shell/bash`. Refer to scripts inside `bin` or `sbin` for examples.
- Split out internal Python code into new separate Python package.
- Split out internal R code into new separate R package.

New scripts:

- Now exporting: `convert-utf8-nfd-to-nfc`, `current-bcbio-version`,
- `delete-adobe-bridge-cache`, `docker-remove`, `docker-run-wine`, `drat`,
  `file-count`, `find-and-move-in-sequence`, `git-rm-submodule`, `install-pip`,
  `install-ruby-packages`, `jekyll-serve`, `line-count`, `move-files-in-batch`,
  `rename-snake-to-kebab`, `rsync-ignore`, `update-r-config`, `url-encode`,
  `venv-create`, `youtube-mp3`, `youtube-thumbnail`.
- New macOS scripts: `brew-outdated`, `clean-launch-services`, `ifactive`,
  `install-pytaglib`, `list-launch-agents`, `merge-pdf`.
- New Raspbian scripts: `install-pihole`, `install-pivpn`.

Removed scripts:

- Removed unnecessary exported scripts: `docker-build-all-batch-images`,
  `emacs-vanilla`, `emacs24`, `install-chrohmm`, `nvim-vanilla`,
  `rename-fq-to-fastq`, `sha256`, `tar-c`, `tar-x`, `update-google-cloud-sdk`,
  `update-python-packages`, `vim-vanilla`.

Minor changes:

- Tightened up internal R code used for `koopa check-system` and `koopa list`.
- Simplified version checks inside R header.
- Working toward improving roff documentation (inside `man` directories) using
  [ronn](https://github.com/rtomayko/ronn).
- Improved Wine installer on Debian and Fedora.
- Reorganized and reworked bcbio scripts for Linux.

## koopa 0.7.0 (2020-07-15)

This is a pretty major update, where a lot of the internal functions have been
overhaluled and improved.

Major changes:

- Documentation has been migrated into `man`-compatible format, and are now
  saved in `man/man1/`. These are accessible per program via the `--help`
  flag, which now spawns `man` internally. Python scripts still use the
  argparser help format.
- Renamed all internal shell functions with `koopa_` prefix instead of previous
  `koopa_` prefix. Note that we always want to use an internal prefix, so we
  don't accidentally mask any system functions defined for bash and/or zsh
  loaded by other program scripts. For example, be careful not to mask
  `deactivate` for Python venv.

Minor changes:

- Reorganied bcbio admin scripts previously defined for Azure VMs. Migraged
  these scripts to Linux `sbin/`.

## koopa 0.6.0 (2019-10-14)

New scripts:

- Added syntactic naming scripts: `camel-case`, `kebab-case`, `snake-case`, and
  `make-names`. These scripts support file renaming via glob matching with the
  `--rename` flag. They call the [syntactic][] R package internally.
- `install-rstudio-server-pro`: Added support for RStudio Server Pro
  installation on Fedora / RHEL.
- `download-cran-latest`: Pull down the latest R package release from CRAN.
- Added support for RefSeq genome with `download-refseq-genome`. Can get current
  RefSeq release version with `refseq-version` script.
- `install-python-pip`: Quickly install `pip` into current Python library.
- Added cellar scripts for: `genrich`, `lua`, `luarocks`, `neofetch`, `rmate`,
  `shellcheck`, and `sra-tools`.
- Added internal version detection scripts via the shell for multiple programs,
  including bash, bioconductor, clang, condam docker, emacs, etc.
  See `system/include/version` for scripts.

Major changes:

- Improved prompt string configuration support and colors for git, conda
  environent, and Python virtual environment (venv) names. The internal code
  has been consolidate and simplified, for improved consistency between bash
  and zsh shells. Note that bash uses "$" prefix, whereas zsh uses "%".
- Now defining pykoopa Python import internally in the package, making it easier
  to share functions across Python scripts exported in `bin/`.
- Updated dotfiles configuration to use pylint and flake8 for Python checks.
  See separate dotfiles repo for changes.
- Improved conda environment creation scripts. New `conda-create-env-bioinfo`
  automatically sets up multiple useful environment for bioinformatics.
  Added general `conda-create-env` and `conda-remove-env` scripts for quick
  environment creation and deletion.
- Renamed and reworked genome download scripts:
  `ensembl-fasta`, `ensembl-gtf` merged into `download-ensembl-genome`;
  `flybase-fastq`, `flybase-gtf` merged into `download-flybase-genome`;
  `gencode-fastq`, `gencode-gtf` merged into `download-gencode-genome`.
- Renamed rsync scripts for Azure VM admin. Now prefixed with `rsync-*`.
- Added additional internal POSIX functions, including assert checks.
- GNU coreutils are now included in PATH for macOS, when installed via
  [Homebrew][]. Normally they are prefixed with "g" on macOS instead.

Minor changes:

- Added 'download-' prefix to FASTA and GTF download scripts.
- Improved Emacs `emacs` and `spacemacs` configuration files inside the dotfiles
  repo, based on some issues seen in the Emacs GUI on macOS.
- Added R lintr config to check R scripts.
- System linter used for CI checks can now check against Python scripts.
- Migrated away from `source "$(koopa header bash)"` method to sourcing internal
  functions via a relative path instead.
- Removed some unused scripts: `extract-fastq`, `ffmpeg-*`, `gzip-dir`.
- Added draft configuration of 24-bit terminal color support with `terminfo`.

## koopa 0.5.6 (2019-09-18)

New scripts:

- `gencode-fasta` and `gencode-gtf` Python scripts for downloaded GENCODE
  genome annotations. Currently supports _Homo sapiens_ and _Mus musculus_.
- (Azure) `link-msigdb`: Shared MSigDB file annotation utility.

Minor changes:

- Improved global activation of general exports, including `EDITOR`, which
  defines the default text editor. "vim" is recommended by default but "emacs"
  is also a good choice.

## koopa 0.5.5 (2019-09-09)

Major changes:

- Updater now checks for: oh-my-zsh, spacemacs symlinks in config directory.

Minor changes:

- Added install support for ChromHMM.
- Bug fix for directory creation in Python cellar script.
- ZSH configuration improvements.

## koopa 0.5.4 (2019-09-05)

Minor changes:

- Improved alias handling for zsh configuration.
- Added additional useful aliases and functions from Stephen Turner's oneliners
  guide for bioinformatics.
- Initial configuration support for autojump, currently limited to zsh. Will
  test and add bash support in a future update.

## koopa 0.5.3 (2019-08-28)

Minor changes:

- Improved zsh activation and oh-my-zsh configuration handling when koopa is
  active inside `/etc/profile.d/` on Linux (i.e. RHEL 7).

## koopa 0.5.2 (2019-08-18)

This release improves prompt consistency between zsh and bash.

Minor changes:

- Reworked prompt string configuration. Now automatically updates correctly
  when either a conda environment or Python virtual environment are loaded.
  Removed shell version and disk usage from the prompt.
- Updated zsh shell configuration to use our custom, more minimal koopa prompt
  instead of Pure prompt. This prompt is visually identical to our bash PS1.
- Reduced the number of available string returns from main `koopa` function.
  Instead, these are now called more consistently using internal prefixes.
  (e.g. `koopa_cellar_prefix` instead of `koopa cellar-prefix)`.

## koopa 0.5.1 (2019-08-15)

Minor changes:

- Bug fixes for koopa activation inside a subshell (e.g. tmux or slurm queue).

## koopa 0.5.0 (2019-08-14)

Major changes:

- Koopa now attempts to source user configuration files prior to activation.
  This enables better passthrough of user-defined configuration variables.
- Simplified dotfiles configuration handling. Now need to install manually using
  `--dotfiles` flag or can use `install-dotfiles` script after installation.
- Fixed shell configuration when `EDITOR="emacs"`.

## koopa 0.4.6 (2019-08-01)

New scripts:

- `ftp-mirror`: Script that helps quickly mirror an FTP directory using wget.
- `install-rcheck`: Utility for quickly checking R packages.

Minor changes:

- Reworked the file paths of some dot files related to vim and zsh config.
- Improved `docker-run-image` workdir configuration.
- Improved shell checks, following shellcheck 0.7 release updates.
- Relaxed checks in Debian and Fedora headers when running as sudo user.

## koopa 0.4.5 (2019-07-29)

Minor changes:

- Improved detection and handling of unbound variables during installation and
  activation of koopa.

## koopa 0.4.4 (2019-07-28)

New scripts:

- `ffmepeg-alac-to-flac`, `ffmepeg-flac-to-alac`: Lossless audio conversion.
- `move-into-dated-dirs-by-filename`: Automatically move files containing a
  date (e.g. `2019-07-28-12-01-59.txt`) into dated subdirectories
  (e.g. `2019/07/28/`).
- `move-into-dated-dirs-by-timestamp`: Automatically move files into a dated
  subdirectory according to its timestamp.
- `sox-downsample`: Utilty script for easily downsampling high resolution audio.

Darwin (macOS)-specific:

- `delete-adobe-bridge-cache`: Delete Adobe Bridge cache files.
- `dotfile-icloud`: Dot file utility for linking from iCloud, instead of our
  dotfiles git repo.
- `update-defaults`: Utility for setting recommended defaults. Modifies some
  finder settings, screen shots path, etc.

Debian-specific:

- `install-git-lfs`: Utility script for installing Git LFS.

Fedora-specific:

- Added additional packages to install via yum by default.
- `install-cellar-gdal`: New recipe required to install rgdal R package.
- `install-cellar-proj`: New recipe required to install rgdal R package.

Major changes:

- Installation will now clone private scripts and docker recipes. The activation
  script now knows to look for these and will add `bin/` directories to `PATH`.

Minor changes:

- Reworked linter engine to check for maximum of 80 characters per line.
- Improved internal update timestamp consistency across files.
- Improved shared Renviron and Rprofile site configuration files.

## koopa 0.4.3 (2019-07-25)

New scripts:

- `docker-run-image`: Useful utility script for booting a Docker image.
- `patch-bcbio`: Utility for patching bcbio development installation from
  GitHub codebase.
- `upgrade-bcbio`: Utilty for upgrading bcbio on a virtual machine.

## koopa 0.4.2 (2019-07-12)

Minor changes:

- Improved automatic XDG configuration in `~/.config/koopa`. Needed to update
  configuration of R symlink.

## koopa 0.4.1 (2019-07-11)

Major changes:

- Removed support for ksh. This shell does not support usage of `local`
  variables inside of functions, which are tremendously useful, and prevent
  accidental variable overwrites. Therefore, we're restricting support for
  bash and zsh at the moment.
- Improved Fedora install scripts to support RHEL 8. Also updated Docker install
  script to support RHEL 8.

Minor changes:

- Harden scripts to pass shellcheck.
- Switch back to using `-n` instead of `! -z` consistently for POSIX code.
  Double checking, this works correctly with latest version of ZSH.
- Sort arrays using `mapfile`, which is recommended by shellcheck.
- Improve shebang detection inside recursive shellcheck script.
- Added fixme/todo comments detection in linter script.
- Updated recommended program versions.
- Improved version checks inside `check.R` script.

New programs:

- Added `copy-bam-files` utility, which makes it easier to quickly set up an
  IGV session, which requires both `*.bam` and `*.bam.bai` files. Previously,
  this was named `cp-bam-files`.

## koopa 0.4.0 (2019-06-13)

This is the first release supported to work when installed at `/usr/local`.
This enables shared shell configuratino of all users, via configuration in
`/etc/profile` (or `/etc/profile.d/`) instead of relying on `.bash_profile`.

Major changes:

- koopa now checks for root and doesn't attempt to activate.
- Improved dotfile initialization, and no files are overwritten by default.
- Reworked `install` script, and added usage accessible via `--help`.
- Added `uninstall` utility script.
- Reworked activation scripts to support multi-user config.
- Reworked shared script header approach.
- Improved automatic `/etc/` configuration.

Minor changes:

- `KOOPA_PREFIX` path is always expanded, and symlinks are now resolved.
- Improved Travis CI testing approach.
- Reorganized workflow scripts.
- Split out functions into individual scripts.

## koopa 0.3.6 (2019-06-05)

Major changes:

- Improved update script.
- Install koopa using simply `install` instead of `INSTALL.sh`.
- Improved attempt at dotfiles auto-linking during `install` call.
- Improved OS-specific PATH exports.
- Switched to using `KOOPA_BUILD_PREFIX` and `KOOPA_TMP_DIR` variables for
  build scripts.

New programs:

- `sudo-install-amzn-base`: Recommended initial setup for Amazon Linux 2.
- `sudo-install-debian-base`: Recommended initial setup for Debian.
- `sudo-install-fedora-base`: Recommended initial setup for Fedora.
- `sudo-update-system` scripts for supported operating systems.
- `sudo-install-perl-rename`
- `sudo-install-shiny-server`

Minor changes:

- Removed attempt at automatic bcbio install detection for Azure. Consider
  linking current release as recommended in bcbio install instructions.
- Hardened some additional unbound variables detected in the activation scripts.
- Reworked bash and zsh activation steps. Namely, removed `init.sh` file.
- Disabled `set +x` for some scripts, which was used for testing.
- Renamed pre-flight check scripts.
- Hardened zsh setup scripts, using `[[` instead of `[` consistently.
- Miscellaneous early return fixes, e.g. for conda and virtualenv detection.
- Renamed RHEL scripts to use Fedora instead. Improved check support for distros
  that extend Fedora, such as RHEL 7 and Amazon Linux 2.
- Simplified shellcheck installation across distros.
- Improved conda installation messages.

## koopa 0.3.5 (2019-06-04)

This version introduces a fair number of changes, in preparation for future
v0.4 release series. They should be breaking changes, so we indicated this as
a point release instead.

Major changes:

- koopa now clones Mike's dotfiles repo as a submodule, in `dotfiles/`.
- Moved install scripts from `install/` into nested inside `bin/` instead.

Minor changes:

- Reorganized exported scripts in `bin/` directory.
- Improved platform checks and related messages.
- Moved `sudo-*` scripts into nested `sudo/` directory, to allow conditional
  access in `$PATH` export for sudo users only.
- Improved `check-versions` script to determine if R is installed. Added
  additional improvements to the R code for these checks.
- Azure: `rsync-azure-files`: Now excluding `work/` directories, for bcbio.
- Initial setup of sudo scripts for RHEL 7.
- Improved information shown in `koopa-info` script.

New programs:

- `install-doom-emacs`: Setup script for doom-emacs.
- `install-genrich`: Install Genrich caller for ChIP/ATAC-seq.
- `install-python-virtualenv`: Updated to support Python 3.
- `install-rmate`: Useful utility for opening remote scripts in VS Code.
- `install-spacemacs`: Install script for spacemacs (emacs+vim editor).
- `youtube-mp3`, `youtube-thumbnail`: New `youtube-dl`-related utility scripts.

Additional files:

- Added support files for fedora `ldconfig` in `etc/ld.so.conf.d/`.
  This are particularly useful for configuring programs installed at
  `/usr/local`, and for R to correctly pick up library dependencies.

## koopa 0.3.4 (2019-05-24)

- Improved version dependency checks.
- Added new `check-versions` program, for additional version checks.
- Improved build scripts in `install/` to use `/tmp/` for temp files.
- New build scripts: bash, coreutils, gnupg, openssl, pass, r, rstudio-server,
  and zsh.
- Now using a shared `__init__.sh` script for simpler build dependency checks.

## koopa 0.3.3 (2019-05-08)

- Renamed all exported scripts to no longer use file extensions. This makes
  transitioning any bash scripts to python easier, without breaking names.
- Reworked `shellcheck-recursive` to check for shell shebang, rather than
  relying on the file extension.
- Rewrote `download-fasta` and `download-gtf` in Python instead of Bash.

## koopa 0.3.2 (2019-04-18)

- Improved build scripts, and hardened some intended for RedHat Linux.
- Updated genome build information.
- Improved bcbio scripts and custom genome builds.
- New exported scripts: `ip-address.sh`, `vim-sort.sh`.
- Added script to build Python from source for RedHat.

## koopa 0.3.1 (2019-03-19)

- Updated to Ensembl release to 95.
- Updated GENCODE to release human 29 / mouse M20.
- Updated FlyBase to 2019_01.
- `git-pull-all.sh`: Added `git fetch` call.
- Improved build configuration scripts: emacs, git, gsl, openssl, tmux.
- Added bcbio system configuration files (bcbio_system.yaml).
- Improved default run template for bcbio RNA-seq.

## koopa 0.3.0 (2019-02-20)

This release overhauls the previous activation method. Refer to the README
for details on how to reconfigure your shell profile.

- Changed activation method to use `activate.sh` script at top of repo.
- Improved support for ksh and zsh shells. Added Travis CI checks.
- Added native support for zsh pure prompt, including async script. These files
  are saved in `zsh/fpath/`.
- Reorganized bcbio configuration scripts and templates.
- Completely overhauled system activation method. Additional shell
  configuration, including prompt string customization is now disabled by
  default. Refer to the installation instructions for details on how to enable
  this new optional `extra` mode.
- Reorganized installer scripts exported in `bin/` including conda scripts,
  `reset-permissions.sh`, `sudo-yum-update.sh`, etc.

## koopa 0.2.8 (2019-02-12)

- Migrated darwin (macOS)-specific scripts from bash repo to koopa.
- Migrated Harvard O2 and Harvard Odyssey HPC scripts here from bash repo.
- Added `rsync-azure-files.sh` script for working with Azure Shares (Samba).
- Added `autopad-samples.sh` script.
- Added `bash-strict-mode.sh` script.
- Added `md5sum.sh` script.
- Reorganized other scripts accessible via `bin/`.
- Reorganized activation and system scripts, in preparation for 0.3 release.

## koopa 0.2.7 (2019-02-04)

- Improved shellchecks on workflows.
- Split out some activation steps into separate scripts.

## koopa 0.2.6 (2019-01-23)

- Added back ".sh" extension for all exported scripts.
- Updated Travis CI configuration to use shellcheck.
- Reorganized and improved workflow scripts.

## koopa 0.2.5 (2019-01-07)

- Updated installation instructions to recommend cloning to `~/.koopa`.
- Conda now will only activate when `CONDA_DEFAULT_ENV` is set in environment.
  This improves handling in situations for user accounts where we don't want
  to activate conda in a shared environemnt (e.g. bioinfo account on Azure).

## koopa 0.2.4 (2019-01-09)

Major changes:

- Reworked activation script to use POSIX instead of bash conventions. Notably,
  this involves switching to `[` from `[[`.
- Early return using `return` instead of `exit` when koopa is already active,
  to prevent accidental lockout on a remote SSH connection.

Minor changes:

- Improved support for ZSH in activation script.
- Initial commit of `NEWS` file.
- Now checking on Travis CI only against master branch.

## koopa 0.2.3 (2019-01-01)

Minor changes:

- Improved variable quoting inside `bin/` scripts.
- Reworked activation steps in main `activate.sh` script.
- Deleted `reference.txt` file in `system/`.
- Deleted function scripts inside `functions/`. Rethinking this approach.

Removed programs:

- Deleted `sam_to_bam` utility script.

## koopa 0.2.2 (2018-12-19)

New programs:

- Added `trash` utility, which moves files to `~/.Trash`, similar to macOS.

Removed programs:

- Removed `sudo_install_git` and `sudo_install_r_cran`. Rethinking this
  approach in a future update.
- Removed these macOS-specific scripts: `brew_cleanup`, `brew_status`,
  `brew_upgrade`, `install_homebrew`, and `install_openssl`.

New functions:

- Added `path_modifiers.sh` and `quiet_which.sh` utilty functions.

Minor changes:

- Improved error message for unsupported shells in `koopa`.

## koopa 0.2.1 (2018-11-24)

New programs:

- Added `git_push_all` and `git_status_all`, corresponding to `git_pull_all`.

Minor changes:

- Improved comments regarding HISAT2 for bcbio.
- Reorganized interactive and non-interactive script handling in `system/`.
- Hardened shell scripts using `set -Eeuo pipefail`.

## koopa 0.2.0 (2018-09-23)

Now exporting new scripts in `bin/`, accessible in `$PATH`.

Major changes:

- Reworked `koopa.sh` to be exported in `bin/` as simply `koopa`.
- Reorganized activation scripts. Split out aliases into `01_aliases.sh`.
  Improved automatic activation scripts for HPC and PATH exports.
- Improved activation handling in `activate.sh`.
- Added new `info.sh` info box utility script.
- Added `list.sh` program list utility.

Minor changes:

- Reorganized activation script for login / non-login and interactive /
  non-interactive shells.

## koopa 0.1.2 (2018-09-05)

- Improved automatic configuration for bcbio on Harvard HPC clusters.
- Improved GENCODE workflow scripts.
- Improved automatic conda configuration.

## koopa 0.1.1 (2018-09-05)

- Now exporting `KOOPA_VERSION` and `KOOPA_DATE` global variables.
- Updated installation instructions.
- Removed `/setup/` config files.
- Added support for automatic SSH key import, using `$SSH_KEY` variable.
- Removed "g" aliases for GitHub commands (e.g. ga, gc, gd). Too confusing.
- Simplified the separator bar for koopa message, avoiding unicode.
- Renamed `bcl2fastq_indrop` script to `bcl2fastq_indrops`.
- Added some utility scripts from macOS bash repo: `delete_fs_cruft`,
  `git_pull_all`, `gzip_dir`, `install_tex`, `move_files_up_1_level`,
  `rename_from_csv`, `reset_permissions`.

## koopa 0.1.0 (2018-08-24)

- Initial stable release.
- Repo was previously named "seqcloud".

[homebrew]: https://brew.sh/
[syntactic]: https://syntactic.acidgenomics.com/

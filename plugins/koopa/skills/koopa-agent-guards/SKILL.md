---
name: koopa-agent-guards
description: >-
  What the koopa plugin's agent guard hooks block or ask about, why, and the
  correct alternative for each. Use when a koopa hook blocked or asked about a
  command or a file write, when a deny message names a script such as
  block_uv.py or guard_rm.py, or when the user asks what the koopa plugin
  guards do and how to configure them.
---

# koopa agent guards

## Baseline security and privacy

- Never put credentials, personal data, or sensitive configuration in source
  files, logs, prompts, commits, or scratch files. Use environment variables or
  a secret manager, and treat files such as `.env`, `credentials.json`, `*.pem`,
  `*_key.*`, and token-named files as sensitive.
- Do not introduce `eval`, `exec`, dynamic SQL, or shell injection without
  explicit approval. Sanitize input at system boundaries and use parameterized
  SQL.
- Flag changes involving authentication, cryptography, network access,
  databases, file-system access, or permissions.
- Do not include personal data in code, logs, prompts, or plan files. Flag code
  that transmits user data without consent.

## What the guards are

The plugin registers Python hooks that run before a tool call (`PreToolUse`). A
block exits 2 and the harness reports the hook command, whose path ends in the
script name, together with the reason text that states the rule (the reason
itself does not always repeat the script name). They are strict on purpose, with
no agent-side override. The only switches belong to the user:
`koopa.allowGitRules` turns off one named git rule in one repository, and
`push_gate.py` stays inert until a repository opts in.

Three kinds of outcome: **block** (the call does not run), **ask** (the user
gets a permission prompt; the hook never denies), and **context** (a warning or
note, nothing is stopped).

## The hooks

| Script                         | Event and matcher                             | Decision                        | Matches                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | Do this instead                                                                                                                                                                                                                                                                                                                                                                                                             |
| ------------------------------ | --------------------------------------------- | ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `block_tmux_kill_server.py`    | PreToolUse, Bash                              | block                           | `tmux ... kill-server`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | `tmux kill-session -t <name>` for your own session                                                                                                                                                                                                                                                                                                                                                                          |
| `block_destructive_git.py`     | PreToolUse, Bash                              | block                           | `reset --hard`, `clean -fd`, any force push (`-f`, `--force*`, `+refspec`), `git rm -rf`, `checkout -- .`, `branch -D`, `git push origin main` or `master` (also `refs/heads/main`), `push --all`/`--branches`/`--mirror`/`:`/glob. In a checkout shared by sessions: `add -A`/`-u`/`.`, `commit -a`, a whole-tree `stash`, `stash pop`/`drop`/`clear`, `restore .`, `checkout .`, `worktree remove`/`prune`, and a branch switch (`git switch`, `git checkout -b`/`-B`/`--orphan`/`--detach`/`-`, `git checkout <one target>` with no `--`)                                                                                                                                                       | Use a non-destructive form: name the paths (`git add -- <file>`, `git restore -- <path>`, `git stash push -- <path>`), start new-branch work in a linked worktree (`git worktree add <path> -b <branch>`), or stop and ask the user to run it. A push after `cd` or `git -C` into a different repo passes. A branch switch passes in a linked worktree, as the project or as the `-C`/`cd` target, and `-h`/`--help` passes |
| `audit_secrets_before_push.py` | PreToolUse, Bash                              | block                           | a real `git push` whose outgoing range (`@{u}..HEAD`, else `origin/<branch>..HEAD`) holds a file named like `.env`, `.pem`, `.p12`, `credentials.json`, `secrets.*`, `*_key.*`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | Remove the file from the commits, then push. History surgery needs the user                                                                                                                                                                                                                                                                                                                                                 |
| `push_gate.py`                 | PreToolUse, Bash                              | block                           | opt-in: a `git push` sending a commit with no receipt in `$(git rev-parse --git-path push-gate)`: neither `<sha>` nor `tree-<commit^{tree}>`. Inert until that directory exists                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Run the project's full check; when it passes it records `tree-<hash>` for the files it checked. Commit exactly those files, then push                                                                                                                                                                                                                                                                                       |
| `guard_installs.py`            | PreToolUse, Bash                              | ask; block for koopa            | `pip`, `npm`, `pnpm`, `yarn`, `cargo`, `gem`, `go install`, `brew`, `apt`, `dnf`, `yum`, `pacman -S`, `port`, `pipx`, `poetry add`, `cpan`, `uv add`, R `install.packages`, `databricks aitools install` (agent skills and plugins; `--path DIR` passes), `curl ... \| sh`, also behind `sudo`/`env`/`timeout`, inside `bash -c`, `ssh host` (quoted or not), substitutions, and batched calls. Probes (`pip show`, `npm ls`, `brew info`) pass. Blocks `koopa install`/`reinstall`/`uninstall`/`update`/`configure`/`admin ...`/`system prune-apps`/`system switch-to-develop`, which the `koopa` CLI refuses under an agent anyway; asks if the same line sets `KOOPA_AGENT=` or unsets a marker | State the command and why; the user approves or declines the prompt. For a blocked koopa command, show the user the command to run in their own terminal                                                                                                                                                                                                                                                                    |
| `block_uv.py`                  | PreToolUse, Bash                              | ask                             | a `uv` or `uvx` command that can change dependencies or environments (`sync`, `add`, `remove`, `run`, `pip install`, `lock`, `venv`, any `uvx` tool run), with the same wrapper, `ssh`, and batch detection. Read-only probes pass: `--version`, `help`, `<sub> --help`, `pip list/show/freeze/tree/check`, `python list/find/dir`, `tool list/dir`, `cache dir/size`, `self version`, `version` (no bump), `tree --frozen/--locked`, `lock --check`                                                                                                                                                                                                                                               | Prefer the project's own environment and scripts; otherwise state the command and let the user answer the prompt                                                                                                                                                                                                                                                                                                            |
| `guard_broad_scan.py`          | PreToolUse, Bash                              | block                           | `find`, `grep -r`, `rg`, `fd` rooted at `~`, `$HOME`, `/`, `/Users`, `/home`, or a bare `/Users/<name>`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | Scope the scan to the project or a known subpath                                                                                                                                                                                                                                                                                                                                                                            |
| `guard_rm.py`                  | PreToolUse, Bash                              | block, or allow                 | block: recursive-force `rm`, `find -delete`, `find -exec rm` unless every target is strictly inside `$TMPDIR`. allow: plain `rm` or `rmdir` inside `$TMPDIR`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Name exact files, or clean up under `$TMPDIR`, or ask the user                                                                                                                                                                                                                                                                                                                                                              |
| `guard_tmp.py`                 | PreToolUse, Bash and file-write tools         | block                           | writing under `/tmp`, `/var/tmp`, `/dev/shm` (redirect, `tee`, `touch`, `mkdir`, `cp`/`mv` destination, `curl -o`, Write/Edit)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | `mktemp -d`, then use that path                                                                                                                                                                                                                                                                                                                                                                                             |
| `guard_hook_writes.py`         | PreToolUse, Bash                              | ask                             | a command that writes `.agents/hooks`, `.claude/hooks`, or `.claude/settings*.json` (`sed -i`, redirect, `tee`, `mv`, `rm`, `cp` onto it, interpreter code)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | Edit the managed source and apply it, or let the user approve                                                                                                                                                                                                                                                                                                                                                               |
| `guard_report_path.py`         | PreToolUse, Write/Edit/MultiEdit              | block                           | a write to `reports/YYYY/MM/DD/`, `reports/YYYY-MM-DD/`, or directly under the project's top-level `reports/`, when a notes vault is detected                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Write to the vault path named in the message                                                                                                                                                                                                                                                                                                                                                                                |
| `guard_keywords.py`            | PreToolUse, Edit/Write/MultiEdit/NotebookEdit | block                           | a configured keyword in the file path or new content, in a publishable repo                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | Move the content to a private repo, or the user allowlists the remote                                                                                                                                                                                                                                                                                                                                                       |
| `guard_secret_content.py`      | PreToolUse, Edit/Write/MultiEdit/NotebookEdit | block                           | new content, on any path, holding an AWS access key ID, a presigned URL signature, a Databricks or GitHub token, a bearer credential, or a private key. A value containing `EXAMPLE`, or with fewer than six distinct characters, passes                                                                                                                                                                                                                                                                                                                                                                                                                                                           | Reference the credential (an environment variable or a secrets manager), or use a documented placeholder                                                                                                                                                                                                                                                                                                                    |
| `guard_env_files.py`           | PreToolUse, Edit/Write/Read/Bash              | block                           | `.env` or `.env.local` read or edited, by file tool or by any command naming it                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Ask the user for the specific value. `source .env` is allowed                                                                                                                                                                                                                                                                                                                                                               |
| `guard_sensitive_paths.py`     | PreToolUse, Bash                              | ask                             | a command referencing `~/Documents` or `~/Downloads` (`~`, `$HOME`, `${HOME}`, `/Users/<name>`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Answer the prompt, or the user lists safe folders in `koopa.allowedPaths`                                                                                                                                                                                                                                                                                                                                                   |
| `guard_settings_keywords.py`   | SessionStart and Stop, Claude Code only       | context at start, block at Stop | a configured keyword in `$CLAUDE_PROJECT_DIR/.claude/settings.json` in a publishable repo                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | Move that permission entry to `.claude/settings.local.json` (gitignored)                                                                                                                                                                                                                                                                                                                                                    |
| `guard_workspace_root.py`      | SessionStart, Claude Code only                | context                         | session root not inside any git repo, so project `.mcp.json` and `.claude/settings.json` do not load                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Reopen the editor on the intended repo. `CLAUDE_ALLOW_NONREPO_ROOT=1` silences it                                                                                                                                                                                                                                                                                                                                           |
| `session_local_time.py`        | SessionStart, Claude Code only                | context                         | every session start: the local IANA time zone and UTC offset                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Show times in that zone                                                                                                                                                                                                                                                                                                                                                                                                     |
| `session_compact_snapshot.py`  | PreCompact and SessionStart, Claude Code only | context                         | PreCompact saves branch, HEAD, recent commits and `git status` per session under `$XDG_STATE_HOME/koopa/compact/`; after a compaction it prints that snapshot                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Re-check the facts the summary may have dropped against the checkout                                                                                                                                                                                                                                                                                                                                                        |

## Rule for an agent

Never work around a block by rewording, splitting, quoting, or hiding the
command (a script that does the same thing, `bash -c`, a variable, a glob). Take
the documented alternative from the table. If there is none, stop, tell the user
which guard blocked it and why, and say they can run the command themselves (in
Claude Code, by typing `!` before it). For an ask, state what you need and let
the user answer the prompt.

## Configuration (git config)

`guard_keywords.py`, `guard_settings_keywords.py` and the git `pre-commit` hook
read the same keys. The keyword guard is **inert until configured**: the plugin
ships no keywords. Values below are made up.

```sh
git config --global --add koopa.keywords acmecorp
git config --global --add koopa.contentKeywords jdoe42
git config --global --add koopa.allowedRemotes git.acmecorp.example
git config --global --add koopa.allowedPaths Documents/notes
```

- `koopa.keywords`: checked in the file path and the new content.
- `koopa.contentKeywords`: new content only.
- `koopa.allowedRemotes`: case-sensitive substrings of the `origin` URL where
  the keywords are legitimate.
- `koopa.allowedPaths`: for `guard_sensitive_paths.py`; a path under the home
  directory starting with `Documents` or `Downloads`, matched on path segments.
- `koopa.allowGitRules`: for `block_destructive_git.py`; a rule name as printed
  in the block message (`push origin main/master`, `stash pop`, `add -A`, ...)
  that this repository switches off. Set it in the repository's own config (no
  `--global`) when its workflow needs the command, for example a mirror that
  pushes `main`.
- Deprecated aliases, still read as a union: `koopa.restrictedTokens`,
  `koopa.restrictedTokensContentOnly`, `koopa.corpRemoteAllowlist`.

Never print, echo, or copy configured values into code, commits, or chat. The
block messages do not echo them, and neither should you. Do not run `git config`
to change them; that is the user's call.

## Environment facts

- `CLAUDE_PROJECT_DIR`: the two session hooks do nothing unless it is set and
  non-empty. The secrets and report-path hooks also use it for the repo or
  project root.
- `AGENT_HOOK_HARNESS=copilot`: set by the Copilot registration so the four ask
  hooks print Copilot's bare `permissionDecision` shape instead of the
  `hookSpecificOutput` wrapper.
- `TMPDIR`: `guard_rm.py` only allows or accepts deletes inside it, and
  `guard_tmp.py` is inactive when it is unset or itself under `/tmp`. Create
  scratch with `mktemp`, and delete only what you created.

## When a guard itself fails

A hook that exits with a traceback is not handled the same way by every harness.
Claude Code treats it as a non-blocking error and runs the tool call. VS Code
Copilot denied the call instead ("hook errored"), so a crashing guard there
blocks every matching tool, including the edit that would repair it. Every guard
therefore catches its own errors and picks one posture on purpose:

- Fail closed: empty or malformed stdin, and any internal error, exit 2 with the
  reason on stderr. This covers `block_destructive_git.py`,
  `block_tmux_kill_server.py`, `audit_secrets_before_push.py`, `block_uv.py`,
  `guard_installs.py`, `guard_broad_scan.py`, `guard_hook_writes.py`,
  `guard_rm.py`, `guard_report_path.py`, and `guard_env_files.py`. The ask hooks
  in this list block only a call they cannot read, because a headless run cannot
  show an ask prompt. A bug in one of these hooks blocks every matching call,
  including the edit that would fix it: fix it yourself in the terminal.
- Text-pattern fallback, when the payload is readable but the shell parser
  cannot read the command: `block_destructive_git.py`,
  `block_tmux_kill_server.py`, and `audit_secrets_before_push.py` block on a
  match; `block_uv.py` and `guard_installs.py` ask (the koopa block in
  `guard_installs.py` applies only when the parser can read the command);
  `guard_rm.py` denies obvious `rm -rf` text.
- Fail open, so a bug skips the check instead of locking every Bash or Write
  call: `guard_tmp.py`, `guard_sensitive_paths.py`, `push_gate.py`,
  `guard_secret_content.py`, and `guard_keywords.py` (the git `pre-commit` hook
  is its backstop).
- Never block, by design: `session_local_time.py` and
  `session_compact_snapshot.py`.

When editing a guard, keep it importable at every step. Add a new import in the
same edit as its first use, or a post-edit formatter may strip it as unused.

## Gotchas

- Genie Code CLI v0.5.1 does not register hooks declared by a plugin that has a
  root `plugin.json`. A user-level `~/.genie/hooks.json` with absolute hook
  script paths registered in the tested setup. Verify with the native
  `hooks/list` interface; newly discovered hooks remain `untrusted` until the
  user reviews and trusts them through `/hooks`.
- A guard blocks a command that **runs** the thing, not text that mentions it.
  `echo "uv sync"` or a commit message naming `reset --hard` passes. Two guards
  are text-based instead: `guard_broad_scan.py` (one line at a time) and
  `guard_env_files.py`, which blocks any command whose text names a `.env` file,
  even inside a test string or a Python heredoc that never reads one (2026-10).
  To test a deny rule that mentions such a name, read the rule instead of
  putting the name in a command.
- Empty or malformed stdin blocks (exit 2) in every fail-closed guard above and
  exits 0 in the fail-open ones. A command that the shell parser cannot read is
  a separate case: the text-pattern fallbacks above decide it.
- `rm` inside `$TMPDIR` is auto-approved only when the path has no variable
  other than `$TMPDIR`, no glob, no `~`, no `..`. A `cd` or `TMPDIR=` earlier in
  the command makes the hook distrust the targets.
- `guard_tmp.py` does not block `rm`, reads, or running a script that lives in
  `/tmp`. `guard_env_files.py` allows `source .env`, `. .env` and
  `load_dotenv(...)`, but `source .env && cat .env` is blocked.
- `.envrc`, `.env.example`, `.venv` and a `.env/` directory are not matched by
  the env guard.
- `guard_report_path.py` does nothing with no vault detected, and never blocks a
  delete or the source side of a move.
- `guard_hook_writes.py`, `guard_sensitive_paths.py`, `guard_installs.py` and
  `block_uv.py` ask, never deny, and never auto-approve (the one exception: a
  koopa command that changes the system is blocked, because the `koopa` CLI's
  agent mode refuses it in every harness, hooks or not). They are speed bumps: a
  script that writes a protected file or installs a package itself is not seen.
- A uv probe passes only while it is on the read-only list. An unknown global
  option or subcommand, `xargs` feeding `uv`, or uv code inside an interpreter
  string all ask. `which uv` passes; installing `uv` is `guard_installs.py`'s
  call.
- Keyword matching is case-insensitive with a letter-or-digit boundary
  (`acmecorp` does not match `acmecorporation`), and a write is blocked only in
  an absolute path inside a git work tree whose `origin` is not allowlisted and
  whose path is not gitignored.

## Harmless commands that were blocked, and the fix (2026-10)

Seen in one long session. Each was a legitimate command, and each has a
documented alternative. Take the alternative; do not reword the command.

- **`rm -rf "$var"` or `rm -rf "${tmp:?}"`:** `guard_rm.py` cannot resolve the
  variable, so it blocks. Delete files one by one with a plain
  `rm "${tmp:?}/name"` (this worked), then `rmdir "${tmp:?}"`. For a whole tree,
  print the directory from the command that created it and delete it by its
  literal absolute path under `$TMPDIR`.
- **`rmdir "${tmp}/x"` on its own:** a separate check built into Claude Code,
  not this plugin, refuses a variable that could expand to a top-level directory
  (`/bin`). It suggests the `${tmp:?}` form, which stops the shell when the
  variable is empty. Use that form.
- **`uv --version`:** blocked by `block_uv.py` until 2026-10, when it moved to
  an ask posture. Read-only probes like this now pass with no prompt.
- **`grep -r` / `ls` / `find` that look broad:** `guard_broad_scan.py` blocked
  two commands: one with `grep -rn` after a `cd ~/...`, and one that mixed `ls`
  of a `/Applications` glob with `grep -a` on an app binary. In both cases the
  exact trigger was not confirmed. Use `git grep` inside a repository, or name
  an exact directory, and test the scoped form.
- **A deny rule on `git add*` or `git commit*`:** the permission rules in the
  user's Claude settings deny these even in a throwaway test repository. Test a
  git alias with a stub `git` earlier on `PATH` that only prints its arguments,
  and mimic git by appending `"$@"` to the alias body. See
  `koopa-claude-permissions`.
- **Missing tools in the agent shell:** macOS has no `timeout`: use `gtimeout`
  (see `koopa-env`). `man` can hang a non-interactive shell; use
  `GIT_PAGER=cat git help -c` for git option names. A pseudo-terminal for a
  program that needs a tty: `script -q /dev/null env ...`.

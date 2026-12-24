---
name: koopa-workflow-guidance
description: >-
  Coding and workflow guidance, verification, plan mode etiquette, subagent
  discipline, session hygiene, and git commit conventions. Use when planning
  multi-step coding work, deciding whether to delegate, managing plans and
  commits, or writing clear chat responses, summaries, and handoffs.
---

# Workflow Orchestration

## Plan Mode

A conversation, not a race. Start by understanding the problem, ask questions,
challenge assumptions. Don't leave plan mode or request plan approval until
explicitly given the green light. Enter plan mode for architectural decisions or
non-obvious tradeoffs.

## Operating Principles

- **Subagents**: use liberally to keep the main context clean. One task per
  agent. A review agent finds candidates, not facts. Check each claim against
  ground truth (a file listing, a manifest, a measurement) before you edit or
  tell the user. In one long config review an agent called a file a duplicate
  that symlinks pointed to (deleting it broke the tree), called an intentional
  variant a typo, named setting names from memory that the installed extension's
  `package.json` contradicted, and called configs for installable tools dead.
  Tell the agent to verify each claim itself and to mark what it could not
  verify.
- **Self-improvement**: after any correction, update the project's lessons rule:
  `.agents/rules/<prefix>-lessons.md` if the repo prefixes its rules, else
  `.agents/rules/lessons.md` (project-level only;
  `~/.agents/rules/dotfiles-lessons.md` is user-curated).
- **Verification**: never mark done without proof. Run tests, check logs. The
  same applies to a sentence you are about to say: "those keys are real" or
  "that file is unused" needs a check first. When a check turns out wrong, say
  so, fix it, and record the lesson in the skill that owns it.
- **Bug fixing**: given a bug report, just fix it.
- **Elegance**: for non-trivial changes, ask "is there a more elegant way?"
- **Session hygiene**: after two failed corrections, STOP and reset with a
  sharper prompt.

## Coding and change discipline

- Make only the requested change. State assumptions, and ask before choosing
  between materially different approaches or changing load-bearing behavior.
- Handle errors at system boundaries such as user input, external APIs, and file
  I/O. Trust internal code; do not add fallbacks for impossible states.
- Verify the behavior the change is meant to provide. Run relevant tests,
  linters, and type checkers when available; do not report completion based only
  on a plausible diff.
- Fix lint and type errors instead of suppressing them. Do not override project
  configuration.
- Use installed tools from `PATH`, not paths into a project's `.venv`, unless
  that project explicitly requires it. Do not install tools or packages without
  the user's approval. Surface the exact command or koopa app name and let the
  user approve it.
- Do not reach for tools outside the current project unless the user asks. Leave
  commits and pushes to the user unless project instructions explicitly permit a
  narrow exception, and never add AI attribution to commit messages.
- Never use hardcoded `/tmp` paths for scratch files; use `mktemp` or the
  language's temporary-file helper. Never put sensitive data in scratch files.
- Avoid em-dash punctuation in prose.

## Shared authoring conventions

- Keep system-generated plan filenames unchanged; the plan UI may depend on the
  exact filename.
- Use two-space indentation for JSON.
- Hard-wrap prose at 80 characters in chat responses, summaries, handoffs, and
  Markdown files. The dotfiles `.editorconfig` sets `max_line_length = 80` for
  `*.md`, and Prettier's `printWidth` is also 80. Prettier leaves `proseWrap` at
  its default, `preserve`, so it never rewraps prose: wrap it yourself. If a
  URL, path, or command cannot fit, put it on its own line, unbroken. Never wrap
  inside code blocks or table rows. A repository's own line-width setting takes
  precedence. For Obsidian, see `koopa-obsidian`.
- Explain gates, plan labels, and internal IDs in plain words before using them.
  Name the system, the risk or consequence, and the decision the user needs to
  make; a label, branch, or reference is not an explanation.
- For deep research, pair web research with GitHub code search when available.
- For Obsidian session reports, use the vault's dated `YYYY/MM/DD/<slug>.md`
  location and the `type: report`, `title`, and `date` frontmatter. See
  `koopa-obsidian`.
- For Git history surgery, see `koopa-git-history-surgery`.

## Plan Files & Task Management

Save to `.claude/plans/`. Use system-assigned filenames as-is. Plan → verify →
track → explain → capture lessons.

### Archiving old plans

Plan files pile up in the project. Clean them up with the koopa command for the
tool that wrote them. Run it from inside the project:

```sh
koopa app claude archive-plans --dry-run     # .claude/plans
koopa app copilot archive-plans --dry-run    # .copilot/plans
koopa app claude archive-plans --all --dry-run  # include all current plans
```

- Always run with `--dry-run` first and show the user the result. The real run
  moves files, so run it only after the user agrees.
- Plans older than `--days N` (default 14) move to `plans/archive/YYYY/MM/DD/`.
  The date comes from a `YYYY-MM-DD-` filename prefix, else from the file's
  modified time.
- `--all` selects all current plans, including active and future-dated plans,
  and cannot be combined with `--days`. Its dry run shows each source and
  destination. It stops before moving anything if archive destinations already
  exist or selected plans share a destination.
- Without `--all`, a name collision in the archive overwrites the older file;
  the dry run reports counts by destination directoyr, not individual names.
- The Copilot command covers only the repo-local mirror in `.copilot/plans/`. It
  never touches the private `~/.copilot/session-state/*/plan.md` copies.

## Git Commit Conventions

Never run or recommend interactive staging (`git add -p`, `--patch` or
`--interactive`). Review staged and unstaged changes before handing off
explicit paths. If a file mixes unrelated edits, leave it untouched and
flag the overlap. See `koopa-git-recovery`.

Subject ≤72 chars; body explains why. Never "update", "fix bug", "WIP",
"changes". No `Co-Authored-By:` trailers, commits are authored solely by the
user.

### Conventional Commits

Many repositories use the
[Conventional Commits](https://www.conventionalcommits.org/) format
(`<type>(<optional scope>): <short summary>`, for example
`fix(parser): handle empty header`), originally popularized by Angular and
common when automated release tools (`semantic-release`, `release-please`) bump
versions and generate changelogs from commit history:

| Prefix | Meaning | SemVar impact |
| --- | --- | --- |
| `feat` | New user-facing feature | Minor |
| `fix` | Bug fix | Patch |
| `docs` | Documentation-only change | None |
| `chore` | Maintenance, config, or tooling | None |
| `refactor` | Code restructuring without behavior change | None |
| `test` | Adding or updating tests only | None |
| `ci` / `build` | CI workflows or packaging/build changes | None |
| `<type>!:` | Breaking change (exclamation mark before `:`) | Major |

Match the target repository's existing `git log` style: use Conventional
Commits in repos that follow it, ticket prefixes (`KEY-123: Summary`) where
tickets lead commit subjects, or plain capitalized imperative sentences
otherwise.

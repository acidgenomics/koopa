---
name: koopa-git-recovery
description: >-
  Diagnose and recover from common git branch/state accidents, wrong-branch
  reset, git alias side effects, untracked-file checkout collisions, and stash cleanup.
  Use when a git command moved the wrong branch pointer, a checkout was blocked by
  untracked files, stash noise is in the prompt, an agent switched a shared
  checkout's branch, or a checkout must match its remote exactly.
---

# Git Recovery Patterns

## `git reset --hard <ref>` moves the current branch, not the target ref

`git reset --hard <ref>` (and any alias wrapping it, e.g. `git nuke`) resets the
**currently checked-out branch** to `<ref>`. It does NOT switch branches.

**Symptom:** `git nuke develop` while on `feat/foo` leaves `feat/foo` pointing
at a `develop` commit; you are still on `feat/foo`.

**Diagnosis checklist:**

```sh
git reflog -n 8                          # see what actually moved
git rev-parse --short HEAD               # where am I now?
git rev-parse --short origin/feat/foo    # is remote still intact?
git rev-list --count origin/develop..develop   # is local develop stale?
```

**Recovery (no unpushed commits on the mangled branch):**

```sh
git fetch origin
git switch develop                       # tree must be clean first
git branch -f feat/foo origin/feat/foo   # restore pointer from remote
git merge --ff-only origin/develop       # fast-forward if local develop is behind
```

`git branch -f` refuses to move the checked-out branch, always switch off it
first.

---

## Reset a checkout to match its remote branch exactly

Use this when the user asks to make a branch exactly match the remote, with no
local changes left.

```sh
git reset --hard origin/develop   # tracked files and branch pointer
git clean -fd                     # untracked files and dirs; ignored files stay
git status -sb                    # expect "## develop...origin/develop" and nothing else
```

`git clean -fdx` also removes ignored files, such as build output and local
state like `chezmoistate.boltdb`. Use it only when the user asks for that.

**Before handing it off, check what will be lost:**

```sh
git fetch origin
git rev-list --left-right --count HEAD...origin/develop   # "<ahead> <behind>": ahead > 0 means local commits will be dropped
git status --porcelain                                    # tracked edits and untracked files
git stash list
git cat-file -e origin/develop:<path>                     # untracked path that reset will overwrite
```

Back up the untracked files to scratch storage first; `reset --hard` overwrites
any that are tracked on the target, and `clean` deletes the rest:

```sh
bk="$(mktemp -d)"
git ls-files --others --exclude-standard -z | xargs -0 -I{} rsync -R {} "$bk/"
```

**`block_destructive_git.py` blocks both `reset --hard` and `clean -fd`.** Do
not reword them or swap in a workaround, such as moving the files aside and then
running `merge --ff-only`. After the backup, give the user the three commands
above to run in their own terminal, then check the result with
`git rev-parse HEAD origin/develop` and `git status --porcelain`.

---

## Checkout blocked by untracked files

```text
error: The following untracked working tree files would be overwritten by checkout
```

The files exist untracked in the current tree but are tracked on the target
branch. Git refuses to overwrite them.

**Options (in order of preference):**

1. **Commit them** if they belong to the current branch.
2. **Remove them** if they are stale/auto-generated artifacts:

   ```sh
   git clean -n    # dry run, see what would be removed
   git clean -fd   # remove untracked files and dirs
   ```

3. **Stash them** if you want to keep them temporarily:

   ```sh
   git stash -u    # -u includes untracked files
   git switch develop
   git stash pop
   ```

The `git reset --hard <target-branch>` workaround (as in `git nuke develop`)
does absorb untracked files by resetting the current branch to the target, but
it **moves the current branch pointer**, which is usually not what you want.
Prefer `git clean` or `git stash -u` instead.

---

## Stash noise in the prompt (`[$]` in starship)

Starship's `git_status` module shows `$` when the stash stack is non-empty. The
stash is repo-wide, it shows on every branch regardless of where the stash was
created.

**Clear all stashes when you no longer need them:**

```sh
git stash list    # review first
git stash clear   # drop all stashes
```

**Drop a single stash:**

```sh
git stash drop stash@{0}
```

---

## Autostash fails on intent-to-add files

```text
error: Entry '<path>' not uptodate. Cannot merge.
fatal: Cannot autostash
```

This can happen when a non-empty worktree file was marked intent-to-add with
`git add -N`. Check the path-specific status and index entry:

```sh
git status --short -- <path>        # " A <path>"
git ls-files --stage -- <path>      # empty-blob entry for a non-empty file
```

Remove only the intent-to-add index entry; the file contents remain in the
worktree as untracked:

```sh
git reset -q -- <path>
```

Use explicit paths so other staged changes are not affected. Avoid `git add -N`
in a dirty checkout when a pull or rebase relies on autostash; use `git add`
when the file should be fully staged.

---

## An agent session switched a shared checkout's branch

When several agent sessions work in one checkout, a branch switch moves all of
them. The koopa `block_destructive_git.py` hook blocks it (rule
`branch switch`), but a harness without that hook, or a user command, can still
do it.

**Find what moved HEAD, and when:**

```sh
git reflog -n 10 --date=iso                # "checkout: moving from <a> to <b>", with the time
git reflog show --date=iso <new-branch>    # "branch: Created from origin/main"
```

**Find which session ran it.** Claude Code keeps one transcript per session
under `~/.claude/projects/<slug>/`, where the slug is the project path with each
`/` as `-`. Search them for the exact command, then read the `agent-name`
records in the match:

```sh
ggrep -l -E 'checkout -b <new-branch>' ~/.claude/projects/<slug>/*.jsonl
ggrep -o -m 1 '"agentName":"[^"]*"' ~/.claude/projects/<slug>/<session-id>.jsonl
```

Read the lines before the command. A session that switched after a denied
command was working around the denial, and that is the lesson to record.

**Move the uncommitted work back** (the user runs the switch, because the hook
blocks it):

```sh
sha="$(git stash create)"                         # snapshot tracked changes; the tree is untouched
git stash store -m "backup before switch" "$sha"  # keep the snapshot as a stash entry
git switch --merge <original-branch>              # carry the changes with a 3-way merge
```

Untracked files that do not exist on the target branch stay in place.

**Trap: a conflicted `--merge` leaves the whole set staged.** The autostash
applies every carried path to the index, and keeps the autostash entry. After
you resolve the conflict, unstage with `git reset -q` (index only; the files
stay). While that index is staged, a bare `git commit` takes every staged path,
even another session's. Check `git diff --cached -- <file>` and
`git diff -- <file>` separately before handing off a path-limited commit.
It takes the whole working file, not just the staged changes. If a file mixes
unrelated edits, stop and flag it. Never run or suggest `git add -p` or
other interactive staging: it waits for input at the terminal.

Only for files whose changes all belong in the commit:

```sh
git commit -m "<message>" -- <file> <file>        # only these paths, at their worktree content
```

**If a bare commit already took too much** and nothing is pushed:

```sh
git reset --soft <parent-sha>                     # an explicit SHA, not HEAD^, if others commit
git reset -q                                      # unstage everything; the files stay
git commit -m "<message>" -- <file> <file>
```

Drop the backup stashes only after the commits are in place.

---

## Quick branch-state orientation

```sh
git reflog -n 8                                        # recent HEAD movements
git log --oneline -5                                   # where is HEAD
git branch -vv                                         # local branches + tracking + ahead/behind
git rev-list --count origin/develop..develop           # local ahead of remote
git rev-list --count develop..origin/develop           # local behind remote
```

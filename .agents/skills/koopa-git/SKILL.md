---
name: koopa-git
description: >-
  koopa git workflow, develop→main PR pattern, merge conflict resolution,
  tag management, how to avoid rebase hell, and syncing a local develop
  checkout that carries uncommitted edits with upstream. Use when dealing
  with PR conflicts, moving tags, pushing a release branch, merging or
  reviewing upstream changes without losing local work, or paging sem diffs.
---

# koopa Git Workflow

## Branch model

- `develop`: active development. All work lands here.
- `main`: release snapshots only. Updated exclusively via PR from `develop`.
- Release tags (`vX.Y.Z`) identify the final tested release commit included in
  `main`, including fixes after the version bump. See `koopa-release` for
  post-merge verification and publication.

## Page a semantic diff

Use `sem` for an entity-level view alongside the full Git diff:

```sh
sem diff --color always origin/main...HEAD | { less -R; cat >/dev/null; }
```

`less -R` preserves ANSI colors. After quitting `less`, `cat` drains the
remaining output so `sem` does not panic on a broken pipe; the command may
keep running until the drain finishes. Other errors remain visible. `sem`
excludes untracked files, and an entity-level view does not replace the full
textual diff. Check cloud settings before running: `sem diff` can upload the
diff when cloud is enabled for the repository or `SEM_CLOUD=1` is set.

## Pushing a release

After release changes are on `develop`, open the `develop`→`main` PR. After it
is merged, use `koopa develop publish-release vX.Y.Z --pr NUMBER` to verify,
tag, push, and publish locally when the user has authorized the publication; see
`koopa-release` for prerequisites and recovery. This is the only agent push
exception: leave commits and branch pushes to the user, and never force-push,
move, or delete tags under it. The form without `--pr` only publishes the
archive. Release preparation alone does not authorize publication or merging.

## Merge conflicts on the develop→main PR

Depending on the previous tag's placement, `vPREV..HEAD` can look much larger
than the PR diff; that alone is not evidence of a conflict.

The actual conflict is almost always just `CHANGELOG.md` (and occasionally
`pyproject.toml`), because `main` lags behind `develop` by one or more release
cycles. `develop`'s version is always the correct one: it is a strict superset.

**Fix: the user merges main into develop with `-X ours`**

```sh
git fetch origin
git merge -X ours origin/main
git push origin develop
```

`-X ours` auto-resolves every conflict by keeping `develop`'s version. No
interactive editor, no rebase, no cherry-pick warnings.

**Never** use `git rebase origin/main` here: the branch history is shared with
the remote and has already been merged into `main` multiple times. Rebasing
causes every previously-merged commit to be "skipped" as a cherry-pick
duplicate, then explodes on the first real conflict.

## Moving a tag after the fact

Before creating or pushing a release tag, check both local and remote
references. If an existing tag points elsewhere, stop and investigate; do not
move or force-push a published tag as part of agent release publication. A
published stable archive is immutable, so moving a tag can also make its archive
disagree with GitHub.

## Checking tag placement

Compare the local and remote tag's peeled commit to the verified release commit,
and confirm that commit is in the freshly fetched `origin/main`. Do not assume
the current `develop` HEAD or the bump commit is the release.

## Always `git fetch` before trusting an `origin/*` ref

`origin/main` and `origin/develop` are local, cached copies of the remote's last
known state at your last fetch, not a live read of GitHub. Comparing them
(`git diff origin/main origin/develop`, `git rev-parse origin/main`) without a
fresh `git fetch origin` first can report a gap that no longer exists, or miss
one that just opened.

Confirmed live: after a real `develop`→`main` merge already happened on GitHub,
`git diff origin/main origin/develop --stat` still showed the old, pre-merge
difference, because the local clone hadn't fetched since before the merge.
`gh pr create` then correctly refused with "No commits between main and
develop"; GitHub's own server-side state was right the whole time; the local
remote-tracking refs were just stale. A plain `git fetch origin` before
re-checking made the diff empty.

Run `git fetch origin` immediately before any check that reasons about
`origin/*` refs, not just once per session. Treat `gh pr create`'s own refusal
as a stronger signal of the true state than a local diff you haven't just
refreshed.

## Sync a local develop checkout with upstream

Use when `develop` carries uncommitted local edits and `origin/develop` has
moved on. The goal is a fast-forwarded `develop` with every local edit still in
the working tree. Nothing gets committed, pushed, or stashed.

**Precedence comes from the request.** The user says which side wins on an
overlapping file, for example "local is more correct" or "upstream wins under
`plugins/koopa`". With no instruction, keep each distinct local edit and take
upstream where upstream already contains the same change. Even when upstream
wins, keep a local fix for an obvious upstream error (a typo, a broken code
span) and say so in the report.

A pinned, detached dotfiles checkout such as `opt/dotfiles` is not a `develop`
checkout; `koopa update` replaces it. See `koopa-dotfiles`.

1. **Inspect.** Stop and ask if the checkout is not on `develop`, if the left
   count is nonzero (local commits make a fast-forward impossible), or if
   `git diff --cached --name-only` lists anything (unstaging would discard the
   user's staging). Do not switch branches in a checkout shared with other
   sessions; `block_destructive_git.py` blocks it.

   ```sh
   git status --short --untracked-files=all
   git branch -vv
   git fetch origin
   git rev-list --left-right --count HEAD...origin/develop
   git log --oneline --stat HEAD..origin/develop
   ```

2. **Back up to `$TMPDIR`.** The NUL-separated list keeps paths with spaces
   intact, `--diff-filter=d` skips deleted files that `tar` cannot read (the
   patch still records the deletion), and `ls-files --others` adds untracked
   files, which `git diff` never lists.

   ```sh
   b="$(mktemp -d)"
   git diff HEAD --binary > "${b}/local.patch"
   git status --short --untracked-files=all > "${b}/status.txt"
   git diff HEAD --name-only -z --diff-filter=d > "${b}/paths"
   git ls-files --others --exclude-standard -z >> "${b}/paths"
   tar --null -T "${b}/paths" -cf "${b}/files.tar"
   mkdir "${b}/original"
   tar -xf "${b}/files.tar" -C "${b}/original"
   ```

3. **Review each overlap.** List the files changed both upstream and locally,
   then read three diffs per file:

   ```sh
   comm -12 \
       <(git diff --name-only HEAD origin/develop | sort) \
       <(git diff --name-only HEAD | sort)
   git diff HEAD origin/develop -- <path>   # what upstream changed
   git diff HEAD -- <path>                  # what the local edit changed
   git diff origin/develop -- <path>        # what would remain after a merge
   ```

   An empty third diff means upstream already has the local edit: take upstream
   and the local edit disappears. Present the per-file decision before changing
   anything when the user asked for a review or a plan.

4. **Fast-forward.** Return only the overlapping files to `HEAD`, then merge:

   ```sh
   git restore --source=HEAD --worktree -- <overlapping paths>
   git merge --ff-only --no-autostash origin/develop
   ```

   If an overlapping file is newly added locally (untracked or `git add -N`
   intent-to-add, not present in `HEAD`) and also added in `origin/develop`,
   `git restore --source=HEAD` cannot remove it and `git merge --ff-only`
   aborts with `untracked working tree files would be overwritten by merge`.
   After verifying it is in `"${b}/original/"`, remove the index entry (`git
   update-index --force-remove -- <path>`) and delete the working-tree copy
   before `git merge --ff-only`, then copy `"${b}/original/<path>"` back if
   local wins.

5. **Reapply the local side where it wins.** Copy a whole file back:

   ```sh
   cp "${b}/original/<path>" "<path>"
   ```

   To keep both sides of one file, apply its hunks, then unstage them, because
   `git apply --3way` stages its result:

   ```sh
   git apply --3way --include=<path> "${b}/local.patch"
   git restore --staged -- <path>
   ```

6. **Verify.** Every backed-up file outside the overlaps must still match the
   backup, the branch must sit on upstream, and the index must be empty:

   ```sh
   while IFS= read -r -d '' p
   do
       [ -e "${b}/original/${p}" ] || continue
       cmp -s "${b}/original/${p}" "$p" || printf 'changed: %s\n' "$p"
   done < "${b}/paths"
   git rev-list --left-right --count HEAD...origin/develop   # expect 0 0
   git diff --cached --quiet && echo 'index clean'
   ```

   Only the overlaps you resolved may print `changed:`. Report two separate
   facts: whether the branch matches upstream, and how many local edits remain.
   Remaining edits mean the working tree is not clean.

7. **Test what moved.** Run `koopa develop generate-agent-config --check` when
   skills or rules changed, and the targeted `pytest` files for code that
   changed on either side.

Leave the backup in `$TMPDIR` and give its path; delete it only when the user
agrees. Never use `git stash`, `reset --hard`, or `clean`, and never change git
configuration to get past a failure.

**Worktree-only snapshot.** When the user explicitly wants upstream files
without moving the branch, back up first, then restore just the reviewed paths:

```sh
git restore --source=origin/develop --worktree -- <reviewed paths>
```

`HEAD` and the index stay put, and those paths lose their uncommitted edits.
This is not a sync: `git log` still shows the old branch position.

## Escaping a bad rebase

If you accidentally started a rebase, abort immediately:

```sh
git rebase --abort
```

This restores the autostash and puts you back on `develop` at HEAD. The `[!]`
dirty-tree indicator afterward is normal: just the stashed `todo.md` changes
coming back.

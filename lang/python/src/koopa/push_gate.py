"""Record and read the push-gate receipts that prove content passed ``koopa develop check``.

A passing ``koopa develop check`` writes empty receipt files in the ``push-gate``
directory of the git dir:

- ``tree-<hash>``, named by the git tree hash of the working tree (untracked, non-ignored
  files included). It records that this exact content passed, committed or not. The next
  check of the same content skips its phases, and ``.githooks/pre-push`` skips the check when
  the pushed commit's tree has one, so a check, a commit, and a push run the phases once.
- ``<sha>``, named by HEAD's full SHA, only when the working tree matches HEAD.

The plugin's ``hooks/push_gate.py`` accepts either receipt for a pushed commit and documents
this contract for every repository that opts in. A repository that implements it in its own
code keeps the same names, functions, and messages.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

#: The directory name in the git dir. It is a contract with the koopa plugin.
RECEIPT_DIR = "push-gate"
#: The name prefix of a receipt for a tree hash.
TREE_PREFIX = "tree-"


def _git(root: Path, *args: str, env: dict[str, str] | None = None) -> str:
    """Run ``git`` in *root* and return its stdout, without the trailing newline.

    Parameters
    ----------
    root : Path
        The directory to run git in.
    *args : str
        The git arguments.
    env : dict[str, str] | None
        The environment for git; ``None`` inherits this process's environment.

    Returns
    -------
    str
        The stripped stdout.

    Raises
    ------
    subprocess.CalledProcessError
        When git exits with an error.
    """
    result = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True, env=env
    )
    return result.stdout.strip()


def _gate_dir(root: Path) -> Path:
    """Return the receipt directory of the checkout's git dir.

    Parameters
    ----------
    root : Path
        The checkout root.

    Returns
    -------
    Path
        The ``push-gate`` directory, which may not exist yet.

    Raises
    ------
    subprocess.CalledProcessError
        When git cannot answer.
    """
    return root / _git(root, "rev-parse", "--git-path", RECEIPT_DIR)


def worktree_tree(root: Path) -> str | None:
    """Return the git tree hash of the working tree, untracked non-ignored files included.

    The hash is what ``git add -A && git write-tree`` would give, computed in a throwaway
    index so the real index and the working tree stay unchanged. A copy of the real index
    keeps git's stat cache, so only changed files are hashed again. The copy keeps the
    index's modification time: a newer one hides racily clean entries from git, so a
    same-size edit made just after the index was written would hash as unchanged.

    Parameters
    ----------
    root : Path
        The checkout root.

    Returns
    -------
    str | None
        The tree hash, or ``None`` when git cannot answer.
    """
    try:
        git_dir = Path(_git(root, "rev-parse", "--absolute-git-dir"))
        with tempfile.TemporaryDirectory() as scratch:
            index = Path(scratch) / "index"
            env = {**os.environ, "GIT_INDEX_FILE": str(index)}
            if (git_dir / "index").is_file():
                shutil.copy2(git_dir / "index", index)
            else:
                _git(root, "read-tree", "HEAD", env=env)
            _git(root, "add", "-A", env=env)
            return _git(root, "write-tree", env=env)
    except (subprocess.CalledProcessError, OSError):
        return None


def has_tree_receipt(root: Path, tree: str) -> bool:
    """Return whether *tree* already passed a full check.

    Parameters
    ----------
    root : Path
        The checkout root.
    tree : str
        A git tree hash.

    Returns
    -------
    bool
        ``True`` when a ``tree-<hash>`` receipt exists.
    """
    try:
        return (_gate_dir(root) / f"{TREE_PREFIX}{tree}").is_file()
    except (subprocess.CalledProcessError, OSError):
        return False


def record_receipt(root: Path, tree: str | None) -> Path | None:
    """Record that the checked content passed, and return the receipt to report.

    Parameters
    ----------
    root : Path
        The checkout root.
    tree : str | None
        The working-tree hash from before the gates ran. No tree receipt is written when it
        is ``None`` or the working tree changed while the gates ran, because then the hash no
        longer names what passed.

    Returns
    -------
    Path | None
        The HEAD receipt when the tree is clean, else the tree receipt, or ``None`` when
        nothing was written.
    """
    try:
        gate_dir = _gate_dir(root)
        current = worktree_tree(root)
        if tree is None or current != tree:
            return None
        gate_dir.mkdir(parents=True, exist_ok=True)
        receipt = gate_dir / f"{TREE_PREFIX}{tree}"
        receipt.touch()
        if tree == _git(root, "rev-parse", "HEAD^{tree}"):
            receipt = gate_dir / _git(root, "rev-parse", "HEAD")
            receipt.touch()
    except (subprocess.CalledProcessError, OSError):
        return None
    return receipt

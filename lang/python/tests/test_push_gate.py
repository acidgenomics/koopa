"""Tests for the push-gate receipts that `koopa develop check` records and reads.

Every repository is a scratch one under ``tmp_path``; nothing touches the koopa checkout.
"""

import subprocess
from pathlib import Path

import pytest
from koopa.push_gate import (
    RECEIPT_DIR,
    TREE_PREFIX,
    has_tree_receipt,
    record_receipt,
    worktree_tree,
)


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"git {' '.join(args)} failed: {result.stderr}"
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A scratch repository with one commit."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "test@test.com")
    _git(root, "config", "user.name", "Test")
    (root / "tracked.py").write_text("one\n", encoding="utf-8")
    (root / ".gitignore").write_text("*.log\n", encoding="utf-8")
    _git(root, "add", "tracked.py", ".gitignore")
    # --no-verify: a developer's global pre-commit guard must not block the fixture commit.
    _git(root, "commit", "-q", "--no-verify", "-m", "one")
    return root


def test_clean_tree_records_receipts_for_the_tree_and_head(repo: Path) -> None:
    """Clean tree records receipts for the tree and HEAD."""
    head = _git(repo, "rev-parse", "HEAD")
    tree = worktree_tree(repo)
    assert tree == _git(repo, "rev-parse", "HEAD^{tree}")
    receipt = record_receipt(repo, tree)
    assert receipt is not None
    assert receipt.name == head
    assert receipt.parent.name == RECEIPT_DIR
    assert (receipt.parent / f"{TREE_PREFIX}{tree}").is_file()


def test_dirty_tree_records_only_a_tree_receipt(repo: Path) -> None:
    """Dirty tree records only a tree receipt."""
    (repo / "tracked.py").write_text("two\n", encoding="utf-8")
    tree = worktree_tree(repo)
    assert tree is not None
    assert tree != _git(repo, "rev-parse", "HEAD^{tree}")
    receipt = record_receipt(repo, tree)
    assert receipt is not None
    assert receipt.name == f"{TREE_PREFIX}{tree}"
    assert not (receipt.parent / _git(repo, "rev-parse", "HEAD")).exists()


def test_tree_receipt_names_the_commit_of_the_checked_content(repo: Path) -> None:
    """A check before the commit covers the commit: this is the receipt the pre-push reads."""
    (repo / "tracked.py").write_text("two\n", encoding="utf-8")
    tree = worktree_tree(repo)
    assert tree is not None
    record_receipt(repo, tree)
    _git(repo, "commit", "-q", "--no-verify", "-am", "two")
    assert _git(repo, "rev-parse", "HEAD^{tree}") == tree
    assert has_tree_receipt(repo, tree)


def test_untracked_file_changes_the_tree(repo: Path) -> None:
    """Untracked file changes the tree."""
    before = worktree_tree(repo)
    (repo / "new_module.py").write_text("x = 1\n", encoding="utf-8")
    assert worktree_tree(repo) != before


def test_ignored_file_does_not_change_the_tree(repo: Path) -> None:
    """Ignored file does not change the tree."""
    before = worktree_tree(repo)
    (repo / "run.log").write_text("noise\n", encoding="utf-8")
    assert worktree_tree(repo) == before


def test_worktree_tree_leaves_the_real_index_alone(repo: Path) -> None:
    """Worktree tree leaves the real index alone."""
    (repo / "new_module.py").write_text("x = 1\n", encoding="utf-8")
    worktree_tree(repo)
    assert _git(repo, "status", "--porcelain", "--untracked-files=normal") == "?? new_module.py"


def test_no_receipt_when_the_tree_changed_while_the_gates_ran(repo: Path) -> None:
    """No receipt when the tree changed while the gates ran."""
    tree = worktree_tree(repo)
    assert tree is not None
    (repo / "tracked.py").write_text("changed mid-run\n", encoding="utf-8")
    assert record_receipt(repo, tree) is None
    assert not has_tree_receipt(repo, tree)


def test_no_tree_means_no_receipt(repo: Path) -> None:
    """No tree means no receipt."""
    assert record_receipt(repo, None) is None

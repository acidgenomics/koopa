"""Tests for koopa app brew subcommands."""

import pytest
from koopa.cli_app import _APP_TREE, _PYTHON_HANDLERS


def test_brew_disabled_casks_command_is_registered() -> None:
    """The disabled-casks command is reachable through koopa app brew."""
    assert _APP_TREE["brew"]["disabled-casks"] == "brew-disabled-casks"
    assert callable(_PYTHON_HANDLERS["brew-disabled-casks"])


def test_brew_disabled_casks_handler_prints_results(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The CLI handler prints each disabled cask."""
    monkeypatch.setattr(
        "koopa.brew.brew_disabled_casks",
        lambda: ["old-app: unsupported (2025-01-01)"],
    )
    _PYTHON_HANDLERS["brew-disabled-casks"]([])
    assert capsys.readouterr().out == "old-app: unsupported (2025-01-01)\n"

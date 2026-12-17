"""CLI develop dispatch module unit tests."""

import gzip
import json
import shutil
import sys
from pathlib import Path
from unittest.mock import ANY, patch

import pytest
from koopa.cli_develop import (
    _DEVELOP_HANDLERS,
    _SAFE_HELP_COMMANDS,
    _detect_color_mode_thrash,
    _handle_check_app_versions,
    _run_pytest,
    _run_tool,
    _skill_frontmatter_errors,
    _skill_infer_prefix,
    _version_from_filename,
    handle_develop,
)
from koopa.prefix import koopa_prefix


@pytest.mark.parametrize("no_update", [False, True])
def test_check_app_versions_cleans_stale_hold_unless_no_update(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_update: bool
) -> None:
    """The CLI persists cleanup only when registry updates are enabled."""
    json_path = tmp_path / "etc/koopa/app.json"
    json_path.parent.mkdir(parents=True)
    original = {"vim": {"version": "9.2.1448", "version_exclude": ["9.2.1293"]}}
    json_path.write_text(json.dumps(original))
    monkeypatch.setattr("koopa.install._install_lock_path", lambda: str(tmp_path / "absent.lock"))
    monkeypatch.setattr("koopa.version_check.check_app_versions", lambda **kwargs: [])
    monkeypatch.setattr("koopa.version_check.print_report", lambda results: None)
    monkeypatch.setattr("koopa.version_check.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.io.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.version_check.update_bootstrap", lambda data: 0)
    _handle_check_app_versions(["--no-update"] if no_update else [])
    written = json.loads(json_path.read_text())
    assert ("version_exclude" in written["vim"]) is no_update


def test_handlers_not_empty() -> None:
    """Test that _DEVELOP_HANDLERS has entries."""
    assert len(_DEVELOP_HANDLERS) > 0


def test_handlers_all_callable() -> None:
    """Test that all handler values are callable."""
    for name, handler in _DEVELOP_HANDLERS.items():
        assert callable(handler), f"Handler for '{name}' is not callable"


@pytest.mark.parametrize(
    ("environment", "dotenv", "allowed"),
    [
        (None, {}, False),
        (None, {"KOOPA_DEVELOP": "1"}, True),
        ("", {"KOOPA_DEVELOP": "1"}, True),
        ("1", {}, True),
        ("0", {"KOOPA_DEVELOP": "1"}, False),
        ("true", {}, False),
    ],
)
def test_develop_opt_in(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    environment: str | None,
    dotenv: dict[str, str],
    allowed: bool,
) -> None:
    """Only an explicit opt-in dispatches a develop command."""
    if environment is None:
        monkeypatch.delenv("KOOPA_DEVELOP", raising=False)
    else:
        monkeypatch.setenv("KOOPA_DEVELOP", environment)
    monkeypatch.setattr("koopa.aws._parse_dotenv", lambda: dotenv)
    with patch.dict(_DEVELOP_HANDLERS, {"check-app-versions": print}):
        if allowed:
            handle_develop(["check-app-versions", "git"])
            assert "git" in capsys.readouterr().out
        else:
            with pytest.raises(SystemExit) as exc:
                handle_develop(["check-app-versions", "git"])
            assert exc.value.code == 1
            captured = capsys.readouterr()
            assert not captured.out
            assert "KOOPA_DEVELOP=1" in captured.err


@pytest.mark.parametrize("command", sorted(_SAFE_HELP_COMMANDS))
@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_develop_audited_help(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    flag: str,
) -> None:
    """Each allowed help handler exits before executing its command."""
    monkeypatch.delenv("KOOPA_DEVELOP", raising=False)
    monkeypatch.setattr("koopa.aws._parse_dotenv", lambda: {})
    if command == "mirror-src":
        handle_develop([command, flag])
    else:
        with pytest.raises(SystemExit) as exc:
            handle_develop([command, flag])
        assert exc.value.code == 0
    captured = capsys.readouterr()
    assert "usage:" in (captured.out + captured.err).lower()


@pytest.mark.parametrize(
    "args",
    [
        ["format-app-json", "--help"],
        ["check-app-versions", "git", "--help"],
    ],
)
def test_develop_refuses_unsafe_help(monkeypatch: pytest.MonkeyPatch, args: list[str]) -> None:
    """Help flags cannot bypass the guard on unaudited or mixed invocations."""
    monkeypatch.delenv("KOOPA_DEVELOP", raising=False)
    monkeypatch.setattr("koopa.aws._parse_dotenv", lambda: {})
    with (
        patch.dict(_DEVELOP_HANDLERS, {args[0]: lambda _: pytest.fail("handler called")}),
        pytest.raises(SystemExit) as exc,
    ):
        handle_develop(args)
    assert exc.value.code == 1


def test_develop_unknown_command_still_reports_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Unknown commands do not produce a misleading opt-in error."""
    monkeypatch.delenv("KOOPA_DEVELOP", raising=False)
    with pytest.raises(SystemExit):
        handle_develop(["not-a-command"])
    assert "unknown develop command" in capsys.readouterr().err


def test_handlers_expected_commands() -> None:
    """Test that key develop commands are registered."""
    expected = [
        "activation-fork-audit",
        "activation-speed-test",
        "cache-functions",
        "check-skills",
        "color-mode-audit",
        "generate-agent-config",
        "generate-completion",
        "prune-stale-docs",
        "publish-docs",
        "publish-release",
        "shellcheck",
    ]
    for cmd in expected:
        assert cmd in _DEVELOP_HANDLERS, f"Expected command '{cmd}' not in _DEVELOP_HANDLERS"


def test_publish_release_dispatches_tag() -> None:
    """Test that publish-release forwards the tag to the release publisher."""
    with patch("koopa.release.publish_release") as publish_release:
        _DEVELOP_HANDLERS["publish-release"](["v1.2.3"])
    publish_release.assert_called_once_with("v1.2.3")


def test_publish_release_dispatches_complete_release() -> None:
    """A PR explicitly requests the full release rather than archive-only publication."""
    with patch("koopa.release_publish.finish_release") as finish_release:
        _DEVELOP_HANDLERS["publish-release"](["v1.2.3", "--pr", "42"])
    finish_release.assert_called_once_with("v1.2.3", 42)


def test_publish_docs_forwards_options() -> None:
    """Test that publish-docs forwards its CLI options."""
    with patch("koopa.site.publish_docs") as publish_docs:
        _DEVELOP_HANDLERS["publish-docs"](["--no-invalidate", "--dry-run"])
    publish_docs.assert_called_once_with(invalidate=False, dryrun=True)


def test_prune_stale_docs_forwards_option() -> None:
    """Test that prune-stale-docs forwards its CLI option."""
    with patch("koopa.site.prune_stale") as prune_stale:
        _DEVELOP_HANDLERS["prune-stale-docs"](["--no-dryrun"])
    prune_stale.assert_called_once_with(dryrun=False)


def test_activation_speed_test_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Test activation-speed-test --help exits cleanly."""
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["activation-speed-test"](["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "threshold" in captured.out.lower()


@pytest.mark.parametrize(
    ("times_ms", "fails", "summary"),
    [
        ([170, 188, 752], False, "mean=179ms"),
        ([410, 450, 752], True, "mean=430ms"),
        ([170, 752], True, "mean=461ms"),
    ],
)
def test_activation_speed_test_trims_slowest_run(
    times_ms: list[int],
    fails: bool,
    summary: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A single slow outlier is excluded, but sustained regressions still fail."""
    clock = [value for duration in times_ms for value in (0.0, duration / 1000)]
    with (
        patch("koopa.cli_develop.shutil.which", return_value="/bin/zsh"),
        patch("koopa.cli_develop.subprocess.run") as run,
        patch("time.monotonic", side_effect=clock),
        patch("koopa.alert.alert"),
        patch("koopa.alert.alert_success"),
    ):
        args = ["--shells", "zsh", "--runs", str(len(times_ms))]
        if fails:
            with pytest.raises(SystemExit) as exc_info:
                _DEVELOP_HANDLERS["activation-speed-test"](args)
            assert exc_info.value.code == 1
        else:
            _DEVELOP_HANDLERS["activation-speed-test"](args)
    assert run.call_count == len(times_ms)
    assert summary in capsys.readouterr().out


def test_activation_fork_audit_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Test activation-fork-audit --help exits cleanly."""
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["activation-fork-audit"](["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "fork" in captured.out.lower()


def test_activation_fork_audit_passes(capsys: pytest.CaptureFixture[str]) -> None:
    """Test that the current codebase passes the fork audit at current thresholds."""
    # This test enforces that activation-path fork counts do not regress.
    # If this test fails, a recent change added unnecessary subprocess forks
    # to the shell activation path. Check the --verbose output for culprits.
    _DEVELOP_HANDLERS["activation-fork-audit"](["--verbose"])
    captured = capsys.readouterr()
    assert "PASS" in captured.out
    assert "FAIL" not in captured.out


# ---------------------------------------------------------------------------
# _detect_color_mode_thrash unit tests
# ---------------------------------------------------------------------------


def test_detect_color_mode_thrash_healthy() -> None:
    """A log with one genuine toggle and stabilization is not thrash."""
    lines = [
        "▸ Applying color mode: dark\n",
        "** Color mode already applied: dark\n",
        "** Color mode already applied: dark\n",
        "▸ Applying color mode: light\n",  # legitimate user toggle
        "** Color mode already applied: light\n",
        "** Color mode already applied: light\n",
    ]
    longest, _ = _detect_color_mode_thrash(lines)
    assert longest < 4


def test_detect_color_mode_thrash_detected() -> None:
    """Four consecutive alternating applies with no stabilization is thrash."""
    lines = [
        "▸ Applying color mode: light\n",
        "▸ Applying color mode: dark\n",
        "▸ Applying color mode: light\n",
        "▸ Applying color mode: dark\n",
    ]
    longest, run = _detect_color_mode_thrash(lines)
    assert longest >= 4
    modes = [m for m, _ in run]
    # Verify the run strictly alternates.
    for i in range(1, len(modes)):
        assert modes[i] != modes[i - 1], "run should strictly alternate"


def test_detect_color_mode_thrash_stabilization_resets_run() -> None:
    """An 'already applied' line between applies resets the run counter."""
    lines = [
        "▸ Applying color mode: dark\n",
        "▸ Applying color mode: light\n",
        "▸ Applying color mode: dark\n",
        "** Color mode already applied: dark\n",  # stabilization — reset
        "▸ Applying color mode: light\n",
        "▸ Applying color mode: dark\n",
    ]
    longest, _ = _detect_color_mode_thrash(lines)
    # The first burst is length 3, reset, then another 2 — no burst reaches 4.
    assert longest < 4


def test_detect_color_mode_thrash_tolerates_prefixes() -> None:
    """Lines with ▸/indented alert prefixes and plain lines all parse correctly."""
    lines_with_prefix = [
        "▸ Applying color mode: dark\n",
        "▸ Applying color mode: light\n",
        "▸ Applying color mode: dark\n",
        "▸ Applying color mode: light\n",
    ]
    lines_indented = [
        "   Applying color mode: dark\n",
        "   Applying color mode: light\n",
        "   Applying color mode: dark\n",
        "   Applying color mode: light\n",
    ]
    lines_plain = [
        "Applying color mode: dark\n",
        "Applying color mode: light\n",
        "Applying color mode: dark\n",
        "Applying color mode: light\n",
    ]
    longest_prefix, _ = _detect_color_mode_thrash(lines_with_prefix)
    longest_indented, _ = _detect_color_mode_thrash(lines_indented)
    longest_plain, _ = _detect_color_mode_thrash(lines_plain)
    assert longest_prefix == 4
    assert longest_indented == 4
    assert longest_plain == 4


def test_detect_color_mode_thrash_parses_timestamps() -> None:
    """ISO-8601 timestamps are captured and detection still triggers."""
    lines = [
        "[2026-06-06T19:46:47-04:00] Applying color mode: light\n",
        "[2026-06-06T19:46:48-04:00] Applying color mode: dark\n",
        "[2026-06-06T19:46:49-04:00] Applying color mode: light\n",
        "[2026-06-06T19:46:50-04:00] Applying color mode: dark\n",
    ]
    longest, run = _detect_color_mode_thrash(lines)
    assert longest >= 4
    # Timestamps should be captured.
    timestamps = [ts for _, ts in run]
    assert all(ts is not None for ts in timestamps)
    assert timestamps[0] == "2026-06-06T19:46:47-04:00"
    assert timestamps[-1] == "2026-06-06T19:46:50-04:00"


def test_detect_color_mode_thrash_untimestamped_returns_none_ts() -> None:
    """Lines without timestamps return None for the timestamp field."""
    lines = [
        "▸ Applying color mode: dark\n",
        "▸ Applying color mode: light\n",
        "▸ Applying color mode: dark\n",
        "▸ Applying color mode: light\n",
    ]
    longest, run = _detect_color_mode_thrash(lines)
    assert longest >= 4
    assert all(ts is None for _, ts in run)


def test_detect_color_mode_thrash_empty_log() -> None:
    """An empty log returns zero length and empty run."""
    longest, run = _detect_color_mode_thrash([])
    assert longest == 0
    assert run == []


# ---------------------------------------------------------------------------
# _handle_color_mode_audit integration tests (via temp log files)
# ---------------------------------------------------------------------------


def test_color_mode_audit_help(capsys: pytest.CaptureFixture[str]) -> None:
    """--help exits cleanly with usage info."""
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["color-mode-audit"](["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "thrash" in captured.out.lower()


def test_color_mode_audit_passes_on_clean_log(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A log with no thrash produces PASS and exit 0."""
    log = tmp_path / "color-mode-sync.log"
    log.write_text(
        "▸ Applying color mode: dark\n"
        "** Color mode already applied: dark\n"
        "** Color mode already applied: dark\n"
        "▸ Applying color mode: light\n"
        "** Color mode already applied: light\n"
    )
    _DEVELOP_HANDLERS["color-mode-audit"](["--log", str(log)])
    captured = capsys.readouterr()
    assert "PASS" in captured.out
    assert "FAIL" not in captured.out


def test_color_mode_audit_fails_on_thrash_log(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A log with thrash produces FAIL and exit 1."""
    log = tmp_path / "color-mode-sync.log"
    log.write_text(
        "▸ Applying color mode: light\n"
        "▸ Applying color mode: dark\n"
        "▸ Applying color mode: light\n"
        "▸ Applying color mode: dark\n"
    )
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["color-mode-audit"](["--log", str(log)])
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "FAIL" in captured.out


def test_color_mode_audit_verbose_on_thrash(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--verbose reports the mode sequence on a thrashing log."""
    log = tmp_path / "color-mode-sync.log"
    log.write_text(
        "[2026-06-06T19:46:47-04:00] Applying color mode: light\n"
        "[2026-06-06T19:46:48-04:00] Applying color mode: dark\n"
        "[2026-06-06T19:46:49-04:00] Applying color mode: light\n"
        "[2026-06-06T19:46:50-04:00] Applying color mode: dark\n"
    )
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["color-mode-audit"](["--log", str(log), "--verbose"])
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "FAIL" in captured.out
    assert "light" in captured.out
    assert "dark" in captured.out
    assert "2026-06-06T19:46:47" in captured.out


def test_color_mode_audit_missing_log_is_pass(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A missing --log path produces PASS (no log = nothing to complain about)."""
    _DEVELOP_HANDLERS["color-mode-audit"](["--log", str(tmp_path / "nonexistent.log")])
    captured = capsys.readouterr()
    assert "PASS" in captured.out


def test_detect_color_mode_thrash_ignores_scheduled_flips() -> None:
    """Applies hours apart are normal 09:00/17:00 flips, not thrash.

    The launch agent writes no "already applied" line between flips, so two
    days of the schedule give four alternating applies with nothing between.
    """
    lines = [
        "[2026-11-06T09:00:08-05:00] Applying color mode: light\n",
        "[2026-11-06T17:00:08-05:00] Applying color mode: dark\n",
        "[2026-11-07T09:00:08-05:00] Applying color mode: light\n",
        "[2026-11-07T17:00:08-05:00] Applying color mode: dark\n",
    ]
    longest, _ = _detect_color_mode_thrash(lines)
    assert longest == 1


def test_detect_color_mode_thrash_still_flags_fast_flips() -> None:
    """Alternating applies seconds apart still count as one thrash run."""
    lines = [
        "[2026-11-07T09:00:01-05:00] Applying color mode: light\n",
        "[2026-11-07T09:00:03-05:00] Applying color mode: dark\n",
        "[2026-11-07T09:00:05-05:00] Applying color mode: light\n",
        "[2026-11-07T09:00:07-05:00] Applying color mode: dark\n",
    ]
    longest, _ = _detect_color_mode_thrash(lines)
    assert longest == 4


# -- check-skills ---------------------------------------------------------------

_CLEAN_SKILL_MD = """---
name: example
description: >-
  A short description under the budget. Use when testing.
---

# Example
"""


def _write_skill(tmp_path: Path, name: str, content: str) -> Path:
    """Write a SKILL.md under tmp_path/name/SKILL.md and return its root dir."""
    skill_dir = tmp_path / name
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(content)
    return tmp_path


def test_check_skills_help(capsys: pytest.CaptureFixture[str]) -> None:
    """--help exits cleanly with usage info."""
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"](["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "frontmatter" in captured.out.lower()


def test_check_skills_passes_on_clean_skill(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A skill using 'description: >-' within budget passes with exit 0."""
    root = _write_skill(tmp_path, "example", _CLEAN_SKILL_MD)
    _DEVELOP_HANDLERS["check-skills"]([str(root)])
    captured = capsys.readouterr()
    assert "passed" in captured.err.lower() or "passed" in captured.out.lower()


def test_check_skills_fails_on_plain_folded_scalar(tmp_path: Path) -> None:
    """A plain 'description: >' fails, since it adds a trailing-newline char."""
    content = _CLEAN_SKILL_MD.replace("description: >-", "description: >")
    root = _write_skill(tmp_path, "example", content)
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(root)])
    assert exc_info.value.code == 1


def test_check_skills_fails_on_colon_space_in_description(tmp_path: Path) -> None:
    """A colon-space in the description fails, since Copilot's YAML parser rejects it."""
    content = _CLEAN_SKILL_MD.replace(
        "description: >-\n", "description: >-\n  Topic: details.\n", 1
    )
    root = _write_skill(tmp_path, "example", content)
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(root)])
    assert exc_info.value.code == 1


def test_check_skills_fails_on_inline_description(tmp_path: Path) -> None:
    """An inline (non-block-scalar) description fails."""
    content = """---
name: example
description: An inline description on one line.
---
"""
    root = _write_skill(tmp_path, "example", content)
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(root)])
    assert exc_info.value.code == 1


def test_check_skills_fails_on_missing_frontmatter(tmp_path: Path) -> None:
    """A SKILL.md with no frontmatter delimiters fails."""
    root = _write_skill(tmp_path, "example", "# Example\n\nNo frontmatter here.\n")
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(root)])
    assert exc_info.value.code == 1


def test_check_skills_no_skills_found_errors(tmp_path: Path) -> None:
    """An empty root directory (no SKILL.md files) is an error, not a silent pass."""
    empty_root = tmp_path / "empty"
    empty_root.mkdir()
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(empty_root)])
    assert exc_info.value.code == 1


def test_check_skills_repo_trees_pass() -> None:
    """The real koopa skill trees (post-normalization) pass check-skills."""
    _DEVELOP_HANDLERS["check-skills"]([])


def test_check_skills_fails_on_name_dir_mismatch(tmp_path: Path) -> None:
    """A 'name:' that does not match its directory fails."""
    root = _write_skill(tmp_path, "other", _CLEAN_SKILL_MD)
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(root)])
    assert exc_info.value.code == 1


def test_check_skills_fails_on_bad_name_format(tmp_path: Path) -> None:
    """An uppercase or underscored 'name:' fails, even when it matches its directory."""
    content = _CLEAN_SKILL_MD.replace("name: example", "name: Example_Skill")
    root = _write_skill(tmp_path, "Example_Skill", content)
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(root)])
    assert exc_info.value.code == 1


def test_check_skills_fails_on_missing_trigger_phrase(tmp_path: Path) -> None:
    """A description with no trigger phrase fails."""
    content = _CLEAN_SKILL_MD.replace(" Use when testing.", "")
    root = _write_skill(tmp_path, "example", content)
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(root)])
    assert exc_info.value.code == 1


def test_check_skills_trigger_phrase_across_line_break(tmp_path: Path) -> None:
    """A trigger phrase split across a folded line break still counts."""
    content = """---
name: example
description: >-
  A short description under the budget. Use
  when testing.
---
"""
    root = _write_skill(tmp_path, "example", content)
    _DEVELOP_HANDLERS["check-skills"]([str(root)])


def test_check_skills_fails_on_prefix_outlier(tmp_path: Path) -> None:
    """A skill directory lacking the majority prefix in its root fails."""
    for name in ("acme-a", "acme-b", "other-c"):
        content = _CLEAN_SKILL_MD.replace("name: example", f"name: {name}")
        skill_dir = tmp_path / name
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(content)
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["check-skills"]([str(tmp_path)])
    assert exc_info.value.code == 1


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["a-x", "a-y", "b-z"], "a"),
        (["a-x", "b-y"], None),
        (["solo"], None),
        (["a-x", "a-y", "plain"], "a"),
    ],
)
def test_skill_infer_prefix(names: list[str], expected: str | None) -> None:
    """The inferred prefix is the segment shared by a strict majority of names."""
    assert _skill_infer_prefix(names) == expected


def test_check_skills_body_soft_ceiling_is_advisory(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A skill body over the soft ceiling gets a note, not an error."""
    long_body = "\n".join(f"line {i}" for i in range(601))
    content = _CLEAN_SKILL_MD + long_body + "\n"
    root = _write_skill(tmp_path, "example", content)
    _DEVELOP_HANDLERS["check-skills"]([str(root)])
    captured = capsys.readouterr()
    assert "soft ceiling" in (captured.out + captured.err).lower()


@pytest.mark.parametrize(
    ("relpath", "prefix"),
    [
        (".agents/rules", "koopa-"),
        ("opt/dotfiles/chezmoi/dot_agents/rules", "dotfiles-"),
    ],
)
def test_rule_files_carry_prefix(relpath: str, prefix: str) -> None:
    """Every rule file under a known rules tree carries that tree's prefix."""
    rules_dir = Path(koopa_prefix()) / relpath
    if not rules_dir.is_dir():
        pytest.skip(f"{rules_dir} not present (separate clone)")
    rule_files = sorted(rules_dir.glob("*.md"))
    assert rule_files, f"no rule files found under {rules_dir}"
    for rule_file in rule_files:
        assert rule_file.name.startswith(prefix), f"{rule_file} does not start with {prefix!r}"


@pytest.mark.parametrize(
    ("length", "should_fail"),
    [(1023, False), (1024, True)],
)
def test_skill_frontmatter_errors_length_boundary(
    tmp_path: Path,
    length: int,
    should_fail: bool,
) -> None:
    """1023 raw chars passes; 1024 fails — the exact Agent Skills spec budget boundary."""
    description = ("Use when x. " + "x" * length)[:length]
    content = f"""---
name: example
description: >-
  {description}
---
"""
    root = _write_skill(tmp_path, "example", content)
    errors = _skill_frontmatter_errors(str(root / "example" / "SKILL.md"))
    assert bool(errors) is should_fail


# -- push-installer: version derivation from filename -------------------------


@pytest.mark.parametrize(
    ("app", "filename", "expected"),
    [
        ("cellranger", "cellranger-10.0.0.tar.gz", "10.0.0"),
        ("bcl-convert", "bcl-convert-4.5.4-linux-x86_64.tar.xz", "4.5.4"),
        ("cellranger", "10.0.0.tar.xz", "10.0.0"),
        ("cellranger", "cellranger.tar.gz", None),
    ],
)
def test_version_from_filename(app: str, filename: str, expected: str | None) -> None:
    """Test that a version is best-effort extracted from a vendor tarball filename."""
    assert _version_from_filename(app, filename) == expected


# -- push-installer: no 'installer_artifact' declared --------------------------


def test_push_installer_errors_when_field_missing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """push-installer exits 1 when the app has no 'installer_artifact' in app.json."""
    tarball = tmp_path / "ripgrep-14.1.0.tar.gz"
    with gzip.open(tarball, "wb") as fh:
        fh.write(b"not a real tar, just needs valid gzip magic bytes")
    with (
        patch("koopa.install._has_private_access", return_value=True),
        patch("shutil.which", return_value="/usr/bin/aws"),
        patch("koopa.io.import_app_json", return_value={"ripgrep": {"version": "14.0.0"}}),
        pytest.raises(SystemExit) as exc_info,
    ):
        _DEVELOP_HANDLERS["push-installer"](["ripgrep", str(tarball)])
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "installer_artifact" in captured.err


def test_push_installer_errors_without_private_access(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """push-installer exits 1 when the acidgenomics AWS profile isn't available."""
    tarball = tmp_path / "cellranger-10.0.0.tar.gz"
    with gzip.open(tarball, "wb") as fh:
        fh.write(b"not a real tar, just needs valid gzip magic bytes")
    with (
        patch("koopa.install._has_private_access", return_value=False),
        pytest.raises(SystemExit) as exc_info,
    ):
        _DEVELOP_HANDLERS["push-installer"](["cellranger", str(tarball)])
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "private access" in captured.err.lower() or "acidgenomics" in captured.err


# -- scrub-install-info ---------------------------------------------------


_DUMMY_SECRET_VALUE = "super-secret-token-value-should-never-print"


def _write_scrubbable_info(tmp_path: Path) -> Path:
    import json

    install_dir = tmp_path / "app" / "myapp" / "1.0" / ".install"
    install_dir.mkdir(parents=True)
    info_file = install_dir / "info.json"
    info_file.write_text(
        json.dumps(
            {
                "name": "myapp",
                "environ": {"PATH": "/usr/bin", "SOME_TOKEN": _DUMMY_SECRET_VALUE},
            },
        ),
    )
    return info_file


def test_scrub_install_info_reports_and_writes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """scrub-install-info rewrites the file and reports only the removed key name."""
    import json

    info_file = _write_scrubbable_info(tmp_path)

    with patch("koopa.prefix.app_prefix", return_value=str(tmp_path / "app")):
        _DEVELOP_HANDLERS["scrub-install-info"](["myapp"])

    captured = capsys.readouterr()
    assert "SOME_TOKEN" in captured.err
    assert _DUMMY_SECRET_VALUE not in captured.err
    written = json.loads(info_file.read_text())
    assert written["environ"] == {"PATH": "/usr/bin"}


def test_scrub_install_info_dry_run_reports_without_writing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """scrub-install-info --dry-run reports without modifying the file."""
    info_file = _write_scrubbable_info(tmp_path)
    original_text = info_file.read_text()

    with patch("koopa.prefix.app_prefix", return_value=str(tmp_path / "app")):
        _DEVELOP_HANDLERS["scrub-install-info"](["myapp", "--dry-run"])

    captured = capsys.readouterr()
    assert "Would scrub" in captured.err
    assert info_file.read_text() == original_text


def test_run_tool_quiet_pass_hides_output(capsys: pytest.CaptureFixture[str]) -> None:
    """_run_tool with quiet=True prints nothing on a pass."""
    returncode = _run_tool([sys.executable, "-c", "print('noise')"], quiet=True)

    assert returncode == 0
    captured = capsys.readouterr()
    assert captured.out == ""


def test_run_tool_quiet_fail_prints_captured_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """_run_tool with quiet=True prints captured output only on failure."""
    returncode = _run_tool(
        [sys.executable, "-c", "print('boom'); raise SystemExit(3)"],
        quiet=True,
    )

    assert returncode == 3
    captured = capsys.readouterr()
    assert "boom" in captured.out


def test_run_tool_not_quiet_streams_live() -> None:
    """_run_tool with quiet=False lets the command's own output print live."""
    returncode = _run_tool([sys.executable, "-c", "print('noise')"], quiet=False)

    assert returncode == 0


def test_run_pytest_uses_all_available_workers() -> None:
    """Pytest uses pytest-xdist to run tests in parallel."""
    with (
        patch("koopa.prefix.python_prefix", return_value="/repo/lang/python"),
        patch("koopa.cli_develop.shutil.which", return_value="/usr/bin/pytest"),
        patch("koopa.cli_develop._run_tool", return_value=0) as run_tool,
    ):
        assert _run_pytest(["--tb=short"]) == 0

    run_tool.assert_called_once_with(
        [
            "/usr/bin/pytest",
            "/repo/lang/python/tests",
            "-n",
            "auto",
            "--tb=short",
        ],
        quiet=False,
        env=ANY,
    )


def test_ruff_check_includes_agent_and_plugin_files() -> None:
    """The Ruff lint phase includes the agent and plugin trees."""
    from koopa.cli_develop import _run_ruff_check

    with (
        patch("koopa.prefix.koopa_prefix", return_value="/repo"),
        patch("koopa.prefix.python_prefix", return_value="/repo/lang/python"),
        patch("koopa.cli_develop.shutil.which", return_value="/bin/ruff"),
        patch("koopa.cli_develop._run_tool", return_value=0) as run_tool,
    ):
        assert _run_ruff_check([], quiet=True) == 0
    run_tool.assert_called_once_with(
        [
            "/bin/ruff",
            "check",
            "/repo/lang/python/src/koopa",
            "/repo/.agents",
            "/repo/plugins",
        ],
        quiet=True,
    )


def test_ruff_format_checks_agent_and_plugin_files() -> None:
    """The Ruff format phase includes the agent and plugin trees."""
    from koopa.cli_develop import _run_ruff_format_check

    with (
        patch("koopa.prefix.koopa_prefix", return_value="/repo"),
        patch("koopa.prefix.python_prefix", return_value="/repo/lang/python"),
        patch("koopa.cli_develop.shutil.which", return_value="/bin/ruff"),
        patch("koopa.cli_develop._run_tool", return_value=0) as run_tool,
    ):
        assert _run_ruff_format_check([], quiet=True) == 0
    run_tool.assert_called_once_with(
        [
            "/bin/ruff",
            "format",
            "--check",
            "/repo/lang/python/src/koopa",
            "/repo/.agents",
            "/repo/plugins",
        ],
        quiet=True,
    )


def test_markdownlint_uses_repository_paths() -> None:
    """Lint both Markdown trees even when invoked outside the repository."""
    from koopa.cli_develop import _run_markdownlint

    with (
        patch("koopa.prefix.koopa_prefix", return_value="/repo"),
        patch("koopa.cli_develop.shutil.which", return_value="/bin/markdownlint-cli2"),
        patch("koopa.cli_develop._run_tool", return_value=1) as run_tool,
    ):
        assert _run_markdownlint([], quiet=True) == 1
    run_tool.assert_called_once_with(
        [
            "/bin/markdownlint-cli2",
            "--config",
            "/repo/.markdownlint-cli2.jsonc",
            "/repo/.agents/**/*.md",
            "/repo/plugins/**/*.md",
        ],
        quiet=True,
    )


def test_markdownlint_reports_missing_tool() -> None:
    """A missing Markdown linter must not silently pass the quality gate."""
    from koopa.cli_develop import _run_markdownlint

    with (
        patch("koopa.cli_develop.shutil.which", return_value=None),
        pytest.raises(RuntimeError, match="markdownlint-cli2 is not installed"),
    ):
        _run_markdownlint([])


@pytest.mark.parametrize(("shell", "shebang"), [("sh", "#!/bin/sh"), ("bash", "#!/bin/bash")])
def test_shellcheck_checks_authored_sources_not_zsh_or_bundles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, shell: str, shebang: str
) -> None:
    """Warnings in either shell tree fail, while zsh and generated bundles are not linted."""
    from koopa.cli_develop import _run_shellcheck

    if shutil.which("shellcheck") is None:
        pytest.skip("shellcheck is not installed")
    for kind in ("sh", "bash", "zsh"):
        root = tmp_path / kind
        (root / "include").mkdir(parents=True)
        (root / "include" / "functions.sh").write_text("not valid shell [[[\n")
        monkeypatch.setattr(f"koopa.prefix.{kind}_prefix", lambda root=root: str(root))
    (tmp_path / "zsh" / "invalid.sh").write_text("#!/usr/bin/env zsh\nprint ${(j:,:)array}\n")
    other = "bash" if shell == "sh" else "sh"
    (tmp_path / other / "valid.sh").write_text('printf "%s\\n" "ok"\n')
    source = tmp_path / shell / "nested" / "script.sh"
    source.parent.mkdir()
    source.write_text(f'{shebang}\nprintf "%s\\n" "$undefined_variable"\n')
    assert _run_shellcheck([], quiet=True) != 0
    source.write_text(f'{shebang}\nprintf "%s\\n" "ok"\n')
    assert _run_shellcheck([], quiet=True) == 0


def test_shellcheck_requires_both_shell_trees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Missing source trees cannot produce a misleading successful check."""
    from koopa.cli_develop import _run_shellcheck

    monkeypatch.setattr("koopa.cli_develop.shutil.which", lambda _: "/bin/shellcheck")
    for kind in ("sh", "bash", "zsh"):
        monkeypatch.setattr(f"koopa.prefix.{kind}_prefix", lambda: str(tmp_path))
    assert _run_shellcheck([], quiet=True) == 1
    assert "No POSIX shell files" in capsys.readouterr().err


def test_shellcheck_requires_installed_tool() -> None:
    """The quality gate does not silently skip a missing ShellCheck."""
    from koopa.cli_develop import _run_shellcheck

    with (
        patch("koopa.cli_develop.shutil.which", return_value=None),
        pytest.raises(RuntimeError, match="shellcheck is not installed"),
    ):
        _run_shellcheck([])


def test_handle_check_all_pass(capsys: pytest.CaptureFixture[str]) -> None:
    """Develop check reports success when every phase passes."""
    runners = [
        "_run_agent_config_check",
        "_run_ruff_check",
        "_run_ruff_format_check",
        "_run_markdownlint",
        "_run_shellcheck",
        "_run_pyright",
        "_run_ty",
        "_run_pyrefly",
        "_run_numpydoc",
        "_run_activation_speed_check",
        "_run_pytest",
    ]
    patches = [patch(f"koopa.cli_develop.{name}", return_value=0) for name in runners]
    for p in patches:
        p.start()
    times = iter([0, 61, 100, 1300, *[v for _ in range(9) for v in (2000, 2001)]])
    with (
        patch("koopa.cli_develop.time.monotonic", side_effect=lambda: next(times)),
        patch("koopa.progress._use_color", return_value=True),
    ):
        try:
            _DEVELOP_HANDLERS["check"](["--force"])
        finally:
            for p in patches:
                p.stop()

    captured = capsys.readouterr()
    assert "All checks passed." in captured.err
    assert "\033[33m[1m01s]\033[0m" in captured.err
    assert "\033[31m[20m00s]\033[0m" in captured.err


def test_gate_pytest_excludes_hanging_lig_pty_cases() -> None:
    """The push gate excludes the Lig PTY cases, while standalone pytest stays unfiltered."""
    from koopa.cli_develop import _run_gate_pytest

    with patch("koopa.cli_develop._run_pytest", return_value=0) as run_pytest:
        assert _run_gate_pytest([], quiet=True) == 0

    run_pytest.assert_called_once_with(
        ["-k", "not test_lig_bash_pre_uses_running_shell_for_login_argv0"],
        quiet=True,
    )


def test_handle_check_stops_at_first_failure(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Develop check stops at the first failed phase instead of running the rest."""
    with (
        patch("koopa.cli_develop._run_agent_config_check", return_value=0) as agent_config,
        patch("koopa.cli_develop._run_ruff_check", return_value=0) as ruff_check,
        patch("koopa.cli_develop._run_ruff_format_check", return_value=1) as ruff_format,
        patch("koopa.cli_develop._run_markdownlint", return_value=0) as markdownlint,
        patch("koopa.cli_develop._run_pyright", return_value=0) as pyright,
        patch("koopa.cli_develop._run_ty", return_value=0) as ty,
        patch("koopa.cli_develop._run_pyrefly", return_value=0) as pyrefly,
        patch("koopa.cli_develop._run_numpydoc", return_value=0) as numpydoc,
        patch("koopa.cli_develop._run_activation_speed_check", return_value=0) as speed,
        patch("koopa.cli_develop._run_pytest", return_value=0) as pytest_,
    ):
        with pytest.raises(RuntimeError, match="ruff format"):
            _DEVELOP_HANDLERS["check"](["--force"])

        agent_config.assert_called_once_with([], quiet=True)
        ruff_check.assert_called_once_with([], quiet=True)
        ruff_format.assert_called_once_with([], quiet=True)
        for runner in (markdownlint, pyright, ty, pyrefly, numpydoc, speed, pytest_):
            runner.assert_not_called()

    captured = capsys.readouterr()
    assert "agent config " in captured.err
    assert "ruff check " in captured.err
    assert "ruff format " not in captured.err
    assert "pyright " not in captured.err


def test_check_stops_when_markdown_lint_fails() -> None:
    """A Markdown lint failure stops the gate before type checking."""
    with (
        patch("koopa.cli_develop._run_agent_config_check", return_value=0),
        patch("koopa.cli_develop._run_ruff_check", return_value=0),
        patch("koopa.cli_develop._run_ruff_format_check", return_value=0),
        patch("koopa.cli_develop._run_markdownlint", return_value=1) as markdownlint,
        patch("koopa.cli_develop._run_pyright") as pyright,
        pytest.raises(RuntimeError, match="markdown lint failed"),
    ):
        _DEVELOP_HANDLERS["check"](["--force"])
    markdownlint.assert_called_once_with([], quiet=True)
    pyright.assert_not_called()


def test_check_stops_when_shellcheck_fails() -> None:
    """Shell warnings stop the gate before type checking."""
    with (
        patch("koopa.cli_develop._run_agent_config_check", return_value=0),
        patch("koopa.cli_develop._run_ruff_check", return_value=0),
        patch("koopa.cli_develop._run_ruff_format_check", return_value=0),
        patch("koopa.cli_develop._run_markdownlint", return_value=0),
        patch("koopa.cli_develop._run_shellcheck", return_value=1) as shellcheck,
        patch("koopa.cli_develop._run_pyright") as pyright,
        pytest.raises(RuntimeError, match="shellcheck failed"),
    ):
        _DEVELOP_HANDLERS["check"](["--force"])
    shellcheck.assert_called_once_with([], quiet=True)
    pyright.assert_not_called()


def test_check_spinner_uses_turtle_prefix(capsys: pytest.CaptureFixture[str]) -> None:
    """Check progress uses the turtle prefix."""
    import threading
    import time

    from koopa.cli_develop import _check_spinner

    stop = threading.Event()
    stop.set()
    _check_spinner("ruff check", stop, time.monotonic())
    output = capsys.readouterr().err
    assert "🐢 | Running ruff check" in output


def test_check_reports_unexpected_phase_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The CLI identifies the phase and traceback when a check raises unexpectedly."""
    from koopa import cli_main

    monkeypatch.setenv("KOOPA_DEVELOP", "1")
    monkeypatch.setattr(cli_main, "is_agent_session", lambda _: False)
    monkeypatch.setattr(sys, "argv", ["koopa", "develop", "check", "--force"])
    with (
        patch("koopa.cli_develop._run_agent_config_check", side_effect=TypeError("broken parser")),
        pytest.raises(SystemExit) as exc_info,
    ):
        cli_main.main()
    assert exc_info.value.code == 1
    error = capsys.readouterr().err
    assert "agent config encountered an unexpected error:" in error
    assert "Traceback (most recent call last):" in error
    assert "TypeError: broken parser" in error


def test_generate_agent_config_help(capsys: pytest.CaptureFixture[str]) -> None:
    """--help exits cleanly and mentions --check."""
    with pytest.raises(SystemExit) as exc_info:
        _DEVELOP_HANDLERS["generate-agent-config"](["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "--check" in captured.out


def test_check_runs_agent_config_first(capsys: pytest.CaptureFixture[str]) -> None:
    """Develop check's phase list runs 'agent config' before any other phase."""
    runners = [
        "_run_agent_config_check",
        "_run_ruff_check",
        "_run_ruff_format_check",
        "_run_markdownlint",
        "_run_shellcheck",
        "_run_pyright",
        "_run_ty",
        "_run_pyrefly",
        "_run_numpydoc",
        "_run_activation_speed_check",
        "_run_pytest",
    ]
    patches = [patch(f"koopa.cli_develop.{name}", return_value=0) for name in runners]
    for p in patches:
        p.start()
    try:
        _DEVELOP_HANDLERS["check"](["--force"])
    finally:
        for p in patches:
            p.stop()

    captured = capsys.readouterr()
    assert captured.err.index("agent config ") < captured.err.index("ruff check ")


def test_activation_speed_check_uses_three_bash_and_zsh_runs() -> None:
    """The check gate invokes the requested benchmark through the normal tool runner."""
    from koopa.cli_develop import _run_activation_speed_check

    with (
        patch("koopa.prefix.koopa_prefix", return_value="/repo"),
        patch("koopa.cli_develop._run_tool", return_value=1) as run_tool,
    ):
        assert _run_activation_speed_check([], quiet=True) == 1
    run_tool.assert_called_once_with(
        [
            "/repo/bin/koopa",
            "develop",
            "activation-speed-test",
            "--runs",
            "3",
            "--shells",
            "bash",
            "zsh",
            "--threshold-bash",
            "300",
        ],
        quiet=True,
    )


def test_check_stops_when_activation_speed_fails() -> None:
    """A timing regression fails the gate before pytest."""
    runners = [
        "_run_agent_config_check",
        "_run_ruff_check",
        "_run_ruff_format_check",
        "_run_markdownlint",
        "_run_shellcheck",
        "_run_pyright",
        "_run_ty",
        "_run_pyrefly",
        "_run_numpydoc",
    ]
    patches = [patch(f"koopa.cli_develop.{name}", return_value=0) for name in runners]
    for p in patches:
        p.start()
    try:
        with (
            patch("koopa.cli_develop._run_activation_speed_check", return_value=1) as speed,
            patch("koopa.cli_develop._run_pytest") as pytest_,
            pytest.raises(RuntimeError, match="activation speed failed"),
        ):
            _DEVELOP_HANDLERS["check"](["--force"])
        speed.assert_called_once_with([], quiet=True)
        pytest_.assert_not_called()
    finally:
        for p in patches:
            p.stop()

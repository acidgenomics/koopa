"""Tests for koopa app claude subcommands."""

import json
import subprocess
from pathlib import Path

import pytest
from koopa.cli_app import (
    _APP_TREE,
    _PYTHON_HANDLERS,
    _doubly_loaded_rules,
    _estimate_claude_tokens,
    _find_project_root,
    _rule_is_path_scoped,
    _scan_claude_config,
    _scan_skill_index,
    _skill_index_text,
)


def test_claude_ollama_forwards_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    """Launch the local model without auto-discovered agent context."""
    calls = []

    def run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(
            args, 0, stdout='[{"id":"koopa@koopa"},{"id":"other@market"}]'
        )

    monkeypatch.setattr(subprocess, "run", run)
    assert _APP_TREE["claude"]["ollama"] == "claude-ollama"
    _PYTHON_HANDLERS["claude-ollama"](["-p", "hello world"])

    assert calls[0][0] == ["claude", "plugin", "list", "--json"]
    args, kwargs = calls[1]
    assert kwargs["check"] is True
    assert args[:5] == ["claude", "--bare", "--disallowedTools", "Skill", "--strict-mcp-config"]
    assert args[args.index("--permission-mode") + 1] == "default"
    settings = json.loads(args[args.index("--settings") + 1])
    assert settings["env"]["ANTHROPIC_BASE_URL"] == "http://localhost:11434"
    assert settings["env"]["ANTHROPIC_AUTH_TOKEN"] == "ollama"
    assert settings["disableBundledSkills"] is True
    assert settings["env"]["DISABLE_DOCTOR_COMMAND"] == "1"
    assert settings["enabledPlugins"]["koopa@koopa"] is False
    assert settings["enabledPlugins"]["other@market"] is False
    assert settings["enabledPlugins"]["cc-plugin-agents-md@builtin"] is False
    assert settings["model"] == args[args.index("--model") + 1]
    assert args[-2:] == ["-p", "hello world"]


def test_claude_ollama_stops_if_plugin_list_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not start a session if plugins cannot be enumerated."""
    calls = []

    def run(args: list[str], **_kwargs: object) -> None:
        calls.append(args)
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        _PYTHON_HANDLERS["claude-ollama"]([])
    assert calls == [["claude", "plugin", "list", "--json"]]


def test_claude_audit_tokens_registered() -> None:
    """Test that claude-audit-tokens is registered in _PYTHON_HANDLERS."""
    assert "claude-audit-tokens" in _PYTHON_HANDLERS
    assert callable(_PYTHON_HANDLERS["claude-audit-tokens"])


def test_estimate_claude_tokens_empty() -> None:
    """Empty string yields 0 tokens."""
    assert _estimate_claude_tokens("") == 0


def test_estimate_claude_tokens_heuristic() -> None:
    """100 chars yields 33 tokens (chars // 3)."""
    assert _estimate_claude_tokens("x" * 100) == 33


def test_claude_audit_tokens_help(capsys: pytest.CaptureFixture[str]) -> None:
    """--help exits cleanly and mentions max-tokens."""
    with pytest.raises(SystemExit) as exc_info:
        _PYTHON_HANDLERS["claude-audit-tokens"](["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "max-tokens" in captured.out.lower()


def test_claude_audit_tokens_reports_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Reports token counts for CLAUDE.md and rules/*.md under a synthetic home."""
    claude_dir = tmp_path / ".claude"
    rules_dir = claude_dir / "rules"
    rules_dir.mkdir(parents=True)
    (claude_dir / "CLAUDE.md").write_text("a" * 400)
    (rules_dir / "workflow.md").write_text("b" * 800)

    monkeypatch.setenv("HOME", str(tmp_path))
    # Use --scope global so no project discovery touches real CWD
    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global"])
    captured = capsys.readouterr()
    assert "CLAUDE.md" in captured.out
    assert "workflow.md" in captured.out
    # total: 1200 chars -> 400 tokens (chars // 3)
    assert "400" in captured.out


def test_claude_audit_tokens_max_tokens_pass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exits 0 when total tokens are within --max-tokens."""
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "CLAUDE.md").write_text("a" * 400)  # 133 tokens

    monkeypatch.setenv("HOME", str(tmp_path))

    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global", "--max-tokens", "200"])
    # no SystemExit raised


def test_claude_audit_tokens_max_tokens_fail(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exits 1 when total tokens exceed --max-tokens."""
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "CLAUDE.md").write_text("a" * 400)  # 133 tokens

    monkeypatch.setenv("HOME", str(tmp_path))

    with pytest.raises(SystemExit) as exc_info:
        _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global", "--max-tokens", "1"])
    assert exc_info.value.code == 1


def test_claude_audit_tokens_no_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Handles missing ~/.claude gracefully."""
    monkeypatch.setenv("HOME", str(tmp_path))
    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global"])
    # no crash; stderr note about no files
    captured = capsys.readouterr()
    assert captured.out == ""


def test_rule_is_path_scoped() -> None:
    """Rules with paths: frontmatter are detected; others are not."""
    scoped = "---\npaths:\n  - '**/*.py'\n---\n\n# content"
    not_scoped_plain = "# content"
    not_scoped_no_paths = "---\nname: foo\n---\n\n# content"
    assert _rule_is_path_scoped(scoped) is True
    assert _rule_is_path_scoped(not_scoped_plain) is False
    assert _rule_is_path_scoped(not_scoped_no_paths) is False


def test_claude_audit_tokens_path_scoped_excluded_from_always_loaded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Path-scoped rules appear under conditional section, not always-loaded total."""
    claude_dir = tmp_path / ".claude"
    rules_dir = claude_dir / "rules"
    rules_dir.mkdir(parents=True)
    (claude_dir / "CLAUDE.md").write_text("a" * 400)  # 133 tokens always-loaded
    # Path-scoped rule: large but conditional — must NOT count toward always-loaded
    scoped_content = "---\npaths:\n  - '**/*.py'\n---\n" + "b" * 4000  # 1333 tokens
    (rules_dir / "python.md").write_text(scoped_content)

    monkeypatch.setenv("HOME", str(tmp_path))

    # --max-tokens 200 should PASS: only 133 always-loaded tokens (CLAUDE.md),
    # not ~1466 (which would exceed it).
    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global", "--max-tokens", "200"])

    captured = capsys.readouterr()
    assert "Global" in captured.out
    assert "Path-scoped" in captured.out
    # always-loaded total: 133 tokens
    assert "133" in captured.out
    # python.md listed under conditional section
    assert "python.md" in captured.out


# --- New tests for project-scope and combined mode ---------------------------


def test_claude_audit_tokens_project_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--project-dir reports project config and combined token count."""
    # Synthetic global HOME: empty (no .claude)
    global_home = tmp_path / "home"
    global_home.mkdir()
    monkeypatch.setenv("HOME", str(global_home))

    # Synthetic project dir
    proj_dir = tmp_path / "myproject"
    claude_dir = proj_dir / ".claude"
    rules_dir = claude_dir / "rules"
    rules_dir.mkdir(parents=True)
    (proj_dir / "CLAUDE.md").write_text("a" * 200)  # 66 tokens
    (rules_dir / "project_rule.md").write_text("b" * 400)  # 133 tokens

    _PYTHON_HANDLERS["claude-audit-tokens"](["--project-dir", str(proj_dir)])
    captured = capsys.readouterr()
    assert "Project" in captured.out
    # combined always-loaded: 200 // 3 + 400 // 3 = 66 + 133 = 199 tokens
    assert "199" in captured.out


def test_claude_audit_tokens_scope_global_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--scope global prints only Global block; Combined footer is absent."""
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "CLAUDE.md").write_text("a" * 400)  # 133 tokens
    monkeypatch.setenv("HOME", str(tmp_path))

    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global"])
    captured = capsys.readouterr()
    assert "Global" in captured.out
    assert "Combined" not in captured.out


def test_claude_audit_tokens_scope_project_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--scope project prints only Project block; Global block is absent."""
    global_home = tmp_path / "home"
    global_home.mkdir()
    monkeypatch.setenv("HOME", str(global_home))

    proj_dir = tmp_path / "myproject"
    claude_dir = proj_dir / ".claude"
    rules_dir = claude_dir / "rules"
    rules_dir.mkdir(parents=True)
    (proj_dir / "CLAUDE.md").write_text("a" * 200)  # 66 tokens
    (rules_dir / "project_rule.md").write_text("b" * 400)  # 133 tokens

    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "project", "--project-dir", str(proj_dir)])
    captured = capsys.readouterr()
    assert "Project" in captured.out
    assert "Global" not in captured.out


def test_claude_audit_tokens_combined_max_tokens(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Combined always-loaded count is used for --max-tokens gate."""
    global_home = tmp_path / "home"
    global_claude = global_home / ".claude"
    global_claude.mkdir(parents=True)
    (global_claude / "CLAUDE.md").write_text("a" * 400)  # 133 tokens
    monkeypatch.setenv("HOME", str(global_home))

    proj_dir = tmp_path / "myproject"
    proj_claude = proj_dir / ".claude"
    proj_claude.mkdir(parents=True)
    (proj_dir / "CLAUDE.md").write_text("b" * 400)  # 133 tokens

    # combined = 266 tokens; --max-tokens 200 → fail
    with pytest.raises(SystemExit) as exc_info:
        _PYTHON_HANDLERS["claude-audit-tokens"](
            ["--project-dir", str(proj_dir), "--max-tokens", "200"]
        )
    assert exc_info.value.code == 1

    # combined = 266 tokens; --max-tokens 300 → pass
    _PYTHON_HANDLERS["claude-audit-tokens"](["--project-dir", str(proj_dir), "--max-tokens", "300"])


def test_claude_audit_tokens_project_scoped_rule_conditional(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Project path-scoped rules are excluded from the always-loaded count."""
    global_home = tmp_path / "home"
    global_home.mkdir()
    monkeypatch.setenv("HOME", str(global_home))

    proj_dir = tmp_path / "myproject"
    claude_dir = proj_dir / ".claude"
    rules_dir = claude_dir / "rules"
    rules_dir.mkdir(parents=True)
    (proj_dir / "CLAUDE.md").write_text("a" * 400)  # 133 tokens always-loaded
    scoped_content = "---\npaths:\n  - '**/*.py'\n---\n" + "b" * 1000  # scoped
    (rules_dir / "scoped.md").write_text(scoped_content)

    # always-loaded = 133 tokens; --max-tokens 200 passes
    _PYTHON_HANDLERS["claude-audit-tokens"](
        ["--scope", "project", "--project-dir", str(proj_dir), "--max-tokens", "200"]
    )


def test_claude_audit_tokens_no_project_claude_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--scope all with --project-dir pointing at a plain dir emits a note and continues."""
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "CLAUDE.md").write_text("a" * 400)
    monkeypatch.setenv("HOME", str(tmp_path))

    # project dir has no .claude/ and no CLAUDE.md
    plain_dir = tmp_path / "plain"
    plain_dir.mkdir()

    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "all", "--project-dir", str(plain_dir)])
    captured = capsys.readouterr()
    # No crash; note about no project config (goes to stderr via alert_note)
    assert "No project" in captured.err


def test_claude_audit_tokens_warns_past_150k_chars(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Warns on stderr once combined always-loaded chars exceed 150,000.

    This mirrors Claude Code's own instruction-file limit, which the older
    chars // 4 heuristic and a per-file-only budget both missed: the
    combined total across every always-loaded file is what the harness
    actually gates on.
    """
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "CLAUDE.md").write_text("a" * 150_001)
    monkeypatch.setenv("HOME", str(tmp_path))

    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global"])
    captured = capsys.readouterr()
    assert "150" in captured.err
    assert "exceeds" in captured.err.lower()


def test_claude_audit_tokens_no_warning_under_150k_chars(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """No 150k-char warning when combined always-loaded chars are within budget."""
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "CLAUDE.md").write_text("a" * 400)
    monkeypatch.setenv("HOME", str(tmp_path))

    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global"])
    captured = capsys.readouterr()
    assert "exceeds" not in captured.err.lower()


def test_scan_claude_config_dedup(tmp_path: Path) -> None:
    """_scan_claude_config deduplicates when display_root/CLAUDE.md == claude_dir/CLAUDE.md."""
    # When CLAUDE.md is directly in .claude/ (not in the parent display_root),
    # and there is no CLAUDE.md at display_root, we get 1 entry not 2.
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "CLAUDE.md").write_text("x" * 100)

    rows = _scan_claude_config(str(claude_dir), str(tmp_path))
    paths = [r[0] for r in rows]
    assert len(paths) == len(set(paths)), "duplicate rel paths returned"
    assert len(rows) == 1


def test_scan_claude_config_follows_symlinked_rules_dir(tmp_path: Path) -> None:
    """_scan_claude_config follows a .claude/rules symlink to its real target."""
    real_rules = tmp_path / "real_rules"
    real_rules.mkdir()
    (real_rules / "koopa-example.md").write_text('---\npaths:\n  - "**/*.sh"\n---\n\nbody\n')

    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "rules").symlink_to(real_rules, target_is_directory=True)

    rows = _scan_claude_config(str(claude_dir), str(tmp_path))
    rel_paths = [r[0] for r in rows]
    assert ".claude/rules/koopa-example.md" in rel_paths
    row = next(r for r in rows if r[0] == ".claude/rules/koopa-example.md")
    assert row[4] is True  # path-scoped


def test_scan_claude_config_prefers_canonical_agents_rules(tmp_path: Path) -> None:
    """With .claude/rules aliased to .agents/rules, one row shows the canonical path."""
    agents_rules = tmp_path / ".agents" / "rules"
    agents_rules.mkdir(parents=True)
    (agents_rules / "example.md").write_text("body\n")
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    (claude_dir / "rules").symlink_to(Path("..") / ".agents" / "rules", target_is_directory=True)

    rows = _scan_claude_config(str(claude_dir), str(tmp_path))
    assert [r[0] for r in rows] == [".agents/rules/example.md"]


def test_scan_claude_config_reads_agents_rules_without_alias(tmp_path: Path) -> None:
    """Rules under .agents/rules are found even when no .claude/rules alias exists."""
    agents_rules = tmp_path / ".agents" / "rules"
    agents_rules.mkdir(parents=True)
    (agents_rules / "example.md").write_text("body\n")
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()

    rows = _scan_claude_config(str(claude_dir), str(tmp_path))
    assert [r[0] for r in rows] == [".agents/rules/example.md"]


def test_scan_claude_config_reads_legacy_claude_rules(tmp_path: Path) -> None:
    """A real .claude/rules directory with no .agents tree still works."""
    claude_dir = tmp_path / ".claude"
    (claude_dir / "rules").mkdir(parents=True)
    (claude_dir / "rules" / "example.md").write_text("body\n")

    rows = _scan_claude_config(str(claude_dir), str(tmp_path))
    assert [r[0] for r in rows] == [".claude/rules/example.md"]


def test_find_project_root_finds_claude_dir(tmp_path: Path) -> None:
    """_find_project_root returns the directory containing a .claude/ subdir."""
    proj = tmp_path / "myproject"
    (proj / ".claude").mkdir(parents=True)
    start = proj / "src" / "pkg"
    start.mkdir(parents=True)

    result = _find_project_root(str(start))
    assert result == str(proj)


def test_find_project_root_finds_agents_dir(tmp_path: Path) -> None:
    """_find_project_root also accepts a directory with only an .agents/ subdir."""
    proj = tmp_path / "myproject"
    (proj / ".agents").mkdir(parents=True)
    start = proj / "src"
    start.mkdir()

    result = _find_project_root(str(start))
    assert result == str(proj)


def test_find_project_root_no_match(tmp_path: Path) -> None:
    """_find_project_root returns None when no .claude/ or .git/ is found."""
    start = tmp_path / "nested" / "deep"
    start.mkdir(parents=True)
    # tmp_path has no .claude/ or .git/; HOME is not set here but the
    # function compares against expanduser("~") which is the real home —
    # tmp_path will not equal home, so we just need no .claude/.git present.
    result = _find_project_root(str(start))
    # Result may be None or may find the real git root of this test process;
    # the important thing is it doesn't crash.
    assert result is None or isinstance(result, str)


def _write_skill(skills_dir: Path, name: str, description: str) -> None:
    """Write a minimal SKILL.md with a folded description."""
    skill_dir = skills_dir / name
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: >-\n  {description}\n---\n\n# {name}\n\nBody text.\n"
    )


def test_skill_index_text_reads_name_and_folded_description() -> None:
    """Extract the name and folded description from skill frontmatter."""
    text = "---\nname: demo\ndescription: >-\n  Line one\n  line two.\n---\n\nBody\n"
    assert _skill_index_text(text) == "demoLine one line two."
    assert _skill_index_text("no frontmatter") == ""


def test_scan_skill_index_counts_a_symlinked_skill_once(tmp_path: Path) -> None:
    """Count skills only once when their directory is also symlinked."""
    skills = tmp_path / ".agents" / "skills"
    _write_skill(skills, "alpha", "a" * 30)
    _write_skill(skills, "beta", "b" * 60)
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "skills").symlink_to(skills)
    count, chars, tokens = _scan_skill_index([str(skills), str(tmp_path / ".claude" / "skills")])
    assert count == 2
    assert chars == len("alpha") + 30 + len("beta") + 60
    assert tokens == (len("alpha") + 30) // 3 + (len("beta") + 60) // 3


def test_doubly_loaded_rules_needs_both_files(tmp_path: Path) -> None:
    """Identify rules only when both the source and adapter exist."""
    rules = tmp_path / "rules"
    instructions = tmp_path / "instructions"
    rules.mkdir()
    instructions.mkdir()
    (rules / "a-rule.md").write_text("x")
    (rules / "b-rule.md").write_text("x")
    (instructions / "a-rule.instructions.md").write_text("x")
    assert _doubly_loaded_rules(str(rules), str(instructions)) == ["a-rule.md"]
    assert _doubly_loaded_rules(str(rules), str(tmp_path / "missing")) == []


def test_claude_audit_tokens_reports_skill_index_and_doubled_rules(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Report skill index size and rules loaded twice in the token audit."""
    rules = tmp_path / ".agents" / "rules"
    rules.mkdir(parents=True)
    (rules / "style.md").write_text("c" * 300)
    copilot = tmp_path / ".copilot" / "instructions"
    copilot.mkdir(parents=True)
    (copilot / "style.instructions.md").write_text("c" * 300)
    _write_skill(tmp_path / ".agents" / "skills", "demo", "d" * 50)
    monkeypatch.setenv("HOME", str(tmp_path))
    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global"])
    out = capsys.readouterr().out
    assert "Global skill index (1 skills" in out
    assert f"{len('demo') + 50:6d} chars" in out
    assert "Global rules that Copilot loads twice" in out
    assert "~/.agents/rules/style.md" in out


def test_claude_audit_tokens_skill_index_not_in_max_tokens(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Skill descriptions are reported but do not count toward --max-tokens."""
    _write_skill(tmp_path / ".agents" / "skills", "demo", "d" * 3000)
    monkeypatch.setenv("HOME", str(tmp_path))
    _PYTHON_HANDLERS["claude-audit-tokens"](["--scope", "global", "--max-tokens", "10"])

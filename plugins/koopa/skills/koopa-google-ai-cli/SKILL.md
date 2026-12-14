---
name: koopa-google-ai-cli
description: >-
  Configure Google Antigravity and its separate agy CLI with koopa rules and
  hooks. Use when integrating koopa with Antigravity or troubleshooting its
  customization loading.
---

# Google AI CLI integration

## Keep the app and CLI separate

The Antigravity desktop app and the `agy` CLI are separate products. On macOS,
the app can be installed with the Homebrew cask; koopa's `antigravity-cli` app
provides the separate `agy` executable. Updating one does not update the other.

## Check the installed reference first

Read `~/.gemini/antigravity/builtin/skills/agy-customizations/SKILL.md` and its
`docs/` references when present; they describe the installed app's customization
contract. Public pages at `https://antigravity.google/docs/` can lag: on
2026-11-30, the built-in hooks reference documented `continuationActive` while
the public hooks page did not. If neither source resolves a behavior, mark it
unverified and capture it in an authenticated, approved runtime.

## Discovery

Workspace discovery walks from the current directory up to the repository root,
reading `.agents/skills/*/SKILL.md`, `.agents/skills.json`, rules and
declarations at each ancestor. Global customizations live under
`~/.gemini/config/`, not `~/.agents/skills/`. JSON `entries` scan each named
directory one level deep; use `skills.json` for skill directories and
`plugins.json` for plugin directories. If a runtime does not follow a workspace
skills symlink, declare the canonical directory in `.agents/skills.json` instead
of copying the corpus.

Precedence, highest first: workspace discovery, workspace declarations, global
discovery, built-ins, global declarations. Customizations are deduplicated by
resolved path. Verify symlink traversal and name-collision behavior in the
actual client rather than assuming a documented path proves runtime loading.

## Register the plugin

For a local plugin, declare its parent directory in the appropriate
`plugins.json` (`.agents/plugins.json` in a workspace or
`~/.gemini/config/plugins.json` globally). Use `include_only` when the parent
directory contains multiple plugins. `agy plugin list` reports installed
plugins; it does not confirm discovery through `plugins.json`.

The plugin's directory name keys its entry in the `plugins` map of global
`config.json`. That entry overrides the manifest's `disabled` default.
`agy plugin enable` and `agy plugin disable` change this preference; verify the
intended plugin and obtain authorization before changing it.

With `enable-agent-plugins-spec` enabled, an Agent Plugins manifest can load
`mcp.json`; without it, native MCP definitions come from `mcp_config.json`.
Inspect the validator's findings before registration: enabling a plugin can also
expose its MCP servers. Agent Plugins variable expansion supports only
`${PLUGIN_ROOT}` and `${PLUGIN_DATA}`; arbitrary secret placeholders remain
literal. Never register a plugin to test skills if its MCP access is gated.

## Rules

Author shared rules once in `.agents/rules/`. Each rule uses `paths:` for Claude
and Copilot, plus Antigravity's native `trigger` and `globs` frontmatter where
needed. `.agents/rules.json` registers `.agents/rules` itself, so Antigravity
reads the canonical files instead of generated copies. Do not create a second
rule directory or duplicate rule bodies.

`koopa develop generate-agent-config` still generates Copilot instruction
adapters. Use `koopa develop generate-agent-config --check` to detect missing or
stale generated files.

Standalone rule adapters need a valid `trigger`, such as `always_on` or `glob`.
Always-on and global rules share a 20,000-token rules budget; over-budget rules
are demoted to file pointers. This is separate from the per-file limit below.

## Hooks

Antigravity reads a plugin's `hooks.json` from the plugin root. Koopa's root
`plugins/koopa/hooks.json` invokes `plugins/koopa/hooks/antigravity_dispatch.py`
for `PreToolUse` and `SessionStart`. The dispatcher converts Antigravity's
camelCase tool payloads to the existing Claude-format hook payloads and runs the
matching guards from `plugins/koopa/hooks/hooks.json`.

The nested `hooks/hooks.json` remains the Claude plugin configuration; it is not
loaded by Antigravity. `agy plugin validate` may report that nested file as
unused while still validating the root Antigravity hooks.

Native plugin discovery does not stage extension files. In contrast,
`agy plugin install` stages a nested hooks file when importing a pure Claude or
Gemini extension. Do not rely on that install-time conversion for a path
registered through `plugins.json`.

Hook commands run from the directory containing `hooks.json`; plugin hooks
receive `PLUGIN_ROOT` and, for installed plugins, `PLUGIN_DATA` in their
environment. Payload `cwd` describes the agent's directory, not the hook
process's working directory. In the `agy` TUI, `/hooks` lists active hooks.

The built-in Stop contract documents `continuationActive`: after a hook
continues a turn it is true, so a continuation hook should not request another
continuation. `fullyIdle` only describes background work and is not that guard.
Koopa still omits Stop routing pending a captured runtime payload confirming the
field; documentation alone is not an end-to-end hook test. PreCompact has no
established mapping.

## Agent-mode guard

Koopa treats a non-empty `AI_AGENT` environment variable as a coding-agent
marker and refuses commands that change the system. Verify whether the
Antigravity app or CLI sets this marker in its command environment before
relying on the CLI gate.

## Verify after setup

After installing the app and CLI, verify that:

- Antigravity loads the expected rules and skills, including any
  `.agents/skills` symlink in the workspace.
- The hook launcher finds koopa's pinned bootstrap or versioned Python and
  `gtimeout`; a copied plugin with a custom prefix needs `KOOPA_PREFIX`.
- A harmless command is allowed and a known-blocked command is denied by the
  `PreToolUse` hook, without executing the denied operation. Confirm that the
  root config's anchored matcher alternation actually routes all mapped tools.
- `AI_AGENT` is present when Antigravity launches commands and koopa refuses a
  system-changing command in that environment.

Do not configure MCP servers until the applicable data-use and platform terms
have been reviewed.

## Gotchas

- **A validator exit of zero is not full instruction loading.** Run
  `agy plugin validate plugins/koopa --json` (or the relevant plugin directory)
  and inspect findings. Skill bodies and rule files are capped at 24,000 bytes;
  bodies past the cap lose instructions, often trailing Gotchas. Keep critical
  guidance inside the cap and move situation-specific detail to references.
- **Registration, validation and live execution are different evidence.** If
  validation succeeds but discovery fails, inspect Customizations and `/hooks`
  in the authorized runtime. If still absent, report the exact missing
  component; do not duplicate directories or bypass the permission gate.
- **Retain the nested Claude hook config.** Its expected Antigravity warning
  does not justify removing a configuration another client still needs.

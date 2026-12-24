---
name: koopa-vscode
description: >-
  VS Code terminal font configuration, Nerd Font glyph debugging, the shared
  settings.json.tmpl partial architecture across Code/Antigravity/Cursor/Positron,
  and Quarto/LuaLS setup for koopa. Use when debugging missing terminal glyphs
  (tofu), changing the VS Code terminal or editor font, understanding the App
  Support symlink bridge for editor settings, adding or moving a setting across
  the VS Code-family templates, checking whether a setting name is real before
  adding it, editing .luarc.json, making VS Code config portable across
  machines, or debugging a rendered settings.json that has a stray blank line
  or a key missing its 2-space indent right at a partial boundary. Also covers
  which partial a new setting belongs in, a duplicate key that silently wins,
  the R extension's renamed settings, per-terminal font names, and a setting
  that seems to have no effect.
---

# koopa VS Code Configuration

## VS Code Terminal Font and Nerd Font Glyphs

### The App Support symlink bridge

On macOS, chezmoi manages VS Code settings at the XDG path
`~/.config/Code/User/settings.json`. VS Code reads from
`~/Library/Application Support/Code/User/settings.json`. koopa bridges these
with a chezmoi `symlink_` source file: the App Support path is a symlink to the
XDG file. The same pattern applies to Cursor, Positron, Antigravity, nushell,
and ruff. See `koopa-chezmoi-dotfiles` for the full layout.

VS Code writes settings back through the symlink in place (no atomic rename), so
the XDG file remains the single source of truth.

### Diagnosing missing terminal glyphs (tofu)

Nerd Font glyphs (e.g. starship's battery `󰂃`, U+F0083) render correctly in
Ghostty but show as tofu in the VS Code integrated terminal. This is always a
**terminal font** problem, never a starship config problem.

**Step 1: verify the font family name.** VS Code (Electron/Chromium) matches the
macOS CoreText registered family name exactly. Ghostty uses its own fuzzy font
discovery and accepts long descriptive names. They are different resolvers.

Find the real family name:

```sh
mdls -raw -name com_apple_ats_name_family \
  ~/Library/Fonts/JetBrainsMonoNLNerdFontMono-Regular.ttf
# → JetBrainsMonoNL NFM     ← this is what VS Code needs
```

Do NOT use the long descriptive name (e.g. `JetBrainsMonoNL Nerd Font Mono`) in
VS Code settings; it does not resolve via CoreText and silently falls back to
the base non-Nerd font.

**Verified CoreText family names for installed JetBrains variants:**

| File                                      | VS Code family string |
| ----------------------------------------- | --------------------- |
| `JetBrainsMonoNLNerdFontMono-Regular.ttf` | `JetBrainsMonoNL NFM` |
| `JetBrainsMonoNLNerdFont-Regular.ttf`     | `JetBrainsMonoNL NF`  |
| `JetBrainsMonoNerdFontMono-Regular.ttf`   | `JetBrainsMono NFM`   |
| `JetBrainsMonoNL-Regular.ttf`             | `JetBrains Mono NL`   |
| `JetBrainsMono[wght].ttf`                 | `JetBrains Mono`      |

**Step 2: confirm the setting reaches VS Code.** VS Code reads from
`~/Library/Application Support/Code/User/settings.json`, not the XDG path.
Verify the symlink is in place:

```sh
ls -l ~/Library/Application\ Support/Code/User/settings.json
# should show -> /Users/<name>/.config/Code/User/settings.json
```

If it's a plain file, the chezmoi symlink bridge hasn't run yet. Run
`koopa configure user dotfiles` from a normal terminal.

**Step 3: check what VS Code is actually reading:**

```sh
grep "fontFamily" ~/Library/Application\ Support/Code/User/settings.json
```

### Font configuration in chezmoi templates

The four VS Code-family editor templates live under
`opt/dotfiles/chezmoi/dot_config/{Code,Cursor,Positron,Antigravity}/User/settings.json.tmpl`.
The font keys below are NOT written out in each file: they live once in
`.chezmoitemplates/vscode-universal-common.tmpl` (see "Shared settings.json
architecture" below). Don't add a fourth copy; edit the partial.

Correct font settings (no ligatures, Nerd Font Mono for glyph coverage):

```json
"editor.fontFamily": "'JetBrainsMonoNL NFM', 'JetBrains Mono', monospace",
"editor.fontLigatures": false,
"terminal.integrated.fontFamily": "'JetBrainsMonoNL NFM', 'JetBrains Mono', monospace",
```

`NL` = No-Ligatures build. `NFM` = Nerd Font Mono (single-width glyphs, correct
for terminals). The fallback `'JetBrains Mono'` ensures the editor stays usable
if the Nerd Font is not installed.

**Other terminals (2026-10).** Match the font name to each app's resolver. The
CoreText names of the installed `JetBrainsMonoNLNerdFontMono-Regular.ttf` are
family `JetBrainsMonoNL NFM`, full `JetBrainsMonoNL NFM Regular`, PostScript
`JetBrainsMonoNLNFM-Regular`. The long name `JetBrainsMonoNL Nerd Font Mono` is
none of them.

| App                                    | String that is safe                       | Why                                                                         |
| -------------------------------------- | ----------------------------------------- | --------------------------------------------------------------------------- |
| VS Code, Cursor, Antigravity, Positron | `JetBrainsMonoNL NFM`                     | Chromium resolver, exact CoreText family                                    |
| Hyper                                  | `"JetBrainsMonoNL NFM"` first in the list | also Electron, same resolver as VS Code                                     |
| kitty, Alacritty, WezTerm              | `JetBrainsMonoNL NFM`                     | CoreText-backed; the family name is the one string that is certain to match |
| Ghostty                                | the long name also works                  | own fuzzy font discovery; it already did before this check                  |

A session once set the long name in kitty, Alacritty, WezTerm and Hyper after
checking only that the font files existed, then corrected it from this skill's
own rule. Run the `mdls` check above before you change a font string in any app.

### Shared settings.json architecture

Code, Antigravity, and Cursor overlap by ~85%; Positron is structured
differently by design (its file started at 46 lines and has only grown since;
verify with `git log --follow -- .../Positron/User/settings.json.tmpl` before
assuming a gap is drift). Four `.chezmoitemplates/` partials hold the overlap
instead of four flat files, plus one `vscode-app-*.tmpl` partial per app that
holds that app's own deltas:

| Partial                                                                                                     | Covers                                                                                                                                                                                        | Called by                                                                                                                                                                                                                                        |
| ----------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `vscode-fork-common.tmpl`                                                                                   | about 120 settings identical across Code/Antigravity/Cursor (not Positron)                                                                                                                    | Code, Antigravity, Cursor: always LAST (its final line has no trailing comma)                                                                                                                                                                    |
| `vscode-universal-common.tmpl`                                                                              | about 35 settings shared by all four apps: fonts, telemetry and update switches, editor and files basics (rulers, word wrap, trailing whitespace, final newline), the macOS terminal profiles | Code, Antigravity, Cursor, Positron                                                                                                                                                                                                              |
| `dracula-pro-theme.tmpl`                                                                                    | Theme-name detection, parameterized by each app's own extension-glob path via `list`                                                                                                          | all four                                                                                                                                                                                                                                         |
| `dracula-pro-diff-colors.tmpl`                                                                              | Colorblind-safe `workbench.colorCustomizations` content (no outer key/braces of its own)                                                                                                      | all four, but spliced differently per app: inside `vscode-fork-common.tmpl`'s existing `colorCustomizations` object for Code/Antigravity/Cursor, inside a fresh one opened in Positron's own file (it has no other `colorCustomizations` source) |
| `vscode-app-code.tmpl`, `vscode-app-cursor.tmpl`, `vscode-app-positron.tmpl`, `vscode-app-antigravity.tmpl` | That app's own deltas, plus the `includeTemplate` calls into the four partials above                                                                                                          | that app's `dot_config/<App>/User/settings.json.tmpl` only                                                                                                                                                                                       |

`dracula-pro-diff-colors.tmpl` is called with a bare `.` (needs
`.chezmoi.homeDir` directly), unlike `dracula-pro-theme.tmpl`'s `list`
convention; see `koopa-chezmoi-dotfiles`, "Sharing One Template Body", for why a
partial needing more than one thing from the caller must use `dict` instead of
`list`, and why two partials can never both emit their own top-level
`"workbench.colorCustomizations": { ... }` in the same file. Full derivation of
the actual colors (why blue/orange, why cyan and not orange for
`gitDecoration.deletedResourceForeground`, the vendor's own alpha values) is in
`koopa-theming`, "Colorblind-Safe Diff and Git-Status Colors".

### Worked example: blank line + lost indent at every partial boundary (2026-08)

All four apps' rendered `settings.json` had the same two cosmetic defects at
every one of the four partial-call boundaries above: a stray blank line, and the
partial's first key landing at column 0 instead of 2-space indent (e.g.
`workbench.preferredDarkColorTheme` in Positron). JSON still parsed, so nothing
broke functionally, only formatting.

Root cause: each partial's header comment closed with `*/ -}}`, and every call
site used the bare `{{ template "x" . }}` action. `-}}` trims the following
newline _and_ the next line's leading spaces (killing the indent); a bare
`template` action can't be piped, so its own trailing newline plus the caller's
line break stacked into a blank line.

Fix: `*/}}` (no space, no dash) on each partial's header close, and
`{{ includeTemplate "x" ARG | trimAll "\n" }}` at every call site in place of
`{{ template "x" ARG }}`. Full whitespace mechanics: why `*/ }}` with a space is
a lexer error, why `trimAll` only fixes the call site and not the partial's own
first line, and two more variants of this same trim-marker family found in
non-JSON `.tmpl` files elsewhere in koopa, live in `koopa-chezmoi-dotfiles`
("`-}}` on a Partial's Own Header Comment...", "Inline `if`/`else` With No
Downstream `trimAll`...").

Verified with `chezmoi execute-template --file` (before/after),
`grep -n -e '^$' -e '^"'` for leftover artifacts, and a parsed-JSON diff to
confirm no key was dropped; see `koopa-chezmoi-dotfiles`, "Verify semantic
equivalence, not text equivalence," for the general technique.

Each app's own deltas live in its `vscode-app-*.tmpl` partial, not in the
deployed `dot_config/<App>/User/settings.json.tmpl` file: Code's
`chat.*`/`claudeCode.*`/`github.copilot.*`/`githubPullRequests.*`, Antigravity's
`antigravity.*` keys, Positron's independent structure.
`[json]`/`[python]`/`[r]`/ `[toml]`/`air.*` stay duplicated inline in the
Code/Antigravity/Cursor partials rather than going in a shared partial: `[toml]`
differs by one line between them, and keeping the language blocks together at
the top of each file reads better than the few duplicated lines would cost.

See `koopa-chezmoi-dotfiles` for the two general mechanisms this relies on
(`.chezmoi.sourceFile` for symlinked-source targets, `.chezmoitemplates` for
structurally-shared content) and for how to verify a setting name is real before
adding it to any of these files.

### Global key sort via `fromJson | toPrettyJson` (2026-08)

Each `includeTemplate` call emits a contiguous block of keys, so a file built
from several calls back to back is a series of sorted runs, not one sorted list.
A key family such as `editor.autoClosing*` ends up split across two blocks,
which reads as duplication even though every key is unique; this is what
triggered the investigation below.

Fix: each app's body moved into its own `vscode-app-*.tmpl` partial (see the
table above), and the deployed `dot_config/<App>/User/settings.json.tmpl` is now
exactly one line:

```text
{{ includeTemplate "vscode-app-positron.tmpl" . | fromJson | toPrettyJson | trimAll "\n" }}
```

chezmoi 2.72's `toPrettyJson` parses the partial's JSON output and re-emits it
2-space indented, with keys sorted byte-wise (`enableFileLinks` before
`enableMultiLinePasteWarning`, capital letters before lowercase at the same
position), and without HTML-escaping `&`/`<`/`>`. That makes every rendered file
globally sorted, not just sorted within each block.

What this changes about the partials themselves:

- Blank lines and lost indent at a partial-call boundary (the defect in the
  worked example above) stop mattering. `toPrettyJson` regenerates the layout
  from the parsed object, so the raw concatenation's whitespace is discarded.
- Trailing-comma discipline still matters at the source level, because
  `fromJson` rejects invalid JSON outright: a stray or missing comma is now a
  hard template error instead of a silently malformed file.
- The "call `vscode-fork-common.tmpl` LAST" convention still matters for the
  same reason: its final line has no trailing comma.
- A duplicate key becomes invisible in the rendered output: `fromJson` keeps the
  last occurrence silently. Guard this in review with a parsed-JSON
  duplicate-key check (an `object_pairs_hook` counting repeats), not by
  eyeballing the render.
- Positron's `vscode-app-positron.tmpl` keeps 2 source-order breaks that
  `toPrettyJson` will still sort correctly in the output:
  `workbench.colorCustomizations` opens an object that wraps the
  `dracula-pro-diff-colors.tmpl` call, and `window.autoDetectColorScheme` is the
  final literal line with no trailing comma. A single partial spanning
  `editor.*` through `workbench.startupEditor` cannot occupy one alphabetically
  correct slot in the source; don't try to "fix" this.
- JSON comments are no longer possible in any of these files. None exist today.

Verify with the technique in the next section (parsed-JSON equality against the
prior render), plus a regex scan of the _output_ for sort breaks: the source
partials are allowed to be out of order at block boundaries; the rendered file
is not.

**Two follow-up defects found only after the first apply, both real:**

1. **A source-order mistake in `vscode-fork-common.tmpl`, caught in review.**
   `terminal.integrated.enableFileLinks` was moved to the wrong side of
   `terminal.integrated.enableMultiLinePasteWarning` (`enableF` sorts before
   `enableM`; the edit put it after). `toPrettyJson` still produced correct
   _output_, since it re-sorts regardless of source order, but the source itself
   was momentarily wrong. Re-running the case-sensitive-break audit script over
   every `.chezmoitemplates/vscode-*.tmpl` file (not just the one file being
   edited) after any manual reordering is what catches this: eyeballing whether
   two adjacent lines are alphabetical is not reliable even when the person
   doing it wrote the sort-order explanation two paragraphs above.
2. **All four apps rendered `}\n\n`: a doubled trailing newline at EOF.**
   `toPrettyJson`'s own output already ends in `\n`; the one-line wrapper file
   on disk carries its own trailing `\n` too, so the two stack. Missed by the
   semantic-equivalence check (which parses JSON and ignores whitespace) and by
   `chezmoi status`/`diff` review (a `diff --git` hunk showing one deleted blank
   line at EOF is easy to skim past). Caught only when the user reviewed the
   actual rendered output. Fix: add `| trimAll "\n"` to the wrapper line
   (already reflected above), the same convention every other `includeTemplate`
   call site in this file already follows, extended to cover `toPrettyJson`'s
   own trailing newline rather than just a partial's. See
   `koopa-chezmoi-dotfiles`, "Canonicalizing an Assembled JSON Template," for
   this as the fourth general variant of the whitespace-trim bug family. Verify
   with `tail -c 3 <file> | od -c`, not `$(chezmoi execute-template ...)`:
   command substitution strips exactly the trailing newlines this bug is about,
   silently hiding it from the check meant to catch it.

### Avoiding a write race on settings.json

`settings.json` is a contested file: chezmoi writes it, VS Code writes it, and
koopa's background `com.acidgenomics.koopa` launch agent re-renders it on every
OS dark/light flip if the template contains `KOOPA_COLOR_MODE`.

**Rule:** do NOT put `KOOPA_COLOR_MODE`-conditional logic in
`settings.json.tmpl`. Instead use VS Code's native OS-appearance following:

```json
"window.autoDetectColorScheme": true,
"workbench.preferredDarkColorTheme": "Dracula Pro",
"workbench.preferredLightColorTheme": "Dracula Pro (Alucard)",
```

With these three keys, VS Code switches themes on OS appearance changes by
itself. The `KOOPA_COLOR_MODE` branch is redundant and causes the race.

If `workbench.colorTheme` is set conditionally in any editor template, remove
it. Verify with:

```sh
grep -l "KOOPA_COLOR_MODE" \
  opt/dotfiles/chezmoi/dot_config/*/User/settings.json.tmpl
# expect: no output
```

### `python.defaultInterpreterPath` and picking a Python in Positron (2026-10)

**The Positron template sets `python.defaultInterpreterPath` only when
`~/.venv/bin/python3` exists.** On a machine without that venv, which includes
this Mac, it renders nothing. It was removed on 2026-10-18 and restored the same
day at the user's request, together with the matching `~/.venv` entry in
`jupyter.kernels.trusted` (`vscode-fork-common.tmpl`) and the remote-host key in
`dot_vscode-server/data/Machine/settings.json.tmpl`. Keep all three or none.

What the setting can and cannot do, from Positron's own description: it is used
only "when extension loads up for the first time, no longer used once an
interpreter is selected for the workspace". It cannot correct an interpreter
Positron already remembered. A stale Python 3.12.11 session on a machine with no
`~/.venv` was a remembered choice in
`~/Library/Application Support/Positron/User/globalStorage/state.vscdb`, not a
setting, and no template change would have fixed it.

The everyday pattern here is still one `.venv` per repository. Open the
repository folder (or `positron <repo>.code-workspace`) and Positron uses that
folder's `.venv`, remembered per workspace. The home-level default is an
optional first-run hint for hosts that have a `~/.venv`.

Fix a wrong remembered session in the app: Console, **Start Session**, pick the
interpreter you want (the koopa `bin/python`, "Global", for scratch work).

A stat-gated key with a transient target also causes `chezmoi status` drift; see
`koopa-chezmoi-dotfiles`, "A `stat`-Gated Fallback Branch Causes Perpetual Drift
If the Stat Target Is Transient".

**The interpreter picker lists koopa's app internals as "Conda".** Positron
treats any folder that looks like a conda environment as one, so koopa apps with
their own `libexec` environment (`google-cloud-sdk`, `vim`, `emacs`, the conda
base) appear under their `app/` paths. The manifest default is:

```text
python.environmentProviders.enabled = { "Venv": true, "Conda": true, "uv": true }
```

A change needs a restart. Setting `"Conda": false` hides all of them,
including the conda base. Do **not** exclude the whole
`~/.local/share/koopa/app` folder with `python.interpreters.exclude`: the Global
Python 3.14 you want lives under it. Those settings take absolute paths or
folders and support `${workspaceFolder}`.

Settings Positron documents for choosing environments: `python.venvFolders`
(folders in your home directory to search for venvs), `python.venvPath` (a
folder that holds a list of venvs), `python.interpreters.include` / `exclude` /
`override`, and `python.createEnvironment.trigger`.

### In-editor audit: one real bug and one false alarm (2026-08)

After the sort fix above shipped, reading the rendered `settings.json` directly
in the editor (not `cat`/`Read`) surfaced VS Code's own inline JSON-schema
diagnostics: a different, more authoritative signal than any grep, per
`koopa-chezmoi-dotfiles`, "Verifying a Setting Name Is Real Before Trusting It."
Two flags came out of it:

- `"python.analysis.diagnosticsSource": "Pyright"`: genuinely invalid. Pylance's
  own hover gave the current valid set directly:
  `Pylance`/`Pylance + Pyright`/`Pylance + Pyrefly`. Fixed in
  `vscode-fork-common.tmpl` to `"Pylance"`. A bundle grep for `Pyright` would
  have been misleading here: the string is all over `workbench.desktop.main.js`
  as the underlying engine name, which looks like confirmation for a value the
  schema no longer accepts on its own.
- `diffEditor.removedLineBackground` flagged "Property ... is not allowed": a
  false alarm. The color is registered in
  `src/vs/platform/theme/common/colors/editorColors.ts` upstream, and present in
  both installed apps' own bundles here (Code 1.133.0, Positron 1.118.0). Not a
  real incompatibility; most likely a JSON-schema cache in the editor session
  that hadn't refreshed after chezmoi wrote the file externally.

Two other flags in the same pass turned out to be expected, not bugs:
`path-autocomplete.pathMappings` → "Unknown Configuration Setting" (that
extension isn't installed in the app being viewed, the same "not installed here
≠ fake key" case already documented for `github.copilot.*`), and a
`python.analysis.typeCheckingMode` note about `pyrightconfig.json`/
`pyproject.toml` taking precedence (expected, per-workspace, not a global
settings problem).

Net lesson: an enum's "Valid values: ..." is ground truth, worth fixing on
sight. A bare "not allowed" or "unknown setting" needs a second source before
you touch anything: it can be a stale cache or a not-installed extension just as
easily as a real dead key.

### Where a new setting goes, and the duplicate-key trap (2026-10)

The assembled JSON passes through `fromJson | toPrettyJson`. A key that appears
twice in the text is **last-wins and silent**: no error, no merge. The app file
includes `vscode-universal-common.tmpl` then `vscode-fork-common.tmpl`, so
fork-common is the last word. Three rules follow.

1. **Shared by all four apps:** `vscode-universal-common.tmpl`. Example:
   telemetry off, which Positron had been missing because the keys lived in
   fork-common.
2. **Shared by Code, Cursor and Antigravity, not Positron:**
   `vscode-fork-common.tmpl`. Never set the same key again in an app file; the
   fork-common copy wins and your app-file value is dead.
3. **Different per app, or tied to one extension:** the app file only, and
   remove the key from fork-common. Example: `editor.inlineSuggest.enabled` was
   `false` in fork-common, so a Code-only `true` could not take effect until the
   shared key was removed and each app set its own (Code `true`; Cursor and
   Antigravity `false`, since they ship their own completion). Another:
   `path-autocomplete.pathMappings` sits in Code's file because only Code has
   that extension installed.

**A key owned by an extension goes only where that extension exists.** A key
that the app itself defines (`telemetry.*`, `files.*`, `editor.*`) is safe to
share. A key an extension defines is not: `redhat.telemetry.enabled` comes from
the Red Hat YAML extension, which Code has and Positron does not. Moving it into
`vscode-universal-common.tmpl` made Positron show "Unknown Configuration
Setting" for it, and a Positron audit against its manifests caught it (2026-10).
It lives in `vscode-fork-common.tmpl` again. Before you move any
extension-prefixed key into the universal partial, run the manifest audit for
**every** app that includes it. Cursor was not audited because it is not
installed on the work machines; its template stays for personal machines.

A per-language block (`"[python]"`, `"[toml]"`) is one key, so it is replaced
whole, not merged. Keep each language block in the app files, never split across
a partial and an app file.

Count the key in the raw assembled text before it is parsed, because the parsed
file hides duplicates:

```sh
chezmoi execute-template --source chezmoi \
    '{{ includeTemplate "vscode-app-code.tmpl" . }}' \
    | grep -c '^  "editor.inlineSuggest.enabled"'   # expect 1
```

Do not move `security.workspace.trust.*` into the universal partial to "share"
it: that would change Positron's security posture without a decision.

### R extension 3.0.1: renamed and removed settings (2026-10)

Found by reading `reditorsupport.r-3.0.1/package.json`
(`contributes.configuration`), not from memory. The editor flagged some of
these; `r.rpath.*` it did not.

| Old key                                                                                        | Use instead                                                           |
| ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| `r.plot.useHttpgd: true`                                                                       | `r.plot.backend: "httpgd"` (enum `auto`, `standard`, `httpgd`, `jgd`) |
| `r.rterm.linux`, `r.rterm.mac`                                                                 | `r.consolePath` (one key, any platform)                               |
| `r.rterm.option`                                                                               | `r.consoleArgs`                                                       |
| `r.rtermSendDelay`                                                                             | `r.consoleSendDelay`                                                  |
| `r.rpath.linux`, `r.rpath.mac`                                                                 | `r.executablePath` (vanilla R, never radian)                          |
| `r.session.data.rowLimit`, `r.session.levelOfObjectDetail`, `r.workspaceViewer.showObjectSize` | none; absent from the manifest, delete them                           |

Positron has its own R support and does not use these keys. To audit a whole
rendered file against every installed manifest, including the bundled ones, use
the recipe in `koopa-chezmoi-dotfiles`, "Audit a whole rendered settings file".

### Terminal auto-approve regexes: test with the JavaScript engine (2026-10)

`chat.tools.terminal.autoApprove` keys written as `"/pattern/flags"` are
JavaScript regular expressions, evaluated by the editor's own engine. The shared
rules live in `.chezmoitemplates/vscode-terminal-auto-approve.tmpl`, included by
the Code and Antigravity templates. A deny (`false`) wins over an allow
(`true`); an unmatched command prompts.

Python's `re` is not a stand-in. Lookbehind, named groups, `\b` on non-ASCII
text, and flag handling differ, so a pattern can pass a Python test and behave
differently in the editor. Test with `node`, which uses the same engine family.
Render the template to a `mktemp` directory first, and drive the test from a
table of command to expected decision, including near-miss commands:

```sh
tmp="$(mktemp -d)"
chezmoi execute-template --source chezmoi \
    < chezmoi/dot_config/Code/User/settings.json.tmpl > "${tmp}/Code.json"
node -e '
const rules = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8"))
    ["chat.tools.terminal.autoApprove"];
const parsed = Object.entries(rules).map(([k, v]) => {
    const m = k.match(/^\/(.*)\/([a-z]*)$/s);
    return {v, re: new RegExp(m[1], m[2])};
});
const decide = c => {
    let allow = false;
    for (const r of parsed) {
        if (r.re.test(c)) {
            if (r.v === false) return "deny";
            allow = true;
        }
    }
    return allow ? "allow" : "prompt";
};
console.log(decide("git push origin main"));
' "${tmp}/Code.json"
rm "${tmp}/Code.json"
rmdir "$tmp"
```

Pitfalls found the first time:

- An allow rule for a read command (`git branch`) also allows its destructive
  flags (`git branch -D`). Add an explicit deny for the flag form, then add that
  case to the test table.
- This test mimics the matching rules; it does not run the editor. A final check
  in the app is still needed for rules that guard anything destructive.
- The koopa guard hook blocks any shell command whose text names a credentials
  file, even inside a test string. Test those deny rules by reading the regex,
  not by putting such a string in the command.

### `koopa.code-workspace`: pytest for `opt/dotfiles` (2026-12)

`opt/dotfiles/tests/*.py` runs under koopa's existing `opt/pytest/libexec` app
environment. Keep all editor/test wiring for this inside `koopa.code-workspace`,
never in `opt/dotfiles/chezmoi/.chezmoitemplates/vscode-app-code.tmpl` (user
dotfiles), and do not create a second `.venv` in `opt/dotfiles` or move
dotfiles tests into `koopa`.

Key constraints verified against `ms-python.vscode-python-envs` and `pytest`:

- **Do not tell users to pick `opt/pytest/libexec/bin/python` via
  `Python: Select Interpreter` before it is in a search path.** VS Code's Python
  Environments extension does not auto-discover isolated app venvs under `opt/`.
- **Use `python-envs.workspaceSearchPaths`, not `globalSearchPaths`, in
  `.code-workspace`.** `python-envs.globalSearchPaths` is `machine`-scoped and
  ignored in a workspace file; `workspaceSearchPaths` is `resource`-scoped.
  Setting it replaces the default `[".venv", "*/.venv"]`, so keep those entries
  alongside `"opt/pytest/libexec"`.
- **Use `python.analysis.extraPaths` for Pylance.** Pylance uses one interpreter
  across a multi-root workspace, so add
  `"${workspaceFolder:koopa}/opt/pytest/libexec/lib/python3.15/site-packages"`
  in `koopa.code-workspace` to clear `reportMissingImports` in
  `opt/dotfiles/tests/*.py` without switching `koopa`'s interpreter.
- **Omit `"python.testing.pytestArgs": ["."]` at the workspace level.** Passing
  `"."` overrides `pyproject.toml`'s `testpaths = ["lang/python/tests"]` in the
  `koopa` root and makes `pytest` walk `output/src_cache/...` (27 collection
  errors). Leaving `pytestArgs` unset lets `koopa` collect `lang/python/tests`
  and `opt/dotfiles` collect `tests/`, while `"python-envs.pythonProjects"`
  (`"path": "opt/dotfiles"`) and
  `"python.testing.pytestPath": "${workspaceFolder:koopa}/bin/pytest"` wire
  Test Explorer.

## koopa VS Code Plugin Configuration

### `.luarc.json`: LuaLS config for Quarto

#### What it is

`.luarc.json` at the koopa repo root is a lua-language-server (LuaLS) config
file read by the VS Code Lua extension (`sumneko.lua`). It points LuaLS at
Quarto's Lua type definitions, enabling completion and diagnostics when editing
Quarto Lua filters.

koopa tracks **no first-party Lua source** (`git ls-files '*.lua'` → empty).
This file is only useful if you write Quarto Lua filters.

#### The Quarto Generator problem

By default Quarto auto-generates `.luarc.json` and self-adds it to `.gitignore`.
The `Generator` key at the top of the file is the signal: when present, Quarto
**owns** the file and will re-clobber it with absolute, version-pinned paths
(`/Users/<name>/.local/share/koopa/app/quarto/<version>/...`) on every Quarto
upgrade or re-init.

**To take manual control:** remove the `Generator` key entirely. The block
itself says: _"Remove the 'Generator' key to manage this file's contents
manually."_ Without `Generator`, Quarto leaves the file alone.

#### Portable path pattern

LuaLS resolves relative paths in `Lua.workspace.library` and
`Lua.runtime.plugin` against the **workspace root** (verified in
`script/workspace/workspace.lua` `getAbsolutePath(scp.uri, path)`). Since
`.luarc.json` sits at the koopa repo root, repo-relative paths work and contain
no username or version pin.

koopa exposes a **version-stable symlink** `opt/quarto → app/quarto/<version>`
that is repointed on every Quarto upgrade. Use this instead of the versioned
`app/quarto/<x.y.z>/...` path.

#### Canonical committed form

```json
{
  "Lua.runtime.version": "Lua 5.3",
  "Lua.workspace.checkThirdParty": false,
  "Lua.workspace.library": [
    "opt/quarto/share/lua-types"
  ],
  "Lua.runtime.plugin": "opt/quarto/share/lua-plugin/plugin.lua",
  "Lua.completion.showWord": "Disable",
  "Lua.completion.keywordSnippet": "Both",
  "Lua.diagnostics.disable": [
    "lowercase-global",
    "trailing-space"
  ]
}
```

No `Generator` key → Quarto won't regenerate. No absolute path → portable across
any machine and any koopa install. No `app/quarto/<version>` pin → survives
Quarto upgrades automatically.

#### .gitignore

The auto-generated file adds `/.luarc.json` to `.gitignore`. When taking manual
control, remove that line so git can track it.

#### LuaLS placeholder support (`.luarc.json` context)

LuaLS implements its own path expansion in `script/files.lua`
(`resolvePathPlaceholders` + `util.expandPath`). These work directly in
`.luarc.json` (not via VS Code's substitution engine):

| Placeholder          | Resolves to                                         |
| -------------------- | --------------------------------------------------- |
| `${workspaceFolder}` | workspace root (equivalent to a bare relative path) |
| `${env:VAR}`         | `os.getenv("VAR")`                                  |
| `${3rd}`             | LuaLS built-in 3rd-party meta directory             |
| `~`                  | user home (via `util.expandPath`)                   |

Plain `$VAR` (no `env:` prefix) is **not** expanded. VS Code-only substitutions
like `${userHome}` or `${fileDirname}` are **not** supported in `.luarc.json`.
Prefer bare relative paths over placeholders when the target is inside the repo.

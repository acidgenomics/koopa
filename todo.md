# koopa todo

- [ ] Add Genie Code CLI's subprocess environment marker to `agent_mode.py`.
      Trigger met: an isolated Genie child shell emitted `CODEX_THREAD_ID` on
      2026-11-30. The marker is not implemented; add the stable thread marker
      and test it.
- [ ] In dotfiles, set `check_for_update_on_startup = false` in
      `~/.genie/config.toml`, then reconsider `genie-code-cli`'s `default`
      status.
- [ ] Rework docstring comments to use single space instead of double space
      consistently after periods.
- [ ] Ensure antigravity CLI and lig updates are consistent between bash,
      elvish, nushell, powershell, sh, and zsh.
- [ ] Still seeing bash shells named "lig" in VS Code, annoying.
- [ ] dotfiles now always save `claude-ollama` executable, which doesn't make
      sense on machines that don't have ollama installed.
- [ ] `claude-ollama` needs to have all plugins disabled, otherwise it hits
      the `/context` maximum too quickly and doesn't work.
- [ ] koopa update can overly aggressively reset local dev changes:
      Pull failed (remote may have been force-pushed). Resetting to remote.
      Applied autostash.
- [ ] docs markdown files aren't autoformatted with markdownlint-cli2
- [ ] We still have legacy markdownlint v1 references in our app install.
- [ ] cellranger 11 update
- [ ] Seeing 2 messages about VS Code extension:
        Reinstalling koopa-color-mode-sync extension 0.1.0 (content changed).
        Reinstalling koopa-color-mode-sync extension 0.1.0 (content changed).

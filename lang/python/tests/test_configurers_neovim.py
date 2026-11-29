"""Tests for koopa.configurers.neovim."""

import shutil
import subprocess
from pathlib import Path

import pytest
from koopa.configurers import get_python_configurer, has_python_configurer
from koopa.configurers.neovim import main


def test_has_python_configurer_registered() -> None:
    """'neovim' is registered as a common/user configurer."""
    assert has_python_configurer("neovim", "common", "user")


def test_get_python_configurer_resolves_to_main() -> None:
    """Registry resolves 'neovim' to this module's main()."""
    assert get_python_configurer("neovim", "common", "user") is main


def test_has_python_configurer_falls_back_to_common_for_macos_user() -> None:
    """Concrete macos platform falls back to the common registry entry."""
    assert has_python_configurer("neovim", "macos", "user")


def test_main_raises_as_root(monkeypatch: pytest.MonkeyPatch) -> None:
    """main() refuses to run as root, before touching nvim or the lockfile."""
    monkeypatch.setattr("os.geteuid", lambda: 0)

    with pytest.raises(RuntimeError, match="root"):
        main(name="neovim", platform="common", mode="user")


@pytest.fixture
def isolated_neovim(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Create an isolated Neovim config and fake lazy.nvim implementation."""
    nvim = shutil.which("nvim")
    if not nvim:
        pytest.skip("Neovim is not available")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv("NVIM_APPNAME", raising=False)
    monkeypatch.delenv("TEST_LAZY_FAIL", raising=False)
    monkeypatch.delenv("TEST_ORIGIN_MISMATCH", raising=False)
    monkeypatch.delenv("TEST_DIRTY", raising=False)
    monkeypatch.delenv("TEST_IGNORED", raising=False)
    monkeypatch.delenv("TEST_PINNED", raising=False)
    monkeypatch.setattr("koopa.configurers.neovim.locate", lambda _name: nvim)
    monkeypatch.setattr("koopa.configurers.neovim.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.opt_prefix", lambda: str(tmp_path / "opt"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    git = bin_dir / "git"
    git.write_text(
        '#!/bin/sh\n[ "$TEST_DIRTY" = 1 ] && printf " M changed\\n"\n'
        'for arg in "$@"; do\n'
        '  [ "$TEST_IGNORED" = 1 ] && [ "$arg" = --ignored ] && printf "!! ignored\\n"\n'
        "done\nexit 0\n"
    )
    git.chmod(0o755)
    config = tmp_path / "config" / "nvim"
    config.mkdir(parents=True)
    lazy = tmp_path / "data" / "nvim" / "lazy" / "lazy.nvim"
    (lazy / "lua" / "lazy").mkdir(parents=True)
    (config / "init.lua").write_text(
        "vim.opt.rtp:prepend(vim.fn.stdpath('data') .. '/lazy/lazy.nvim')\n"
        "require('lazy').setup({})\n"
    )
    (lazy / "lua" / "lazy" / "init.lua").write_text("""
local config = {
  options = { lockfile = vim.fn.stdpath("config") .. "/lazy-lock.json" },
  plugins = { demo = { name = "demo", url = "local-test", dir = "demo",
    _ = { installed = vim.env.TEST_ORIGIN_MISMATCH == "1" or vim.env.TEST_DIRTY == "1" } } },
}
local lock = {
  load = function() end,
  get = function(item)
    local file = assert(io.open(config.options.lockfile))
    local data = vim.json.decode(file:read("*a"))
    file:close()
    return data[item.name]
  end,
  update = function()
    local file = assert(io.open(config.options.lockfile, "w"))
    file:write("unexpected rewrite")
    file:close()
  end,
}
local function event(name)
  local file = assert(io.open(vim.fn.stdpath("config") .. "/events", "a"))
    file:write(name .. "\\n")
    file:close()
end
package.preload["lazy.core.config"] = function return config end
package.preload["lazy.manage.lock"] = function() return lock end
package.preload["lazy.core.plugin"] = function()
  return { has_errors = function() return vim.env.TEST_LAZY_FAIL == "1" end }
end
package.preload["lazy.manage.git"] = function()
  return {
    info = function()
      if vim.env.TEST_PINNED == "1" then return { commit = string.rep("a", 40) } end
      return { commit = config.plugins.demo._.commit or string.rep("b", 40) }
    end,
    get_branch = function() return "main" end,
    get_commit = function() return "abc" end,
  }
end
package.preload["lazy.manage"] = function()
  return {
    install = function(opts)
      assert(opts.lockfile and opts.wait)
      event("install")
      lock.update()
    end
    restore = function(opts)
      assert(opts.wait)
      event("restore")
      config.plugins.demo._.commit = lock.get(config.plugins.demo).commit
      lock.update()
    end,
  }
end
return {
  setup = function(_, opts)
    assert(opts.install.missing == false, "startup installation was not disabled")
  end,
}
""")
    return config


def test_main_notes_lock_drift(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A changed lazy-lock.json prints the exact 'chezmoi re-add' command."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.locate", lambda _name: "/usr/bin/nvim")
    monkeypatch.setattr("koopa.configurers.neovim.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.opt_prefix", lambda: str(tmp_path / "opt"))

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(args, returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    nvim_config = tmp_path / ".config" / "nvim"
    nvim_config.mkdir(parents=True)
    (nvim_config / "lazy-lock.json").write_text('{"a": 1}\n')

    source_dir = tmp_path / "opt" / "dotfiles" / "chezmoi" / "dot_config" / "nvim"
    source_dir.mkdir(parents=True)
    (source_dir / "lazy-lock.json").write_text('{"a": 0}\n')

    main(name="neovim", platform="common", mode="user")

    captured = capsys.readouterr()
    combined = captured.err + captured.out
    assert "chezmoi re-add" in combined
    assert str(nvim_config / "lazy-lock.json") in combined


def test_main_silent_when_lock_unchanged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An identical lazy-lock.json prints no drift note."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.locate", lambda _name: "/usr/bin/nvim")
    monkeypatch.setattr("koopa.configurers.neovim.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.opt_prefix", lambda: str(tmp_path / "opt"))

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(args, returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    nvim_config = tmp_path / ".config" / "nvim"
    nvim_config.mkdir(parents=True)
    (nvim_config / "lazy-lock.json").write_text('{"a": 1}\n')

    source_dir = tmp_path / "opt" / "dotfiles" / "chezmoi" / "dot_config" / "nvim"
    source_dir.mkdir(parents=True)
    (source_dir / "lazy-lock.json").write_text('{"a": 1}\n')

    main(name="neovim", platform="common", mode="user")

    captured = capsys.readouterr()
    combined = captured.err + captured.out
    assert "chezmoi re-add" not in combined


def test_main_silent_when_no_source_lock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No source lockfile at all (not yet versioned) means no drift note."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.locate", lambda _name: "/usr/bin/nvim")
    monkeypatch.setattr("koopa.configurers.neovim.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.opt_prefix", lambda: str(tmp_path / "opt"))

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(args, returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    nvim_config = tmp_path / ".config" / "nvim"
    nvim_config.mkdir(parents=True)
    (nvim_config / "lazy-lock.json").write_text('{"a": 1}\n')

    main(name="neovim", platform="common", mode="user")

    captured = capsys.readouterr()
    combined = captured.err + captured.out
    assert "chezmoi re-add" not in combined

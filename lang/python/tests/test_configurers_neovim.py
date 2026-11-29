"""Tests for koopa.configurers.neovim."""

import json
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
package.preload["lazy.core.config"] = function() return config end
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
    get_origin = function()
      return vim.env.TEST_ORIGIN_MISMATCH == "1" and "different-origin" or "local-test"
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
    end,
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


def test_restores_pins_without_rewriting_lock(isolated_neovim: Path) -> None:
    """The restore installs and checks out pins without rewriting the lock."""
    lock = isolated_neovim / "lazy-lock.json"
    original = json.dumps({"demo": {"branch": "main", "commit": "a" * 40}}) + "\n"
    lock.write_text(original)

    main(name="neovim", platform="common", mode="user")

    assert lock.read_text() == original
    assert (isolated_neovim / "events").read_text() == "install\nrestore\n"


def test_reports_source_drift_without_rewriting(
    isolated_neovim: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An intentional local lockfile update is retained and reported."""
    lock = isolated_neovim / "lazy-lock.json"
    original = json.dumps({"demo": {"branch": "main", "commit": "a" * 40}})
    lock.write_text(original)
    source = tmp_path / "opt" / "dotfiles" / "chezmoi" / "dot_config" / "nvim"
    source.mkdir(parents=True)
    (source / "lazy-lock.json").write_text("{}")

    main(name="neovim", platform="common", mode="user")

    assert lock.read_text() == original
    captured = capsys.readouterr()
    assert "writable dotfiles checkout" in captured.out + captured.err


def test_unpinned_plugin_fails_before_install(isolated_neovim: Path) -> None:
    """A missing pin stops before installing or restoring plugins."""
    lock = isolated_neovim / "lazy-lock.json"
    lock.write_text("{}")

    with pytest.raises(subprocess.CalledProcessError):
        main(name="neovim", platform="common", mode="user")

    assert lock.read_text() == "{}"
    assert not (isolated_neovim / "events").exists()


def test_invalid_pin_fails_before_install(isolated_neovim: Path) -> None:
    """A truncated commit is not accepted as a reproducible pin."""
    lock = isolated_neovim / "lazy-lock.json"
    lock.write_text('{"demo": {"branch": "main", "commit": "abc123"}}')

    with pytest.raises(subprocess.CalledProcessError):
        main(name="neovim", platform="common", mode="user")

    assert not (isolated_neovim / "events").exists()


def test_install_failure_stops_restore(
    isolated_neovim: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failed plugin installation prevents the restore step."""
    (isolated_neovim / "lazy-lock.json").write_text(
        json.dumps({"demo": {"branch": "main", "commit": "a" * 40}})
    )
    monkeypatch.setenv("TEST_LAZY_FAIL", "1")

    with pytest.raises(subprocess.CalledProcessError):
        main(name="neovim", platform="common", mode="user")

    assert (isolated_neovim / "events").read_text() == "install\n"


def test_origin_mismatch_fails_before_restore(
    isolated_neovim: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A changed origin must not let lazy.nvim delete and reclone a checkout."""
    (isolated_neovim / "lazy-lock.json").write_text(
        json.dumps({"demo": {"branch": "main", "commit": "a" * 40}})
    )
    monkeypatch.setenv("TEST_ORIGIN_MISMATCH", "1")

    with pytest.raises(subprocess.CalledProcessError):
        main(name="neovim", platform="common", mode="user")

    assert not (isolated_neovim / "events").exists()


def test_dirty_plugin_fails_before_restore(
    isolated_neovim: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Local plugin edits are not discarded by a pinned checkout."""
    (isolated_neovim / "lazy-lock.json").write_text(
        json.dumps({"demo": {"branch": "main", "commit": "a" * 40}})
    )
    monkeypatch.setenv("TEST_DIRTY", "1")

    with pytest.raises(subprocess.CalledProcessError):
        main(name="neovim", platform="common", mode="user")

    assert not (isolated_neovim / "events").exists()


def test_ignored_files_prevent_checkout(
    isolated_neovim: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Do not check out another commit over potentially conflicting ignored files."""
    (isolated_neovim / "lazy-lock.json").write_text(
        json.dumps({"demo": {"branch": "main", "commit": "a" * 40}})
    )
    monkeypatch.setenv("TEST_IGNORED", "1")

    with pytest.raises(subprocess.CalledProcessError):
        main(name="neovim", platform="common", mode="user")

    assert (isolated_neovim / "events").read_text() == "install\n"


def test_pinned_plugin_does_not_check_out_again(
    isolated_neovim: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An already-pinned checkout can keep ignored generated files."""
    (isolated_neovim / "lazy-lock.json").write_text(
        json.dumps({"demo": {"branch": "main", "commit": "a" * 40}})
    )
    monkeypatch.setenv("TEST_IGNORED", "1")
    monkeypatch.setenv("TEST_PINNED", "1")

    main(name="neovim", platform="common", mode="user")

    assert (isolated_neovim / "events").read_text() == "install\n"


def test_missing_lock_fails_before_neovim(
    isolated_neovim: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing lockfile is rejected without starting Neovim."""
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail("started nvim"))
    with pytest.raises(FileNotFoundError, match="lockfile"):
        main(name="neovim", platform="common", mode="user")


def test_real_lazy_refuses_unpinned_plugin(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """Actual lazy.nvim must not auto-install an unpinned plugin at startup."""
    nvim = shutil.which("nvim")
    lazy_source = Path.home() / ".local" / "share" / "nvim" / "lazy" / "lazy.nvim"
    if not nvim or not (lazy_source / "lua" / "lazy" / "init.lua").is_file():
        pytest.skip("Neovim and an installed lazy.nvim are needed")
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("CONFIG", "DATA", "CACHE", "STATE"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name.lower()))
    monkeypatch.delenv("NVIM_APPNAME", raising=False)
    monkeypatch.setattr("koopa.configurers.neovim.locate", lambda _name: nvim)
    monkeypatch.setattr("koopa.configurers.neovim.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.opt_prefix", lambda: str(tmp_path / "opt"))
    config = tmp_path / "config" / "nvim"
    config.mkdir(parents=True)
    lazy = tmp_path / "data" / "nvim" / "lazy" / "lazy.nvim"
    shutil.copytree(lazy_source, lazy, ignore=shutil.ignore_patterns(".git"))
    (config / "init.lua").write_text(
        "vim.opt.rtp:prepend(vim.fn.stdpath('data') .. '/lazy/lazy.nvim')\n"
        "require('lazy').setup({{'example/missing'}}, "
        "{rocks = {enabled = false}, checker = {enabled = false}})\n"
    )
    lock = config / "lazy-lock.json"
    original = json.dumps({"lazy.nvim": {"branch": "main", "commit": "a" * 40}})
    lock.write_text(original)

    with pytest.raises(subprocess.CalledProcessError):
        main(name="neovim", platform="common", mode="user")

    assert "Plugins missing valid lockfile pins: missing" in capfd.readouterr().err
    assert lock.read_text() == original
    assert not (lazy.parent / "missing").exists()


def test_real_lazy_restores_offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Restore a real lazy.nvim checkout in an isolated offline environment."""
    nvim = shutil.which("nvim")
    git = shutil.which("git")
    lazy_source = Path.home() / ".local" / "share" / "nvim" / "lazy" / "lazy.nvim"
    if not nvim or not git or not (lazy_source / ".git").is_dir():
        pytest.skip("Neovim, Git and an installed lazy.nvim checkout are needed")
    commits = subprocess.run(
        [git, "-C", str(lazy_source), "rev-list", "--max-count=2", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    if len(commits) < 2:
        pytest.skip("The local lazy.nvim checkout needs two commits")
    sha, old_sha = commits
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("CONFIG", "DATA", "CACHE", "STATE"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(tmp_path / name.lower()))
    monkeypatch.delenv("NVIM_APPNAME", raising=False)
    monkeypatch.setattr("koopa.configurers.neovim.locate", lambda _name: nvim)
    monkeypatch.setattr("koopa.configurers.neovim.koopa_prefix", lambda: str(tmp_path))
    monkeypatch.setattr("koopa.configurers.neovim.opt_prefix", lambda: str(tmp_path / "opt"))
    config = tmp_path / "config" / "nvim"
    config.mkdir(parents=True)
    lazy = tmp_path / "data" / "nvim" / "lazy" / "lazy.nvim"
    shutil.copytree(lazy_source, lazy)
    origin = tmp_path / "plugin-origin"
    shutil.copytree(lazy_source, origin)
    subprocess.run(
        [git, "-C", str(origin), "update-ref", "refs/heads/main", sha],
        check=True,
    )
    subprocess.run(
        [git, "clone", "--quiet", "--branch", "main", str(origin), str(lazy.parent / "demo")],
        check=True,
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_git = bin_dir / "git"
    fake_git.write_text(
        f'#!/bin/sh\nfor arg in "$@"; do [ "$arg" = fetch ] && exit 0; done\nexec "{git}" "$@"\n'
    )
    fake_git.chmod(0o755)
    (config / "init.lua").write_text(
        "vim.opt.rtp:prepend(vim.fn.stdpath('data') .. '/lazy/lazy.nvim')\n"
        f"require('lazy').setup({{{{url = {json.dumps(str(origin))}, "
        "name = 'demo', branch = 'main', lazy = true}}, {pkg = {enabled = false}, "
        "rocks = {enabled = false}, checker = {enabled = false}})\n"
    )
    lock = config / "lazy-lock.json"
    original = json.dumps(
        {
            "lazy.nvim": {"branch": "main", "commit": sha},
            "demo": {"branch": "main", "commit": old_sha},
        }
    )
    lock.write_text(original)

    main(name="neovim", platform="common", mode="user")

    assert lock.read_text() == original
    result = subprocess.run(
        [git, "-C", str(lazy), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == sha
    result = subprocess.run(
        [git, "-C", str(lazy.parent / "demo"), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == old_sha

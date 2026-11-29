"""Lig patched source installer tests."""

import io
import subprocess
import tarfile
from pathlib import Path
from unittest.mock import Mock

import pytest
from koopa.installers import lig


def _source_archive(path: Path) -> None:
    with tarfile.open(path, "w:gz") as tf:
        info = tarfile.TarInfo("lig-1.4.4/Cargo.toml")
        data = b"[package]\nname = 'lig'\n"
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))


def test_install_builds_source(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Install the requested source release."""
    archive = tmp_path / "source.tar.gz"
    _source_archive(archive)
    monkeypatch.setattr(lig, "vendor_config", lambda: None)
    monkeypatch.setattr(lig.shutil, "which", lambda _: "/bin/cargo")
    download = Mock(return_value=str(archive))
    run = Mock()
    monkeypatch.setattr(lig, "download_with_mirror", download)
    monkeypatch.setattr(lig.subprocess, "run", run)

    lig.main(name="lig", version="1.4.4", prefix=str(tmp_path / "prefix"))

    assert download.call_args.args[:3] == (
        "https://github.com/KevenGoncalves/lig/archive/refs/tags/v1.4.4.tar.gz",
        "lig",
        "lig-1.4.4.tar.gz",
    )
    (cargo_call,) = run.call_args_list
    assert cargo_call.args[0][:3] == ["/bin/cargo", "install", "--locked"]
    assert cargo_call.args[0][3] == "--path"
    assert Path(cargo_call.args[0][4]).name == "lig-1.4.4"
    assert cargo_call.args[0][-2:] == ["--root", str(tmp_path / "prefix")]
    assert cargo_call.kwargs["env"]["CARGO_HOME"].endswith("/cargo")
    assert cargo_call.kwargs["check"] is True


def test_vendor_only_does_not_contact_cargo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A source build must not bypass vendor-only network policy."""
    monkeypatch.setattr(lig, "vendor_config", lambda: {"enabled": True})
    monkeypatch.setattr(lig, "vendor_pull_priority", lambda: "vendor_only")
    download = Mock()
    monkeypatch.setattr(lig, "download_with_mirror", download)
    with pytest.raises(RuntimeError, match="Cargo registry access"):
        lig.main(name="lig", version="1.4.4", prefix=str(tmp_path))
    download.assert_not_called()


def test_build_failure_is_reported(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Propagate cargo failures instead of reporting a successful install."""
    archive = tmp_path / "source.tar.gz"
    _source_archive(archive)
    monkeypatch.setattr(lig, "vendor_config", lambda: None)
    monkeypatch.setattr(lig.shutil, "which", lambda _: "/bin/cargo")
    monkeypatch.setattr(lig, "download_with_mirror", Mock(return_value=str(archive)))
    run = Mock(side_effect=subprocess.CalledProcessError(1, ["cargo"]))
    monkeypatch.setattr(lig.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        lig.main(name="lig", version="1.4.4", prefix=str(tmp_path))
    assert run.call_count == 1

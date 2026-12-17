"""Installer registry unit tests."""

import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import pytest
from koopa import install
from koopa.install import _app_json_installer
from koopa.installers import (
    PYTHON_INSTALLERS,
    PYTHON_PLATFORM_INSTALLERS,
    _rust_pkg,
    bcl_convert,
    cellranger,
    has_python_installer,
    lig,
    neovim,
    python_app,
    r_xcode_openmp,
    sem,
    sox_ng,
    zsh_app,
)
from koopa.installers import pyright as pyright_installer
from koopa.io import import_app_json

_BANNED_CPU_COUNT_PATTERNS = (
    "os.cpu_count(",
    "multiprocessing.cpu_count(",
    "from multiprocessing import cpu_count",
)


@pytest.mark.parametrize("include_runtime", [True, False])
def test_r_xcode_openmp_installs_under_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, include_runtime: bool
) -> None:
    """Unpack the CRAN archive into the app prefix, never into /usr/local."""
    source = tmp_path / "source/usr/local"
    (source / "include").mkdir(parents=True)
    (source / "lib").mkdir()
    (source / "include/omp.h").write_text("header")
    (source / "include/ompx.h").write_text("extra header")
    if include_runtime:
        (source / "lib/libomp.dylib").write_text("runtime")
    archive_path = tmp_path / "openmp.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(source, arcname="usr/local")
    monkeypatch.setattr(r_xcode_openmp, "download", lambda url: str(archive_path))
    prefix = tmp_path / "app"
    if not include_runtime:
        with pytest.raises(RuntimeError, match=r"missing lib/libomp\.dylib"):
            r_xcode_openmp.main(name="r-xcode-openmp", version="19.1.5", prefix=str(prefix))
        assert not prefix.exists()
        return
    r_xcode_openmp.main(name="r-xcode-openmp", version="19.1.5", prefix=str(prefix))
    assert (prefix / "include/omp.h").read_text() == "header"
    assert (prefix / "include/ompx.h").read_text() == "extra header"
    assert (prefix / "lib/libomp.dylib").read_text() == "runtime"


def test_zsh_pcre2_header_conflict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """PCRE2 declarations compile without losing ncurses' newline macro."""
    cc = shutil.which("cc")
    if cc is None:
        pytest.skip("C compiler is not available")
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "Src/Modules/pcre.c"
    source.parent.mkdir(parents=True)
    source.write_text(
        "#define newline invalid macro tokens\n#include <pcre2.h>\n"
        "#ifndef newline\n#error newline macro lost\n#endif\n"
    )
    (tmp_path / "pcre2.h").write_text("int pcre2_set_newline(int newline);\n")
    zsh_app._fix_pcre2_header_conflict()
    subprocess.run(
        [cc, "-fsyntax-only", "-I", str(tmp_path), str(source)],
        check=True,
    )


@pytest.mark.parametrize("includes", ["", "#include <pcre2.h>\n#include <pcre2.h>\n"])
def test_zsh_pcre2_header_conflict_unexpected_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, includes: str
) -> None:
    """Reject changed upstream sources instead of silently skipping the fix."""
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "Src/Modules/pcre.c"
    source.parent.mkdir(parents=True)
    source.write_text(includes)
    with pytest.raises(RuntimeError, match="Expected exactly one PCRE2 include"):
        zsh_app._fix_pcre2_header_conflict()
    assert source.read_text() == includes


@pytest.mark.parametrize(
    ("platform", "machine", "sem_arch"),
    [
        ("darwin", "arm64", "arm64"),
        ("linux", "arm64", "arm64"),
        ("linux", "amd64", "x86_64"),
    ],
)
def test_sem_release_installer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    machine: str,
    sem_arch: str,
) -> None:
    """Install the right platform artifact and verify sem's checksum."""
    binary = tmp_path / "sem"
    binary.write_text("test binary")
    archive = tmp_path / "sem.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(binary, arcname="sem")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    sums = tmp_path / "checksums.txt"
    sums.write_text(f"{checksum}  sem-{platform}-{sem_arch}.tar.gz\n")
    urls: list[str] = []

    def sem_download(url: str) -> str:
        urls.append(url)
        return str(sums if url.endswith("/checksums.txt") else archive)

    monkeypatch.setattr(sem, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(sem, "arch2", lambda: machine)
    monkeypatch.setattr(sem, "download", sem_download)
    sem.main(name="sem", version="1.2.3", prefix=str(tmp_path / "sem-prefix"))
    assert urls[0].endswith(f"/v1.2.3/sem-{platform}-{sem_arch}.tar.gz")
    assert (tmp_path / "sem-prefix/bin/sem").read_text() == "test binary"


def test_sem_rejects_bad_checksum(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not extract sem when the published checksum does not match."""
    archive = tmp_path / "sem.tar.gz"
    archive.write_bytes(b"bad")
    sums = tmp_path / "checksums.txt"
    sums.write_text(f"{'0' * 64}  sem-linux-x86_64.tar.gz\n")
    monkeypatch.setattr(sem, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(sem, "arch2", lambda: "amd64")
    monkeypatch.setattr(
        sem, "download", lambda url: str(sums if url.endswith("/checksums.txt") else archive)
    )
    with pytest.raises(RuntimeError, match="SHA256"):
        sem.main(name="sem", version="1.2.3", prefix=str(tmp_path / "prefix"))
    assert not (tmp_path / "prefix/bin/sem").exists()


def test_sox_ng_installs_legacy_command() -> None:
    """Enable upstream's compatibility links, including the original sox command."""
    with (
        patch.object(sox_ng, "activate_app_deps") as activate,
        patch.object(sox_ng, "download_extract_cd") as download,
        patch.object(sox_ng, "make_build") as build,
    ):
        sox_ng.main(name="sox-ng", version="14.8.1", prefix="/prefix")
    download.assert_called_once_with()
    build.assert_called_once_with(
        conf_args=["--prefix=/prefix", "--enable-replace"], env=activate.return_value
    )


def test_rust_package_expands_version_in_tag() -> None:
    """Resolve release-tag templates from the app's pinned version."""
    with patch.object(_rust_pkg, "install_rust_package") as install:
        _rust_pkg.main(
            name="lig",
            version="1.3.0",
            prefix="/prefix",
            passthrough_args=[
                "--git-url=https://github.com/KevenGoncalves/lig",
                "--tag=v{version}",
            ],
        )
    install.assert_called_once_with(
        name="lig",
        version="1.3.0",
        prefix="/prefix",
        features="",
        git_url="https://github.com/KevenGoncalves/lig",
        tag="v1.3.0",
        with_openssl=False,
        rustflags="",
    )


def test_rust_package_git_install_uses_tag_without_registry_version(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Pin a Git Cargo install by tag, not by the crates.io version option."""
    monkeypatch.setattr(install.shutil, "which", lambda _name: "/usr/bin/cargo")
    monkeypatch.setattr(install, "safe_build_env", lambda: {})
    monkeypatch.setattr(install, "cpu_count", lambda: 1)
    with patch.object(install.subprocess, "run") as run:
        install.install_rust_package(
            name="lig",
            version="1.3.0",
            prefix=str(tmp_path / "prefix"),
            git_url="https://github.com/KevenGoncalves/lig",
            tag="v1.3.0",
        )

    args = run.call_args.args[0]
    assert "--version" not in args
    assert args[args.index("--git") + 1] == "https://github.com/KevenGoncalves/lig"
    assert args[args.index("--tag") + 1] == "v1.3.0"
    assert args[-1] == "lig"
    assert run.call_args.kwargs["check"] is True


def test_rust_package_git_install_requires_tag() -> None:
    """Reject unpinned Cargo Git installs."""
    with pytest.raises(ValueError, match="A tag is required"):
        install.install_rust_package(
            name="lig",
            version="1.3.0",
            prefix="/prefix",
            git_url="https://github.com/KevenGoncalves/lig",
        )


def test_lig_source_tracks_app_version() -> None:
    """Keep Lig's source aligned with the registry version."""
    app = import_app_json()["lig"]
    assert isinstance(app, dict)
    version = app["version"]
    with (
        patch.object(lig, "vendor_config", return_value=None),
        patch.object(lig.shutil, "which", return_value="/usr/bin/cargo"),
        patch.object(lig, "download_with_mirror", side_effect=FileNotFoundError) as download,
        pytest.raises(FileNotFoundError),
    ):
        lig.main(name="lig", version=version, prefix="/prefix")
    assert download.call_args.args[0].endswith(f"/refs/tags/v{version}.tar.gz")


def test_no_installer_bypasses_koopa_cpu_count() -> None:
    """No installer computes a job count from os.cpu_count()/multiprocessing directly.

    koopa.system.cpu_count() is the single source of truth for how many build
    jobs koopa may spawn: it reads the current Slurm allocation
    (SLURM_CPUS_PER_TASK / SLURM_CPUS_ON_NODE) and clamps to the CPU affinity
    mask, so a stale KOOPA_CPU_COUNT can never oversubscribe a constrained
    allocation. An installer that reaches for os.cpu_count() or
    multiprocessing.cpu_count() instead silently loses all of that -- this is
    exactly the pattern that had 18 installers running 'make --jobs=96' on a
    single allocated Slurm CPU. Use 'from koopa.system import cpu_count'.
    """
    installers_dir = Path(cellranger.__file__).parent
    offenders = []
    for path in sorted(installers_dir.glob("*.py")):
        text = path.read_text()
        hits = [pattern for pattern in _BANNED_CPU_COUNT_PATTERNS if pattern in text]
        if hits:
            offenders.append(f"{path.name}: {hits}")
    assert not offenders, (
        "installer(s) bypass koopa.system.cpu_count() -- use"
        " 'from koopa.system import cpu_count' instead:\n" + "\n".join(offenders)
    )


def test_every_app_has_an_installer() -> None:
    """Every koopa-managed app.json entry resolves to a Python installer."""
    unroutable = []
    for name, entry in sorted(import_app_json().items()):
        if not isinstance(entry, dict) or entry.get("removed") or entry.get("user"):
            continue
        if has_python_installer(name):
            continue
        key = _app_json_installer(name)
        if key and has_python_installer(key):
            continue
        unroutable.append(name)
    assert not unroutable, (
        "app.json entries with no Python installer: "
        f"{', '.join(unroutable)}. Add each to PYTHON_INSTALLERS in "
        "lang/python/src/koopa/installers/__init__.py."
    )


def test_every_registered_installer_module_imports() -> None:
    """Every module named in the installer registry imports and defines ``main``.

    ``test_every_app_has_an_installer`` only checks that a name is registered.
    A registry line that outlives its module (for example after an installer
    is deleted) passes that test, then fails with ``ImportError`` at install time.
    """
    modules = {
        *PYTHON_INSTALLERS.values(),
        *PYTHON_PLATFORM_INSTALLERS.values(),
    }
    broken = []
    for module_path in sorted(modules):
        try:
            module = importlib.import_module(module_path)
        except ImportError as exc:
            broken.append(f"{module_path} ({exc})")
            continue
        if not callable(getattr(module, "main", None)):
            broken.append(f"{module_path} (no main())")
    assert not broken, (
        "installer registry names module(s) that do not import or lack main(): "
        f"{', '.join(broken)}. Fix or remove the matching line in "
        "lang/python/src/koopa/installers/__init__.py."
    )


def test_python_private_ca_compatibility_is_guarded(tmp_path: Path) -> None:
    """The TLS compatibility shim activates only for koopa's private CA bundle."""
    prefix = str(tmp_path / "python")
    python_app._install_private_ca_compatibility(prefix)
    matches = list((tmp_path / "python").glob("lib/python*/site-packages/sitecustomize.py"))
    assert len(matches) == 1
    source = matches[0].read_text()
    assert 'os.path.join(data_home, "ca-certificates", "cacert.pem")' in source
    assert 'os.environ.get("SSL_CERT_FILE")' in source
    assert "ssl.VERIFY_X509_STRICT = 0" in source
    assert "ssl.CERT_NONE" not in source
    assert "check_hostname = False" not in source


def test_python_package_venv_receives_private_ca_shim(tmp_path: Path) -> None:
    """Venv applications receive the shim; they do not inherit the base one.

    A venv created without ``--system-site-packages`` cannot import a
    ``sitecustomize`` module installed into the base interpreter, so the
    venv needs its own copy for TLS inspection compatibility to apply.
    """
    libexec = tmp_path / "libexec"
    subprocess.run([sys.executable, "-m", "venv", str(libexec)], check=True)
    install._write_venv_private_ca_sitecustomize(str(libexec))
    matches = list(libexec.glob("lib/python*/site-packages/sitecustomize.py"))
    assert len(matches) == 1
    source = matches[0].read_text()
    assert "ssl.VERIFY_X509_STRICT = 0" in source
    assert "ssl.CERT_NONE" not in source
    assert "check_hostname = False" not in source


def _venv_ssl_flags(libexec: Path, env_extra: dict[str, str]) -> dict[str, bool]:
    """Report which verify flags the venv's default TLS contexts carry."""
    python = libexec / "bin" / "python"
    code = (
        "import json, ssl\n"
        "strict = ssl.VerifyFlags.VERIFY_X509_STRICT\n"
        "print(json.dumps({\n"
        "    'create_default_context': bool(ssl.create_default_context().verify_flags & strict),\n"
        "    'https_context': bool(ssl._create_default_https_context().verify_flags & strict),\n"
        "    'check_hostname': ssl.create_default_context().check_hostname,\n"
        "    'cert_required': ssl.create_default_context().verify_mode == ssl.CERT_REQUIRED,\n"
        "}))\n"
    )
    env = {k: v for k, v in os.environ.items() if k not in ("SSL_CERT_FILE", "XDG_DATA_HOME")}
    env.update(env_extra)
    result = subprocess.run(
        [str(python), "-c", code], env=env, check=True, capture_output=True, text=True
    )
    return json.loads(result.stdout)


@pytest.mark.skipif(
    not hasattr(__import__("ssl").VerifyFlags, "VERIFY_X509_STRICT"),
    reason="OpenSSL build lacks VERIFY_X509_STRICT",
)
def test_private_ca_shim_relaxes_default_context_strict_flag(tmp_path: Path) -> None:
    """The shim clears strict mode on ``ssl.create_default_context()`` itself.

    Clearing ``ssl.VERIFY_X509_STRICT`` only reaches urllib3, which reads the
    module-level name. ``ssl.create_default_context()`` sets the flag from the
    C module, so httpx (synapseclient's async download path) kept rejecting
    TLS inspection certificates that lack an Authority Key Identifier. Trust
    and hostname verification must stay enabled either way.
    """
    libexec = tmp_path / "libexec"
    subprocess.run([sys.executable, "-m", "venv", str(libexec)], check=True)
    install._write_venv_private_ca_sitecustomize(str(libexec))
    data_home = tmp_path / "share"
    bundle = data_home / "ca-certificates" / "cacert.pem"
    bundle.parent.mkdir(parents=True)
    bundle.write_text("")
    active = _venv_ssl_flags(
        libexec, {"XDG_DATA_HOME": str(data_home), "SSL_CERT_FILE": str(bundle)}
    )
    assert active == {
        "create_default_context": False,
        "https_context": False,
        "check_hostname": True,
        "cert_required": True,
    }
    inactive = _venv_ssl_flags(libexec, {"XDG_DATA_HOME": str(data_home)})
    assert inactive["create_default_context"] is True
    assert inactive["https_context"] is True
    assert inactive["check_hostname"] is True


@pytest.mark.parametrize("outdated_shim", [False, True])
def test_update_venv_repairs_private_ca_shim_when_current(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outdated_shim: bool
) -> None:
    """A current koopa venv still receives the latest private CA compatibility."""
    libexec = tmp_path / ".venv"
    subprocess.run([sys.executable, "-m", "venv", str(libexec)], check=True)
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}"
    (tmp_path / ".python-version").write_text(f"{python_version}\n")
    revision = tmp_path / "etc" / "koopa" / "venv-version.txt"
    revision.parent.mkdir(parents=True)
    revision.write_text("1\n")
    (libexec / "VERSION").write_text("1\n")
    if outdated_shim:
        site_packages = next(libexec.glob("lib/python*/site-packages"))
        (site_packages / "sitecustomize.py").write_text("import ssl\nssl.VERIFY_X509_STRICT = 0\n")
    monkeypatch.setattr(install, "is_owner", lambda: True)
    with patch("koopa.install.shutil.which", side_effect=AssertionError("must not install extras")):
        install._update_venv(str(tmp_path))
    data_home = tmp_path / "share"
    bundle = data_home / "ca-certificates" / "cacert.pem"
    bundle.parent.mkdir(parents=True)
    bundle.write_text("")
    active = _venv_ssl_flags(
        libexec, {"XDG_DATA_HOME": str(data_home), "SSL_CERT_FILE": str(bundle)}
    )
    assert active == {
        "create_default_context": False,
        "https_context": False,
        "check_hostname": True,
        "cert_required": True,
    }


def test_synapseclient_uses_current_python_package() -> None:
    """Synapse installs from PyPI with complete extras on koopa's Python."""
    entry = import_app_json()["synapseclient"]
    assert entry["installer"] == "python-package"
    assert entry["dependencies"] == ["python"]
    assert entry["installer_args"]["pip_name"] == "synapseclient[pandas,curator]"


# -- private artifact preflight: cellranger, bcl-convert ----------------------


@pytest.mark.parametrize("installer_module", [cellranger, bcl_convert])
def test_private_artifact_installer_raises_with_staging_command_when_missing(
    installer_module: ModuleType,
) -> None:
    """Test that a missing staged artifact raises with the push-installer hint."""
    name = installer_module.__name__.rsplit(".", maxsplit=1)[-1].replace("_", "-")
    with (
        patch(
            "koopa.app.installer_artifact_key",
            return_value=f"installers/{name}/10.0.0.tar.xz",
        ),
        patch("koopa.aws.koopa_s3_bucket", return_value="artifacts-000000000000-us-east-1-an"),
        patch("koopa.aws.s3_object_exists", return_value=False),
        patch(
            "koopa.io.import_app_json",
            return_value={name: {"url": ["https://example.test/downloads"]}},
        ),
        pytest.raises(RuntimeError, match=f"koopa develop push-installer {name}"),
    ):
        installer_module.main(name=name, version="10.0.0", prefix="/tmp/unused-koopa-test")


@pytest.mark.parametrize("installer_module", [cellranger, bcl_convert])
def test_private_artifact_installer_raises_when_field_missing(
    installer_module: ModuleType,
) -> None:
    """Test that an app.json entry without 'installer_artifact' raises explicitly."""
    name = installer_module.__name__.rsplit(".", maxsplit=1)[-1].replace("_", "-")
    with (
        patch("koopa.app.installer_artifact_key", return_value=None),
        pytest.raises(RuntimeError, match="installer_artifact"),
    ):
        installer_module.main(name=name, version="10.0.0", prefix="/tmp/unused-koopa-test")


def test_cellranger_raises_when_archive_lacks_top_level_bin(tmp_path: Path) -> None:
    """Test that an extracted archive without a top-level 'bin/' raises explicitly.

    Guards against a silently dangling symlink: ``koopa.file_ops.ln()`` does not
    verify its source exists before calling ``symlink_to()``, so a vendor archive
    layout change would otherwise surface only much later as a bare
    'cellranger: command not found'.
    """
    prefix = str(tmp_path / "cellranger" / "10.0.0")
    with (
        patch(
            "koopa.app.installer_artifact_key",
            return_value="installers/cellranger/10.0.0.tar.xz",
        ),
        patch("koopa.aws.koopa_s3_bucket", return_value="artifacts-000000000000-us-east-1-an"),
        patch("koopa.aws.s3_object_exists", return_value=True),
        patch("koopa.installers.cellranger.subprocess.run"),
        patch("koopa.installers.cellranger.extract"),
        pytest.raises(RuntimeError, match="top-level 'bin/'"),
    ):
        cellranger.main(name="cellranger", version="10.0.0", prefix=prefix)


def test_cellranger_extracts_nested_vendor_tar(tmp_path: Path) -> None:
    """Test that Cell Ranger unpacks the nested tar in the vendor wrapper archive."""
    prefix = str(tmp_path / "cellranger" / "10.0.0")

    def mock_extract(path: str, output_dir: str) -> None:
        if path == "10.0.0.tar.xz":
            (Path(output_dir) / "cellranger-10.0.0.tar").touch()
        else:
            (Path(output_dir) / "bin").mkdir()

    with (
        patch(
            "koopa.app.installer_artifact_key",
            return_value="installers/cellranger/10.0.0.tar.xz",
        ),
        patch("koopa.aws.koopa_s3_bucket", return_value="artifacts-000000000000-us-east-1-an"),
        patch("koopa.aws.s3_object_exists", return_value=True),
        patch("koopa.installers.cellranger.subprocess.run"),
        patch("koopa.installers.cellranger.extract", side_effect=mock_extract) as extract_mock,
    ):
        cellranger.main(name="cellranger", version="10.0.0", prefix=prefix)

    assert extract_mock.call_count == 2
    assert (Path(prefix) / "bin").is_symlink()


def test_fix_unibilium_soname_creates_symlink(tmp_path: Path) -> None:
    """The malformed soname is symlinked to the real, correctly-built library."""
    lib_dir = tmp_path / "libexec" / "lib"
    lib_dir.mkdir(parents=True)
    (lib_dir / "libunibilium.so.4.0.2").touch()
    (lib_dir / "libunibilium.so.4").symlink_to("libunibilium.so.4.0.2")

    neovim._fix_unibilium_soname(str(tmp_path / "libexec"))

    broken = lib_dir / "libunibilium.so.."
    assert broken.is_symlink()
    assert os.readlink(broken) == "libunibilium.so.4.0.2"


def test_fix_unibilium_soname_is_idempotent(tmp_path: Path) -> None:
    """A second run does not touch an already-repaired lib dir."""
    lib_dir = tmp_path / "libexec" / "lib"
    lib_dir.mkdir(parents=True)
    (lib_dir / "libunibilium.so.4.0.2").touch()
    broken = lib_dir / "libunibilium.so.."
    broken.symlink_to("some-other-target")

    neovim._fix_unibilium_soname(str(tmp_path / "libexec"))

    assert os.readlink(broken) == "some-other-target"


def test_fix_unibilium_soname_noop_when_library_absent(tmp_path: Path) -> None:
    """No unibilium library present means nothing to link against; skip silently."""
    lib_dir = tmp_path / "libexec" / "lib"
    lib_dir.mkdir(parents=True)

    neovim._fix_unibilium_soname(str(tmp_path / "libexec"))

    assert not (lib_dir / "libunibilium.so..").exists()


def test_neovim_main_applies_fix_on_linux() -> None:
    """main() wires the unibilium hotfix into install_conda_package on Linux."""
    with (
        patch("koopa.installers.neovim.is_linux", return_value=True),
        patch("koopa.installers.neovim.install_conda_package") as install_mock,
    ):
        neovim.main(name="neovim", version="0.12.5", prefix="/opt/koopa/app/neovim/0.12.5")

    assert install_mock.call_args.kwargs["post_extract_fn"] is neovim._fix_unibilium_soname


def test_neovim_main_skips_fix_off_linux() -> None:
    """main() does not install the hotfix on a platform ldd can't help with."""
    with (
        patch("koopa.installers.neovim.is_linux", return_value=False),
        patch("koopa.installers.neovim.install_conda_package") as install_mock,
    ):
        neovim.main(name="neovim", version="0.12.5", prefix="/opt/koopa/app/neovim/0.12.5")

    assert install_mock.call_args.kwargs["post_extract_fn"] is None


# -- pyright: post-install npm-engine smoke test ------------------------------


def test_pyright_main_installs_then_verifies() -> None:
    """main() runs the pip install before the 'pyright --version' check."""
    with (
        patch("koopa.installers.pyright.install_python_package") as install_mock,
        patch("koopa.installers.pyright._verify") as verify_mock,
    ):
        pyright_installer.main(
            name="pyright", version="1.1.411", prefix="/opt/koopa/app/pyright/1.1.411"
        )

    install_mock.assert_called_once()
    verify_mock.assert_called_once_with("/opt/koopa/app/pyright/1.1.411", "1.1.411")


def test_pyright_verify_raises_when_npm_engine_is_broken() -> None:
    """A broken npm/Node engine fails the install.

    Reproduces an incident where a corrupted Node build made npm warn about
    an unsupported engine, and pyright-python mis-parsed that warning's own
    version number as the latest pyright release, then failed to install it.
    '_verify' must surface that npm output instead of installing silently.
    """
    broken = subprocess.CompletedProcess(
        args=["pyright", "--version"],
        returncode=1,
        stdout="",
        stderr=(
            "npm warn cli npm v11.19.0 does not support Node.js v26.8.0-alpha.0.0.0\n"
            "npm error code ETARGET\n"
            "npm error notarget No matching version found for pyright@11.19.0.\n"
        ),
    )
    with (
        patch("koopa.installers.pyright.subprocess.run", return_value=broken) as run_mock,
        pytest.raises(RuntimeError, match="ETARGET"),
    ):
        pyright_installer._verify("/opt/koopa/app/pyright/1.1.411", "1.1.411")

    env = run_mock.call_args.kwargs["env"]
    assert "PYRIGHT_PYTHON_FORCE_VERSION" not in env
    assert env["PYRIGHT_PYTHON_IGNORE_WARNINGS"] == "1"


def test_pyright_verify_passes_when_version_prints() -> None:
    """A working engine reports 'pyright <version>' and '_verify' is silent."""
    ok = subprocess.CompletedProcess(
        args=["pyright", "--version"],
        returncode=0,
        stdout="pyright 1.1.411\n",
        stderr="",
    )
    with patch("koopa.installers.pyright.subprocess.run", return_value=ok):
        pyright_installer._verify("/opt/koopa/app/pyright/1.1.411", "1.1.411")


def test_pyright_verify_passes_with_npm_preamble_before_version_line() -> None:
    """Regression test: an npm preamble ahead of the version line is tolerated.

    Reproduces the 2026-09-04 incident: forcing PYRIGHT_PYTHON_FORCE_VERSION
    triggered a cold-cache 'npm install' whose own progress output landed on
    stdout ahead of the 'pyright <version>' line, so a bare 'startswith'
    check on the whole of stdout failed even though the install succeeded.
    '_verify' now scans stdout line by line, so this must stay silent.
    """
    ok = subprocess.CompletedProcess(
        args=["pyright", "--version"],
        returncode=0,
        stdout=(
            "added 1 package, and audited 2 packages in 36s\n"
            "found 0 vulnerabilities\n"
            "pyright 1.1.411\n"
        ),
        stderr="",
    )
    with patch("koopa.installers.pyright.subprocess.run", return_value=ok):
        pyright_installer._verify("/opt/koopa/app/pyright/1.1.411", "1.1.411")


def test_pyright_verify_raises_when_reported_version_does_not_match_pin() -> None:
    """A reported version that drifts from the app.json pin fails the install."""
    mismatched = subprocess.CompletedProcess(
        args=["pyright", "--version"],
        returncode=0,
        stdout="pyright 1.1.413\n",
        stderr="",
    )
    with (
        patch("koopa.installers.pyright.subprocess.run", return_value=mismatched),
        pytest.raises(RuntimeError, match=r"1\.1\.413.*1\.1\.411"),
    ):
        pyright_installer._verify("/opt/koopa/app/pyright/1.1.411", "1.1.411")


def test_pyright_verify_strips_forced_version_from_child_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stray PYRIGHT_PYTHON_FORCE_VERSION in the calling shell never reaches the check."""
    monkeypatch.setenv("PYRIGHT_PYTHON_FORCE_VERSION", "latest")
    ok = subprocess.CompletedProcess(
        args=["pyright", "--version"],
        returncode=0,
        stdout="pyright 1.1.411\n",
        stderr="",
    )
    with patch("koopa.installers.pyright.subprocess.run", return_value=ok) as run_mock:
        pyright_installer._verify("/opt/koopa/app/pyright/1.1.411", "1.1.411")

    assert "PYRIGHT_PYTHON_FORCE_VERSION" not in run_mock.call_args.kwargs["env"]

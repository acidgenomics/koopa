"""R language helper function unit tests."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from koopa.r import _r_build_source, configure_r_makevars, r_check, r_prefix


def test_r_build_source_returns_built_tarball(tmp_path: Path) -> None:
    """Test R CMD build writes a source tarball used by R CMD check."""
    tarball = tmp_path / "pkg_1.0.0.tar.gz"

    def mock_run(args: list[str], **kwargs: object) -> None:
        assert args == ["R", "CMD", "build", "/pkg"]
        assert kwargs == {"cwd": tmp_path, "check": True}
        tarball.touch()

    with patch("koopa.r.subprocess.run", side_effect=mock_run):
        assert _r_build_source("/pkg", tmp_path) == tarball


def test_r_check_checks_built_source_archive() -> None:
    """Test direct source-directory checks are avoided."""
    tarball = Path("/tmp/pkg_1.0.0.tar.gz")
    with (
        patch("koopa.r._r_build_source", return_value=tarball) as mock_build,
        patch("koopa.r.subprocess.run") as mock_run,
    ):
        r_check("/pkg")

    mock_build.assert_called_once()
    args, kwargs = mock_run.call_args
    assert args[0] == ["R", "CMD", "check", "--as-cran", "--no-manual", str(tarball)]
    assert kwargs["check"] is True


def test_r_prefix_ignores_outdated_site_profile() -> None:
    """R home discovery works even when an old site profile fails at startup."""
    with (
        patch("koopa.r.os.path.isfile", return_value=True),
        patch("koopa.r.subprocess.run") as run,
    ):
        run.return_value.stdout = "/R\n"
        assert r_prefix("/R/bin/R") == "/R"
    assert run.call_args.args[0] == ["/R/bin/Rscript", "--vanilla", "-e", "cat(R.home())"]


def test_makevars_enables_openmp_for_cran_r(tmp_path: Path) -> None:
    """Use koopa's headers and CRAN R's own OpenMP runtime."""
    r_home = tmp_path / "R"
    (r_home / "etc").mkdir(parents=True)
    with (
        patch("koopa.r.sys.platform", "darwin"),
        patch("koopa.r.os.path.realpath", return_value="/Library/Frameworks/R.framework/Resources"),
        patch("koopa.r.pfx.opt_prefix", return_value="/opt/koopa/opt"),
    ):
        configure_r_makevars(str(r_home))
    result = (r_home / "etc/Makevars.site").read_text()
    assert "CPPFLAGS += -Xclang -fopenmp -I/opt/koopa/opt/r-xcode-openmp/include" in result
    assert "LDFLAGS := -L$(R_HOME)/lib $(LDFLAGS) $(R_HOME)/lib/libomp.dylib" in result
    assert "SHLIB_OPENMP_CFLAGS = -Xclang -fopenmp" in result
    assert "SHLIB_OPENMP_CXXFLAGS = -Xclang -fopenmp" in result
    assert "ifneq ($(wildcard $(R_HOME)/lib/libomp.dylib),)" in result


def test_makevars_does_not_change_other_r_installations(tmp_path: Path) -> None:
    """Do not apply Apple Clang flags to other R distributions."""
    r_home = tmp_path / "R"
    (r_home / "etc").mkdir(parents=True)
    with patch("koopa.r.sys.platform", "darwin"):
        configure_r_makevars(str(r_home))
    assert (r_home / "etc/Makevars.site").read_text() == "\n"


def test_system_r_configurer_configures_makevars_with_common_platform() -> None:
    """The configurer receives common even when its host is macOS."""
    from koopa.configurers import r as r_configurer

    with (
        patch.object(r_configurer.sys, "platform", "darwin"),
        patch.object(r_configurer, "_find_r_cmd", return_value="/R/bin/R"),
        patch.object(r_configurer, "r_prefix", return_value="/R"),
        patch.object(r_configurer.os.path, "isdir", return_value=True),
        patch.object(r_configurer.subprocess, "run"),
        patch.object(r_configurer, "configure_r_environ"),
        patch.object(r_configurer, "configure_r_makevars") as makevars,
        patch.object(r_configurer, "r_configure_ldpaths"),
        patch.object(r_configurer, "r_copy_files_into_etc"),
        patch.object(r_configurer, "install_packages_in_site_library"),
    ):
        r_configurer.main(name="r", platform="common", mode="system")
    makevars.assert_called_once_with("/R")


@pytest.mark.skipif(sys.platform != "darwin", reason="CRAN macOS R required")
def test_cran_r_builds_and_loads_openmp(tmp_path: Path) -> None:
    """Compile and load OpenMP code with the framework's bundled runtime."""
    r = shutil.which("R")
    rscript = shutil.which("Rscript")
    if not r or not rscript:
        pytest.skip("R is not installed")
    result = subprocess.run([r, "RHOME"], capture_output=True, text=True, check=True)
    home = Path(result.stdout.strip())
    framework = "/Library/Frameworks/R.framework/"
    if not str(home.resolve()).startswith(framework) or not (home / "lib/libomp.dylib").is_file():
        pytest.skip("R is not a CRAN framework with a bundled OpenMP runtime")
    include = tmp_path / "opt/r-xcode-openmp/include"
    include.mkdir(parents=True)
    (include / "omp.h").write_text("#define KOOPA_TEST_HEADER 1\nint omp_get_max_threads(void);\n")
    mock_home = tmp_path / "R"
    (mock_home / "etc").mkdir(parents=True)
    with (
        patch("koopa.r.os.path.realpath", return_value=f"{framework}Resources"),
        patch("koopa.r.pfx.opt_prefix", return_value=str(tmp_path / "opt")),
    ):
        configure_r_makevars(str(mock_home))
    package = tmp_path / "ompcheck"
    (package / "src").mkdir(parents=True)
    (package / "DESCRIPTION").write_text(
        "Package: ompcheck\nVersion: 1.0\nTitle: OpenMP Test\n"
        "Description: Tests OpenMP compilation.\n"
        "Author: Test\nMaintainer: Test <test@example.com>\nLicense: MIT\n"
    )
    (package / "NAMESPACE").write_text("useDynLib(ompcheck)\n")
    (package / "src/Makevars").write_text("PKG_CFLAGS = $(SHLIB_OPENMP_CFLAGS)\nPKG_LIBS = -lomp\n")
    (package / "src/openmp.c").write_text(
        "#include <omp.h>\n"
        "#ifndef KOOPA_TEST_HEADER\n#error Wrong OpenMP headers\n#endif\n"
        "#ifndef _OPENMP\n#error OpenMP is disabled\n#endif\n"
        "void probe(int *n) { *n = omp_get_max_threads(); }\n"
    )
    library = tmp_path / "library"
    library.mkdir()
    env = os.environ.copy()
    env["R_MAKEVARS_SITE"] = str(mock_home / "etc/Makevars.site")
    env["R_MAKEVARS_USER"] = "/dev/null"
    env["R_PROFILE"] = "/dev/null"
    env["R_PROFILE_USER"] = "/dev/null"
    subprocess.run(
        [r, "CMD", "INSTALL", f"--library={library}", str(package)],
        cwd=tmp_path,
        env=env,
        check=True,
    )
    dylib = subprocess.run(
        ["otool", "-L", str(library / "ompcheck/libs/ompcheck.so")],
        capture_output=True,
        text=True,
        check=True,
    )
    assert str((home / "lib/libomp.dylib").resolve()) in dylib.stdout
    assert "/usr/local/lib/libomp.dylib" not in dylib.stdout
    subprocess.run(
        [
            rscript,
            "--vanilla",
            "-e",
            f'library(ompcheck, lib.loc="{library}"); stopifnot(.C("probe", n=integer(1))$n > 0)',
        ],
        check=True,
    )

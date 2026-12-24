"""Dispatch table for ``koopa app`` subcommands."""

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from typing import Any

_APP_TREE: dict[str, Any] = {
    "aws": {
        "batch": {
            "fetch-and-run": "aws-batch-fetch-and-run",
            "list-jobs": "aws-batch-list-jobs",
        },
        "ec2": {
            "instance-id": "aws-ec2-instance-id",
            "list-running-instances": "aws-ec2-list-running-instances",
            "map-instance-ids-to-names": "aws-ec2-map-instance-ids-to-names",
            "stop": "aws-ec2-stop",
        },
        "ecr": {
            "login-private": "aws-ecr-login-private",
            "login-public": "aws-ecr-login-public",
        },
        "s3": {
            "delete-versioned-glacier-objects": "aws-s3-delete-versioned-glacier-objects",
            "delete-versioned-objects": "aws-s3-delete-versioned-objects",
            "dot-clean": "aws-s3-dot-clean",
            "find": "aws-s3-find",
            "list-large-files": "aws-s3-list-large-files",
            "ls": "aws-s3-ls",
            "mv-to-parent": "aws-s3-mv-to-parent",
            "sync": "aws-s3-sync",
            "sync-git-repo": "aws-s3-sync-git-repo",
        },
    },
    "bioconda": {
        "autobump-recipe": "bioconda-autobump-recipe",
    },
    "bowtie2": {
        "align": {
            "paired-end": "bowtie2-align-paired-end",
        },
        "index": "bowtie2-index",
    },
    "brew": {
        "cleanup": "brew-cleanup",
        "dump-brewfile": "brew-dump-brewfile",
        "disabled-casks": "brew-disabled-casks",
        "fix-completion-dirs": "brew-fix-completion-dirs",
        "install-bundle": "brew-install-bundle",
        "outdated": "brew-outdated",
        "reset-core-repo": "brew-reset-core-repo",
        "reset-permissions": "brew-reset-permissions",
        "uninstall-all-brews": "brew-uninstall-all-brews",
        "upgrade": "brew-upgrade",
        "version": "brew-version",
    },
    "claude": {
        "archive-plans": "claude-archive-plans",
        "audit-tokens": "claude-audit-tokens",
        "ollama": "claude-ollama",
    },
    "code": {
        "audit-settings": "code-audit-settings",
    },
    "conda": {
        "clean-cache": "conda-clean-cache",
        "create-env": "conda-create-env",
        "remove-env": "conda-remove-env",
    },
    "copilot": {
        "archive-plans": "copilot-archive-plans",
    },
    "current": {
        "aws-cli-version": "current-aws-cli-version",
        "bioconductor-version": "current-bioconductor-version",
        "conda-package-version": "current-conda-package-version",
        "ensembl-version": "current-ensembl-version",
        "flybase-version": "current-flybase-version",
        "gencode-version": "current-gencode-version",
        "git-version": "current-git-version",
        "github-release-version": "current-github-release-version",
        "github-tag-version": "current-github-tag-version",
        "gnu-ftp-version": "current-gnu-ftp-version",
        "google-cloud-sdk-version": "current-google-cloud-sdk-version",
        "latch-version": "current-latch-version",
        "pypi-package-version": "current-pypi-package-version",
        "python-version": "current-python-version",
        "refseq-version": "current-refseq-version",
        "wormbase-version": "current-wormbase-version",
    },
    "docker": {
        "build": "docker-build",
        "build-all-tags": "docker-build-all-tags",
        "prune-all-images": "docker-prune-all-images",
        "prune-old-images": "docker-prune-old-images",
        "remove": "docker-remove",
        "run": "docker-run",
    },
    "dracula-pro": {
        "check": "dracula-pro-check",
        "install": "dracula-pro-install",
    },
    "ftp": {
        "mirror": "ftp-mirror",
    },
    "file": {
        "compress": "file-compress",
        "convert-line-endings": "file-convert-line-endings",
        "rename-to-lowercase-ext": "file-rename-to-lowercase-ext",
    },
    "git": {
        "pull": "git-pull",
        "push-submodules": "git-push-submodules",
        "rename-master-to-main": "git-rename-master-to-main",
        "reset": "git-reset",
        "reset-fork-to-upstream": "git-reset-fork-to-upstream",
        "rm-submodule": "git-rm-submodule",
        "rm-untracked": "git-rm-untracked",
    },
    "gpg": {
        "prompt": "gpg-prompt",
        "reload": "gpg-reload",
        "restart": "gpg-restart",
    },
    "hisat2": {
        "align": {
            "paired-end": "hisat2-align-paired-end",
            "single-end": "hisat2-align-single-end",
        },
        "index": "hisat2-index",
    },
    "jekyll": {
        "deploy-to-aws": "jekyll-deploy-to-aws",
        "serve": "jekyll-serve",
    },
    "kallisto": {
        "index": "kallisto-index",
        "quant": {
            "paired-end": "kallisto-quant-paired-end",
            "single-end": "kallisto-quant-single-end",
        },
    },
    "md5sum": {
        "check-to-new-md5-file": "md5sum-check-to-new-md5-file",
    },
    "photos": {
        "rename-with-exiftool": "photos-rename-with-exiftool",
    },
    "miso": {
        "index": "miso-index",
    },
    "obsidian": {
        "bookmark": "obsidian-bookmark",
    },
    "python": {
        "publish": "python-publish",
        "publish-docs": "python-publish-docs",
        "reindex": "python-reindex",
        "sync-docs-theme": "python-sync-docs-theme",
    },
    "r": {
        "archive": "r-archive",
        "bioconda-check": "r-bioconda-check",
        "clean-orphan-binaries": "r-clean-orphan-binaries",
        "check": "r-check",
        "configure-environ": "r-configure-environ",
        "configure-java": "r-configure-java",
        "configure-ldpaths": "r-configure-ldpaths",
        "configure-makevars": "r-configure-makevars",
        "copy-files-into-etc": "r-copy-files-into-etc",
        "deploy": "r-deploy",
        "gfortran-libs": "r-gfortran-libs",
        "install-packages-in-site-library": "r-install-packages-in-site-library",
        "package-version": "r-package-version",
        "paste-to-vector": "r-paste-to-vector",
        "publish": "r-publish",
        "publish-docs": "r-publish-docs",
        "publish-from-github": "r-publish-from-github",
        "reindex": "r-reindex",
        "remove-packages-in-system-library": "r-remove-packages-in-system-library",
        "script": "r-script",
        "shiny-run-app": "r-shiny-run-app",
        "system-packages-non-base": "r-system-packages-non-base",
        "version": "r-version",
    },
    "rnaeditingindexer": "rnaeditingindexer",
    "rsem": {
        "index": "rsem-index",
        "quant": {
            "bam": "rsem-quant-bam",
        },
    },
    "salmon": {
        "detect-fastq-library-type": "salmon-detect-fastq-library-type",
        "index": "salmon-index",
        "quant": {
            "bam": "salmon-quant-bam",
            "paired-end": "salmon-quant-paired-end",
            "single-end": "salmon-quant-single-end",
        },
    },
    "sra": {
        "download-accession-list": "sra-download-accession-list",
        "download-run-info-table": "sra-download-run-info-table",
        "fastq-dump": "sra-fastq-dump",
        "prefetch": "sra-prefetch",
    },
    "ssh": {
        "generate-key": "ssh-generate-key",
    },
    "sys": {
        "linker-check": "sys-linker-check",
        "linker-info": "sys-linker-info",
    },
    "star": {
        "align": {
            "paired-end": "star-align-paired-end",
            "single-end": "star-align-single-end",
        },
        "index": "star-index",
    },
    "wget": {
        "recursive": "wget-recursive",
    },
}


def _resolve_tree(
    remainder: list[str],
) -> tuple[str, list[str]]:
    """Walk the dispatch tree, returning (function_key, leftover_args).

    Parameters
    ----------
    remainder : list[str]
        CLI tokens after ``koopa app``, walked against ``_APP_TREE`` to
        find the matching handler.

    Returns
    -------
    tuple[str, list[str]]
        The dispatch key for the matched handler and the leftover tokens
        to pass to it as arguments.
    """
    node: Any = _APP_TREE
    consumed = 0
    last_key: str = ""
    for i, token in enumerate(remainder):
        if not isinstance(node, dict) or token not in node:
            break
        node = node[token]
        consumed = i + 1
        if isinstance(node, str):
            last_key = node
            consumed = i + 1
            break
    if not last_key:
        if isinstance(node, str):
            last_key = node
        else:
            msg = f"Unknown app command: koopa app {' '.join(remainder)}"
            raise SystemExit(msg)
    return last_key, remainder[consumed:]


# -- current handlers --------------------------------------------------------


def _handle_code_audit_settings(args: list[str]) -> None:
    """Handle ``koopa app code audit-settings``.

    Parameters
    ----------
    args : list[str]
        Raw CLI arguments for this subcommand.
    """
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(
        prog="koopa app code audit-settings",
        description=(
            "Audit VS Code settings for duplicate JSON keys, unregistered or deprecated "
            "extension settings, and schema type or enum mismatches."
        ),
    )
    parser.add_argument(
        "settings",
        nargs="?",
        help="settings.json path (default: XDG Code/User/settings.json)",
    )
    parser.add_argument(
        "--extensions-dir",
        action="append",
        default=[],
        metavar="PATH",
        help="additional extension directory containing extension subdirectories",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help=(
            "apply supported R setting renames to the Code chezmoi partial and target; "
            "leave ambiguous findings for review"
        ),
    )
    parsed = parser.parse_args(args)

    from koopa.vscode_settings import (
        audit_vscode_settings,
        default_extension_dirs,
        default_settings_path,
        fix_vscode_settings,
    )

    settings_path = (
        Path(os.path.abspath(os.path.expanduser(parsed.settings)))
        if parsed.settings
        else default_settings_path()
    )
    extension_dirs = default_extension_dirs()
    extension_dirs.extend(Path(os.path.expanduser(path)) for path in parsed.extensions_dir)
    if parsed.fix:
        from koopa.prefix import koopa_prefix

        source = Path(koopa_prefix()) / "opt" / "dotfiles" / "chezmoi"
        changes = fix_vscode_settings(settings_path, extension_dirs, source)
        for change in changes:
            print(f"Fixed: {change}")
        if not changes:
            print("No safe migrations available.")
    result = audit_vscode_settings(settings_path, extension_dirs)

    print(f"Settings: {settings_path}")
    print(f"Extension manifests: {result.manifest_count}")
    for finding in result.findings:
        print(
            f"{finding.severity} {finding.code}: {finding.location}: {finding.detail}",
            file=sys.stderr if finding.severity == "ERROR" else sys.stdout,
        )
    if result.error_count:
        sys.exit(1)
    if not result.findings:
        print("No settings issues found.")
    else:
        print(
            f"Audit completed with {len(result.findings)} finding(s), "
            f"{result.error_count} error(s)."
        )


def _handle_current_no_args(func_name: str) -> Callable[[list[str]], None]:
    def handler(args: list[str]) -> None:
        from koopa import current

        fn = getattr(current, func_name)
        print(fn())

    return handler


def _handle_current_one_arg(func_name: str, arg_name: str) -> Callable[[list[str]], None]:
    def handler(args: list[str]) -> None:
        from koopa import current

        fn = getattr(current, func_name)
        for a in args:
            print(fn(a))

    return handler


def _handle_current_optional_arg(func_name: str) -> Callable[[list[str]], None]:
    def handler(args: list[str]) -> None:
        from koopa import current

        fn = getattr(current, func_name)
        if args:
            print(fn(args[0]))
        else:
            print(fn())

    return handler


# -- docker handlers ---------------------------------------------------------


def _handle_docker_build(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app docker build")
    parser.add_argument("--local", required=True)
    parser.add_argument("--remote", required=True)
    parser.add_argument("--memory", default="")
    parser.add_argument("--no-push", action="store_true")
    parsed = parser.parse_args(args)
    from koopa.shell.docker import build

    build(
        local=parsed.local,
        remote=parsed.remote,
        memory=parsed.memory,
        no_push=parsed.no_push,
    )


def _handle_docker_build_all_tags(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app docker build-all-tags",
    )
    parser.add_argument("--local", required=True)
    parser.add_argument("--remote", required=True)
    parsed = parser.parse_args(args)
    from koopa.shell.docker import build_all_tags

    build_all_tags(local=parsed.local, remote=parsed.remote)


def _handle_docker_prune_all_images(args: list[str]) -> None:
    from koopa.shell.docker import prune_all_images

    prune_all_images()


def _handle_docker_prune_old_images(args: list[str]) -> None:
    from koopa.shell.docker import prune_old_images

    prune_old_images()


def _handle_docker_remove(args: list[str]) -> None:
    if not args:
        print("Usage: koopa app docker remove <pattern>...", file=sys.stderr)
        sys.exit(1)
    from koopa.shell.docker import remove

    remove(*args)


def _handle_docker_run(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app docker run")
    parser.add_argument("--arm", action="store_true")
    parser.add_argument("--x86", action="store_true")
    parser.add_argument("--bash", action="store_true")
    parser.add_argument("--bind", action="store_true")
    parser.add_argument("image")
    parsed = parser.parse_args(args)
    from koopa.shell.docker import run

    run(
        parsed.image,
        arm=parsed.arm,
        x86=parsed.x86,
        bash=parsed.bash,
        bind=parsed.bind,
    )


# -- python handlers ---------------------------------------------------------


def _handle_python_publish(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app python publish")
    parser.add_argument("package_dir", help="Path to a Python package source directory.")
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Overwrite an already-published version's artifact even if its content "
            "differs. Only for a deliberate, already-decided in-place update -- "
            "every other case should bump the version instead."
        ),
    )
    pypi_group = parser.add_mutually_exclusive_group()
    pypi_group.add_argument(
        "--no-pypi",
        action="store_true",
        help="Skip the public PyPI upload; publish to python.acidgenomics.com only.",
    )
    pypi_group.add_argument(
        "--pypi-only",
        action="store_true",
        help=(
            "Upload an already-published version's artifacts to public PyPI only. "
            "Recovery path for a publish run whose S3 upload succeeded but whose "
            "PyPI upload failed (e.g. a rate limit). Skips build, S3, reindex, and "
            "tagging."
        ),
    )
    parsed = parser.parse_args(args)
    if parsed.pypi_only and parsed.force:
        parser.error("--pypi-only skips the collision check; --force has no effect with it.")

    if parsed.pypi_only:
        from koopa.pypi import publish_pypi_only

        publish_pypi_only(parsed.package_dir)
        return

    from koopa.pypi import publish

    publish(parsed.package_dir, force=parsed.force, pypi=not parsed.no_pypi)


def _handle_python_publish_docs(args: list[str]) -> None:
    if not args:
        print("Usage: koopa app python publish-docs <package-dir>", file=sys.stderr)
        sys.exit(1)
    from koopa.pypi import publish_docs

    publish_docs(args[0])


def _handle_python_reindex(_: list[str]) -> None:
    from koopa.pypi import reindex

    reindex()


def _handle_python_sync_docs_theme(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app python sync-docs-theme")
    parser.add_argument("package_dirs", nargs="+", help="Package (or koopa) repo root(s).")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare instead of writing; exit non-zero on drift.",
    )
    parsed = parser.parse_args(args)
    from koopa.pypi import sync_docs_theme

    up_to_date = sync_docs_theme(parsed.package_dirs, check=parsed.check)
    if parsed.check and not up_to_date:
        sys.exit(1)


# -- r handlers --------------------------------------------------------------


def _handle_r_bioconda_check(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app r bioconda-check <package>...",
            file=sys.stderr,
        )
        sys.exit(1)
    from koopa.r import r_bioconda_check

    r_bioconda_check(*args)


def _handle_r_check(args: list[str]) -> None:
    if not args:
        print("Usage: koopa app r check <path>", file=sys.stderr)
        sys.exit(1)
    from koopa.r import r_check

    r_check(args[0])


def _handle_r_archive(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app r archive")
    parser.add_argument(
        "--no-invalidate",
        dest="invalidate",
        action="store_false",
        help="Skip CloudFront cache invalidation.",
    )
    parsed = parser.parse_args(args)
    from koopa.cran import archive_src

    archive_src(invalidate=parsed.invalidate)


def _handle_r_clean_orphan_binaries(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app r clean-orphan-binaries")
    parser.add_argument(
        "--no-invalidate",
        dest="invalidate",
        action="store_false",
        help="Skip CloudFront cache invalidation.",
    )
    parsed = parser.parse_args(args)
    from koopa.cran import clean_orphan_binaries

    clean_orphan_binaries(invalidate=parsed.invalidate)


def _handle_r_publish_from_github(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app r publish-from-github")
    parser.add_argument("pkg_name", help="GitHub repository name (e.g. r-goalie).")
    parser.add_argument(
        "--org",
        default="acidgenomics",
        help="GitHub organisation (default: acidgenomics).",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run R CMD check before building.",
    )
    parser.add_argument(
        "--no-invalidate",
        dest="invalidate",
        action="store_false",
        help="Skip CloudFront cache invalidation.",
    )
    parsed = parser.parse_args(args)
    from koopa.cran import publish_from_github

    publish_from_github(
        parsed.pkg_name,
        org=parsed.org,
        check=parsed.check,
        invalidate=parsed.invalidate,
    )


def _handle_r_deploy(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app r deploy")
    parser.add_argument(
        "--no-invalidate",
        dest="invalidate",
        action="store_false",
        help="Skip CloudFront cache invalidation.",
    )
    parsed = parser.parse_args(args)
    from koopa.cran import deploy

    deploy(invalidate=parsed.invalidate)


def _handle_r_publish(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app r publish")
    parser.add_argument("package_dir", help="Path to R package source directory.")
    parser.add_argument(
        "--no-check",
        dest="check",
        action="store_false",
        help="Skip R CMD check before building.",
    )
    parser.add_argument(
        "--no-deploy",
        dest="deploy",
        action="store_false",
        help="Skip S3 upload and PACKAGES regeneration.",
    )
    parser.add_argument(
        "--no-invalidate",
        dest="invalidate",
        action="store_false",
        help="Skip CloudFront cache invalidation.",
    )
    parser.add_argument(
        "--no-tag",
        dest="tag",
        action="store_false",
        help="Skip creating and pushing the git release tag.",
    )
    parsed = parser.parse_args(args)
    from koopa.cran import publish

    publish(
        parsed.package_dir,
        check=parsed.check,
        deploy=parsed.deploy,
        invalidate=parsed.invalidate,
        tag=parsed.tag,
    )


def _handle_r_publish_docs(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app r publish-docs")
    parser.add_argument("package_dir", help="Path to R package source directory.")
    parser.add_argument(
        "--no-invalidate",
        dest="invalidate",
        action="store_false",
        help="Skip CloudFront cache invalidation.",
    )
    parsed = parser.parse_args(args)
    from koopa.cran import publish_docs

    publish_docs(parsed.package_dir, invalidate=parsed.invalidate)


def _handle_r_reindex(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app r reindex")
    parser.add_argument(
        "--no-invalidate",
        dest="invalidate",
        action="store_false",
        help="Skip CloudFront cache invalidation.",
    )
    parsed = parser.parse_args(args)
    from koopa.cran import reindex

    reindex(invalidate=parsed.invalidate)


def _handle_r_configure_environ(args: list[str]) -> None:
    from koopa.r import configure_r_environ

    r_home = args[0] if args else None
    configure_r_environ(r_home)


def _handle_r_configure_java(args: list[str]) -> None:
    from koopa.r import configure_r_java

    configure_r_java()


def _handle_r_configure_ldpaths(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app r configure-ldpaths <r-cmd>",
            file=sys.stderr,
        )
        sys.exit(1)
    from koopa.r import r_configure_ldpaths

    r_configure_ldpaths(args[0])


def _handle_r_configure_makevars(args: list[str]) -> None:
    from koopa.r import configure_r_makevars

    r_home = args[0] if args else None
    configure_r_makevars(r_home)


def _handle_r_copy_files_into_etc(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app r copy-files-into-etc <r-cmd>",
            file=sys.stderr,
        )
        sys.exit(1)
    from koopa.r import r_copy_files_into_etc

    r_copy_files_into_etc(args[0])


def _handle_r_gfortran_libs(args: list[str]) -> None:
    from koopa.r import r_gfortran_libs

    print(r_gfortran_libs())


def _handle_r_install_packages(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app r install-packages-in-site-library <pkg>...",
            file=sys.stderr,
        )
        sys.exit(1)
    from koopa.r import install_packages_in_site_library

    install_packages_in_site_library(args)


def _handle_r_package_version(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app r package-version <package>",
            file=sys.stderr,
        )
        sys.exit(1)
    from koopa.r import r_package_version

    print(r_package_version(args[0]))


def _handle_r_paste_to_vector(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app r paste-to-vector <item>...",
            file=sys.stderr,
        )
        sys.exit(1)
    from koopa.r import r_paste_to_vector

    print(r_paste_to_vector(args))


def _handle_r_remove_packages(args: list[str]) -> None:
    from koopa.r import remove_packages_in_system_library

    remove_packages_in_system_library()


def _handle_r_script(args: list[str]) -> None:
    if not args:
        print("Usage: koopa app r script <path>", file=sys.stderr)
        sys.exit(1)
    from koopa.r import r_script

    r_script(args[0])


def _handle_r_shiny_run_app(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app r shiny-run-app")
    parser.add_argument("app_dir")
    parser.add_argument("--port", type=int, default=3838)
    parsed = parser.parse_args(args)
    from koopa.r import r_shiny_run_app

    r_shiny_run_app(parsed.app_dir, port=parsed.port)


def _handle_r_system_packages_non_base(args: list[str]) -> None:
    from koopa.r import r_system_packages_non_base

    for pkg in r_system_packages_non_base():
        print(pkg)


def _handle_r_version(args: list[str]) -> None:
    from koopa.r import r_version

    print(r_version())


# -- brew handlers -----------------------------------------------------------


def _handle_brew_reset_core_repo(args: list[str]) -> None:
    import shutil
    import subprocess

    from koopa.git import git_default_branch

    brew = shutil.which("brew")
    if brew is None:
        msg = "brew is not installed."
        raise RuntimeError(msg)
    git = shutil.which("git")
    if git is None:
        msg = "git is not installed."
        raise RuntimeError(msg)
    result = subprocess.run(
        [brew, "--repo", "homebrew/core"],
        capture_output=True,
        text=True,
        check=True,
    )
    prefix = result.stdout.strip()
    if not os.path.isdir(prefix):
        msg = f"Homebrew core repo not found: '{prefix}'."
        raise FileNotFoundError(msg)
    print(f"Resetting git repo at '{prefix}'.")
    branch = git_default_branch(prefix)
    origin = "origin"
    subprocess.run(
        [git, "checkout", "-q", branch],
        cwd=prefix,
        check=True,
    )
    subprocess.run(
        [git, "branch", "-q", branch, "-u", f"{origin}/{branch}"],
        cwd=prefix,
        check=True,
    )
    subprocess.run(
        [git, "reset", "-q", "--hard", f"{origin}/{branch}"],
        cwd=prefix,
        check=True,
    )


# -- git handlers ------------------------------------------------------------


def _handle_git_pull(args: list[str]) -> None:
    from koopa.git import git_pull

    path = args[0] if args else "."
    git_pull(path)


def _handle_git_push_submodules(args: list[str]) -> None:
    from koopa.git import git_push_submodules

    path = args[0] if args else "."
    git_push_submodules(path)


def _handle_git_rename_master_to_main(args: list[str]) -> None:
    from koopa.git import git_rename_master_to_main

    path = args[0] if args else "."
    git_rename_master_to_main(path)


def _handle_git_reset(args: list[str]) -> None:
    from koopa.git import git_reset

    path = args[0] if args else "."
    git_reset(path, hard=True)


def _handle_git_reset_fork_to_upstream(args: list[str]) -> None:
    from koopa.git import git_reset_fork_to_upstream

    path = args[0] if args else "."
    git_reset_fork_to_upstream(path)


def _handle_git_rm_submodule(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app git rm-submodule <submodule>",
            file=sys.stderr,
        )
        sys.exit(1)
    from koopa.git import git_rm_submodule

    git_rm_submodule(args[0])


def _handle_git_rm_untracked(args: list[str]) -> None:
    from koopa.git import git_rm_untracked

    path = args[0] if args else "."
    git_rm_untracked(path)


# -- bioinformatics handlers -------------------------------------------------


def _handle_bowtie2_align_paired_end(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app bowtie2 align paired-end")
    parser.add_argument("--index-dir", required=True)
    parser.add_argument("--fastq-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument(
        "--output-format",
        choices=["sam", "bam", "cram"],
        default="bam",
    )
    parser.add_argument("--reference-fasta", default=None)
    parsed = parser.parse_args(args)
    if parsed.output_format == "cram" and not parsed.reference_fasta:
        parser.error("--reference-fasta is required when --output-format is cram")
    from koopa.ngs import bowtie2_align

    output = os.path.join(parsed.output_dir, f"aligned.{parsed.output_format}")
    bowtie2_align(
        parsed.index_dir,
        output,
        r1=os.path.join(parsed.fastq_dir, "R1.fastq.gz"),
        r2=os.path.join(parsed.fastq_dir, "R2.fastq.gz"),
        threads=os.cpu_count() or 1,
        output_fmt=parsed.output_format,
        reference_fasta=parsed.reference_fasta,
    )


def _handle_bowtie2_index(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app bowtie2 index")
    parser.add_argument("--genome-fasta-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parsed = parser.parse_args(args)
    from koopa.ngs import bowtie2_build

    index_prefix = os.path.join(parsed.output_dir, "bowtie2")
    os.makedirs(parsed.output_dir, exist_ok=True)
    bowtie2_build(
        parsed.genome_fasta_file,
        index_prefix,
        threads=os.cpu_count() or 1,
    )


def _handle_hisat2_align(args: list[str], *, mode: str = "paired-end") -> None:
    import argparse

    prog = f"koopa app hisat2 align {mode}"
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--index-dir", required=True)
    parser.add_argument("--fastq-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--gtf-file", default="")
    parsed = parser.parse_args(args)
    hisat2 = shutil.which("hisat2")
    if hisat2 is None:
        msg = "hisat2 is not installed."
        raise RuntimeError(msg)
    os.makedirs(parsed.output_dir, exist_ok=True)
    hisat2_args = [
        hisat2,
        "-x",
        os.path.join(parsed.index_dir, "hisat2"),
        "-S",
        os.path.join(parsed.output_dir, "aligned.sam"),
        "--threads",
        str(os.cpu_count() or 1),
    ]
    if mode == "paired-end":
        hisat2_args.extend(
            [
                "-1",
                os.path.join(parsed.fastq_dir, "R1.fastq.gz"),
                "-2",
                os.path.join(parsed.fastq_dir, "R2.fastq.gz"),
            ]
        )
    else:
        hisat2_args.extend(
            [
                "-U",
                os.path.join(parsed.fastq_dir, "R1.fastq.gz"),
            ]
        )
    subprocess.run(hisat2_args, check=True)


def _handle_hisat2_index(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app hisat2 index")
    parser.add_argument("--genome-fasta-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--gtf-file", default="")
    parsed = parser.parse_args(args)
    from koopa.ngs import hisat2_build

    os.makedirs(parsed.output_dir, exist_ok=True)
    hisat2_build(
        parsed.genome_fasta_file,
        os.path.join(parsed.output_dir, "hisat2"),
        threads=os.cpu_count() or 1,
    )


def _handle_kallisto_index(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app kallisto index")
    parser.add_argument("--transcriptome-fasta-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parsed = parser.parse_args(args)
    from koopa.ngs import kallisto_index

    os.makedirs(parsed.output_dir, exist_ok=True)
    kallisto_index(
        parsed.transcriptome_fasta_file,
        os.path.join(parsed.output_dir, "kallisto.idx"),
    )


def _handle_kallisto_quant(args: list[str], *, mode: str = "paired-end") -> None:
    import argparse

    prog = f"koopa app kallisto quant {mode}"
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--index-dir", required=True)
    parser.add_argument("--fastq-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parsed = parser.parse_args(args)
    from koopa.ngs import kallisto_quant

    index_file = os.path.join(parsed.index_dir, "kallisto.idx")
    os.makedirs(parsed.output_dir, exist_ok=True)
    r1 = os.path.join(parsed.fastq_dir, "R1.fastq.gz")
    if mode == "paired-end":
        r2 = os.path.join(parsed.fastq_dir, "R2.fastq.gz")
        kallisto_quant(index_file, parsed.output_dir, r1=r1, r2=r2)
    else:
        kallisto_quant(index_file, parsed.output_dir, r1=r1)


def _handle_miso_index(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app miso index")
    parser.add_argument("--gff-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parsed = parser.parse_args(args)
    from koopa.ngs import miso_index

    miso_index(parsed.gff_file, parsed.output_dir)


def _handle_rnaeditingindexer(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app rnaeditingindexer")
    parser.add_argument("--bam-dir", default="bam")
    parser.add_argument("--output-dir", default="rnaedit")
    parser.add_argument("--genome", default="hg38")
    parser.add_argument("--example", action="store_true")
    parsed = parser.parse_args(args)
    from koopa.ngs import rnaeditingindexer

    rnaeditingindexer(
        bam_dir=parsed.bam_dir,
        output_dir=parsed.output_dir,
        genome=parsed.genome,
        example=parsed.example,
    )


def _handle_rsem_index(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app rsem index")
    parser.add_argument("--genome-fasta-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--gtf-file", default="")
    parser.add_argument("--num-threads", type=int, default=0)
    parsed = parser.parse_args(args)
    from koopa.ngs import rsem_prepare_reference

    threads = parsed.num_threads or (os.cpu_count() or 1)
    os.makedirs(parsed.output_dir, exist_ok=True)
    rsem_prepare_reference(
        parsed.genome_fasta_file,
        os.path.join(parsed.output_dir, "rsem"),
        gtf=parsed.gtf_file or None,
        threads=threads,
    )


def _handle_rsem_quant_bam(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app rsem quant bam")
    parser.add_argument("--bam-file", required=True)
    parser.add_argument("--index-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parsed = parser.parse_args(args)
    from koopa.ngs import rsem_calculate_expression

    os.makedirs(parsed.output_dir, exist_ok=True)
    rsem_calculate_expression(
        parsed.bam_file,
        os.path.join(parsed.index_dir, "rsem"),
        os.path.join(parsed.output_dir, "rsem"),
    )


def _handle_salmon_detect_fastq_library_type(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app salmon detect-fastq-library-type",
    )
    parser.add_argument("--index-dir", required=True)
    parser.add_argument("--r1", required=True)
    parser.add_argument("--r2", default=None)
    parser.add_argument(
        "--threads",
        type=int,
        default=os.cpu_count() or 1,
    )
    parsed = parser.parse_args(args)
    from koopa.ngs import salmon_detect_fastq_library_type

    result = salmon_detect_fastq_library_type(
        parsed.index_dir,
        parsed.r1,
        parsed.r2,
        threads=parsed.threads,
    )
    print(result)


def _handle_salmon_index(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app salmon index")
    parser.add_argument("--transcriptome-fasta-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parsed = parser.parse_args(args)
    from koopa.ngs import salmon_index

    salmon_index(
        parsed.transcriptome_fasta_file,
        parsed.output_dir,
        threads=os.cpu_count() or 1,
    )


def _handle_salmon_quant(args: list[str], *, mode: str = "paired-end") -> None:
    import argparse

    prog = f"koopa app salmon quant {mode}"
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--index-dir", required=True)
    parser.add_argument("--fastq-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parsed = parser.parse_args(args)
    from koopa.ngs import salmon_quant

    r1 = os.path.join(parsed.fastq_dir, "R1.fastq.gz")
    if mode == "paired-end":
        r2 = os.path.join(parsed.fastq_dir, "R2.fastq.gz")
        salmon_quant(parsed.index_dir, parsed.output_dir, r1=r1, r2=r2)
    elif mode == "single-end":
        salmon_quant(parsed.index_dir, parsed.output_dir, unmated=r1)
    elif mode == "bam":
        salmon_quant(parsed.index_dir, parsed.output_dir, r1=r1)


def _handle_star_align(args: list[str], *, mode: str = "paired-end") -> None:
    import argparse

    prog = f"koopa app star align {mode}"
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--index-dir", required=True)
    parser.add_argument("--fastq-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--gtf-file", default="")
    parsed = parser.parse_args(args)
    from koopa.ngs import star_align

    os.makedirs(parsed.output_dir, exist_ok=True)
    r1 = os.path.join(parsed.fastq_dir, "R1.fastq.gz")
    r2 = os.path.join(parsed.fastq_dir, "R2.fastq.gz") if mode == "paired-end" else None
    star_align(
        parsed.index_dir,
        os.path.join(parsed.output_dir, "star_"),
        r1=r1,
        r2=r2,
        threads=os.cpu_count() or 1,
    )


def _handle_star_index(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app star index")
    parser.add_argument("--genome-fasta-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--gtf-file", default="")
    parsed = parser.parse_args(args)
    from koopa.ngs import star_index

    star_index(
        parsed.genome_fasta_file,
        parsed.output_dir,
        gtf=parsed.gtf_file or None,
        threads=os.cpu_count() or 1,
    )


# -- sra handlers ------------------------------------------------------------


def _handle_sra_prefetch(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app sra prefetch")
    parser.add_argument("--accession-file", required=True)
    parser.add_argument("--output-dir", required=True)
    parsed = parser.parse_args(args)
    from koopa.sra import sra_prefetch

    sra_prefetch(parsed.accession_file, parsed.output_dir)


def _handle_sra_fastq_dump(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app sra fastq-dump")
    parser.add_argument("--prefetch-directory", required=True)
    parser.add_argument("--fastq-directory", required=True)
    parser.add_argument("--no-compress", action="store_true")
    parsed = parser.parse_args(args)
    from koopa.sra import sra_fastq_dump

    sra_fastq_dump(
        parsed.prefetch_directory,
        parsed.fastq_directory,
        compress=not parsed.no_compress,
    )


def _handle_sra_download_accession_list(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app sra download-accession-list",
    )
    parser.add_argument("--srp-id", required=True)
    parser.add_argument("--file", default="")
    parsed = parser.parse_args(args)
    from koopa.sra import sra_download_accession_list

    sra_download_accession_list(parsed.srp_id, parsed.file)


def _handle_sra_download_run_info_table(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app sra download-run-info-table",
    )
    parser.add_argument("--srp-id", required=True)
    parser.add_argument("--file", default="")
    parsed = parser.parse_args(args)
    from koopa.sra import sra_download_run_info_table

    sra_download_run_info_table(parsed.srp_id, parsed.file)


# -- brew handlers (additional) ----------------------------------------------


def _handle_brew_cleanup(args: list[str]) -> None:
    from koopa.brew import _brew

    _brew("cleanup", capture=False)


def _handle_brew_dump_brewfile(args: list[str]) -> None:
    from koopa.brew import brew_dump_brewfile

    path = args[0] if args else "Brewfile"
    brew_dump_brewfile(path)


def _handle_brew_disabled_casks(args: list[str]) -> None:
    from koopa.brew import brew_disabled_casks

    for cask in brew_disabled_casks():
        print(cask)


def _handle_brew_fix_completion_dirs(args: list[str]) -> None:
    from koopa.brew import brew_fix_completion_dirs

    brew_fix_completion_dirs()


def _handle_brew_install_bundle(args: list[str]) -> None:
    from koopa.installers.homebrew_bundle import main as install_bundle

    install_bundle(name="homebrew-bundle", version="", prefix="")


def _handle_brew_outdated(args: list[str]) -> None:
    from koopa.brew import brew_outdated

    for pkg in brew_outdated():
        print(pkg)


def _handle_brew_reset_permissions(args: list[str]) -> None:
    from koopa.brew import brew_reset_permissions

    brew_reset_permissions()


def _handle_brew_uninstall_all_brews(args: list[str]) -> None:
    from koopa.brew import brew_uninstall_all_brews

    brew_uninstall_all_brews()


def _handle_brew_upgrade(args: list[str]) -> None:
    from koopa.brew import brew_upgrade

    brew_upgrade()


def _handle_brew_version(args: list[str]) -> None:
    from koopa.brew import brew_version

    print(brew_version())


# -- claude handlers ---------------------------------------------------------


def _handle_archive_plans(args: list[str], tool: str, tool_name: str) -> None:
    """Handle ``koopa app <tool> archive-plans``.

    Parameters
    ----------
    args : list[str]
        Raw CLI arguments for this subcommand.
    tool : str
        Tool key used in the command and the project directory, e.g. ``claude``
        for ``.claude/plans``.
    tool_name : str
        Display name of the tool, e.g. ``Claude Code``.
    """
    import argparse
    import re
    from collections import defaultdict
    from datetime import date, timedelta

    parser = argparse.ArgumentParser(
        prog=f"koopa app {tool} archive-plans",
        description=f"Archive old {tool_name} plan files into date-based subdirectories.",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--days",
        type=int,
        default=14,
        metavar="N",
        help="archive plans older than N days (default: 14)",
    )
    selection.add_argument(
        "--all",
        action="store_true",
        help="archive all plans regardless of age",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="preview what would be moved without moving",
    )
    parsed = parser.parse_args(args)

    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    root = result.stdout.strip() if result.returncode == 0 else os.getcwd()

    plans_dir = os.path.join(root, f".{tool}", "plans")
    if not os.path.isdir(plans_dir):
        print(
            f"Error: Plans directory not found: '{plans_dir}'.",
            file=sys.stderr,
        )
        sys.exit(1)

    cutoff = date.today() - timedelta(days=parsed.days)
    date_prefix_re = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-(.+)$")

    to_move: list[tuple[str, str, str]] = []  # (src_path, dest_dir, dest_name)
    for entry in sorted(os.listdir(plans_dir)):
        if not entry.endswith(".md"):
            continue
        src = os.path.join(plans_dir, entry)
        if not os.path.isfile(src):
            continue
        m = date_prefix_re.match(entry)
        if m:
            try:
                file_date = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                file_date = date.fromtimestamp(os.path.getmtime(src))
            dest_name = m.group(4)
        else:
            file_date = date.fromtimestamp(os.path.getmtime(src))
            dest_name = entry
        if not parsed.all and file_date >= cutoff:
            continue
        dest_dir = os.path.join(
            plans_dir,
            "archive",
            f"{file_date.year:04d}",
            f"{file_date.month:02d}",
            f"{file_date.day:02d}",
        )
        to_move.append((src, dest_dir, dest_name))

    if not to_move:
        from koopa.alert import alert_note

        message = (
            "No plans to archive."
            if parsed.all
            else (f"No plans older than {parsed.days} days to archive.")
        )
        alert_note(message)
        return

    if parsed.all:
        destinations = [os.path.join(dest_dir, dest_name) for _, dest_dir, dest_name in to_move]
        counts: dict[str, int] = defaultdict(int)
        for dest in destinations:
            counts[dest] += 1
        collisions = {dest for dest, count in counts.items() if count > 1}
        collisions.update(dest for dest in destinations if os.path.lexists(dest))
        if parsed.dry_run:
            for (src, _, _), dest in zip(to_move, destinations, strict=True):
                print(f"  {os.path.relpath(src, plans_dir)} -> {os.path.relpath(dest, plans_dir)}")
        if collisions:
            for dest in sorted(collisions):
                print(f"Error: Archive destination collision: '{dest}'.", file=sys.stderr)
            sys.exit(1)

    from koopa.alert import alert, alert_note, alert_success
    from koopa.text import plural

    n = len(to_move)
    verb = "Would archive" if parsed.dry_run else "Archiving"
    alert(f"{verb} {n} plan {plural(n, 'file')}.")

    dest_counts: dict[str, int] = defaultdict(int)
    for src, dest_dir, dest_name in to_move:
        dest_counts[dest_dir] += 1
        if not parsed.dry_run:
            dest = os.path.join(dest_dir, dest_name)
            if parsed.all:
                try:
                    os.makedirs(dest_dir, exist_ok=True)
                    os.link(src, dest, follow_symlinks=False)
                    os.unlink(src)
                except OSError as exc:
                    print(
                        f"Error archiving '{src}' to '{dest}': {exc}. "
                        "Earlier plans may already have moved.",
                        file=sys.stderr,
                    )
                    sys.exit(1)
            else:
                os.makedirs(dest_dir, exist_ok=True)
                shutil.move(src, os.path.join(dest_dir, dest_name))

    for dest_dir, count in sorted(dest_counts.items()):
        rel = os.path.relpath(dest_dir, plans_dir)
        print(f"  {count:3d} {plural(count, 'file')} -> {rel}")

    if parsed.dry_run:
        alert_note("Dry run -- no files were moved.")
    else:
        alert_success(f"Archived {n} plan {plural(n, 'file')}.")


def _estimate_claude_tokens(text: str) -> int:
    """Estimate token count for Claude config text (chars / 3 heuristic).

    Calibrated against a live `/context` reading of Claude Code's own
    reported per-file token counts across a real set of Markdown
    instruction files (arrows, em dashes, and other multi-byte characters
    included): about 3.0 chars per token, not the more common chars / 4
    English-prose approximation.

    Parameters
    ----------
    text : str
        Claude config file content to estimate a token count for.

    Returns
    -------
    int
        Estimated token count.
    """
    return len(text) // 3


def _rule_is_path_scoped(text: str) -> bool:
    """Return True if a rules file has YAML frontmatter declaring ``paths:``.

    Parameters
    ----------
    text : str
        Rules file content to inspect for a ``paths:`` frontmatter key.

    Returns
    -------
    bool
        True if the file's YAML frontmatter declares a ``paths:`` key.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("paths:"):
            return True
    return False


def _scan_claude_config(
    claude_dir: str,
    display_root: str,
) -> list[tuple[str, int, int, int, bool]]:
    """Scan a .claude config dir and root CLAUDE.md for always/conditional files.

    Rules are read from the canonical ``<display_root>/.agents/rules`` first, then
    from ``<claude_dir>/rules`` (the Claude Code alias, usually a symlink to the
    canonical directory). Files are deduplicated by real path, so the alias adds no
    second row and the display path stays the canonical one.

    Parameters
    ----------
    claude_dir : str
        Path to the `.claude` directory (e.g. ``~/.claude`` or ``<proj>/.claude``).
    display_root : str
        Root directory used to compute display-relative paths.

    Returns
    -------
    list[tuple[str, int, int, int, bool]]
        Each tuple is ``(rel_path, char_count, byte_count, token_count,
        is_path_scoped)``. ``rel_path`` is relative to ``display_root``.
        ``char_count`` is what Claude Code's own 150,000-char instruction
        limit counts against; ``byte_count`` (UTF-8) is shown only as a
        disk-size reference and is not the same number, since multi-byte
        characters (arrows, em dashes, curly quotes) make it run higher.
    """
    import glob

    candidates: list[str] = [
        os.path.join(display_root, "CLAUDE.md"),
        os.path.join(claude_dir, "CLAUDE.md"),
    ]
    for rules_dir in (
        os.path.join(display_root, ".agents", "rules"),
        os.path.join(claude_dir, "rules"),
    ):
        if os.path.isdir(rules_dir):
            candidates.extend(
                sorted(glob.glob(os.path.join(rules_dir, "**", "*.md"), recursive=True))
            )

    seen: set[str] = set()
    rows: list[tuple[str, int, int, int, bool]] = []
    for path in candidates:
        if not os.path.isfile(path):
            continue
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        rel = os.path.relpath(path, display_root)
        scoped = _rule_is_path_scoped(text)
        rows.append(
            (rel, len(text), len(text.encode("utf-8")), _estimate_claude_tokens(text), scoped)
        )

    return rows


def _skill_index_text(text: str) -> str:
    """Return a SKILL.md's ``name`` followed by its folded ``description``.

    Every agent harness lists each skill's name and description in context on every
    turn, before any skill is used, so this is a skill's standing cost.

    Parameters
    ----------
    text : str
        Contents of a SKILL.md file.

    Returns
    -------
    str
        The name and the folded description, concatenated; empty without frontmatter.
    """
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---" or "---" not in lines[1:]:
        return ""
    fields: dict[str, list[str]] = {}
    key = ""
    for line in lines[1 : lines.index("---", 1)]:
        if line and not line.startswith((" ", "\t")) and ":" in line:
            key, _, value = line.partition(":")
            value = value.strip()
            fields[key] = [] if value in (">-", ">", "|", "|-") else [value]
        elif key:
            fields[key].append(line.strip())
    name = " ".join(fields.get("name", [])).strip()
    description = " ".join(part for part in fields.get("description", []) if part).strip()
    return name + description


def _scan_skill_index(skill_dirs: list[str]) -> tuple[int, int, int]:
    """Count skills and their name plus description size across directories.

    Parameters
    ----------
    skill_dirs : list[str]
        Directories holding ``<skill>/SKILL.md`` files. A skill reached twice (for
        example through a ``.claude/skills`` symlink) counts once.

    Returns
    -------
    tuple[int, int, int]
        ``(skill_count, chars, tokens)``.
    """
    import glob

    seen: set[str] = set()
    count = 0
    chars = 0
    tokens = 0
    for skill_dir in skill_dirs:
        for path in sorted(glob.glob(os.path.join(skill_dir, "*", "SKILL.md"))):
            real = os.path.realpath(path)
            if real in seen:
                continue
            seen.add(real)
            with open(path, encoding="utf-8") as fh:
                index_text = _skill_index_text(fh.read())
            count += 1
            chars += len(index_text)
            tokens += _estimate_claude_tokens(index_text)
    return count, chars, tokens


def _doubly_loaded_rules(rules_dir: str, instructions_dir: str) -> list[str]:
    """Return rules that also exist as a generated Copilot ``.instructions.md`` copy.

    Copilot CLI and VS Code Copilot read both the rule (through ``.agents/rules`` or
    ``.claude/rules``) and the copy, so each such rule loads twice there.

    Parameters
    ----------
    rules_dir : str
        Canonical rules directory (``.agents/rules``).
    instructions_dir : str
        Copilot instructions directory (``.github/instructions`` or
        ``~/.copilot/instructions``).

    Returns
    -------
    list[str]
        Sorted rule file names that have a same-stem ``.instructions.md`` copy.
    """
    if not os.path.isdir(rules_dir) or not os.path.isdir(instructions_dir):
        return []
    return sorted(
        name
        for name in os.listdir(rules_dir)
        if name.endswith(".md")
        and os.path.isfile(os.path.join(instructions_dir, f"{name[:-3]}.instructions.md"))
    )


def _print_agent_context_notes(
    label: str,
    skill_dirs: list[str],
    rules_dir: str,
    instructions_dir: str,
    prefix: str,
) -> None:
    """Print the skill-index cost and any doubly-loaded rules for one config tree.

    Prints nothing when the tree has no skills and no doubly-loaded rules.

    Parameters
    ----------
    label : str
        Tree label, for example ``"Global"``.
    skill_dirs : list[str]
        Skill directories to scan.
    rules_dir : str
        Canonical rules directory.
    instructions_dir : str
        Copilot instructions directory.
    prefix : str
        Prefix prepended to displayed rule names.
    """
    count, chars, tokens = _scan_skill_index(skill_dirs)
    if count:
        print(
            f"\n{label} skill index ({count} skills, name + description, listed every turn):"
            f"\n  {tokens:5d} tokens  {chars:6d} chars"
        )
    doubled = _doubly_loaded_rules(rules_dir, instructions_dir)
    if doubled:
        print(
            f"\n{label} rules that Copilot loads twice (rule plus generated"
            f" .instructions.md copy, {len(doubled)}):"
        )
        for name in doubled:
            print(f"  {prefix}{name}")


def _find_project_root(start: str) -> str | None:
    """Walk up from start to find a project root containing .claude/, .agents/ or .git/.

    Parameters
    ----------
    start : str
        Starting directory (usually CWD).

    Returns
    -------
    str or None
        Absolute path to the project root directory, or ``None`` if not found or
        if the discovered root equals the user home directory (to avoid
        double-counting the global tree).
    """
    home = os.path.expanduser("~")
    global_claude = os.path.realpath(os.path.join(home, ".claude"))
    current = os.path.abspath(start)
    git_root: str | None = None

    while True:
        claude_candidate = os.path.join(current, ".claude")
        has_config = (
            os.path.isdir(claude_candidate) and os.path.realpath(claude_candidate) != global_claude
        ) or os.path.isdir(os.path.join(current, ".agents"))
        if has_config:
            if current != home:
                return current
        elif os.path.isdir(os.path.join(current, ".git")) and git_root is None:
            git_root = current

        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent

    if git_root is not None and git_root != home:
        return git_root
    return None


def _print_config_block(
    label: str,
    rows: list[tuple[str, int, int, int, bool]],
    prefix: str,
) -> tuple[int, int, int]:
    """Print a formatted config block and return the always-loaded totals.

    Parameters
    ----------
    label : str
        Section header label (e.g. ``"Global (~/.claude)"``).
    rows : list[tuple[str, int, int, int, bool]]
        Rows from ``_scan_claude_config``.
    prefix : str
        Prefix prepended to each displayed path (e.g. ``"~/"`` or ``"myrepo/"``).

    Returns
    -------
    tuple[int, int, int]
        ``(always_tokens, always_chars, always_file_count)`` for the
        always-loaded rows.
    """
    always = [(r, c, b, t) for r, c, b, t, s in rows if not s]
    conditional = [(r, c, b, t) for r, c, b, t, s in rows if s]

    always_tokens = sum(t for _, _, _, t in always)
    always_chars = sum(c for _, c, _, _ in always)
    always_bytes = sum(b for _, _, b, _ in always)

    print(f"{label} ({len(always)} files):")
    for rel, _nchars, nbytes, tokens in always:
        print(f"  {tokens:5d} tokens  {nbytes:6d} B  {prefix}{rel}")
    print(f"  {'─' * 38}")
    print(f"  {always_tokens:5d} tokens  {always_bytes:6d} B  total (approx)")

    if conditional:
        cond_tokens = sum(t for _, _, _, t in conditional)
        cond_bytes = sum(b for _, _, b, _ in conditional)
        print(
            f"\nPath-scoped / conditional ({len(conditional)} files,"
            " loads only when matching files are open):"
        )
        for rel, _nchars, nbytes, tokens in conditional:
            print(f"  {tokens:5d} tokens  {nbytes:6d} B  {prefix}{rel}")
        print(f"  {'─' * 38}")
        print(f"  {cond_tokens:5d} tokens  {cond_bytes:6d} B  total (approx)")

    return always_tokens, always_chars, len(always)


def _handle_claude_ollama(args: list[str]) -> None:
    """Run Claude Code with the local Ollama model and minimal context.

    Parameters
    ----------
    args : list[str]
        Arguments forwarded to Claude Code.
    """
    import json

    model = "qwen3.5:9b-claude-32k"
    result = subprocess.run(
        ["claude", "plugin", "list", "--json"],
        capture_output=True,
        check=True,
        text=True,
    )
    plugins = {plugin["id"]: False for plugin in json.loads(result.stdout)}
    # Claude's plugin list omits built-ins, which still load under --bare.
    plugins.update(
        dict.fromkeys(
            (
                "cc-plugin-agents-md@builtin",
                "cc-plugin-privacy@builtin",
                "cc-plugin-plugin-authoring@builtin",
            ),
            False,
        )
    )
    settings = {
        "disableBundledSkills": True,
        "enabledPlugins": plugins,
        "env": {
            "ANTHROPIC_API_KEY": "",
            "ANTHROPIC_AUTH_TOKEN": "ollama",
            "ANTHROPIC_BASE_URL": "http://localhost:11434",
            "ANTHROPIC_DEFAULT_FABLE_MODEL": model,
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
            "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_MAX_CONTEXT_TOKENS": "32768",
            "DISABLE_DOCTOR_COMMAND": "1",
            "DISABLE_TELEMETRY": "1",
            "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
        },
        "model": model,
    }
    subprocess.run(
        [
            "claude",
            "--bare",
            "--disallowedTools",
            "Skill",
            "--strict-mcp-config",
            "--model",
            model,
            "--permission-mode",
            "default",
            "--settings",
            json.dumps(settings),
            *args,
        ],
        check=True,
    )


def _handle_claude_audit_tokens(args: list[str]) -> None:
    """Handle ``koopa app claude audit-tokens``.

    Parameters
    ----------
    args : list[str]
        Raw CLI arguments for this subcommand.
    """
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app claude audit-tokens",
        description=(
            "Report approximate token cost of Claude config files. "
            "Rules with 'paths:' frontmatter load conditionally (not every session). "
            "Also reports each tree's skill index (every skill's name and description, "
            "listed every turn) and rules that Copilot loads twice (a rule plus its "
            "generated .instructions.md copy); neither counts toward --max-tokens. "
            "--max-tokens gates the combined always-loaded total. "
            "Warns past 150,000 combined chars, matching Claude Code's own "
            "instruction-file limit. "
            "Token estimate: chars / 3."
        ),
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        metavar="N",
        help="exit 1 if combined always-loaded tokens exceed N",
    )
    parser.add_argument(
        "--scope",
        choices=["all", "global", "project"],
        default="all",
        help="which config trees to report (default: all)",
    )
    parser.add_argument(
        "--project-dir",
        metavar="PATH",
        help="explicit project root (overrides CWD discovery)",
    )
    parsed = parser.parse_args(args)

    from koopa.alert import alert_note, alert_success

    home = os.path.expanduser("~")
    global_claude = os.path.join(home, ".claude")

    combined_tokens = 0
    combined_chars = 0
    combined_files = 0
    printed_global = False
    printed_project = False

    # --- Global block ---
    if parsed.scope in ("all", "global"):
        global_rows = _scan_claude_config(global_claude, home)
        if not global_rows:
            alert_note("No globally-loaded Claude config files found.")
        else:
            g_tokens, g_chars, g_files = _print_config_block(
                "Global (~/.claude) config",
                global_rows,
                "~/",
            )
            combined_tokens += g_tokens
            combined_chars += g_chars
            combined_files += g_files
            printed_global = True
        _print_agent_context_notes(
            "Global",
            [os.path.join(home, ".agents", "skills"), os.path.join(global_claude, "skills")],
            os.path.join(home, ".agents", "rules"),
            os.path.join(home, ".copilot", "instructions"),
            "~/.agents/rules/",
        )

    # --- Project block ---
    if parsed.scope in ("all", "project"):
        if parsed.project_dir:
            proj_root: str | None = os.path.abspath(parsed.project_dir)
        else:
            proj_root = _find_project_root(os.getcwd())

        if proj_root is None:
            alert_note("No project .claude/ config found.")
            if parsed.scope == "project":
                return
        else:
            proj_claude = os.path.join(proj_root, ".claude")
            proj_rows = _scan_claude_config(proj_claude, proj_root)
            if not proj_rows:
                alert_note("No project .claude/ config found.")
                if parsed.scope == "project":
                    return
            else:
                basename = os.path.basename(proj_root)
                if printed_global:
                    print()
                p_tokens, p_chars, p_files = _print_config_block(
                    f"Project ({basename}) config",
                    proj_rows,
                    f"{basename}/",
                )
                combined_tokens += p_tokens
                combined_chars += p_chars
                combined_files += p_files
                printed_project = True
                _print_agent_context_notes(
                    "Project",
                    [
                        os.path.join(proj_root, ".agents", "skills"),
                        os.path.join(proj_claude, "skills"),
                    ],
                    os.path.join(proj_root, ".agents", "rules"),
                    os.path.join(proj_root, ".github", "instructions"),
                    f"{basename}/.agents/rules/",
                )

    # --- Combined footer ---
    if printed_global and printed_project:
        print(f"\n{'─' * 38}")
        print(
            f"Combined always-loaded: {combined_tokens} tokens"
            f" ({combined_chars} chars) across {combined_files} files"
        )

    # Claude Code warns, and stops loading further files, past 150,000
    # combined chars of always-loaded instructions. Surface the same signal
    # here so it can be caught before the next session start.
    claude_char_limit = 150_000
    if combined_chars > claude_char_limit:
        print(
            f"Warning: {combined_chars} combined chars exceeds Claude Code's"
            f" {claude_char_limit}-char instruction-file limit.",
            file=sys.stderr,
        )

    if parsed.max_tokens is not None and combined_tokens > parsed.max_tokens:
        print(
            f"Error: {combined_tokens} always-loaded tokens exceeds"
            f" --max-tokens {parsed.max_tokens}.",
            file=sys.stderr,
        )
        sys.exit(1)

    alert_success(
        f"claude-audit-tokens: ~{combined_tokens} always-loaded tokens"
        f" ({combined_chars} chars) across {combined_files} files."
    )


# -- conda handlers ----------------------------------------------------------


def _handle_conda_clean_cache(args: list[str]) -> None:
    from koopa.build import locate

    conda = locate("conda")
    subprocess.run([conda, "clean", "--all", "--yes"], check=True)


def _handle_conda_create_env(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app conda create-env")
    parser.add_argument("--file", default="")
    parser.add_argument("--prefix", default="")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--latest", action="store_true")
    parser.add_argument("packages", nargs="*")
    parsed = parser.parse_args(args)
    from koopa.conda import conda_create_env

    conda_create_env(
        *parsed.packages,
        prefix=parsed.prefix,
        yaml_file=parsed.file,
        force=parsed.force,
        latest=parsed.latest,
    )


def _handle_conda_remove_env(args: list[str]) -> None:
    if not args:
        print("Usage: koopa app conda remove-env <name>...", file=sys.stderr)
        sys.exit(1)
    from koopa.conda import conda_remove_env

    conda_remove_env(*args)


# -- gpg handlers ------------------------------------------------------------


def _handle_gpg_prompt(args: list[str]) -> None:
    from koopa.gpg import gpg_prompt

    gpg_prompt()


def _handle_gpg_reload(args: list[str]) -> None:
    from koopa.gpg import gpg_reload

    gpg_reload()


def _handle_gpg_restart(args: list[str]) -> None:
    from koopa.gpg import gpg_restart

    gpg_restart()


# -- ssh handlers ------------------------------------------------------------


def _handle_ssh_generate_key(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app ssh generate-key")
    parser.add_argument("--prefix", default="")
    parser.add_argument("key_names", nargs="*", default=["id_rsa"])
    parsed = parser.parse_args(args)
    from koopa.ssh import ssh_generate_key

    ssh_generate_key(*parsed.key_names, prefix=parsed.prefix)


# -- aws handlers ------------------------------------------------------------


def _handle_aws_batch_fetch_and_run(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws batch fetch-and-run",
    )
    parser.add_argument("--queue", required=True)
    parser.add_argument("--job-definition", required=True)
    parser.add_argument("--job-name", default="fetch-and-run")
    parser.add_argument("--vcpus", type=int, default=1)
    parser.add_argument("--memory", type=int, default=2048)
    parser.add_argument("--profile", default=None)
    parser.add_argument("command", nargs="*", help="command to run")
    parsed = parser.parse_args(args)
    import json

    from koopa.aws import aws_batch_fetch_and_run

    result = aws_batch_fetch_and_run(
        parsed.queue,
        parsed.job_definition,
        job_name=parsed.job_name,
        command=parsed.command or None,
        vcpus=parsed.vcpus,
        memory=parsed.memory,
        profile=parsed.profile,
    )
    print(json.dumps(result, indent=2))


def _handle_aws_batch_list_jobs(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app aws batch list-jobs")
    parser.add_argument("--queue", required=True)
    parser.add_argument("--status", default="RUNNING")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    import json

    from koopa.aws import aws_batch_list_jobs

    jobs = aws_batch_list_jobs(
        parsed.queue,
        status=parsed.status,
        profile=parsed.profile,
    )
    print(json.dumps(jobs, indent=2))


def _handle_aws_ec2_instance_id(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws ec2 instance-id",
    )
    parser.parse_args(args)
    from koopa.aws import aws_ec2_instance_id

    print(aws_ec2_instance_id())


def _handle_aws_ec2_list_running_instances(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws ec2 list-running-instances",
    )
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_ec2_list_running_instances

    instances = aws_ec2_list_running_instances(profile=parsed.profile)
    for inst in instances:
        parts = [inst["id"], inst["type"], inst["state"]]
        if inst["name"]:
            parts.append(inst["name"])
        if inst["ip"]:
            parts.append(inst["ip"])
        print("\t".join(parts))


def _handle_aws_ec2_map_instance_ids_to_names(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws ec2 map-instance-ids-to-names",
    )
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_ec2_map_instance_ids_to_names

    mapping = aws_ec2_map_instance_ids_to_names(profile=parsed.profile)
    for entry in mapping:
        name = entry.get("Name") or ""
        print(f"{entry['Id']}\t{name}")


def _handle_aws_ec2_stop(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws ec2 stop",
    )
    parser.add_argument("instance_ids", nargs="*", help="EC2 instance IDs")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_ec2_instance_id, aws_ec2_region, aws_ec2_stop

    if parsed.instance_ids or parsed.profile:
        instance_ids = parsed.instance_ids or [aws_ec2_instance_id()]
        aws_ec2_stop(instance_ids, profile=parsed.profile)
        return
    # No IDs and no profile means "stop the host I am on". Use that host's
    # own IMDS identity, not the ambient credential chain, which can point at
    # a different AWS account entirely.
    aws_ec2_stop(
        [aws_ec2_instance_id()],
        region=aws_ec2_region(),
        instance_identity=True,
    )


def _handle_aws_ecr_login_private(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws ecr login-private",
    )
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--account-id", default=None)
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_ecr_login_private

    aws_ecr_login_private(
        parsed.region,
        account_id=parsed.account_id,
        profile=parsed.profile,
    )


def _handle_aws_ecr_login_public(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws ecr login-public",
    )
    parser.add_argument("--region", default="us-east-1")
    parsed = parser.parse_args(args)
    from koopa.aws import aws_ecr_login_public

    aws_ecr_login_public(parsed.region)


def _handle_aws_s3_delete_versioned_glacier_objects(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws s3 delete-versioned-glacier-objects",
    )
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", default="")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_s3_delete_versioned_objects

    deleted = aws_s3_delete_versioned_objects(
        parsed.bucket,
        prefix=parsed.prefix,
        glacier=True,
        profile=parsed.profile,
    )
    glacier_label = "object" if deleted == 1 else "objects"
    print(f"Deleted {deleted} versioned Glacier {glacier_label}.", file=sys.stderr)


def _handle_aws_s3_delete_versioned_objects(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws s3 delete-versioned-objects",
    )
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", default="")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_s3_delete_versioned_objects

    deleted = aws_s3_delete_versioned_objects(
        parsed.bucket,
        prefix=parsed.prefix,
        glacier=False,
        profile=parsed.profile,
    )
    object_label = "object" if deleted == 1 else "objects"
    print(f"Deleted {deleted} versioned {object_label}.", file=sys.stderr)


def _handle_aws_s3_dot_clean(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws s3 dot-clean",
    )
    parser.add_argument("path", help="S3 path (e.g. s3://bucket/prefix/)")
    parser.add_argument("--dryrun", action="store_true")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_s3_dot_clean

    removed = aws_s3_dot_clean(
        parsed.path,
        dryrun=parsed.dryrun,
        profile=parsed.profile,
    )
    for key in removed:
        print(key)


def _handle_aws_s3_find(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app aws s3 find")
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", default="")
    parser.add_argument("--pattern", default="")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_s3_find

    keys = aws_s3_find(
        parsed.bucket,
        prefix=parsed.prefix,
        pattern=parsed.pattern,
        profile=parsed.profile,
    )
    for key in keys:
        print(key)


def _handle_aws_s3_list_large_files(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws s3 list-large-files",
    )
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--min-size-mb", type=float, default=100)
    parser.add_argument("--prefix", default="")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_s3_list_large_files

    files = aws_s3_list_large_files(
        parsed.bucket,
        min_size_mb=parsed.min_size_mb,
        prefix=parsed.prefix,
        profile=parsed.profile,
    )
    for key, size_mb in files:
        print(f"{size_mb:.1f} MB\t{key}")


def _handle_aws_s3_ls(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app aws s3 ls")
    parser.add_argument("path")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_s3_ls

    output = aws_s3_ls(
        parsed.path,
        recursive=parsed.recursive,
        profile=parsed.profile,
    )
    print(output, end="")


def _handle_aws_s3_mv_to_parent(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app aws s3 mv-to-parent")
    parser.add_argument("path", help="S3 path to move up")
    parser.add_argument("--dryrun", action="store_true")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_s3_mv_to_parent

    aws_s3_mv_to_parent(
        parsed.path,
        dryrun=parsed.dryrun,
        profile=parsed.profile,
    )


def _handle_aws_s3_sync(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app aws s3 sync")
    parser.add_argument("source")
    parser.add_argument("target")
    parser.add_argument("--delete", action="store_true")
    parser.add_argument("--dryrun", action="store_true")
    parser.add_argument("--exclude", action="append", default=None)
    parser.add_argument("--include", action="append", default=None)
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    from koopa.aws import aws_s3_sync

    aws_s3_sync(
        parsed.source,
        parsed.target,
        delete=parsed.delete,
        dryrun=parsed.dryrun,
        exclude=parsed.exclude,
        include=parsed.include,
        profile=parsed.profile,
    )


def _handle_aws_s3_sync_git_repo(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app aws s3 sync-git-repo",
        description="Sync a local git repo to S3, respecting .gitignore.",
    )
    parser.add_argument("source", help="local git repo directory")
    parser.add_argument("target", help="S3 destination URI")
    parser.add_argument("--delete", action="store_true")
    parser.add_argument("--dryrun", action="store_true")
    parser.add_argument("--profile", default=None)
    parsed = parser.parse_args(args)
    source = os.path.abspath(parsed.source)
    if not os.path.isdir(source):
        msg = f"Source directory not found: '{source}'."
        raise FileNotFoundError(msg)
    git = shutil.which("git")
    if git is None:
        msg = "git is not installed."
        raise RuntimeError(msg)
    # Collect ignored paths from git. Use --others --ignored --directory to get
    # directories as units (avoiding listing every file inside them).
    result = subprocess.run(
        [git, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory"],
        cwd=source,
        capture_output=True,
        text=True,
        check=True,
    )
    ignored = [line.rstrip("/") for line in result.stdout.splitlines() if line.strip()]
    from koopa.aws import aws_s3_sync

    aws_s3_sync(
        source,
        parsed.target,
        delete=parsed.delete,
        dryrun=parsed.dryrun,
        exclude=ignored or None,
        profile=parsed.profile,
    )


# -- bioconda handlers -------------------------------------------------------


def _handle_bioconda_autobump_recipe(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app bioconda autobump-recipe <recipe>",
            file=sys.stderr,
        )
        sys.exit(1)
    git = shutil.which("git")
    vim = shutil.which("vim")
    if git is None:
        msg = "git is not installed."
        raise RuntimeError(msg)
    if vim is None:
        msg = "vim is not installed."
        raise RuntimeError(msg)
    recipe = args[0]
    repo = os.path.join(os.path.expanduser("~"), "git", "github", "bioconda", "bioconda-recipes")
    if not os.path.isdir(repo):
        msg = f"Bioconda recipes repo not found: '{repo}'."
        raise FileNotFoundError(msg)
    branch = recipe.replace("-", "_")
    subprocess.run([git, "checkout", "master"], cwd=repo, check=True)
    subprocess.run([git, "fetch", "--all"], cwd=repo, check=True)
    subprocess.run([git, "pull"], cwd=repo, check=True)
    subprocess.run(
        [git, "checkout", "-B", branch, f"origin/bump/{branch}"],
        cwd=repo,
        check=True,
    )
    subprocess.run([git, "pull", "origin", "master"], cwd=repo, check=True)
    recipe_dir = os.path.join(repo, "recipes", recipe)
    os.makedirs(recipe_dir, exist_ok=True)
    meta_yaml = os.path.join(recipe_dir, "meta.yaml")
    subprocess.run([vim, meta_yaml], cwd=repo, check=True)


# -- dracula-pro handlers -----------------------------------------------------


def _handle_dracula_pro_install(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app dracula-pro install")
    parser.add_argument(
        "--zip",
        required=True,
        dest="zip_path",
        help="Path to a Dracula Pro zip downloaded from your Gumroad library.",
    )
    parser.add_argument(
        "--no-configure",
        action="store_true",
        help="Skip re-running 'koopa configure user dotfiles' after installing.",
    )
    parsed = parser.parse_args(args)

    from koopa.dracula_pro import install

    install(parsed.zip_path, configure=not parsed.no_configure)


def _handle_dracula_pro_check(_: list[str]) -> None:
    from koopa.dracula_pro import check

    check()


# -- ftp handlers ------------------------------------------------------------


def _handle_file_compress(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app file compress")
    parser.add_argument("source", help="file or directory to compress")
    parser.add_argument(
        "--output", "-o", default="", help="output archive name (default: <source>.tar.gz)"
    )
    parsed = parser.parse_args(args)
    source = os.path.abspath(parsed.source)
    if not os.path.exists(source):
        msg = f"Source not found: '{source}'."
        raise FileNotFoundError(msg)
    output = parsed.output or (os.path.basename(source.rstrip("/")) + ".tar.gz")
    tar = shutil.which("tar")
    if tar is None:
        msg = "tar is not installed."
        raise RuntimeError(msg)
    subprocess.run(
        [tar, "-czvf", output, "-C", os.path.dirname(source), os.path.basename(source)],
        check=True,
    )


def _handle_file_rename_to_lowercase_ext(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app file rename-to-lowercase-ext")
    parser.add_argument("files", nargs="+", help="file(s) to rename")
    parsed = parser.parse_args(args)
    for path in parsed.files:
        if not os.path.isfile(path):
            msg = f"File not found: '{path}'."
            raise FileNotFoundError(msg)
        root, ext = os.path.splitext(path)
        lower_ext = ext.lower()
        if lower_ext != ext:
            new_path = root + lower_ext
            os.rename(path, new_path)
            print(f"Renamed: {path} -> {new_path}")
        else:
            print(f"Already lowercase: {path}")


def _handle_file_convert_line_endings(args: list[str]) -> None:
    r"""Handle ``koopa app file convert-line-endings``.

    Converts CRLF (\\r\\n) line endings to LF (\\n) in place.
    Accepts one or more file paths as arguments.

    Parameters
    ----------
    args : list[str]
        Raw CLI arguments for this subcommand: one or more file paths
        to convert in place.
    """
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app file convert-line-endings")
    parser.add_argument("files", nargs="+", help="file(s) to convert")
    parsed = parser.parse_args(args)
    for path in parsed.files:
        with open(path, "rb") as fh:
            data = fh.read()
        converted = data.replace(b"\r\n", b"\n")
        if converted != data:
            with open(path, "wb") as fh:
                fh.write(converted)
            print(f"Converted: {path}")
        else:
            print(f"Already LF: {path}")


def _handle_ftp_mirror(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app ftp mirror")
    parser.add_argument("--host", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--dir", default="")
    parsed = parser.parse_args(args)
    wget = shutil.which("wget")
    if wget is None:
        msg = "wget is not installed."
        raise RuntimeError(msg)
    target = f"{parsed.host}/{parsed.dir}" if parsed.dir else parsed.host
    subprocess.run(
        [wget, "--ask-password", "--mirror", f"ftp://{parsed.user}@{target}/*"],
        check=True,
    )


# -- jekyll handlers ---------------------------------------------------------


def _require_koopa_bundle() -> str:
    """Resolve bundle from koopa's opt ruby. Fails if not installed.

    Returns
    -------
    str
        Absolute path to the ``bundle`` executable in koopa's opt ruby.
    """
    from koopa.prefix import opt_prefix

    ruby_opt = os.path.join(opt_prefix(), "ruby")
    if not os.path.isdir(ruby_opt):
        msg = "koopa ruby is not installed. Run: koopa install ruby"
        raise FileNotFoundError(msg)
    ruby_bin = os.path.join(os.path.realpath(ruby_opt), "bin")
    bundle = os.path.join(ruby_bin, "bundle")
    if not os.path.isfile(bundle) or not os.access(bundle, os.X_OK):
        msg = f"bundle not found in koopa ruby at '{ruby_bin}'."
        raise FileNotFoundError(msg)
    return bundle


def _handle_jekyll_serve(args: list[str]) -> None:
    bundle = _require_koopa_bundle()
    from koopa.xdg import xdg_data_home

    bundle_prefix = os.path.join(xdg_data_home(), "gem")
    prefix = args[0] if args else os.getcwd()
    prefix = os.path.realpath(prefix)
    gemfile = os.path.join(prefix, "Gemfile")
    if not os.path.isfile(gemfile):
        msg = f"Gemfile not found in '{prefix}'."
        raise FileNotFoundError(msg)
    from koopa.alert import alert

    alert(f"Serving Jekyll website in '{prefix}'.")
    subprocess.run(
        [bundle, "config", "set", "--local", "path", bundle_prefix],
        cwd=prefix,
        check=True,
    )
    lock = os.path.join(prefix, "Gemfile.lock")
    if os.path.isfile(lock):
        os.remove(lock)
    subprocess.run([bundle, "install"], cwd=prefix, check=True)
    subprocess.run([bundle, "exec", "jekyll", "serve"], cwd=prefix, check=True)
    lock = os.path.join(prefix, "Gemfile.lock")
    if os.path.isfile(lock):
        os.remove(lock)


def _handle_jekyll_deploy_to_aws(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app jekyll deploy-to-aws")
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--distribution-id", required=True)
    parser.add_argument("--profile", default=os.environ.get("AWS_PROFILE", "default"))
    parser.add_argument("--local-prefix", default=os.getcwd())
    parsed = parser.parse_args(args)
    bundle = _require_koopa_bundle()
    aws = shutil.which("aws")
    if aws is None:
        msg = "aws is not installed."
        raise RuntimeError(msg)
    from koopa.alert import alert
    from koopa.aws import aws_s3_sync
    from koopa.xdg import xdg_data_home

    prefix = os.path.realpath(parsed.local_prefix)
    bucket = parsed.bucket.rstrip("/")
    gemfile = os.path.join(prefix, "Gemfile")
    if not os.path.isfile(gemfile):
        msg = f"Gemfile not found in '{prefix}'."
        raise FileNotFoundError(msg)
    bundle_prefix = os.path.join(xdg_data_home(), "gem")
    alert(f"Deploying '{prefix}' to '{bucket}'.")
    subprocess.run(
        [bundle, "config", "set", "--local", "path", bundle_prefix],
        cwd=prefix,
        check=True,
    )
    lock = os.path.join(prefix, "Gemfile.lock")
    if os.path.isfile(lock):
        os.remove(lock)
    subprocess.run([bundle, "install"], cwd=prefix, check=True)
    subprocess.run([bundle, "exec", "jekyll", "build"], cwd=prefix, check=True)
    if os.path.isfile(lock):
        os.remove(lock)
    aws_s3_sync(
        os.path.join(prefix, "_site") + "/",
        bucket + "/",
        profile=parsed.profile,
    )
    alert(f"Invalidating CloudFront cache at '{parsed.distribution_id}'.")
    subprocess.run(
        [
            aws,
            "cloudfront",
            "create-invalidation",
            "--distribution-id",
            parsed.distribution_id,
            "--no-cli-pager",
            "--output",
            "text",
            "--paths",
            "/*",
            "--profile",
            parsed.profile,
        ],
        check=True,
    )


# -- md5sum handlers ---------------------------------------------------------


def _handle_photos_rename_with_exiftool(args: list[str]) -> None:
    import argparse
    import glob

    parser = argparse.ArgumentParser(prog="koopa app photos rename-with-exiftool")
    parser.add_argument("dir", nargs="?", default=os.getcwd())
    parsed = parser.parse_args(args)
    target = os.path.abspath(parsed.dir)
    if os.path.isfile(target):
        msg = (
            f"Expected a directory, got a file: '{target}'.\nPass the containing directory instead."
        )
        raise ValueError(msg)
    if not os.path.isdir(target):
        msg = f"Directory not found: '{target}'."
        raise FileNotFoundError(msg)
    exiftool = shutil.which("exiftool")
    if exiftool is None:
        msg = "exiftool is not installed."
        raise RuntimeError(msg)
    rename = shutil.which("rename")
    if rename is None:
        msg = "rename is not installed."
        raise RuntimeError(msg)
    # Remove macOS metadata stub files.
    for stub in glob.glob(os.path.join(target, "._*")):
        os.remove(stub)
    # Lowercase all filenames.
    subprocess.run([rename, "-f", "y/A-Z/a-z/", *glob.glob(os.path.join(target, "*"))], check=True)
    # Strip img_ prefix.
    subprocess.run([rename, "s/img_//g", *glob.glob(os.path.join(target, "*"))], check=True)
    # Rename photos by DateTimeOriginal.
    subprocess.run(
        [
            exiftool,
            "-filename<${datetimeoriginal}-$filename",
            "-d",
            "%Y%m%d-%H%M%S",
            "-ext",
            "cr2",
            "-ext",
            "dng",
            "-ext",
            "heic",
            "-ext",
            "jpg",
            target,
        ],
        check=True,
    )
    # Rename videos by CreateDate.
    subprocess.run(
        [
            exiftool,
            "-filename<${createdate}-$filename",
            "-d",
            "%Y%m%d-%H%M%S",
            "-extractEmbedded",
            "-ext",
            "mov",
            "-ext",
            "mp4",
            target,
        ],
        check=True,
    )


def _handle_md5sum_check_to_new_md5_file(args: list[str]) -> None:
    if not args:
        print(
            "Usage: koopa app md5sum check-to-new-md5-file <file>...",
            file=sys.stderr,
        )
        sys.exit(1)
    from datetime import UTC, datetime

    md5sum = shutil.which("md5sum")
    if md5sum is None:
        msg = "md5sum is not installed."
        raise RuntimeError(msg)
    dt = datetime.now(tz=UTC).strftime("%Y%m%d-%H%M%S")
    log_file = f"md5sum-{dt}.md5"
    if os.path.isfile(log_file):
        msg = f"Log file already exists: '{log_file}'."
        raise FileExistsError(msg)
    for f in args:
        if not os.path.isfile(f):
            msg = f"File not found: '{f}'."
            raise FileNotFoundError(msg)
    with open(log_file, "w") as log_fh:
        proc = subprocess.run(
            [md5sum, *args],
            capture_output=True,
            text=True,
            check=True,
        )
        output = proc.stdout
        sys.stdout.write(output)
        log_fh.write(output)


# -- wget handlers -----------------------------------------------------------


def _handle_sys_linker_info(args: list[str]) -> None:
    import argparse

    from koopa.system import is_macos

    parser = argparse.ArgumentParser(
        prog="koopa app sys linker-info",
        description="Show shared library dependencies (ldd on Linux, otool -L on macOS).",
    )
    parser.add_argument("files", nargs="+", help="binaries or libraries to inspect")
    parsed = parser.parse_args(args)
    if is_macos():
        tool = shutil.which("otool")
        if tool is None:
            msg = "otool is not installed."
            raise RuntimeError(msg)
        cmd_fn = lambda f: [tool, "-L", f]  # noqa: E731
    else:
        tool = shutil.which("ldd")
        if tool is None:
            msg = "ldd is not installed."
            raise RuntimeError(msg)
        cmd_fn = lambda f: [tool, f]  # noqa: E731
    for path in parsed.files:
        if not os.path.exists(path):
            msg = f"File not found: '{path}'."
            raise FileNotFoundError(msg)
        if len(parsed.files) > 1:
            print(f"\n{path}:")
        subprocess.run(cmd_fn(path), check=True)  # ty: ignore[no-matching-overload]


def _handle_sys_linker_check(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="koopa app sys linker-check",
        description="Audit installed apps for Mach-O linkage problems.",
    )
    parser.add_argument("apps", nargs="*", help="limit the audit to these apps")
    parsed = parser.parse_args(args)
    from koopa.linker import linker_check

    if not linker_check(parsed.apps or None):
        sys.exit(1)


def _handle_wget_recursive(args: list[str]) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="koopa app wget recursive")
    parser.add_argument("--url", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--password", required=True)
    parsed = parser.parse_args(args)
    wget = shutil.which("wget")
    if wget is None:
        msg = "wget is not installed."
        raise RuntimeError(msg)
    from datetime import UTC, datetime

    dt = datetime.now(tz=UTC).strftime("%Y%m%d-%H%M%S")
    log_file = f"wget-{dt}.log"
    subprocess.run(
        [
            wget,
            f"--output-file={log_file}",
            f"--password={parsed.password}",
            f"--user={parsed.user}",
            "--continue",
            "--debug",
            "--no-parent",
            "--recursive",
            f"{parsed.url}/*",
        ],
        check=True,
    )


# -- obsidian handlers -------------------------------------------------------


_OBSIDIAN_REGISTRY_CANDIDATES = (
    "~/Library/Application Support/obsidian/obsidian.json",
    "~/.config/obsidian/obsidian.json",
)


def _read_obsidian_registry_vault(config_path: str) -> str | None:
    """Return the open (else most recently used) vault path from an obsidian.json file.

    Parameters
    ----------
    config_path : str
        Path to the Obsidian registry JSON file.

    Returns
    -------
    str or None
        Vault path from the registry, or ``None`` if no usable vault is found.
    """
    import json

    try:
        with open(os.path.expanduser(config_path), encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError, ValueError:
        return None
    vaults = data.get("vaults") if isinstance(data, dict) else None
    if not isinstance(vaults, dict):
        return None
    entries = [entry for entry in vaults.values() if isinstance(entry, dict)]
    chosen = next((entry for entry in entries if entry.get("open") is True), None)
    if chosen is None and entries:
        chosen = max(entries, key=lambda entry: entry.get("ts") or 0)
    path = chosen.get("path") if chosen else None
    return path if isinstance(path, str) and path else None


def _resolve_obsidian_vault_dir() -> str | None:
    """Resolve the active vault from environment variables or Obsidian's registry.

    Returns
    -------
    str or None
        Resolved vault directory, or ``None`` if no vault is configured.
    """
    for variable in ("KOOPA_BUCKET", "OBSIDIAN_VAULT_DIR"):
        value = os.environ.get(variable)
        if value:
            return os.path.realpath(os.path.expanduser(value))
    for candidate in _OBSIDIAN_REGISTRY_CANDIDATES:
        path = _read_obsidian_registry_vault(candidate)
        if path is not None:
            return os.path.realpath(os.path.expanduser(path))
    return None


def _handle_obsidian_bookmark(args: list[str]) -> None:
    import argparse
    from datetime import date, datetime
    from urllib.parse import urlparse

    parser = argparse.ArgumentParser(prog="koopa app obsidian bookmark")
    parser.add_argument("url")
    parser.add_argument("--title", default=None, help="Visible link title. Defaults to the URL.")
    parser.add_argument(
        "--date",
        dest="bookmark_date",
        default=None,
        help="Bookmark date as YYYY-MM-DD. Defaults to today.",
    )
    parser.add_argument(
        "--vault-dir",
        default=None,
        help="Obsidian vault root. Defaults to the active detected vault.",
    )
    parsed = parser.parse_args(args)
    url = urlparse(parsed.url)
    if url.scheme not in {"http", "https"} or not url.netloc:
        msg = "URL must be an absolute http:// or https:// URL."
        raise ValueError(msg)
    day = (
        datetime.strptime(parsed.bookmark_date, "%Y-%m-%d").date()
        if parsed.bookmark_date
        else date.today()
    )
    vault_dir = (
        os.path.realpath(os.path.expanduser(parsed.vault_dir))
        if parsed.vault_dir
        else _resolve_obsidian_vault_dir()
    )
    if vault_dir is None:
        msg = (
            "No Obsidian vault detected. "
            "Set KOOPA_BUCKET or OBSIDIAN_VAULT_DIR, or pass --vault-dir."
        )
        raise RuntimeError(msg)
    note_path = os.path.join(vault_dir, day.strftime("%Y/%m/%d"), "bookmarks.md")
    os.makedirs(os.path.dirname(note_path), exist_ok=True)
    entry = f"- [{parsed.title or parsed.url}]({parsed.url})"
    existing = ""
    if os.path.isfile(note_path):
        with open(note_path, encoding="utf-8") as handle:
            existing = handle.read()
    if entry in existing.splitlines():
        print(f"Already present: {note_path}")
        return
    with open(note_path, "a", encoding="utf-8") as handle:
        if existing and not existing.endswith("\n"):
            handle.write("\n")
        handle.write(f"{entry}\n")
    print(f"Added: {note_path}")


# -- handler registry --------------------------------------------------------


_PYTHON_HANDLERS: dict[str, Any] = {
    # app utilities
    "bioconda-autobump-recipe": _handle_bioconda_autobump_recipe,
    "dracula-pro-check": _handle_dracula_pro_check,
    "dracula-pro-install": _handle_dracula_pro_install,
    "file-compress": _handle_file_compress,
    "file-convert-line-endings": _handle_file_convert_line_endings,
    "file-rename-to-lowercase-ext": _handle_file_rename_to_lowercase_ext,
    "ftp-mirror": _handle_ftp_mirror,
    "jekyll-deploy-to-aws": _handle_jekyll_deploy_to_aws,
    "jekyll-serve": _handle_jekyll_serve,
    "md5sum-check-to-new-md5-file": _handle_md5sum_check_to_new_md5_file,
    "obsidian-bookmark": _handle_obsidian_bookmark,
    "photos-rename-with-exiftool": _handle_photos_rename_with_exiftool,
    "wget-recursive": _handle_wget_recursive,
    "sys-linker-check": _handle_sys_linker_check,
    "sys-linker-info": _handle_sys_linker_info,
    # aws
    "aws-batch-fetch-and-run": _handle_aws_batch_fetch_and_run,
    "aws-batch-list-jobs": _handle_aws_batch_list_jobs,
    "aws-ec2-instance-id": _handle_aws_ec2_instance_id,
    "aws-ec2-list-running-instances": _handle_aws_ec2_list_running_instances,
    "aws-ec2-map-instance-ids-to-names": _handle_aws_ec2_map_instance_ids_to_names,
    "aws-ec2-stop": _handle_aws_ec2_stop,
    "aws-ecr-login-private": _handle_aws_ecr_login_private,
    "aws-ecr-login-public": _handle_aws_ecr_login_public,
    "aws-s3-delete-versioned-glacier-objects": _handle_aws_s3_delete_versioned_glacier_objects,
    "aws-s3-delete-versioned-objects": _handle_aws_s3_delete_versioned_objects,
    "aws-s3-dot-clean": _handle_aws_s3_dot_clean,
    "aws-s3-find": _handle_aws_s3_find,
    "aws-s3-list-large-files": _handle_aws_s3_list_large_files,
    "aws-s3-ls": _handle_aws_s3_ls,
    "aws-s3-mv-to-parent": _handle_aws_s3_mv_to_parent,
    "aws-s3-sync": _handle_aws_s3_sync,
    "aws-s3-sync-git-repo": _handle_aws_s3_sync_git_repo,
    # bioinformatics
    "bowtie2-align-paired-end": _handle_bowtie2_align_paired_end,
    "bowtie2-index": _handle_bowtie2_index,
    "hisat2-align-paired-end": lambda a: _handle_hisat2_align(
        a,
        mode="paired-end",
    ),
    "hisat2-align-single-end": lambda a: _handle_hisat2_align(
        a,
        mode="single-end",
    ),
    "hisat2-index": _handle_hisat2_index,
    "kallisto-index": _handle_kallisto_index,
    "kallisto-quant-paired-end": lambda a: _handle_kallisto_quant(
        a,
        mode="paired-end",
    ),
    "kallisto-quant-single-end": lambda a: _handle_kallisto_quant(
        a,
        mode="single-end",
    ),
    "miso-index": _handle_miso_index,
    "rnaeditingindexer": _handle_rnaeditingindexer,
    "rsem-index": _handle_rsem_index,
    "rsem-quant-bam": _handle_rsem_quant_bam,
    "salmon-detect-fastq-library-type": _handle_salmon_detect_fastq_library_type,
    "salmon-index": _handle_salmon_index,
    "salmon-quant-bam": lambda a: _handle_salmon_quant(a, mode="bam"),
    "salmon-quant-paired-end": lambda a: _handle_salmon_quant(
        a,
        mode="paired-end",
    ),
    "salmon-quant-single-end": lambda a: _handle_salmon_quant(
        a,
        mode="single-end",
    ),
    "star-align-paired-end": lambda a: _handle_star_align(
        a,
        mode="paired-end",
    ),
    "star-align-single-end": lambda a: _handle_star_align(
        a,
        mode="single-end",
    ),
    "star-index": _handle_star_index,
    # brew
    "brew-cleanup": _handle_brew_cleanup,
    "brew-dump-brewfile": _handle_brew_dump_brewfile,
    "brew-disabled-casks": _handle_brew_disabled_casks,
    "brew-fix-completion-dirs": _handle_brew_fix_completion_dirs,
    "brew-install-bundle": _handle_brew_install_bundle,
    "brew-outdated": _handle_brew_outdated,
    "brew-reset-core-repo": _handle_brew_reset_core_repo,
    "brew-reset-permissions": _handle_brew_reset_permissions,
    "brew-uninstall-all-brews": _handle_brew_uninstall_all_brews,
    "brew-upgrade": _handle_brew_upgrade,
    "brew-version": _handle_brew_version,
    # claude
    "claude-archive-plans": lambda a: _handle_archive_plans(a, "claude", "Claude Code"),
    "copilot-archive-plans": lambda a: _handle_archive_plans(a, "copilot", "GitHub Copilot CLI"),
    "claude-audit-tokens": _handle_claude_audit_tokens,
    "claude-ollama": _handle_claude_ollama,
    # code
    "code-audit-settings": _handle_code_audit_settings,
    # conda
    "conda-clean-cache": _handle_conda_clean_cache,
    "conda-create-env": _handle_conda_create_env,
    "conda-remove-env": _handle_conda_remove_env,
    # current
    "current-aws-cli-version": _handle_current_no_args(
        "current_aws_cli_version",
    ),
    "current-bioconductor-version": _handle_current_no_args(
        "current_bioconductor_version",
    ),
    "current-conda-package-version": _handle_current_one_arg(
        "current_conda_package_version",
        "name",
    ),
    "current-ensembl-version": _handle_current_no_args(
        "current_ensembl_version",
    ),
    "current-flybase-version": _handle_current_no_args(
        "current_flybase_version",
    ),
    "current-gencode-version": _handle_current_optional_arg(
        "current_gencode_version",
    ),
    "current-git-version": _handle_current_no_args(
        "current_git_version",
    ),
    "current-github-release-version": _handle_current_one_arg(
        "current_github_release_version",
        "repo",
    ),
    "current-github-tag-version": _handle_current_one_arg(
        "current_github_tag_version",
        "repo",
    ),
    "current-gnu-ftp-version": _handle_current_one_arg(
        "current_gnu_ftp_version",
        "name",
    ),
    "current-google-cloud-sdk-version": _handle_current_no_args(
        "current_google_cloud_sdk_version",
    ),
    "current-latch-version": _handle_current_no_args(
        "current_latch_version",
    ),
    "current-pypi-package-version": _handle_current_one_arg(
        "current_pypi_package_version",
        "name",
    ),
    "current-python-version": _handle_current_no_args(
        "current_python_version",
    ),
    "current-refseq-version": _handle_current_no_args(
        "current_refseq_version",
    ),
    "current-wormbase-version": _handle_current_no_args(
        "current_wormbase_version",
    ),
    # docker
    "docker-build": _handle_docker_build,
    "docker-build-all-tags": _handle_docker_build_all_tags,
    "docker-prune-all-images": _handle_docker_prune_all_images,
    "docker-prune-old-images": _handle_docker_prune_old_images,
    "docker-remove": _handle_docker_remove,
    "docker-run": _handle_docker_run,
    # git
    "git-pull": _handle_git_pull,
    "git-push-submodules": _handle_git_push_submodules,
    "git-rename-master-to-main": _handle_git_rename_master_to_main,
    "git-reset": _handle_git_reset,
    "git-reset-fork-to-upstream": _handle_git_reset_fork_to_upstream,
    "git-rm-submodule": _handle_git_rm_submodule,
    "git-rm-untracked": _handle_git_rm_untracked,
    # gpg
    "gpg-prompt": _handle_gpg_prompt,
    "gpg-reload": _handle_gpg_reload,
    "gpg-restart": _handle_gpg_restart,
    # python
    "python-publish": _handle_python_publish,
    "python-publish-docs": _handle_python_publish_docs,
    "python-reindex": _handle_python_reindex,
    "python-sync-docs-theme": _handle_python_sync_docs_theme,
    # r
    "r-archive": _handle_r_archive,
    "r-bioconda-check": _handle_r_bioconda_check,
    "r-clean-orphan-binaries": _handle_r_clean_orphan_binaries,
    "r-check": _handle_r_check,
    "r-configure-environ": _handle_r_configure_environ,
    "r-configure-java": _handle_r_configure_java,
    "r-configure-ldpaths": _handle_r_configure_ldpaths,
    "r-configure-makevars": _handle_r_configure_makevars,
    "r-copy-files-into-etc": _handle_r_copy_files_into_etc,
    "r-deploy": _handle_r_deploy,
    "r-gfortran-libs": _handle_r_gfortran_libs,
    "r-install-packages-in-site-library": _handle_r_install_packages,
    "r-package-version": _handle_r_package_version,
    "r-paste-to-vector": _handle_r_paste_to_vector,
    "r-publish": _handle_r_publish,
    "r-publish-docs": _handle_r_publish_docs,
    "r-publish-from-github": _handle_r_publish_from_github,
    "r-reindex": _handle_r_reindex,
    "r-remove-packages-in-system-library": _handle_r_remove_packages,
    "r-script": _handle_r_script,
    "r-shiny-run-app": _handle_r_shiny_run_app,
    "r-system-packages-non-base": _handle_r_system_packages_non_base,
    "r-version": _handle_r_version,
    # sra
    "sra-download-accession-list": _handle_sra_download_accession_list,
    "sra-download-run-info-table": _handle_sra_download_run_info_table,
    "sra-fastq-dump": _handle_sra_fastq_dump,
    "sra-prefetch": _handle_sra_prefetch,
    # ssh
    "ssh-generate-key": _handle_ssh_generate_key,
}


def handle_app(remainder: list[str]) -> None:
    """Dispatch ``koopa app ...`` commands.

    Parameters
    ----------
    remainder : list[str]
        CLI tokens after ``koopa app``, resolved against the dispatch
        tree to find and invoke the matching handler.
    """
    if not remainder:
        print("Error: no app command specified.", file=sys.stderr)
        sys.exit(1)
    key, args = _resolve_tree(remainder)
    handler = _PYTHON_HANDLERS.get(key)
    if handler is None:
        print(f"Error: unknown app command '{key}'.", file=sys.stderr)
        sys.exit(1)
    handler(args)

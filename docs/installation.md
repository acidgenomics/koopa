# Installation

## Requirements

- Linux (x86_64 or arm64) or macOS (Apple Silicon / arm64 only). Intel Macs (x86_64)
  are no longer supported. On Windows, consider using
  [Ubuntu for WSL](https://ubuntu.com/wsl/). [BusyBox](https://busybox.net/) is
  not supported.
- [POSIX](https://en.wikipedia.org/wiki/POSIX)-compliant login shell (bash, zsh,
  dash, ksh93), fish, elvish, nushell, or powershell. csh and tcsh have minimal
  support (`PATH` and environment variables only).
- [Python](https://www.python.org/) 3.15, which will be bootstrap installed into
  `~/.local/share/koopa-bootstrap` automatically when necessary.
- Core utilities: `curl`, `git`, `grep`, `mkdir`, `mktemp`, `rm`, `sed`, `tar`.

### macOS

Xcode Command Line Tools are required.

```sh
xcode-select --install
```

The command line tools will install into `/Library/Developer/CommandLineTools`.

### Debian / Ubuntu

```sh
if [ "$(id -u)" -eq 0 ]
then
    apt-get update
    apt-get --quiet --yes install sudo
fi
sudo apt-get update
sudo apt-get \
    --no-install-recommends \
    --quiet \
    --yes \
    install \
        bash \
        build-essential \
        ca-certificates \
        coreutils \
        curl \
        findutils \
        git \
        locales \
        lsb-release \
        procps \
        python3 \
        unzip
```

### Fedora / RHEL

```sh
if [ "$(id -u)" -eq 0 ]
then
    dnf -y install sudo
fi
sudo dnf -y install \
    automake \
    bash \
    coreutils \
    curl \
    findutils \
    gcc \
    git \
    make \
    procps \
    python3 \
    unzip
```

## Install koopa

### Default: Git-managed installation

The install script will prompt to determine whether you want a shared install
for all users, or for the current local user only. It will also ask about
dotfile configuration and whether your shell profile configuration file should
be modified.

```sh
sh -c "$(curl -LSs https://koopa.acidgenomics.com/install)"
```

Alternatively, download the install script as a temporary file and then execute.

```sh
install="$(mktemp)"
curl -LSs -o "$install" https://koopa.acidgenomics.com/install
chmod +x "$install"
"$install"
```

Here's how to install koopa non-interactively, which is intended primarily for
building [Docker](https://www.docker.com/) images.

```sh
curl -LSs https://koopa.acidgenomics.com/install \
    | sh -s -- --non-interactive
```

### Experimental fallback: stable release without GitHub

When GitHub is inaccessible, or a stable archive is preferred, install the
latest release directly from koopa.acidgenomics.com:

```sh
curl -fsSL https://koopa.acidgenomics.com/install-release | sh
```

To select a specific published release initially, replace `vX.Y.Z` with its tag:

```sh
curl -fsSL https://koopa.acidgenomics.com/install-release | sh -s -- --version vX.Y.Z
```

The installer verifies the archive against the published SHA-256 checksum and
builds bootstrap Python from source. `koopa update koopa` then
updates the installation to the latest stable release from the same domain.
It preserves installed apps and refuses to overwrite locally modified release
files or unmanaged files. An existing Git-managed installation continues to
update through Git as before.

The release archive and bootstrap sources do not require GitHub, but individual
apps and Python extras may need other network access or a configured mirror.
The checksum detects corruption; it is not an independent signature.

For each new stable release, after its tag is merged into `main`, run
`koopa develop publish-release vX.Y.Z` from the release checkout. This publishes
immutable versioned archives and advances the stable channel. Before publishing,
ensure the bootstrap source versions in that tag are mirrored under `/src/` on
the domain.

## Managing bootstrap Python

Bootstrap requires the `user` scope:

- `koopa install user bootstrap` installs missing or outdated bootstrap Python.
- `koopa reinstall user bootstrap` forces a rebuild even when current.
- `koopa uninstall user bootstrap` removes an unused, user-owned bootstrap
  from the standard prefix after confirmation (`--yes` without a terminal).
  Removal is refused if the running Python or koopa's virtual environment
  depends on it.

After a build, koopa restarts on the rebuilt interpreter and refreshes its
virtual environment if necessary. It does not pull koopa or update other apps.
Use `--verbose` to stream installer output.

Run bootstrap separately from other app names and without `--all`. Like other
installation commands, it must run from a human terminal, not a coding agent.

## Testing Python versions

Koopa's runtime is pinned in `.python-version`. Its update path also needs to
run on the outgoing Python version. From a koopa checkout with the pinned
interpreter and koopa's `pytest` app installed, run:

```sh
PYTHONPATH="$(opt/pytest/libexec/bin/python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')" \
    "bin/python$(cat .python-version)" -W default -m pytest lang/python/tests/ -n 4 \
    -k 'not test_lig_bash_pre_uses_running_shell_for_login_argv0'
```

This reuses the installed pytest packages without changing the project's venv.
Because these packages were installed for another interpreter, native extensions
or plugins may be incompatible with the target Python. Run the tests on the
outgoing interpreter too. The excluded Lig PTY cases run separately from the
normal quality gate.

### Reviewing the default interpreter

Use the native-platform wheel audit to review apps that depend on the generic
`python` alias. Run it separately with the target and outgoing interpreters:

```sh
koopa develop audit-python --python python3.15 --output python315.json
koopa develop audit-python --python python3.14 --output python314.json
```

The report records the registry and audit-source hashes, interpreter and pip
versions, platform, requirements, and resolved distribution versions and
SHA-256 hashes. `--app name` limits a review; it does not produce a complete
inventory. The command uses public PyPI and a clean pip configuration, not the
configured index or the installer's two-phase dependency cooldown. Source
builds, custom installers, and platform-conditional dependencies need separate
review. A resolved wheel is not a successful build or runtime test, and a
failed solve alone does not establish incompatibility. Gseapy, Playwright and
Pyright also receive a wheel check, but their custom installer steps remain
marked for manual review.

On macOS, the same standalone audit can run in optional Docker Linux containers.
Copy only the registry and audit source into a Docker-shared directory:

```sh
audit_dir="$HOME/koopa-python-review"
mkdir -p "$audit_dir"
cp etc/koopa/app.json "${audit_dir}/app.json"
cp lang/python/src/koopa/python_audit.py "${audit_dir}/audit.py"
docker run --rm --platform linux/arm64 --read-only \
    --tmpfs /tmp:rw,nosuid,size=1g \
    --mount "type=bind,src=$audit_dir,dst=/input,readonly" \
    python:3.15.3-slim python /input/audit.py \
    --registry /input/app.json --output - > "${audit_dir}/linux-arm64-315.json"
```

Repeat with `linux/amd64` and with the baseline Python image. Record the image
digests alongside the reports; amd64 may run under emulation on an arm64 Mac.
Use pinned, trusted images, and do not mount credentials or the host checkout.
Native Linux runners are preferable for hardware-specific validation.

Replay on the same platform, interpreter, pip version and audit source with
`koopa develop audit-python --python python3.15 --replay python315.json`.
Replay resolves again and downloads captured wheels to temporary storage to
verify their hashes; unavailable or changed artifacts fail verification. It
reports an incomplete review when any app is manual or inconclusive, or when
`--app` was used. Keep the saved registry snapshot for replay if the registry
subsequently changes, using `--registry` to select it.

### Preparing a runtime upgrade

After adding and installing the next Python minor in the app registry and
validating compatibility, run `koopa develop bump-python-runtime 3.16` (with
the intended minor). It updates the runtime pin, bootstrap source and uv pins,
bootstrap revision, classifier, installation requirements and local `uv.lock`.
It does not change the generic `python` alias, compatibility floor, type-checker
targets, live bootstrap or virtual environment. The command requires the
bootstrap uv cooldown to have elapsed and rolls back its file edits if locking
fails.

Review the changes, run the tests on both interpreters and the quality gate,
and ensure the bootstrap source tarball is mirrored before release. Upgrade a
host through its normal `koopa update` flow after the change is published.

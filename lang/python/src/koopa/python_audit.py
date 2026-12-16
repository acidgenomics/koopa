"""Conservative, native-platform Python wheel compatibility review."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_INDEX = "https://pypi.org/simple/"
_FIELDS = ("dependencies", "build_dependencies", "soft_dependencies")
_REQUIREMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*(?:\[[A-Za-z0-9_,.-]+\])?$")
_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.!+-]*$")
_HASH = re.compile(r"^[a-f0-9]{64}$")


def _contains_python(value: object) -> bool:
    if isinstance(value, list):
        return "python" in value
    if isinstance(value, dict):
        return any(_contains_python(part) for part in value.values())
    return False


def _platform() -> str:
    machines = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64"}
    systems = {"Darwin": "macos", "Linux": "linux"}
    system, machine = platform.system(), platform.machine()
    if system not in systems or machine not in machines:
        raise RuntimeError(f"Unsupported audit platform: {system}/{machine}.")
    result = f"{systems[system]}-{machines[machine]}"
    if result not in {"macos-arm64", "linux-arm64", "linux-amd64"}:
        raise RuntimeError(f"Unsupported audit platform: {result}.")
    return result


def _pip_env() -> dict[str, str]:
    env: dict[str, str] = {"PATH": os.defpath, "HOME": os.devnull, "PIP_CONFIG_FILE": os.devnull}
    if "TMPDIR" in os.environ:
        env["TMPDIR"] = os.environ["TMPDIR"]
    return env


def _pip(python: str, args: list[str], *, timeout: int = 180) -> str:
    command = [
        python,
        "-B",
        "-m",
        "pip",
        "--isolated",
        *args,
        "--disable-pip-version-check",
        "--no-input",
        "--no-cache-dir",
    ]
    try:
        result = subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=timeout, env=_pip_env()
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("pip timed out; the wheel resolution is inconclusive.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr or ""
        lower = stderr.lower()
        if any(text in lower for text in ("retrying", "connection error", "timed out")):
            reason = "network error"
        elif "resolutionimpossible" in lower:
            reason = "dependency conflict"
        elif "no matching distribution found" in lower:
            reason = "no matching wheel or dependency"
            match = re.search(
                r"Could not find a version that satisfies the requirement "
                r"([A-Za-z0-9][A-Za-z0-9_.-]*)",
                stderr,
                re.IGNORECASE,
            )
            if match:
                reason += f" ({match.group(1)})"
        else:
            reason = "pip error"
        raise RuntimeError(f"pip reported {reason} (exit {exc.returncode}).") from exc
    return result.stdout


def _identity(python: str) -> dict[str, str]:
    command = [
        python,
        "-B",
        "-I",
        "-c",
        "import json,platform; print(json.dumps([platform.python_version(),"
        "platform.system(),platform.machine()]))",
    ]
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)
        version, system, machine = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Cannot identify the selected Python interpreter.") from exc
    if system != platform.system() or machine != platform.machine():
        raise RuntimeError("The selected interpreter does not match the native audit platform.")
    pip_version = _pip(python, ["--version"]).strip()
    return {"python": version, "pip": pip_version.split(" from ", 1)[0]}


def _requirements(name: str, entry: dict[str, Any], platform_id: str) -> list[str] | None:
    args = entry.get("installer_args", {})
    if not isinstance(args, dict):
        return None
    package = args.get("pip_name") or args.get("egg_name") or args.get("name") or name
    version = entry.get("version_overrides", {}).get(platform_id, entry.get("version", ""))
    extras = args.get("extra_packages", [])
    if (
        not isinstance(package, str)
        or not _REQUIREMENT.fullmatch(package)
        or not isinstance(version, str)
        or not _VERSION.fullmatch(version)
        or not isinstance(extras, list)
        or any(not isinstance(item, str) or not _REQUIREMENT.fullmatch(item) for item in extras)
    ):
        return None
    return [f"{package}=={version}", *extras]


def _inventory(data: dict[str, Any], platform_id: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for name, entry in sorted(data.items()):
        if not isinstance(entry, dict) or entry.get("removed"):
            continue
        fields = [field for field in _FIELDS if _contains_python(entry.get(field, []))]
        if not fields:
            continue
        item: dict[str, Any] = {"app": name, "dependency_fields": fields}
        installer = entry.get("installer")
        # These dedicated installers use the shared pip helper and do extra work.
        dedicated_pip = name == "gseapy" or installer == "playwright"
        manual_installer = dedicated_pip or name == "pyright"
        if entry.get("supported", {}).get(platform_id) is False:
            item["status"] = "unsupported-platform"
        elif installer != "python-package" and not dedicated_pip:
            item["status"] = "manual-installer"
        else:
            args = entry.get("installer_args", {})
            if dedicated_pip and (
                not isinstance(args, dict)
                or set(args) - ({"extra_packages"} if installer == "playwright" else set())
            ):
                requirements = None
            else:
                requirements = _requirements(name, entry, platform_id)
            if requirements is None:
                item["status"] = "unsupported-requirements"
            else:
                item["requirements"] = requirements
                item["source_build_requested"] = bool(
                    args.get("no_binary") or args.get("build_env")
                )
                if manual_installer:
                    item["manual_installer"] = True
                item["status"] = "pending"
        entries.append(item)
    return entries


def _resolve(python: str, requirements: list[str]) -> list[dict[str, str]]:
    output = _pip(
        python,
        [
            "install",
            "--dry-run",
            "--ignore-installed",
            "--only-binary=:all:",
            "--index-url",
            _INDEX,
            "--report",
            "-",
            "--quiet",
            *requirements,
        ],
    )
    try:
        data = json.loads(output)
        distributions = [
            {
                "name": item["metadata"]["name"],
                "version": item["metadata"]["version"],
                "sha256": item["download_info"]["archive_info"]["hashes"]["sha256"],
            }
            for item in data["install"]
        ]
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("pip returned an invalid or unhashed report.") from exc
    if not distributions:
        raise RuntimeError("pip returned an empty installation report.")
    for item in distributions:
        if (
            not _REQUIREMENT.fullmatch(item["name"])
            or "[" in item["name"]
            or not _VERSION.fullmatch(item["version"])
            or not _HASH.fullmatch(item["sha256"])
        ):
            raise RuntimeError("pip returned an invalid distribution or hash.")
    return sorted(distributions, key=lambda item: (item["name"].lower(), item["version"]))


def _audit(registry: Path, python: str, apps: list[str]) -> dict[str, Any]:
    raw = registry.read_bytes()
    data = json.loads(raw)
    platform_id = _platform()
    identity = _identity(python)
    entries = _inventory(data, platform_id)
    if apps:
        missing = sorted(set(apps) - {entry["app"] for entry in entries})
        if missing:
            raise ValueError(f"Apps are not in the generic Python inventory: {', '.join(missing)}.")
        entries = [entry for entry in entries if entry["app"] in apps]

    def review(item: dict[str, Any]) -> dict[str, Any]:
        if item["status"] != "pending":
            return item
        print(f"Reviewing {item['app']}...", file=sys.stderr)
        try:
            item["artifacts"] = _resolve(python, item["requirements"])
        except OSError:
            item["status"] = "resolution-inconclusive"
            item["reason"] = "Python or pip could not be started."
        except RuntimeError as exc:
            item["status"] = "resolution-inconclusive"
            item["reason"] = str(exc)
        else:
            item["status"] = (
                "wheel-resolved-manual-installer"
                if item.get("manual_installer")
                else "wheel-resolved"
            )
        return item

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        entries = list(executor.map(review, entries))
    return {
        "schema": 1,
        "registry_sha256": hashlib.sha256(raw).hexdigest(),
        "audit_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "platform": platform_id,
        "interpreter": identity,
        "index": _INDEX,
        "cutoff": None,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "complete_inventory": not apps,
        "promotion_ready": False,
        "limitations": [
            "Wheel-only resolution does not validate installation, builds or runtime behavior.",
            "The public PyPI index is used; configured indexes and cooldown are ignored.",
            "Installer-specific behavior and conditional dependency branches require review.",
        ],
        "results": entries,
    }


def _verify_artifacts(python: str, artifacts: list[dict[str, str]]) -> None:
    for item in artifacts:
        name, version, expected = item["name"], item["version"], item["sha256"]
        if (
            not _REQUIREMENT.fullmatch(name)
            or "[" in name
            or not _VERSION.fullmatch(version)
            or not _HASH.fullmatch(expected)
        ):
            raise ValueError("Invalid artifact in audit report.")
        with tempfile.TemporaryDirectory(prefix="koopa-python-audit-") as directory:
            _pip(
                python,
                [
                    "download",
                    "--no-deps",
                    "--only-binary=:all:",
                    "--index-url",
                    _INDEX,
                    "--dest",
                    directory,
                    "--quiet",
                    f"{name}=={version}",
                ],
            )
            files = list(Path(directory).iterdir())
            if len(files) != 1 or not files[0].is_file():
                raise RuntimeError(f"Expected one wheel for {name}=={version}.")
            with files[0].open("rb") as file:
                digest = hashlib.file_digest(file, "sha256").hexdigest()
            if digest != expected:
                raise RuntimeError(f"Artifact hash mismatch for {name}=={version}.")


def _replay(report: dict[str, Any], registry: Path, python: str) -> None:
    raw = registry.read_bytes()
    if (
        report.get("schema") != 1
        or report.get("index") != _INDEX
        or report.get("platform") != _platform()
        or report.get("registry_sha256") != hashlib.sha256(raw).hexdigest()
        or report.get("audit_sha256") != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        or report.get("interpreter") != _identity(python)
    ):
        raise RuntimeError("Audit inputs no longer match the captured report.")
    entries = report.get("results")
    if not isinstance(entries, list):
        raise ValueError("Invalid audit report.")
    inventory = {item["app"]: item for item in _inventory(json.loads(raw), _platform())}
    seen: set[str] = set()
    verified: set[tuple[str, str, str]] = set()
    incomplete = False
    for item in entries:
        if not isinstance(item, dict) or item.get("app") not in inventory:
            raise ValueError("Audit report contains an unexpected app.")
        name = item["app"]
        if name in seen:
            raise ValueError("Audit report contains a duplicate app.")
        seen.add(name)
        expected = inventory[name]
        for field in (
            "requirements",
            "dependency_fields",
            "source_build_requested",
            "manual_installer",
        ):
            if item.get(field) != expected.get(field):
                raise ValueError(f"Audit inputs changed for {name}.")
        if expected["status"] != "pending" and item.get("status") != expected["status"]:
            raise ValueError(f"Invalid audit status for {name}.")
        resolved_status = (
            "wheel-resolved-manual-installer"
            if expected.get("manual_installer")
            else "wheel-resolved"
        )
        if expected["status"] == "pending" and item.get("status") not in (
            resolved_status,
            "resolution-inconclusive",
        ):
            raise ValueError(f"Invalid audit status for {name}.")
        if item.get("status") != resolved_status:
            incomplete = True
            continue
        if expected.get("manual_installer"):
            incomplete = True
        print(f"Replaying {name}...", file=sys.stderr)
        requirements, artifacts = item["requirements"], item["artifacts"]
        if _resolve(python, requirements) != artifacts:
            raise RuntimeError(f"Resolution changed for {item['app']}.")
        for artifact in artifacts:
            key = (artifact["name"], artifact["version"], artifact["sha256"])
            if key not in verified:
                _verify_artifacts(python, [artifact])
                verified.add(key)
    if incomplete or not report.get("complete_inventory") or seen != set(inventory):
        raise RuntimeError("Replay verified available wheels, but the review remains incomplete.")


def _main(args: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, help="path to the app.json registry snapshot")
    parser.add_argument("--python", default=sys.executable, help="native Python interpreter")
    parser.add_argument("--output", help="write JSON here, or '-' for stdout")
    parser.add_argument("--app", action="append", default=[], help="limit the review to one app")
    parser.add_argument("--replay", help="verify a previously captured report")
    parsed = parser.parse_args(args)
    if bool(parsed.output) == bool(parsed.replay):
        parser.error("specify exactly one of --output or --replay")
    if parsed.replay and parsed.app:
        parser.error("--app cannot be used with --replay")
    python = shutil.which(parsed.python)
    if python is None:
        raise FileNotFoundError(f"Python interpreter not found: {parsed.python!r}.")
    registry = Path(parsed.registry)
    if parsed.replay:
        report = json.loads(Path(parsed.replay).read_text())
        _replay(report, registry, python)
        print("Captured wheels verified; build and runtime compatibility remain unverified.")
        return
    report = _audit(registry, python, parsed.app)
    text = json.dumps(report, indent=2) + "\n"
    if parsed.output == "-":
        print(text, end="")
    else:
        Path(parsed.output).write_text(text)


if __name__ == "__main__":
    _main()

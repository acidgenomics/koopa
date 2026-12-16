"""Tests for the native Python wheel audit."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest
from koopa import python_audit


def test_pip_ignores_user_configuration_and_preserves_tempdir(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dry-runs avoid user pip credentials and do not write bytecode."""
    monkeypatch.setenv("PIP_INDEX_URL", "https://example.invalid/private")
    monkeypatch.setenv("TMPDIR", "/safe/scratch")
    calls: list[dict] = []

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append({"command": command, **kwargs})
        return subprocess.CompletedProcess(command, 0, stdout="ok")

    monkeypatch.setattr(python_audit.subprocess, "run", run)
    assert python_audit._pip("/python", ["--version"]) == "ok"
    assert calls[0]["command"][:4] == ["/python", "-B", "-m", "pip"]
    assert "PIP_INDEX_URL" not in calls[0]["env"]
    assert calls[0]["env"]["TMPDIR"] == "/safe/scratch"


@pytest.fixture
def registry(tmp_path: Path) -> Path:
    """Create a small registry with a generic app and a manual build dependency."""
    data = {
        "example": {
            "installer": "python-package",
            "dependencies": {"noarch": ["python"]},
            "version": "1.2",
            "installer_args": {"pip_name": "example[cli]", "extra_packages": ["extra"]},
        },
        "builder": {"build_dependencies": ["python"], "version": "1"},
        "pinned": {"dependencies": ["python3.14"], "version": "1"},
    }
    path = tmp_path / "app.json"
    path.write_text(json.dumps(data))
    return path


def test_inventory_includes_conditional_and_build_dependencies(registry: Path) -> None:
    """The review inventories potentially affected apps without losing extras."""
    entries = python_audit._inventory(json.loads(registry.read_text()), "linux-arm64")
    assert [entry["app"] for entry in entries] == ["builder", "example"]
    assert entries[0]["status"] == "manual-installer"
    assert entries[0]["dependency_fields"] == ["build_dependencies"]
    assert entries[1]["requirements"] == ["example[cli]==1.2", "extra"]


def test_inventory_rejects_sensitive_or_unsupported_requirements(registry: Path) -> None:
    """Direct URLs and credentials never enter a report or pip command."""
    data = json.loads(registry.read_text())
    data["example"]["installer_args"]["pip_name"] = "https://example.invalid/package.whl"
    entry = python_audit._inventory(data, "linux-arm64")[1]
    assert entry["status"] == "unsupported-requirements"
    assert "requirements" not in entry


def test_dedicated_pip_installers_still_require_manual_review() -> None:
    """Resolve shared pip installers without treating their extra work as verified."""
    data = {
        "gseapy": {"dependencies": ["python"], "version": "1.0"},
        "playwright": {
            "dependencies": ["python"],
            "installer": "playwright",
            "installer_args": {"extra_packages": ["extra"]},
            "version": "2.0",
        },
        "pyright": {"dependencies": ["python"], "installer": "python-package", "version": "3.0"},
    }
    entries = python_audit._inventory(data, "linux-arm64")
    assert [item["requirements"] for item in entries] == [
        ["gseapy==1.0"],
        ["playwright==2.0", "extra"],
        ["pyright==3.0"],
    ]
    assert all(item["manual_installer"] for item in entries)


def test_pip_error_identifies_missing_distribution_without_leaking_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Save a safe distribution name, not pip's potentially sensitive diagnostics."""
    stderr = (
        "ERROR: Could not find a version that satisfies the requirement h5py>=3.12 "
        "(from https://example.invalid/private)\nERROR: No matching distribution found for h5py"
    )

    def fail(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.CalledProcessError(1, command, stderr=stderr)

    monkeypatch.setattr(python_audit.subprocess, "run", fail)
    with pytest.raises(RuntimeError, match=r"no matching wheel or dependency \(h5py\)") as exc:
        python_audit._pip("/python", ["install"])
    assert "example.invalid" not in str(exc.value)


def test_audit_marks_failed_and_unreviewed_cases_inconclusive(
    registry: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pip error is visible and never becomes a compatibility pass."""
    monkeypatch.setattr(python_audit, "_platform", lambda: "linux-arm64")
    monkeypatch.setattr(python_audit, "_identity", lambda _: {"python": "3.15.3", "pip": "pip 26"})

    def fail(_python: str, _requirements: list[str]) -> list[dict[str, str]]:
        raise RuntimeError("pip failed or timed out; inspect the index and retry.")

    monkeypatch.setattr(python_audit, "_resolve", fail)
    report = python_audit._audit(registry, "python", [])
    assert report["promotion_ready"] is False
    assert report["complete_inventory"] is True
    assert report["results"][0]["status"] == "manual-installer"
    assert report["results"][1]["status"] == "resolution-inconclusive"
    assert "pip failed" in report["results"][1]["reason"]


def test_resolve_records_hashes_and_rejects_missing_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only wheel reports containing a SHA-256 digest are accepted."""
    report = {
        "install": [
            {
                "metadata": {"name": "example", "version": "1.2"},
                "download_info": {"archive_info": {"hashes": {"sha256": "a" * 64}}},
            }
        ]
    }
    monkeypatch.setattr(python_audit, "_pip", lambda *_args, **_kwargs: json.dumps(report))
    assert python_audit._resolve("python", ["example==1.2"]) == [
        {"name": "example", "version": "1.2", "sha256": "a" * 64}
    ]
    del report["install"][0]["download_info"]["archive_info"]["hashes"]["sha256"]
    with pytest.raises(RuntimeError, match="unhashed"):
        python_audit._resolve("python", ["example==1.2"])


def test_replay_rejects_changed_inputs_and_tampered_requirements(
    registry: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Replay checks registry identity and never executes report-supplied arguments."""
    monkeypatch.setattr(python_audit, "_platform", lambda: "linux-arm64")
    monkeypatch.setattr(python_audit, "_identity", lambda _: {"python": "3.15.3", "pip": "pip 26"})
    monkeypatch.setattr(
        python_audit,
        "_resolve",
        lambda *_args: [{"name": "example", "version": "1.2", "sha256": "a" * 64}],
    )
    report = python_audit._audit(registry, "python", ["example"])
    report["results"][0]["requirements"] = ["--extra-index-url", "https://example.invalid"]
    with pytest.raises(ValueError, match="inputs changed"):
        python_audit._replay(report, registry, "python")
    registry.write_text("{}")
    with pytest.raises(RuntimeError, match="inputs no longer match"):
        python_audit._replay(report, registry, "python")


def test_verify_artifacts_detects_changed_wheel(monkeypatch: pytest.MonkeyPatch) -> None:
    """An available wheel with a changed digest cannot pass replay."""
    content = b"wheel"
    digest = hashlib.sha256(content).hexdigest()

    def download(_python: str, args: list[str], **_kwargs: object) -> str:
        destination = Path(args[args.index("--dest") + 1])
        (destination / "example.whl").write_bytes(content)
        return ""

    monkeypatch.setattr(python_audit, "_pip", download)
    python_audit._verify_artifacts(
        "python", [{"name": "example", "version": "1.2", "sha256": digest}]
    )
    with pytest.raises(RuntimeError, match="hash mismatch"):
        python_audit._verify_artifacts(
            "python", [{"name": "example", "version": "1.2", "sha256": "a" * 64}]
        )


def test_replay_checks_every_captured_artifact(
    registry: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Replay resolves again and verifies the captured wheel contents."""
    data = json.loads(registry.read_text())
    del data["builder"]
    registry.write_text(json.dumps(data))
    monkeypatch.setattr(python_audit, "_platform", lambda: "linux-arm64")
    monkeypatch.setattr(python_audit, "_identity", lambda _: {"python": "3.15.3", "pip": "pip 26"})
    artifacts = [{"name": "example", "version": "1.2", "sha256": "a" * 64}]
    monkeypatch.setattr(python_audit, "_resolve", lambda *_args: artifacts)
    verified: list[dict[str, str]] = []
    monkeypatch.setattr(python_audit, "_verify_artifacts", lambda _, items: verified.extend(items))
    report = python_audit._audit(registry, "python", [])
    python_audit._replay(report, registry, "python")
    assert verified == artifacts

    def unavailable(_python: str, _items: list[dict[str, str]]) -> None:
        raise RuntimeError("Artifact unavailable.")

    monkeypatch.setattr(python_audit, "_verify_artifacts", unavailable)
    with pytest.raises(RuntimeError, match="unavailable"):
        python_audit._replay(report, registry, "python")


def test_replay_does_not_promote_dedicated_installer(
    registry: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verified wheels do not validate custom installer steps."""
    registry.write_text(json.dumps({"gseapy": {"dependencies": ["python"], "version": "1.0"}}))
    monkeypatch.setattr(python_audit, "_platform", lambda: "linux-arm64")
    monkeypatch.setattr(python_audit, "_identity", lambda _: {"python": "3.15.3", "pip": "pip 26"})
    artifacts = [{"name": "gseapy", "version": "1.0", "sha256": "a" * 64}]
    monkeypatch.setattr(python_audit, "_resolve", lambda *_args: artifacts)
    verified: list[dict[str, str]] = []
    monkeypatch.setattr(python_audit, "_verify_artifacts", lambda _, items: verified.extend(items))
    report = python_audit._audit(registry, "python", [])
    assert report["results"][0]["status"] == "wheel-resolved-manual-installer"
    with pytest.raises(RuntimeError, match="review remains incomplete"):
        python_audit._replay(report, registry, "python")
    assert verified == artifacts
    report["results"][0]["status"] = "wheel-resolved"
    with pytest.raises(ValueError, match="Invalid audit status"):
        python_audit._replay(report, registry, "python")

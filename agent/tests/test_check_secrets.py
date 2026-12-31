"""The secret scan (scripts/check_secrets.py): it finds a leaked value, names the file and variable but not the secret,
and the real project is clean."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_secrets.py"
spec = importlib.util.spec_from_file_location("check_secrets", SCRIPT)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

FAKE_KEY = "AIza" + "B" * 35


def test_the_real_project_has_no_secret_in_a_committed_file_or_the_browser_bundle():
    assert check.scan() == []


def test_a_leaked_value_is_found_by_file_and_variable_name_never_by_value(tmp_path, monkeypatch):
    leaked = tmp_path / "notes.md"
    leaked.write_text(f"use {FAKE_KEY} for the demo", encoding="utf-8")
    monkeypatch.setattr(check, "committed_files", lambda: [leaked])
    monkeypatch.setattr(check, "bundle_files", lambda: [])
    monkeypatch.setattr(check, "ROOT", tmp_path)
    monkeypatch.setattr(check, "REQUIRED_IGNORES", {})
    monkeypatch.setattr(check, "TEMPLATES", [])
    findings = check.scan({"agent/.env:GOOGLE_API_KEY": FAKE_KEY})
    assert any("contains the value of agent/.env:GOOGLE_API_KEY" in f for f in findings)
    assert any("Google API key" in f for f in findings)
    assert all(FAKE_KEY not in f for f in findings)


def test_a_secret_in_the_browser_bundle_is_found(tmp_path, monkeypatch):
    chunk = tmp_path / "chunk.js"
    chunk.write_text('var k="not-a-real-but-long-secret-value";', encoding="utf-8")
    monkeypatch.setattr(check, "committed_files", lambda: [])
    monkeypatch.setattr(check, "bundle_files", lambda: [chunk])
    monkeypatch.setattr(check, "ROOT", tmp_path)
    monkeypatch.setattr(check, "REQUIRED_IGNORES", {})
    monkeypatch.setattr(check, "TEMPLATES", [])
    findings = check.scan({"web/.env:SOME_SECRET": "not-a-real-but-long-secret-value"})
    assert findings == ["browser bundle chunk.js contains the value of web/.env:SOME_SECRET"]


@pytest.mark.parametrize(
    "text",
    [
        "postgresql://user:pass@host/db?sslmode=require",
        "postgresql://user:password@host/db",
        "postgresql://user:********@host/db",
        "wss://project.livekit.cloud",
        "GOOGLE_API_KEY=",
    ],
)
def test_placeholders_in_the_docs_are_not_mistaken_for_secrets(text):
    assert not any(shape.search(text) for shape in check.SHAPES.values())


@pytest.mark.parametrize("text", [FAKE_KEY, "postgresql://neon_owner:" + "abcd1234efgh5678" + "@ep-cool-123.neon.tech/db"])
def test_real_looking_keys_and_urls_are_recognised(text):
    assert any(shape.search(text) for shape in check.SHAPES.values())


def test_env_files_are_recognised_but_the_template_is_not():
    assert check.is_env_file(Path(".env")) and check.is_env_file(Path(".env.local")) and check.is_env_file(Path(".env.production"))
    assert not check.is_env_file(Path(".env.example"))


def test_the_gitignore_rules_that_keep_env_files_out_are_present():
    assert [f for f in check.scan({}) if "does not ignore" in f] == []

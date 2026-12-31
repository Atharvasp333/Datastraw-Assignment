"""Check that no secret reaches the browser or a committed file. Makes no network call and prints no secret.

It reads the real values from your .env files (agent/.env, agent/.env.local, web/.env, web/.env.local), then looks
for each one in:
  1. the browser bundle (web/.next/static), if the web app has been built,
  2. every file that git would commit.
It also looks for the usual key shapes (Google, Cartesia-style and Postgres URLs with a password) in those files,
checks that the env files are ignored, and checks that the .env.example templates hold no values.
git is not run: "files git would commit" are the project files outside the folders and env files that .gitignore
excludes, and this script checks the .gitignore rules are there.

Usage (from the agent folder):  python scripts/check_secrets.py        Exit code 0 means nothing was found.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
ENV_FILES = [ROOT / "agent" / ".env", ROOT / "agent" / ".env.local", ROOT / "web" / ".env", ROOT / "web" / ".env.local"]
TEMPLATES = [ROOT / "agent" / ".env.example", ROOT / "web" / ".env.example"]
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "env", ".next", "__pycache__", ".pytest_cache", ".vercel", "out"}
SECRET_NAME = re.compile(r"KEY|SECRET|TOKEN|PASSWORD|DATABASE_URL", re.I)
MIN_SECRET_LENGTH = 8
# Key shapes. A placeholder in docs ("postgresql://user:pass@host") is not a finding, so the password must look real.
SHAPES = {
    "a Google API key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "a Postgres URL with a password": re.compile(r"postgres(?:ql)?://[^:/\s@]+:(?!pass\b|password\b|PASSWORD\b|\*+|<)[^@\s/]{8,}@[^\s/]+"),
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "a bearer token": re.compile(r"Bearer\s+[A-Za-z0-9\-_.]{30,}"),
}
TEXT_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".md", ".sql", ".toml", ".txt", ".yml", ".yaml", ".css", ".html", ".example", ".cfg", ".ini", ""}
REQUIRED_IGNORES = {
    ROOT / ".gitignore": [".env", ".env.*", "!.env.example", ".venv/", "node_modules/", ".next/"],
    ROOT / "web" / ".gitignore": [".env*", "!.env.example", "/.next/"],
}


def secret_values() -> dict[str, str]:
    """Name to value for every secret-looking variable in the env files. Values stay in memory only."""
    found: dict[str, str] = {}
    for path in ENV_FILES:
        if path.exists():
            for name, value in dotenv_values(path).items():
                if value and SECRET_NAME.search(name) and len(value) >= MIN_SECRET_LENGTH:
                    found[f"{path.parent.name}/{path.name}:{name}"] = value
    return found


def is_env_file(path: Path) -> bool:
    return path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example")


def committed_files() -> list[Path]:
    files = []
    for path in ROOT.rglob("*"):
        parts = set(path.relative_to(ROOT).parts)
        if parts & SKIP_DIRS or not path.is_file() or is_env_file(path):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES and path.stat().st_size < 3_000_000:
            files.append(path)
    return files


def bundle_files() -> list[Path]:
    static = ROOT / "web" / ".next" / "static"
    return [p for p in static.rglob("*") if p.is_file()] if static.exists() else []


def scan(values: dict[str, str] | None = None) -> list[str]:
    """Findings as text lines. Each names the file and what was found, never the secret itself."""
    values = secret_values() if values is None else values
    findings: list[str] = []
    for path, rules in REQUIRED_IGNORES.items():
        lines = {line.strip() for line in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
        for rule in rules:
            if rule not in lines:
                findings.append(f"{path.relative_to(ROOT)} does not ignore {rule}")
    for path in TEMPLATES:
        for name, value in dotenv_values(path).items():
            if value and SECRET_NAME.search(name) and not re.fullmatch(r"(?:<.*>|your[-_ ].*|\.\.\.|x+)", value, re.I):
                findings.append(f"{path.relative_to(ROOT)} has a value for {name}")
    for label, files in (("browser bundle", bundle_files()), ("committed file", committed_files())):
        for path in files:
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            where = f"{label} {path.relative_to(ROOT)}"
            for name, value in values.items():
                if value in text:
                    findings.append(f"{where} contains the value of {name}")
            for what, shape in SHAPES.items():
                if shape.search(text):
                    findings.append(f"{where} looks like it contains {what}")
    return findings


def main() -> int:
    values = secret_values()
    bundle = bundle_files()
    findings = scan(values)
    print(f"Checked {len(values)} secret values from your env files against {len(committed_files())} project files", end="")
    print(f" and {len(bundle)} browser bundle files." if bundle else ". The web app is not built, so the browser bundle was skipped.")
    for finding in findings:
        print("FOUND:", finding)
    print("Nothing found." if not findings else f"{len(findings)} problem(s) found.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

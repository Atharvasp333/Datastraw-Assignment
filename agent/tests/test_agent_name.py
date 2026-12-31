"""AGENT_NAME: which name the worker registers under. No network."""

import os
from pathlib import Path

import pytest

from aura_agent import config
from aura_agent.config import DEFAULT_AGENT_NAME, ConfigError, agent_name

AGENT_DIR = Path(__file__).resolve().parents[1]


def test_the_default_is_aria():
    assert DEFAULT_AGENT_NAME == "aria"
    assert agent_name({}) == "aria"
    assert agent_name({"AGENT_NAME": ""}) == "aria"
    assert agent_name({"AGENT_NAME": "   "}) == "aria"


@pytest.mark.parametrize("name", ["aria", "aria-dev", "aria_test", "Aria.2", "a", "x" * 64, "aria-athar"])
def test_sensible_names_are_accepted(name):
    assert agent_name({"AGENT_NAME": name}) == name


def test_surrounding_spaces_are_ignored():
    assert agent_name({"AGENT_NAME": "  aria-dev  "}) == "aria-dev"


@pytest.mark.parametrize("name", ["bad name", "x" * 65, "-leading-dash", "a/b", "a;b", "aria\ndev", "नाम", "a" + "\u200b", "a,b"])
def test_odd_names_are_refused_with_a_clear_message(name):
    with pytest.raises(ConfigError) as caught:
        agent_name({"AGENT_NAME": name})
    assert "AGENT_NAME" in str(caught.value)


def test_the_worker_registers_under_that_name():
    from aura_agent import main

    assert main.AGENT_NAME == agent_name()


# --- agent/.env.local: for this computer only, never uploaded to the cloud --------------------------------


@pytest.fixture
def files(tmp_path, monkeypatch):
    """Point the loader at temporary .env and .env.local files, with a clean environment."""
    env_file, local_file = tmp_path / ".env", tmp_path / ".env.local"
    monkeypatch.setattr(config, "ENV_FILE", env_file)
    monkeypatch.setattr(config, "ENV_LOCAL_FILE", local_file)
    monkeypatch.setattr(config, "_env_files_loaded", False)
    monkeypatch.delenv("AGENT_NAME", raising=False)
    yield env_file, local_file
    os.environ.pop("AGENT_NAME", None)  # the loader writes into os.environ directly


def test_env_local_beats_env(files):
    env_file, local_file = files
    env_file.write_text("AGENT_NAME=aria\n")
    local_file.write_text("AGENT_NAME=aria-dev\n")
    assert agent_name() == "aria-dev"


def test_env_alone_is_used_when_there_is_no_env_local(files):
    env_file, _ = files
    env_file.write_text("AGENT_NAME=from-env-file\n")
    assert agent_name() == "from-env-file"


def test_a_real_environment_variable_beats_both_files(files, monkeypatch):
    env_file, local_file = files
    env_file.write_text("AGENT_NAME=from-env-file\n")
    local_file.write_text("AGENT_NAME=from-local-file\n")
    monkeypatch.setenv("AGENT_NAME", "from-the-shell")
    assert agent_name() == "from-the-shell"


def test_no_file_and_no_variable_means_aria(files):
    assert agent_name() == "aria"


def test_the_files_are_read_once(files):
    env_file, _ = files
    env_file.write_text("AGENT_NAME=first\n")
    assert agent_name() == "first"
    env_file.write_text("AGENT_NAME=second\n")
    assert agent_name() == "first"


def test_env_local_is_kept_out_of_git_and_out_of_the_cloud_build():
    dockerignore = (AGENT_DIR / ".dockerignore").read_text(encoding="utf-8")
    gitignore = (AGENT_DIR.parent / ".gitignore").read_text(encoding="utf-8")
    assert ".env.*" in dockerignore and ".env.*" in gitignore

def test_the_web_token_route_uses_the_same_rule_and_default():
    import re

    web = (AGENT_DIR.parent / "web" / "src" / "lib" / "agentName.ts").read_text(encoding="utf-8")
    assert re.search(r"const PATTERN = /(.+)/;", web).group(1) == config._AGENT_NAME_PATTERN.pattern
    assert f'DEFAULT_AGENT_NAME = "{DEFAULT_AGENT_NAME}"' in web
    route = (AGENT_DIR.parent / "web" / "src" / "app" / "api" / "token" / "route.ts").read_text(encoding="utf-8")
    assert "resolveAgentName()" in route and "agentName })" in route

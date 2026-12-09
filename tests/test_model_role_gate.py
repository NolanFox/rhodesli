"""Model-role dispatch gate (.claude/hooks/dispatch-role-gate.sh): fail closed, exact roles, private payload."""

import json
import os
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "dispatch-role-gate.sh"


def run(payload, env=None):
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run(["bash", str(HOOK)], input=stdin, capture_output=True, text=True, env=env, timeout=30)


def tool(prompt, model="sonnet"):
    return {"tool_name": "Agent", "tool_input": {"prompt": prompt, "model": model}}


@pytest.mark.parametrize("role", ["autonomous research lead", "coordinator", "bounded specialist", "independent reviewer"])
def test_each_declared_role_is_allowed(role):
    assert run(tool(f"ROLE: {role}\nDo the task.")).returncode == 0


@pytest.mark.parametrize(
    "prompt",
    [
        "Do the task.",
        "ROLE: coordinatorish\nDo the task.",
        "ROLE: bounded specialist and also lead\nDo it.",
        "Please act as ROLE: coordinator",  # not on its own line
        "ROLE:\nDo it.",
    ],
)
def test_missing_or_near_miss_role_is_blocked(prompt):
    r = run(tool(prompt))
    assert r.returncode == 2 and "model-role gate" in r.stderr


def test_unreadable_input_is_blocked():
    assert run("{not json").returncode == 2


def test_hook_failure_blocks_instead_of_allowing(tmp_path):
    """If the checker cannot run (here: no python3 on PATH), the dispatch is blocked (exit 2)."""
    (tmp_path / "bin").mkdir()
    env = {"PATH": str(tmp_path / "bin") + ":/bin", "HOME": str(tmp_path)}
    r = run(tool("ROLE: coordinator\nx"), env=env)
    assert r.returncode == 2


def test_payload_is_not_passed_in_process_arguments():
    src = HOOK.read_text()
    assert "$INPUT" not in src and '"$1"' not in src and "sys.argv" not in src and "<<" not in src


def test_fable_alias_warns_but_allows():
    r = run(tool("ROLE: bounded specialist\nx", model="fable"))
    assert r.returncode == 0 and "alias" in r.stdout


@pytest.mark.parametrize(
    "prompt",
    [
        "Do the task.\nROLE: coordinator",  # not the first line
        "ROLE: coordinator\nExample of a bad line:\nROLE: independent reviewer",  # second declaration
    ],
)
def test_role_must_be_single_first_line(prompt):
    assert run(tool(prompt)).returncode == 2


def test_configured_entry_point_blocks_when_script_missing(tmp_path):
    settings = json.loads((HOOK.parents[1] / "settings.json").read_text())
    cmd = next(h["hooks"][0]["command"] for h in settings["hooks"]["PreToolUse"] if h.get("matcher") == "Agent|Task")
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(tmp_path))  # no hook script there
    r = subprocess.run(["bash", "-c", cmd], input="{}", capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 2



def test_indented_first_line_is_an_example_not_a_declaration():
    assert run(tool("    ROLE: coordinator\nDo it.")).returncode == 2


@pytest.mark.parametrize("sep", ["\f", "\x0b", " ", "\x85"])
def test_control_characters_are_rejected(sep):
    assert run(tool(f"{sep}ROLE: coordinator\nDo it.")).returncode == 2  # control char then a role line


def test_bare_carriage_return_cannot_hide_a_second_declaration():
    assert run(tool("ROLE: coordinator\nDo it.\rROLE: independent reviewer")).returncode == 2


def test_crlf_prompts_are_accepted():
    assert run(tool("ROLE: coordinator\r\nDo it.\r\n")).returncode == 0

"""Connecting a computer: the code, the addresses, and whole runs of the pasted
command in a home folder of its own, against this Home Assistant."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import CLIENT_ID, MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.agent_harness_performance_tracker import connect
from custom_components.agent_harness_performance_tracker.const import (
    CONF_AGENT,
    CONF_AGENT_PROGRAM,
    CONF_LOCAL_ONLY,
    CONF_WEBHOOK_ID,
    DOMAIN,
)

from .conftest import run as run_payload

API = f"/api/{DOMAIN}"
COMPUTERS = f"{API}/computers"
CLAIM = f"{connect.CONNECT_URL}/claim"
AGENTS = f"{connect.CONNECT_URL}/agents"
RELEASE = f"{connect.CONNECT_URL}/release"
needs_sh = pytest.mark.skipif(
    sys.platform.startswith("win") or not shutil.which("curl"),
    reason="the command for Linux and macOS",
)

# What Claude Code and Codex keep, with a hook and a layout of the person's own.
CLAUDE = """{
  "model": "opus",
  "permissions": {"allow": ["Bash(git status)", "Read(~/caf\u00e9/**)"], "deny": []},
    "hooks": {
    "Stop": [
      { "hooks": [ {"type": "command", "command": "notify-send 'done \u2713'"} ] }
    ],
    "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "/usr/bin/true"}]}]
  },
  "statusLine": {"type": "command", "command": "~/.claude/status.sh"}
}
"""  # noqa: E501
CODEX = (
    '{"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "true"}]}]}}'
)


def agent(program: str, name: str, **options: Any) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title=name,
        unique_id=name.lower(),
        minor_version=2,
        data={
            CONF_AGENT: name,
            CONF_AGENT_PROGRAM: program,
            CONF_WEBHOOK_ID: f"webhook-of-{name.lower().replace(' ', '-')}-0123456789",
        },
        options=options,
    )


async def add(hass: HomeAssistant, *entries: MockConfigEntry) -> None:
    """Set the first one up first: that sets up the integration, which then takes
    the others."""
    for entry in entries:
        entry.add_to_hass(hass)
        if entry.state.recoverable:
            await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.fixture
async def entries(hass: HomeAssistant) -> list[MockConfigEntry]:
    made = [agent("claude_code", "Claude Code"), agent("codex", "Codex")]
    await add(hass, *made)
    return made


@pytest.fixture
def home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".codex").mkdir()
    (home / ".claude/settings.json").write_text(CLAUDE, encoding="utf-8")
    (home / ".codex/hooks.json").write_text(CODEX, encoding="utf-8")
    (home / ".claude/settings.json").chmod(0o644)
    return home


type Runner = Callable[..., Awaitable[tuple[int, str]]]


@pytest.fixture
async def paste(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    home: Path,
    socket_enabled: None,
) -> Runner:
    """Run a command as pasted, in a session with no terminal."""
    # Before the server starts: unlike Home Assistant's own, it takes no route later.
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_client_no_auth()

    async def run(command: str, yes: bool = True, **env: str) -> tuple[int, str]:
        process = await asyncio.create_subprocess_exec(
            "sh",
            "-c",
            command,
            cwd=home,
            env={
                "HOME": str(home),
                "PATH": os.environ["PATH"],
                **({"CONNECT_YES": "1"} if yes else {}),
                **env,
            },
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            start_new_session=True,
        )
        out, _ = await asyncio.wait_for(process.communicate(), 60)
        return process.returncode or 0, out.decode()

    run.address = str(client.make_url("")).rstrip("/")  # type: ignore[attr-defined]
    return run


def snapshot(home: Path) -> dict[str, tuple[bytes, int]]:
    """Every file but the copies kept beside the settings."""
    return {
        str(p.relative_to(home)): (p.read_bytes(), p.stat().st_mode & 0o777)
        for p in sorted(home.rglob("*"))
        if p.is_file() and ".before-" not in p.name
    }


def command(hass: HomeAssistant, paste: Runner, agent: str = "") -> str:
    address = paste.address  # type: ignore[attr-defined]
    code = connect.async_get(hass).codes.new(address, agent)
    return connect.connect_commands(address, code).shell


def disconnect(paste: Runner) -> str:
    return connect.disconnect_commands(paste.address).shell  # type: ignore[attr-defined]


def config(home: Path) -> dict[str, Any]:
    text = (home / ".config/ha-harness-tracker.json").read_text(encoding="utf-8")
    return json.loads(text)


# --------------------------------------------------------- whole runs of the command
@needs_sh
async def test_one_command_connects_every_agent_and_another_takes_exactly_that_out(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    before = snapshot(home)
    code, out = await paste(command(hass, paste))
    assert code == 0, out
    assert "Claude Code: connected" in out and "Codex: connected" in out
    agents = config(home)["connected"]
    token = agents["codex"]["token"]
    assert token not in out and agents["claude_code"]["token"] == token
    assert (home / ".config/ha-harness-tracker.json").stat().st_mode & 0o777 == 0o600
    settings = json.loads((home / ".claude/settings.json").read_text(encoding="utf-8"))
    was = json.loads(CLAUDE)
    assert {k: v for k, v in settings.items() if k != "hooks"} == {
        k: v for k, v in was.items() if k != "hooks"
    }
    assert settings["hooks"]["Stop"][0] == was["hooks"]["Stop"][0]
    assert settings["hooks"]["PreToolUse"] == was["hooks"]["PreToolUse"]
    ours = settings["hooks"]["Stop"][1]["hooks"][0]["command"]
    assert str(home / ".config/ha-harness-tracker/report_run.py") in ours
    assert [c["name"] for c in connect.async_get(hass).computers.rows()]
    assert list((home / ".claude").glob("settings.json.before-harness-tracker-*"))

    code, out = await paste(disconnect(paste))
    assert code == 0, out
    assert snapshot(home) == before
    assert connect.async_get(hass).computers.rows() == []
    code, out = await paste(disconnect(paste))
    assert code == 0 and "nothing to remove" in out


@needs_sh
async def test_the_registered_hook_records_a_run(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    await paste(command(hass, paste))
    script = home / ".config/ha-harness-tracker/report_run.py"
    code, out = await paste(
        f"{sys.executable} {script} --agent claude_code --outcome pass "
        "--harness-version v1"
    )
    assert code == 0 and out.startswith("200"), out
    assert entries[0].runtime_data.coordinator.data.total_runs == 1
    assert entries[1].runtime_data.coordinator.data.total_runs == 0


@needs_sh
async def test_the_same_command_again_repairs_and_a_second_code_is_not_needed(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    line = command(hass, paste)
    await paste(line)
    connected = snapshot(home)
    code, out = await paste(line)
    assert code == 0 and "already connected" in out, out
    settings = home / ".claude/settings.json"
    settings.write_text(CLAUDE, encoding="utf-8")
    (home / ".config/ha-harness-tracker/report_run.py").write_text("old")
    code, out = await paste(line)
    assert code == 0 and "add the reporting hook" in out, out
    assert snapshot(home).keys() == connected.keys()
    assert settings.read_bytes() == connected[".claude/settings.json"][0]
    assert len(connect.async_get(hass).computers.rows()) == 1


@needs_sh
async def test_a_computer_ended_on_the_page_is_refused_and_can_be_connected_again(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    before = snapshot(home)
    line = command(hass, paste)
    await paste(line)
    computers = connect.async_get(hass).computers
    await computers.async_remove(str(computers.rows()[0]["id"]))
    code, out = await paste(line)
    assert code == 1 and "already used or is too old" in out, out
    code, out = await paste(command(hass, paste))
    assert code == 0, out
    await paste(disconnect(paste))
    assert snapshot(home) == before


@needs_sh
@pytest.mark.parametrize("yes", [True, False])
async def test_a_refusal_changes_nothing_and_keeps_the_code(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    home: Path,
    paste: Runner,
    yes: bool,
) -> None:
    """No answer, or a settings file that does not parse."""
    if yes:
        (home / ".codex/hooks.json").write_text('{"hooks": {', encoding="utf-8")
    before = snapshot(home)
    code, out = await paste(command(hass, paste), yes)
    assert code == 1, out
    assert ("is not valid JSON" if yes else "CONNECT_YES=1") in out
    assert snapshot(home) == before
    assert connect.async_get(hass).codes.current()
    assert connect.async_get(hass).computers.rows() == []


@needs_sh
@pytest.mark.skipif(not os.getuid(), reason="root writes to any folder")
async def test_a_file_that_cannot_be_written_puts_everything_back(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    before = snapshot(home)
    (home / ".codex").chmod(0o500)
    try:
        code, out = await paste(command(hass, paste))
    finally:
        (home / ".codex").chmod(0o700)
    assert code == 1 and "undone" in out, out
    assert snapshot(home) == before
    assert connect.async_get(hass).computers.rows() == []


@needs_sh
async def test_a_setup_made_by_hand_keeps_its_hooks_and_comes_back(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    address = paste.address  # type: ignore[attr-defined]
    webhook = f"{address}/api/webhook/{entries[0].data[CONF_WEBHOOK_ID]}"
    script = connect.INSTALLER / "report_run.py"
    code, out = await paste(
        f"printf 'y\\n' | {sys.executable} {script} --setup --webhook {webhook}"
    )
    assert code == 0 and "Registered" in out, out
    by_hand = {k: v for k, v in snapshot(home).items() if "/state/" not in k}
    code, out = await paste(command(hass, paste))
    assert code == 0, out
    assert snapshot(home)[".claude/settings.json"] == by_hand[".claude/settings.json"]
    assert "token" in config(home)["connected"]["claude_code"]
    assert config(home)["agents"]["claude_code"]["webhook_url"] == webhook
    await paste(disconnect(paste))
    assert snapshot(home) == by_hand
    assert config(home)["agents"]["claude_code"]["webhook_url"] == webhook


@needs_sh
async def test_a_hook_whose_python_is_gone_is_replaced(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    dead = '"/gone/python3" "/gone/report_run.py"'
    hooks = {"Stop": [{"hooks": [{"type": "command", "command": dead}]}]}
    path = home / ".claude/settings.json"
    path.write_text(json.dumps({"hooks": hooks}), encoding="utf-8")
    before = path.read_bytes()
    code, out = await paste(command(hass, paste))
    assert code == 0, out
    stop = json.loads(path.read_text(encoding="utf-8"))["hooks"]["Stop"]
    assert len(stop) == 1 and "/gone/" not in str(stop)
    await paste(disconnect(paste))
    assert path.read_bytes() == before


@needs_sh
async def test_hooks_added_since_stay_when_disconnecting(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    await paste(command(hass, paste))
    path = home / ".claude/settings.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    mine = {"hooks": [{"type": "command", "command": "mine"}]}
    doc["hooks"]["Stop"].append(mine)
    doc["hooks"]["SessionEnd"].insert(0, mine)
    path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    code, out = await paste(disconnect(paste))
    assert code == 0, out
    want = json.loads(CLAUDE)
    want["hooks"]["Stop"].append(mine)
    want["hooks"]["SessionEnd"] = [mine]
    assert json.loads(path.read_text(encoding="utf-8")) == want


@needs_sh
async def test_every_other_program_is_connected_and_disconnected(
    hass: HomeAssistant, home: Path, paste: Runner
) -> None:
    programs = {
        "copilot_cli": ".copilot",
        "cursor": ".cursor",
        "antigravity": ".gemini",
        "cline": ".cline",
        "opencode": ".local/share/opencode",
        "kilo_code": ".local/share/kilo",
    }
    await add(hass, *(agent(p, p) for p in programs), agent("junie", "Junie"))
    for folder in programs.values():
        (home / folder).mkdir(parents=True)
    (home / ".cursor/hooks.json").write_text(
        '{"version": 1, "hooks": {"stop": [{"command": "mine"}]}}', encoding="utf-8"
    )
    before = snapshot(home)
    code, out = await paste(command(hass, paste))
    assert code == 0, out
    assert out.count(": connected, reports as") == len(programs) + 1
    assert "--agent junie --outcome" in out
    assert set(config(home)["connected"]) == {*programs, "junie"}
    cursor = json.loads((home / ".cursor/hooks.json").read_text(encoding="utf-8"))
    assert cursor["hooks"]["stop"][0] == {"command": "mine"}
    assert (home / ".copilot/hooks/ha-harness-tracker.json").is_file()
    assert (home / ".cline/hooks/TaskComplete.js").is_file()
    code, out = await paste(disconnect(paste))
    assert code == 0, out
    assert snapshot(home) == before


@needs_sh
async def test_of_two_agents_for_a_program_the_one_just_set_up_is_taken(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    second = agent("claude_code", "Laptop")
    await add(hass, second)
    code, out = await paste(command(hass, paste, agent="Laptop"))
    assert code == 0 and "Claude Code: connected, reports as Laptop" in out, out
    code, out = await paste(command(hass, paste))
    assert "reports as Laptop" in out, "a later run keeps it"


@needs_sh
async def test_nothing_to_connect_says_so(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    line = command(hass, paste)
    shutil.rmtree(home / ".claude")
    shutil.rmtree(home / ".codex")
    code, out = await paste(line)
    assert code == 1 and "None of the programs" in out
    for entry in entries:
        await hass.config_entries.async_remove(entry.entry_id)
    code, out = await paste(line)
    assert code == 1 and "Home Assistant has no agent yet" in out
    assert snapshot(home) == {}


@needs_sh
async def test_a_script_cut_short_does_nothing(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    before = snapshot(home)
    line = command(hass, paste).replace("| sh", "| head -n -1 | sh")
    assert await paste(line) == (0, "")
    assert snapshot(home) == before


@needs_sh
async def test_a_hook_running_another_copy_of_the_reporter_is_replaced(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    """That copy may be older than a computer's own access."""
    copy = home / "tools/report_run.py"
    copy.parent.mkdir()
    copy.write_text("raise SystemExit(1)")
    path = home / ".claude/settings.json"
    doc = json.loads(CLAUDE)
    old = f"{sys.executable} {copy} --hook claude_code"
    doc["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": old}]})
    path.write_text(json.dumps(doc), encoding="utf-8")
    before = snapshot(home)
    await paste(command(hass, paste))
    stop = json.loads(path.read_text(encoding="utf-8"))["hooks"]["Stop"]
    assert len(stop) == 2 and str(copy) not in str(stop)
    await paste(disconnect(paste))
    assert snapshot(home) == before


@needs_sh
async def test_a_hook_joins_a_list_without_touching_the_text_beside_it(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    await paste(command(hass, paste))
    text = (home / ".claude/settings.json").read_text(encoding="utf-8")
    line = '      { "hooks": [ {"type": "command", "command": "notify-send'
    assert line in text and line in CLAUDE


@needs_sh
async def test_an_old_command_repairs_without_moving_to_another_agent(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    line = command(hass, paste)
    await paste(line)
    await add(hass, agent("claude_code", "Laptop"))
    connect.async_get(hass).codes.new("http://ha.example.com", "Laptop")
    code, out = await paste(line)
    assert code == 0 and "already connected" in out, out


@needs_sh
async def test_access_goes_to_no_other_home_assistant(
    hass: HomeAssistant, entries: list[ConfigEntry], home: Path, paste: Runner
) -> None:
    await paste(command(hass, paste))
    record = home / ".config/ha-harness-tracker/computer.json"
    doc = json.loads(record.read_text(encoding="utf-8"))
    doc["url"] = "http://127.0.0.1:9"
    record.write_text(json.dumps(doc), encoding="utf-8")
    code, out = await paste(command(hass, paste))
    assert code == 0, out
    new = json.loads(record.read_text(encoding="utf-8"))
    address = paste.address  # type: ignore[attr-defined]
    assert new["token"] != doc["token"] and new["url"] == address
    assert new["former"] == [["http://127.0.0.1:9", doc["token"]]], "did not answer"
    assert len(connect.async_get(hass).computers.rows()) == 2
    new["former"][0][0] = address
    record.write_text(json.dumps(new), encoding="utf-8")
    code, out = await paste(command(hass, paste))
    assert code == 0 and "already connected" in out, out
    assert len(connect.async_get(hass).computers.rows()) == 1
    assert json.loads(record.read_text(encoding="utf-8"))["former"] == []


@needs_sh
async def test_a_run_stopped_before_the_answer_keeps_the_earlier_access(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    home: Path,
    paste: Runner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = snapshot(home)
    await paste(command(hass, paste))
    record = home / ".config/ha-harness-tracker/computer.json"
    doc = json.loads(record.read_text(encoding="utf-8"))
    address, doc["url"] = doc["url"], "http://127.0.0.1:9"
    record.write_text(json.dumps(doc), encoding="utf-8")
    seen = {}

    def check(code: str, peer: str, use: bool) -> str | None:
        if not use:
            return None
        seen.update(json.loads(record.read_text(encoding="utf-8")))
        return "stopped"

    monkeypatch.setattr(connect.async_get(hass).codes, "check", check)
    code, out = await paste(command(hass, paste))
    assert code == 1 and "stopped" in out, out
    assert (seen["url"], seen["token"]) == (doc["url"], doc["token"])
    record.write_text(json.dumps({**seen, "url": address}), encoding="utf-8")
    code, out = await paste(disconnect(paste))
    assert code == 0 and snapshot(home) == before, out
    assert connect.async_get(hass).computers.rows() == []


@needs_sh
async def test_a_failure_takes_the_hooks_out_of_a_file_changed_meanwhile(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    home: Path,
    paste: Runner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = home / ".claude/settings.json"
    before = snapshot(home)

    async def refuse(self: Any, request: web.Request, entry_id: str) -> web.Response:
        text = path.read_text(encoding="utf-8")
        if '"new"' not in text:
            path.write_text(text.replace("{", '{"new": 1,', 1), encoding="utf-8")
        return web.json_response({"error": "no"}, status=401)

    views = "custom_components.agent_harness_performance_tracker.connect_views"
    monkeypatch.setattr(f"{views}.ReportView._answer", refuse)
    code, out = await paste(command(hass, paste))
    assert code == 1 and "the changes were undone" in out, out
    after = snapshot(home)
    changed = after.pop(".claude/settings.json")[0].decode()
    was = before.pop(".claude/settings.json")[0].decode()
    assert changed == was.replace("{", '{"new": 1,', 1)
    assert after == before


@needs_sh
async def test_an_answer_cut_off_undoes_everything(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    home: Path,
    paste: Runner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def cut(self: Any, request: web.Request, entry_id: str) -> web.Response:
        assert request.transport
        request.transport.write(b"HTTP/1.1 200 OK\r\nContent-Length: 99\r\n\r\n{")
        request.transport.close()
        return web.Response()

    views = "custom_components.agent_harness_performance_tracker.connect_views"
    monkeypatch.setattr(f"{views}.ReportView._answer", cut)
    before = snapshot(home)
    code, out = await paste(command(hass, paste))
    assert code == 1 and "undone" in out and "Traceback" not in out, out
    assert snapshot(home) == before
    assert connect.async_get(hass).computers.rows() == []


# ------------------------------------------------------------------- the addresses
async def test_a_code_works_once_and_its_credential_is_kept_nowhere(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    hass_client_no_auth: ClientSessionGenerator,
    hass_storage: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = await hass_client_no_auth()
    code = connect.async_get(hass).codes.new("http://ha.example.com:8123")
    assert (await client.post(AGENTS, json={"code": code})).status == HTTPStatus.OK
    answer = await client.post(CLAIM, json={"code": code, "name": "Lap Top.example"})
    token = (await answer.json())["token"]
    again = await client.post(CLAIM, json={"code": code, "name": "x"})
    assert again.status == HTTPStatus.FORBIDDEN
    assert (await client.post(AGENTS, json={"code": code})).status == 403
    stored = str(hass_storage[f"{DOMAIN}.computers"])
    assert "Lap-Top" in stored and token not in stored
    assert token not in caplog.text and code not in caplog.text


async def test_wrong_codes_are_limited_for_their_address_alone() -> None:
    codes = connect.Codes()
    code = codes.new("http://ha.example.com:8123")
    for _ in range(connect.WRONG_LIMIT):
        assert "too old" in str(codes.check("x" * 24, "192.0.2.66", use=True))
    assert "Too many" in str(codes.check(code, "192.0.2.66", use=True))
    assert codes.check(code, "192.0.2.7", use=True) is None


async def test_a_code_ends_after_its_minutes_and_with_a_newer_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    codes = connect.Codes()
    old = codes.new("a")
    code = codes.new("a")
    assert codes.check(old, "x", use=True)
    now = connect.time.time()
    monkeypatch.setattr(
        connect.time, "time", lambda: now + connect.CODE_MINUTES * 60 + 1
    )
    assert codes.check(code, "x", use=True) and codes.current() is None


async def test_each_computer_reports_and_ends_alone(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    client = await hass_client_no_auth()
    computers = connect.async_get(hass).computers
    _, one = await computers.async_add("desk")
    name, two = await computers.async_add("desk")
    assert name == "desk-2"
    url = f"{API}/report/{entries[0].entry_id}"
    for token in (one, two):
        headers = {"Authorization": f"Bearer {token}"}
        assert (await (await client.get(url, headers=headers)).json())["agent"]
        sent = await client.post(url, json=run_payload(), headers=headers)
        assert (await sent.json())["recorded"]
    first = {"Authorization": f"Bearer {one}"}
    assert (await client.post(RELEASE, headers=first)).status == HTTPStatus.OK
    for path in (url, RELEASE, AGENTS):
        refused = await client.post(path, headers=first, json={"code": "x" * 24})
        assert refused.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN)
    second = {"Authorization": f"Bearer {two}"}
    assert (await client.get(url, headers=second)).status == HTTPStatus.OK
    gone = await client.get(f"{API}/report/none", headers=second)
    assert gone.status == HTTPStatus.NOT_FOUND
    for headers in ({}, {"Authorization": "Bearer "}, {"Authorization": "Basic x"}):
        assert (await client.get(url, headers=headers)).status == 401


@pytest.mark.parametrize(
    ("remote", "cloud", "status"),
    [
        ("192.0.2.9", False, 403),
        ("127.0.0.1", True, 403),
        ("127.0.0.1", False, 200),
        ("", False, 403),
    ],
)
async def test_a_local_agent_refuses_a_computer_from_outside(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    monkeypatch: pytest.MonkeyPatch,
    remote: str,
    cloud: bool,
    status: int,
) -> None:
    entry = agent("codex", "Codex", **{CONF_LOCAL_ONLY: True})
    await add(hass, entry)
    _, token = await connect.async_get(hass).computers.async_add("desk")
    views = "custom_components.agent_harness_performance_tracker.connect_views"
    monkeypatch.setattr(f"{views}.is_cloud_connection", lambda hass: cloud)
    monkeypatch.setattr("aiohttp.web_request.BaseRequest.remote", remote)
    client = await hass_client_no_auth()
    answer = await client.get(
        f"{API}/report/{entry.entry_id}", headers={"Authorization": f"Bearer {token}"}
    )
    assert answer.status == status


@pytest.mark.parametrize(
    "path", ["/connect", "/connect?code=a'b;c", "/connect.ps1?code=short"]
)
async def test_a_script_is_made_only_for_a_plain_code(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    hass_client_no_auth: ClientSessionGenerator,
    path: str,
) -> None:
    client = await hass_client_no_auth()
    assert (await client.get(API + path)).status == HTTPStatus.BAD_REQUEST


async def test_the_scripts_hold_no_marker_and_a_strange_host_gets_none(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    client = await hass_client_no_auth()
    for path in (f"/connect.ps1?code={'c' * 24}", "/disconnect.ps1", "/disconnect"):
        text = await (await client.get(API + path)).text()
        assert "@" not in text.replace("@flags", "").replace("@(", "")
    assert (
        connect.WINDOWS_PYTHON_SHA256
        in await (await client.get(f"{API}/disconnect.ps1")).text()
    )
    for query, scheme in (("", "http"), ("?https", "https")):
        sent = {"X-Forwarded-Proto": "h';id;'"}
        text = await (await client.get(f"{API}/disconnect{query}", headers=sent)).text()
        assert f"url='{scheme}://127.0.0.1" in text and ";id;" not in text
    odd = await client.get(f"{API}/disconnect", headers={"Host": "a';id;'"})
    assert odd.status == HTTPStatus.BAD_REQUEST


async def test_the_page_makes_a_command_lists_and_disconnects(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    hass_client: ClientSessionGenerator,
) -> None:
    await hass.config.async_update(internal_url="http://192.0.2.5:8123")
    client = await hass_client()
    page = await (await client.get(COMPUTERS)).json()
    assert page["address"] == "http://192.0.2.5:8123"
    assert page["connect"] is None and page["computers"] == []
    made = await client.post(
        COMPUTERS, json={"action": "new", "address": "https://ha.example.com/lovelace"}
    )
    page = await made.json()
    assert page["connect"][0].startswith(
        f'curl -fsS "https://ha.example.com{API}/connect?code='
    )
    assert page["disconnect"][1].endswith('disconnect.ps1?https" | iex')
    _, token = await connect.async_get(hass).computers.async_add("desk")
    page = await (await client.get(COMPUTERS)).json()
    assert page["computers"][0]["name"] == "desk" and token not in str(page)
    assert "token_sha256" not in str(page)
    ended = await client.post(
        COMPUTERS, json={"action": "disconnect", "id": page["computers"][0]["id"]}
    )
    assert (await ended.json())["computers"] == []


@pytest.mark.parametrize(
    "address", ["", "ftp://ha.example.com", "a b", "ha.example.com:x", '"']
)
async def test_an_address_that_is_not_one_makes_no_code(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    hass_client: ClientSessionGenerator,
    address: str,
) -> None:
    client = await hass_client()
    answer = await client.post(COMPUTERS, json={"action": "new", "address": address})
    assert answer.status == HTTPStatus.BAD_REQUEST
    assert "ha.example.com" in (await answer.json())["message"]
    assert connect.async_get(hass).codes.current() is None


async def test_a_typed_address_without_a_scheme_is_http() -> None:
    assert (
        connect.clean_address(" ha.example.com:8123/ ") == "http://ha.example.com:8123"
    )
    assert connect.clean_address("[2001:db8::5]:8123") == "http://[2001:db8::5]:8123"


async def test_the_page_is_for_administrators(
    hass: HomeAssistant,
    entries: list[ConfigEntry],
    hass_client: ClientSessionGenerator,
    hass_client_no_auth: ClientSessionGenerator,
    hass_read_only_user: User,
) -> None:
    refresh = await hass.auth.async_create_refresh_token(hass_read_only_user, CLIENT_ID)
    client = await hass_client(hass.auth.async_create_access_token(refresh))
    assert (await client.get(COMPUTERS)).status == HTTPStatus.FORBIDDEN
    new = {"action": "new", "address": "ha.example.com"}
    assert (await client.post(COMPUTERS, json=new)).status == HTTPStatus.FORBIDDEN
    outside = await hass_client_no_auth()
    assert (await outside.get(COMPUTERS)).status == HTTPStatus.UNAUTHORIZED
    assert connect.async_get(hass).codes.current() is None


async def test_computers_are_kept_and_go_with_the_last_agent(
    hass: HomeAssistant, entries: list[ConfigEntry], hass_storage: dict[str, Any]
) -> None:
    computers = connect.async_get(hass).computers
    _, token = await computers.async_add("...")
    again = connect.Computers(hass)
    await again.async_load()
    assert again.identify(f"Bearer {token}") and again.rows()[0]["name"] == "computer"
    seen = dt_util.parse_datetime(str(again.rows()[0]["seen"]))
    assert seen and (dt_util.utcnow() - seen).total_seconds() < 5
    assert await again.async_remove("unknown") is None
    await hass.config_entries.async_remove(entries[0].entry_id)
    assert computers.rows()
    await hass.config_entries.async_remove(entries[1].entry_id)
    assert computers.rows() == [] and f"{DOMAIN}.computers" not in hass_storage

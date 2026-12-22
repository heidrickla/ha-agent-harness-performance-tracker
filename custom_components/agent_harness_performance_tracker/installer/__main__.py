"""Connects this computer's coding agents to the harness tracker, or disconnects them.

    python3 connect.pyz connect <Home Assistant address> <one-time code>
    python3 connect.pyz disconnect <Home Assistant address>

Home Assistant serves this file with a small script that runs it, so it always
matches the installed version. It shows what it will change and asks first;
CONNECT_YES=1 answers yes. What it changed is kept in this computer's own record
(`RECORD`), which a second run reads to repair or update, and a disconnect to undo.
"""

from __future__ import annotations

import contextlib
import json
import os
import shlex
import socket
import sys

import report_run as rr
import settings
from report_run import HOME
from settings import Refused

APP = "the harness tracker"
LABEL = "harness-tracker"
API = "/api/agent_harness_performance_tracker"
RECORD = os.path.join(rr.INSTALL_DIR, "computer.json")
SCRIPT = os.path.join(rr.INSTALL_DIR, "report_run.py")
RULE = (
    "End finished work with a line `Verdict: <pass|fail|partial> "
    "<verified|unverified> task=<short name>`."
)
RULES_FILES = {
    "claude_code": os.path.join(rr.claude_home(), "CLAUDE.md"),
    "codex": os.path.join(rr.codex_home(), "AGENTS.md"),
}


def hook_python() -> str:
    """The Python the hooks run: the one a virtual environment was made from, since
    the environment may be gone tomorrow."""
    if sys.prefix != sys.base_prefix:
        return getattr(sys, "_base_executable", None) or sys.executable
    return sys.executable


rr.HOOK_PYTHON = hook_python()


# ------------------------------------------------------------------- the settings
def named(program: str) -> str:
    return rr.PROGRAM_NAMES.get(program, program)


def is_ours(command: object) -> bool:
    return isinstance(command, str) and "report_run.py" in command


def runs_here(command: str) -> bool:
    """Whether the hook runs the reporter kept here, with a Python that is there.
    Another copy of the reporter may be too old to know this computer's access."""
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    return SCRIPT in words and all(
        os.path.exists(w) for w in words if os.path.isabs(w) and w != SCRIPT
    )


def commands_of(entry: object) -> list[object]:
    """The commands of one hook entry: Claude Code and Codex group them, Cursor
    does not."""
    if not isinstance(entry, dict):
        return []
    inner = entry.get("hooks")
    hooks = inner if isinstance(inner, list) else [entry]
    return [h.get("command") for h in hooks if isinstance(h, dict)]


def without(entries: list, drop) -> list:
    """The entries with the hooks `drop` picks out of them; a group left empty goes."""
    kept = []
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            hooks = [
                h
                for h in entry["hooks"]
                if not (isinstance(h, dict) and drop(h.get("command")))
            ]
            if len(hooks) != len(entry["hooks"]):
                if hooks:
                    kept.append({**entry, "hooks": hooks})
                continue
        elif isinstance(entry, dict) and drop(entry.get("command")):
            continue
        kept.append(entry)
    return kept


class Change:
    """One value in a JSON settings file."""

    def __init__(self, path: str, keys: tuple[str, ...], value: object, hook=False):
        self.path, self.keys, self.value, self.hook = path, list(keys), value, hook

    def apply(self, text: str | None) -> str:
        """The text with this value in it; a hook joins those already there."""
        doc = settings.json_load(self.path, text)
        now = settings.at(doc, self.keys)
        value = self.value
        if self.hook:
            if now == {}:
                now = []
            if not isinstance(now, list):
                raise Refused(f"{self.path} has {'.'.join(self.keys)} that is no list")
            mine = [c for e in now for c in commands_of(e) if is_ours(c)]
            if mine and all(runs_here(str(c)) for c in mine):
                return text or ""
            if now and not mine:
                return settings.json_append(
                    self.path, text or "", self.keys, self.value
                )
            value = [*without(now, is_ours), self.value]
        return settings.json_set(self.path, text, self.keys, value)

    def undo(self, text: str, before: dict) -> str:
        """The text as it would be without this change."""
        doc = settings.json_load(self.path, text)
        now = settings.at(doc, self.keys)
        if now == {} or (not self.hook and now != self.value):
            return text  # gone, or someone's own since
        if self.hook and now != before["after"]:
            earlier = {c for e in before["was"] or [] for c in commands_of(e)}
            left = without(now, lambda c: is_ours(c) and c not in earlier)
            if left == now:
                return text
            if left or before["raw"] is not None:
                return settings.json_set(self.path, text, self.keys, left)
        elif before["raw"] is not None:
            return settings.json_restore(self.path, text, self.keys, before["raw"])
        return settings.json_remove(self.path, text, self.keys, before["made_parent"])

    def before(self, text: str | None, after: str) -> dict:
        """What `undo` needs."""
        doc = settings.json_load(self.path, text)
        was = settings.at(doc, self.keys)
        return {
            "keys": self.keys,
            "value": self.value,
            "hook": self.hook,
            "raw": settings.json_raw(self.path, text, self.keys),
            "was": was if self.hook and was else None,
            "after": settings.at(settings.json_load(self.path, after), self.keys),
            "made_parent": self.keys[0] not in doc,
        }


def hook_changes(program: str) -> list[Change]:
    """The hooks of a program that keeps them in a file shared with others."""
    if program in ("claude_code", "codex"):
        claude = program == "claude_code"
        path = (
            os.path.join(rr.claude_home(), "settings.json")
            if claude
            else os.path.join(rr.codex_home(), "hooks.json")
        )
        command = rr._hook_command(SCRIPT)
        changes = []
        for event, matcher, timeout in (
            rr.CLAUDE_HOOK_EVENTS if claude else rr.CODEX_HOOK_EVENTS
        ):
            hook = {"type": "command", "command": command, "timeout": timeout}
            group = {"matcher": matcher, "hooks": [hook]} if matcher else {}
            changes.append(
                Change(path, ("hooks", event), group or {"hooks": [hook]}, hook=True)
            )
        return changes
    if program == "cursor":
        path = os.path.join(HOME, ".cursor", "hooks.json")
        argv = rr._hook_argv(SCRIPT, program)
        windows = sys.platform.startswith("win")
        command = rr._ps_command(argv) if windows else rr._sh_command(argv)
        return [Change(path, ("version",), 1)] + [
            Change(path, ("hooks", event), {"command": command}, hook=True)
            for event in rr.CURSOR_HOOK_EVENTS
        ]
    if program == "antigravity":
        path = os.path.join(HOME, ".gemini", "config", "hooks.json")
        return [Change(path, (rr.TRACKER_NAME,), rr.agy_group(SCRIPT))]
    return []


def installed(program: str) -> bool:
    """Whether the program has run for this user."""
    home = {"claude_code": rr.claude_home, "codex": rr.codex_home}.get(
        program, lambda: rr.program_home(program)
    )()
    if program in rr.OPENCODE_FAMILY:
        home = os.path.dirname(rr.opencode_db(program))
    return os.path.isdir(home)


# -------------------------------------------------------------- Home Assistant
def call(url: str, body: dict | None, token: str = "") -> tuple[int, dict]:
    status, text = rr.http("POST", url + API + body_path(body), body, False, 20, token)
    doc = rr._read_json_bytes(text.encode())
    return status, doc if isinstance(doc, dict) else {"error": text[:200]}


def body_path(body: dict | None) -> str:
    if body is None:
        return "/connect/release"
    return "/connect/claim" if "name" in body else "/connect/agents"


def agents_for(url: str, code: str, token: str) -> tuple[list[dict], bool]:
    """(the agents Home Assistant has, whether this computer's access still works)."""
    status, answer = call(url, {"code": code}, token)
    if status == 0:
        raise Refused(f"Home Assistant did not answer at {url}: {answer['error']}")
    if status != 200:
        raise Refused(str(answer.get("error") or f"Home Assistant answered {status}"))
    return answer["agents"], bool(answer["connected"])


def ask(question: str) -> bool:
    return answer_to(f"{question} [Y/n] ", "y").lower() in ("y", "yes")


def answer_to(question: str, default: str) -> str:
    if os.environ.get("CONNECT_YES") == "1":
        return default
    try:
        return input(question).strip() or default
    except EOFError:
        print("\nThere is no terminal to answer on. Set CONNECT_YES=1 to answer yes.")
        raise Refused("Nothing was changed") from None


def choose(agents: list[dict], config: dict, url: str) -> list[dict]:
    """One agent for each program on this computer."""
    chosen = []
    for program in dict.fromkeys(a["program"] for a in agents):
        if program in rr.AUTOMATIC and not installed(program):
            continue
        options = [a for a in agents if a["program"] == program]
        if len(options) > 1:
            options = [
                next(
                    (a for a in options if a["preferred"]),
                    current(options, config, program) or pick(options, program),
                )
            ]
        chosen += options
    return chosen


def current(options: list[dict], config: dict, program: str) -> dict | None:
    """The agent this computer already reports as."""
    own = rr.agent_config(config, program)
    if not own.get("webhook_url"):
        return None
    for agent in options:
        if own["webhook_url"].endswith(f"/report/{agent['id']}"):
            return agent
    known = rr.fetch_settings(own, program) or {}
    return next((a for a in options if a["name"] == known.get("agent")), None)


def pick(options: list[dict], program: str) -> dict:
    print(f"Home Assistant has several agents for {named(program)}:")
    for number, agent in enumerate(options, 1):
        print(f"  {number}. {agent['name']}")
    while True:
        typed = answer_to("Which one is on this computer? [1] ", "1")
        if typed.isdigit() and 1 <= int(typed) <= len(options):
            return options[int(typed) - 1]


# --------------------------------------------------------------------- the record
def load_record() -> dict:
    return {
        "files": {},
        "own": {},
        "former": [],
        **settings.json_load(RECORD, settings.read(RECORD)),
    }


def save_private(path: str, text: str) -> None:
    settings.write(path, text)
    rr.owner_only(path)


def save_record(record: dict) -> None:
    save_private(RECORD, json.dumps(record, indent=1) + "\n")


def drop_record() -> None:
    with contextlib.suppress(FileNotFoundError):
        os.remove(RECORD)


def release(url: str, token: str) -> bool:
    """End an access. One already ended is refused as unknown, which is as good."""
    return call(url, None, token)[0] in (200, 401)


def settle(record: dict) -> None:
    """End the earlier accesses. One whose Home Assistant does not answer stays for
    the next run."""
    if record["former"]:
        record["former"] = [f for f in record["former"] if not release(*f)]
        save_record(record)


def take_out(path: str, made: bool, changes: list[dict]) -> None:
    """Undo these changes to a settings file, whatever else it holds by now."""
    after = text = settings.read(path)
    if after is None:
        return
    for before in reversed(changes):
        change = Change(path, before["keys"], before["value"], before["hook"])
        after = change.undo(after, before)
    if made and not settings.json_load(path, after):
        os.remove(os.path.realpath(path))
    elif after != text:
        settings.write(path, after, settings.mode_of(path) or 0o600)


def drop_copies() -> None:
    """The copies of Home Assistant's settings the reporter keeps."""
    with contextlib.suppress(OSError):
        for name in os.listdir(rr.STATE_DIR):
            if name.startswith("settings-") and name.endswith(".json"):
                os.remove(os.path.join(rr.STATE_DIR, name))


# ------------------------------------------------------------------------ the run
def own_script() -> bytes:
    """The reporter in this bundle, which the hooks run."""
    return rr.__spec__.loader.get_data(rr.__file__)


def own_file(program: str) -> tuple[str, str] | None:
    """(path, text) of the hook file the tracker has to itself."""
    return rr.own_hook_file(program, SCRIPT)


def connect(url: str, code: str) -> int:
    earlier = settings.read(RECORD)
    record = load_record()
    config_text = settings.read(rr.CONFIG)
    config = settings.json_load(rr.CONFIG, config_text)
    # Its access is for the Home Assistant that gave it and is sent to no other.
    token = record.get("token", "") if record.get("url") == url else ""
    agents, kept = agents_for(url, code, token)
    if not agents:
        raise Refused(
            "Home Assistant has no agent yet. Add one under Settings, Devices & "
            "services, then run this again"
        )
    chosen = choose(agents, config, url)
    if not chosen:
        names = ", ".join(named(a["program"]) for a in agents)
        raise Refused(
            f"None of the programs Home Assistant has an agent for ({names}) was "
            "found for this user. Open it once, or add the one you use to Home "
            "Assistant, then run this again"
        )

    def plan(token: str) -> tuple[list[Change], list[tuple[str, str]]]:
        changes, files = [], []
        for agent in chosen:
            entry = {
                "webhook_url": f"{url}{API}/report/{agent['id']}",
                "token": token,
                "insecure": False,
            }
            changes.append(Change(rr.CONFIG, ("connected", agent["program"]), entry))
            changes += hook_changes(agent["program"])
            if own := own_file(agent["program"]):
                files.append(own)
        return changes, files

    def todo(changes: list[Change], files: list) -> tuple[dict, list]:
        """The settings files with their changes, and the tracker's own files."""
        edits: dict[str, list[Change]] = {}
        for change in changes:
            if change.keys == ["version"] and settings.read(change.path):
                continue  # Cursor's file format, only for a file made here
            edits.setdefault(change.path, []).append(change)
        for path, parts in list(edits.items()):
            before = text = settings.read(path)
            for change in parts:
                text = change.apply(text)
            if text == before:
                del edits[path]
        return edits, [(p, t) for p, t in files if settings.read(p) != t]

    edits, files = todo(*plan(token if kept else "x" * 43))
    script = own_script()
    stale = settings.read(SCRIPT) != script.decode("utf-8")
    if not edits and not files and not stale:
        print("This computer is already connected, so nothing was changed.")
        report(chosen)
        settle(record)
        return 0
    print(f"This connects your agents on this computer to {APP} at {url}.\n\nIt will:")
    for agent in chosen:
        program = agent["program"]
        paths = {c.path for c in hook_changes(program)}
        own = own_file(program)
        for path in paths & set(edits):
            print(f"  {named(program) + ':':20}add the reporting hook to {path}")
        if own and own in files:
            print(f"  {named(program) + ':':20}write its hook file {own[0]}")
    if rr.CONFIG in edits:
        who = ", ".join(a["name"] for a in chosen)
        print(f"  {'Reporter settings:':20}keep this computer's access in {rr.CONFIG}")
        print(f"  {'':20}(reports as {who})")
    if stale:
        print(f"  {'Reporter:':20}put it in {SCRIPT}")
    print(
        f"  {'Record:':20}keep what was changed in {RECORD}\n\n"
        "Nothing else in those files changes, and a copy of each is kept beside it."
    )
    if not ask("Go ahead?"):
        print("Nothing was changed.")
        return 1
    # Each file written: (path, text before, text after, the changes in it).
    written: list[tuple[str, str | None, str, list[dict]]] = []
    claimed = False

    def put(
        path: str, before: str | None, after: str, private: bool, *made: dict
    ) -> None:
        if before is not None and path != SCRIPT:
            settings.back_up(path, LABEL)
        mode = 0o600 if private else settings.mode_of(path) or 0o644
        settings.write(path, after, mode)
        if private:
            rr.owner_only(path)
        written.append((path, before, after, list(made)))

    try:
        save_record(record)  # first: a record that cannot be kept must not use the code
        if not kept:
            status, answer = call(url, {"code": code, "name": socket.gethostname()})
            if status != 200:
                raise Refused(str(answer.get("error") or f"it answered {status}"))
            token, claimed = answer["token"], True
            if record.get("token"):
                record["former"].append([record["url"], record["token"]])
            record.update(url=url, token=token, name=answer["name"])
            edits, files = todo(*plan(token))
        record["own"].setdefault(SCRIPT, settings.read(SCRIPT))
        for path, _ in files:
            record["own"].setdefault(path, settings.read(path))
        save_record(record)  # before any change, so a run cut off can be repaired
        if stale:
            put(SCRIPT, settings.read(SCRIPT), script.decode("utf-8"), False)
        for path, text in files:
            put(path, settings.read(path), text, False)
        for path, parts in edits.items():
            before = text = settings.read(path)
            known = record["files"].setdefault(
                path, {"made": before is None, "changes": []}
            )
            made = []
            for change in parts:
                after = change.apply(text)
                if after != text:
                    made.append(change.before(text, after))
                    note(known["changes"], dict(made[-1]))
                text = after
            save_record(record)
            put(path, before, text or "", path == rr.CONFIG, *made)
        report(chosen)
        settle(record)
    except BaseException:
        if claimed:
            release(url, token)
        left = []
        for path, before, after, made in reversed(written):
            try:
                if settings.read(path) != after:  # its program has changed it since
                    take_out(path, before is None, made)
                elif before is None:
                    os.remove(path)
                else:
                    settings.write(path, before, settings.mode_of(path) or 0o600)
            except (OSError, Refused) as err:
                left.append(str(err))
        if left:
            # The record stays, so the disconnect command can finish this.
            print(
                "It did not work, and not every change could be undone: "
                f"{'; '.join(left)}. "
                "Run the disconnect command from the Computers page."
            )
            raise
        if earlier is None:
            drop_record()
            drop_copies()
        else:
            save_private(RECORD, earlier)
        if written:
            print("It did not work, so the changes were undone.")
        raise
    print("Done. New sessions report their runs.")
    after_words(chosen)
    return 0


def note(changes: list[dict], new: dict) -> None:
    """Keep what was there before the first change, and what the last one wrote."""
    old = next((c for c in changes if c["keys"] == new["keys"]), None)
    if old is None:
        changes.append(new)
    else:
        old.update(value=new["value"], after=new["after"])


def after_words(chosen: list[dict]) -> None:
    programs = [a["program"] for a in chosen]
    if "codex" in programs:
        print("In Codex, run /hooks once and trust the new hooks.")
    for program in programs:
        if program not in rr.AUTOMATIC:
            print(
                f"{named(program)} has no hook. Report its runs with: "
                f'"{rr.HOOK_PYTHON}" "{SCRIPT}" --agent {program} '
                "--outcome pass|fail|partial"
            )
    if any(p in rr.AUTOMATIC for p in programs):
        files = [RULES_FILES[p] for p in programs if p in RULES_FILES]
        where = " and ".join(files) or "its rules file"
        print(
            "A run is recorded when an agent ends its work with a verdict. To have "
            f"it do that, add this line to {where}:\n\n  {RULE}\n"
        )


def report(chosen: list[dict]) -> None:
    """Read the settings back and use them as the hook will."""
    config = rr.load_config()
    for agent in chosen:
        program = agent["program"]
        own = rr.agent_config(config, program)
        status, body = rr.http(
            "GET", own.get("webhook_url", ""), None, False, 20, own.get("token")
        )
        if status != 200:
            answer = rr._read_json_bytes(body.encode())
            why = answer.get("error") if isinstance(answer, dict) else body[:160]
            raise Refused(f"Home Assistant refused {named(program)}: {why or status}")
        rr.fetch_settings(own, program)
        print(f"  {named(program)}: connected, reports as {agent['name']}")


def disconnect() -> int:
    record = load_record()
    accesses = [*record["former"], [record.get("url", ""), record.get("token", "")]]
    accesses = [access for access in accesses if access[1]]
    if not accesses:
        print(
            f"This computer was not connected to {APP} with its command, so there is "
            "nothing to remove."
        )
        return 0
    print(f"This disconnects this computer from {APP}.\n\nIt will:")
    for path in record["files"]:
        print(f"  take out of {path} what was added")
    for path, before in record["own"].items():
        print(f"  {'delete' if before is None else 'put back the earlier'} {path}")
    print(
        f"  end this computer's access and delete {RECORD}\n\n"
        "Nothing else changes, and no recorded run is deleted."
    )
    if not ask("Go ahead?"):
        print("Nothing was changed.")
        return 1
    for path, known in record["files"].items():
        take_out(path, known["made"], known["changes"])
    for path, before in record["own"].items():
        if before is not None:
            settings.write(path, before, settings.mode_of(path) or 0o644)
        elif settings.read(path) is not None:
            os.remove(path)
    drop_copies()
    unended = [url for url, token in accesses if not release(url, token)]
    drop_record()
    folders = [os.path.dirname(path) for path in record["own"]]
    for folder in [rr.STATE_DIR, *folders, rr.INSTALL_DIR]:
        with contextlib.suppress(OSError):  # when nothing is left in it
            os.rmdir(folder)
    for url in unended:
        print(
            f"{url} did not answer, so also press Disconnect for this "
            "computer on its Computers page."
        )
    print(f"Done. The copies named *.before-{LABEL}-* are yours to keep or delete.")
    if os.path.isdir(rr.STATE_DIR):
        print(f"The reporter's own log stays in {rr.STATE_DIR}.")
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        if len(argv) == 3 and argv[0] == "connect":
            return connect(argv[1], argv[2])
        if len(argv) == 2 and argv[0] == "disconnect":
            return disconnect()
        print(__doc__)
        return 2
    except Refused as err:
        print(f"{err}.")
        return 1
    except OSError as err:
        print(f"{err.filename or 'A file'} could not be changed ({err.strerror}).")
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

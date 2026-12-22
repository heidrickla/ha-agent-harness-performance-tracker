"""The reporter's harness report: once per version, a missing tool, the size caps.

Loads installer/report_run.py by path and runs it against a stand-in for
agentsafe-harness, a script that answers `check` and `candidates` with canned
JSON and logs how it was called. Each rule has a test that fails without it.
"""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import sys

import pytest

from tests import test_reporter as base_tests
from tests.winposix import install_socketpair_escape

# The Home Assistant test plugin's per-test event loop needs socketpair on Windows.
install_socketpair_escape()

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
REPORTER = os.path.join(
    ROOT,
    "custom_components",
    "agent_harness_performance_tracker",
    "installer",
    "report_run.py",
)
spec = importlib.util.spec_from_file_location("report_run_harness", REPORTER)
rr = importlib.util.module_from_spec(spec)
sys.modules["report_run_harness"] = rr
spec.loader.exec_module(rr)

# The Codex hook flow's rollout and file writer.
rollout_lines = base_tests.rollout_lines
write = base_tests.write

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the stand-in tool is a shebang script"
)

VERSION = "sha256:0123456789abcdef0123"


def side(file="AGENTS.md", line=3, text="Never push without a yes."):
    return {"file": file, "line": line, "text": text}


def finding(kind="double-entry", **extra):
    return {
        "kind": kind,
        "how": "text",
        "a": side(),
        "b": side("records/rules-git.md", 40),
        "resolution": "Keep the rules-git.md line.",
        **extra,
    }


def check_doc(findings, **extra):
    return {
        "tool": "agentsafe-harness",
        "version": "sha256:cafe",
        "findings": findings,
        **extra,
    }


def candidates_doc(families=(), chains=(), **extra):
    return {
        "families": list(families),
        "chains": list(chains),
        "window": {"days": 7, "files": 31, "calls": 4210},
        **extra,
    }


def family(name="ssh", score=61, **extra):
    return {
        "family": name,
        "calls": 120,
        "score": score,
        "denials": 4,
        "retries": 6,
        "quoting": 1,
        "timeouts": 0,
        "popups": 0,
        "nonzero": 9,
        "examples": ["toolu_01ABCDEFGHIJKLMNOPQRSTUV"],
        **extra,
    }


def fake_tool(tmp_path, check, candidates, check_exit=1, cand_exit=0, sleep=0):
    """A program that prints the canned report for its first argument and logs the
    arguments it was called with next to itself."""
    exe = tmp_path / "bin" / "agentsafe-harness"
    exe.parent.mkdir(exist_ok=True)
    exe.write_text(
        f"#!{sys.executable}\n"
        "import json, sys, time\n"
        f"time.sleep({sleep})\n"
        f"log = open({str(exe.parent / 'calls.log')!r}, 'a')\n"
        "log.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "log.close()\n"
        f"docs = {{'check': ({json.dumps(check)!r}, {check_exit}), "
        f"'candidates': ({json.dumps(candidates)!r}, {cand_exit})}}\n"
        "text, code = docs[sys.argv[1]]\n"
        "sys.stdout.write(text)\n"
        "sys.exit(code)\n",
        encoding="utf-8",
    )
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return str(exe)


def calls(exe):
    log = os.path.join(os.path.dirname(exe), "calls.log")
    if not os.path.exists(log):
        return []
    with open(log, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home directory with a git project, for this module's copy of the reporter."""
    h = tmp_path / "home"
    (h / "proj" / ".git").mkdir(parents=True)
    monkeypatch.setattr(rr, "HOME", str(h))
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    monkeypatch.setattr(rr, "STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(rr, "CONFIG", str(tmp_path / "config.json"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    return h


class Posted(list):
    """The bodies posted, and the status the next post is answered with."""

    status = 200


@pytest.fixture
def posted(tmp_path, monkeypatch):
    """The state directory in a temporary tree, and every body the reporter posts."""
    monkeypatch.setattr(rr, "STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(rr, "CONFIG", str(tmp_path / "config.json"))
    bodies = Posted()

    def post(target, run):
        bodies.append(run)
        return bodies.status, '{"recorded": true}'

    monkeypatch.setattr(rr, "post", post)
    return bodies


TARGET = {"webhook_url": "https://ha.example.com/api/webhook/x"}


def report(exe, version=VERSION, force=False):
    return rr.harness_report(TARGET, "claude_code", version, exe, force)


def test_a_version_is_reported_once(tmp_path, posted):
    exe = fake_tool(tmp_path, check_doc([finding()]), candidates_doc([family()]))
    line, code = report(exe)
    assert code == 0
    assert line.startswith("harness report: 1 findings and 1 families sent")
    assert len(posted) == 1
    assert [c[0] for c in calls(exe)] == ["check", "candidates"]

    # The same version again: nothing runs and nothing is posted.
    line, code = report(exe)
    assert (line, code) == (f"harness report: {VERSION[:19]} already sent", 0)
    assert len(posted) == 1
    assert len(calls(exe)) == 2

    # A new version is reported; going back to the first one is too.
    report(exe, version="sha256:aaaaaaaaaaaaaaaaaaaa")
    assert len(posted) == 2
    report(exe)
    assert len(posted) == 3


def test_resend_reports_a_version_again(tmp_path, posted):
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc())
    report(exe)
    report(exe, force=True)
    assert len(posted) == 2


def test_the_memory_is_kept_per_agent(tmp_path, posted):
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc())
    rr.harness_report(TARGET, "claude_code", VERSION, exe)
    rr.harness_report(TARGET, "codex", VERSION, exe)
    assert len(posted) == 2
    assert os.path.exists(rr.harness_marker("claude_code"))
    assert os.path.exists(rr.harness_marker("codex"))


def test_the_tool_runs_with_json_output_and_the_week_window(tmp_path, posted):
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc())
    report(exe)
    assert calls(exe) == [
        ["check", "--agentsafe-out", "json"],
        ["candidates", "--days", "7", "--agentsafe-out", "json"],
    ]


def test_a_missing_tool_is_one_line_and_no_failure(tmp_path, posted, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    line, code = report(None)
    assert (line, code) == ("harness report: agentsafe-harness not found, skipped", 0)
    line, code = report(str(tmp_path / "nowhere" / "agentsafe-harness"))
    assert code == 0
    assert line.endswith("not found, skipped")
    assert posted == []
    # Nothing is remembered, so the version is reported once the tool is installed.
    assert not os.path.exists(rr.harness_marker("claude_code"))


def test_the_tool_on_the_path_is_found(tmp_path, posted, monkeypatch):
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc())
    monkeypatch.setenv("PATH", os.path.dirname(exe))
    line, code = report(None)
    assert code == 0
    assert "sent" in line
    assert len(posted) == 1


@pytest.mark.parametrize(
    ("kwargs", "words"),
    [
        ({"check_exit": 2}, "check exited 2"),
        ({"check_exit": 3}, "check exited 3"),
        ({"cand_exit": 2}, "candidates exited 2"),
    ],
)
def test_a_tool_that_could_not_read_its_sources_skips_the_report(
    tmp_path, posted, kwargs, words
):
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc(), **kwargs)
    line, code = report(exe)
    assert (line, code) == (f"harness report: {words}, skipped", 0)
    assert posted == []
    assert not os.path.exists(rr.harness_marker("claude_code"))


def test_a_tool_that_prints_no_json_skips_the_report(tmp_path, posted):
    exe = fake_tool(tmp_path, "not json", candidates_doc())
    # The stand-in dumps its canned value; a plain string is not a JSON document.
    line, code = report(exe)
    assert code == 0
    assert "printed no JSON object" in line
    assert posted == []


def test_a_tool_that_takes_too_long_skips_the_report(tmp_path, posted, monkeypatch):
    monkeypatch.setattr(rr, "TOOL_TIMEOUT_S", {"check": 0.3, "candidates": 0.3})
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc(), sleep=3)
    line, code = report(exe)
    assert (line, code) == ("harness report: check took longer than 0.3 s, skipped", 0)
    assert posted == []


def test_a_refused_post_fails_and_is_retried_next_time(tmp_path, posted):
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc())
    posted.status = 400
    line, code = report(exe)
    assert code == 1
    assert line.startswith("harness report: 400")
    assert not os.path.exists(rr.harness_marker("claude_code"))
    posted.status = 200
    assert report(exe)[1] == 0
    assert len(posted) == 2


def test_the_payload_names_the_kind_the_version_and_the_checker(tmp_path, posted):
    exe = fake_tool(tmp_path, check_doc([finding()]), candidates_doc([family()]))
    report(exe)
    (body,) = posted
    assert body["kind"] == "harness_report"
    assert body["harness_version"] == VERSION
    assert body["check_version"] == "sha256:cafe"
    assert body["id_scheme"] == 1
    assert body["findings_total"] == 1
    assert body["finding_ids"] == [rr.finding_id(finding())]
    assert body["finding_counts"] == {"double-entry": 1}
    assert body["families"][0]["family"] == "ssh"
    assert body["window"] == {"days": 7, "files": 31, "calls": 4210}


def test_the_payload_carries_only_the_named_fields(tmp_path, posted):
    secret = "ghp_notarealtokenbutshapedlikeone0123456789"
    noisy_finding = finding(env={"TOKEN": secret}, command=f"curl -H {secret}")
    noisy_finding["a"]["argv"] = [secret]
    noisy_family = family(args=[secret], cwd="C:/Users/someone", env={"K": secret})
    doc = check_doc([noisy_finding], cwd=secret, patch={"path": secret})
    exe = fake_tool(tmp_path, doc, candidates_doc([noisy_family], note=secret))
    report(exe)
    (body,) = posted
    assert secret not in json.dumps(body)
    assert set(body) == {
        "kind",
        "harness_version",
        "id_scheme",
        "check_version",
        "findings_total",
        "finding_ids",
        "findings",
        "finding_counts",
        "families",
        "chains",
        "window",
    }
    assert set(body["findings"][0]) == {"kind", "how", "a", "b", "resolution"}
    assert set(body["findings"][0]["a"]) == {"file", "line", "text"}
    assert set(body["families"][0]) == {
        "family",
        "calls",
        "score",
        "examples",
        *rr.FAMILY_COUNTS,
    }


def test_the_findings_are_capped_and_every_id_is_sent(tmp_path, posted):
    many = [
        finding(a=side(text=f"rule {n}"), b=side(text=f"rule {n}"))
        for n in range(rr.REPORT_FINDINGS + 30)
    ]
    exe = fake_tool(tmp_path, check_doc(many), candidates_doc())
    report(exe)
    (body,) = posted
    assert len(body["findings"]) == rr.REPORT_FINDINGS
    assert len(body["finding_ids"]) == rr.REPORT_FINDINGS + 30
    assert body["findings_total"] == rr.REPORT_FINDINGS + 30
    assert body["finding_counts"] == {"double-entry": rr.REPORT_FINDINGS + 30}


def test_the_ids_are_capped_and_the_total_says_how_many_there_were(
    tmp_path, posted, monkeypatch
):
    monkeypatch.setattr(rr, "REPORT_IDS", 40)
    many = [finding(a=side(text=f"rule {n}")) for n in range(55)]
    exe = fake_tool(tmp_path, check_doc(many), candidates_doc())
    report(exe)
    (body,) = posted
    assert len(body["finding_ids"]) == 40
    assert body["findings_total"] == 55


def test_the_detail_kept_is_the_worst_kind_first(tmp_path, posted, monkeypatch):
    monkeypatch.setattr(rr, "REPORT_FINDINGS", 2)
    docs = [
        finding(kind="size", a=side("budget", 0, "12 KB"), b=None),
        finding(kind="double-entry", a=side(text="dup")),
        finding(kind="contradiction", a=side(text="clash")),
        finding(kind="drift", a=side(text="skew")),
    ]
    exe = fake_tool(tmp_path, check_doc(docs), candidates_doc())
    report(exe)
    (body,) = posted
    assert [f["kind"] for f in body["findings"]] == ["contradiction", "drift"]
    assert body["finding_counts"] == {
        "size": 1,
        "double-entry": 1,
        "contradiction": 1,
        "drift": 1,
    }


def test_a_finding_seen_twice_is_one_id(tmp_path, posted):
    exe = fake_tool(tmp_path, check_doc([finding(), finding()]), candidates_doc())
    report(exe)
    (body,) = posted
    assert body["findings_total"] == 1
    assert len(body["findings"]) == 1


def test_families_and_chains_are_capped_and_their_text_cut(tmp_path, posted):
    families = [family(f"f{n}", score=100 - n) for n in range(rr.REPORT_FAMILIES + 8)]
    families[0]["family"] = "x" * 300
    families[0]["examples"] = [f"toolu_{n:030d}" for n in range(40)]
    chains = [
        {"from": f"a{n}", "to": f"b{n}", "count": 9, "example": "y" * 90}
        for n in range(rr.REPORT_CHAINS + 8)
    ]
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc(families, chains))
    report(exe)
    (body,) = posted
    assert len(body["families"]) == rr.REPORT_FAMILIES
    assert len(body["chains"]) == rr.REPORT_CHAINS
    assert len(body["families"][0]["family"]) == 80
    assert len(body["families"][0]["examples"]) == rr.REPORT_EXAMPLES
    assert all(len(e) <= 20 for e in body["families"][0]["examples"])
    assert len(body["chains"][0]["example"]) == 20


def test_a_long_finding_is_cut_to_the_text_size(tmp_path, posted):
    long = "word " * 400
    big = finding(a=side(file="d/" * 400, text=long), resolution=long, how=long)
    exe = fake_tool(tmp_path, check_doc([big]), candidates_doc())
    report(exe)
    (body,) = posted
    (sent,) = body["findings"]
    assert len(sent["a"]["text"]) == rr.REPORT_TEXT
    assert len(sent["a"]["file"]) == rr.REPORT_TEXT
    assert len(sent["resolution"]) == rr.REPORT_TEXT
    assert len(sent["how"]) == 200
    assert "\n" not in sent["a"]["text"]


def test_an_unknown_kind_or_a_finding_with_no_file_is_left_out(tmp_path, posted):
    docs = [
        finding(kind="mystery"),
        finding(a=side(file="")),
        "not a finding",
        finding(),
    ]
    exe = fake_tool(tmp_path, check_doc(docs), candidates_doc())
    report(exe)
    (body,) = posted
    assert body["findings_total"] == 1


def test_the_id_ignores_what_a_line_number_would_change():
    one = finding(a=side(line=3))
    two = finding(a=side(line=300))
    assert rr.finding_id(one) == rr.finding_id(two)
    swapped = {**one, "a": one["b"], "b": one["a"]}
    assert rr.finding_id(swapped) == rr.finding_id(one)


# ---------------------------------------------------------------- the command
@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    """A configured agent and a recording stand-in for the network."""
    monkeypatch.setattr(rr, "STATE_DIR", str(tmp_path / "state"))
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps({"webhook_url": "https://ha.example.com/api/webhook/x"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(rr, "CONFIG", str(config))
    sent: list[tuple[str, dict | None]] = []

    def http(method, url, body, insecure, timeout=30, token=None):
        sent.append((method, body))
        return 200, "{}"

    monkeypatch.setattr(rr, "http", http)
    return sent


def posts(sent):
    return [body for method, body in sent if method == "POST"]


def test_the_command_posts_once_per_version(tmp_path, cli_env, capsys):
    exe = fake_tool(tmp_path, check_doc([finding()]), candidates_doc([family()]))
    argv = ["--harness-report", "--agentsafe-harness", exe, "--harness-version", "v1"]
    assert rr.cli(argv) == 0
    assert rr.cli(argv) == 0
    assert rr.cli([*argv[:-1], "v2"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("harness report: 1 findings and 1 families sent")
    assert out[1] == "harness report: v1 already sent"
    assert [b["harness_version"] for b in posts(cli_env)] == ["v1", "v2"]
    assert rr.cli([*argv, "--resend"]) == 0
    assert [b["harness_version"] for b in posts(cli_env)] == ["v1", "v2", "v1"]


def test_the_command_without_the_tool_prints_one_line_and_succeeds(
    tmp_path, cli_env, capsys, monkeypatch
):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert rr.cli(["--harness-report", "--harness-version", "v1"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "harness report: agentsafe-harness not found, skipped"
    ]
    assert posts(cli_env) == []


def test_the_command_with_no_harness_files_skips(
    tmp_path, cli_env, capsys, monkeypatch
):
    home = tmp_path / "home"
    (home / "proj" / ".git").mkdir(parents=True)
    monkeypatch.setattr(rr, "HOME", str(home))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    exe = fake_tool(tmp_path, check_doc([]), candidates_doc())
    code = rr.cli(
        ["--harness-report", "--agentsafe-harness", exe, "--cwd", str(home / "proj")]
    )
    assert code == 0
    assert "no harness files" in capsys.readouterr().out
    assert posts(cli_env) == []
    assert calls(exe) == []


def test_a_stop_and_a_session_start_run_no_harness_tool(tmp_path, home, monkeypatch):
    """The hook entry points never start the harness tool: a report is the
    command's, once per version, not a cost on every turn."""
    exe = fake_tool(tmp_path, check_doc([finding()]), candidates_doc([family()]))
    monkeypatch.setenv("PATH", os.path.dirname(exe))
    monkeypatch.setattr(rr, "post", lambda cfg, run: (200, "{}"))
    monkeypatch.setattr(rr, "http", lambda *a, **k: (200, "{}"))
    write(rr.CONFIG, {"agents": {"codex": {"webhook_url": TARGET["webhook_url"]}}})
    os.makedirs(rr.STATE_DIR, exist_ok=True)
    write(rr.settings_path("codex"), {"selection": "automatic"})
    write(str(home / ".codex" / "AGENTS.md"), "rules")
    rollout = home / ".codex" / "sessions" / "2026" / "rollout-s.jsonl"
    write(str(rollout), "\n".join(json.dumps(x) for x in rollout_lines()) + "\n")
    base = {
        "session_id": "s",
        "transcript_path": str(rollout),
        "cwd": str(home / "proj"),
    }
    for event in ("SessionStart", "UserPromptSubmit", "Stop", "SessionEnd"):
        rr.handle({**base, "hook_event_name": event, "prompt": "ship it"})
    assert calls(exe) == []

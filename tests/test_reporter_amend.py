"""`report_run.py --amend`: one past verdict corrected through the webhook."""

from __future__ import annotations

import importlib.util
import json
import os
import sys

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
REPORTER = os.path.join(
    ROOT,
    "custom_components",
    "agent_harness_performance_tracker",
    "installer",
    "report_run.py",
)
spec = importlib.util.spec_from_file_location("report_run", REPORTER)
rr = importlib.util.module_from_spec(spec)
sys.modules["report_run_amend"] = rr
spec.loader.exec_module(rr)


@pytest.fixture
def sent(tmp_path, monkeypatch):
    """A configured agent and a recording stand-in for the network."""
    monkeypatch.setattr(rr, "STATE_DIR", str(tmp_path / "state"))
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps({"webhook_url": "https://ha.example.com/api/webhook/x"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(rr, "CONFIG", str(config))
    calls: list[tuple[str, dict | None]] = []

    def http(method, url, body, insecure, timeout=30, token=None):
        calls.append((method, body))
        return 200, '{"amended": true}'

    monkeypatch.setattr(rr, "http", http)
    return calls


def test_amend_posts_the_correction_and_nothing_else(sent, capsys):
    code = rr.cli(
        ["--amend", "t1", "--outcome", "fail", "--reason", "agents still running"]
    )
    assert code == 0
    assert sent == [
        (
            "POST",
            {
                "kind": "amend_run",
                "task_id": "t1",
                "outcome": "fail",
                "reason": "agents still running",
            },
        )
    ]
    assert capsys.readouterr().out.startswith("200 ")


def test_amend_names_the_run_when_given(sent):
    argv = ["--amend", "t1", "--run", "k2", "--outcome", "pass", "--reason", "fine"]
    assert rr.cli(argv) == 0
    ((_, body),) = sent
    assert body["run"] == "k2"


@pytest.mark.parametrize(
    "argv",
    [
        ["--amend", "t1", "--outcome", "fail"],
        ["--amend", "t1", "--outcome", "fail", "--reason", "  "],
        ["--amend", "t1", "--outcome", "fail", "--reason", "two\nlines"],
        ["--amend", "t1", "--reason", "why"],
        ["--run", "k2", "--outcome", "fail", "--reason", "why"],
    ],
)
def test_amend_without_its_parts_is_refused_and_posts_nothing(sent, argv):
    with pytest.raises(SystemExit) as err:
        rr.cli(argv)
    assert err.value.code == 2
    assert sent == []


def test_a_refused_amendment_exits_nonzero(sent, monkeypatch, capsys):
    monkeypatch.setattr(
        rr, "http", lambda *a, **k: (400, '{"refused": "unknown_task"}')
    )
    assert rr.cli(["--amend", "x", "--outcome", "fail", "--reason", "why"]) == 1
    assert "unknown_task" in capsys.readouterr().out


def test_a_connected_computers_access_is_only_sent_over_a_checked_connection(
    monkeypatch,
):
    contexts = []

    def urlopen(_request, timeout, context):
        contexts.append(context)
        raise OSError("no network in a test")

    monkeypatch.setattr(rr.urllib.request, "urlopen", urlopen)
    rr.http("POST", "https://ha.test/x", {}, True)
    rr.http("POST", "https://ha.test/x", {}, True, token="t" * 43)
    assert contexts[0].verify_mode == rr.ssl.CERT_NONE
    assert contexts[1] is None  # Python's own default, which checks

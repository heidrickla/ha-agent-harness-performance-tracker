"""The harness report: schema, issues over versions, the entities, both entry points.

A report is what `agentsafe-harness check` and `candidates` found, posted with the
harness version. Each rule has a test that fails when the rule is removed.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from http import HTTPStatus
from typing import Any

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.agent_harness_performance_tracker.const import (
    CONF_RETENTION,
    DOMAIN,
    EVENT_HARNESS_REPORT,
    SHOWN_FAMILIES,
    SHOWN_ISSUES,
    SHOWN_TEXT,
)
from custom_components.agent_harness_performance_tracker.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.agent_harness_performance_tracker.harness_issues import (
    finding_id,
)
from custom_components.agent_harness_performance_tracker.schema import validate_report

from .conftest import WEBHOOK_ID, run

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REPORTER = os.path.join(
    ROOT,
    "custom_components",
    "agent_harness_performance_tracker",
    "installer",
    "report_run.py",
)
URL = f"/api/webhook/{WEBHOOK_ID}"
OPEN = "open_harness_issues"
RESOLVED = "resolved_harness_issues"
TROUBLE = "top_tool_call_trouble"

_spec = importlib.util.spec_from_file_location("report_run_for_ha", REPORTER)
reporter = importlib.util.module_from_spec(_spec)
sys.modules["report_run_for_ha"] = reporter
_spec.loader.exec_module(reporter)


def side(file: str = "AGENTS.md", line: int = 3, text: str = "Never push.") -> dict:
    return {"file": file, "line": line, "text": text}


def finding(
    kind: str = "double-entry", text: str = "Never push.", **extra: Any
) -> dict:
    return {
        "kind": kind,
        "how": "text",
        "a": side(text=text),
        "b": side("records/rules-git.md", 40, text),
        "resolution": "Keep the rules-git.md line.",
        **extra,
    }


def family(name: str = "ssh", score: int = 61, **extra: Any) -> dict:
    return {"family": name, "calls": 120, "score": score, "denials": 4, **extra}


def report(
    version: str, findings: list[dict] | None = None, **extra: Any
) -> dict[str, Any]:
    """A report whose ids are those of its findings."""
    findings = findings if findings is not None else []
    ids = sorted({finding_id(f) for f in findings})
    return {
        "harness_version": version,
        "findings_total": len(ids),
        "finding_ids": ids,
        "findings": findings,
        "families": [family()],
        "chains": [],
        **extra,
    }


async def _setup(hass: HomeAssistant, entry: MockConfigEntry, **options: Any) -> None:
    entry.add_to_hass(hass)
    if options:
        hass.config_entries.async_update_entry(entry, options=options)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _record(
    hass: HomeAssistant, entry: MockConfigEntry, body: dict[str, Any]
) -> dict[str, Any]:
    return await hass.services.async_call(
        DOMAIN,
        "record_harness_report",
        {"config_entry_id": entry.entry_id, **body},
        blocking=True,
        return_response=True,
    )


def _state(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> Any:
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert entity_id, key
    state = hass.states.get(entity_id)
    assert state is not None
    return state


# ----------------------------------------------------------------- the schema
def test_a_report_is_filled_in_with_its_defaults() -> None:
    out = validate_report(
        {
            "harness_version": "v1",
            "findings_total": 1,
            "finding_ids": ["0123456789abcdef"],
            "findings": [{"kind": "size", "a": side("budget", 0, "12 KB")}],
            "families": [{"family": "ssh", "calls": 3, "score": 9}],
            "chains": [],
        }
    )
    assert out["id_scheme"] == 1
    assert out["finding_counts"] == {}
    assert out["findings"][0]["b"] is None
    assert out["findings"][0]["how"] == ""
    assert out["families"][0]["denials"] == 0
    assert out["families"][0]["examples"] == []


@pytest.mark.parametrize(
    ("change", "path"),
    [
        ({"harness_version": ""}, "harness_version"),
        ({"findings_total": "many"}, "findings_total"),
        ({"findings_total": -1}, "findings_total"),
        ({"finding_ids": ["NOT-AN-ID"]}, "finding_ids"),
        ({"finding_ids": ["0123456789abcde"]}, "finding_ids"),
        ({"id_scheme": 2}, "id_scheme"),
        ({"findings": [{"kind": "mystery", "a": side()}]}, "findings"),
        ({"findings": [{"kind": "size"}]}, "findings"),
        (
            {"findings": [{"kind": "size", "a": {"file": "", "line": 1, "text": ""}}]},
            "findings",
        ),
        ({"finding_counts": {"mystery": 1}}, "finding_counts"),
        ({"families": [{"family": "ssh", "calls": -1, "score": 1}]}, "families"),
        ({"chains": [{"from": "git", "count": 1}]}, "chains"),
        ({"families": "ssh"}, "families"),
        ({"typo_field": 1}, "typo_field"),
    ],
)
def test_a_bad_report_names_the_field(change: dict[str, Any], path: str) -> None:
    with pytest.raises(vol.Invalid) as err:
        validate_report({**report("v1"), **change})
    assert str(err.value.path[0]) == path


def test_the_report_is_bounded() -> None:
    from custom_components.agent_harness_performance_tracker import const

    many = report("v1")
    many["findings"] = [
        finding(text=f"rule {n}") for n in range(const.MAX_REPORT_FINDINGS + 1)
    ]
    with pytest.raises(vol.Invalid):
        validate_report(many)
    many = report("v1")
    many["finding_ids"] = ["0123456789abcdef"] * (const.MAX_REPORT_IDS + 1)
    with pytest.raises(vol.Invalid):
        validate_report(many)
    many = report("v1")
    many["families"] = [family(f"f{n}") for n in range(const.MAX_REPORT_FAMILIES + 1)]
    with pytest.raises(vol.Invalid):
        validate_report(many)
    many = report("v1")
    many["chains"] = [
        {"from": "a", "to": "b", "count": 1} for _ in range(const.MAX_REPORT_CHAINS + 1)
    ]
    with pytest.raises(vol.Invalid):
        validate_report(many)


def test_a_newer_checker_adds_keys_inside_a_report_without_breaking_it() -> None:
    body = report("v1", [finding(severity="high")])
    body["findings"][0]["a"]["column"] = 4
    body["families"][0]["new_count"] = 2
    body["window"] = {"days": 7, "extra": 1}
    out = validate_report(body)
    assert "severity" not in out["findings"][0]
    assert "column" not in out["findings"][0]["a"]
    assert "new_count" not in out["families"][0]
    assert out["window"] == {"days": 7}


# ------------------------------------------- the reporter and the integration agree
SAMPLES = [
    finding(),
    finding(
        "drift", "Skill  differs\tin text.", a={**side(), "file": "C:\\Users\\x\\a.md"}
    ),
    finding("size", "12 KB", b=None, a=side("AGENTS.md", 0, "12 KB")),
    finding(
        "stale-quote", "Ünïcode ΣΊΣΥΦΟΣ rule", b=side("b.md", 9, "ünïcode σίσυφος RULE")
    ),
]


@pytest.mark.parametrize("sample", SAMPLES)
def test_the_reporter_and_the_integration_make_the_same_id(sample: dict) -> None:
    assert reporter.finding_id(sample) == finding_id(sample)
    swapped = {**sample, "a": sample["b"] or sample["a"], "b": sample["a"]}
    assert reporter.finding_id(swapped) == finding_id(swapped)


def test_what_the_reporter_sends_the_integration_accepts() -> None:
    check = {
        "version": "sha256:cafe",
        "findings": [dict(f) for f in SAMPLES] + [finding(text="x" * 900)],
    }
    ranking = {
        "families": [
            {
                "family": "ssh",
                "calls": 9,
                "score": 12,
                "denials": 1,
                "examples": ["toolu_01"],
            }
        ],
        "chains": [{"from": "git", "to": "gh", "count": 6, "example": "toolu_02"}],
        "window": {"days": 7, "files": 3, "calls": 99},
    }
    body = {
        "harness_version": "sha256:0123456789abcdef0123",
        "id_scheme": reporter.ID_SCHEME,
        "check_version": "sha256:cafe",
        **reporter.compact_check(check),
        **reporter.compact_candidates(ranking),
    }
    out = validate_report(body)
    assert out["findings_total"] == len(SAMPLES) + 1
    # The ids the reporter listed are the ids the integration makes of the detail.
    assert {finding_id(f) for f in out["findings"]} == set(out["finding_ids"])


# ------------------------------------------------------------------ the webhook
async def test_the_webhook_records_a_report_and_answers_what_changed(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    events = async_capture_events(hass, EVENT_HARNESS_REPORT)
    client = await hass_client_no_auth()
    first = finding(text="one")
    resp = await client.post(
        URL,
        json={"kind": "harness_report", **report("v1", [first, finding(text="two")])},
    )
    assert resp.status == HTTPStatus.OK
    assert await resp.json() == {
        "recorded": True,
        "kind": "harness_report",
        "harness_version": "v1",
        "opened": 2,
        "reopened": 0,
        "resolved": 0,
        "open": 2,
        "resolved_by_version": 0,
    }
    resp = await client.post(
        URL, json={"kind": "harness_report", **report("v2", [first])}
    )
    assert (await resp.json())["resolved"] == 1
    await hass.async_block_till_done()
    assert [e.data["resolved"] for e in events] == [0, 1]
    assert events[1].data["harness_version"] == "v2"
    assert events[1].data["agent"] == config_entry.title
    assert _state(hass, config_entry, OPEN).state == "1"
    assert _state(hass, config_entry, RESOLVED).state == "1"


async def test_the_webhook_refuses_a_bad_report_naming_the_field(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_client_no_auth()
    bad = {"kind": "harness_report", **report("v1"), "findings_total": "many"}
    resp = await client.post(URL, json=bad)
    assert resp.status == HTTPStatus.BAD_REQUEST
    assert (await resp.json())["field"] == "findings_total"

    bad = {"kind": "harness_report", **report("v1", [finding()])}
    bad["findings"][0]["kind"] = "mystery"
    resp = await client.post(URL, json=bad)
    assert resp.status == HTTPStatus.BAD_REQUEST
    assert (await resp.json())["field"].startswith("findings.0.kind")
    await hass.async_block_till_done()
    assert _state(hass, config_entry, OPEN).state == "unknown"


async def test_a_body_with_no_kind_is_still_a_run_and_another_kind_is_refused(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_client_no_auth()
    resp = await client.post(URL, json=run(harness="v1"))
    assert (await resp.json())["recorded"] is True
    resp = await client.post(URL, json={"kind": "mystery", **run(harness="v1")})
    assert resp.status == HTTPStatus.BAD_REQUEST
    assert (await resp.json())["field"] == "kind"


# ------------------------------------------------------------------- the action
async def test_the_action_records_a_report_and_answers_the_counts(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    one = finding(text="one")
    answer = await _record(hass, config_entry, report("v1", [one]))
    assert answer == {
        "harness_version": "v1",
        "opened": 1,
        "reopened": 0,
        "resolved": 0,
        "open": 1,
        "resolved_by_version": 0,
    }
    answer = await _record(hass, config_entry, report("v2"))
    assert answer["resolved"] == 1
    assert answer["resolved_by_version"] == 1
    answer = await _record(hass, config_entry, report("v3", [one]))
    assert (answer["reopened"], answer["resolved_by_version"]) == (1, 0)


async def test_the_action_refuses_an_unknown_entry_and_an_unloaded_one(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            "record_harness_report",
            {"config_entry_id": "nope", **report("v1")},
            blocking=True,
            return_response=True,
        )
    assert err.value.translation_key == "entry_not_found"
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    with pytest.raises(ServiceValidationError) as err:
        await _record(hass, config_entry, report("v1"))
    assert err.value.translation_key == "not_loaded"


async def test_the_action_refuses_a_bad_report(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    with pytest.raises(vol.Invalid):
        await _record(hass, config_entry, {**report("v1"), "id_scheme": 2})
    with pytest.raises(vol.Invalid):
        await _record(
            hass,
            config_entry,
            {k: v for k, v in report("v1").items() if k != "harness_version"},
        )


# ----------------------------------------------------------------- the entities
async def test_the_entities_are_unknown_before_a_report(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    for key in (OPEN, RESOLVED, TROUBLE):
        assert _state(hass, config_entry, key).state == "unknown"


async def test_the_open_issues_sensor_counts_and_shows_the_top_ones(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    many = [finding(text=f"rule {n} " + "x" * 300) for n in range(SHOWN_ISSUES + 4)]
    many.append(finding("contradiction", text="clash"))
    await _record(
        hass,
        config_entry,
        report(
            "v1",
            many,
            finding_counts={"double-entry": SHOWN_ISSUES + 4, "contradiction": 1},
        ),
    )
    state = _state(hass, config_entry, OPEN)
    assert state.state == str(SHOWN_ISSUES + 5)
    attrs = state.attributes
    assert attrs["harness_version"] == "v1"
    assert attrs["by_kind"] == {"contradiction": 1, "double-entry": SHOWN_ISSUES + 4}
    assert attrs["reported_by_kind"] == {
        "double-entry": SHOWN_ISSUES + 4,
        "contradiction": 1,
    }
    assert len(attrs["issues"]) == SHOWN_ISSUES
    # The worst kind comes first and every quoted text is cut.
    assert attrs["issues"][0]["kind"] == "contradiction"
    assert all(len(i["a"]["text"]) <= SHOWN_TEXT for i in attrs["issues"])
    assert attrs["issues"][0]["first_seen_version"] == "v1"
    assert attrs["reported_total"] == SHOWN_ISSUES + 5


async def test_the_open_issues_sensor_says_how_many_findings_had_no_detail(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    only_ids = report("v1", [finding(text="shown")])
    only_ids["finding_ids"] = sorted({*only_ids["finding_ids"], "0123456789abcdef"})
    only_ids["findings_total"] = 2
    await _record(hass, config_entry, only_ids)
    state = _state(hass, config_entry, OPEN)
    assert state.state == "1"
    assert state.attributes["without_detail"] == 1
    assert state.attributes["reported_total"] == 2


async def test_the_resolved_sensor_counts_only_what_the_current_version_closed(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    one, two, three = (finding(text=t) for t in ("one", "two", "three"))
    await _record(hass, config_entry, report("v1", [one, two, three]))
    await _record(hass, config_entry, report("v2", [two, three]))
    state = _state(hass, config_entry, RESOLVED)
    assert state.state == "1"
    assert state.attributes["harness_version"] == "v2"
    assert [i["a"]["text"] for i in state.attributes["issues"]] == ["one"]
    assert state.attributes["issues"][0]["resolved_in"] == "v2"
    await _record(hass, config_entry, report("v3", [three]))
    state = _state(hass, config_entry, RESOLVED)
    # v3 closed "two"; "one" was v2's and is counted in the total only.
    assert state.state == "1"
    assert [i["a"]["text"] for i in state.attributes["issues"]] == ["two"]
    assert state.attributes["resolved_total"] == 2
    await _record(hass, config_entry, report("v4", [three]))
    assert _state(hass, config_entry, RESOLVED).state == "0"


async def test_a_reappearing_finding_opens_its_issue_again(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    one = finding(text="one")
    await _record(hass, config_entry, report("v1", [one]))
    await _record(hass, config_entry, report("v2", []))
    assert _state(hass, config_entry, OPEN).state == "0"
    await _record(hass, config_entry, report("v3", [one]))
    state = _state(hass, config_entry, OPEN)
    assert state.state == "1"
    issue = state.attributes["issues"][0]
    assert issue["reopened"] == 1
    assert issue["first_seen_version"] == "v1"
    assert issue["resolved_in"] is None
    assert _state(hass, config_entry, RESOLVED).state == "0"


async def test_the_trouble_sensor_names_the_top_family_and_ranks_the_rest(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    families = [
        family(f"f{n}", score=90 - n, retries=n) for n in range(SHOWN_FAMILIES + 3)
    ]
    chains = [{"from": "git", "to": "gh", "count": 6}]
    await _record(
        hass,
        config_entry,
        report("v1", families=families, chains=chains, window={"days": 7, "calls": 50}),
    )
    state = _state(hass, config_entry, TROUBLE)
    assert state.state == "f0"
    assert state.attributes["score"] == 90
    assert [f["family"] for f in state.attributes["families"]] == [
        f"f{n}" for n in range(SHOWN_FAMILIES)
    ]
    assert state.attributes["families"][3]["retries"] == 3
    assert state.attributes["chains"] == chains
    assert state.attributes["window"]["days"] == 7
    # A later report with no trouble clears the state rather than keeping the old one.
    await _record(hass, config_entry, report("v2", families=[]))
    assert _state(hass, config_entry, TROUBLE).state == "unknown"


async def test_the_big_attributes_stay_out_of_the_history(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    from custom_components.agent_harness_performance_tracker.sensor import HarnessSensor

    assert {"issues", "families", "chains"} <= HarnessSensor._unrecorded_attributes


async def test_a_report_leaves_the_pass_rates_alone(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await hass.services.async_call(
        DOMAIN,
        "record_run",
        {"config_entry_id": config_entry.entry_id, **run(harness="v1", outcome="pass")},
        blocking=True,
    )
    await _record(hass, config_entry, report("v1", [finding()]))
    assert _state(hass, config_entry, "runs").state == "1"
    assert _state(hass, config_entry, "success_rate").state == "100.0"


# --------------------------------------------------- persistence and the bounds
async def test_the_issues_survive_a_reload(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    one = finding(text="one")
    await _record(hass, config_entry, report("v1", [one, finding(text="two")]))
    await _record(hass, config_entry, report("v2", [one]))
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, config_entry, OPEN).state == "1"
    state = _state(hass, config_entry, RESOLVED)
    assert state.state == "1"
    assert state.attributes["harness_version"] == "v2"
    # Reloaded issues carry on: v3 without "one" resolves it.
    await _record(hass, config_entry, report("v3"))
    assert _state(hass, config_entry, RESOLVED).state == "1"
    assert config_entry.runtime_data.store.issues


async def test_the_issues_are_bounded_by_the_retention_option(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry, **{CONF_RETENTION: 3})
    await _record(
        hass, config_entry, report("v1", [finding(text=f"rule {n}") for n in range(5)])
    )
    assert len(config_entry.runtime_data.store.issues) == 3
    # Resolved issues go first, so a bound never costs an open issue its place.
    await _record(
        hass, config_entry, report("v2", [finding(text=f"rule {n}") for n in range(2)])
    )
    issues = config_entry.runtime_data.store.issues
    assert len(issues) == 3
    assert sum(i["resolved_in"] is None for i in issues.values()) >= 2


async def test_the_report_is_stored_in_the_run_log_file(
    hass: HomeAssistant, config_entry: MockConfigEntry, hass_storage: dict[str, Any]
) -> None:
    await _setup(hass, config_entry)
    await _record(hass, config_entry, report("v1", [finding()]))
    await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    saved = hass_storage[f"{DOMAIN}.{config_entry.entry_id}"]["data"]
    assert len(saved["issues"]) == 1
    assert saved["harness_report"]["harness_version"] == "v1"
    assert saved["runs"] == []


# ------------------------------------------------------------------ diagnostics
async def test_diagnostics_hold_the_issues_and_redact_the_rule_text(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    secretive = finding(text="the lab box at home", resolution="Drop the lab box line.")
    await _record(
        hass, config_entry, report("v1", [secretive], families=[family("ssh")])
    )
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = json.dumps(diag)
    assert "the lab box at home" not in text
    assert "Drop the lab box line." not in text
    (issue,) = diag["harness"]["issues"]
    assert issue["a"]["text"] == "**REDACTED**"
    assert issue["b"]["text"] == "**REDACTED**"
    assert issue["resolution"] == "**REDACTED**"
    # The files, lines and versions stay: they are what a report about it needs.
    assert issue["a"]["file"] == "AGENTS.md"
    assert issue["first_seen_version"] == "v1"
    assert diag["harness"]["report"]["harness_version"] == "v1"
    assert diag["harness"]["report"]["families"][0]["family"] == "ssh"

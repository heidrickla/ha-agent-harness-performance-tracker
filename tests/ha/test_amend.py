"""amend_run: one past verdict corrected, the original kept, the reason logged."""

from __future__ import annotations

import copy
from http import HTTPStatus
from typing import Any

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.agent_harness_performance_tracker.const import DOMAIN
from custom_components.agent_harness_performance_tracker.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import WEBHOOK_ID, run

PREFIX = "sensor.claude_code_on_a_workstation_"
URL = f"/api/webhook/{WEBHOOK_ID}"
REASON = "verdict given while background agents were still running"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _record(hass: HomeAssistant, entry_id: str, **fields: Any) -> None:
    await hass.services.async_call(
        DOMAIN,
        "record_run",
        {"config_entry_id": entry_id, **run(**fields)},
        blocking=True,
        return_response=True,
    )


async def _amend(hass: HomeAssistant, entry_id: str, **fields: Any) -> dict[str, Any]:
    return await hass.services.async_call(
        DOMAIN,
        "amend_run",
        {"config_entry_id": entry_id, **fields},
        blocking=True,
        return_response=True,
    )


async def test_amending_a_past_verdict_changes_what_the_figures_read(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _record(hass, config_entry.entry_id, outcome="pass", task_id="t1")
    await _record(hass, config_entry.entry_id, outcome="pass", task_id="t2")
    assert hass.states.get(PREFIX + "success_rate").state == "100.0"
    store = config_entry.runtime_data.store
    first = store.runs[0]["recorded_at"]

    response = await _amend(
        hass, config_entry.entry_id, task_id="t1", outcome="fail", reason=REASON
    )

    assert response["task_id"] == "t1"
    assert response["run"] == first
    assert response["from"] == "pass"
    assert response["to"] == "fail"
    assert response["run_count"] == 2
    # The statistics read the amended outcome; no run was added.
    assert hass.states.get(PREFIX + "runs").state == "2"
    assert hass.states.get(PREFIX + "success_rate").state == "50.0"
    amended = store.runs[0]
    assert amended["outcome"] == "fail"
    # The original verdict and the reason stay on the row.
    (entry,) = amended["amendments"]
    assert entry["from"] == "pass"
    assert entry["to"] == "fail"
    assert entry["reason"] == REASON
    assert entry["at"]
    assert amended["recorded_at"] == first
    # The latest run is untouched and says so.
    assert "amendments" not in store.runs[1]
    assert hass.states.get(PREFIX + "last_run").attributes["amended"] is False

    # A second amendment appends; the history survives a reload.
    await _amend(
        hass, config_entry.entry_id, task_id="t1", outcome="partial", reason="half"
    )
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    row = config_entry.runtime_data.store.runs[0]
    assert row["outcome"] == "partial"
    assert [(a["from"], a["to"]) for a in row["amendments"]] == [
        ("pass", "fail"),
        ("fail", "partial"),
    ]


async def test_the_latest_run_shows_it_was_amended(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _record(hass, config_entry.entry_id, outcome="pass", task_id="t1")
    await _amend(
        hass, config_entry.entry_id, task_id="t1", outcome="fail", reason=REASON
    )
    last = hass.states.get(PREFIX + "last_run")
    assert last.state == "fail"
    assert last.attributes["amended"] is True


async def test_an_unknown_task_is_refused_and_nothing_is_written(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _record(hass, config_entry.entry_id, outcome="pass", task_id="t1")
    before = copy.deepcopy(config_entry.runtime_data.store.runs)
    with pytest.raises(ServiceValidationError) as err:
        await _amend(
            hass, config_entry.entry_id, task_id="nope", outcome="fail", reason=REASON
        )
    assert err.value.translation_key == "unknown_task"
    assert err.value.translation_placeholders == {"task_id": "nope"}
    assert config_entry.runtime_data.store.runs == before


async def test_an_amendment_without_a_reason_is_refused(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _record(hass, config_entry.entry_id, outcome="pass", task_id="t1")
    before = copy.deepcopy(config_entry.runtime_data.store.runs)
    with pytest.raises(vol.Invalid):
        await _amend(hass, config_entry.entry_id, task_id="t1", outcome="fail")
    for reason in ("", "   ", "two\nlines"):
        with pytest.raises(vol.Invalid):
            await _amend(
                hass, config_entry.entry_id, task_id="t1", outcome="fail", reason=reason
            )
    assert config_entry.runtime_data.store.runs == before


async def test_a_task_with_several_runs_needs_the_run_named(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _record(hass, config_entry.entry_id, outcome="pass", task_id="t1")
    await _record(
        hass, config_entry.entry_id, outcome="pass", task_id="t1", run_key="k2"
    )
    await _record(
        hass, config_entry.entry_id, outcome="pass", task_id="t2", run_key="other"
    )
    store = config_entry.runtime_data.store
    first = store.runs[0]["recorded_at"]
    before = copy.deepcopy(store.runs)
    with pytest.raises(ServiceValidationError) as err:
        await _amend(
            hass, config_entry.entry_id, task_id="t1", outcome="fail", reason=REASON
        )
    assert err.value.translation_key == "ambiguous_task"
    assert err.value.translation_placeholders == {
        "task_id": "t1",
        "runs": f"{first}, k2",
    }
    # A run of another task, or no run at all, is refused by name.
    for name in ("other", "missing"):
        with pytest.raises(ServiceValidationError) as err:
            await _amend(
                hass,
                config_entry.entry_id,
                task_id="t1",
                run=name,
                outcome="fail",
                reason=REASON,
            )
        assert err.value.translation_key == "unknown_run"
        assert err.value.translation_placeholders == {"task_id": "t1", "run": name}
    assert store.runs == before

    response = await _amend(
        hass,
        config_entry.entry_id,
        task_id="t1",
        run="k2",
        outcome="fail",
        reason=REASON,
    )
    assert response["run"] == "k2"
    assert [r["outcome"] for r in store.runs] == ["pass", "fail", "pass"]


async def test_the_same_outcome_is_refused(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _record(hass, config_entry.entry_id, outcome="pass", task_id="t1")
    with pytest.raises(ServiceValidationError) as err:
        await _amend(
            hass, config_entry.entry_id, task_id="t1", outcome="pass", reason=REASON
        )
    assert err.value.translation_key == "same_outcome"
    assert "amendments" not in config_entry.runtime_data.store.runs[0]


async def test_the_webhook_amends_and_never_records_a_run(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_client_no_auth()
    await client.post(URL, json=run(outcome="pass", task_id="t1"))
    store = config_entry.runtime_data.store
    before = copy.deepcopy(store.runs)

    body = {"kind": "amend_run", "task_id": "t1", "outcome": "fail"}
    for bad in (
        body,
        {**body, "reason": " "},
        {**body, "task_id": "nope", "reason": REASON},
    ):
        resp = await client.post(URL, json=bad)
        assert resp.status == HTTPStatus.BAD_REQUEST
    assert (await resp.json())["refused"] == "unknown_task"
    assert store.runs == before

    resp = await client.post(URL, json={**body, "reason": REASON})
    assert resp.status == HTTPStatus.OK
    answer = await resp.json()
    assert answer["amended"] is True
    assert answer["from"] == "pass"
    assert answer["to"] == "fail"
    assert answer["run_count"] == 1
    assert answer["pass_rate"] == 0.0
    assert len(store.runs) == 1
    assert store.runs[0]["amendments"][0]["reason"] == REASON


async def test_diagnostics_keep_the_history_and_redact_the_reason(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _record(hass, config_entry.entry_id, outcome="pass", task_id="t1")
    await _amend(
        hass, config_entry.entry_id, task_id="t1", outcome="fail", reason=REASON
    )
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    assert REASON not in str(diag)
    (change,) = diag["last_runs"][0]["amendments"]
    assert (change["from"], change["to"]) == ("pass", "fail")

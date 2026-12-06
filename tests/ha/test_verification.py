"""Authenticated evidence for one outcome of a stored run."""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from typing import Any
from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.agent_harness_performance_tracker.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import WEBHOOK_ID, run
from .test_admin_actions import _call, _setup, _users

RUN_KEY = "run-for-evidence"
CI = {
    "kind": "ci",
    "target": "Forge tests",
    "reference": "https://forge.example/owner/repo/actions/runs/42",
    "outcome": "pass",
}
READBACK = {
    "kind": "readback",
    "target": "Tracker API",
    "reference": "probe-134",
    "outcome": "pass",
}
PREFIX = "sensor.claude_code_on_a_workstation_"


def _fields(entry: MockConfigEntry, **extra: Any) -> dict[str, Any]:
    return {"config_entry_id": entry.entry_id, "run_key": RUN_KEY, **extra}


async def test_only_administrators_and_automations_can_change_evidence(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    owner, member = await _users(hass)
    await _call(hass, "record_run", _fields(config_entry, **run(verified=True)), member)
    row = config_entry.runtime_data.store.runs[0]
    fields = _fields(config_entry, **CI)

    stored = await _call(hass, "verify_run", fields, owner)
    proof = stored["verification"]
    assert row["verification"] == {"ci": proof}
    for action, data in (
        ("verify_run", _fields(config_entry, **READBACK)),
        ("clear_run_verification", _fields(config_entry, verification=proof)),
    ):
        with pytest.raises(Unauthorized):
            await _call(hass, action, data, member)
        assert row["verification"] == {"ci": proof}

    clear_fields = _fields(config_entry, verification=proof)
    assert await _call(hass, "clear_run_verification", clear_fields, owner) == stored
    assert "verification" not in row
    assert row["verified"] is True
    stored = await _call(hass, "verify_run", fields, None)
    clear_fields = _fields(config_entry, verification=stored["verification"])
    assert await _call(hass, "clear_run_verification", clear_fields, None) == stored


async def test_verify_is_idempotent_and_clear_compares_the_stored_record(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _call(hass, "record_run", _fields(config_entry, **run()), None)
    sensor = PREFIX + "verified_rate"
    assert hass.states.get(sensor).state == "0.0"

    start = dt_util.utcnow()
    fields = _fields(config_entry, **CI)
    result = await _call(hass, "verify_run", fields, None)
    evidence = result["verification"]
    assert result == {
        "run_key": RUN_KEY,
        "verification": {**CI, "verified_at": evidence["verified_at"]},
    }
    assert start <= datetime.fromisoformat(evidence["verified_at"]) <= dt_util.utcnow()
    assert hass.states.get(sensor).state == "100.0"
    assert hass.states.get(PREFIX + "success_rate").state == "100.0"

    store = config_entry.runtime_data.store
    with patch.object(
        store._store, "async_save", wraps=store._store.async_save
    ) as save:
        assert await _call(hass, "verify_run", fields, None) == result
        save.assert_not_awaited()

    assert await hass.config_entries.async_reload(config_entry.entry_id)
    (row,) = config_entry.runtime_data.store.runs
    assert row["verification"] == {"ci": evidence}
    assert row["verified"] is False
    assert row["outcome"] == "pass"
    readback = await _call(hass, "verify_run", _fields(config_entry, **READBACK), None)
    assert row["verification"] == {"ci": evidence, "readback": readback["verification"]}
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diagnostics["last_runs"][0]["verification"] == {
        kind: {**proof, "target": "**REDACTED**", "reference": "**REDACTED**"}
        for kind, proof in row["verification"].items()
    }

    fields["reference"] += "-rerun"
    newer = await _call(hass, "verify_run", fields, None)
    for stale in (evidence, {**newer["verification"], "verified_at": "stale"}):
        with pytest.raises(ServiceValidationError) as err:
            await _call(
                hass,
                "clear_run_verification",
                _fields(config_entry, verification=stale),
                None,
            )
        assert err.value.translation_key == "verification_changed"
        assert row["verification"]["ci"] == newer["verification"]

    clear = _fields(config_entry, verification=newer["verification"])
    assert await _call(hass, "clear_run_verification", clear, None) == newer
    assert row["verification"] == {"readback": readback["verification"]}
    assert hass.states.get(sensor).state == "100.0"
    clear = _fields(config_entry, verification=readback["verification"])
    assert await _call(hass, "clear_run_verification", clear, None) == readback
    assert "verification" not in row
    assert hass.states.get(sensor).state == "0.0"
    assert hass.states.get(PREFIX + "success_rate").state == "100.0"
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    assert "verification" not in config_entry.runtime_data.store.runs[0]


async def test_history_review_keeps_original_verdict_and_harness_score(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _call(
        hass, "record_run", _fields(config_entry, **run(outcome="partial")), None
    )
    (row,) = config_entry.runtime_data.store.runs
    expected = {
        **READBACK,
        "outcome": "partial",
        "kind": "review_failed",
        "reference": "review of the archived sources",
    }
    closed = await _call(hass, "verify_run", _fields(config_entry, **expected), None)
    last_run = PREFIX + "last_run"
    assert hass.states.get(last_run).attributes["verification_status"] == (
        "verification_failed"
    )

    later = {**expected, "kind": "later_completion", "reference": "later pass run 44"}
    confirmed = await _call(hass, "verify_run", _fields(config_entry, **later), None)
    assert hass.states.get(last_run).attributes["verification_status"] == (
        "completed_later"
    )
    assert hass.states.get(PREFIX + "verified_rate").state == "0.0"
    assert row["outcome"] == "partial"
    assert row["verified"] is False

    await _call(
        hass,
        "clear_run_verification",
        _fields(config_entry, verification=confirmed["verification"]),
        None,
    )
    assert hass.states.get(last_run).attributes["verification_status"] == (
        "verification_failed"
    )
    await _call(
        hass,
        "clear_run_verification",
        _fields(config_entry, verification=closed["verification"]),
        None,
    )
    assert (
        hass.states.get(last_run).attributes["verification_status"] == "self_reported"
    )


async def test_owner_accepted_replaces_inconclusive_review(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _call(hass, "record_run", _fields(config_entry, **run(outcome="fail")), None)
    review = {**READBACK, "outcome": "fail", "kind": "review_failed"}
    await _call(hass, "verify_run", _fields(config_entry, **review), None)
    accepted = {**review, "kind": "owner_accepted", "reference": "owner approval"}
    result = await _call(hass, "verify_run", _fields(config_entry, **accepted), None)
    (row,) = config_entry.runtime_data.store.runs
    assert row["verification"] == {"owner_accepted": result["verification"]}
    assert row["outcome"] == "fail"
    assert hass.states.get(PREFIX + "last_run").attributes["verification_status"] == (
        "owner_accepted"
    )
    assert hass.states.get(PREFIX + "verified_rate").state == "0.0"
    assert (
        await _call(hass, "verify_run", _fields(config_entry, **accepted), None)
        == result
    )


async def test_a_run_without_a_key_can_use_its_recording_time(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _call(
        hass,
        "record_run",
        {"config_entry_id": config_entry.entry_id, **run()},
        None,
    )
    (row,) = config_entry.runtime_data.store.runs
    recorded_at = row["recorded_at"]
    result = await _call(
        hass, "verify_run", _fields(config_entry, **CI, run_key=recorded_at), None
    )
    proof = result["verification"]
    assert result["run_key"] == recorded_at
    assert row["verification"] == {"ci": proof}
    clear = _fields(config_entry, run_key=recorded_at, verification=proof)
    assert await _call(hass, "clear_run_verification", clear, None) == result
    assert "verification" not in row


async def test_failed_verify_and_clear_leave_evidence_ready_for_retry(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _call(hass, "record_run", _fields(config_entry, **run()), None)
    store = config_entry.runtime_data.store
    (row,) = store.runs
    fields = _fields(config_entry, **CI)
    with (
        patch.object(store._store, "async_save", side_effect=OSError("store failed")),
        pytest.raises(OSError, match="store failed"),
    ):
        await _call(hass, "verify_run", fields, None)
    assert "verification" not in row

    receipt = await _call(hass, "verify_run", fields, None)
    proof = receipt["verification"]
    assert row["verification"] == {"ci": proof}
    clear = _fields(config_entry, verification=proof)
    with (
        patch.object(store._store, "async_save", side_effect=OSError("store failed")),
        pytest.raises(OSError, match="store failed"),
    ):
        await _call(hass, "clear_run_verification", clear, None)
    assert row["verification"] == {"ci": proof}

    assert await _call(hass, "clear_run_verification", clear, None) == receipt
    assert "verification" not in row


async def test_verify_matches_the_exact_run_and_outcome(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    await _call(
        hass, "record_run", _fields(config_entry, **run(outcome="partial")), None
    )
    (row,) = config_entry.runtime_data.store.runs
    for key, error in (
        ("unknown", "verification_run_not_found"),
        (row["recorded_at"], "verification_run_not_found"),
        (f" {RUN_KEY}", "verification_run_not_found"),
        (RUN_KEY, "verification_outcome_mismatch"),
    ):
        with pytest.raises(ServiceValidationError) as err:
            await _call(
                hass, "verify_run", _fields(config_entry, **CI, run_key=key), None
            )
        assert err.value.translation_key == error
    assert row["outcome"] == "partial"
    assert "verification" not in row

    for extra in (
        {"kind": "manual"},
        {"target": ""},
        {"target": " "},
        {"target": "t" * 121},
        {"reference": "r" * 513},
        {"reference": "reference\0"},
        {"verified_at": dt_util.utcnow().isoformat()},
    ):
        data = _fields(config_entry, **{**CI, "outcome": "partial", **extra})
        with pytest.raises(vol.Invalid, match=next(iter(extra))):
            await _call(hass, "verify_run", data, None)
    assert "verification" not in row


async def test_reporting_cannot_forge_evidence(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_client_no_auth()
    url = f"/api/webhook/{WEBHOOK_ID}"
    forged = {**CI, "verified_at": dt_util.utcnow().isoformat()}
    record = run(task_id="task", run_key=RUN_KEY)

    with pytest.raises(vol.Invalid, match="verification"):
        await _call(
            hass, "record_run", _fields(config_entry, **run(verification=forged)), None
        )
    response = await client.post(url, json={**record, "verification": forged})
    assert response.status == HTTPStatus.BAD_REQUEST
    assert (await response.json())["field"] == "verification"
    assert (await client.post(url, json=record)).status == HTTPStatus.OK

    amend = {"task_id": "task", "outcome": "fail", "reason": "Corrected outcome"}
    with pytest.raises(vol.Invalid, match="verification"):
        await _call(
            hass,
            "amend_run",
            {"config_entry_id": config_entry.entry_id, **amend, "verification": forged},
            None,
        )
    response = await client.post(
        url, json={"kind": "amend_run", **amend, "verification": forged}
    )
    assert response.status == HTTPStatus.BAD_REQUEST
    assert (await response.json())["field"] == "verification"
    response = await client.post(
        url, json={"kind": "verify_run", **CI, "run_key": RUN_KEY}
    )
    assert response.status == HTTPStatus.BAD_REQUEST
    (row,) = config_entry.runtime_data.store.runs
    assert row["outcome"] == "pass"
    assert "verification" not in row


async def test_amend_then_restore_outcome_and_remove_each_drop_evidence(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_client_no_auth()
    payload = run(outcome="partial", task_id="task", verified=True)
    await _call(hass, "record_run", _fields(config_entry, **payload), None)
    store = config_entry.runtime_data.store
    (row,) = store.runs
    partial = _fields(config_entry, **{**CI, "outcome": "partial"})
    await _call(hass, "verify_run", partial, None)
    await _call(
        hass,
        "verify_run",
        _fields(config_entry, **{**READBACK, "outcome": "partial"}),
        None,
    )
    assert row["verification"].keys() == {"ci", "readback"}

    amend = {"task_id": "task", "run": RUN_KEY, "reason": "Corrected outcome"}
    response = await client.post(
        f"/api/webhook/{WEBHOOK_ID}",
        json={"kind": "amend_run", **amend, "outcome": "pass"},
    )
    assert response.status == HTTPStatus.OK
    assert row["outcome"] == "pass"
    assert row["verified"] is True
    assert "verification" not in row
    result = await _call(hass, "verify_run", _fields(config_entry, **READBACK), None)
    assert row["verification"] == {"readback": result["verification"]}

    await _call(
        hass,
        "amend_run",
        {"config_entry_id": config_entry.entry_id, **amend, "outcome": "partial"},
        None,
    )
    assert row["outcome"] == "partial"
    assert row["verified"] is True
    assert "verification" not in row

    await _call(hass, "verify_run", partial, None)
    removed = await _call(
        hass,
        "remove_runs",
        {"config_entry_id": config_entry.entry_id, "run_keys": [RUN_KEY]},
        None,
    )
    assert removed["removed"][0]["verification"] == row["verification"]
    await _call(hass, "record_run", _fields(config_entry, **payload), None)
    assert "verification" not in store.runs[0]

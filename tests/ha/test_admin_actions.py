"""Who may call which action: recording is open to every user, the four actions
that change stored history are for administrators, and an automation passes."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

import pytest
from homeassistant.auth.models import User
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import Unauthorized
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.agent_harness_performance_tracker.const import DOMAIN

from .conftest import run
from .test_harness_report import report

CALLERS = ("owner", "member", "automation")

# Each history action's fields for the run a caller owns, named by caller, so
# every allowed call has a run of its own to change.
HISTORY: dict[str, Callable[[str], dict[str, Any]]] = {
    "set_baseline": lambda _: {"harness_version": "v1"},
    "remove_runs": lambda who: {"run_keys": [who]},
    "retag_runs": lambda who: {"runs": {who: f"{who}-retagged"}},
    "amend_run": lambda who: {
        "task_id": who,
        "outcome": "fail",
        "reason": "verdict given before the work had finished",
    },
}


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _users(hass: HomeAssistant) -> tuple[User, User]:
    # The first person account is the owner, and the owner is an administrator.
    owner = await hass.auth.async_create_user("Owner")
    member = await hass.auth.async_create_user("Household", group_ids=["system-users"])
    assert owner.is_admin
    assert not member.is_admin
    return owner, member


async def _call(
    hass: HomeAssistant, action: str, data: dict[str, Any], user: User | None
) -> Any:
    return await hass.services.async_call(
        DOMAIN,
        action,
        data,
        blocking=True,
        return_response=True,
        context=Context(user_id=user.id if user else None),
    )


@pytest.mark.parametrize("action", list(HISTORY))
async def test_only_an_administrator_or_an_automation_may_change_history(
    hass: HomeAssistant, config_entry: MockConfigEntry, action: str
) -> None:
    await _setup(hass, config_entry)
    for who in CALLERS:
        await _call(
            hass,
            "record_run",
            {
                "config_entry_id": config_entry.entry_id,
                **run(harness="v1", outcome="pass", task_id=who, run_key=who),
            },
            None,
        )
    owner, member = await _users(hass)
    store = config_entry.runtime_data.store
    before = copy.deepcopy(store.runs)
    fields = HISTORY[action]

    with pytest.raises(Unauthorized):
        await _call(
            hass,
            action,
            {"config_entry_id": config_entry.entry_id, **fields("member")},
            member,
        )
    assert store.runs == before
    assert not config_entry.runtime_data.coordinator.data.baseline_pinned

    for who, user in (("owner", owner), ("automation", None)):
        response = await _call(
            hass,
            action,
            {"config_entry_id": config_entry.entry_id, **fields(who)},
            user,
        )
        assert response
    if action == "set_baseline":
        assert config_entry.runtime_data.coordinator.data.baseline_pinned
    else:
        assert store.runs != before


async def test_any_user_may_record_a_run_or_a_harness_report(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    _, member = await _users(hass)

    recorded = await _call(
        hass,
        "record_run",
        {"config_entry_id": config_entry.entry_id, **run(harness="v1")},
        member,
    )
    reported = await _call(
        hass,
        "record_harness_report",
        {"config_entry_id": config_entry.entry_id, **report("v1")},
        member,
    )

    assert recorded["run_count"] == 1
    assert reported["harness_version"] == "v1"

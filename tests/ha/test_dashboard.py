"""The dashboard data view and the panel's lifecycle."""

from __future__ import annotations

import copy
from datetime import timedelta
from hashlib import sha256
from http import HTTPStatus
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.auth.models import User
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import CLIENT_ID, MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.agent_harness_performance_tracker.const import (
    CONF_AGENT,
    CONF_AGENT_PROGRAM,
    CONF_WEBHOOK_ID,
    DASHBOARD_URL,
    DOMAIN,
    PANEL_URL,
    SERVICE_VERIFY_RUN,
)

from .conftest import AGENT, WEBHOOK_ID, run

SECRET_NOTE = "private note that must not leave the integration"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _second_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Codex",
        unique_id="codex",
        minor_version=2,
        data={
            CONF_AGENT: "Codex",
            CONF_AGENT_PROGRAM: "codex",
            CONF_WEBHOOK_ID: "second-webhook-id-0123456789abcdef",
        },
    )


async def _record(entry: MockConfigEntry, **fields: Any) -> None:
    await entry.runtime_data.coordinator.async_record(run(**fields))


async def _admin_client(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_admin_user: User,
) -> Any:
    """A client signed in now: a token minted earlier has expired once a test has
    moved the clock days ahead."""
    refresh = await hass.auth.async_create_refresh_token(hass_admin_user, CLIENT_ID)
    return await hass_client(hass.auth.async_create_access_token(refresh))


async def _get(client: Any, query: str = "") -> Any:
    return await client.get(f"{DASHBOARD_URL}{query}")


async def test_only_an_administrator_gets_the_figures(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
    hass_client_no_auth: ClientSessionGenerator,
    hass_read_only_access_token: str,
) -> None:
    await _setup(hass, config_entry)
    anonymous = await hass_client_no_auth()
    assert (await _get(anonymous)).status == HTTPStatus.UNAUTHORIZED
    non_admin = await hass_client(hass_read_only_access_token)
    assert (await _get(non_admin)).status == HTTPStatus.FORBIDDEN
    admin = await hass_client()
    resp = await _get(admin)
    assert resp.status == HTTPStatus.OK
    body = await resp.json()
    assert body["range"] == "all"
    assert [a["entry_id"] for a in body["agents"]] == [config_entry.entry_id]


async def test_an_unknown_range_is_refused_and_each_known_one_is_echoed(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_client()
    for bad in ("?range=7d", "?range=", "?range=ALL"):
        assert (await _get(client, bad)).status == HTTPStatus.BAD_REQUEST
    for good in ("all", "90d", "30d"):
        resp = await _get(client, f"?range={good}")
        assert resp.status == HTTPStatus.OK
        assert (await resp.json())["range"] == good


async def test_the_payload_holds_the_agent_figures_and_none_of_the_secrets(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
    hass_admin_user: User,
    freezer: FrozenDateTimeFactory,
) -> None:
    await hass.config.async_set_time_zone("Pacific/Auckland")
    freezer.move_to("2026-11-02 10:00:00+00:00")
    await _setup(hass, config_entry)
    await _record(
        config_entry,
        harness="v1",
        outcome="pass",
        verified=True,
        duration_s=60,
        tool_calls=200,
        denials=2,
        input_tokens=1000,
        output_tokens=500,
        cost_usd=0.25,
        model="m1",
        denial_classes={"hook": 2},
        notes=SECRET_NOTE,
        harness_manifest={"program": "codex", "mode": "automatic", "files": 3},
    )
    freezer.move_to("2026-11-29 23:30:00+00:00")  # Monday 12:30 in Auckland
    await _record(
        config_entry, harness="v2", outcome="partial", model="m1", run_key="v2-partial"
    )
    await hass.services.async_call(
        DOMAIN,
        SERVICE_VERIFY_RUN,
        {
            "config_entry_id": config_entry.entry_id,
            "run_key": "v2-partial",
            "kind": "readback",
            "target": "controlled target",
            "reference": "private readback reference",
            "outcome": "partial",
        },
        blocking=True,
        context=Context(user_id=hass_admin_user.id),
    )
    freezer.move_to("2026-11-30 01:00:00+00:00")
    client = await _admin_client(hass, hass_client, hass_admin_user)
    resp = await _get(client)
    text = await resp.text()
    assert WEBHOOK_ID not in text
    assert SECRET_NOTE not in text
    assert "harness_manifest" not in text
    assert "private readback reference" not in text
    body = await resp.json()
    assert body["timezone"] == "Pacific/Auckland"
    assert body["generated_at"] == "2026-11-30T01:00:00+00:00"
    (agent,) = body["agents"]
    assert agent["name"] == AGENT
    assert agent["program"] == "other"
    assert agent["first_seen"] == "2026-11-02T10:00:00+00:00"
    assert agent["last_seen"] == "2026-11-29T23:30:00+00:00"
    assert agent["summary"] | {"coverage": None} == {
        "runs": 2,
        "passes": 1,
        "partials": 1,
        "open_partials": 1,
        "closed_partials": 0,
        "fails": 0,
        "verified_runs": 2,
        "evidence_verified_runs": 1,
        "human_confirmed_runs": 1,
        "completed_later_runs": 0,
        "owner_accepted_runs": 0,
        "verification_failed_runs": 0,
        "self_reported_runs": 0,
        "pass_rate": 50.0,
        "verified_rate": 100.0,
        "versions": 2,
        "denials_per_100_calls": 1.0,
        "denial_sample": {"denials": 2, "calls": 200},
        "median_duration_s": 60.0,
        "median_tool_calls": 200.0,
        "median_tokens": 1500.0,
        "cost_total": 0.25,
        "interventions_per_run": None,
        "coverage": None,
    }
    assert agent["summary"]["coverage"] == {
        "duration": 1,
        "tool_calls": 1,
        "tokens": 1,
        "cost": 1,
        "denials": 1,
        "interventions": 0,
    }
    # 2026-11-02 is a Monday; the second run is Monday 2026-11-30 in Auckland.
    assert [w["week"] for w in agent["weekly"]] == [
        "2026-11-02",
        "2026-11-09",
        "2026-11-16",
        "2026-11-23",
        "2026-11-30",
    ]
    assert [w["runs"] for w in agent["weekly"]] == [1, 0, 0, 0, 1]
    assert [v["version"] for v in agent["versions"]] == ["v1", "v2"]
    assert agent["comparison"] == {
        "oldest_version": "v1",
        "newest_version": "v2",
        "change_pp": -100.0,
        "oldest_runs": 1,
        "newest_runs": 1,
    }
    assert agent["denial_classes"] == [{"name": "hook", "count": 2}]
    assert agent["models"] == [
        {"name": "m1", "runs": 2, "passes": 1, "partials": 1, "fails": 0}
    ]
    assert agent["harness_issues"] == {"open": None, "resolved": None}
    gate = agent["gate_evidence"]
    assert gate["version"]["current"] == "v2"
    assert gate["version"]["settled_runs"] == 0
    assert gate["window"]["ready"] is False
    assert gate["window"]["recent_denials"] == {"denials": 2, "calls": 200}


async def test_the_range_follows_the_server_clock(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
    hass_admin_user: User,
    freezer: FrozenDateTimeFactory,
) -> None:
    start = dt_util.parse_datetime("2026-08-01T10:00:00+00:00")
    assert start is not None
    freezer.move_to(start)
    await _setup(hass, config_entry)
    for days, harness in ((0, "old"), (60, "mid"), (115, "new")):
        freezer.move_to(start + timedelta(days=days))
        await _record(config_entry, harness=harness)
    freezer.move_to(start + timedelta(days=120))
    client = await _admin_client(hass, hass_client, hass_admin_user)

    async def versions(query: str) -> list[str]:
        (agent,) = (await (await _get(client, query)).json())["agents"]
        return [v["version"] for v in agent["versions"]]

    assert await versions("") == ["old", "mid", "new"]
    assert await versions("?range=90d") == ["mid", "new"]
    assert await versions("?range=30d") == ["new"]


async def test_an_agent_with_no_runs_is_listed_with_empty_figures(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    client = await hass_client()
    (agent,) = (await (await _get(client)).json())["agents"]
    assert agent["summary"]["runs"] == 0
    assert agent["summary"]["pass_rate"] is None
    assert agent["weekly"] == []
    assert agent["versions"] == []
    assert agent["first_seen"] is None
    assert agent["comparison"] == {
        "oldest_version": None,
        "newest_version": None,
        "change_pp": None,
        "oldest_runs": 0,
        "newest_runs": 0,
    }


async def test_every_loaded_agent_is_listed_and_an_unloaded_one_is_not(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
) -> None:
    second = _second_entry()
    await _setup(hass, config_entry)
    await _setup(hass, second)
    await _record(config_entry, harness="a1")
    await _record(second, harness="b1")
    await _record(second, harness="b1", outcome="fail")
    client = await hass_client()
    agents = {a["entry_id"]: a for a in (await (await _get(client)).json())["agents"]}
    assert set(agents) == {config_entry.entry_id, second.entry_id}
    assert agents[second.entry_id]["name"] == "Codex"
    assert agents[second.entry_id]["program"] == "codex"
    assert agents[second.entry_id]["summary"]["runs"] == 2
    assert agents[config_entry.entry_id]["summary"]["runs"] == 1

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    resp = await _get(client)
    assert [a["entry_id"] for a in (await resp.json())["agents"]] == [second.entry_id]
    assert await hass.config_entries.async_unload(second.entry_id)
    resp = await _get(client)
    assert resp.status == HTTPStatus.OK
    assert (await resp.json())["agents"] == []


async def test_reading_the_dashboard_changes_no_stored_state(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
    hass_storage: dict[str, Any],
) -> None:
    await _setup(hass, config_entry)
    await _record(
        config_entry,
        harness="v1",
        denial_classes={"hook": 1},
        model="m",
        notes=SECRET_NOTE,
    )
    await _record(config_entry, harness="v2", outcome="fail", tool_calls=4)
    store = config_entry.runtime_data.store
    before = copy.deepcopy(
        (hass_storage, store.runs, store.pinned, store.issues, store.selection)
    )
    client = await hass_client()
    with patch.object(store._store, "async_save") as save:
        for query in ("", "?range=30d", "?range=90d", "?range=bogus"):
            await _get(client, query)
    save.assert_not_called()
    assert (
        hass_storage,
        store.runs,
        store.pinned,
        store.issues,
        store.selection,
    ) == before


async def test_the_admin_panel_loads_the_module_the_integration_serves(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
) -> None:
    await _setup(hass, config_entry)
    panel = hass.data[frontend.DATA_PANELS][PANEL_URL]
    assert panel.require_admin is True
    config = panel.config["_panel_custom"]
    module_url = config["module_url"]
    static = "/agent_harness_performance_tracker_static"
    prefix = f"{static}/harness-performance-panel.js?rev="
    assert module_url.startswith(prefix)
    revision = module_url.removeprefix(prefix)
    client = await hass_client()
    module = await client.get(module_url)
    stylesheet = await client.get(f"{static}/airgap-theme/theme.css?rev={revision}")
    assert module.status == stylesheet.status == HTTPStatus.OK
    js = await module.read()
    css = await stylesheet.read()
    assert b"agent-harness-performance-panel" in js
    expected = sha256(sha256(js).digest() + sha256(css).digest()).hexdigest()[:16]
    assert revision == expected
    assert config["name"] == f"agent-harness-performance-panel-{revision}"


async def test_one_panel_for_two_entries_goes_with_the_last_one(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    second = _second_entry()
    await _setup(hass, config_entry)
    panel = hass.data[frontend.DATA_PANELS][PANEL_URL]
    await _setup(hass, second)
    # The second entry finds the panel there and leaves it as it is.
    assert hass.data[frontend.DATA_PANELS][PANEL_URL] is panel

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert frontend.async_panel_exists(hass, PANEL_URL)
    assert await hass.config_entries.async_unload(second.entry_id)
    assert not frontend.async_panel_exists(hass, PANEL_URL)

    # Loading an entry again brings it back.
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert frontend.async_panel_exists(hass, PANEL_URL)


async def test_the_panel_stays_when_the_platforms_fail_to_unload(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    with patch.object(
        hass.config_entries, "async_unload_platforms", return_value=False
    ):
        assert not await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.FAILED_UNLOAD
    assert frontend.async_panel_exists(hass, PANEL_URL)

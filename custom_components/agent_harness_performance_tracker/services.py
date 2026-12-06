"""Actions for recording, maintaining, and verifying runs.

Registered at component setup, not per entry, so an automation calling one
while the entry is unloaded gets a translated refusal; an unregistered action
would answer "action not found". Recording a run or a harness report is open
to every user. Actions that change stored history are for administrators.
"""

from __future__ import annotations

from typing import cast

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.util.json import JsonValueType

from . import amend
from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_REASON,
    ATTR_RECORDED_AT,
    ATTR_RUN,
    ATTR_RUN_KEYS,
    ATTR_RUNS,
    DOMAIN,
    FIELD_HARNESS,
    FIELD_OUTCOME,
    FIELD_RUN_KEY,
    FIELD_TASK_ID,
    FIELD_VERIFICATION,
    MAX_REMOVE,
    MAX_RETAG,
    SERVICE_AMEND_RUN,
    SERVICE_CLEAR_RUN_VERIFICATION,
    SERVICE_RECORD_HARNESS_REPORT,
    SERVICE_RECORD_RUN,
    SERVICE_REMOVE_RUNS,
    SERVICE_RETAG_RUNS,
    SERVICE_SET_BASELINE,
    SERVICE_VERIFY_RUN,
)
from .coordinator import TrackerConfigEntry
from .schema import (
    AMEND_FIELDS,
    REPORT_FIELDS,
    RUN_FIELDS,
    TEXT,
    VERIFICATION_FIELDS,
    VERIFICATION_SCHEMA,
)

RECORD_SCHEMA = vol.Schema(
    {vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string, **RUN_FIELDS}
)
REPORT_SCHEMA = vol.Schema(
    {vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string, **REPORT_FIELDS}
)
BASELINE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Optional(FIELD_HARNESS): cv.string,
    }
)
REMOVE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Optional(ATTR_RUN_KEYS, default=[]): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(ATTR_RECORDED_AT, default=[]): vol.All(
            cv.ensure_list, [cv.string]
        ),
    }
)

# Each run, by run key or recorded_at, to its new task id.
RETAG_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_RUNS): {cv.string: TEXT},
    }
)

AMEND_SCHEMA = vol.Schema(
    {vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string, **AMEND_FIELDS}
)
_VERIFICATION_RUN = {
    vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
    vol.Required(FIELD_RUN_KEY): vol.All(str, TEXT),
}
VERIFY_SCHEMA = vol.Schema({**_VERIFICATION_RUN, **VERIFICATION_FIELDS})
CLEAR_VERIFICATION_SCHEMA = vol.Schema(
    {**_VERIFICATION_RUN, vol.Required(FIELD_VERIFICATION): VERIFICATION_SCHEMA}
)


def _entry(hass: HomeAssistant, entry_id: str) -> TrackerConfigEntry:
    """The loaded entry the call targets, or a translated refusal."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_not_found",
            translation_placeholders={"entry_id": entry_id},
        )
    if entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="not_loaded",
            translation_placeholders={"agent": entry.title},
        )
    return entry


async def _record_run(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    run = {k: v for k, v in call.data.items() if k != ATTR_CONFIG_ENTRY_ID}
    coordinator = entry.runtime_data.coordinator
    if coordinator.is_duplicate(run):
        return {"duplicate": True, "run_count": coordinator.data.total_runs}
    snap = await coordinator.async_record(run)
    current = snap.current
    return {
        "duplicate": False,
        "run_count": snap.total_runs,
        "harness_version": current.version if current else None,
        "pass_rate": current.pass_rate if current else None,
        "regressed": snap.regressed,
        "regressed_tasks": list(snap.regressed_tasks),
    }


async def _record_harness_report(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    report = {k: v for k, v in call.data.items() if k != ATTR_CONFIG_ENTRY_ID}
    coordinator = entry.runtime_data.coordinator
    changes = await coordinator.async_record_harness_report(report)
    view = coordinator.harness
    return {
        FIELD_HARNESS: report[FIELD_HARNESS],
        **changes,
        "open": len(view.open),
        "resolved_by_version": len(view.resolved_by_current),
    }


async def _set_baseline(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    version = call.data.get(FIELD_HARNESS) or None
    coordinator = entry.runtime_data.coordinator
    if version and version not in coordinator.data.versions:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_harness",
            translation_placeholders={"version": version},
        )
    snap = await coordinator.async_pin(version)
    return {
        "baseline_version": snap.baseline.version if snap.baseline else None,
        "pinned": snap.baseline_pinned,
    }


async def _remove_runs(call: ServiceCall) -> ServiceResponse:
    """Remove the named runs, all or none. The answer carries each removed run
    whole, so one removed by mistake can be recorded again."""
    entry = _entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    keys = {k.strip() for k in call.data[ATTR_RUN_KEYS] if k.strip()}
    times = {t.strip() for t in call.data[ATTR_RECORDED_AT] if t.strip()}
    named = len(keys) + len(times)
    if not named or named > MAX_REMOVE:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="remove_count",
            translation_placeholders={"limit": str(MAX_REMOVE)},
        )
    coordinator = entry.runtime_data.coordinator
    missing = coordinator.missing(keys, times)
    if missing:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_runs",
            translation_placeholders={"runs": ", ".join(missing)},
        )
    removed, snap = await coordinator.async_remove(keys, times)
    # Stored runs are the validated JSON the webhook and record_run accepted.
    runs = cast("list[JsonValueType]", removed)
    return {"removed": runs, "run_count": snap.total_runs}


async def _retag_runs(call: ServiceCall) -> ServiceResponse:
    """Give each named run a new task id, all or none. The answer carries each
    change with the id it had, so a retag made by mistake can be undone."""
    entry = _entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    task_ids = {k.strip(): v.strip() for k, v in call.data[ATTR_RUNS].items()}
    task_ids.pop("", None)
    if not task_ids or len(task_ids) > MAX_RETAG:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="retag_count",
            translation_placeholders={"limit": str(MAX_RETAG)},
        )
    coordinator = entry.runtime_data.coordinator
    names = set(task_ids)
    missing = coordinator.missing(names, names)
    if missing:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_retag",
            translation_placeholders={"runs": ", ".join(missing)},
        )
    changed, snap = await coordinator.async_retag(task_ids)
    return {
        "retagged": cast("list[JsonValueType]", changed),
        "run_count": snap.total_runs,
        "regressed": snap.regressed,
        "regressed_tasks": list(snap.regressed_tasks),
    }


async def _amend_run(call: ServiceCall) -> ServiceResponse:
    """Correct one past verdict, keeping the one it replaced on the row. The
    answer carries the change, so an amendment made by mistake can be undone."""
    entry = _entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    task_id = call.data[FIELD_TASK_ID]
    # A refusal is amend.AmendRefused, a translated ServiceValidationError.
    name, change, snap = await entry.runtime_data.coordinator.async_amend(
        task_id,
        call.data.get(ATTR_RUN),
        call.data[FIELD_OUTCOME],
        call.data[ATTR_REASON],
    )
    return cast("dict[str, JsonValueType]", amend.answer(task_id, name, change, snap))


async def _verify_run(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    run_key = call.data[FIELD_RUN_KEY]
    details = {
        k: v
        for k, v in call.data.items()
        if k not in (ATTR_CONFIG_ENTRY_ID, FIELD_RUN_KEY)
    }
    verification = await entry.runtime_data.coordinator.async_verify_run(
        run_key, details
    )
    return {FIELD_RUN_KEY: run_key, FIELD_VERIFICATION: verification}


async def _clear_run_verification(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    run_key = call.data[FIELD_RUN_KEY]
    verification = call.data[FIELD_VERIFICATION]
    await entry.runtime_data.coordinator.async_clear_run_verification(
        run_key, verification
    )
    return {FIELD_RUN_KEY: run_key, FIELD_VERIFICATION: verification}


# Recording is open to every user. The actions that change stored history
# are for administrators; a call with no user (an automation, a script) passes.
_OPEN = (
    (SERVICE_RECORD_RUN, _record_run, RECORD_SCHEMA),
    (SERVICE_RECORD_HARNESS_REPORT, _record_harness_report, REPORT_SCHEMA),
)
_ADMIN = (
    (SERVICE_SET_BASELINE, _set_baseline, BASELINE_SCHEMA),
    (SERVICE_REMOVE_RUNS, _remove_runs, REMOVE_SCHEMA),
    (SERVICE_RETAG_RUNS, _retag_runs, RETAG_SCHEMA),
    (SERVICE_AMEND_RUN, _amend_run, AMEND_SCHEMA),
    (SERVICE_VERIFY_RUN, _verify_run, VERIFY_SCHEMA),
    (
        SERVICE_CLEAR_RUN_VERIFICATION,
        _clear_run_verification,
        CLEAR_VERIFICATION_SCHEMA,
    ),
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    for name, handler, schema in _OPEN:
        hass.services.async_register(
            DOMAIN,
            name,
            handler,
            schema=schema,
            supports_response=SupportsResponse.OPTIONAL,
        )
    for name, handler, schema in _ADMIN:
        async_register_admin_service(
            hass,
            DOMAIN,
            name,
            handler,
            schema=schema,
            supports_response=SupportsResponse.OPTIONAL,
        )

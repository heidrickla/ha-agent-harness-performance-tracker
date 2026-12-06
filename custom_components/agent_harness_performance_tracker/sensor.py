"""Sensors: what the current harness is doing, and how it compares."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .const import (
    FIELD_AMENDMENTS,
    FIELD_CHAINS,
    FIELD_CHECK_VERSION,
    FIELD_DURATION,
    FIELD_FINDING_COUNTS,
    FIELD_FINDINGS_TOTAL,
    FIELD_HARNESS,
    FIELD_OUTCOME,
    FIELD_RECORDED_AT,
    FIELD_RUN_KEY,
    FIELD_TASK_CLASS,
    FIELD_TASK_ID,
    FIELD_TURNS,
    FIELD_VERIFIED,
    FIELD_WINDOW,
    OUTCOMES,
    SHOWN_FAMILIES,
)
from .coordinator import TrackerConfigEntry, TrackerCoordinator
from .entity import TrackerEntity
from .harness_issues import HarnessView
from .metrics import Snapshot, verification_receipts, verification_status

# Push-driven: a recorded run updates every entity through the coordinator.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class TrackerSensorDescription(SensorEntityDescription):
    value: Callable[[Snapshot], StateType]
    attributes: Callable[[Snapshot], dict[str, Any]] | None = None


def _current(snap: Snapshot, attr: str) -> StateType:
    return getattr(snap.current, attr) if snap.current else None


def _version_attrs(snap: Snapshot) -> dict[str, Any]:
    if not snap.current:
        return {}
    return {
        "runs_on_version": snap.current.runs,
        "settled_runs_on_version": snap.current.settled_runs,
        "first_seen": snap.current.first_seen,
        "confirmed": snap.confirmed,
    }


def _baseline_attrs(snap: Snapshot) -> dict[str, Any]:
    if not snap.baseline:
        return {"pinned": snap.baseline_pinned}
    return {
        "pinned": snap.baseline_pinned,
        "runs": snap.baseline.runs,
        "pass_rate": snap.baseline.pass_rate,
        "last_seen": snap.baseline.last_seen,
    }


def _improvement_attrs(snap: Snapshot) -> dict[str, Any]:
    w = snap.window
    return {
        "basis": snap.improvement_basis,
        "comparable_tasks": snap.comparable_tasks,
        "window_shared_tasks": w.shared_tasks,
        "window_pass_rate": w.recent.pass_rate if w.recent else None,
        "prior_pass_rate": w.prior.pass_rate if w.prior else None,
        "window_denials_per_100_calls": (
            w.recent.denials_per_100_calls if w.recent else None
        ),
        "prior_denials_per_100_calls": (
            w.prior.denials_per_100_calls if w.prior else None
        ),
    }


def _window_attrs(snap: Snapshot) -> dict[str, Any]:
    w = snap.window
    return {
        "window": w.size,
        "runs": w.recent.runs if w.recent else 0,
        "prior_pass_rate": w.prior.pass_rate if w.prior else None,
        "prior_denials_per_run": w.prior.denials_per_run if w.prior else None,
        "prior_denials_per_100_calls": w.prior.denials_per_100_calls
        if w.prior
        else None,
        "improvement": w.improvement,
        "shared_tasks": w.shared_tasks,
        "model_changed": w.model_changed,
        "versions": [{"version": v, "runs": n} for v, n in w.versions],
    }


def _last_run_attrs(snap: Snapshot) -> dict[str, Any]:
    run = snap.last_run
    if not run:
        return {}
    status = verification_status(run)
    attrs = {
        "task_id": run.get(FIELD_TASK_ID),
        "task_class": run.get(FIELD_TASK_CLASS),
        "verification_run": run.get(FIELD_RUN_KEY) or run.get(FIELD_RECORDED_AT),
        FIELD_HARNESS: run.get(FIELD_HARNESS),
        "verified": bool(run.get(FIELD_VERIFIED)),
        "verification_status": status,
        "turns": run.get(FIELD_TURNS),
        "duration_s": run.get(FIELD_DURATION),
        "recorded_at": run.get(FIELD_RECORDED_AT),
        "amended": bool(run.get(FIELD_AMENDMENTS)),
    }
    if evidence := verification_receipts(run):
        attrs["verification"] = evidence
    return attrs


DESCRIPTIONS: tuple[TrackerSensorDescription, ...] = (
    TrackerSensorDescription(
        key="runs",
        translation_key="runs",
        state_class=SensorStateClass.TOTAL,
        value=lambda s: s.total_runs,
    ),
    TrackerSensorDescription(
        key="harness_version",
        translation_key="harness_version",
        value=lambda s: s.current.version if s.current else None,
        attributes=_version_attrs,
    ),
    TrackerSensorDescription(
        key="success_rate",
        translation_key="success_rate",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda s: _current(s, "pass_rate"),
    ),
    TrackerSensorDescription(
        key="verified_rate",
        translation_key="verified_rate",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda s: _current(s, "verified_rate"),
    ),
    TrackerSensorDescription(
        key="median_turns",
        translation_key="median_turns",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda s: _current(s, "median_turns"),
    ),
    TrackerSensorDescription(
        key="median_duration",
        translation_key="median_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda s: _current(s, "median_duration"),
    ),
    TrackerSensorDescription(
        key="interventions_per_run",
        translation_key="interventions_per_run",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value=lambda s: _current(s, "interventions_per_run"),
    ),
    TrackerSensorDescription(
        key="denials_per_run",
        translation_key="denials_per_run",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value=lambda s: _current(s, "denials_per_run"),
    ),
    TrackerSensorDescription(
        key="cost",
        translation_key="cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="USD",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value=lambda s: s.total_cost,
    ),
    TrackerSensorDescription(
        key="baseline_harness_version",
        translation_key="baseline_harness_version",
        value=lambda s: s.baseline.version if s.baseline else None,
        attributes=_baseline_attrs,
    ),
    TrackerSensorDescription(
        key="improvement",
        translation_key="improvement",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda s: s.shown_improvement,
        attributes=_improvement_attrs,
    ),
    TrackerSensorDescription(
        key="regressions",
        translation_key="regressions",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: len(s.regressed_tasks),
        attributes=lambda s: {"tasks": list(s.regressed_tasks)},
    ),
    TrackerSensorDescription(
        key="window_success_rate",
        translation_key="window_success_rate",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda s: s.window.recent.pass_rate if s.window.recent else None,
        attributes=_window_attrs,
    ),
    TrackerSensorDescription(
        key="window_denials_per_100_calls",
        translation_key="window_denials_per_100_calls",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value=lambda s: (
            s.window.recent.denials_per_100_calls if s.window.recent else None
        ),
    ),
    TrackerSensorDescription(
        key="recurring_denials",
        translation_key="recurring_denials",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: len(s.window.recurring),
        attributes=lambda s: {"classes": {n: c for n, c in s.window.recurring}},
    ),
    TrackerSensorDescription(
        key="last_run",
        translation_key="last_run",
        device_class=SensorDeviceClass.ENUM,
        options=list(OUTCOMES),
        value=lambda s: s.last_run.get(FIELD_OUTCOME) if s.last_run else None,
        attributes=_last_run_attrs,
    ),
)


@dataclass(frozen=True, kw_only=True)
class HarnessSensorDescription(SensorEntityDescription):
    """A sensor over the harness issues and tool-call trouble of the latest report."""

    value: Callable[[HarnessView], StateType]
    attributes: Callable[[HarnessView], dict[str, Any]]


def _report_attrs(view: HarnessView) -> dict[str, Any]:
    report = view.report or {}
    return {
        FIELD_HARNESS: view.version,
        FIELD_CHECK_VERSION: report.get(FIELD_CHECK_VERSION),
        "reported_at": report.get("reported_at"),
    }


def _open_issue_attrs(view: HarnessView) -> dict[str, Any]:
    report = view.report or {}
    return {
        **_report_attrs(view),
        "by_kind": view.open_by_kind(),
        "reported_total": report.get(FIELD_FINDINGS_TOTAL),
        "reported_by_kind": report.get(FIELD_FINDING_COUNTS),
        "without_detail": report.get("unlisted"),
        "issues": view.shown_open(),
    }


def _resolved_issue_attrs(view: HarnessView) -> dict[str, Any]:
    return {
        **_report_attrs(view),
        "resolved_total": view.resolved_total,
        "issues": view.shown_resolved(),
    }


def _trouble_attrs(view: HarnessView) -> dict[str, Any]:
    report = view.report or {}
    return {
        **_report_attrs(view),
        "score": (view.top_family or {}).get("score"),
        "families": view.shown_families(),
        "chains": report.get(FIELD_CHAINS, [])[:SHOWN_FAMILIES],
        "window": report.get(FIELD_WINDOW),
    }


# Unknown, not zero, until a report arrives: no report says nothing about the harness.
HARNESS_DESCRIPTIONS: tuple[HarnessSensorDescription, ...] = (
    HarnessSensorDescription(
        key="open_harness_issues",
        translation_key="open_harness_issues",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda v: len(v.open) if v.report else None,
        attributes=_open_issue_attrs,
    ),
    HarnessSensorDescription(
        key="resolved_harness_issues",
        translation_key="resolved_harness_issues",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda v: len(v.resolved_by_current) if v.report else None,
        attributes=_resolved_issue_attrs,
    ),
    HarnessSensorDescription(
        key="top_tool_call_trouble",
        translation_key="top_tool_call_trouble",
        value=lambda v: v.top_family["family"] if v.top_family else None,
        attributes=_trouble_attrs,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(TrackerSensor(coordinator, d) for d in DESCRIPTIONS)
    async_add_entities(HarnessSensor(coordinator, d) for d in HARNESS_DESCRIPTIONS)


class TrackerSensor(TrackerEntity, SensorEntity):
    entity_description: TrackerSensorDescription

    def __init__(
        self, coordinator: TrackerCoordinator, description: TrackerSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    @override
    def native_value(self) -> StateType:
        return self.entity_description.value(self.coordinator.data)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attributes is None:
            return None
        return self.entity_description.attributes(self.coordinator.data)


class HarnessSensor(TrackerEntity, SensorEntity):
    """What the latest harness report says, beside the pass rates."""

    entity_description: HarnessSensorDescription
    # The lists change with every report and are large; the history keeps the state.
    _unrecorded_attributes = frozenset({"issues", "families", "chains", "window"})

    def __init__(
        self, coordinator: TrackerCoordinator, description: HarnessSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    @override
    def native_value(self) -> StateType:
        return self.entity_description.value(self.coordinator.harness)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.entity_description.attributes(self.coordinator.harness)

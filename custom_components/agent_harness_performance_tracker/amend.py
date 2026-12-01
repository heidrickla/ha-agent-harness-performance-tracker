"""Correcting one past verdict.

A verdict recorded wrong, such as one given while the work was still running,
is amended rather than removed: the row stays where it is, `outcome` becomes
the corrected one, so every figure reads it, and each correction is appended to
the row's `amendments` with the outcome it replaced and its reason. The first
amendment's `from` is the verdict as first recorded.
"""

from __future__ import annotations

from typing import Any

from homeassistant.exceptions import ServiceValidationError

from .const import (
    DOMAIN,
    FIELD_AMENDMENTS,
    FIELD_OUTCOME,
    FIELD_RECORDED_AT,
    FIELD_RUN_KEY,
    FIELD_TASK_ID,
)
from .metrics import Snapshot

# How many of an ambiguous task's runs a refusal names.
SHOWN_RUNS = 10


class AmendRefused(ServiceValidationError):
    """An amendment that names no single run, or changes nothing. The action
    raises it as it is; the webhook answers its key and placeholders."""


def run_name(run: dict[str, Any]) -> str:
    """A run's name: its run key, or its recording time when it has none."""
    return str(run.get(FIELD_RUN_KEY) or run.get(FIELD_RECORDED_AT) or "")


def pick(runs: list[dict[str, Any]], task_id: str, name: str | None) -> dict[str, Any]:
    """The one stored run the amendment names, or AmendRefused saying why."""
    of_task = [r for r in runs if str(r.get(FIELD_TASK_ID) or "") == task_id]
    if not of_task:
        raise AmendRefused(
            translation_domain=DOMAIN,
            translation_key="unknown_task",
            translation_placeholders={"task_id": task_id},
        )
    if name is not None:
        named = [
            r
            for r in of_task
            if name in (r.get(FIELD_RUN_KEY), r.get(FIELD_RECORDED_AT))
        ]
        if len(named) != 1:
            raise AmendRefused(
                translation_domain=DOMAIN,
                translation_key="unknown_run",
                translation_placeholders={"task_id": task_id, "run": name},
            )
        return named[0]
    if len(of_task) > 1:
        names = [run_name(r) for r in of_task[-SHOWN_RUNS:]]
        raise AmendRefused(
            translation_domain=DOMAIN,
            translation_key="ambiguous_task",
            translation_placeholders={"task_id": task_id, "runs": ", ".join(names)},
        )
    return of_task[0]


def apply(run: dict[str, Any], outcome: str, reason: str, at: str) -> dict[str, str]:
    """Set the run's outcome and append the change to its history; the change."""
    before = str(run.get(FIELD_OUTCOME) or "")
    if before == outcome:
        raise AmendRefused(
            translation_domain=DOMAIN,
            translation_key="same_outcome",
            translation_placeholders={"outcome": outcome},
        )
    change = {"from": before, "to": outcome, "reason": reason, "at": at}
    run[FIELD_AMENDMENTS] = [*run.get(FIELD_AMENDMENTS, []), change]
    run[FIELD_OUTCOME] = outcome
    return change


def answer(
    task_id: str, name: str, change: dict[str, str], snap: Snapshot
) -> dict[str, Any]:
    """What the action and the webhook answer for an amendment made."""
    current = snap.current
    return {
        "task_id": task_id,
        "run": name,
        **change,
        "run_count": snap.total_runs,
        "pass_rate": current.pass_rate if current else None,
        "regressed": snap.regressed,
        "regressed_tasks": list(snap.regressed_tasks),
    }

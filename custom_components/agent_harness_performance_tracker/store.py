"""Persistent run log, one per agent.

Kept through Home Assistant's `Store` so it lands in `.storage`, survives a
restart and rides along in a backup. Bounded: the newest `retention` runs are
kept and older ones dropped, because the value is in the per-harness figures
and the recorder already holds every sensor value those produced. Beside the
runs: the pinned baseline, the reporter's last file selection, and the recent
run keys that make a repeated post a no-op, and the harness issues the checker
reports, bounded by the same retention as the runs.
"""

from __future__ import annotations

from asyncio import Lock
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import amend
from .const import (
    DOMAIN,
    FIELD_KIND,
    FIELD_OUTCOME,
    FIELD_VERIFICATION,
    FIELD_VERIFIED_AT,
    MAX_RUN_KEYS,
    VERIFICATION_OWNER_ACCEPTED,
    VERIFICATION_REVIEW_FAILED,
)
from .harness_issues import apply_report, report_meta, trim

STORAGE_VERSION = 1


class RunStore:
    """Load and save one agent's runs and its pinned baseline."""

    def __init__(self, hass: HomeAssistant, entry_id: str, retention: int) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )
        self._runs: list[dict[str, Any]] = []
        self._pinned: str | None = None
        self._selection: dict[str, Any] | None = None
        self._run_keys: list[str] = []
        self._issues: dict[str, dict[str, Any]] = {}
        self._harness_report: dict[str, Any] | None = None
        self._retention = retention
        self._loaded = False
        self._write_lock = Lock()

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data:
            self._runs = list(data.get("runs", []))
            self._pinned = data.get("pinned") or None
            self._selection = data.get("selection") or None
            self._run_keys = [str(k) for k in data.get("run_keys", [])]
            self._issues = dict(data.get("issues", {}))
            self._harness_report = data.get("harness_report") or None
        self._loaded = True

    @property
    def loaded(self) -> bool:
        return self._loaded

    @property
    def runs(self) -> list[dict[str, Any]]:
        return self._runs

    @property
    def pinned(self) -> str | None:
        return self._pinned

    @property
    def selection(self) -> dict[str, Any] | None:
        """The harness files the reporter selected for the last run."""
        return self._selection

    @property
    def issues(self) -> dict[str, dict[str, Any]]:
        """Every harness issue, open and resolved, by finding id."""
        return self._issues

    @property
    def harness_report(self) -> dict[str, Any] | None:
        """What the latest harness report held beside its findings."""
        return self._harness_report

    def seen(self, run_key: str) -> bool:
        return run_key in self._run_keys

    def _trim(self) -> None:
        if len(self._runs) > self._retention:
            del self._runs[: len(self._runs) - self._retention]
        if len(self._run_keys) > MAX_RUN_KEYS:
            del self._run_keys[: len(self._run_keys) - MAX_RUN_KEYS]

    async def async_add_run(
        self,
        run: dict[str, Any],
        run_key: str | None = None,
        selection: dict[str, Any] | None = None,
    ) -> None:
        run.pop(FIELD_VERIFICATION, None)
        self._runs.append(run)
        if run_key:
            self._run_keys.append(run_key)
        if selection is not None:
            self._selection = selection
        self._trim()
        await self._async_save()

    def matching(self, run_keys: set[str], times: set[str]) -> list[dict[str, Any]]:
        """The stored runs named by run key or by recording time."""
        return [
            r
            for r in self._runs
            if str(r.get("run_key") or "") in run_keys
            or str(r.get("recorded_at") or "") in times
        ]

    async def async_remove_runs(
        self, run_keys: set[str], times: set[str]
    ) -> list[dict[str, Any]]:
        """Drop the named runs and forget their run keys, so a run removed by
        mistake can be recorded again. A selection reported by a removed run goes."""
        removed = self.matching(run_keys, times)
        if not removed:
            return []
        gone = {id(r) for r in removed}
        gone_keys = {str(r["run_key"]) for r in removed if r.get("run_key")}
        gone_times = {str(r.get("recorded_at")) for r in removed}
        self._runs = [r for r in self._runs if id(r) not in gone]
        self._run_keys = [k for k in self._run_keys if k not in gone_keys]
        if self._selection and str(self._selection.get("recorded_at")) in gone_times:
            self._selection = None
        await self._async_save()
        return removed

    async def async_retag_runs(self, task_ids: dict[str, str]) -> list[dict[str, str]]:
        """Set the task id of each run named by run key or recording time.
        Answers each change with the id it had."""
        changed: list[dict[str, str]] = []
        for r in self._runs:
            key = str(r.get("run_key") or "")
            at = str(r.get("recorded_at") or "")
            name = key if key in task_ids else at if at in task_ids else None
            if name is None:
                continue
            changed.append(
                {
                    "run": name,
                    "recorded_at": at,
                    "from": str(r.get("task_id") or ""),
                    "to": task_ids[name],
                }
            )
            r["task_id"] = task_ids[name]
        if changed:
            await self._async_save()
        return changed

    async def async_amend_run(
        self, task_id: str, name: str | None, outcome: str, reason: str, now: str
    ) -> tuple[str, dict[str, str]]:
        """Correct the outcome of the one run named, keeping the one it replaced.
        Answers the run's name and the change; raises amend.AmendRefused, having
        written nothing, when the task or run is unknown or nothing would change."""
        async with self._write_lock:
            run = amend.pick(self._runs, task_id, name)
            change = amend.apply(run, outcome, reason, now)
            run.pop(FIELD_VERIFICATION, None)
            await self._async_write(self._runs)
            return name or amend.run_name(run), change

    def _verification_run(self, run_key: str) -> dict[str, Any]:
        matches = [run for run in self._runs if amend.run_name(run) == run_key]
        if len(matches) != 1:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="verification_run_not_found",
                translation_placeholders={"run_key": run_key},
            )
        return matches[0]

    async def async_verify_run(
        self, run_key: str, details: dict[str, str]
    ) -> dict[str, str]:
        """Attach evidence to the current outcome of the exact retained run."""
        async with self._write_lock:
            run = self._verification_run(run_key)
            if run.get(FIELD_OUTCOME) != details[FIELD_OUTCOME]:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="verification_outcome_mismatch",
                    translation_placeholders={
                        "run_key": run_key,
                        "outcome": details[FIELD_OUTCOME],
                    },
                )
            evidence: dict[str, dict[str, str]] = run.get(FIELD_VERIFICATION, {})
            kind = details[FIELD_KIND]
            current = evidence.get(kind)
            if current is not None and current == {
                **details,
                FIELD_VERIFIED_AT: current.get(FIELD_VERIFIED_AT),
            }:
                return dict(current)

            verification = {**details, FIELD_VERIFIED_AT: dt_util.utcnow().isoformat()}
            updated = {**evidence, kind: verification}
            if kind == VERIFICATION_OWNER_ACCEPTED:
                updated.pop(VERIFICATION_REVIEW_FAILED, None)
            await self._async_write_verification(run, updated)
            return dict(verification)

    async def async_clear_run_verification(
        self, run_key: str, previous: dict[str, str]
    ) -> None:
        """Clear the exact evidence returned by the verify action."""
        async with self._write_lock:
            run = self._verification_run(run_key)
            evidence: dict[str, dict[str, str]] = run.get(FIELD_VERIFICATION, {})
            kind = previous[FIELD_KIND]
            if evidence.get(kind) != previous:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="verification_changed",
                    translation_placeholders={"run_key": run_key},
                )
            remaining = {key: proof for key, proof in evidence.items() if key != kind}
            await self._async_write_verification(run, remaining)

    async def _async_write_verification(
        self, run: dict[str, Any], evidence: dict[str, dict[str, str]]
    ) -> None:
        # Save a candidate under the write lock before publishing it to readers.
        updated = dict(run)
        if evidence:
            updated[FIELD_VERIFICATION] = evidence
        else:
            updated.pop(FIELD_VERIFICATION, None)
        await self._async_write([updated if row is run else row for row in self._runs])
        if evidence:
            run[FIELD_VERIFICATION] = evidence
        else:
            del run[FIELD_VERIFICATION]

    async def async_apply_harness_report(
        self, report: dict[str, Any], now: str
    ) -> dict[str, int]:
        """Fold a harness report into the issues and keep what it said of tool
        calls. Answers how many issues it opened, reopened and resolved."""
        changes = apply_report(self._issues, report, now)
        self._harness_report = report_meta(report, now, changes.pop("unlisted"))
        trim(self._issues, self._retention)
        await self._async_save()
        return changes

    async def async_set_pinned(self, version: str | None) -> None:
        self._pinned = version or None
        await self._async_save()

    async def _async_save(self) -> None:
        async with self._write_lock:
            await self._async_write(self._runs)

    async def _async_write(self, runs: list[dict[str, Any]]) -> None:
        await self._store.async_save(
            {
                "runs": runs,
                "pinned": self._pinned,
                "selection": self._selection,
                "run_keys": self._run_keys,
                "issues": self._issues,
                "harness_report": self._harness_report,
            }
        )

    async def async_remove(self) -> None:
        """Delete the file. Called when the entry is removed."""
        await self._store.async_remove()

"""The dashboard's figures: descriptive statistics over the runs an entry kept.

Pure functions over the plain run dicts the store holds, so the arithmetic is
testable without Home Assistant, like metrics.py. Nothing here feeds a gate.

Every rate is a percentage from summed counts, never an average of other
percentages: a harness with few runs weighs what its runs weigh. A figure that
no run reported is None, never zero, and `coverage` says how many runs held
each optional field. An actual zero stays zero. A rate over no runs is None.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta, tzinfo
from statistics import median
from typing import Any

from .const import (
    FIELD_COST,
    FIELD_DENIAL_CLASSES,
    FIELD_DURATION,
    FIELD_HARNESS,
    FIELD_INPUT_TOKENS,
    FIELD_INTERVENTIONS,
    FIELD_MODEL,
    FIELD_OUTCOME,
    FIELD_OUTPUT_TOKENS,
    FIELD_RECORDED_AT,
    FIELD_TOOL_CALLS,
    OUTCOME_FAIL,
    OUTCOME_PARTIAL,
    OUTCOME_PASS,
    VERIFICATION_LATER_COMPLETION,
    VERIFICATION_OWNER_ACCEPTED,
)
from .metrics import DenialSample, Snapshot, verification_receipts, verification_status

RANGE_ALL = "all"
# The days each range reaches back from now; None keeps everything retained.
RANGES: dict[str, int | None] = {RANGE_ALL: None, "30d": 30, "90d": 90}
ROLLING_WEEKS = 4
_PARTIAL_CLOSURES = {VERIFICATION_LATER_COMPLETION, VERIFICATION_OWNER_ACCEPTED}

type Run = dict[str, Any]


def _number(value: Any) -> float | None:
    """A reported figure, or None when absent or not a finite number."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def _rate(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def _median(values: list[float]) -> float | None:
    return round(float(median(values)), 1) if values else None


def _tokens(run: Run) -> float | None:
    """Input plus output tokens. One side alone is not a total, so it is unknown."""
    tokens_in, tokens_out = (
        _number(run.get(FIELD_INPUT_TOKENS)),
        _number(run.get(FIELD_OUTPUT_TOKENS)),
    )
    if tokens_in is None or tokens_out is None:
        return None
    return tokens_in + tokens_out


def metrics(runs: list[Run]) -> dict[str, Any]:
    """The figures for one set of runs, whatever versions and weeks they span.

    `coverage` counts the runs that reported each optional figure. For denials
    it counts runs with reported denials and positive tool calls, because the rate is
    the sum of denials over the sum of tool calls across those same runs.
    """
    outcomes = Counter(r.get(FIELD_OUTCOME) for r in runs)
    verification = Counter(verification_status(r) for r in runs)
    closed_partials = sum(
        bool(verification_receipts(run).keys() & _PARTIAL_CLOSURES)
        for run in runs
        if run.get(FIELD_OUTCOME) == OUTCOME_PARTIAL
    )
    verified = (
        verification["evidence_verified"]
        + verification["human_confirmed"]
        + verification["completed_later"]
        + verification["owner_accepted"]
    )
    durations = [d for r in runs if (d := _number(r.get(FIELD_DURATION))) is not None]
    calls = [c for r in runs if (c := _number(r.get(FIELD_TOOL_CALLS))) is not None]
    tokens = [t for r in runs if (t := _tokens(r)) is not None]
    costs = [c for r in runs if (c := _number(r.get(FIELD_COST))) is not None]
    interventions = [
        i for r in runs if (i := _number(r.get(FIELD_INTERVENTIONS))) is not None
    ]
    denial_sample = DenialSample.from_runs(runs)
    return {
        "runs": len(runs),
        "passes": outcomes[OUTCOME_PASS],
        "partials": outcomes[OUTCOME_PARTIAL],
        "open_partials": outcomes[OUTCOME_PARTIAL] - closed_partials,
        "closed_partials": closed_partials,
        "fails": outcomes[OUTCOME_FAIL],
        "verified_runs": verified,
        "evidence_verified_runs": verification["evidence_verified"],
        "human_confirmed_runs": verification["human_confirmed"],
        "completed_later_runs": verification["completed_later"],
        "owner_accepted_runs": verification["owner_accepted"],
        "verification_failed_runs": verification["verification_failed"],
        "self_reported_runs": verification["self_reported"],
        "pass_rate": _rate(outcomes[OUTCOME_PASS], len(runs)),
        "verified_rate": _rate(verified, len(runs)),
        "versions": len({str(r.get(FIELD_HARNESS)) for r in runs}),
        "denials_per_100_calls": denial_sample.rate,
        "denial_sample": {
            "denials": denial_sample.denials,
            "calls": denial_sample.calls,
        },
        "median_duration_s": _median(durations),
        "median_tool_calls": _median(calls),
        "median_tokens": _median(tokens),
        "cost_total": round(sum(costs), 4) if costs else None,
        "interventions_per_run": (
            round(sum(interventions) / len(interventions), 2) if interventions else None
        ),
        "coverage": {
            "duration": len(durations),
            "tool_calls": len(calls),
            "tokens": len(tokens),
            "cost": len(costs),
            "denials": denial_sample.runs,
            "interventions": len(interventions),
        },
    }


def _when(run: Run) -> datetime | None:
    """When the run was recorded, in UTC; None when the stamp cannot be read."""
    try:
        stamp = datetime.fromisoformat(str(run.get(FIELD_RECORDED_AT)))
    except ValueError:
        return None
    return stamp.astimezone(UTC) if stamp.tzinfo else stamp.replace(tzinfo=UTC)


def dated_runs(
    runs: Iterable[Run], now: datetime, range_key: str
) -> list[tuple[datetime, Run]]:
    """The runs in the range, oldest first. A run whose recording time cannot be
    read has no place on a timeline and is left out; the reporter always stamps one."""
    days = RANGES[range_key]
    cutoff = now - timedelta(days=days) if days is not None else None
    stamped = [(w, r) for r in runs if (w := _when(r)) is not None]
    stamped.sort(key=lambda pair: pair[0])
    return [(w, r) for w, r in stamped if cutoff is None or w >= cutoff]


def week_start(when: datetime, tz: tzinfo) -> date:
    """The Monday of the calendar week the moment falls in, in the given zone."""
    day = when.astimezone(tz).date()
    return day - timedelta(days=day.weekday())


def weekly(stamped: list[tuple[datetime, Run]], tz: tzinfo) -> list[dict[str, Any]]:
    """One row per calendar week from the first run's to the last run's, empty
    weeks included. The rolling rate sums the counts of the last four calendar
    weeks, this one and three before it, so a gap week weighs nothing and a busy
    week weighs what its runs weigh. Weeks before the series starts do not exist,
    so the first rows roll over fewer than four."""
    if not stamped:
        return []
    by_week: defaultdict[date, list[Run]] = defaultdict(list)
    for when, run in stamped:
        by_week[week_start(when, tz)].append(run)
    first, last = min(by_week), max(by_week)
    weeks = [first + timedelta(days=7 * n) for n in range((last - first).days // 7 + 1)]
    rows: list[dict[str, Any]] = []
    for i, week in enumerate(weeks):
        window = [
            r for w in weeks[max(0, i - ROLLING_WEEKS + 1) : i + 1] for r in by_week[w]
        ]
        passes = sum(r.get(FIELD_OUTCOME) == OUTCOME_PASS for r in window)
        rows.append(
            {
                "week": week.isoformat(),
                **metrics(by_week[week]),
                "rolling4_pass_rate": _rate(passes, len(window)),
                "rolling4_passes": passes,
                "rolling4_runs": len(window),
            }
        )
    return rows


def _iso(when: datetime) -> str:
    return when.isoformat()


def versions(stamped: list[tuple[datetime, Run]]) -> list[dict[str, Any]]:
    """One row per harness version, oldest first by when it was first seen."""
    by_version: dict[str, list[tuple[datetime, Run]]] = {}
    for item in stamped:
        by_version.setdefault(str(item[1].get(FIELD_HARNESS)), []).append(item)
    rows = [
        {
            "version": version,
            "first_seen": _iso(items[0][0]),
            "last_seen": _iso(items[-1][0]),
            **metrics([r for _, r in items]),
        }
        for version, items in by_version.items()
    ]
    rows.sort(key=lambda row: row["first_seen"])
    return rows


def comparison(by_version: list[dict[str, Any]]) -> dict[str, Any]:
    """The oldest version against the newest, in percentage points of pass rate.

    Always present, with null ends when fewer than two versions were seen, so a
    reader never has to test for the key. A description, not a verdict: the
    versions may differ in tasks, model and period."""
    if len(by_version) < 2:
        return {
            "oldest_version": None,
            "newest_version": None,
            "change_pp": None,
            "oldest_runs": 0,
            "newest_runs": 0,
        }
    old, new = by_version[0], by_version[-1]
    change = 100.0 * (new["passes"] / new["runs"] - old["passes"] / old["runs"])
    return {
        "oldest_version": old["version"],
        "newest_version": new["version"],
        "change_pp": round(change, 1),
        "oldest_runs": old["runs"],
        "newest_runs": new["runs"],
    }


def denial_class_counts(runs: list[Run]) -> list[dict[str, Any]]:
    """Why runs were refused, summed over the runs: most often first."""
    total: Counter[str] = Counter()
    for run in runs:
        classes = run.get(FIELD_DENIAL_CLASSES)
        if not isinstance(classes, dict):
            continue
        for name, count in classes.items():
            if (n := _number(count)) is not None and n > 0:
                total[str(name)] += int(n)
    return [{"name": n, "count": c} for n, c in sorted(total.items(), key=_by_count)]


def _by_count(item: tuple[str, int]) -> tuple[int, str]:
    return -item[1], item[0]


def model_counts(runs: list[Run]) -> list[dict[str, Any]]:
    """Outcomes per model, busiest first. A run that named no model is not given
    one, so these runs can add up to fewer than the agent's."""
    by_model: dict[str, list[Run]] = {}
    for run in runs:
        if run.get(FIELD_MODEL):
            by_model.setdefault(str(run[FIELD_MODEL]), []).append(run)
    rows: list[dict[str, Any]] = []
    for name, group in by_model.items():
        counts = Counter(r.get(FIELD_OUTCOME) for r in group)
        rows.append(
            {
                "name": name,
                "runs": len(group),
                "passes": counts[OUTCOME_PASS],
                "partials": counts[OUTCOME_PARTIAL],
                "fails": counts[OUTCOME_FAIL],
            }
        )
    rows.sort(key=lambda row: (-row["runs"], row["name"]))
    return rows


def issue_counts(
    issues: Mapping[str, Mapping[str, Any]] | None,
) -> dict[str, int | None]:
    """A missing report is unknown; a reported empty result is clean."""
    if issues is None:
        return {"open": None, "resolved": None}
    open_count = sum(i.get("resolved_in") is None for i in issues.values())
    return {"open": open_count, "resolved": len(issues) - open_count}


def gate_evidence(snapshot: Snapshot) -> dict[str, Any]:
    """The current gates use retained history, independently of chart filters."""
    current = snapshot.current
    window = snapshot.window

    def denials(sample: DenialSample) -> dict[str, int]:
        return {"denials": sample.denials, "calls": sample.calls}

    return {
        "version": {
            "regressed": snapshot.regressed,
            "baseline": snapshot.baseline.version if snapshot.baseline else None,
            "current": current.version if current else None,
            "settled_runs": current.settled_runs if current else 0,
            "confirmed": snapshot.confirmed,
            "matched_tasks": snapshot.comparable_tasks,
            "change_pp": snapshot.improvement,
            "regressed_tasks": len(snapshot.regressed_tasks),
        },
        "window": {
            "regressed": window.regressed,
            "size": window.size,
            "ready": window.prior is not None,
            "matched_tasks": window.shared_tasks,
            "change_pp": window.improvement,
            "prior_denials": denials(window.prior.denial_sample)
            if window.prior
            else None,
            "recent_denials": denials(window.recent.denial_sample)
            if window.recent
            else None,
        },
    }


def agent_payload(
    *,
    entry_id: str,
    name: str,
    program: str,
    runs: list[Run],
    issues: Mapping[str, Mapping[str, Any]] | None,
    tz: tzinfo,
    now: datetime,
    range_key: str,
    snapshot: Snapshot | None = None,
) -> dict[str, Any]:
    """One agent's block of the dashboard payload, over the runs in the range."""
    stamped = dated_runs(runs, now, range_key)
    in_range = [r for _, r in stamped]
    by_version = versions(stamped)
    return {
        "entry_id": entry_id,
        "name": name,
        "program": program,
        "first_seen": _iso(stamped[0][0]) if stamped else None,
        "last_seen": _iso(stamped[-1][0]) if stamped else None,
        "summary": metrics(in_range),
        "weekly": weekly(stamped, tz),
        "versions": by_version,
        "comparison": comparison(by_version),
        "denial_classes": denial_class_counts(in_range),
        "models": model_counts(in_range),
        "harness_issues": issue_counts(issues),
        "gate_evidence": gate_evidence(snapshot) if snapshot is not None else None,
    }

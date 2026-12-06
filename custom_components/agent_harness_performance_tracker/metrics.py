"""The arithmetic: per-harness statistics, the baseline, and the regression gate.

Pure functions over plain dicts so the whole model is testable without Home
Assistant. A run is the dict the action, the webhook and the store all share;
see const.py for its fields.

The gate follows the preserve-and-extend contract from Salesforce's DarwinX
work: a harness version earns trust only after enough runs (confirmation, not
one lucky rollout), the most recently seen confirmed version other than the
current one is the baseline, and the current version regresses when its pass
rate drops below the baseline by more than a tolerance OR when a task the
baseline solved now fails. The nearest earlier version is the likeliest to
share tasks with the current one.

Both outcomes gates compare the same task, model and reasoning effort. The
aggregate half gives each shared task equal weight, regardless of how often it
ran or how many configurations it used.

A harness edited several times a day never gives one version enough runs to be
confirmed (one agent: 60 versions in ten days, a median of two runs each), so
the window gate judges the last `window` runs against the `window` before them,
whatever versions they span, and names the versions inside. It regresses when
the pass rate over shared tasks drops by more than the noise floor with at least
two recent runs failing tasks that passed before, or denials per 100 tool calls
rise by DENIALS_RISE or more.

Both gates judge settled runs only. A partial is work not finished: the next run on
its task replaces it, and a task whose latest run is partial is open, judged by
neither gate until a pass or a fail settles it. The success rates shown still count
a partial as not passed.

They also judge matched figures only. The improvement shown to a person falls
back, in order, from the baseline's shared tasks to the window's shared tasks
to the window's plain pass rates, and names which one it is: task ids rarely
repeat across versions, so a matched figure alone is nearly always empty.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from statistics import median
from typing import Any, Literal

from .const import (
    DEFAULT_WINDOW,
    FIELD_AMENDMENTS,
    FIELD_CLIENT,
    FIELD_COST,
    FIELD_DENIAL_CLASSES,
    FIELD_DENIALS,
    FIELD_DURATION,
    FIELD_EFFORT,
    FIELD_HARNESS,
    FIELD_INTERVENTIONS,
    FIELD_MODEL,
    FIELD_NOTES,
    FIELD_OUTCOME,
    FIELD_RECORDED_AT,
    FIELD_RUN_KEY,
    FIELD_TASK_ID,
    FIELD_TOOL_CALLS,
    FIELD_TURNS,
    FIELD_VERIFICATION,
    FIELD_VERIFIED,
    ORIGINAL_VERIFICATION_KINDS,
    OUTCOME_PARTIAL,
    OUTCOME_PASS,
    VERIFICATION_KINDS,
    VERIFICATION_LATER_COMPLETION,
    VERIFICATION_OWNER_ACCEPTED,
    VERIFICATION_REVIEW_FAILED,
)

_HOOK_RUN_KEY = r"[0-9a-f]{24}"
_COMPLETION_REASON = re.compile(
    rf"completed later: run {_HOOK_RUN_KEY} on this task passed"
)
_LEVEL_REPR = re.compile(r"\{'level': '([\w.-]{1,40})'\}")
_HOOKS_WITHOUT_DENIALS = {"antigravity", "cline", "cursor"}


def verification_receipts(run: dict[str, Any]) -> dict[str, Any]:
    """Return the verification receipts and reviews for the current outcome."""
    evidence = run.get(FIELD_VERIFICATION)
    if not isinstance(evidence, dict):
        return {}
    return {
        kind: receipt
        for kind, receipt in evidence.items()
        if kind in VERIFICATION_KINDS
        and isinstance(receipt, dict)
        and receipt.get("kind") == kind
        and receipt.get("outcome") == run.get(FIELD_OUTCOME)
    }


def verification_status(
    run: dict[str, Any],
) -> Literal[
    "human_confirmed",
    "evidence_verified",
    "completed_later",
    "owner_accepted",
    "verification_failed",
    "self_reported",
]:
    """Classify the run's verification separately from its recorded outcome."""
    if run.get(FIELD_VERIFIED):
        return "human_confirmed"
    receipts = verification_receipts(run)
    if any(kind in receipts for kind in ORIGINAL_VERIFICATION_KINDS):
        return "evidence_verified"
    if VERIFICATION_LATER_COMPLETION in receipts:
        return "completed_later"
    if VERIFICATION_OWNER_ACCEPTED in receipts:
        return "owner_accepted"
    if VERIFICATION_REVIEW_FAILED in receipts:
        return "verification_failed"
    return "self_reported"


def _imputed_denial_zero(run: dict[str, Any]) -> bool:
    """Older Home Assistant schemas inserted a zero for these hook reporters."""
    return (
        run.get(FIELD_CLIENT) in _HOOKS_WITHOUT_DENIALS
        and re.fullmatch(_HOOK_RUN_KEY, str(run.get(FIELD_RUN_KEY, ""))) is not None
        and str(run.get(FIELD_NOTES, "")).startswith(
            ("self-reported", "confirmed by hand")
        )
    )


@dataclass
class DenialSample:
    """Denials and calls measured together, with the size of that sample."""

    runs: int = 0
    calls: int = 0
    denials: int = 0

    @classmethod
    def from_runs(cls, runs: list[dict[str, Any]]) -> DenialSample:
        sample = cls()
        for run in runs:
            sample.add(run)
        return sample

    def add(self, run: dict[str, Any]) -> None:
        calls = run.get(FIELD_TOOL_CALLS)
        denials = run.get(FIELD_DENIALS)
        if (
            type(calls) is int
            and calls > 0
            and type(denials) is int
            and denials >= 0
            and (denials > 0 or not _imputed_denial_zero(run))
        ):
            self.runs += 1
            self.calls += calls
            self.denials += denials

    @property
    def rate(self) -> float | None:
        return round(100.0 * self.denials / self.calls, 2) if self.calls else None


@dataclass
class HarnessStats:
    """What one harness version has done so far."""

    version: str
    runs: int = 0
    settled_runs: int = 0
    passes: int = 0
    verified: int = 0
    turns: list[int] = field(default_factory=list)
    durations: list[float] = field(default_factory=list)
    interventions: int = 0
    denials: int = 0
    denial_sample: DenialSample = field(default_factory=DenialSample)
    cost: float = 0.0
    first_seen: str = ""
    last_seen: str = ""

    @property
    def pass_rate(self) -> float:
        """Passes as a percentage of runs. Partial counts as not passed."""
        return round(100.0 * self.passes / self.runs, 1) if self.runs else 0.0

    @property
    def verified_rate(self) -> float:
        return round(100.0 * self.verified / self.runs, 1) if self.runs else 0.0

    @property
    def median_turns(self) -> float | None:
        return float(median(self.turns)) if self.turns else None

    @property
    def median_duration(self) -> float | None:
        return round(float(median(self.durations)), 1) if self.durations else None

    @property
    def interventions_per_run(self) -> float:
        return round(self.interventions / self.runs, 2) if self.runs else 0.0

    @property
    def denials_per_run(self) -> float:
        return round(self.denials / self.runs, 2) if self.runs else 0.0

    @property
    def denials_per_100_calls(self) -> float | None:
        """A refusal happens per action, so this rate does not grow with run size."""
        return self.denial_sample.rate

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "runs": self.runs,
            "pass_rate": self.pass_rate,
            "verified_rate": self.verified_rate,
            "median_turns": self.median_turns,
            "median_duration_s": self.median_duration,
            "interventions_per_run": self.interventions_per_run,
            "denials_per_run": self.denials_per_run,
            "denials_per_100_calls": self.denials_per_100_calls,
            "cost_usd": round(self.cost, 4),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }


def _add(s: HarnessStats, run: dict[str, Any]) -> None:
    s.runs += 1
    s.passes += run.get(FIELD_OUTCOME) == OUTCOME_PASS
    s.verified += verification_status(run) in ("human_confirmed", "evidence_verified")
    if run.get(FIELD_TURNS) is not None:
        s.turns.append(int(run[FIELD_TURNS]))
    if run.get(FIELD_DURATION) is not None:
        s.durations.append(float(run[FIELD_DURATION]))
    s.interventions += int(run.get(FIELD_INTERVENTIONS) or 0)
    s.denials += int(run.get(FIELD_DENIALS) or 0)
    s.cost += float(run.get(FIELD_COST) or 0.0)
    s.last_seen = str(run.get(FIELD_RECORDED_AT, ""))


def by_harness(runs: list[dict[str, Any]]) -> dict[str, HarnessStats]:
    """Statistics per harness version, in first-seen order."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        grouped.setdefault(str(run[FIELD_HARNESS]), []).append(run)
    return {version: aggregate(group, version) for version, group in grouped.items()}


def aggregate(
    runs: list[dict[str, Any]], label: str, *, for_window: bool = False
) -> HarnessStats:
    """One set of statistics over any runs, whatever versions they used."""
    s = HarnessStats(
        version=label,
        first_seen=str(runs[0].get(FIELD_RECORDED_AT, "")) if runs else "",
    )
    for run in runs:
        _add(s, run)
    s.settled_runs = len(settled(runs))
    eligible_calls = (
        settled(runs, include_completed_segments=True) if for_window else runs
    )
    s.denial_sample = DenialSample.from_runs(eligible_calls)
    return s


def denial_classes(runs: list[dict[str, Any]]) -> Counter[str]:
    """Why runs were refused, summed: a classifier rule, a hook, or the person."""
    total: Counter[str] = Counter()
    for run in runs:
        for name, count in (run.get(FIELD_DENIAL_CLASSES) or {}).items():
            total[str(name)] += int(count)
    return total


def versions_in(runs: list[dict[str, Any]]) -> list[tuple[str, int]]:
    """The harness versions these runs used, first-seen order, with run counts."""
    counts: Counter[str] = Counter(str(r[FIELD_HARNESS]) for r in runs)
    return [(v, counts[v]) for v in dict.fromkeys(str(r[FIELD_HARNESS]) for r in runs)]


def current_version(runs: list[dict[str, Any]]) -> str | None:
    """The harness the most recent run used."""
    return str(runs[-1][FIELD_HARNESS]) if runs else None


def baseline_version(
    stats: dict[str, HarnessStats],
    pinned: str | None,
    min_runs: int,
    current: str | None = None,
) -> str | None:
    """The version the current one is measured against.

    A pinned version wins outright, so a human can hold the bar where they
    want it. Otherwise it is the confirmed version seen most recently, other
    than the current one: the nearest earlier work, the likeliest to share
    tasks with it.
    """
    if pinned and pinned in stats:
        return pinned
    confirmed = [
        s for s in stats.values() if s.settled_runs >= min_runs and s.version != current
    ]
    if not confirmed:
        return None
    return max(confirmed, key=lambda s: s.last_seen).version


def _completion_amendment(run: dict[str, Any]) -> bool:
    """The installed ledger records its later-pass link in the amendment reason."""
    amendments = run.get(FIELD_AMENDMENTS)
    if not amendments:
        return False
    change = amendments[-1]
    return (
        change.get("from") == OUTCOME_PARTIAL
        and change.get("to") == OUTCOME_PASS
        and _COMPLETION_REASON.fullmatch(str(change.get("reason", ""))) is not None
    )


def settled(
    runs: list[dict[str, Any]], *, include_completed_segments: bool = False
) -> list[dict[str, Any]]:
    """The runs a gate may judge: no partial, and no run of a task left open.

    A partial is replaced by the next run on its task; a task whose latest run is
    partial is open until a pass or a fail settles it. A segment completed later
    contributes measured tool activity without counting as an independent attempt.
    """
    independent = [r for r in runs if not _completion_amendment(r)]
    latest = {
        str(r[FIELD_TASK_ID]): r.get(FIELD_OUTCOME)
        for r in independent
        if r.get(FIELD_TASK_ID)
    }
    open_tasks = {t for t, outcome in latest.items() if outcome == OUTCOME_PARTIAL}
    return [
        r
        for r in (runs if include_completed_segments else independent)
        if r.get(FIELD_OUTCOME) != OUTCOME_PARTIAL
        and str(r.get(FIELD_TASK_ID)) not in open_tasks
    ]


type MatchKey = tuple[str, str, str]


def _match_key(run: dict[str, Any]) -> MatchKey:
    effort = str(run.get(FIELD_EFFORT) or "")
    legacy_effort = _LEVEL_REPR.fullmatch(effort)
    return (
        str(run[FIELD_TASK_ID]),
        str(run.get(FIELD_MODEL) or ""),
        legacy_effort[1] if legacy_effort else effort,
    )


def _passed_configurations(runs: list[dict[str, Any]]) -> set[MatchKey]:
    return {
        _match_key(r)
        for r in runs
        if r.get(FIELD_TASK_ID)
        and r.get(FIELD_OUTCOME) == OUTCOME_PASS
        and not _completion_amendment(r)
    }


def regressions(
    runs: list[dict[str, Any]], baseline: str | None, current: str | None
) -> list[str]:
    """Tasks the baseline solved whose latest settled run on the current version failed.

    This is the per-task half of preserve-and-extend: a higher aggregate pass
    rate does not excuse breaking something that used to work. An open task is
    not failed yet.
    """
    if not baseline or not current or baseline == current:
        return []
    solved = _passed_configurations([r for r in runs if r[FIELD_HARNESS] == baseline])
    latest = {
        _match_key(r): r.get(FIELD_OUTCOME)
        for r in settled([r for r in runs if r[FIELD_HARNESS] == current])
        if r.get(FIELD_TASK_ID)
    }
    return sorted(
        {key[0] for key in solved & latest.keys() if latest[key] != OUTCOME_PASS}
    )


def shared_rates(
    before: list[dict[str, Any]], after: list[dict[str, Any]]
) -> tuple[float, float, int] | None:
    """Equal weight per task, and per comparable configuration within a task."""

    def results(runs: list[dict[str, Any]]) -> dict[MatchKey, float]:
        totals: Counter[MatchKey] = Counter()
        passed: Counter[MatchKey] = Counter()
        for r in settled(runs):
            if r.get(FIELD_TASK_ID):
                key = _match_key(r)
                totals[key] += 1
                passed[key] += r.get(FIELD_OUTCOME) == OUTCOME_PASS
        return {key: passed[key] / count for key, count in totals.items()}

    prior, recent = results(before), results(after)
    common = sorted(prior.keys() & recent.keys())
    configs = Counter(task for task, _, _ in common)
    if not configs:
        return None

    def rate(values: dict[MatchKey, float]) -> float:
        return round(
            100.0 * sum(values[key] / configs[key[0]] for key in common) / len(configs),
            1,
        )

    return rate(prior), rate(recent), len(configs)


def matched_rates(
    runs: list[dict[str, Any]], baseline: str | None, current: str | None
) -> tuple[float, float, int] | None:
    """Baseline and current pass rates over only the tasks both ran, and how many."""
    if not baseline or not current or baseline == current:
        return None
    return shared_rates(
        [r for r in runs if str(r[FIELD_HARNESS]) == baseline],
        [r for r in runs if str(r[FIELD_HARNESS]) == current],
    )


def model_of(runs: list[dict[str, Any]]) -> str | None:
    """The model most of these runs reported; a tie goes to the first name."""
    counts = Counter(str(r[FIELD_MODEL]) for r in runs if r.get(FIELD_MODEL))
    if not counts:
        return None
    return min(counts, key=lambda m: (-counts[m], m))


def dominant_model(runs: list[dict[str, Any]], version: str | None) -> str | None:
    """The model most runs on this version reported; a tie goes to the first name."""
    if not version:
        return None
    return model_of([r for r in runs if str(r[FIELD_HARNESS]) == version])


# How far denials per 100 tool calls may rise before the window regresses, with
# MIN_CALLS or more calls on both sides. Per run, one long span inflates the count
# (0.3 to 1.5 per run was 0.44 to 0.70 per 100 calls; one run held 1768 of 2154).
DENIALS_RISE = 1.0
MIN_CALLS = 100
# A denial class seen this often in the recent window is recurring: by the harness rule,
# the second occurrence of a failure becomes a capability.
RECURRING = 2
# One run is noise and two are a signal: a shared task with a single recent run
# turns one partial into a 100-point drop (Codex, 2026-10-27).
MIN_WORSE_RUNS = 2


def worse_runs(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> int:
    """Settled runs in `after` that did not pass, on a task that passed in `before`."""
    passed = _passed_configurations(settled(before))
    return sum(
        1
        for r in settled(after)
        if r.get(FIELD_TASK_ID)
        and _match_key(r) in passed
        and r.get(FIELD_OUTCOME) != OUTCOME_PASS
    )


@dataclass
class Window:
    """The last `size` runs judged against the `size` before them."""

    size: int
    recent: HarnessStats | None = None
    prior: HarnessStats | None = None
    improvement: float | None = None
    # Plain pass-rate change over two different task mixes: shown, never gated.
    raw_improvement: float | None = None
    shared_tasks: int = 0
    model_changed: bool = False
    regressed: bool = False
    versions: list[tuple[str, int]] = field(default_factory=list)
    recurring: list[tuple[str, int]] = field(default_factory=list)


def window(runs: list[dict[str, Any]], size: int, tolerance: float) -> Window:
    """The window gate. Needs twice `size` runs before it compares anything.

    The mean per-task pass-rate drop must exceed max(tolerance, 150 / size) points
    and rest on MIN_WORSE_RUNS recent runs that failed a task which passed before.
    """
    w = Window(size=size)
    if size < 1 or not runs:
        return w
    recent = runs[-size:]
    w.recent = aggregate(recent, f"last {size} runs", for_window=True)
    w.versions = versions_in(recent)
    w.recurring = [
        (name, n) for name, n in denial_classes(recent).most_common() if n >= RECURRING
    ]
    if len(runs) < 2 * size:
        return w
    prior = runs[-2 * size : -size]
    w.prior = aggregate(prior, f"the {size} runs before", for_window=True)
    w.raw_improvement = round(w.recent.pass_rate - w.prior.pass_rate, 1)
    shared = shared_rates(prior, recent)
    if shared:
        w.improvement = round(shared[1] - shared[0], 1)
        w.shared_tasks = shared[2]
    before, after = model_of(prior), model_of(recent)
    w.model_changed = bool(before and after and before != after)
    floor = max(abs(tolerance), 150.0 / size)
    dropped = (
        w.improvement is not None
        and w.improvement < -floor
        and worse_runs(prior, recent) >= MIN_WORSE_RUNS
    )
    recent_denials = w.recent.denial_sample
    prior_denials = w.prior.denial_sample
    rate_now = recent_denials.rate
    rate_before = prior_denials.rate
    more_denials = (
        rate_now is not None
        and rate_before is not None
        and min(recent_denials.calls, prior_denials.calls) >= MIN_CALLS
        and rate_now - rate_before >= DENIALS_RISE
    )
    w.regressed = dropped or (not w.model_changed and more_denials)
    return w


@dataclass
class Snapshot:
    """Everything the entities show, computed from the run list."""

    total_runs: int
    total_cost: float
    current: HarnessStats | None
    baseline: HarnessStats | None
    baseline_pinned: bool
    regressed_tasks: list[str]
    improvement: float | None
    comparable_tasks: int
    model_changed: bool
    regressed: bool
    confirmed: bool
    last_run: dict[str, Any] | None
    versions: dict[str, HarnessStats]
    window: Window
    # Shown to people; the gates never read it: `improvement`, else the window's.
    shown_improvement: float | None = None
    improvement_basis: str | None = None


# What the shown improvement compares.
BASIS_BASELINE_TASKS = "baseline_shared_tasks"
BASIS_WINDOW_TASKS = "window_shared_tasks"
BASIS_WINDOW_RUNS = "window_all_runs"


def shown(improvement: float | None, w: Window) -> tuple[float | None, str | None]:
    """The first figure there is: baseline shared tasks, window shared tasks,
    window pass rates over whatever each side ran."""
    if improvement is not None:
        return improvement, BASIS_BASELINE_TASKS
    if w.improvement is not None:
        return w.improvement, BASIS_WINDOW_TASKS
    if w.raw_improvement is not None:
        return w.raw_improvement, BASIS_WINDOW_RUNS
    return None, None


def snapshot(
    runs: list[dict[str, Any]],
    pinned: str | None,
    min_runs: int,
    tolerance: float,
    window_size: int = DEFAULT_WINDOW,
) -> Snapshot:
    """Compute both gates and every derived figure in one place."""
    stats = by_harness(runs)
    cur = current_version(runs)
    base = baseline_version(stats, pinned, min_runs, cur)
    cur_stats = stats.get(cur) if cur else None
    base_stats = stats.get(base) if base else None
    regressed_tasks = regressions(runs, base, cur)
    matched = matched_rates(runs, base, cur)
    improvement = round(matched[1] - matched[0], 1) if matched else None
    base_model, cur_model = dominant_model(runs, base), dominant_model(runs, cur)
    model_changed = bool(base_model and cur_model and base_model != cur_model)
    confirmed = bool(cur_stats and cur_stats.settled_runs >= min_runs)
    # Aggregate half of the gate needs the current version confirmed, or one
    # bad early run would flag every fresh harness. The per-task half fires
    # immediately: a task that used to pass and now fails is evidence on its own.
    aggregate_drop = bool(
        confirmed and improvement is not None and improvement < -abs(tolerance)
    )
    regressed = aggregate_drop or bool(regressed_tasks)
    win = window(runs, window_size, tolerance)
    shown_improvement, basis = shown(improvement, win)
    return Snapshot(
        total_runs=len(runs),
        total_cost=round(sum(float(r.get(FIELD_COST) or 0.0) for r in runs), 4),
        current=cur_stats,
        baseline=base_stats,
        baseline_pinned=bool(pinned and pinned in stats),
        regressed_tasks=regressed_tasks,
        improvement=improvement,
        comparable_tasks=matched[2] if matched else 0,
        model_changed=model_changed,
        regressed=regressed,
        confirmed=confirmed,
        last_run=runs[-1] if runs else None,
        versions=stats,
        window=win,
        shown_improvement=shown_improvement,
        improvement_basis=basis,
    )

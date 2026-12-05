"""The arithmetic, without Home Assistant.

Loads metrics.py by path so a bare checkout can run this suite. Each of the
gate's two halves is driven to both outcomes and the threshold edges are pinned.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import types

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PKG = os.path.join(ROOT, "custom_components", "agent_harness_performance_tracker")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"agent_harness_performance_tracker.{name}", os.path.join(PKG, f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# metrics imports `.const` relatively, so give it a package to be relative to.
_pkg = types.ModuleType("agent_harness_performance_tracker")
_pkg.__path__ = [PKG]
sys.modules["agent_harness_performance_tracker"] = _pkg
const = _load("const")
metrics = _load("metrics")


def run(harness, outcome="pass", task=None, **extra):
    r = {
        "harness_version": harness,
        "outcome": outcome,
        "recorded_at": extra.pop("at", ""),
    }
    if task:
        r["task_id"] = task
    r.update(extra)
    return r


def test_by_harness_counts_passes_and_medians():
    runs = [
        run("v1", turns=10, duration_s=100.0, interventions=1, cost_usd=0.5, at="a"),
        run("v1", "fail", turns=30, duration_s=300.0, denials=2, at="b"),
        run("v1", "partial", at="c"),
    ]
    s = metrics.by_harness(runs)["v1"]
    assert s.runs == 3
    assert s.passes == 1
    assert s.pass_rate == 33.3
    assert s.median_turns == 20.0
    assert s.median_duration == 200.0
    assert s.interventions_per_run == 0.33
    assert s.denials_per_run == 0.67
    assert s.cost == 0.5
    assert s.first_seen == "a" and s.last_seen == "c"


def test_empty_stats_are_zero_not_errors():
    s = metrics.HarnessStats(version="x")
    assert s.pass_rate == 0.0
    assert s.median_turns is None
    assert s.median_duration is None
    assert s.as_dict()["runs"] == 0


def test_baseline_needs_confirmation():
    runs = [run("v1")] * 3 + [run("v2", "fail")] * 2
    stats = metrics.by_harness(runs)
    assert metrics.baseline_version(stats, None, min_runs=5) is None
    assert metrics.baseline_version(stats, None, min_runs=3) == "v1"


def test_baseline_is_the_latest_confirmed_version_before_the_current():
    runs = [run("old", at="1")] * 4 + [run("new", "fail", at="2")] * 4
    stats = metrics.by_harness(runs)
    # Recency, not pass rate: the 0% version seen last is the bar.
    assert metrics.baseline_version(stats, None, 4) == "new"
    # The current version is never its own baseline.
    assert metrics.baseline_version(stats, None, 4, current="new") == "old"
    assert metrics.baseline_version(stats, None, 4, current="old") == "new"
    only = metrics.by_harness([run("v", at="1")] * 4)
    assert metrics.baseline_version(only, None, 4, current="v") is None


def test_pinned_baseline_wins_even_if_unconfirmed():
    runs = [run("v1")] * 5 + [run("v2", "fail")]
    stats = metrics.by_harness(runs)
    assert metrics.baseline_version(stats, "v2", 5) == "v2"
    # A pin naming a version with no runs is ignored.
    assert metrics.baseline_version(stats, "ghost", 5) == "v1"


def test_regressions_are_tasks_the_baseline_solved_that_now_fail():
    runs = [
        run("v1", task="a"),
        run("v1", task="b"),
        run("v1", "fail", task="c"),
        run("v2", "fail", task="a"),  # regressed
        run("v2", task="b"),  # kept
        run("v2", task="c"),  # newly solved: no regression
        run("v2", "fail", task="d"),  # never solved before: no regression
    ]
    assert metrics.regressions(runs, "v1", "v2") == ["a"]
    assert metrics.regressions(runs, "v1", "v1") == []
    assert metrics.regressions(runs, None, "v2") == []


def test_regression_uses_latest_outcome_per_task():
    runs = [run("v1", task="a"), run("v2", "fail", task="a"), run("v2", task="a")]
    assert metrics.regressions(runs, "v1", "v2") == []


def test_snapshot_aggregate_gate_needs_confirmation_and_tolerance():
    # Each v2 block ends on a pass, so the per-task half stays off and only the
    # aggregate half is under test.
    base = [run("v1", task="t", at=str(i)) for i in range(10)]  # 100% baseline
    runs = [*base, run("v2", "fail", task="t", at="x"), run("v2", task="t")]
    snap = metrics.snapshot(runs, None, min_runs=10, tolerance=5.0)
    assert snap.baseline.version == "v1"
    assert snap.current.version == "v2"
    assert snap.improvement == -50.0
    assert snap.comparable_tasks == 1
    assert snap.confirmed is False
    assert snap.regressed is False  # two runs on a fresh harness are not a verdict

    runs = base + [run("v2", "fail", task="t")] * 9 + [run("v2", task="t")]
    snap = metrics.snapshot(runs, None, 10, 5.0)
    assert snap.confirmed is True
    assert snap.regressed_tasks == []
    assert snap.regressed is True


def test_snapshot_tolerance_edge():
    base = [run("v1", task="t", at=str(i)) for i in range(10)]
    runs = (
        base + [run("v2", "fail", task="t")] + [run("v2", task="t") for _ in range(19)]
    )
    assert (
        metrics.snapshot(runs, None, 10, 5.0).regressed is False
    )  # exactly -5.0 (95%)
    runs = (
        base
        + [run("v2", "fail", task="t")] * 2
        + [run("v2", task="t") for _ in range(19)]
    )
    assert metrics.snapshot(runs, None, 10, 5.0).regressed is True  # 90.5%


def test_snapshot_different_task_mixes_are_not_compared():
    # v1 only ran an easy task, v2 only a hard one: the rates differ by the mix.
    runs = [run("v1", task="easy", at=str(i)) for i in range(10)]
    runs += [run("v2", "fail", task="hard") for _ in range(10)]
    snap = metrics.snapshot(runs, None, 10, 5.0)
    assert snap.confirmed is True
    assert snap.comparable_tasks == 0
    assert snap.improvement is None
    assert snap.regressed is False
    # Shown, never gated: the window's plain rates, named as such.
    assert snap.shown_improvement == -100.0
    assert snap.improvement_basis == metrics.BASIS_WINDOW_RUNS


def test_snapshot_compares_only_the_shared_tasks():
    runs = [run("v1", task="t", at=str(i)) for i in range(10)]
    runs += [
        run("v1", "fail", task="only-v1") for _ in range(10)
    ]  # drags v1's raw rate to 50%
    runs += [run("v2", "fail", task="t")] * 5 + [run("v2", task="t")] * 5
    snap = metrics.snapshot(runs, None, 10, 5.0)
    assert snap.baseline.pass_rate == 50.0 and snap.current.pass_rate == 50.0
    assert snap.comparable_tasks == 1
    assert snap.improvement == -50.0  # 100% -> 50% on the task both ran
    assert snap.regressed is True
    assert snap.shown_improvement == -50.0
    assert snap.improvement_basis == metrics.BASIS_BASELINE_TASKS


def test_snapshot_task_frequency_changes_are_neutral():
    before = [run("v1", task="easy")] * 9 + [run("v1", "fail", task="hard")]
    after = [run("v2", task="easy")] + [run("v2", "fail", task="hard")] * 9
    snap = metrics.snapshot(before + after, "v1", 10, 5.0)
    assert snap.baseline.pass_rate == 90.0 and snap.current.pass_rate == 10.0
    assert metrics.shared_rates(before, after) == (50.0, 50.0, 2)
    assert snap.improvement == 0.0 and snap.regressed is False


def test_snapshot_model_change_holds_the_aggregate_gate():
    runs = [run("v1", task="t", model="m1", at=str(i)) for i in range(10)]
    runs += [run("v2", "fail", task="t", model="m2")] * 9 + [
        run("v2", task="t", model="m2")
    ]
    snap = metrics.snapshot(runs, None, 10, 5.0)
    assert snap.model_changed is True
    assert snap.improvement is None
    assert snap.regressed is False  # the drop cannot be laid at the harness's door
    same = [dict(r, model="m1") for r in runs]
    assert metrics.snapshot(same, None, 10, 5.0).regressed is True


def test_a_model_mix_shift_does_not_change_matched_performance():
    before = [
        *_passes(9, version="v1", model="a"),
        run("v1", "fail", task="t", model="b"),
    ]
    after = [run("v2", "fail", task="t", model="b")] * 4 + _passes(
        6, version="v2", model="a"
    )
    snap = metrics.snapshot(before + after, "v1", 10, 5.0, 10)
    assert snap.improvement == snap.window.improvement == 0.0
    assert not snap.regressed and not snap.window.regressed


def test_the_latest_failure_requires_matching_model_and_effort():
    before = _passes(10, version="v1", model="a", effort="high")
    failure = run("v2", "fail", task="t", model="a", effort="low")
    changed = metrics.snapshot([*before, failure], "v1", 10, 5.0)
    assert changed.improvement is None and changed.regressed_tasks == []
    same = metrics.snapshot([*before, dict(failure, effort="high")], "v1", 10, 5.0)
    assert same.improvement == -100.0 and same.regressed_tasks == ["t"]


def test_different_effort_success_cannot_clear_a_failed_configuration():
    before = [
        run("v1", task="t", model="a", effort="{'level': 'high'}"),
        run("v1", "partial", task="t", model="a", effort="high"),
    ]
    failure = run("v2", "fail", task="t", model="a", effort="high")
    different = run("v2", task="t", model="a", effort="low")
    same = dict(different, effort="high")
    assert metrics.regressions([*before, failure, different], "v1", "v2") == ["t"]
    assert metrics.regressions([*before, failure, different, same], "v1", "v2") == []


def test_partials_cannot_confirm_a_version():
    before = _passes(10, version="v1")
    after = [run("v2", "partial", task=f"open-{i}") for i in range(8)]
    after += [run("v2", "fail", task="t"), run("v2", task="t")]
    snap = metrics.snapshot(before + after, "v1", 10, 5.0)
    assert snap.current.runs == 10
    assert snap.improvement == -50.0
    assert not snap.confirmed and not snap.regressed
    assert (
        metrics.baseline_version(metrics.by_harness(after), None, min_runs=10) is None
    )


def test_a_completion_amendment_corrects_the_score_without_retesting_old_harness():
    amended = run(
        "v1",
        task="t",
        amendments=[
            {
                "from": "partial",
                "to": "pass",
                "reason": (
                    "completed later: run a12b34c56d78e90fa12b34c5 on this task passed"
                ),
            }
        ],
    )
    runs = [amended, run("v2", task="t"), run("v3", "fail", task="t")]
    snap = metrics.snapshot(runs, "v1", 1, 5.0)
    assert snap.baseline.pass_rate == 100.0
    assert snap.improvement is None and not snap.regressed
    corrected = dict(
        amended,
        amendments=[
            {"from": "partial", "to": "pass", "reason": "original run was complete"}
        ],
    )
    assert metrics.snapshot([corrected, *runs[1:]], "v1", 1, 5.0).regressed


def test_runs_without_a_task_id_are_not_compared():
    runs = [run("v1", at=str(i)) for i in range(10)] + [run("v2", "fail")] * 10
    snap = metrics.snapshot(runs, None, 10, 5.0)
    assert snap.improvement is None and snap.regressed is False


def test_snapshot_task_gate_fires_before_confirmation():
    runs = [run("v1", task="t") for _ in range(10)] + [run("v2", "fail", task="t")]
    snap = metrics.snapshot(runs, None, 10, 5.0)
    assert snap.confirmed is False
    assert snap.regressed_tasks == ["t"]
    assert snap.regressed is True


def test_snapshot_empty_and_single_version():
    empty = metrics.snapshot([], None, 10, 5.0)
    assert empty.total_runs == 0 and empty.current is None and empty.regressed is False
    one = metrics.snapshot([run("v1")] * 12, None, 10, 5.0)
    # The only version is the current one, so there is no earlier bar.
    assert one.baseline is None and one.improvement is None and one.regressed is False


def test_snapshot_totals():
    runs = [run("v1", cost_usd=1.25), run("v2", cost_usd=0.75)]
    snap = metrics.snapshot(runs, None, 1, 5.0)
    assert snap.total_cost == 2.0
    assert snap.last_run["harness_version"] == "v2"
    assert set(snap.versions) == {"v1", "v2"}


def _passes(n, version="v", task="t", **extra):
    return [run(version, task=task, **extra) for _ in range(n)]


def test_window_needs_twice_its_size_before_comparing():
    w = metrics.window(_passes(15), 10, 5.0)
    assert w.recent.runs == 10 and w.prior is None
    assert w.improvement is None and w.regressed is False


def test_window_one_bad_run_is_noise_two_are_a_regression():
    one = metrics.window(
        _passes(10) + _passes(9) + [run("v", "fail", task="t")], 10, 5.0
    )
    assert one.improvement == -10.0 and one.regressed is False
    two = metrics.window(
        _passes(10) + _passes(8) + [run("v", "fail", task="t")] * 2, 10, 5.0
    )
    assert two.improvement == -20.0 and two.regressed is True
    assert two.shared_tasks == 1


def test_window_floor_follows_the_tolerance_when_that_is_wider():
    w = metrics.window(
        _passes(10) + _passes(8) + [run("v", "fail", task="t")] * 2, 10, 25.0
    )
    assert w.improvement == -20.0 and w.regressed is False


def test_window_task_frequency_changes_preserve_raw_statistics():
    prior = (
        _passes(3, task="easy")
        + [run("v", "fail", task="hard")]
        + _passes(4, task="prior-only")
        + [run("v", "fail", task="prior-only")] * 2
    )
    recent = [
        *_passes(1, task="easy"),
        run("v", "fail", task="hard"),
        *_passes(7, task="recent-only"),
        run("v", "fail", task="recent-only"),
    ]
    w = metrics.window(prior + recent, 10, 5.0)
    assert w.prior.pass_rate == 70.0 and w.recent.pass_rate == 80.0
    assert metrics.shared_rates(prior, recent) == (50.0, 50.0, 2)
    assert w.shared_tasks == 2 and w.improvement == 0.0 and w.regressed is False
    declined = [
        dict(r, outcome="fail") if r.get("task_id") == "easy" else r for r in recent
    ]
    broken = metrics.window(prior + declined, 10, 5.0)
    assert broken.recent.pass_rate == 70.0
    # One run went worse: a 50-point figure on noise.
    assert broken.improvement == -50.0 and broken.regressed is False


def test_window_a_single_run_on_a_shared_task_is_noise():
    # Codex, 2026-10-27: two passes before, one partial after, read as -100 points.
    # A partial is now an open task; one fail is still noise.
    prior = _passes(2, task="build") + _passes(8, task="other")
    one = metrics.window(
        [*prior, run("v", "fail", task="build"), *_passes(9, task="new")], 10, 5.0
    )
    assert one.improvement == -100.0 and one.shared_tasks == 1
    assert one.regressed is False
    two = metrics.window(
        prior + [run("v", "fail", task="build")] * 2 + _passes(8, task="new"),
        10,
        5.0,
    )
    assert two.improvement == -100.0 and two.regressed is True


def test_window_denials_rising_per_100_calls_regress():
    prior = _passes(10, tool_calls=20, denials=0)
    rose = metrics.window(prior + _passes(10, tool_calls=20, denials=1), 10, 5.0)
    assert rose.recent.denials_per_100_calls == 5.0
    assert rose.regressed is True and rose.improvement == 0.0
    under = metrics.window(
        [
            *prior,
            *_passes(9, tool_calls=20, denials=0),
            run("v", task="t", tool_calls=20, denials=1),
        ],
        10,
        5.0,
    )
    assert under.recent.denials_per_100_calls == 0.5 and under.regressed is False


def test_window_one_long_run_does_not_read_as_more_denials():
    # 2026-09-27: 0.3 to 1.5 denials per run was 0.44 to 0.70 per 100 calls.
    prior = [
        *_passes(9, tool_calls=20, denials=0),
        run("v", task="t", tool_calls=20, denials=1),
    ]
    recent = [
        *_passes(9, tool_calls=20, denials=0),
        run("v", task="t", tool_calls=1800, denials=11),
    ]
    w = metrics.window(prior + recent, 10, 5.0)
    assert w.recent.denials_per_run - w.prior.denials_per_run >= 1.0
    assert w.regressed is False


def test_window_judges_denials_only_over_enough_calls():
    w = metrics.window(
        _passes(10, tool_calls=5, denials=0) + _passes(10, tool_calls=5, denials=1),
        10,
        5.0,
    )
    assert w.recent.denials_per_100_calls == 20.0 and w.regressed is False
    none = metrics.window(_passes(10) + _passes(10, denials=1), 10, 5.0)
    assert none.recent.denials_per_100_calls is None and none.regressed is False


def test_window_uses_the_same_observations_for_both_denial_counts():
    prior = [
        run("v", denials=5, tool_calls=100),
        run("v", tool_calls=900),
        run("v"),
    ]
    recent = [run("v", denials=5, tool_calls=100), run("v", denials=9), run("v")]
    w = metrics.window(prior + recent, 3, 5.0)
    assert w.prior.denials_per_100_calls == w.recent.denials_per_100_calls == 5.0
    assert not w.regressed


def test_window_minimum_tool_calls_excludes_unobserved_denials():
    prior = [run("v", denials=0, tool_calls=50), run("v", tool_calls=500)]
    recent = [run("v", denials=20, tool_calls=50), run("v", tool_calls=500)]
    w = metrics.window(prior + recent, 2, 5.0)
    assert w.prior.denials_per_100_calls == 0.0
    assert w.recent.denials_per_100_calls == 40.0
    assert not w.regressed


def test_denial_gate_waits_for_open_work_to_settle():
    prior = _passes(2, tool_calls=60, denials=0)
    recent = [
        run("v", task="t", tool_calls=60, denials=6),
        run("v", "partial", task="t", tool_calls=60, denials=6),
    ]
    w = metrics.window(prior + recent, 2, 5.0)
    assert w.recent.denials_per_100_calls is None
    assert not w.regressed


def test_denial_gate_measures_completed_segments_without_counting_extra_passes():
    prior = _passes(2, tool_calls=60, denials=0)
    amended = run(
        "v",
        task="t",
        tool_calls=120,
        denials=12,
        amendments=[
            {
                "from": "partial",
                "to": "pass",
                "reason": f"completed later: run {'a' * 24} on this task passed",
            }
        ],
    )
    recent = [amended, run("v", task="t", tool_calls=60, denials=0)]
    w = metrics.window(prior + recent, 2, 5.0)
    assert w.recent.settled_runs == 1
    assert w.recent.denials_per_100_calls == 6.67
    assert w.regressed


def test_window_holds_when_the_model_changed():
    w = metrics.window(
        _passes(10, model="a") + [run("v", "fail", task="t", model="b")] * 10, 10, 5.0
    )
    assert w.model_changed is True and w.improvement is None and w.regressed is False
    assert w.raw_improvement == -100.0


def test_window_without_shared_tasks_compares_no_rate():
    w = metrics.window(
        _passes(10, task="a") + [run("v", "fail", task="b")] * 10, 10, 5.0
    )
    assert w.improvement is None and w.shared_tasks == 0 and w.regressed is False
    assert w.raw_improvement == -100.0  # shown only: a 100-point raw drop gates nothing


def test_window_names_versions_and_recurring_denial_classes():
    recent = (
        _passes(3, version="v1", denial_classes={"hook:x": 1})
        + _passes(4, version="v2", denial_classes={"classifier:DNS": 1, "hook:x": 1})
        + _passes(3, version="v3")
    )
    w = metrics.window(_passes(10) + recent, 10, 5.0)
    assert w.versions == [("v1", 3), ("v2", 4), ("v3", 3)]
    assert w.recurring == [("hook:x", 7), ("classifier:DNS", 4)]
    once = metrics.window(
        [*_passes(9), run("v", task="t", denial_classes={"person": 1})], 10, 5.0
    )
    assert once.recurring == []


def test_snapshot_carries_the_window():
    snap = metrics.snapshot(_passes(25), None, 10, 5.0)
    assert snap.window.size == 10 and snap.window.recent.runs == 10
    small = metrics.snapshot(_passes(25), None, 10, 5.0, 5)
    assert small.window.size == 5 and small.window.prior.runs == 5


def test_shown_improvement_falls_back_to_the_window_shared_tasks():
    # The baseline ran only task a; the current version's own runs share task b.
    runs = [run("v1", task="a", at=str(i)) for i in range(10)]
    runs += [run("v2", task="b", at="2" + str(i)) for i in range(10)]
    runs += [run("v2", "fail", task="b", at="3")] * 5 + [run("v2", task="b")] * 5
    snap = metrics.snapshot(runs, None, 10, 5.0)
    assert snap.baseline.version == "v1" and snap.improvement is None
    assert snap.window.shared_tasks == 1
    assert snap.shown_improvement == -50.0
    assert snap.improvement_basis == metrics.BASIS_WINDOW_TASKS


def test_shown_improvement_is_unknown_with_nothing_to_compare():
    snap = metrics.snapshot(_passes(15), None, 10, 5.0)
    assert snap.shown_improvement is None and snap.improvement_basis is None


# A partial is work not finished. Codex, 2026-12-04: one session (the task id) passed,
# then reported partial while it waited on another agent, and the gate read it as
# a task the baseline solved now failing.
def _open_partial_runs():
    base = [run("v1", task="s", at=str(i)) for i in range(8)]
    base += [run("v1", "fail", task="other", at="9")] * 2
    return [*base, run("v2", task="s", at="a"), run("v2", "partial", task="s", at="b")]


def test_an_open_partial_is_not_a_regressed_task():
    runs = _open_partial_runs()
    snap = metrics.snapshot(runs, None, 10, 5.0)
    assert snap.baseline.version == "v1" and snap.current.version == "v2"
    assert snap.regressed_tasks == []
    assert snap.regressed is False
    # The raw success rate still counts the partial as not passed.
    assert snap.current.pass_rate == 50.0


def test_a_later_run_settles_an_open_partial():
    runs = _open_partial_runs()
    failed = metrics.snapshot([*runs, run("v2", "fail", task="s")], None, 10, 5.0)
    assert failed.regressed_tasks == ["s"] and failed.regressed is True
    passed = metrics.snapshot([*runs, run("v2", task="s")], None, 10, 5.0)
    assert passed.regressed_tasks == [] and passed.regressed is False


def test_a_partial_after_a_fail_leaves_the_task_open():
    runs = [run("v1", task="s"), run("v2", "fail", task="s")]
    assert metrics.regressions(runs, "v1", "v2") == ["s"]
    runs.append(run("v2", "partial", task="s"))
    assert metrics.regressions(runs, "v1", "v2") == []


def test_shared_rates_leave_out_open_tasks_and_replaced_partials():
    before = [run("v1", task="a"), run("v1", task="b")]
    # a is open (latest partial); b's partial was replaced by the pass after it.
    after = [
        run("v2", task="a"),
        run("v2", "partial", task="a"),
        run("v2", "partial", task="b"),
        run("v2", task="b"),
    ]
    assert metrics.shared_rates(before, after) == (100.0, 100.0, 1)
    # A fail after a partial still counts against the task.
    after.append(run("v2", "fail", task="b"))
    assert metrics.shared_rates(before, after) == (100.0, 50.0, 1)


def test_matched_rates_skip_a_task_open_on_the_current_version():
    snap = metrics.snapshot(_open_partial_runs(), None, 10, 5.0)
    assert snap.comparable_tasks == 0 and snap.improvement is None


def test_window_open_partials_on_a_task_that_passed_are_not_worse_runs():
    prior = _passes(2, task="build") + _passes(8, task="other")
    recent = prior[:8] + [run("v", "partial", task="build")] * 2
    assert metrics.worse_runs(prior, recent) == 0
    w = metrics.window(prior + recent, 10, 5.0)
    assert w.regressed is False
    settled = [*recent, run("v", "fail", task="build")]
    assert metrics.worse_runs(prior, settled) == 1

"""The dashboard arithmetic, without Home Assistant.

Loads dashboard.py by path like test_metrics.py. Each test pins a way the figures
could go wrong while still looking plausible: a mean of rates where counts belong,
a missing figure read as zero, a week boundary in the wrong zone.
"""

from __future__ import annotations

import copy
import importlib.util
import os
import sys
import types
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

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


_pkg = types.ModuleType("agent_harness_performance_tracker")
_pkg.__path__ = [PKG]
sys.modules["agent_harness_performance_tracker"] = _pkg
const = _load("const")
dashboard = _load("dashboard")

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
UTC_ZONE = ZoneInfo("UTC")


def run(at, harness="v1", outcome="pass", **extra):
    return {
        "harness_version": harness,
        "outcome": outcome,
        "recorded_at": at,
        **extra,
    }


def payload(runs, tz=UTC_ZONE, range_key="all", issues=None):
    return dashboard.agent_payload(
        entry_id="e1",
        name="Agent",
        program="codex",
        runs=runs,
        issues=issues or {},
        tz=tz,
        now=NOW,
        range_key=range_key,
    )


def test_pass_rate_weights_every_run_not_every_harness():
    # v1: 1 run, passed. v2: 9 runs, 3 passed. The mean of the two rates is 66.7;
    # the rate of the runs is 4 in 10.
    runs = [run("2026-11-02T10:00:00+00:00", "v1")] + [
        run(f"2026-11-0{3 + i // 3}T10:00:00+00:00", "v2", "pass" if i < 3 else "fail")
        for i in range(9)
    ]
    p = payload(runs)
    assert p["summary"]["pass_rate"] == 40.0
    assert p["summary"]["runs"] == 10
    assert [v["pass_rate"] for v in p["versions"]] == [100.0, 33.3]
    assert p["summary"]["versions"] == 2


def test_partial_is_not_a_pass_and_not_a_fail():
    runs = [
        run("2026-11-02T10:00:00+00:00", outcome="pass"),
        run("2026-11-02T11:00:00+00:00", outcome="partial"),
        run("2026-11-02T12:00:00+00:00", outcome="fail"),
        run("2026-11-02T13:00:00+00:00", outcome="fail"),
    ]
    s = payload(runs)["summary"]
    assert (s["passes"], s["partials"], s["fails"]) == (1, 1, 2)
    assert s["pass_rate"] == 25.0


def test_rolling_four_weeks_sums_counts_and_keeps_the_empty_weeks():
    # Monday weeks of 2026-11-02 (index 0), none in 1 to 3, then index 4 and 5.
    runs = [
        run("2026-11-03T10:00:00+00:00"),  # week 0: 1 run, 1 pass
        run("2026-11-30T10:00:00+00:00", outcome="fail"),  # week 4: 3 runs, 0 pass
        run("2026-11-30T11:00:00+00:00", outcome="fail"),
        run("2026-11-30T12:00:00+00:00", outcome="partial"),
    ]
    rows = payload(runs)["weekly"]
    assert [r["week"] for r in rows] == [
        "2026-11-02",
        "2026-11-09",
        "2026-11-16",
        "2026-11-23",
        "2026-11-30",
    ]
    assert [r["runs"] for r in rows] == [1, 0, 0, 0, 3]
    # A week with no runs has no rate of its own, and the rolling rate still sees
    # the three weeks that came before it.
    assert rows[1]["pass_rate"] is None
    assert rows[1]["coverage"]["duration"] == 0
    assert [r["rolling4_pass_rate"] for r in rows] == [100.0, 100.0, 100.0, 100.0, 0.0]
    assert [(r["rolling4_passes"], r["rolling4_runs"]) for r in rows] == [
        (1, 1),
        (1, 1),
        (1, 1),
        (1, 1),
        (0, 3),
    ]


def test_rolling_four_is_none_when_the_four_weeks_are_empty():
    runs = [
        run("2026-11-02T10:00:00+00:00"),
        run("2026-12-14T10:00:00+00:00", outcome="fail"),
    ]
    rows = payload(runs)["weekly"]
    assert len(rows) == 7
    assert [r["rolling4_pass_rate"] for r in rows] == [
        100.0,
        100.0,
        100.0,
        100.0,
        None,
        None,
        0.0,
    ]


def test_rolling_weights_the_busy_week_by_its_runs():
    runs = [run("2026-11-02T10:00:00+00:00")] + [
        run(f"2026-11-10T1{i}:00:00+00:00", outcome="fail") for i in range(4)
    ]
    rows = payload(runs)["weekly"]
    # 1 pass in 5 runs, not the mean of 100 and 0.
    assert rows[1]["rolling4_pass_rate"] == 20.0


def test_a_week_starts_on_monday_in_the_home_assistant_zone():
    # Sunday 23:30 UTC is already Monday 12:30 in Auckland (UTC+13 in November).
    sunday_night = run("2026-11-29T23:30:00+00:00")
    assert payload([sunday_night], ZoneInfo("Pacific/Auckland"))["weekly"][0][
        "week"
    ] == ("2026-11-30")
    assert payload([sunday_night], UTC_ZONE)["weekly"][0]["week"] == "2026-11-23"
    # Monday 03:00 UTC is still Sunday evening in Los Angeles (UTC-8).
    monday_early = run("2026-11-30T03:00:00+00:00")
    assert (
        payload([monday_early], ZoneInfo("America/Los_Angeles"))["weekly"][0]["week"]
        == "2026-11-23"
    )
    assert payload([monday_early], UTC_ZONE)["weekly"][0]["week"] == "2026-11-30"


def test_missing_figures_are_none_and_real_zeros_stay_zero():
    runs = [
        run("2026-11-02T10:00:00+00:00", duration_s=0, cost_usd=0, tool_calls=0),
        run(
            "2026-11-02T11:00:00+00:00",
            duration_s=30.0,
            input_tokens=100,  # one side of the total is not a total
        ),
        run("2026-11-02T12:00:00+00:00"),
    ]
    s = payload(runs)["summary"]
    assert s["median_duration_s"] == 15.0
    assert s["coverage"]["duration"] == 2
    assert s["cost_total"] == 0.0
    assert s["coverage"]["cost"] == 1
    assert s["median_tool_calls"] == 0.0
    assert s["median_tokens"] is None
    assert s["coverage"]["tokens"] == 0
    assert s["interventions_per_run"] is None
    assert s["denials_per_100_calls"] is None


def test_verified_zero_is_reported_when_everything_optional_is_missing():
    s = payload([run("2026-11-02T10:00:00+00:00"), run("2026-11-02T11:00:00+00:00")])[
        "summary"
    ]
    assert (s["verified_runs"], s["verified_rate"]) == (0, 0.0)
    assert s["evidence_verified_runs"] == 0
    assert s["human_confirmed_runs"] == 0
    assert s["self_reported_runs"] == 2
    assert s["coverage"] == {
        "duration": 0,
        "tool_calls": 0,
        "tokens": 0,
        "cost": 0,
        "denials": 0,
        "interventions": 0,
    }
    verified = payload(
        [
            run("2026-11-02T10:00:00+00:00", verified=True),
            run("2026-11-02T11:00:00+00:00", verified=False),
        ]
    )["summary"]
    assert (verified["verified_runs"], verified["verified_rate"]) == (1, 50.0)


def test_verification_counts_are_exclusive_and_agree_across_groupings():
    timestamp = "2026-11-02T10:00:00+00:00"
    receipt = {
        "kind": "ci",
        "target": "test task",
        "reference": "build 4",
        "outcome": "pass",
        "verified_at": timestamp,
    }
    verification = {
        "ci": receipt,
        "readback": {**receipt, "kind": "readback", "reference": "readback 4"},
    }
    runs = [
        run(timestamp, verification=verification),
        run(timestamp, verified=True, verification=verification),
        run(timestamp, verified=True),
        run(timestamp, outcome="fail", verification=verification),
        run(timestamp, verified=False),
    ]
    p = payload(runs)
    for figures in (p["summary"], p["weekly"][0], p["versions"][0]):
        assert figures["evidence_verified_runs"] == 1
        assert figures["human_confirmed_runs"] == 2
        assert figures["self_reported_runs"] == 2
        assert figures["verified_runs"] == 3
        assert figures["verified_rate"] == 60.0


def test_historical_verification_review_counts_dispositions_separately():
    timestamp = "2026-11-02T10:00:00+00:00"
    receipt = {
        "kind": "review_failed",
        "target": "historical work",
        "reference": "original archive review",
        "outcome": "partial",
        "verified_at": timestamp,
    }
    failed = {"review_failed": receipt}
    later = {"later_completion": {**receipt, "kind": "later_completion"}}
    accepted = {"owner_accepted": {**receipt, "kind": "owner_accepted"}}
    summary = payload(
        [
            run(timestamp, outcome="partial", verification={**failed, **later}),
            run(timestamp, outcome="partial", verification=failed),
            run(timestamp, outcome="partial", verification={**failed, **accepted}),
            run(timestamp, outcome="partial"),
        ]
    )["summary"]
    assert summary["completed_later_runs"] == 1
    assert summary["owner_accepted_runs"] == 1
    assert summary["verification_failed_runs"] == 1
    assert summary["self_reported_runs"] == 1
    assert summary["verified_runs"] == 2
    assert summary["partials"] == 4
    assert summary["open_partials"] == 2
    assert summary["closed_partials"] == 2
    assert summary["fails"] == 0


def test_denials_per_100_calls_sums_only_the_runs_that_have_both():
    runs = [
        run("2026-11-02T10:00:00+00:00", denials=5, tool_calls=100),
        run("2026-11-02T11:00:00+00:00", denials=1, tool_calls=300),
        run("2026-11-02T12:00:00+00:00", tool_calls=1000),  # no denials: left out
        run("2026-11-02T13:00:00+00:00", denials=9),  # no calls: left out
    ]
    s = payload(runs)["summary"]
    # 6 denials in 400 calls. A mean of per-run ratios would say 3.17, and adding
    # the run with 1000 calls would say 0.4.
    assert s["denials_per_100_calls"] == 1.5
    assert s["denial_sample"] == {"denials": 6, "calls": 400}
    assert s["coverage"]["denials"] == 2
    assert s["coverage"]["tool_calls"] == 3
    assert s["median_tool_calls"] == 300.0


def test_historical_hook_zeros_do_not_hide_a_reporter_without_denial_telemetry():
    old = run(
        "2026-11-02T10:00:00+00:00",
        client="antigravity",
        denials=0,
        tool_calls=100,
        notes="self-reported, verified by effect",
        run_key="a" * 24,
    )
    assert payload([old])["summary"]["denials_per_100_calls"] is None
    manual = dict(old, run_key="b" * 32)
    assert payload([manual])["summary"]["denials_per_100_calls"] == 0.0


def test_zero_denials_is_zero_and_zero_calls_has_no_rate():
    some = payload([run("2026-11-02T10:00:00+00:00", denials=0, tool_calls=40)])[
        "summary"
    ]
    assert some["denials_per_100_calls"] == 0.0
    none = payload([run("2026-11-02T10:00:00+00:00", denials=0, tool_calls=0)])[
        "summary"
    ]
    assert none["denials_per_100_calls"] is None
    assert none["coverage"]["denials"] == 0


def test_versions_run_oldest_first_whatever_order_they_were_stored_in():
    runs = [
        run("2026-11-20T10:00:00+00:00", "v3", "fail"),
        run("2026-11-02T10:00:00+00:00", "v1", "pass"),
        run("2026-11-02T11:00:00+00:00", "v1", "fail"),
        run("2026-11-10T10:00:00+00:00", "v2", "pass"),
        run("2026-11-25T10:00:00+00:00", "v1", "pass"),
    ]
    p = payload(runs)
    assert [v["version"] for v in p["versions"]] == ["v1", "v2", "v3"]
    v1 = p["versions"][0]
    assert v1["first_seen"] == "2026-11-02T10:00:00+00:00"
    assert v1["last_seen"] == "2026-11-25T10:00:00+00:00"
    assert v1["runs"] == 3
    assert p["first_seen"] == "2026-11-02T10:00:00+00:00"
    assert p["last_seen"] == "2026-11-25T10:00:00+00:00"
    # The newest version is v3 (1 run, 0 passes), the oldest v1 (3 runs, 2 passes).
    assert p["comparison"] == {
        "oldest_version": "v1",
        "newest_version": "v3",
        "change_pp": -66.7,
        "oldest_runs": 3,
        "newest_runs": 1,
    }


def test_the_comparison_object_is_there_with_null_ends_for_none_or_one_version():
    nothing = {
        "oldest_version": None,
        "newest_version": None,
        "change_pp": None,
        "oldest_runs": 0,
        "newest_runs": 0,
    }
    empty = payload([])
    assert empty["comparison"] == nothing
    assert empty["first_seen"] is None
    assert empty["last_seen"] is None
    assert empty["weekly"] == []
    assert empty["summary"]["runs"] == 0
    assert empty["summary"]["pass_rate"] is None
    assert empty["summary"]["verified_rate"] is None
    single = payload([run("2026-11-02T10:00:00+00:00")])
    assert single["comparison"] == nothing
    assert [r["rolling4_pass_rate"] for r in single["weekly"]] == [100.0]
    assert len(single["versions"]) == 1


def test_the_ranges_keep_the_runs_inside_them_and_the_boundary_run():
    runs = [
        run("2026-08-01T10:00:00+00:00", "old"),  # 120 days back
        run("2026-09-30T12:00:00+00:00", "mid"),  # exactly 60 days back
        run("2026-10-30T12:00:00+00:00", "edge"),  # exactly 30 days back: kept
        run("2026-10-30T11:59:59+00:00", "just-out"),
        run("2026-11-28T10:00:00+00:00", "new"),
    ]
    names = lambda key: [  # noqa: E731
        v["version"] for v in payload(runs, range_key=key)["versions"]
    ]
    assert names("all") == ["old", "mid", "just-out", "edge", "new"]
    assert names("90d") == ["mid", "just-out", "edge", "new"]
    assert names("30d") == ["edge", "new"]
    # Everything is over the runs in range, so the weeks start at the first of them.
    assert payload(runs, range_key="30d")["weekly"][0]["week"] == "2026-10-26"
    assert payload(runs, range_key="30d")["summary"]["runs"] == 2


def test_an_unreadable_recording_time_leaves_the_run_off_the_timeline():
    p = payload([run("not a time"), run("2026-11-02T10:00:00+00:00")])
    assert p["summary"]["runs"] == 1


def test_denial_classes_and_models_are_summed_and_sorted():
    runs = [
        run(
            "2026-11-02T10:00:00+00:00",
            model="m1",
            denial_classes={"hook": 2, "rule": 1},
        ),
        run(
            "2026-11-02T11:00:00+00:00",
            model="m1",
            outcome="partial",
            denial_classes={"rule": 4},
        ),
        run(
            "2026-11-02T12:00:00+00:00",
            model="m2",
            outcome="fail",
            denial_classes={"zero": 0},
        ),
        run("2026-11-02T13:00:00+00:00"),  # no model: not given one
    ]
    p = payload(runs)
    assert p["denial_classes"] == [
        {"name": "rule", "count": 5},
        {"name": "hook", "count": 2},
    ]
    assert p["models"] == [
        {"name": "m1", "runs": 2, "passes": 1, "partials": 1, "fails": 0},
        {"name": "m2", "runs": 1, "passes": 0, "partials": 0, "fails": 1},
    ]


def test_harness_issues_count_open_and_resolved_whatever_the_range():
    issues = {
        "a": {"resolved_in": None},
        "b": {"resolved_in": "v2"},
        "c": {"resolved_in": None},
    }
    assert payload([], issues=issues, range_key="30d")["harness_issues"] == {
        "open": 2,
        "resolved": 1,
    }


def test_unreported_harness_issues_are_distinct_from_a_clean_report():
    assert dashboard.issue_counts(None) == {"open": None, "resolved": None}
    assert dashboard.issue_counts({}) == {"open": 0, "resolved": 0}


def test_building_the_payload_changes_nothing_it_was_given():
    runs = [
        run("2026-11-02T10:00:00+00:00", model="m", denial_classes={"a": 1}, notes="n"),
        run("2026-11-09T10:00:00+00:00", "v2", "fail", tool_calls=3, denials=1),
    ]
    issues = {"a": {"resolved_in": None, "text": "t"}}
    before = copy.deepcopy((runs, issues))
    payload(runs, issues=issues)
    assert (runs, issues) == before
    # No run text beyond the labels the contract names reaches the payload.
    assert "notes" not in repr(payload(runs, issues=issues))

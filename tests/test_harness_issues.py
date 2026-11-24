"""The harness issues, without Home Assistant: ids, open and resolved, the bounds.

Loads harness_issues.py by path, like the metrics tests. Each rule of the module
has a test that fails when the rule is removed.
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
        f"agentsafe_tracker_pkg.{name}", os.path.join(PKG, f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# harness_issues imports `.const` relatively, so give it a package to be relative to.
_pkg = types.ModuleType("agentsafe_tracker_pkg")
_pkg.__path__ = [PKG]
sys.modules["agentsafe_tracker_pkg"] = _pkg
const = _load("const")
hi = _load("harness_issues")

T1 = "2026-11-24T10:00:00+00:00"
T2 = "2026-11-24T11:00:00+00:00"
T3 = "2026-11-24T12:00:00+00:00"


def side(file="AGENTS.md", line=1, text="Never push without a yes."):
    return {"file": file, "line": line, "text": text}


_SECOND = object()


def finding(kind="double-entry", a=None, b=_SECOND, **extra):
    return {
        "kind": kind,
        "how": "text",
        "a": a or side(),
        "b": side("records/rules-git.md", 40) if b is _SECOND else b,
        "resolution": "Keep the rules-git.md line.",
        **extra,
    }


def report(version, findings, ids=None, total=None, **extra):
    """A report whose ids are those of its findings, unless `ids` says otherwise."""
    found = sorted({hi.finding_id(f) for f in findings} | set(ids or []))
    return {
        "harness_version": version,
        "findings": findings,
        "finding_ids": found,
        "findings_total": len(found) if total is None else total,
        **extra,
    }


def test_the_id_ignores_line_numbers_and_the_order_of_the_sides():
    a, b = side("a.md", 3, "One rule."), side("b.md", 9, "One rule.")
    base = hi.finding_id(finding(a=a, b=b))
    assert hi.finding_id(finding(a={**a, "line": 300}, b=b)) == base
    assert hi.finding_id(finding(a=b, b=a)) == base


def test_the_id_ignores_case_and_spacing_and_path_separators():
    a, b = side("dir/a.md", 1, "One  rule."), side("b.md", 1, "x")
    base = hi.finding_id(finding(a=a, b=b))
    cased = {"file": "dir\\a.md", "line": 1, "text": " one\trule. "}
    assert hi.finding_id(finding(a=cased, b=b)) == base


def test_the_id_changes_with_kind_file_and_wording():
    a, b = side("a.md", 1, "One rule."), side("b.md", 1, "One rule.")
    base = hi.finding_id(finding(a=a, b=b))
    assert hi.finding_id(finding(kind="drift", a=a, b=b)) != base
    assert hi.finding_id(finding(a={**a, "file": "c.md"}, b=b)) != base
    assert hi.finding_id(finding(a={**a, "text": "Another rule."}, b=b)) != base
    assert hi.finding_id(finding(a=a, b=None)) != base


def test_a_size_finding_has_no_second_side():
    assert hi.finding_id(
        {"kind": "size", "a": side("AGENTS.md", 0, "12 KB"), "b": None}
    )


def test_a_first_report_opens_an_issue_per_finding():
    issues: dict = {}
    changes = hi.apply_report(issues, report("v1", [finding()]), T1)
    assert changes == {"opened": 1, "reopened": 0, "resolved": 0, "unlisted": 0}
    (issue,) = issues.values()
    assert issue["first_seen_version"] == issue["last_seen_version"] == "v1"
    assert issue["resolved_in"] is None
    assert issue["first_seen_at"] == T1


def test_a_finding_the_next_version_still_has_stays_one_open_issue():
    issues: dict = {}
    hi.apply_report(issues, report("v1", [finding()]), T1)
    # The line moved; the finding is the same.
    moved = finding(a=side(line=77))
    changes = hi.apply_report(issues, report("v2", [moved]), T2)
    assert changes == {"opened": 0, "reopened": 0, "resolved": 0, "unlisted": 0}
    (issue,) = issues.values()
    assert (issue["first_seen_version"], issue["last_seen_version"]) == ("v1", "v2")
    assert issue["a"]["line"] == 77
    assert issue["resolved_in"] is None


def test_a_finding_gone_in_the_next_version_is_resolved_by_it():
    issues: dict = {}
    hi.apply_report(issues, report("v1", [finding()]), T1)
    changes = hi.apply_report(issues, report("v2", []), T2)
    assert changes == {"opened": 0, "reopened": 0, "resolved": 1, "unlisted": 0}
    (issue,) = issues.values()
    assert issue["resolved_in"] == "v2"
    assert issue["resolved_at"] == T2
    assert issue["last_seen_version"] == "v1"


def test_a_resolved_issue_is_not_resolved_again_by_a_later_report():
    issues: dict = {}
    hi.apply_report(issues, report("v1", [finding()]), T1)
    hi.apply_report(issues, report("v2", []), T2)
    changes = hi.apply_report(issues, report("v3", []), T3)
    assert changes["resolved"] == 0
    assert next(iter(issues.values()))["resolved_in"] == "v2"


def test_a_finding_that_comes_back_reopens_its_issue():
    issues: dict = {}
    hi.apply_report(issues, report("v1", [finding()]), T1)
    hi.apply_report(issues, report("v2", []), T2)
    changes = hi.apply_report(issues, report("v3", [finding()]), T3)
    assert changes == {"opened": 0, "reopened": 1, "resolved": 0, "unlisted": 0}
    assert len(issues) == 1
    (issue,) = issues.values()
    assert issue["resolved_in"] is None
    assert issue["resolved_at"] is None
    assert issue["reopened"] == 1
    assert issue["first_seen_version"] == "v1"
    assert issue["last_seen_version"] == "v3"


def test_a_second_report_of_one_version_resolves_nothing():
    # Two reports of v1, the second without the finding (the encoder was down):
    # no later version has shown the harness without it.
    issues: dict = {}
    hi.apply_report(issues, report("v1", [finding()]), T1)
    changes = hi.apply_report(issues, report("v1", []), T2)
    assert changes["resolved"] == 0
    assert next(iter(issues.values()))["resolved_in"] is None


def test_a_report_with_fewer_ids_than_findings_resolves_nothing():
    issues: dict = {}
    hi.apply_report(issues, report("v1", [finding()]), T1)
    cut = report("v2", [], total=900)
    changes = hi.apply_report(issues, cut, T2)
    assert changes["resolved"] == 0
    assert next(iter(issues.values()))["resolved_in"] is None


def test_an_id_without_detail_keeps_a_known_issue_open_and_counts_an_unknown_one():
    issues: dict = {}
    kept = finding()
    hi.apply_report(issues, report("v1", [kept]), T1)
    other = hi.finding_id(finding(kind="drift"))
    changes = hi.apply_report(
        issues, report("v2", [], ids=[hi.finding_id(kept), other]), T2
    )
    # The known issue is still found; the other has no text to show, so no issue.
    assert changes == {"opened": 0, "reopened": 0, "resolved": 0, "unlisted": 1}
    assert len(issues) == 1
    assert next(iter(issues.values()))["last_seen_version"] == "v2"


def test_findings_beyond_the_detail_cap_keep_the_issues_a_report_names_by_id():
    issues: dict = {}
    first, second = finding(), finding(kind="drift")
    hi.apply_report(issues, report("v1", [first, second]), T1)
    # v2 sends the detail of one finding and only the id of the other.
    hi.apply_report(issues, report("v2", [first], ids=[hi.finding_id(second)]), T2)
    assert all(i["resolved_in"] is None for i in issues.values())
    assert {i["last_seen_version"] for i in issues.values()} == {"v2"}


def test_trim_drops_resolved_issues_oldest_first_then_the_longest_unseen():
    issues: dict = {}
    for n, text in enumerate(("one", "two", "three", "four")):
        hi.apply_report(
            issues,
            report(f"v{n}", [finding(a=side(text=text))]),
            f"2026-11-24T1{n}:00:00+00:00",
        )
    # Each report resolved the one before it: three resolved, one open.
    assert sorted(i["resolved_in"] is None for i in issues.values()) == [
        False,
        False,
        False,
        True,
    ]
    hi.trim(issues, 2)
    assert len(issues) == 2
    assert sum(i["resolved_in"] is None for i in issues.values()) == 1
    # The oldest resolution went; the newest one stayed beside the open issue.
    assert {i["resolved_in"] for i in issues.values()} == {None, "v3"}
    hi.trim(issues, 1)
    assert [i["resolved_in"] for i in issues.values()] == [None]
    hi.trim(issues, 5)
    assert len(issues) == 1


def test_the_view_counts_what_the_current_version_resolved():
    issues: dict = {}
    a, b = finding(a=side(text="alpha")), finding(a=side(text="beta"))
    hi.apply_report(issues, report("v1", [a, b]), T1)
    hi.apply_report(issues, report("v2", [b]), T2)
    view = hi.build_view(issues, report("v2", [b], families=[], chains=[]))
    assert view.version == "v2"
    assert len(view.open) == 1
    assert [i["a"]["text"] for i in view.resolved_by_current] == ["alpha"]
    assert view.resolved_total == 1
    # v3 holds the same open issue, and nothing was resolved by v3.
    hi.apply_report(issues, report("v3", [b]), T3)
    later = hi.build_view(issues, report("v3", [b]))
    assert later.resolved_by_current == []
    assert later.resolved_total == 1


def test_the_view_before_any_report_is_empty():
    view = hi.build_view({}, None)
    assert view.version is None
    assert view.open == []
    assert view.top_family is None
    assert view.shown_families() == []


def test_the_view_ranks_open_issues_by_kind_and_cuts_the_text():
    issues: dict = {}
    long = "x" * 400
    size = finding(kind="size", a=side("budget", 0, "12 KB"), b=None)
    clash = finding(kind="contradiction", a=side(text=long))
    # The size is the older issue, so only the kind can put the contradiction first.
    hi.apply_report(issues, report("v1", [size]), T1)
    hi.apply_report(issues, report("v2", [size, clash]), T2)
    view = hi.build_view(issues, report("v2", []))
    assert [i["kind"] for i in view.open] == ["contradiction", "size"]
    shown = view.shown_open()
    assert len(shown[0]["a"]["text"]) == const.SHOWN_TEXT
    assert shown[1]["b"] is None
    assert view.open_by_kind() == {"contradiction": 1, "size": 1}


def test_the_view_shows_at_most_the_top_issues_and_families():
    issues: dict = {}
    many = [finding(a=side(text=f"rule {n}")) for n in range(const.SHOWN_ISSUES + 5)]
    hi.apply_report(issues, report("v1", many), T1)
    families = [
        {"family": f"f{n}", "calls": n, "score": 100 - n}
        for n in range(const.SHOWN_FAMILIES + 3)
    ]
    view = hi.build_view(issues, report("v1", [], families=families))
    assert len(view.open) == const.SHOWN_ISSUES + 5
    assert len(view.shown_open()) == const.SHOWN_ISSUES
    assert len(view.shown_families()) == const.SHOWN_FAMILIES
    assert view.top_family["family"] == "f0"

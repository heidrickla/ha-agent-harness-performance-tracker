"""Open harness issues per harness version, as pure functions over plain dicts.

A report lists what `agentsafe-harness check` found in the harness a version
holds. An issue is one finding, kept under a stable id: it records the version
that first showed it and the last that did, and the version after which a report
no longer held it. A finding that comes back opens the same issue again. Like
metrics.py this imports nothing from Home Assistant.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from .const import (
    FIELD_CHAINS,
    FIELD_CHECK_VERSION,
    FIELD_FAMILIES,
    FIELD_FINDING_COUNTS,
    FIELD_FINDING_IDS,
    FIELD_FINDINGS,
    FIELD_FINDINGS_TOTAL,
    FIELD_HARNESS,
    FIELD_WINDOW,
    FINDING_KINDS,
    SHOWN_FAMILIES,
    SHOWN_ISSUES,
    SHOWN_TEXT,
)


def _norm(text: object) -> str:
    return " ".join(str(text).split()).casefold()


def _side_key(side: object) -> str:
    """One side of a finding: its file and what it says, never its line number,
    which moves whenever a line above it is edited."""
    if not isinstance(side, dict):
        return ""
    file = str(side.get("file", "")).replace("\\", "/")
    return f"{file}\x00{_norm(side.get('text', ''))}"


def finding_id(finding: dict[str, Any]) -> str:
    """The id a finding keeps while its kind, files and wording stay. The sides
    are ordered, so two files that swap places in a report keep one id."""
    sides = sorted((_side_key(finding.get("a")), _side_key(finding.get("b"))))
    digest = hashlib.sha256("\x01".join([str(finding["kind"]), *sides]).encode())
    return digest.hexdigest()[:16]


def apply_report(
    issues: dict[str, dict[str, Any]], report: dict[str, Any], now: str
) -> dict[str, int]:
    """Fold one report into `issues`, in place; answer what changed.

    A finding the report holds opens an issue, or reopens a resolved one. An open
    issue whose id the report no longer holds is resolved in this report's
    version, unless the issue was last seen in that same version (a second report
    of one version is no later version) or the report lists fewer ids than it
    found (nothing can be said of what the cap left out). Answers the counts of
    issues opened, reopened and resolved, and of findings with no detail to keep.
    """
    version = str(report[FIELD_HARNESS])
    detail = {finding_id(f): f for f in report.get(FIELD_FINDINGS, [])}
    present = set(report.get(FIELD_FINDING_IDS, [])) | detail.keys()
    complete = len(present) >= int(report.get(FIELD_FINDINGS_TOTAL, len(present)))
    opened = reopened = resolved = 0
    for fid in present:
        issue = issues.get(fid)
        if issue is None and fid in detail:
            issues[fid] = _new_issue(fid, detail[fid], version, now)
            opened += 1
        elif issue is not None:
            if issue["resolved_in"] is not None:
                issue.update(resolved_in=None, resolved_at=None)
                issue["reopened"] += 1
                reopened += 1
            issue.update(last_seen_version=version, last_seen_at=now)
            if fid in detail:
                issue.update(_content(detail[fid]))
    if complete:
        for fid, issue in issues.items():
            if (
                fid not in present
                and issue["resolved_in"] is None
                and issue["last_seen_version"] != version
            ):
                issue.update(resolved_in=version, resolved_at=now)
                resolved += 1
    # Found, but past the cap on detail, so nothing was kept to show.
    unlisted = sum(1 for fid in present if fid not in issues)
    return {
        "opened": opened,
        "reopened": reopened,
        "resolved": resolved,
        "unlisted": unlisted,
    }


def _content(finding: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": finding["kind"],
        "how": finding.get("how", ""),
        "a": finding["a"],
        "b": finding.get("b"),
        "resolution": finding.get("resolution", ""),
    }


def _new_issue(
    fid: str, finding: dict[str, Any], version: str, now: str
) -> dict[str, Any]:
    return {
        "id": fid,
        **_content(finding),
        "first_seen_version": version,
        "last_seen_version": version,
        "first_seen_at": now,
        "last_seen_at": now,
        "resolved_in": None,
        "resolved_at": None,
        "reopened": 0,
    }


def trim(issues: dict[str, dict[str, Any]], limit: int) -> None:
    """Keep at most `limit` issues: resolved ones go first, oldest resolution
    first, then open ones not seen for longest."""
    excess = len(issues) - limit
    if excess <= 0:
        return
    order = sorted(
        issues.values(),
        key=lambda i: (
            i["resolved_in"] is None,
            i["resolved_at"] or i["last_seen_at"],
            i["id"],
        ),
    )
    for issue in order[:excess]:
        del issues[issue["id"]]


def report_meta(report: dict[str, Any], now: str, unlisted: int) -> dict[str, Any]:
    """What is kept of the latest report beside its issues."""
    return {
        FIELD_HARNESS: report[FIELD_HARNESS],
        FIELD_CHECK_VERSION: report.get(FIELD_CHECK_VERSION),
        "reported_at": now,
        FIELD_FINDINGS_TOTAL: report.get(FIELD_FINDINGS_TOTAL, 0),
        FIELD_FINDING_COUNTS: report.get(FIELD_FINDING_COUNTS, {}),
        "unlisted": unlisted,
        FIELD_FAMILIES: report.get(FIELD_FAMILIES, []),
        FIELD_CHAINS: report.get(FIELD_CHAINS, []),
        FIELD_WINDOW: report.get(FIELD_WINDOW),
    }


_KIND_RANK = {kind: n for n, kind in enumerate(FINDING_KINDS)}


def _sorted(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        issues,
        key=lambda i: (_KIND_RANK.get(i["kind"], 99), i["first_seen_at"], i["id"]),
    )


def _brief(issue: dict[str, Any]) -> dict[str, Any]:
    """An issue as an entity attribute: both sides cut short."""

    def side(s: dict[str, Any] | None) -> dict[str, Any] | None:
        if s is None:
            return None
        return {
            "file": s["file"],
            "line": s["line"],
            "text": str(s["text"])[:SHOWN_TEXT],
        }

    return {
        "id": issue["id"],
        "kind": issue["kind"],
        "how": issue["how"],
        "a": side(issue["a"]),
        "b": side(issue["b"]),
        "resolution": str(issue["resolution"])[: SHOWN_TEXT * 2],
        "first_seen_version": issue["first_seen_version"],
        "last_seen_version": issue["last_seen_version"],
        "resolved_in": issue["resolved_in"],
        "reopened": issue["reopened"],
    }


@dataclass(frozen=True)
class HarnessView:
    """What the entities show of the harness issues; empty before any report."""

    report: dict[str, Any] | None = None
    open: list[dict[str, Any]] = field(default_factory=list)
    resolved_by_current: list[dict[str, Any]] = field(default_factory=list)
    resolved_total: int = 0

    @property
    def version(self) -> str | None:
        return str(self.report[FIELD_HARNESS]) if self.report else None

    @property
    def top_family(self) -> dict[str, Any] | None:
        families = self.report.get(FIELD_FAMILIES) if self.report else None
        return families[0] if families else None

    def open_by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for issue in self.open:
            counts[issue["kind"]] = counts.get(issue["kind"], 0) + 1
        return counts

    def shown_open(self) -> list[dict[str, Any]]:
        return [_brief(i) for i in self.open[:SHOWN_ISSUES]]

    def shown_resolved(self) -> list[dict[str, Any]]:
        return [_brief(i) for i in self.resolved_by_current[:SHOWN_ISSUES]]

    def shown_families(self) -> list[dict[str, Any]]:
        families = self.report.get(FIELD_FAMILIES, []) if self.report else []
        return families[:SHOWN_FAMILIES]


def build_view(
    issues: dict[str, dict[str, Any]], report: dict[str, Any] | None
) -> HarnessView:
    """The view of the issues as of the latest report: the issues it still holds
    open, and those the harness version it read closed."""
    if report is None:
        return HarnessView()
    version = report[FIELD_HARNESS]
    gone = [i for i in issues.values() if i["resolved_in"] is not None]
    return HarnessView(
        report=report,
        open=_sorted([i for i in issues.values() if i["resolved_in"] is None]),
        resolved_by_current=_sorted([i for i in gone if i["resolved_in"] == version]),
        resolved_total=len(gone),
    )

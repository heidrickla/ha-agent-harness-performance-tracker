#!/usr/bin/env python3
"""Check a Forge CI result or Home Assistant readback and attach it to a run."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from fnmatch import fnmatchcase

OUTCOMES = ("pass", "fail", "partial")


def _read_json_bytes(data: bytes) -> object | None:
    try:
        return json.loads(data)
    except ValueError:
        return None


def broker_call(
    operation: str,
    arguments: dict[str, str],
    payload: dict[str, str] | None = None,
) -> dict:
    """Read evidence through the broker. Keep response bodies out of errors."""
    command = f"{operation} {json.dumps(arguments, separators=(',', ':'))}"
    try:
        result = subprocess.run(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "vault-agent" if payload else "vault-read",
                command,
            ],
            input=json.dumps(payload).encode() if payload is not None else b"",
            capture_output=True,
            check=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"{operation} could not be checked") from exc
    output = result.stdout
    if operation == "proxy.http":
        status, _, output = output.partition(b"\n")
        if not status.startswith(b"HTTP 200 "):
            raise ValueError("the tracker did not accept the verification")
    reply = _read_json_bytes(output)
    if not isinstance(reply, dict):
        raise ValueError(f"{operation} returned an unreadable receipt")
    return reply


def forge_read(path: str) -> object:
    reply = broker_call("forge.api.get", {"path": path})
    body = reply.get("body")
    if isinstance(body, str):
        body = _read_json_bytes(body.encode())
    if reply.get("status") != 200 or body is None:
        raise ValueError("the Forge API did not return the requested object")
    return body


def protected_checks(prefix: str, ref: str) -> set[str]:
    rules = forge_read(f"{prefix}/branch_protections")
    if not isinstance(rules, list):
        raise ValueError("the Forge API did not return branch protection rules")
    required: set[str] = set()
    for rule in rules:
        if not isinstance(rule, dict) or not rule.get("enable_status_check"):
            continue
        name = rule.get("rule_name") or rule.get("branch_name")
        if isinstance(name, str) and not fnmatchcase(ref, name):
            continue
        checks = rule.get("status_check_contexts")
        if not isinstance(checks, list) or any(
            not isinstance(item, str) for item in checks
        ):
            raise ValueError("the Forge API did not return the protected branch checks")
        required.update(checks)
    return required


def push_workflow_ids(prefix: str, ref: str, commit: str) -> tuple[int, ...]:
    reply = forge_read(
        f"{prefix}/actions/runs?head_sha={commit}&event=push&page=1&limit=10"
    )
    rows = reply.get("workflow_runs") if isinstance(reply, dict) else None
    if not isinstance(rows, list) or reply.get("total_count") != len(rows):
        raise ValueError("Forge did not list every push workflow; give --workflow-run")
    latest: dict[str, dict] = {}
    for row in rows:
        if (
            not isinstance(row, dict)
            or row.get("head_sha") != commit
            or row.get("head_branch") != ref
            or row.get("event") != "push"
        ):
            continue
        path = row.get("path")
        number = row.get("run_number")
        if (
            not isinstance(path, str)
            or type(number) is not int
            or type(row.get("id")) is not int
            or row["id"] < 1
        ):
            raise ValueError("Forge push workflow is missing its identity")
        if path not in latest or number > latest[path]["run_number"]:
            latest[path] = row
    return tuple(
        row["id"] for row in latest.values() if row.get("status") == "completed"
    )


def status_contexts(prefix: str, commit: str, names: set[str]) -> dict[str, str]:
    report = forge_read(f"{prefix}/commits/{commit}/status")
    rows = report.get("statuses") if isinstance(report, dict) else None
    if not isinstance(rows, list) or report.get("sha") != commit:
        raise ValueError("Forge did not return the commit's check contexts")
    targets = {}
    for name in names:
        matches = [
            row for row in rows if isinstance(row, dict) and row.get("context") == name
        ]
        if (
            len(matches) == 1
            and matches[0].get("status") == "success"
            and isinstance(matches[0].get("target_url"), str)
        ):
            targets[name] = matches[0]["target_url"]
    return targets


def workflow_contexts(
    prefix: str, run: dict, jobs: list[dict], targets: dict[str, str]
) -> dict[int, str]:
    # Old status links use a repository-local run number and a zero-based job
    # index. New job URLs carry the global IDs instead.
    base = re.escape(prefix.removeprefix("/repos") + "/actions/runs/")
    route = rf"(?:https?://[^/]+)?{base}([0-9]+)/jobs/([0-9]+)"
    coordinates = {}
    for name, target in targets.items():
        path = re.fullmatch(route, target)
        if path:
            run_number, job_number = map(int, path.groups())
            if run_number in (run["id"], run.get("run_number")):
                coordinates[name] = run_number, job_number
    if not coordinates:
        return {}

    workflow = (
        str(run.get("path", "")).split("@", 1)[0].removeprefix(".gitea/workflows/")
    )
    if not re.fullmatch(r"[A-Za-z0-9_.-]+\.ya?ml", workflow):
        return {}
    info = forge_read(f"{prefix}/actions/workflows/{workflow}")
    if not isinstance(info, dict) or info.get("id") != workflow or not info.get("name"):
        return {}

    contexts = {}
    for index, job in enumerate(jobs):
        name = f"{info['name']} / {job['name']} ({run.get('event')})"
        target = coordinates.get(name)
        if target is not None and target in (
            (run["id"], job["id"]),
            (run.get("run_number"), index),
        ):
            contexts[job["id"]] = name
    return contexts


def workflow_jobs(
    prefix: str,
    run_id: int,
    ref: str,
    commit: str,
    historical_window: tuple[datetime, datetime] | None = None,
) -> tuple[dict, list[dict]]:
    path = f"{prefix}/actions/runs/{run_id}"
    run = forge_read(path)
    if (
        not isinstance(run, dict)
        or run.get("id") != run_id
        or run.get("head_sha") != commit
        or run.get("head_branch") != ref
        or run.get("status") != "completed"
    ):
        raise ValueError(
            "the completed workflow run must belong to the delivery branch and commit"
        )
    if historical_window is not None:
        start, end = historical_window
        if (
            run.get("event") not in ("push", "workflow_dispatch")
            or not start
            <= source_time(run.get("created_at"))
            <= source_time(run.get("updated_at"))
            <= end
        ):
            raise ValueError(
                "the workflow does not prove delivery within the historical window"
            )
    reply = forge_read(f"{path}/jobs")
    rows = reply.get("jobs") if isinstance(reply, dict) else None
    if not isinstance(rows, list) or reply.get("total_count", len(rows)) != len(rows):
        raise ValueError("Forge did not return every job in the workflow")
    if not all(
        isinstance(row, dict)
        and type(row.get("id")) is int
        and row["id"] > 0
        and isinstance(row.get("name"), str)
        and row.get("run_id", run_id) == run_id
        and row.get("head_sha", commit) == commit
        and row.get("head_branch", ref) == ref
        for row in rows
    ):
        raise ValueError("Forge returned jobs outside the specified workflow")
    return run, rows


def workflow_evidence(
    prefix: str,
    run_ids: tuple[int, ...],
    ref: str,
    commit: str,
    required: dict[str, set[str]],
    historical_window: tuple[datetime, datetime] | None,
    protected: set[str] | None = None,
) -> str:
    protected = protected or set()
    names = required.keys() | protected
    qualified = {name for name in names if " / " in name and name.endswith(")")}
    targets = status_contexts(prefix, commit, qualified) if qualified else {}
    selected = run_ids or push_workflow_ids(prefix, ref, commit)
    matches: dict[str, list[tuple[int, dict]]] = {name: [] for name in names}

    def collect(sources: tuple[int, ...], scope: set[str]) -> None:
        for run_id in sources:
            run, jobs = workflow_jobs(prefix, run_id, ref, commit, historical_window)
            contexts = workflow_contexts(prefix, run, jobs, targets)
            for job in jobs:
                aliases = {
                    job["name"],
                    f"{run_id}:{job['name']}",
                    contexts.get(job["id"]),
                }
                for name in aliases & scope:
                    matches[name].append((run_id, job))

    collect(selected, names)
    missing = {name for name in protected if not matches[name]}
    if run_ids and missing:
        extra = tuple(
            r for r in push_workflow_ids(prefix, ref, commit) if r not in run_ids
        )
        collect(extra, missing)
    verified_runs: dict[int, None] = {}
    verified_jobs: dict[int, None] = {}
    verified_steps: set[tuple[int, int]] = set()
    for name, matched in sorted(matches.items()):
        if len(matched) == 1:
            run_id, job = matched[0]
            if job.get("status") == "completed" and job.get("conclusion") == "success":
                verified_runs[run_id] = None
                verified_jobs[job["id"]] = None
                for step_name in sorted(required.get(name, ())):
                    number = completed_step(job, name, step_name)
                    verified_steps.add((job["id"], number))
                continue
        raise ValueError(f"required CI check did not pass: {name}")
    runs = ", ".join(map(str, sorted(verified_runs)))
    jobs = ", ".join(map(str, verified_jobs))
    label = "workflow run" if len(verified_runs) == 1 else "workflow runs"
    details = f"{label} {runs}, job IDs {jobs}"
    if verified_steps:
        steps = ", ".join(f"{job}/{step}" for job, step in sorted(verified_steps))
        details = f"{details}, steps {steps}"
    return details


def completed_step(job: dict, job_name: str, step_name: str) -> int:
    steps = job.get("steps")
    if isinstance(steps, list):
        matches = [
            step
            for step in steps
            if isinstance(step, dict) and step.get("name") == step_name
        ]
        if len(matches) == 1:
            (step,) = matches
            number = step.get("number")
            if (
                type(number) is int
                and number >= 0
                and step.get("status") == "completed"
                and step.get("conclusion") == "success"
            ):
                return number
    raise ValueError(f"required CI step did not pass: {job_name} / {step_name}")


def ci_verification(
    repo: str,
    ref: str,
    commit: str,
    required: list[str],
    run_ids: tuple[int, ...] = (),
    historical_window: tuple[datetime, datetime] | None = None,
    required_steps: tuple[tuple[str, str], ...] = (),
) -> dict[str, str]:
    """Verify every required check on the exact commit delivered on the ref."""
    if (
        not re.fullmatch(
            r"[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*", repo
        )
        or len(repo) > 110
        or not re.fullmatch(r"[a-f0-9]{40}", commit)
        or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,100}", ref)
        or any(part in ("", ".", "..") for part in ref.split("/"))
    ):
        raise ValueError(
            "CI evidence needs an owner/repo, a branch and a full commit SHA"
        )
    checks: dict[str, set[str]] = {name: set() for name in required}
    if len(required_steps) != len(set(required_steps)) or len(required_steps) > 20:
        raise ValueError("give at most twenty distinct required CI steps")
    for job, step in required_steps:
        if not step.strip() or len(step) > 180:
            raise ValueError("required step names must contain 1 to 180 characters")
        checks.setdefault(job, set()).add(step)
    if len(required) != len(set(required)) or not 1 <= len(checks) <= 20:
        raise ValueError("give one to twenty distinct required CI checks")
    if any(not name.strip() or len(name) > 180 for name in checks):
        raise ValueError("required check names must contain 1 to 180 characters")
    if len(run_ids) > 10 or len(run_ids) != len(set(run_ids)):
        raise ValueError("give at most ten distinct workflow run IDs")

    prefix = f"/repos/{repo}"
    if historical_window is not None:
        if not run_ids:
            raise ValueError("historical CI evidence needs an explicit workflow run")
        details = workflow_evidence(
            prefix, run_ids, ref, commit, checks, historical_window
        )
        return {
            "kind": "ci",
            "target": repo,
            "reference": f"Historical Forge {ref} @ {commit}, {details}",
        }

    details = workflow_evidence(
        prefix, run_ids, ref, commit, checks, None, protected_checks(prefix, ref)
    )
    git_ref = f"refs/heads/{ref}"
    refs = forge_read(f"{prefix}/git/{git_ref}")
    if not isinstance(refs, list):
        raise ValueError("the Forge API did not return refs")
    matching = [
        row.get("object")
        for row in refs
        if isinstance(row, dict) and row.get("ref") == git_ref
    ]
    if (
        len(matching) != 1
        or not isinstance(matching[0], dict)
        or matching[0].get("sha") != commit
    ):
        raise ValueError("the delivery branch does not point to the checked commit")
    return {
        "kind": "ci",
        "target": repo,
        "reference": f"Forge {ref} @ {commit}, {details}",
    }


def source_time(value: object) -> datetime:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
        else:
            if parsed.tzinfo is not None:
                return parsed
    raise ValueError("verification needs a timestamp with a time zone")


def state_verification(spec: str, observed_after: str) -> dict[str, str]:
    """Check a live state through Home Assistant without recording its value."""
    entity, separator, expected = spec.partition("=")
    if (
        not separator
        or not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", entity)
        or len(entity) > 120
    ):
        raise ValueError("state evidence needs ENTITY=EXPECTED_STATE")
    reading = broker_call("ha.entity.get", {"entity": entity})
    if reading.get("entity_id") != entity or reading.get("state") != expected:
        raise ValueError("Home Assistant did not report the expected state")
    timestamp = reading.get("last_reported") or reading.get("last_updated")
    measured = source_time(timestamp)
    if measured < source_time(observed_after):
        raise ValueError(
            "Home Assistant last reported the state before the specified time"
        )
    return {
        "kind": "readback",
        "target": entity,
        "reference": (
            f"Home Assistant state readback, last reported {measured.isoformat()}"
        ),
    }


def main(argv: list[str]) -> int:
    """Check evidence and attach it to a run through the administrator action."""
    parser = argparse.ArgumentParser(prog="verify_run.py")
    parser.add_argument("--config-entry", required=True, help="tracker entry ID")
    parser.add_argument(
        "--run-key", required=True, help="key shown on the Last run sensor"
    )
    parser.add_argument("--outcome", choices=OUTCOMES, default="pass")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--forge-repo", metavar="OWNER/REPO")
    source.add_argument("--expect-state", metavar="ENTITY=EXPECTED_STATE")
    parser.add_argument(
        "--ref", default="main", help="delivered branch for Forge evidence"
    )
    parser.add_argument("--commit", help="exact delivered commit for Forge evidence")
    parser.add_argument(
        "--workflow-run",
        type=int,
        action="append",
        default=[],
        help="specific Forge Actions run ID; repeat for split workflows",
    )
    parser.add_argument(
        "--historical-window",
        nargs=2,
        metavar=("START", "END"),
        help="original delivery window with time zones for an older workflow receipt",
    )
    parser.add_argument(
        "--require-check", action="append", default=[], help="required CI context"
    )
    parser.add_argument(
        "--require-step",
        nargs=2,
        action="append",
        default=[],
        metavar=("JOB", "STEP"),
        help="required completed step within a required Forge job",
    )
    parser.add_argument("--observed-after", help="earliest accepted HA observation")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="check the source without writing the tracker",
    )
    args = parser.parse_args(argv)
    if args.forge_repo and (
        not args.commit or not (args.require_check or args.require_step)
    ):
        parser.error("Forge evidence needs --commit and a required job or step")
    if args.expect_state and (
        args.commit or args.require_check or args.require_step or args.workflow_run
    ):
        parser.error("CI options go with --forge-repo")
    if any(run_id < 1 for run_id in args.workflow_run):
        parser.error("--workflow-run needs a positive ID")
    if args.historical_window and (not args.forge_repo or not args.workflow_run):
        parser.error("--historical-window needs a Forge repo and --workflow-run")
    if bool(args.expect_state) != bool(args.observed_after):
        parser.error("--expect-state and --observed-after must be given together")
    try:
        window = (
            (
                source_time(args.historical_window[0]),
                source_time(args.historical_window[1]),
            )
            if args.historical_window
            else None
        )
        if window and window[0] > window[1]:
            raise ValueError("the historical window starts after it ends")
        evidence = (
            ci_verification(
                args.forge_repo,
                args.ref,
                args.commit,
                args.require_check,
                tuple(args.workflow_run),
                window,
                required_steps=tuple((job, step) for job, step in args.require_step),
            )
            if args.forge_repo
            else state_verification(args.expect_state, args.observed_after)
        )
        receipt = {**evidence, "outcome": args.outcome}
        if not args.dry_run:
            payload = {
                "config_entry_id": args.config_entry,
                "run_key": args.run_key,
                **receipt,
            }
            reply = broker_call(
                "proxy.http",
                {
                    "service": "ha",
                    "method": "POST",
                    "path": (
                        "/api/services/agent_harness_performance_tracker/"
                        "verify_run?return_response"
                    ),
                },
                payload,
            )
            service = reply.get("service_response")
            proof = service.get("verification") if isinstance(service, dict) else None
            if (
                not isinstance(proof, dict)
                or service.get("run_key") != args.run_key
                or any(proof.get(key) != value for key, value in receipt.items())
            ):
                raise ValueError(
                    "the tracker did not return the expected verification receipt"
                )
            source_time(proof.get("verified_at"))
            receipt = {
                "config_entry_id": args.config_entry,
                "run_key": args.run_key,
                "verification": proof,
            }
        print(json.dumps(receipt))
        return 0
    except ValueError as exc:
        print(f"Verification unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

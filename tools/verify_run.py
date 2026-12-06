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


def successful_checks(
    rows: object, required: set[str], name_field: str, result_field: str
) -> str:
    if not isinstance(rows, list):
        raise ValueError("the Forge API did not return individual checks")
    identifiers: dict[int, None] = {}
    for name in sorted(required):
        matches = [
            row for row in rows if isinstance(row, dict) and row.get(name_field) == name
        ]
        if len(matches) != 1 or matches[0].get(result_field) != "success":
            raise ValueError(f"required CI check did not pass: {name}")
        check_id = matches[0].get("id")
        if type(check_id) is not int or check_id < 1:
            raise ValueError(f"required CI check has no receipt ID: {name}")
        identifiers[check_id] = None
    return ", ".join(map(str, identifiers))


def commit_checks(prefix: str, commit: str, required: set[str]) -> str:
    report = forge_read(f"{prefix}/commits/{commit}/status")
    if not isinstance(report, dict) or report.get("sha") != commit:
        raise ValueError(
            "the reported CI result does not identify the requested commit"
        )
    return successful_checks(report.get("statuses"), required, "context", "status")


def workflow_jobs(
    prefix: str,
    run_id: int,
    ref: str,
    commit: str,
    historical_window: tuple[datetime, datetime] | None = None,
) -> list[dict]:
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
    if not isinstance(rows, list):
        raise ValueError("the Forge API did not return workflow jobs")
    return [
        row
        for row in rows
        if isinstance(row, dict) and row.get("status") == "completed"
    ]


def workflow_evidence(
    prefix: str,
    run_ids: tuple[int, ...],
    ref: str,
    commit: str,
    required: set[str],
    historical_window: tuple[datetime, datetime] | None,
) -> str:
    rows = []
    for run_id in run_ids:
        jobs = workflow_jobs(prefix, run_id, ref, commit, historical_window)
        rows.extend(jobs)
        rows.extend(
            {**job, "name": f"{run_id}:{job['name']}"}
            for job in jobs
            if isinstance(job.get("name"), str)
        )
    jobs = successful_checks(rows, required, "name", "conclusion")
    runs = ", ".join(map(str, run_ids))
    label = "workflow run" if len(run_ids) == 1 else "workflow runs"
    return f"{label} {runs}, job IDs {jobs}"


def ci_verification(
    repo: str,
    ref: str,
    commit: str,
    required: list[str],
    run_ids: tuple[int, ...] = (),
    historical_window: tuple[datetime, datetime] | None = None,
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
    if len(required) != len(set(required)) or not 1 <= len(required) <= 20:
        raise ValueError("give one to twenty distinct required CI checks")
    if any(not name.strip() or len(name) > 180 for name in required):
        raise ValueError("required check names must contain 1 to 180 characters")
    if len(run_ids) > 10 or len(run_ids) != len(set(run_ids)):
        raise ValueError("give at most ten distinct workflow run IDs")

    prefix = f"/repos/{repo}"
    if historical_window is not None:
        if not run_ids:
            raise ValueError("historical CI evidence needs an explicit workflow run")
        details = workflow_evidence(
            prefix, run_ids, ref, commit, set(required), historical_window
        )
        return {
            "kind": "ci",
            "target": repo,
            "reference": f"Historical Forge {ref} @ {commit}, {details}",
        }

    protected = protected_checks(prefix, ref)
    if not run_ids:
        checks = commit_checks(prefix, commit, set(required) | protected)
        details = f"status IDs {checks}"
    else:
        details = workflow_evidence(prefix, run_ids, ref, commit, set(required), None)
        if protected:
            checks = commit_checks(prefix, commit, protected)
            details += f", protected status IDs {checks}"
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
    parser.add_argument("--observed-after", help="earliest accepted HA observation")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="check the source without writing the tracker",
    )
    args = parser.parse_args(argv)
    if args.forge_repo and (not args.commit or not args.require_check):
        parser.error("Forge evidence needs --commit and at least one --require-check")
    if args.expect_state and (args.commit or args.require_check or args.workflow_run):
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

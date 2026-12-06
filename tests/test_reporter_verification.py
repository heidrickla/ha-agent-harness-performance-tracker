"""The reporter attaches receipts from checked sources to one existing run."""

from __future__ import annotations

import pytest

from tools import verify_run as verifier

COMMIT = "a" * 40
CI_ARGS = [
    "--config-entry",
    "entry",
    "--run-key",
    "run-1",
    "--forge-repo",
    "owner/project",
    "--commit",
    COMMIT,
    "--require-check",
    "Tests",
]


def test_ci_verification_uses_exact_required_check_and_admin_action(monkeypatch):
    calls = []

    def broker(operation, arguments, payload=None):
        calls.append((operation, arguments, payload))
        if operation == "proxy.http":
            proof = {**payload, "verified_at": "2026-12-05T00:00:00+00:00"}
            return {
                "service_response": {
                    "run_key": payload["run_key"],
                    "verification": proof,
                }
            }
        if arguments["path"].endswith("/branch_protections"):
            return {"status": 200, "body": []}
        if arguments["path"].endswith("/status"):
            return {
                "status": 200,
                "body": {
                    "sha": COMMIT,
                    "statuses": [
                        {"context": "Tests", "status": "success", "id": 19},
                        {"context": "Optional", "status": "pending", "id": 20},
                    ],
                },
            }
        return {
            "status": 200,
            "body": [{"ref": "refs/heads/main", "object": {"sha": COMMIT}}],
        }

    monkeypatch.setattr(verifier, "broker_call", broker)
    assert verifier.main(CI_ARGS) == 0
    assert [x[0] for x in calls] == ["forge.api.get"] * 3 + ["proxy.http"]
    assert calls[-1][2] == {
        "config_entry_id": "entry",
        "run_key": "run-1",
        "outcome": "pass",
        "kind": "ci",
        "target": "owner/project",
        "reference": f"Forge main @ {COMMIT}, status IDs 19",
    }


def test_ci_summary_success_cannot_override_skipped_required_job(monkeypatch, capsys):
    def broker(operation, arguments, payload=None):
        if arguments["path"].endswith("/branch_protections"):
            return {"status": 200, "body": []}
        assert operation == "forge.api.get" and arguments["path"].endswith("/status")
        assert payload is None
        return {
            "status": 200,
            "body": {
                "sha": COMMIT,
                "state": "success",
                "statuses": [{"context": "Tests", "status": "skipped", "id": 19}],
            },
        }

    monkeypatch.setattr(verifier, "broker_call", broker)
    assert verifier.main(CI_ARGS) == 1
    assert "required CI check did not pass" in capsys.readouterr().err


def test_ci_ref_must_hold_the_checked_commit(monkeypatch, capsys):
    def forge(path):
        if path.endswith("/branch_protections"):
            return []
        if path.endswith("/status"):
            return {
                "sha": COMMIT,
                "statuses": [{"context": "Tests", "status": "success", "id": 19}],
            }
        return [{"ref": "refs/heads/main", "object": {"sha": "b" * 40}}]

    monkeypatch.setattr(verifier, "forge_read", forge)
    assert verifier.main([*CI_ARGS, "--dry-run"]) == 1
    assert "delivery branch does not point" in capsys.readouterr().err


def test_explicit_check_cannot_omit_protected_check(monkeypatch, capsys):
    def forge(path):
        if path.endswith("/branch_protections"):
            return [
                {
                    "rule_name": "main",
                    "enable_status_check": True,
                    "status_check_contexts": ["Integration"],
                }
            ]
        assert path.endswith("/status")
        return {
            "sha": COMMIT,
            "statuses": [{"context": "Tests", "status": "success", "id": 19}],
        }

    monkeypatch.setattr(verifier, "forge_read", forge)
    assert verifier.main([*CI_ARGS, "--dry-run"]) == 1
    assert "required CI check did not pass: Integration" in capsys.readouterr().err


def test_explicit_workflow_run_checks_actual_jobs(monkeypatch, capsys):
    def forge(path):
        if path.endswith("/branch_protections"):
            return []
        if path.endswith("/actions/runs/32"):
            return {
                "id": 32,
                "head_sha": COMMIT,
                "head_branch": "main",
                "status": "completed",
                "conclusion": "failure",
            }
        if path.endswith("/actions/runs/32/jobs"):
            return {
                "jobs": [
                    {
                        "id": 19,
                        "name": "Tests",
                        "status": "completed",
                        "conclusion": "success",
                    },
                    {
                        "id": 20,
                        "name": "Optional",
                        "status": "completed",
                        "conclusion": "failure",
                    },
                ]
            }
        assert path.endswith("/git/refs/heads/main")
        return [{"ref": "refs/heads/main", "object": {"sha": COMMIT}}]

    monkeypatch.setattr(verifier, "forge_read", forge)
    assert verifier.main([*CI_ARGS, "--workflow-run", "32", "--dry-run"]) == 0
    assert "workflow run 32, job IDs 19" in capsys.readouterr().out
    assert (
        verifier.main([*CI_ARGS, "--workflow-run", "32", "--ref", "wrong", "--dry-run"])
        == 1
    )
    assert "delivery branch and commit" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("second_event", "second_end", "second_job", "error"),
    [
        ("workflow_dispatch", "20:30:00", "Build", None),
        ("pull_request", "20:30:00", "Build", "historical window"),
        ("push", "21:30:00", "Build", "historical window"),
        ("push", "20:30:00", "Tests", "required CI check did not pass: Build"),
    ],
)
def test_historical_jobs_use_delivery_events_in_the_original_window(
    monkeypatch, capsys, second_event, second_end, second_job, error
):
    def forge(path):
        if path.endswith("/32/jobs"):
            return {
                "jobs": [
                    {
                        "id": 19,
                        "name": "Tests",
                        "status": "completed",
                        "conclusion": "success",
                    },
                ]
            }
        if path.endswith("/33/jobs"):
            return {
                "jobs": [
                    {
                        "id": 25,
                        "name": second_job,
                        "status": "completed",
                        "conclusion": "success",
                    },
                ]
            }
        assert "/actions/runs/" in path
        run_id = int(path.rsplit("/", 1)[1])
        return {
            "id": run_id,
            "head_sha": COMMIT,
            "head_branch": "main",
            "status": "completed",
            "event": "push" if run_id == 32 else second_event,
            "created_at": "2026-12-05T20:00:00+00:00",
            "updated_at": f"2026-12-05T{second_end}+00:00",
        }

    monkeypatch.setattr(verifier, "forge_read", forge)
    code = verifier.main(
        [
            *CI_ARGS,
            "--require-check",
            "Build",
            "--workflow-run",
            "32",
            "--workflow-run",
            "33",
            "--historical-window",
            "2026-12-05T19:00:00Z",
            "2026-12-05T21:00:00Z",
            "--dry-run",
        ]
    )
    output = capsys.readouterr()
    if error:
        assert code == 1
        assert error in output.err
    else:
        assert code == 0
        assert "Historical Forge main" in output.out
        assert "workflow runs 32, 33, job IDs 25, 19" in output.out


def test_workflow_id_disambiguates_jobs_sharing_a_name(monkeypatch):
    def forge(path):
        if path.endswith("/branch_protections"):
            return []
        if "/git/refs/" in path:
            return [{"ref": "refs/heads/main", "object": {"sha": COMMIT}}]
        if path.endswith("/jobs"):
            number = int(path.split("/")[-2])
            return {
                "jobs": [
                    {
                        "id": number + 100,
                        "name": "Tests",
                        "status": "completed",
                        "conclusion": "success",
                    }
                ]
            }
        return {
            "id": int(path.rsplit("/", 1)[1]),
            "head_sha": COMMIT,
            "head_branch": "main",
            "status": "completed",
        }

    monkeypatch.setattr(verifier, "forge_read", forge)
    with pytest.raises(ValueError, match="required CI check did not pass"):
        verifier.ci_verification("owner/project", "main", COMMIT, ["Tests"], (32, 33))
    receipt = verifier.ci_verification(
        "owner/project", "main", COMMIT, ["32:Tests", "33:Tests"], (32, 33)
    )
    assert "job IDs 132, 133" in receipt["reference"]


def test_readback_compares_live_value_but_does_not_store_it(monkeypatch, capsys):
    argv = [
        "--config-entry",
        "entry",
        "--run-key",
        "run-1",
        "--expect-state",
        "sensor.current_build=3.4.5",
        "--observed-after",
        "2026-12-05T19:00:00+00:00",
        "--dry-run",
    ]

    def broker(operation, arguments, payload=None):
        assert operation == "ha.entity.get"
        assert arguments == {"entity": "sensor.current_build"}
        assert payload is None
        return {
            "entity_id": "sensor.current_build",
            "state": "3.4.5",
            "last_reported": "2026-12-05T20:00:00+00:00",
        }

    monkeypatch.setattr(verifier, "broker_call", broker)
    assert verifier.main(argv) == 0
    assert "sensor.current_build" in (out := capsys.readouterr().out)
    assert "3.4.5" not in out
    assert verifier.main([*argv[:-2], "2026-12-05T21:00:00+00:00", "--dry-run"]) == 1
    assert "before the specified time" in capsys.readouterr().err
    argv[argv.index("--expect-state") + 1] = "sensor.current_build=3.4.6"
    assert verifier.main(argv) == 1
    assert "expected state" in capsys.readouterr().err

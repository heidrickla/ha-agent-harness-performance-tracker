"""Build a controlled dashboard reply through the integration's real arithmetic."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import types
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "custom_components" / "agent_harness_performance_tracker"


def load(name: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"agent_harness_performance_tracker.{name}", PACKAGE / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--range", choices=["all", "30d", "90d"], default="all")
    args = parser.parse_args()
    package = types.ModuleType("agent_harness_performance_tracker")
    package.__path__ = [str(PACKAGE)]
    sys.modules[package.__name__] = package
    load("const")
    scorer = load("metrics")
    dashboard = load("dashboard")
    now = datetime(2026, 11, 29, 12, tzinfo=UTC)
    agents = []
    for name, program, offset in [
        ("Claude Code on development workstation", "claude_code", 0),
        ("Codex on development workstation", "codex", 1),
        ("Antigravity", "antigravity", 2),
    ]:
        runs = []
        for week in range(9 if offset == 2 else 0, 11):
            for index in range(3 if offset == 2 else 3 + week % 5 + offset):
                outcome = ["pass", "pass", "partial", "fail"][
                    (index + week + offset) % 4
                ]
                runs.append(
                    {
                        "recorded_at": (
                            now - timedelta(weeks=10 - week, hours=index)
                        ).isoformat(),
                        "harness_version": "version <b>literal</b>"
                        if week == 0
                        else f"v{week // 2}",
                        "outcome": outcome,
                        "task_id": f"repeat-{index}",
                        "verified": index % 3 == 0,
                        **(
                            {
                                "verification": {
                                    "readback": {
                                        "kind": "readback",
                                        "target": "Fixture target",
                                        "reference": "Fixture receipt",
                                        "outcome": outcome,
                                        "verified_at": now.isoformat(),
                                    }
                                }
                            }
                            if index % 3 == 1
                            else {}
                        ),
                        "model": "Fixture model",
                        "tool_calls": 10 + index,
                        **(
                            {
                                "denials": index % 3,
                                "denial_classes": {"settings": index % 3},
                            }
                            if offset != 2
                            else {}
                        ),
                        "duration_s": 600 + week * 40,
                        "input_tokens": 1000 + week * 100,
                        "output_tokens": 300,
                        "cost_usd": 0.02 if offset == 0 else None,
                    }
                )
        agents.append(
            dashboard.agent_payload(
                entry_id=program,
                name=name,
                program=program,
                runs=runs,
                issues={} if offset == 0 else None,
                tz=ZoneInfo("America/Chicago"),
                now=now,
                range_key=args.range,
                snapshot=scorer.snapshot(runs, None, 10, 5.0),
            )
        )
    print(
        json.dumps(
            {
                "generated_at": now.isoformat(),
                "timezone": "America/Chicago",
                "range": args.range,
                "agents": agents,
            }
        )
    )


if __name__ == "__main__":
    main()

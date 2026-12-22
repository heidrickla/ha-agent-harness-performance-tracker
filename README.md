# Agent Harness Performance Tracker

Record each run an AI coding agent reports, group the runs by the harness version they ran under (rules files, hooks, skills, settings, prompts), and see whether a harness change made the agent better or worse.

![The Harness Performance dashboard comparing two agents: weekly pass rates, outcomes, harness trend, denials, effort and cost](docs/images/dashboard.png)

The dashboard, built from example runs.

## Install

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=heidrickla&repository=ha-agent-harness-performance-tracker&category=integration)

Open the repository in Marketplace or HACS, select Download, and restart Home Assistant when prompted.

Manual install: copy `custom_components/agent_harness_performance_tracker` into `config/custom_components/` and restart Home Assistant.

Then:

1. Add an agent: choose the program it runs in and press Submit. One entry per agent, with nothing to type.

   [![Open your Home Assistant instance and start setting up Agent Harness Performance Tracker.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=agent_harness_performance_tracker)
2. The last screen shows a command, one for Linux and macOS and one for PowerShell on Windows. Paste it on the computer the agent runs on.
3. Read what it will change and press Enter. It registers the reporting hook, checks that Home Assistant accepts this computer and says so.
4. Add the line it prints to the agent's rules file, so the agent ends its work with a verdict. In Codex, run `/hooks` once and trust the new hooks.

The command works once, for ten minutes, and connects every program on that computer that has an agent in Home Assistant. For a new command or another computer, open Harness Performance in the sidebar, then Computers. That page also lists the connected computers with the time each was last seen, disconnects one, and has the command that takes everything out again.

## Requirements

| Need | Detail |
|---|---|
| Agent program | Claude Code, Codex, Cursor, OpenCode, Google Antigravity, Cline, GitHub Copilot CLI, Kilo Code (hook or plugin); GitHub Copilot (VS Code), JetBrains Junie or any other (command) |
| The agent's computer | Linux, macOS or Windows, able to reach Home Assistant. Linux and macOS need Python 3.10 or newer |
| Home Assistant | 2026.3.0 or newer, with an address it knows for itself |
| Dashboard | An administrator account |

## What you get

| Kind | Name | What it shows or does |
|---|---|---|
| Sensors | Runs, Harness version, Last run | Runs stored, the current version, the latest outcome |
| Sensors | Success rate, Verified rate | Passes on the current version and runs with human confirmation or checked evidence |
| Sensors | Median turns, Median duration, Interventions per run, Denials per run, Cost | Effort and spend per run |
| Sensors | Baseline harness version, Improvement over baseline, Regressed tasks | The version compared against, the difference in points, and the task ids that broke |
| Sensors | Window success rate, Window denials per 100 tool calls, Recurring denial classes | The last `window` runs, whatever versions they span |
| Sensors | Open harness issues, Harness issues resolved by version, Top tool-call trouble | Findings of the harness checker |
| Binary sensor | Harness regressed | On while either gate is failing; each gate raises a repair issue |
| Sidebar page | Harness Performance, Computers | Connect and disconnect computers. Admin only |
| Sidebar page | Harness Performance | Regression evidence, sample counts, and interactive charts with consistent colors for each agent. Effort and cost cards adapt to narrow screens. Admin only |
| Actions | `record_run`, `record_harness_report` | Record a run or a harness report |
| Actions | `set_baseline`, `remove_runs`, `retag_runs`, `amend_run` | Pin a baseline, correct stored runs |
| Actions | `verify_run`, `clear_run_verification` | Attach or clear an independent check for a specific outcome |
| Events | `agent_harness_performance_tracker_run_recorded`, `_harness_report`, `_regression` | Fire on each run, each report, and when a gate turns on |

The sidebar, dashboard API, history actions and evidence actions require an administrator. Recording runs and harness reports is open to every user. Diagnostics redact the webhook address and evidence text.

Verification distinguishes human confirmation, checked evidence and self-reports. A CI check can verify the exact delivered commit, and a deployment check can verify a live target. See [reporting and verification](docs/reporting.md#verification).

Regression comparisons match the same task, model and reasoning effort. A partial stays open until the task settles, and a later completion can correct the earlier ledger score while contributing one benchmark attempt. Denial rates use runs with observed denials and tool calls.

## Example

Ask the agent for a small piece of work. It ends with a line such as `Verdict: pass verified task=fix-login`, and the Runs sensor rises by one and Last run reads Pass with your next message, which can overrule it: `/fail` as the whole message records a fail.

## Documentation

| Page | Covers |
|---|---|
| [Configuration](docs/configuration.md) | Setup detail, connecting a computer, setting one up by hand, every option, how the harness version is computed, removal |
| [Reporting runs](docs/reporting.md) | Run fields, the webhook, the harness report, the reporter's flags, the hook per program |
| [Reference](docs/reference.md) | The dashboard, every figure with its attributes, actions, events |
| [How it works](docs/how-it-works.md) | The version gate, the window gate, harness issues, use, design notes |
| [Troubleshooting](docs/troubleshooting.md) | Symptoms, causes and fixes |
| [Development](docs/development.md) | Local checks and conventions |
| [SECURITY.md](SECURITY.md) | Reporting a vulnerability |
| [CHANGELOG.md](CHANGELOG.md) | Release history |
| [Issues](https://github.com/heidrickla/ha-agent-harness-performance-tracker/issues) | Bug reports and requests |
| [LICENSE](LICENSE) | MIT |

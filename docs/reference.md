# Reference

The dashboard, every figure, actions and events.

## Dashboard

Open Harness Performance in Home Assistant’s sidebar as an administrator. The page compares all loaded agents with weekly pass rates, a rolling four-week view, outcome and run-volume charts, and a smooth harness trend. The trend combines successive whole versions into groups of at least 100 runs when enough history exists; a small final group joins the preceding group. Show versions opens the individual version points, sized by run count, without connecting lines. Filters show all retained history, the last 90 days or the last 30 days. Hover, tap or use the arrow keys for counts and dates.

Regression checks shows the current version and recent window gates for each agent. It shows matched-task counts, settled runs and observed denial counts from all retained history. The time range filters the charts. The agent selector applies to both.

The Open partials tile counts partial runs that lack a recorded later completion or owner-approved closure. Weekly run verdicts show the historical pass, partial and fail counts.

The page also charts verified results, denials, models, duration, tool calls, tokens and reported cost. Denial charts count reports that include both denials and tool calls. Weekly details show the counts behind the rate. Weeks begin on Monday in Home Assistant’s time zone, including empty intervening weeks. The oldest-to-newest change describes the recorded results and shows both sample sizes.

The theme button cycles dark, light and Home Assistant default, which follows your Home Assistant theme; the panel remembers the choice and starts dark. The themes are the shared Airgap theme, vendored unchanged at version 1.3.1. Smooth chart curves pass through the plotted values without introducing extra peaks. The theme is scoped to the panel, so it does not restyle Home Assistant’s other pages. Data refreshes once a minute while the page is visible and whenever Refresh is pressed. The dashboard only reads the tracker’s retained runs and reports; it changes no run, setting or regression gate.

![The agent's sensors and activity after example runs](images/sensors.png)

The figures after 24 example runs across two harness versions.

## Computers

The Computers page makes the command that connects a computer, lists the connected computers with the time each was last seen, and ends one's access. See [Connecting a computer](configuration.md#connecting-a-computer). A computer set up by hand with a webhook address is not listed.

## What it measures

Each run is one unit of work the agent finished. The reporter says which harness version it ran under and how it went; the integration does the rest.

| Figure | Meaning |
|---|---|
| Runs | Runs stored, every version. |
| Harness version | The version of the latest run; attributes `runs_on_version`, `first_seen`, `confirmed`. |
| Success rate | Runs that passed on the current harness version, as a percentage. Partial counts as not passed. |
| Verified rate | Runs whose result was confirmed by something other than the agent: a person, a test oracle, an effect checked by the reporter. |
| Median turns, median duration | Effort per run on the current version. |
| Interventions per run | Times a human had to correct or redirect the agent. |
| Denials per run | Permission or guard denials the agent hit. |
| Cost | `cost_usd` summed over the stored runs. |
| Baseline harness version | The most recently seen confirmed version other than the current one, or the one you pinned. |
| Improvement over baseline | Difference in mean per-task success rates, in points, with equal weight for each task id both versions ran. When they share none, the window's figure: the last `window` runs against the `window` before them, on the task ids both windows ran, else on all their runs. The `basis` attribute names the figure (`baseline_shared_tasks`, `window_shared_tasks`, `window_all_runs`); other attributes carry `comparable_tasks`, `window_shared_tasks`, and both windows' pass rates and denials per 100 tool calls. Unknown when there is no baseline comparison and fewer than twice `window` runs. |
| Regressed tasks | Count of task ids the baseline solved whose latest settled run on the current version failed; the ids are in the `tasks` attribute. A task whose latest run is partial is open and not counted until a pass or a fail settles it. |
| Window success rate, window denials per 100 tool calls | The last `window` runs, whatever harness versions they used. The success rate's attributes carry the prior window and the versions inside. |
| Recurring denial classes | Count of denial classes seen at least twice in the last `window` runs; `classes` maps each to its count. |
| Last run | Outcome of the latest run; attributes carry its task, version, turns and duration. |
| Open harness issues | Findings of the harness checker (double entries, contradictions, stale quotes, drift, sizes) that the latest report still holds. Unknown until a report arrives. Attributes: `harness_version`, `by_kind`, `reported_total`, `reported_by_kind`, `without_detail` (findings past the report's detail cap, which have no text to show) and `issues`, the top ten with both sides' file, line and text, the proposed resolution, the version that first showed the issue, the last that did, and `reopened`. |
| Harness issues resolved by version | Issues the latest report's harness version closed: open before, absent from its report. Attributes carry the same `issues` list and `resolved_total` over all versions. |
| Top tool-call trouble | The tool-call family that gave the agent the most trouble over the last seven days, as the checker ranks them. Attributes: `score`, `families` (the top ten, each with its calls, score and denials, retries, quoting, timeouts, popups and non-zero exits), `chains` and `window`. |
| Harness regressed | On while either gate is failing. Each gate raises its own repair issue and fires an event. |

## Actions

| Action | Fields | Response |
|---|---|---|
| `record_run` | `config_entry_id` plus the [run fields](reporting.md#recording-a-run) | `duplicate`, `run_count`, `harness_version`, `pass_rate`, `regressed`, `regressed_tasks`; a repeated `run_key` answers `duplicate: true` and the run count |
| `set_baseline` | `config_entry_id`, optional `harness_version` | `baseline_version`, `pinned`. Empty version unpins. |
| `remove_runs` | `config_entry_id`, `run_keys` and/or `recorded_at` (1 to 50 runs in all) | `removed` (each removed run whole), `run_count`. Removes all the named runs or none; forgets their run keys so a run removed by mistake can be recorded again, and drops the file selection a removed run reported. |
| `retag_runs` | `config_entry_id`, `runs`: each run's `run_key` or `recorded_at` mapped to its new task id (1 to 50) | `retagged` (each change: `run`, `recorded_at`, `from`, `to`), `run_count`, `regressed`, `regressed_tasks`. Changes all the named runs or none; everything else about a run stays, including its place in the log. |
| `amend_run` | `config_entry_id`, `task_id`, optional `run` (its `run_key` or `recorded_at`), `outcome`, `reason` (one line, required) | `task_id`, `run`, `from`, `to`, `reason`, `at`, `run_count`, `pass_rate`, `regressed`, `regressed_tasks`. Corrects one past verdict: the run keeps its place, `outcome` becomes the new one, which every figure reads, and the change is appended to the run's `amendments` (`from`, `to`, `reason`, `at`), so the first entry's `from` is the verdict as first recorded. A task with several runs needs `run`. Never records a run. |
| `record_harness_report` | `config_entry_id` plus the fields of a harness report (see [The harness report](reporting.md#the-harness-report)) | `harness_version`, `opened`, `reopened`, `resolved`, `open`, `resolved_by_version`. An issue is resolved when a later version's report no longer lists its id; a finding that returns reopens its issue. |

Any user may call `record_run` and `record_harness_report`. `set_baseline`, `remove_runs`, `retag_runs` and `amend_run` change stored history and are for administrators: a call from a user who is not an administrator is refused with `Unauthorized`, and a call with no user, from an automation or a script, is allowed. The webhook is not a user call and records and amends without one.

All six refuse an unknown entry and an unloaded entry; `set_baseline` refuses a version with no recorded runs, and `remove_runs` and `retag_runs` a name that matches no stored run, each with a message saying which. `amend_run` refuses, writing nothing, a task id no run has (`unknown_task`), a `run` that is not one of that task's runs (`unknown_run`), a task with several runs and no `run` (`ambiguous_task`, naming the last ten), the outcome the run already has (`same_outcome`), and a missing, blank or multi-line reason.

The same correction goes through the webhook as a body with `"kind": "amend_run"` and the action's fields; a refusal answers 400 with its key in `refused`. From a shell: `python report_run.py --amend <task id> --outcome fail --reason "<why>" [--run <run key or recorded_at>]`, which checks the reason before it posts. A run without a `run_key` is named by its `recorded_at`, which the run-recorded event and the Last run sensor carry.

The webhook answers `recorded`, `run_count`, `harness_version`, `pass_rate`, `current_runs`, `confirmed`, `comparable_tasks`, `model_changed`, `regressed` and `window`; a pass rate is read with the number of runs behind it. `window` carries the window gate: `size`, `runs`, `pass_rate`, `prior_pass_rate`, `denials_per_run`, `prior_denials_per_run`, `denials_per_100_calls`, `prior_denials_per_100_calls`, `improvement`, `shared_tasks`, `regressed`, `versions` (a count) and `recurring_denials` (up to five `[class, count]` pairs). A repeated `run_key` answers `recorded: false`, `duplicate: true` and the run count.

## Events

| Event | When | Data |
|---|---|---|
| `agent_harness_performance_tracker_run_recorded` | every run | `entry_id`, `agent`, every run field except the manifest, `recorded_at` |
| `agent_harness_performance_tracker_harness_report` | every harness report | `entry_id`, `agent`, `harness_version`, `opened`, `reopened`, `resolved` |
| `agent_harness_performance_tracker_regression` | a gate turns on | `entry_id`, `agent`, `kind` (`version` or `window`); the version gate adds `harness_version`, `baseline_version`, `improvement`, `regressed_tasks`; the window gate adds `window`, `improvement`, `denials_per_100_calls`, `prior_denials_per_100_calls`, `versions`, `recurring_denials` |

The regression event fires on the transition only; the repair issue stays until the gate clears.

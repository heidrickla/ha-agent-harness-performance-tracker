# How it works

A harness is everything around a frozen model: the rules files, the hooks, the skills, the settings, the prompts. The integration is a preserve-and-extend gate for it: a harness change has to improve something without breaking what already worked. The idea comes from Salesforce's DarwinX work, where harness changes alone took an agent from 43.5% to 93% task completion.


## The gate

A version is confirmed once it has `min_runs` settled runs on it (default 10). The baseline is the confirmed version seen most recently, other than the current one, unless you pin one. The gate reports a regression when either half fires:

| Half | Fires when |
|---|---|
| Aggregate | The current version is confirmed and its mean per-task success rate is more than `tolerance` points (default 5) below the baseline's. |
| Per task | The latest settled run of a task fails after the baseline passed that task with the same model and reasoning effort. Applies before the current version is confirmed. |

Both halves compare the same task id, model, and reasoning effort. A missing setting matches another missing setting, which lets older runs compare with peers recorded at the same level of detail. Each matched task has equal weight, and each matching configuration has equal weight within that task. The gate needs a confirmed baseline or a version pinned with `set_baseline`.

A task whose latest run is partial stays open until a pass or fail settles it. A later verified completion can amend the earlier partial in the ledger. The amended row carries the corrected score, and the completing run supplies the benchmark evidence. A continuation never counts as an extra attempt or confirms an earlier harness.

### The window gate

A harness edited several times a day never gives one version `min_runs` runs, so the version gate rarely compares anything. The window gate judges the last `window` runs (default 10) against the `window` before them, whatever versions they span, and names the versions inside.

| Fires when | Held when |
|---|---|
| The matched per-task success rate drops by more than max(`tolerance`, 150 / `window`) points and at least two recent runs fail a task that passed with the same model and reasoning effort in the prior window. | No matching task and model settings. |
| The denial rate rises by at least 1 per 100 calls, with at least 100 measured calls on each side. Each contributing settled run must report both denials and a positive call count. | The most reported model differs between the windows. |

Nothing is compared until there are twice `window` recorded runs. Each window judges its settled runs. Descriptive charts use the ledger outcomes and show the number of runs behind each rate. The repair issue lists the versions in the window and the recurring denial classes.

## Harness issues

The reporter can send what `agentsafe-harness check` found in the harness and what `agentsafe-harness candidates` ranked from the transcripts, once per harness version. The integration keeps one issue per finding, so a harness change and the issues it closed are read beside the pass rates of the same version.

- A finding's id is its kind, both sides' files and the normalized wording of both sides, never a line number: moving a rule does not change its issue. The two sides are put in a fixed order.
- A report opens an issue for each finding it carries in full, and keeps `first_seen_version` and `last_seen_version`.
- An open issue whose id is absent from a later version's report is resolved in that version. Two reports of one version resolve nothing, and neither does a report that lists fewer ids than it found.
- A finding that comes back opens its issue again; `reopened` counts how often.
- Issues are kept with the run log and bounded by the same `retention` option: resolved issues go first, oldest resolution first.

A report carries the id of every finding, so what a version no longer holds is known exactly, and the full detail of the top 50 (worst kind first). The rest are counted in `reported_total` and `without_detail`.

## Use

- Let the reporter fingerprint the harness so every rules or hook change is a new version automatically, then read `improvement_over_baseline` a day later.
- Give repeatable jobs a `task_id`. Both gates compare success over shared task ids, and the per-task half names the task a change broke.
- Automate on the regression event: a notification, or a script that pins the previous baseline and files the diff for review.
- Set `verified` only when a person or a test confirmed the result. The gap between the success rate and the verified rate is the share of passes only the agent vouched for.

## Design notes

- The version gate compares the current version to one baseline. Two versions running side by side interleave, and the current version is whichever ran last; the window gate judges runs whatever their version.
- Task ids are the reporter's. Two reporters naming the same job differently are two tasks.
- Cost is summed from what reporters send; nothing is looked up.
- Runs older than the retention are gone from the store. The recorder keeps the sensor history.
- A reporter that computes the version from different inputs starts a new version; `fingerprint_schema` names how each run's version was computed.

# Changelog

Newest first, in the style of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.11.1] - 2026-12-27

### Changed

- The project's own checks run in less time. The integration works as it did in 0.11.0.

## [0.11.0] - 2026-12-22

### Added

- Connect a computer with one pasted command. The setup's last screen and the new Computers page show it for Linux, macOS and Windows. It shows what it will change, asks, registers the hooks of every program there that has an agent, and checks the connection. Each computer has access of its own, is listed with the time it was last seen and can be disconnected alone. A disconnect command takes out exactly what was added. Computers set up by hand keep working.

### Changed

- The reporter is now `custom_components/agent_harness_performance_tracker/installer/report_run.py`, so the integration can serve the version it was released with. It was `tools/report_run.py`.

### Fixed

- Keep focus on the same chart point when resizing, and keep dismissed details closed until the next interaction.
- Update the shared dashboard theme to Airgap 1.4.0.

## [0.10.4] - 2026-12-11

### Added

- Show human confirmation, checked evidence and self-reports separately. Attach evidence to an exact run through an administrator action.
- Verify named Forge CI jobs for the delivered commit or check a live Home Assistant state with the reporter.
- Record owner-approved closures for historical runs while preserving their original outcomes.

### Fixed

- Count open partial runs and missing verification separately from failed runs in the dashboard.
- Reload the dashboard when its served assets change, so a running Home Assistant session can use the new panel.

## [0.10.3] - 2026-12-05

### Added

- Show current regression evidence in the dashboard, including matched tasks, settled runs, and measured tool calls. Show sample counts in rolling pass-rate and denial chart details.

### Fixed

- Match repeatable tasks by model and reasoning effort before judging a harness regression.
- Count independent settled attempts for harness confirmation and regression scoring. A partial completed later keeps its corrected ledger score.
- Preserve missing denial telemetry through ingestion. Compute denial rates from runs with both counts.
- Keep effort and cost values readable in narrow cards. Keep agent colors distinct and stable when filtering.

## [0.10.2] - 2026-12-04

### Fixed

- A partial no longer counts as a failure in the regression gates. A partial is work not finished: the next run on its task replaces it, and a task whose latest run is partial is open, left out of Regressed tasks, the aggregate comparison and the window gate until a pass or a fail settles it. A session that passed and then reported partial while it waited no longer raises a regression. Success rates still count a partial as not passed.

## [0.10.1] - 2026-12-03

### Added

- The dashboard's theme button cycles dark, light and Home Assistant default. Default draws the panel with your Home Assistant theme's colors and font, flat, with no glow or scan sweep. The button names the next theme, the choice is remembered and the first visit stays dark. The shared Airgap theme is 1.3.0.

### Fixed

- Vendor airgap-theme 1.3.1: light-mode cyan reaches 4.5:1 contrast, so cyan text and the primary button read on every light surface; in the Home Assistant default theme, card subtitles lose their letter-spacing and tiles their tinted gradient.
- `set_baseline`, `remove_runs`, `retag_runs` and `amend_run` are for administrators only: a call from a user who is not an administrator is refused with `Unauthorized`; an automation or script, which calls with no user, is still allowed. `record_run` and `record_harness_report` stay open to every user, and the webhook is unchanged.
- An Antigravity run lasts until its transcript was last written. Antigravity stamps each step with the second it began, so a turn whose steps all began in one second recorded 0 seconds however long it ran, and every turn lost its last step's time. Setup and Configure link to the v0.10.1 reporter.

### Changed

- The README opens with the dashboard screenshot and a quick start, its screenshots are retaken on Home Assistant 2026.11, and it links `docs/development.md`, which lists the local checks. A push runs the `lint` gate from `gates.toml`.

## [0.9.0] - 2026-11-30

### Added

- Amending one past verdict. The `amend_run` action, the webhook (a body with `"kind": "amend_run"`) and `report_run.py --amend <task id> --outcome <outcome> --reason <one line> [--run <run key or recorded_at>]` correct the outcome of one stored run, named by its task id and, when the task has several runs, by its run. The run keeps its place and every earlier outcome: each correction is appended to its `amendments` with the outcome it replaced, the reason and the time, and every figure and gate reads the corrected outcome. The Last run sensor's `amended` attribute says whether the latest run was amended. An unknown task or run, a task with several runs and none named, the same outcome again, and a missing, blank or multi-line reason are refused with nothing written; an amendment never records a run.

### Changed

- Setup and Configure link to the v0.9.0 reporter, which carries `--amend`.

### Fixed

- The Harness Performance sidebar now loads when Home Assistant assigns its inputs before the dashboard module finishes loading. Refresh and the narrow layout work on that first visit without navigating away and back.

- Setup and Configure link to the published reporter independently of dashboard patch releases.

## [0.8.0] - 2026-11-29

### Added

- An administrator-only Harness Performance sidebar dashboard, with the shared Airgap dark and light themes, smooth chart curves and a quieter grouped harness trend. Individual versions remain available as a scatter plot. Weekly and rolling four-week history use run-weighted pass rates. Graphs show outcomes, run volume, harness versions, verified results, denials, models and reported effort and cost, with agent and date-range filters, touch and keyboard details, and automatic refresh while visible. Missing measurements remain unknown and the dashboard never writes tracker data or changes regression gates.
- Harness issues. The reporter's `--harness-report` runs `agentsafe-harness check` and `candidates --days 7` and posts both with the harness version, once per version; a missing tool or a failed command is one line and no error. The webhook (a body with `"kind": "harness_report"`) and the `record_harness_report` action keep one issue per finding under an id made from its kind, both files and both wordings, never a line number. An issue records the version that first showed it and the last that did; the first later version whose report no longer holds it resolves it, and a finding that comes back reopens it. Issues share the run log's retention.
- Three sensors on the agent's device: open harness issues (the top ten as attributes), harness issues resolved by the latest report's version, and the top tool-call trouble family (the ranked families, chains and window as attributes), with a harness report event, translations, icons and diagnostics that redact the quoted rule text.

### Changed

- `tools/report_run.py` matches the estate hook's denial classes again (a plugin's or hook's refusal is classed by its rule; a refusal with no verdict is classed apart) and is formatted at this repository's ruff settings.

## [0.7.2] - 2026-10-31

### Changed

- The integration uses the approved sculpted icon in Home Assistant.

## [0.7.1] - 2026-10-30

### Changed

- CI installs the pinned test harness with uv, the forge's Home Assistant layer installs into a job venv, and the hung-hook test waits 0.2 s instead of 1 s. The integration itself is unchanged.

## [0.7.0] - 2026-10-30

### Changed

- The setup asks for nothing to be typed. The first screen is the agent program with one Submit; the agent is named after the program, numbered when that name is taken, and a name of your own goes in a collapsed Advanced section. A typed name another agent holds is an error on the form instead of an abort.
- GitHub Copilot (VS Code), JetBrains Junie and Other confirm their harness files in a last setup step, with the suggested list filled in, instead of in the options afterwards.
- When Home Assistant knows no address for itself, the setup says where to set one and checks again on Submit.
- The last setup screen and the Configure screen link to `report_run.py` at this release and show `python report_run.py --setup --webhook <address>`, so nothing is pasted.
- A new agent's webhook answers only the local network when the address shown is a local one, and any network when Home Assistant has only an internet address.
- The README opens the repository in HACS and starts the setup with My Home Assistant buttons.
- The integration ships `translations/en.json` alone; `strings.json` is gone, and `hacs.json` keeps only the keys HACS reads.
- The README and the reporter tests use `ha.example.com` as the example address.
- The Advanced section on the first screen carries no default of its own, so the dialog fills it from its fields as Home Assistant's frontend expects.

## [0.6.9] - 2026-10-29

### Changed

- The session-start line's open work leaves out headless `claude -p` runs: each ledger line records `attended` from Claude Code's `CLAUDE_CODE_SESSION_ATTENDED`, and a session whose lines all read unattended is not counted. Lines written before carry no value and still count.
- An `AGENTS.md` in the harness brings in the Markdown files it links to, one hop, so a rules file it points at moves the harness version.

## [0.6.8] - 2026-10-29

### Fixed

- The window gate regresses on a shared-task drop only when at least two recent runs failed a task that passed in the window before. A shared task with one recent run turned a single partial into a 100-point drop: Codex's window read regressed on 2026-10-27 from one partial build after two passes.

## [0.6.7] - 2026-10-22

### Added

- Option Local network only: the webhook answers only requests from the local network. A new agent starts with it on; an agent added before keeps answering remote URLs until it is turned on.

### Changed

- The reporter's session-start line names Claude Code sessions idle over 6 h, within 7 days, whose turns since the last verdict never reached the tracker: their count, their turns and the newest one's directory and time. Turns no one typed a prompt for (another session's message, a child session's report) and voice-desk call worktrees are left out.
- The session-start line counts the context, judgment and unknown gap tags of the RCA record `HARNESS_LEDGER_MISSES` names, over headings dated in the last 30 days. With it unset no record is read.
- A plugin's refusal is classed `plugin:<name>`, apart from a permission rule's `settings`.
- The reporter's self-test fixtures use generic paths.
- The GitHub and forge workflows pin every action to a commit.

### Fixed

- Claude Code's effort is stored as its level (`xhigh`), not the repr of the hook payload's `{"level": ...}` mapping; a span holding ledger lines written before the fix rolls up the same way.
- A Codex run after a session's first keeps the client version, which Codex writes only in the rollout's first record.

## [0.6.6] - 2026-10-15

### Changed

- Code comments and docstrings are condensed: one to three lines each, no revision history. No code changed.
- README wording on denials per 100 tool calls and on the `verified` flag is shortened.

## [0.6.5] - 2026-10-15

### Changed

- The baseline is the most recently seen confirmed version other than the current one, in place of the best confirmed version, which went stale and shared no task ids with new work. A pinned baseline still wins.
- Improvement over baseline falls back, when the two versions share no task id, to the window: the last `window` runs against the `window` before them, on their shared task ids, else on all their runs. The `basis` attribute names the figure, and the sensor carries both windows' pass rates and denials per 100 tool calls. The gates, the regression event, the webhook reply and the repair issues still judge shared task ids only.
- Diagnostics add `shown_improvement` and `improvement_basis` to the gate.

## [0.6.4] - 2026-10-10

### Changed

- Improvement over baseline and the shared-task pass rates of the version gate and the window gate average each shared task id's success rate with equal weight, so repeating one task no longer moves the comparison. Raw run statistics, model holds, denial thresholds and per-task failures are unchanged.

## [0.6.3] - 2026-10-07

### Changed

- The forge CI stops each step after 15 minutes, as Gitea 1.24 ignores a job's limit, and keeps each test's time (`reports/`, uploaded whatever the result).

## [0.6.2] - 2026-10-07

### Changed

- The reporter says, under the line for a posted run, when a `partial` or `fail` verdict sat on a reply whose last lines ask a question: a question about the span's own unfinished work carries no verdict. It never refuses, and each case is written to `advice.log` in the state directory.

## [0.6.1] - 2026-10-01

### Changed

- The reporter counts a Claude Code session's subagent tokens, once per message, from the transcripts in `<session>/subagents/`; tool calls and denials stay the parent's. A session already running when the reporter is updated starts counting its subagents from then.
- A Codex rollout with running totals and no per-response records reports its tokens as unknown, and a run that mixes known and unknown readings says in its notes that the sum is a floor.

## [0.6.0] - 2026-09-30

### Added

- Action `retag_runs`: gives up to 50 named runs (by `run_key` or `recorded_at`) a new task id, all or none, recomputes the figures, and answers each change with the id it replaced. A run keeps its place in the log, which a removal and a new `record_run` would not.

## [0.5.2] - 2026-09-30

### Fixed

- The reporter reads a verdict's `task=`, `class=` and `verified` in brackets as well as bare, as in `Verdict: pass [task=hacs-audit]`. A bracketed task id went into the notes and the run was filed under `<directory>:<class>`.

## [0.5.1] - 2026-09-29

### Fixed

- The Runs sensor's state class is `total`, not `total_increasing`: `remove_runs` and a lower "Runs to keep" reduce it, which Home Assistant logged as a state that is not strictly increasing.

## [0.5.0] - 2026-09-29

### Added

- Automatic handling for GitHub Copilot CLI, Cursor, Antigravity, Cline, OpenCode and Kilo Code: a harness-file profile for each, and a reporting hook `--setup` registers (a hooks file for Copilot CLI, Cursor and Antigravity, a `TaskComplete.js` hook for Cline, a plugin for OpenCode and Kilo Code). Each reads its agent's own transcript or store for tool calls, prompts, model, client version and, where the agent records them, tokens and denials.
- `report_run.py --hook <program> [<event>]` as the hook entry for these agents; the payload must still have that agent's shape and point into its store.
- Hook failures are written to `hook-errors.log` in the ledger directory.
- Action `remove_runs`: removes up to 50 named runs (by `run_key` or `recorded_at`), all or none, recomputes the figures, and answers with the removed runs.

### Changed

- Antigravity, Cline, OpenCode and Kilo Code post a run when the turn ends, since they have no prompt and session-end hooks to hold it for; Claude Code, Codex, Copilot CLI and Cursor hold it for the person's verdict as before.
- A run leaves out tokens and denials when its agent does not record them, instead of sending zero.
- The 0.3 config's top-level webhook is used for Claude Code only; another program without its own webhook records nothing.
- `report_run.py` without `--agent` reports for the one agent configured, and refuses when there are several instead of picking one; setup prints the command with `--agent`.
- The OpenCode and Kilo Code plugin and the Cline hook call the reporter with no timeout; a hook run stops itself after 60 seconds.
- In an interactive Cursor session, what the session end finds after the last stop joins that turn instead of counting as another.
- A run the person confirms keeps what the agent reported in its notes (`agent reported pass`).
- Windows paths past 259 characters are read with the long-path prefix.

## [0.4.0] - 2026-09-29

### Added

- Agent program on each entry: Claude Code, GitHub Copilot (VS Code), Codex, Cursor, OpenCode, Google Antigravity, JetBrains Junie, Cline, GitHub Copilot CLI, Kilo Code, or Other. Entries from 0.3 migrate to Other.
- Options section Harness files: Automatic (Claude Code and Codex) or Manual, a file list prefilled from the program's documented locations, and a version label. The options screen lists the files the reporter selected for the last run.
- Webhook GET answers the agent's settings for the reporter.
- Run fields `effort`, `client`, `fingerprint_schema`, `approvals`, `memory`, `run_key` and `harness_manifest`. A repeated `run_key` is recorded once; the action and the webhook answer `duplicate`.
- `tools/report_run.py --setup`: stores the webhook address in `~/.config/ha-harness-tracker.json`, readable by the owner alone (mode 0600, or an owner-only ACL on Windows), trusts a self-signed certificate on request, prints the selected files and registers the Claude Code or Codex hook, backing up the file it edits. `--show-files` prints the selection.
- Automatic harness-file profiles for Claude Code and Codex, and a Codex hook that reads the rollout for tool calls, tokens, model, effort and the approval reviewer's refusals.
- The confirmation screen and the agent's Configure screen show the full webhook address and the setup command. The address can be read when the confirmation screen is not shown.

### Changed

- Fingerprint schema 2: files are keyed by their path inside the project or under the home directory, so two same-named files in different folders are both counted and two clones of a project hash the same. Settings files count by their harness keys (Claude Code's `settings.json` now includes `autoMode`, `enabledPlugins`, `sandbox` and the other behaviour keys; Codex's `config.toml` likewise); unrecognised keys are listed, not hashed. Model and effort lines in agent, skill and command files and MCP secret values no longer move the version. Versions from 0.3 reporters do not carry over.
- Saved approvals and loaded memory are digested beside the version instead of in it.
- The hook handles a payload only when it identifies Claude Code or Codex; another agent running Claude Code's hooks is ignored.
- `tools/claude_code_hook.py` is merged into `tools/report_run.py`, which is both the command and the hook.

### Removed

- The reporter's action route (`HA_URL`, `HA_TOKEN`, `--entry-id`); it posts to the webhook.

## [0.3.0] - 2026-09-27

### Added

- The window gate, for a harness edited faster than one version collects `min_runs` runs: the last `window` runs (option, default 10) against the `window` before them, whatever versions they span. It regresses when the pass rate over shared tasks drops by more than max(tolerance, 150 / window) points or denials per 100 tool calls rise by 1.0 or more (at least 100 calls on each side), holds when the model changed, and raises its own repair issue naming the versions in the window.
- Optional run field `denial_classes`, a map of class to count; a class seen twice in the window is recurring.
- Sensors window success rate, window denials per 100 tool calls and recurring denial classes; webhook reply field `window`; regression event field `kind`; `denials_per_100_calls` in the per-version statistics.

### Changed

- The problem sensor is on while either gate reports a regression.
- `tools/claude_code_hook.py` counts only prompts a person typed, not task notifications, meta entries, compaction summaries or command wrappers. It counts a denial only from an error result that opens with a refusal (output quoting one was counted before), counts the person's declines (missed before), posts each run's denial classes, and prints the window gate at session start.

## [0.2.0] - 2026-09-24

### Changed

- The aggregate half of the gate compares only the task ids both versions ran; rates over different task mixes measured the mix. No shared task means no comparison. Runs without a task id are no longer compared at all.
- The aggregate half stays off when the model most runs reported differs between baseline and current.

### Added

- Optional run fields `model` and `client_version`.
- Webhook reply fields `current_runs`, `confirmed`, `comparable_tasks`, `model_changed`; gate attributes `comparable_tasks`, `model_changed`.
- `tools/claude_code_hook.py`, a Claude Code hook that ledgers every turn from the session transcript (tool calls, writes, pushes, tokens with cache reads included, duration, denials, prompts, harness fingerprint). The agent ends a piece of work with `Verdict: pass|fail|partial verified|unverified [task=<id>]`; the hook holds the run and posts it on the person's next prompt, as reported and unverified, or as confirmed when that prompt is `/pass`, `/fail` or `/partial`. Task ids default to `<directory>:<class>` with the class read from what the span did. Nothing is inferred from the transcript beyond the figures. Self-test with `--selftest`; proven end to end against a live install.

## [0.1.0] - 2026-09-17

### Added

- One config entry per agent, with a webhook id generated at setup and shown once on the confirmation screen.
- `record_run` action and a webhook that take the same run record: harness version, outcome, task id and class, verified flag, turns, tool calls, duration, tokens, cost, denials, retries, interventions, notes.
- Per-harness statistics: success rate, verified rate, median turns and duration, interventions and denials per run, cost.
- The preserve-and-extend gate: a baseline is the best confirmed version or a pinned one; a regression is a confirmed drop beyond the tolerance or a task the baseline solved failing on the current version. Shown as a binary sensor, raised as a repair issue, fired as an event on the transition.
- `set_baseline` action to pin or unpin the baseline.
- Options for the confirmation threshold, the tolerance and the retention; saving reloads the entry and re-runs the gate.
- Diagnostics with the webhook id and the run notes redacted.
- `tools/report_run.py`, a reporter that fingerprints the harness files and posts a run through the action or the webhook.

# Reporting runs

The run record, the harness report, the reporter and the hook.

## Recording a run

Two ways in, one record. Every field except the first two is optional.

| Field | Type | Meaning |
|---|---|---|
| `harness_version` | text | Label or fingerprint of the harness the run used. |
| `outcome` | `pass`, `fail`, `partial` | How the run ended. |
| `task_id` | text | Stable id of a repeatable task. Needed for the per-task half of the gate. |
| `task_class` | text | Category of work: `publish`, `build`, `ops`, or your own. |
| `verified` | boolean | Confirmation from a person or an oracle, as recorded by the reporter. Default false. |
| `turns` | integer | Assistant turns. |
| `tool_calls` | integer | Tool calls made. |
| `duration_s` | number | Wall-clock seconds. |
| `input_tokens`, `output_tokens` | integer | Tokens consumed and produced. |
| `cost_usd` | number | Inference spend. |
| `denials` | integer | Permission or guard denials. Default 0. |
| `denial_classes` | map | Why the denials happened, class to count, at most 20: `classifier:<rule>`, `hook:<name>`, `person`, `settings`, `reviewer`. |
| `retries` | integer | Steps repeated. Default 0. |
| `interventions` | integer | Human corrections. Default 0. |
| `notes` | text | Up to 500 characters. Redacted in diagnostics. |
| `model`, `effort` | text | Model and reasoning effort that did the work. Kept out of the harness version. |
| `client`, `client_version` | text | Agent program and its version, e.g. `claude_code`, 2.1.283. |
| `fingerprint_schema` | integer | How the version was computed; 2 for this reporter. |
| `approvals`, `memory` | text | The digests in [The harness version](configuration.md#the-harness-version). |
| `run_key` | text | Idempotency key. A run posted twice with the same key is recorded once. |
| `harness_manifest` | object | The files selected, for the options screen. Kept as the entry's last selection, not in the run. |

Action, from an automation, a script or the REST API. `config_entry_id` names the agent to record against:

```yaml
action: agent_harness_performance_tracker.record_run
data:
  config_entry_id: 01J...
  harness_version: sha256:3f9a1c2e
  task_id: hacs-audit
  task_class: publish
  outcome: pass
  verified: true
  turns: 14
  duration_s: 640
```

Webhook, from anything that can POST JSON, no token needed. Save the run as `run.json`:

```json
{
  "harness_version": "sha256:3f9a1c2e",
  "outcome": "pass",
  "turns": 14
}
```

Then post it:

```bash
URL='https://ha.example.com:8123/api/webhook/<id>'
curl --json @run.json "$URL"
```

Both answer with the run count, the current version, its success rate and whether the gate is failing. A bad field is refused with its name. A GET on the webhook answers the agent's settings: `agent`, `agent_program`, `selection`, `harness_files`, `version_label`, `fingerprint_schema`.

## Verification

The dashboard counts each run once under human confirmation, original evidence, later completion, owner-approved closure, inconclusive verification, or self-report. The dashboard's verified total includes human confirmation, original evidence, later completion, and owner-approved closure. The per-harness verified rate uses confirmation or evidence from the original run. An outcome change clears the receipts tied to the previous outcome.

A trusted CI or deployment process can attach an independently checked result through the administrator action `agent_harness_performance_tracker.verify_run`. Give it the `config_entry_id`, exact `run_key`, current `outcome`, evidence `kind` (`ci` or `readback`), `target` and `reference`. The action records the time and returns the receipt. For historical reviews, use `later_completion` with a reference identifying the separately verified later run and the original scope it fulfilled. Use `review_failed` with the review evidence when the original result and a later completion could not be established. Use `owner_accepted` for explicit owner approval to close a run without independent evidence. This receipt replaces a failed verification review and carries the recorded approval reference. These decisions retain the recorded outcome. The Last run sensor shows `verification_run`, the status and any attached receipts. Pass that identifier as `run_key`. Use an artifact, check or readback reference that identifies what the verifier measured. Keep credentials out of those fields.

The run webhook records outcomes. Evidence can be attached through the administrator action after the outcome is recorded. The tracker trusts the administrator's verifier to select the checks for the run and reports the scope in each receipt. It keeps one receipt per evidence kind, so a run can show both CI and readback. To clear a receipt, call `clear_run_verification` with the same entry and run key and the full receipt returned by the tracker. Repeating the same verification is safe to retry.

### Verify through an SSH broker

The optional verifier uses the existing `vault-read` and `vault-agent` SSH aliases. It looks up evidence through the read alias and submits through the administrator service using the agent alias. The ordinary reporting webhook remains available independently.

```bash
python tools/verify_run.py --config-entry ENTRY --run-key RUN --forge-repo owner/project --ref main --commit FULL_SHA --require-check 'integration'
python tools/verify_run.py --config-entry ENTRY --run-key RUN --expect-state sensor.deployed_version=1.2.3 --observed-after 2026-12-05T12:00:00Z
```

Use `--outcome partial` for evidence scoped to an open partial. Pass the expected commit and check names from the job that delivered the work. The verifier finds push workflows for the exact commit and branch. It reads each required job's own conclusion and verifies applicable branch protection checks against their workflow jobs. It confirms that the delivery branch points to that commit. An intentionally skipped job can be left out when it is outside the delivery's required checks. For a rollback, a deployment readback can verify the restored version or state. For a deployment, use its start time as `--observed-after`. The live state must match and its report must be at least that recent. `--dry-run` checks the source and prints the proposed receipt. A successful submission prints the exact receipt, entry and run key for later inspection or clearing.

For checks that only run on dispatch, add `--workflow-run ID` and pass the exact job names shown on that run as `--require-check` values. You can also give a full Forge context such as `Validate / Lint and structure (push)` when Forge links it to the workflow job.

For a historical receipt, give `--historical-window START END` from the original run and name each source workflow with `--workflow-run`. The verifier checks the original push or dispatch event, its recorded branch and commit, both timestamps, and every named job. It then works after the branch advances. Use the required jobs from the original delivery. Repeat `--workflow-run` when the tests and builds ran in separate workflows.

When two selected workflows use the same job name, qualify it with the workflow run ID, as in `--require-check 3689:rust --require-check 3690:rust`.

Use `--require-step JOB STEP` when the evidence depends on a particular workflow step. For example, `--require-step 'Python gates' pytest` requires both the job and its pytest step to complete successfully. Repeat the option for each required step. Qualify the job with its workflow run ID if its name appears in multiple workflows. The receipt includes the job ID and step number.

### The harness report

A second kind of body on the same webhook, for the harness checker's findings. A body with `"kind": "harness_report"` is a report; a body with no kind is a run.

| Field | Type | Meaning |
|---|---|---|
| `harness_version` | text | The version the checker read, as the reporter computes it. |
| `check_version` | text | The checker's own digest of the files it read. |
| `id_scheme` | integer | How the ids were made; only 1 is accepted. |
| `findings_total` | integer | Distinct findings, including those with no detail. |
| `finding_ids` | list of 16 hex digits | The id of every finding, at most 2000. |
| `findings` | list | The top findings in full, at most 100: `kind` (`contradiction`, `stale-quote`, `drift`, `double-entry`, `size`), `how`, `a` and `b` (`file`, `line`, `text`; `b` is null for a size) and `resolution`. |
| `finding_counts` | map | Findings per kind. |
| `families` | list | Tool-call families, worst first, at most 25: `family`, `calls`, `score`, `denials`, `retries`, `quoting`, `timeouts`, `popups`, `nonzero`, `examples`. |
| `chains` | list | Pairs of families that recur together, at most 25: `from`, `to`, `count`, `example`. |
| `window` | object | `days`, `files`, `calls` of the ranking. |

The action `record_harness_report` takes `config_entry_id` and the same fields without `kind`. Both answer `harness_version`, `opened`, `reopened`, `resolved`, `open` and `resolved_by_version`, and fire `agent_harness_performance_tracker_harness_report`. A bad field is refused with its name.

### The reporter

`report_run.py`, standard library only, Python 3.10 or later; TOML settings are parsed from 3.11.

```bash
python ~/.config/ha-harness-tracker/report_run.py --outcome pass --task-id hacs-audit
```

| Flag | Meaning |
|---|---|
| `--setup` | Store the webhook, show the harness files, register the hook. With `--webhook URL` it does not ask; `--no-hook` skips the hook. |
| `--show-files` | Print the harness files selected for the working directory, and the version, then exit. |
| `--agent PROGRAM` | The configured agent to report for. Required when the config holds more than one; a `webhook_url` at the top level of the config counts as Claude Code's. |
| `--cwd DIR` | Project directory, default the working directory. |
| `--harness PATH` | File or directory that is part of the harness; repeatable. Replaces the selection. |
| `--harness-version` | Use this version instead of computing one. |
| `--label` | Prefix for the computed version. |
| `--print-version` | Print the version and exit, so two machines can confirm they run the same harness. |
| `--outcome` | `pass`, `fail` or `partial`. |
| `--task-id`, `--task-class`, `--verified`, `--turns`, `--tool-calls`, `--duration SECONDS`, `--input-tokens`, `--output-tokens`, `--cost USD`, `--denials`, `--retries`, `--interventions`, `--notes`, `--model`, `--effort`, `--client-version` | The run fields above. |
| `--run-key` | Idempotency key; a random one when absent. |
| `--webhook URL` | Post here instead of the configured webhook. |
| `--insecure` | Skip TLS verification, for a self-signed certificate on a computer set up by hand. A connected computer always checks it. |
| `--dry-run` | Print the record and exit. |
| `--harness-report` | Run `agentsafe-harness check` and `candidates --days 7` and post both with the harness version, once per version: the version last reported is kept in the state directory, per agent, and a version already sent prints one line and runs nothing. A missing `agentsafe-harness`, a command that fails or runs over its time, or a harness with no files prints one line and exits 0; a report is posted only when both commands answered. The payload holds the fields of the table above and nothing else: the top 50 findings, 10 families and 10 chains, each text cut to 300 characters. |
| `--agentsafe-harness PATH` | With `--harness-report`: the program to run, default the one on the path. |
| `--resend` | With `--harness-report`: post again for a version already reported. |

Exit 0 means recorded, 1 refused by Home Assistant, 2 bad arguments. The hook never starts the checker: a report is a command, run when the harness changes.

### The hook

`report_run.py` is also the hook. Connecting a computer registers it for each program there, and `--setup` for the program the entry names:

| Program | Registered in | Events | Transcript read |
|---|---|---|---|
| Claude Code | `~/.claude/settings.json` | Stop, SubagentStop, UserPromptSubmit, UserPromptExpansion, SessionStart, SessionEnd | `~/.claude/projects/<project>/<session>.jsonl` |
| Codex | `~/.codex/hooks.json` | Stop, UserPromptSubmit, SessionStart, SessionEnd | `~/.codex/sessions/.../rollout-*.jsonl` |
| GitHub Copilot CLI | `~/.copilot/hooks/ha-harness-tracker.json` | sessionStart, userPromptSubmitted, agentStop, subagentStop, sessionEnd | `~/.copilot/session-state/<session>/events.jsonl` |
| Cursor | `~/.cursor/hooks.json` | sessionStart, beforeSubmitPrompt, stop, sessionEnd | `~/.cursor/projects/<project>/agent-transcripts/<id>/<id>.jsonl` |
| Antigravity | `~/.gemini/config/hooks.json`, group `ha-harness-tracker` | SessionStart, Stop | `~/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript_full.jsonl` |
| Cline | `~/.cline/hooks/TaskComplete.js`, which runs the reporter | TaskComplete | `~/.cline/data/sessions/<id>/<id>.messages.json` |
| OpenCode | `~/.config/opencode/plugins/ha-harness-tracker.js` | session created, chat message, session idle | `~/.local/share/opencode/opencode.db`, read-only |
| Kilo Code | `~/.config/kilo/plugins/ha-harness-tracker.js` | as OpenCode | `~/.local/share/kilo/kilo.db`, read-only |

Registrations run the copy in `~/.config/ha-harness-tracker/`: Claude Code and Codex run it with no arguments and it identifies the client from the payload; the other six run `report_run.py --hook <program> [<event>]`. Paths follow `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `COPILOT_HOME`, `CLINE_DIR`, `CLINE_DATA_DIR`, `XDG_CONFIG_HOME` and `XDG_DATA_HOME`. On Windows, transcripts past 259 characters of path are read with the long-path prefix. Codex asks for new hooks to be trusted with `/hooks`; the others load them at the next session.

A payload is handled only when it comes from the program the hook was registered for: its fields have that program's shape and its transcript lies in that program's store. Cursor, Copilot and Continue also run Claude Code's hooks; those payloads are left alone, so nothing is recorded twice or under the wrong agent. A program with no webhook of its own in the local config records nothing; a top-level `webhook_url` is Claude Code's.

| Step | Who | What |
|---|---|---|
| 1 | hook, end of each turn | Appends a ledger line: tool calls, writes, pushes, tokens, duration, denials, prompts, harness version. Reads only the transcript past the last offset. No network. |
| 2 | agent, end of work | `Verdict: pass verified task=<id> <notes>` as the last line: outcome `pass`, `fail` or `partial`, then `verified` or `unverified`; `task=` and notes are optional, and the words may be bracketed. The hook rolls the turns since the last verdict into a run. A `partial` or `fail` verdict on a reply whose last six lines ask a question is posted with a reminder under its line: a question about the span's own unfinished work carries no verdict, and the span stays open until the work lands. |
| 3 | person, next prompt | Claude Code, Codex, Copilot CLI and Cursor hold the run for it: `/fail`, `/pass` or `/partial` posts the run with that outcome and `verified: true`; `/verdict <outcome> task=<id> class=<x>` does the same with overrides; any other prompt posts it as the agent reported it, `verified: false`. Antigravity, Cline, OpenCode and Kilo Code post the run when the turn ends; a verdict prompt in OpenCode or Kilo Code closes a span the agent left without one. |
| 4 | hook, session end | Claude Code, Copilot CLI and Cursor post a held run and say on stderr if turns still have no verdict. Cursor's print mode fires no stop, so its session end also closes the turn; in an interactive session, what the end finds after the last stop joins that turn. A run left by a killed session posts from any session six hours later, or at once with `--flush`. |
| 5 | hook, session start | Reads the settings from Home Assistant. Claude Code and Codex print one line from the tracker's last answer: the window gate and the recurring denial classes, which the agent reads before its first task. Claude Code's line also names its sessions idle over six hours, within seven days, whose turns since the last verdict hold a typed prompt and never reached the tracker, leaving out voice-desk call worktrees (`.claude/worktrees/voice-*`) and headless `claude -p` runs (Claude Code's `CLAUDE_CODE_SESSION_ATTENDED` is `0`, recorded on each ledger line as `attended`); and the gap tags (`- Gap: context`, `judgment`, `unknown`) under headings dated in the last 30 days of the RCA record `HARNESS_LEDGER_MISSES` or the config's `miss_record` names, none when both are unset. |

`verified` on a run means a person confirmed it; the agent's own claim goes into the notes (`agent reported pass`, and whether it said it verified by effect). Interventions are the person's prompts beyond the first in the span. The hook never infers an outcome from the transcript.

| Program | Tokens | Denials | Model |
|---|---|---|---|
| Claude Code | once per request, cache reads included, and the session's subagents once per message from their own transcripts | an error tool result that opens with a refusal: `classifier:<rule>`, `hook:<name>`, `plugin:<name>`, `person`, `settings` | transcript; effort from the hook payload |
| Codex | once per response, from the token usage records; unknown when the rollout has running totals and no records | the approval reviewer's refusals, `reviewer` | turn context, with effort |
| GitHub Copilot CLI | the session's total, recorded at shutdown | a denied tool call, `permission:<kind>` | transcript, with effort |
| Cursor | field left out | field left out | hook payload |
| Antigravity | field left out | field left out | hook payload |
| Cline | per message, cache included | field left out | transcript |
| OpenCode, Kilo Code | per message, cache and reasoning included | a tool refused by a permission rule, `permission` | transcript |

A run whose span mixes known and unknown token readings carries the known sum, and its notes say the count is a floor. Prompts are the person's prompts in the transcript; injected context, task notifications and command wrappers do not count. Codex counts the prompts its prompt hook saw, since its rollout mixes typed text with injected context. Codex gives session-end hooks three seconds, so its held run posts from the next session.

Cursor reads each hook's stdout as JSON: the hook answers `{"continue": true}` to a prompt and `{}` otherwise, also when it fails. A hook failure is written to stderr and to `hook-errors.log` in the ledger directory. A hook run stops itself after 60 seconds (`HARNESS_LEDGER_HOOK_DEADLINE`); the OpenCode plugin and the Cline hook run it with no timeout of their own.

The task id is `<directory>:<class>`, class being `publish` if the span pushed (`git push`, `gh pr create`, `gh release create`), `build` if it wrote files, `ops` otherwise. The agent names a repeatable job with `task=` in its verdict line; a person with `/verdict fail task=<id>`. The per-task half of the gate needs the same id to recur, so name the jobs that matter.

In Claude Code the bare words `pass`, `fail`, `partial` work as whole prompts with no slash; `/pass` and the others as custom commands need a skill or command of that name, whose only job is to acknowledge the hook's line. A verdict delivered on both prompt events posts once.

The local config lives outside every clone at `~/.config/ha-harness-tracker.json`, written readable by you alone (mode 0600; on Windows an ACL naming only you), because it holds the credential: the webhook address after `--setup`, or, under `connected`, a connected computer's own address and access, which come first:

```json
{
  "agents": {
    "claude_code": {
      "webhook_url": "https://ha.example.com:8123/api/webhook/<id>",
      "insecure": false
    }
  }
}
```

The ledger sits in `~/.claude/harness-ledger/` when that directory exists, otherwise in `~/.config/ha-harness-tracker/state/`: one `.jsonl` per session, a state file with the byte offsets and the held run, the cached settings, `advice.log` with each verdict the reminder above was given for, and `versions/<digest>.json` listing each version's per-file hashes so two versions can be diffed by name. `python report_run.py --selftest` checks the parser and the flow on a synthetic transcript.

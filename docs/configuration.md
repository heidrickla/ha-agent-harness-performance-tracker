# Configuration

Setup detail, setting up an agent, every option, how the harness version is computed, and removal.

## Setup detail

One entry per agent. The setup asks for nothing to be typed:

1. Add an agent: choose the agent program and press Submit. The agent is named after the program; the Advanced section takes a name of your own.
2. Harness files, for GitHub Copilot (VS Code), JetBrains Junie and Other only: the list the program's documentation names is already filled in. Press Submit. Other starts empty, so enter the files there.
3. The last screen shows a command with this agent's webhook address in it, and a link to `report_run.py`.

If Home Assistant knows no address for itself, the setup says so and links to the network settings, and Submit checks again. A new agent's webhook answers only the local network when the address shown is a local one, and any network when Home Assistant has only an internet address.

Without the buttons: HACS, the three-dot menu, Custom repositories, add `https://github.com/heidrickla/ha-agent-harness-performance-tracker` as an Integration, download Agent Harness Performance Tracker and restart; then Settings, Devices & services, Add integration, Agent Harness Performance Tracker. Manual install: copy `custom_components/agent_harness_performance_tracker` into `config/custom_components/` and restart.

Minimum Home Assistant version: 2026.3.0. The webhook and reporter detail is in [Reporting runs](reporting.md).

![The Add an agent setup screen with Claude Code chosen](images/setup.png)

Setup asks only for the agent program.

## Setting up an agent

On the machine the agent runs on, save `report_run.py` from the link on the setup's last screen (or take `tools/report_run.py` from this repository) and run, in that folder, the command the screen shows:

```bash
python report_run.py --setup --webhook https://ha.example.com:8123/api/webhook/<id>
```

The agent's Configure screen shows the same link and command later. Setup checks the address against Home Assistant, offers to trust a self-signed certificate, writes the local config, prints the harness files it selected for the current directory (`--cwd` names the project instead), and for a program with a hook offers to register it. It copies itself to `~/.config/ha-harness-tracker/report_run.py`, so the hook does not depend on where you saved it. Without `--webhook` it asks for the address.

| Agent program | Harness files | Runs reported by |
|---|---|---|
| Claude Code | automatic | hook |
| GitHub Copilot (VS Code) | suggested list | command |
| Codex | automatic | hook |
| Cursor | automatic | hook |
| OpenCode | automatic | plugin |
| Google Antigravity | automatic | hook |
| JetBrains Junie | suggested list | command |
| Cline | automatic | hook |
| GitHub Copilot CLI | automatic | hook |
| Kilo Code | automatic | plugin |
| Other | manual | command |

A suggested list is taken from the agent's documentation and starts the options' manual list; check each path. The command is `report_run.py --agent <program> --outcome pass|fail|partial`, run by the agent as its last step, by its own end-of-task hook, or by a script.

## Options

| Field | Where | Default | Effect |
|---|---|---|---|
| Agent program | setup, reconfigure | Claude Code | Which file profile and suggestions apply. |
| Agent name | setup (Advanced), reconfigure | the program's name, numbered from 2 when taken | Device name and entity prefix. Must be unique. |
| Runs to confirm a harness version | options | 10 | Runs before a version's success rate counts as a baseline. |
| Regression tolerance (points) | options | 5 | Allowed drop below the baseline before the aggregate half fires. |
| Runs to keep | options | 2000 | Older runs are dropped once this many are stored. |
| Runs per window | options | 10 | Size of each half of the window gate, 3 to 100. |
| Local network only | options | on for an agent whose setup showed a local address; off for one set up with an internet address only, and for an entry whose options do not hold the setting | The webhook answers only requests from the local network. Turn it off for a reporter that posts through a remote URL, such as Home Assistant Cloud. |
| Selection | options, Harness files | Automatic for a program with a file profile, else Manual | Automatic uses the program's file profile; Manual uses the list below. |
| Harness files | setup (programs without a profile), options, Harness files | the program's suggested list | Files and folders on the agent's machine. Relative paths resolve against the project root (the git root of the working directory). |
| Version label | options, Harness files | | Optional prefix for the computed version, such as a git branch. |

The options screen lists the files the reporter selected for the last run, with the settings keys it hashed, the keys it did not recognise, and what it tracked beside the version. The reporter reads the settings at each session start; a change applies from the next session.

Saving options reloads the entry and re-runs the gate against the stored runs. Reconfigure renames the agent or changes its program; the webhook and the runs stay.

The webhook address is the reporter's only credential. It is on the setup's last screen and the agent's Configure screen, which only administrators can open; diagnostics redact it. Remove and re-add the agent to get a new one.

## The harness version

The reporter hashes the selected files into a short SHA-256, `sha256:<12 hex>`, fingerprint schema 2. A change to any selected file starts a new version. Project files are hashed by their path inside the project, so two clones of a project hash the same.

What Automatic selects:

| | Claude Code | Codex |
|---|---|---|
| Rules | `CLAUDE.md`, `.claude/CLAUDE.md` and `CLAUDE.local.md` in the working directory and every parent, with their `@` imports; `AGENTS.md` when no `CLAUDE.md` is on the path, with the Markdown files it links to, one hop; `~/.claude/CLAUDE.md`; `rules/` at user and project level; the managed `CLAUDE.md` | `~/.codex/AGENTS.override.md` or `AGENTS.md`; from the git root down to the working directory, each directory's `AGENTS.override.md`, `AGENTS.md` or fallback file |
| Settings | user, project, local and managed `settings.json` | `~/.codex/config.toml`, and `.codex/config.toml` in trusted projects |
| Hooks | the `hooks` key, and the script files its commands run | `hooks.json`, the `[hooks]` table, and the script files they run |
| Skills, commands, agents | `skills/`, `commands/`, `agents/`, `output-styles/` at user and project level; installed plugin versions | `.agents/skills` from the working directory up, `~/.agents/skills`, `~/.codex/prompts`, `~/.codex/agents` |
| MCP servers | `~/.claude.json` (user and this project), `.mcp.json`, `managed-mcp.json` | the `[mcp_servers]` table |

| Program | Project: the working directory up to the git root | User |
|---|---|---|
| GitHub Copilot CLI | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.github/instructions`, `.github/agents`, `.github/skills`, `.github/hooks`, `.github/copilot/settings*.json`, `.github/mcp.json`, `.mcp.json`, `.claude/rules`, `.claude/skills`, `.agents/skills`, the hooks in `.claude/settings*.json` | `~/.copilot`: `copilot-instructions.md`, `instructions`, `agents`, `skills`, `hooks`, `settings.json`, `mcp-config.json`; `~/.agents/skills` |
| Cursor | `AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `.cursor/rules`, `.cursor/commands`, `.cursor/hooks.json`, `.cursor/mcp.json`; skills and agents under `.cursor`, `.agents`, `.claude` and `.codex`; the hooks in `.claude/settings.json` | `~/.cursor`: `rules`, `commands`, `skills`, `agents`, `hooks.json`, `mcp.json`, `cli-config.json`, `permissions.json`, `sandbox.json`; skills and agents under `~/.claude`, `~/.codex` and `~/.agents`; the hooks in `~/.claude/settings.json`, which Cursor runs |
| Antigravity | `AGENTS.md`, `GEMINI.md`, `.agents/rules`, `.agents/skills`, `.agents/agents`, `.agents/hooks.json` | `~/.gemini`: `GEMINI.md`, `AGENTS.md`, `config/rules`, `config/skills`, `config/agents`, `config/hooks.json`, the plugins in `config/config.json`, `config/mcp_config.json` |
| Cline | `AGENTS.md`, `.clinerules` (file or folder), `.cline/rules`, `.cursorrules`, `.windsurfrules`; workflows, skills and hooks under `.clinerules` and `.cline`; `.cline/agents`, `.agents/skills` | `~/.cline`: `rules`, `workflows`, `skills`, `agents`, `hooks`, `data/settings/cline_mcp_settings.json`, `data/settings/global-settings.json`; `~/Documents/Cline` rules, workflows and hooks; `~/.agents/AGENTS.md`, `~/.agents/skills` |
| OpenCode | `AGENTS.md`, else `CLAUDE.md`; `opencode.json(c)` and `.opencode/opencode.json(c)`, with the files their `instructions` name; agents, commands, skills and plugins under `.opencode`; `.claude/skills`, `.agents/skills` | `~/.config/opencode`: `AGENTS.md` (else `~/.claude/CLAUDE.md`), `opencode.json(c)`, agents, commands, skills, plugins; `~/.claude/skills`, `~/.agents/skills` |
| Kilo Code | as OpenCode, with `kilo.json(c)`, `.kilo` and `.kilocode/rules` | `~/.config/kilo`: `AGENTS.md`, `kilo.json(c)`, agents, commands, skills, plugins; `~/.agents/skills` |

Settings files count by their harness keys only: permissions, hooks, sandbox, plugins, MCP servers, instructions and the like. Preferences such as the theme and the model do not move the version. A key the reporter does not recognise is listed in the options, not hashed. `model` and `effort` lines are stripped from agent, skill and command files, and MCP server `env` and header values are dropped: a model change or a rotated key is not a harness change.

Never read: credentials, transcripts, history, caches and logs.

Beside the version, never in it, so they do not start a new version:

| Field | What |
|---|---|
| `approvals` | Digest of the permissions saved by "always allow" clicks: Claude Code's `settings.local.json` permissions and a project's `allowedTools`, Codex's `rules/default.rules`, Copilot CLI's `permissions-config.json`, the Cursor CLI's `cli-config.json` permissions. |
| `memory` | Digest of the memory index Claude Code loads at session start. |

In a manual list, recognised settings files count by their harness keys as above; other files count byte for byte.

## Removing it

Delete the entry under Settings, Devices & services. The device, its entities, the webhook and the run log are removed with it. On the agent's machine:

| Program | Remove |
|---|---|
| Claude Code, Codex, Cursor | the hook entries running `report_run.py` in `~/.claude/settings.json`, `~/.codex/hooks.json` or `~/.cursor/hooks.json` |
| Antigravity | the `ha-harness-tracker` group in `~/.gemini/config/hooks.json` |
| GitHub Copilot CLI, Cline, OpenCode, Kilo Code | `~/.copilot/hooks/ha-harness-tracker.json`, `~/.cline/hooks/TaskComplete.js`, or `plugins/ha-harness-tracker.js` in the OpenCode or Kilo config directory |

Then delete `~/.config/ha-harness-tracker.json` and `~/.config/ha-harness-tracker/`.

"""Constants."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "agent_harness_performance_tracker"
NAME: Final = "Agent Harness Performance Tracker"
MANUFACTURER: Final = "Lewis Heidrick"
VERSION: Final = "0.10.4"
# Setup links to the published reporter artifact, independent of dashboard patches.
REPORTER_VERSION: Final = "0.10.1"
REPORTER_URL: Final = (
    "https://raw.githubusercontent.com/heidrickla/ha-agent-harness-performance-tracker/"
    f"v{REPORTER_VERSION}/tools/report_run.py"
)

CONF_AGENT: Final = "agent"
CONF_AGENT_PROGRAM: Final = "agent_program"
# The setup's collapsed section, holding the optional agent name.
CONF_ADVANCED: Final = "advanced"
CONF_WEBHOOK_ID: Final = "webhook_id"
# Options: how the reporter picks the harness files, and the version prefix.
CONF_HARNESS: Final = "harness"
CONF_SELECTION: Final = "selection"
CONF_HARNESS_FILES: Final = "harness_files"
CONF_VERSION_LABEL: Final = "version_label"
SELECTION_AUTOMATIC: Final = "automatic"
SELECTION_MANUAL: Final = "manual"
MAX_HARNESS_FILES: Final = 100
MAX_PATH: Final = 300
# The reporter's fingerprint scheme. Versions from different schemes are different
# hashes of different inputs and are never compared.
FINGERPRINT_SCHEMA: Final = 2
CONF_MIN_RUNS: Final = "min_runs"
CONF_TOLERANCE: Final = "tolerance"
CONF_RETENTION: Final = "retention"
CONF_WINDOW: Final = "window"
# The webhook answers only from the local network. A new entry starts with it on;
# an entry made before the option existed keeps answering remote URLs.
CONF_LOCAL_ONLY: Final = "local_only"

# A harness version is confirmed once this many runs have been recorded on
# it. Below that, its pass rate is a hypothesis and cannot serve as a baseline.
DEFAULT_MIN_RUNS: Final = 10
# Points of pass rate the current harness may sit below the baseline before
# the gate reports a regression.
DEFAULT_TOLERANCE: Final = 5.0
# Runs in each half of the window gate: the last this many against the this many before.
DEFAULT_WINDOW: Final = 10
MIN_WINDOW: Final = 3
MAX_WINDOW: Final = 100
# Runs kept per agent. Older runs are dropped oldest first.
DEFAULT_RETENTION: Final = 2000
MAX_RETENTION: Final = 20000

OUTCOME_PASS: Final = "pass"
OUTCOME_FAIL: Final = "fail"
OUTCOME_PARTIAL: Final = "partial"
OUTCOMES: Final = (OUTCOME_PASS, OUTCOME_FAIL, OUTCOME_PARTIAL)

# Run fields as they travel in the action call, the webhook body and the
# store. One vocabulary everywhere, so a reporter written against the action
# posts to the webhook unchanged.
FIELD_HARNESS: Final = "harness_version"
FIELD_TASK_ID: Final = "task_id"
FIELD_TASK_CLASS: Final = "task_class"
FIELD_OUTCOME: Final = "outcome"
FIELD_VERIFIED: Final = "verified"
FIELD_VERIFICATION: Final = "verification"
FIELD_TURNS: Final = "turns"
FIELD_TOOL_CALLS: Final = "tool_calls"
FIELD_DURATION: Final = "duration_s"
FIELD_INPUT_TOKENS: Final = "input_tokens"
FIELD_OUTPUT_TOKENS: Final = "output_tokens"
FIELD_COST: Final = "cost_usd"
FIELD_DENIALS: Final = "denials"
# Why the denials happened, {class: count}: a classifier rule, a hook, the person.
FIELD_DENIAL_CLASSES: Final = "denial_classes"
MAX_DENIAL_CLASSES: Final = 20
MAX_CLASS_NAME: Final = 80
FIELD_RETRIES: Final = "retries"
FIELD_INTERVENTIONS: Final = "interventions"
FIELD_NOTES: Final = "notes"
FIELD_MODEL: Final = "model"
FIELD_EFFORT: Final = "effort"
FIELD_CLIENT: Final = "client"
FIELD_CLIENT_VERSION: Final = "client_version"
FIELD_SCHEMA: Final = "fingerprint_schema"
# Digests of state that changes the agent's behaviour but moves too often to be the
# harness: approvals saved by "always allow" clicks, and the memory loaded at start.
FIELD_APPROVALS: Final = "approvals"
FIELD_MEMORY: Final = "memory"
# Idempotency: a run posted twice with the same key is recorded once.
FIELD_RUN_KEY: Final = "run_key"
MAX_RUN_KEYS: Final = 1000
# The reporter's list of selected files. Kept per entry, not per run.
FIELD_MANIFEST: Final = "harness_manifest"
FIELD_RECORDED_AT: Final = "recorded_at"

MAX_TEXT: Final = 200
MAX_NOTES: Final = 500

SERVICE_RECORD_RUN: Final = "record_run"
SERVICE_SET_BASELINE: Final = "set_baseline"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
SERVICE_REMOVE_RUNS: Final = "remove_runs"
ATTR_RUN_KEYS: Final = "run_keys"
ATTR_RECORDED_AT: Final = "recorded_at"
# remove_runs names runs one by one; clearing a log is deleting the entry.
MAX_REMOVE: Final = 50
SERVICE_RETAG_RUNS: Final = "retag_runs"
ATTR_RUNS: Final = "runs"
MAX_RETAG: Final = 50
# amend_run corrects one past verdict. The row keeps every earlier outcome in
# its amendments list; `outcome` is the latest, which every figure reads.
SERVICE_AMEND_RUN: Final = "amend_run"
KIND_AMEND_RUN: Final = "amend_run"
ATTR_RUN: Final = "run"
ATTR_REASON: Final = "reason"
FIELD_AMENDMENTS: Final = "amendments"

SERVICE_VERIFY_RUN: Final = "verify_run"
SERVICE_CLEAR_RUN_VERIFICATION: Final = "clear_run_verification"
FIELD_VERIFICATION_TARGET: Final = "target"
FIELD_VERIFICATION_REFERENCE: Final = "reference"
FIELD_VERIFIED_AT: Final = "verified_at"
ORIGINAL_VERIFICATION_KINDS: Final = ("ci", "readback")
VERIFICATION_LATER_COMPLETION: Final = "later_completion"
VERIFICATION_OWNER_ACCEPTED: Final = "owner_accepted"
VERIFICATION_REVIEW_FAILED: Final = "review_failed"
VERIFICATION_KINDS: Final = (
    *ORIGINAL_VERIFICATION_KINDS,
    VERIFICATION_LATER_COMPLETION,
    VERIFICATION_OWNER_ACCEPTED,
    VERIFICATION_REVIEW_FAILED,
)
MAX_VERIFICATION_TARGET: Final = 120
MAX_VERIFICATION_REFERENCE: Final = 512

# The harness report: what `agentsafe-harness check` and `candidates` found, posted
# with the harness version they read. A webhook body names it with `kind`; a body
# with no kind is a run.
KIND_HARNESS_REPORT: Final = "harness_report"
SERVICE_RECORD_HARNESS_REPORT: Final = "record_harness_report"
FIELD_KIND: Final = "kind"
FIELD_CHECK_VERSION: Final = "check_version"
FIELD_FINDINGS: Final = "findings"
FIELD_FINDING_IDS: Final = "finding_ids"
FIELD_FINDINGS_TOTAL: Final = "findings_total"
FIELD_FINDING_COUNTS: Final = "finding_counts"
FIELD_FAMILIES: Final = "families"
FIELD_CHAINS: Final = "chains"
FIELD_WINDOW: Final = "window"
FIELD_ID_SCHEME: Final = "id_scheme"
# Finding ids are scheme 1: `harness_issues.finding_id`. A reporter that hashes
# another way would close every issue and open it again, so it is refused.
ID_SCHEME: Final = 1
FINDING_KINDS: Final = ("contradiction", "stale-quote", "drift", "double-entry", "size")
# Detail for the top findings, ids for all of them: the ids settle which issues a
# report no longer contains, the detail is what a person reads.
MAX_REPORT_FINDINGS: Final = 100
MAX_REPORT_IDS: Final = 2000
MAX_REPORT_FAMILIES: Final = 25
MAX_REPORT_CHAINS: Final = 25
MAX_FINDING_TEXT: Final = 500
# Issues and families shown as entity attributes, and the text kept with each.
SHOWN_ISSUES: Final = 10
SHOWN_FAMILIES: Final = 10
SHOWN_TEXT: Final = 120

EVENT_RUN_RECORDED: Final = f"{DOMAIN}_run_recorded"
EVENT_HARNESS_REPORT: Final = f"{DOMAIN}_harness_report"
EVENT_REGRESSION: Final = f"{DOMAIN}_regression"

ISSUE_REGRESSED: Final = "harness_regressed"
ISSUE_WINDOW_REGRESSED: Final = "window_regressed"

# The sidebar panel and the read-only data it draws from. One panel lists every
# loaded agent; the page and the files it loads are for administrators.
PANEL_URL: Final = "harness-performance"
PANEL_ELEMENT: Final = "agent-harness-performance-panel"
PANEL_ICON: Final = "mdi:chart-line"
PANEL_TITLE: Final = "Harness Performance"
PANEL_MODULE: Final = "harness-performance-panel.js"
STATIC_URL: Final = f"/{DOMAIN}_static"
DASHBOARD_URL: Final = f"/api/{DOMAIN}/dashboard"

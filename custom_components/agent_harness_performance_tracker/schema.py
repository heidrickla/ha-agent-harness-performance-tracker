"""One run schema for the action and the webhook.

Validated once, in one place, so a reporter written against either entry
point is accepted by the other unchanged.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_REASON,
    ATTR_RUN,
    FIELD_APPROVALS,
    FIELD_CHAINS,
    FIELD_CHECK_VERSION,
    FIELD_CLIENT,
    FIELD_CLIENT_VERSION,
    FIELD_COST,
    FIELD_DENIAL_CLASSES,
    FIELD_DENIALS,
    FIELD_DURATION,
    FIELD_EFFORT,
    FIELD_FAMILIES,
    FIELD_FINDING_COUNTS,
    FIELD_FINDING_IDS,
    FIELD_FINDINGS,
    FIELD_FINDINGS_TOTAL,
    FIELD_HARNESS,
    FIELD_ID_SCHEME,
    FIELD_INPUT_TOKENS,
    FIELD_INTERVENTIONS,
    FIELD_KIND,
    FIELD_MANIFEST,
    FIELD_MEMORY,
    FIELD_MODEL,
    FIELD_NOTES,
    FIELD_OUTCOME,
    FIELD_OUTPUT_TOKENS,
    FIELD_RETRIES,
    FIELD_RUN_KEY,
    FIELD_SCHEMA,
    FIELD_TASK_CLASS,
    FIELD_TASK_ID,
    FIELD_TOOL_CALLS,
    FIELD_TURNS,
    FIELD_VERIFICATION_REFERENCE,
    FIELD_VERIFICATION_TARGET,
    FIELD_VERIFIED,
    FIELD_VERIFIED_AT,
    FIELD_WINDOW,
    FINDING_KINDS,
    ID_SCHEME,
    MAX_CLASS_NAME,
    MAX_DENIAL_CLASSES,
    MAX_FINDING_TEXT,
    MAX_NOTES,
    MAX_PATH,
    MAX_REPORT_CHAINS,
    MAX_REPORT_FAMILIES,
    MAX_REPORT_FINDINGS,
    MAX_REPORT_IDS,
    MAX_TEXT,
    MAX_VERIFICATION_REFERENCE,
    MAX_VERIFICATION_TARGET,
    OUTCOMES,
    SELECTION_AUTOMATIC,
    SELECTION_MANUAL,
    VERIFICATION_KINDS,
)

TEXT = vol.All(cv.string, vol.Length(min=1, max=MAX_TEXT))
_PATH = vol.All(cv.string, vol.Length(min=1, max=MAX_PATH))
_COUNT = vol.All(vol.Coerce(int), vol.Range(min=0))
_AMOUNT = vol.All(vol.Coerce(float), vol.Range(min=0))
_CLASSES = vol.All(
    {vol.All(cv.string, vol.Length(min=1, max=MAX_CLASS_NAME)): _COUNT},
    vol.Length(max=MAX_DENIAL_CLASSES),
)
_NAMES = vol.All([TEXT], vol.Length(max=50))

# What the reporter selected, for display. Unknown keys are dropped, so a newer
# reporter still records its runs.
MANIFEST = vol.Schema(
    {
        vol.Optional("program"): TEXT,
        vol.Optional("mode"): vol.In((SELECTION_AUTOMATIC, SELECTION_MANUAL)),
        vol.Optional("project"): vol.Any(None, _PATH),
        vol.Optional("files"): _COUNT,
        vol.Optional("groups"): vol.All(
            [
                vol.Schema(
                    {
                        vol.Required("path"): _PATH,
                        vol.Required("kind"): TEXT,
                        vol.Optional("count"): _COUNT,
                        vol.Optional("keys"): _NAMES,
                        vol.Optional("unclassified"): _NAMES,
                        vol.Optional("model_ignored"): cv.boolean,
                    },
                    extra=vol.REMOVE_EXTRA,
                )
            ],
            vol.Length(max=100),
        ),
        vol.Optional("missing"): vol.All([_PATH], vol.Length(max=20)),
        vol.Optional("approvals"): vol.Schema(
            {
                vol.Optional("digest"): vol.Any(None, TEXT),
                vol.Optional("rules"): _COUNT,
            },
            extra=vol.REMOVE_EXTRA,
        ),
        vol.Optional("memory"): vol.All([_PATH], vol.Length(max=10)),
    },
    extra=vol.REMOVE_EXTRA,
)

RUN_FIELDS: dict[Any, Any] = {
    vol.Required(FIELD_HARNESS): TEXT,
    vol.Required(FIELD_OUTCOME): vol.In(OUTCOMES),
    vol.Optional(FIELD_TASK_ID): TEXT,
    vol.Optional(FIELD_TASK_CLASS): TEXT,
    vol.Optional(FIELD_VERIFIED, default=False): cv.boolean,
    vol.Optional(FIELD_TURNS): _COUNT,
    vol.Optional(FIELD_TOOL_CALLS): _COUNT,
    vol.Optional(FIELD_DURATION): _AMOUNT,
    vol.Optional(FIELD_INPUT_TOKENS): _COUNT,
    vol.Optional(FIELD_OUTPUT_TOKENS): _COUNT,
    vol.Optional(FIELD_COST): _AMOUNT,
    vol.Optional(FIELD_DENIALS): _COUNT,
    vol.Optional(FIELD_DENIAL_CLASSES): _CLASSES,
    vol.Optional(FIELD_RETRIES, default=0): _COUNT,
    vol.Optional(FIELD_INTERVENTIONS, default=0): _COUNT,
    vol.Optional(FIELD_NOTES): vol.All(cv.string, vol.Length(max=MAX_NOTES)),
    vol.Optional(FIELD_MODEL): TEXT,
    vol.Optional(FIELD_EFFORT): TEXT,
    vol.Optional(FIELD_CLIENT): TEXT,
    vol.Optional(FIELD_CLIENT_VERSION): TEXT,
    vol.Optional(FIELD_SCHEMA): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional(FIELD_APPROVALS): TEXT,
    vol.Optional(FIELD_MEMORY): TEXT,
    vol.Optional(FIELD_RUN_KEY): TEXT,
    vol.Optional(FIELD_MANIFEST): MANIFEST,
}

RUN_SCHEMA = vol.Schema(RUN_FIELDS)

# The harness report. Items inside it drop keys they do not know, so a newer
# checker still reports; the report itself refuses them, which catches a typo.
_NAME = vol.All(cv.string, vol.Length(min=1, max=MAX_CLASS_NAME))
_FREE_TEXT = vol.All(cv.string, vol.Length(max=MAX_FINDING_TEXT))
_FINDING_ID = vol.All(cv.string, vol.Match(r"^[0-9a-f]{16}$"))
_SIDE = vol.Schema(
    {
        vol.Required("file"): _PATH,
        vol.Required("line"): _COUNT,
        vol.Required("text"): _FREE_TEXT,
    },
    extra=vol.REMOVE_EXTRA,
)
_FINDING = vol.Schema(
    {
        vol.Required("kind"): vol.In(FINDING_KINDS),
        vol.Optional("how", default=""): vol.All(cv.string, vol.Length(max=MAX_TEXT)),
        vol.Required("a"): _SIDE,
        vol.Optional("b", default=None): vol.Any(None, _SIDE),
        vol.Optional("resolution", default=""): _FREE_TEXT,
    },
    extra=vol.REMOVE_EXTRA,
)
# The counts a family carries: why its calls were trouble.
_TROUBLE = ("denials", "retries", "quoting", "timeouts", "popups", "nonzero")
_FAMILY_FIELDS: dict[Any, Any] = {
    vol.Required("family"): _NAME,
    vol.Required("calls"): _COUNT,
    vol.Required("score"): _COUNT,
    **{vol.Optional(name, default=0): _COUNT for name in _TROUBLE},
    vol.Optional("examples", default=list): vol.All([TEXT], vol.Length(max=5)),
}
_FAMILY = vol.Schema(_FAMILY_FIELDS, extra=vol.REMOVE_EXTRA)
_CHAIN = vol.Schema(
    {
        vol.Required("from"): _NAME,
        vol.Required("to"): _NAME,
        vol.Required("count"): _COUNT,
        vol.Optional("example"): TEXT,
    },
    extra=vol.REMOVE_EXTRA,
)
_WINDOW = vol.Schema(
    {
        vol.Optional("days"): _COUNT,
        vol.Optional("files"): _COUNT,
        vol.Optional("calls"): _COUNT,
    },
    extra=vol.REMOVE_EXTRA,
)

REPORT_FIELDS: dict[Any, Any] = {
    vol.Required(FIELD_HARNESS): TEXT,
    vol.Optional(FIELD_CHECK_VERSION): TEXT,
    vol.Optional(FIELD_ID_SCHEME, default=ID_SCHEME): vol.In((ID_SCHEME,)),
    # The ids of every finding, and the findings' detail for the top few. An issue
    # is resolved when its id is not among the ids, so the ids are the full list.
    vol.Required(FIELD_FINDINGS_TOTAL): _COUNT,
    vol.Required(FIELD_FINDING_IDS): vol.All(
        [_FINDING_ID], vol.Length(max=MAX_REPORT_IDS)
    ),
    vol.Required(FIELD_FINDINGS): vol.All(
        [_FINDING], vol.Length(max=MAX_REPORT_FINDINGS)
    ),
    vol.Optional(FIELD_FINDING_COUNTS, default=dict): vol.All(
        {vol.In(FINDING_KINDS): _COUNT}
    ),
    vol.Required(FIELD_FAMILIES): vol.All(
        [_FAMILY], vol.Length(max=MAX_REPORT_FAMILIES)
    ),
    vol.Required(FIELD_CHAINS): vol.All([_CHAIN], vol.Length(max=MAX_REPORT_CHAINS)),
    vol.Optional(FIELD_WINDOW): _WINDOW,
}

REPORT_SCHEMA = vol.Schema(REPORT_FIELDS)

# A correction to one past verdict: the task, the run when the task has several,
# the new outcome, and a one-line reason, which is required.
_REASON = vol.All(
    cv.string,
    vol.Strip,
    vol.Length(min=1, max=MAX_TEXT),
    vol.Match(r"^[^\r\n]+$", msg="the reason is one line"),
)
AMEND_FIELDS: dict[Any, Any] = {
    vol.Required(FIELD_TASK_ID): TEXT,
    vol.Optional(ATTR_RUN): TEXT,
    vol.Required(FIELD_OUTCOME): vol.In(OUTCOMES),
    vol.Required(ATTR_REASON): _REASON,
}

AMEND_SCHEMA = vol.Schema(AMEND_FIELDS)


def _evidence_text(limit: int) -> vol.All:
    return vol.All(
        str,
        vol.Length(min=1, max=limit),
        vol.Match(
            r"\A(?=[^\x00-\x1f\x7f]+\Z)\s*\S",
            msg="expected nonblank text without control characters",
        ),
    )


VERIFICATION_FIELDS: dict[Any, Any] = {
    vol.Required(FIELD_KIND): vol.In(VERIFICATION_KINDS),
    vol.Required(FIELD_VERIFICATION_TARGET): _evidence_text(MAX_VERIFICATION_TARGET),
    vol.Required(FIELD_VERIFICATION_REFERENCE): _evidence_text(
        MAX_VERIFICATION_REFERENCE
    ),
    vol.Required(FIELD_OUTCOME): vol.In(OUTCOMES),
}
VERIFICATION_SCHEMA = vol.Schema(
    {**VERIFICATION_FIELDS, vol.Required(FIELD_VERIFIED_AT): vol.All(str, TEXT)}
)


def validate_run(payload: dict[str, Any]) -> dict[str, Any]:
    """The run as stored, or raise vol.Invalid naming the field."""
    return dict(RUN_SCHEMA(payload))


def validate_report(payload: dict[str, Any]) -> dict[str, Any]:
    """The harness report as stored, or raise vol.Invalid naming the field."""
    return dict(REPORT_SCHEMA(payload))


def validate_amend(payload: dict[str, Any]) -> dict[str, Any]:
    """The amendment as asked, or raise vol.Invalid naming the field."""
    return dict(AMEND_SCHEMA(payload))

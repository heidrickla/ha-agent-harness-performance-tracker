---
name: harness-tracker-verify
description: Verify the tracker dashboard against controlled data, then check its live Home Assistant view without changing runs.
---

# Verify the tracker dashboard

Use the repository's Python 3.14 environment, Node and an installed Playwright package. The script creates a loopback-only page with the real frontend and replies built by the integration's real arithmetic. Its synthetic records are marked as a controlled fixture and never reach Home Assistant.

    node tools/verify_dashboard.mjs --python .venv/bin/python --playwright /path/to/playwright --screenshots /path/to/output

The command checks desktop and phone widths, both themes, chart details, label escaping, range and agent filters, unknown reports, refresh and disconnection. It closes its own browser and server. Inspect the screenshots before accepting the result.

For the live integration, open Harness Performance in an administrator's Home Assistant session. Check actual agent counts and dates against its read-only dashboard API, then the charts, filters, keyboard/touch details and theme. Confirm non-admin and anonymous requests cannot read the API. Leave every entry, run and setting unchanged. Distinguish unavailable metrics from measured zero and retained history from all-time data.

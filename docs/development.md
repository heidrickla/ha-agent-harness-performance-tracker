# Development

Issues and pull requests are welcome on GitHub. Open an issue first for a change that alters a sensor, the gate or the reporter's command line.

## Checks

| Check | Command | Needs |
|---|---|---|
| Lint | `ruff check .` and `ruff format --check .` | ruff 0.15.21 |
| Pure tests | `python -m pytest tests -q --ignore=tests/ha -p no:homeassistant` | pytest |
| Home Assistant tests | `python -m pytest tests/ha -q` | pytest-homeassistant-custom-component, Python 3.14 |
| Types | `python -m mypy custom_components/agent_harness_performance_tracker` | mypy 1.18.2 |
| Offline HACS and hassfest checks | `python tools/validate_local.py` | Python 3.14 |
| Dashboard in a browser | `node tools/verify_dashboard.mjs --python PATH --playwright PACKAGE_PATH --screenshots DIR` | Node, Playwright, Chrome |

## What a connected computer runs

`installer/` in the integration is served as one file, `/api/agent_harness_performance_tracker/connect.pyz`, and runs under the computer's own Python 3.10 or newer with the standard library only. Home Assistant never imports it. `report_run.py` there is the reporter, `__main__.py` connects and disconnects, and the two `bootstrap` scripts fetch and start it. `connect.py` and `connect_views.py` are Home Assistant's side. `tests/ha/test_connect.py` runs the pasted command in a home folder of its own. When you raise `WINDOWS_PYTHON`, take the hash from the release page on python.org.

## Conventions

| Topic | Rule |
|---|---|
| Commits | Conventional Commits: `type(scope): description`, imperative, lowercase, no trailing period. |
| Branches | `main` is the last release and moves only when a release is published. Pull requests target `main`; accepted changes join the next release. |
| Version | `manifest.json`, `const.VERSION` and `pyproject.toml` carry the same version. |
| Screenshots | `docs/images/dashboard.png` and `computers.png` are the panel at 1440 px in the dark theme, fed invented runs through `dashboard.agent_payload` as `tools/dashboard_fixture.py` does, and invented computers. |
| Documentation | Design, build and use only: tables over prose, no version narration. |

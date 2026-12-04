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

## Conventions

| Topic | Rule |
|---|---|
| Commits | Conventional Commits: `type(scope): description`, imperative, lowercase, no trailing period. |
| Branches | `main` is the last release and moves only when a release is published. Pull requests target `main`; accepted changes join the next release. |
| Version | `manifest.json`, `const.VERSION` and `pyproject.toml` carry the same version. |
| Dashboard screenshot | `docs/images/dashboard.png` is the 1280 px dark capture from `tools/verify_dashboard.mjs`, cropped above the fixture banner. |
| Documentation | Design, build and use only: tables over prose, no version narration. |

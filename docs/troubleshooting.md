# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Baseline stays unknown | No version other than the current one has `min_runs` runs yet | Wait, lower the option, or pin a version with `set_baseline`. |
| Gate on right after a harness change | A task the old version solved failed on the new one | Read the `tasks` attribute on Regressed tasks; the aggregate half cannot fire until the new version is confirmed. |
| A new version every session | A selected file changes by itself | `--show-files` twice, compare, and move that file out: use Manual, or report it. |
| Options say no run has reported its files | No run has reported its file selection yet | Finish a piece of work with a verdict line. |
| A finished task posted nothing | The hook failed, or the agent's last message had no verdict line | Read `hook-errors.log` in the ledger directory, then the session's ledger file. |
| The command says it was already used or is too old | Its code works once, for ten minutes | Press Get a new command on the Computers page. |
| Home Assistant refused a program: only the local network | The agent's Local network only option is on and the computer reached Home Assistant from outside | Use Home Assistant's local address on the Computers page, or turn the option off. |
| Runs stop and the hook says 401 | The computer was disconnected on the Computers page | Get a new command and run it there. |
| `--setup` refuses the address | It is not `…/api/webhook/<id>`, or Home Assistant did not answer | Copy the address from the agent's Configure screen. |
| Webhook answers 200 with no body | The id is not registered: the entry is unloaded or the id is wrong | Reload the entry. Home Assistant answers unknown ids that way on purpose. |
| Webhook answers 400 | A field failed validation | The body names the field. |
| Action refused: not loaded | The entry is unloaded | Reload it; the action exists either way. |

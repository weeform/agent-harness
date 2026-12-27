---
model-invocable: false
description: Probe OpenCode model availability and sync profile-level disabled flags. Use for 探测模型 / 更新模型 enable-disable / probe models.
---

# Probe Models (/user:probe-models)

Read the local OpenCode model catalog, send one minimal request per model, and update
`disabled` in profile config from the results. Do not hand-write probe requests and do
not flip models one by one in the TUI.

<!-- agent:dsh -->
This command is OpenCode-only. DSH model routes are chosen in DSH settings (Models) and there is
no local catalog file to probe or rewrite. Report the session's current route when asked, and use
`list_subagent_models` only to inspect the routes you may delegate to. Do not run the probe below
or edit provider configuration from this command.
<!-- /agent -->

Script: `{{ref:scripts/probe-models.mjs}}`

## Run

When the user did not narrow scope, run once with `--apply`: report count in one
sentence first, then the result table; do not ask per-model.

```powershell
node "{{ref:scripts/probe-models.mjs}}" --apply
```

Go-only, or report without touching config:

```powershell
node "{{ref:scripts/probe-models.mjs}}" --apply --provider opencode-go
node "{{ref:scripts/probe-models.mjs}}" --dry-run
```

If the user provided extra args in `$ARGUMENTS`, append them directly to the script command.

Default scope: chat models currently enabled under `opencode` and `opencode-go`,
plus models this workflow disabled earlier that are due for recheck.

All free models (input and output price both 0 in the catalog) are always included,
including other providers' and currently disabled ones. Third-party paid providers are
only added with explicit `--provider` from the user.

Pass `--keep provider/model` for the model the current session is using so a failed
probe does not disable it.

Requests use lowest reasoning level (`none` / `minimal` / `low`) and single-word
prompt `ok`. Timeouts, rate limits, and empty replies never change config.

## Using the results

The script rewrites the local OpenCode `opencode.jsonc` itself (existing fields preserved;
comments rewritten). Do not hand-edit that file for the same sync.

| Result | Action |
|--------|--------|
| `region`: country / region / territory / not available in your country | disable |
| `unsupported`: upstream explicitly does not support the model | disable |
| `ok`, and this workflow disabled it earlier | re-enable |
| any other `ok` | leave alone; do not re-enable old models user disabled by hand |
| `privacy`: training-data switch required | leave alone; tell user to open Console → Settings → Privacy |
| `quota`: usage limit / funds errors | leave alone; retry after reset/top-up |
| `unavailable`: temporary upstream unavailable | leave alone |
| timeout / rate limit / other errors | leave alone |

Only add `--enable-ok` when the user explicitly says to enable everything that works.

No restart needed — OpenCode reloads config on its own.

## Console

Local `disabled` flags are profile-level and take precedence over workspace list.
If current session has `opencode_console` tools, also sync `disable` / `enable`
actions to workspace; otherwise stop at local config.

1. `get_context` — confirm this is the user's own workspace and role is owner/admin.
2. `list_providers` — use only built-in OpenCode `conn_…` provider.
3. `list_models` — match `model_id` against report `consoleModelIDs`.
4. `set_models_enabled` in one call — apply only `disable` / `enable` actions.

Workspace changes may take about a minute to disappear from `/models`.

## Reply

Return one short table: disabled, re-enabled, skipped (privacy / timeout / other).
Successful models are reported as a count only. Never suggest VPN workarounds. Never
print service password or API keys.

# Codex setup

Start the emulator and server as described in the [quick start](../README.md#local-quick-start-on-macos). Review the checked-in [.codex/config.toml](../.codex/config.toml) before trusting this workspace.

```toml
[mcp_servers.firebase_readonly]
url = "http://127.0.0.1:8000/mcp"
bearer_token_env_var = "MCP_API_KEY"
startup_timeout_sec = 30
tool_timeout_sec = 45
```

The installed `codex-cli 0.180.0-alpha.5.1` parsed these values with `codex mcp get firebase_readonly --json` in an isolated configuration directory. This checks configuration parsing only. The [Codex MCP guide](https://developers.openai.com/codex/mcp/) describes transport settings and the [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference) documents the timeout keys.

## Trusted project

Launch the CLI from this repository with only the local bearer key exported. Do not source the entire settings file, paste tokens into a prompt or use a literal secret in shell history.

```sh
export MCP_API_KEY="$(sed -n 's/^MCP_API_KEY=//p' .env)"
test -n "$MCP_API_KEY" && codex mcp list
codex mcp get firebase_readonly
codex
```

Restart any older Codex processes. For an IDE, fully quit it and launch it from an environment that has the variable or use the organization's secret injection facility. Open a new session, run `/mcp` and confirm seven tools. Project settings may require workspace trust. Clear the shell variable after exiting with `unset MCP_API_KEY`.

## Optional per-user registration

Use this in a different workspace or when project configuration is unavailable. Avoid registering a duplicate name in both locations.

```sh
codex mcp add firebase_readonly --url http://127.0.0.1:8000/mcp --bearer-token-env-var MCP_API_KEY
codex mcp list
codex
```

## Acceptance prompts

- Show the approved collections and describe the products schema.
- Find the five most recent active products. Compare their approved prices.
- Count completed orders and sum their total. Show orders created during January 2026 UTC.
- Report when a result has another page, when the collection is unavailable, or when a query would exceed its cap.

For private cloud access use the [gateway path](deployment.md#authenticated-codex-access). Give the client only a short-lived user access token. Never share a Google service account key, ADC files, cursor secrets or the Cloud Run invoker identity with the model.

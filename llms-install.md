# Installing the email-validation.org MCP server

These are the steps for an AI agent (Cline, Cursor or any other MCP client) to set up the email-validation.org MCP
server. It is a remote server: there is nothing to download, build or run locally. The full guide for every client is
https://email-validation.org/docs/mcp/.

## 1. The endpoint

| Region | MCP server URL |
|---|---|
| US (global) | `https://api.email-validation.org/mcp` |
| EU data residency | `https://api-eu.email-validation.org/mcp` |

Transport: Streamable HTTP (stateless). Use the EU endpoint only for an account with EU data residency
(https://email-validation.org/docs/eu-data-residency/). Every request needs an API key or an OAuth sign-in: a request
without either is refused with `401`.

## 2. Authentication

Ask the user which one they want. Never ask them to paste the key into the chat.

- **OAuth sign-in (no key):** if the client supports OAuth 2.1 for remote servers, add the server with only its URL
  (leave out `headers`). The client opens email-validation.org in the browser, the user signs in and allows it. The
  client registers itself with dynamic client registration. A signed-in app has no daily credit cap
  unless you set one when you allow it.
- **API key:** the user creates one in the dashboard: https://email-validation.org/signin/, then **API keys** →
  **Create API key** (https://email-validation.org/docs/authentication/). Name it after the client (for example
  "Cline"), keep **Validate** and **Account**, tick **Bulk** only for bulk jobs, and set a **Daily credit cap**. The
  key is sent on every request as `Authorization: Bearer <your API key>`. A client that cannot set `Authorization`
  can send the key alone in `X-Api-Key`.

## 3. The configuration

### Cline

In Cline, choose **Customize** (the wrench), **MCP**, **Edit Configuration**, and add this to
`cline_mcp_settings.json` under `mcpServers`. Cline needs
`"type": "streamableHttp"` for this server; without it, Cline uses the older SSE transport, which this server does not
offer. Replace `YOUR_API_KEY` with the user's key, or leave out `headers` to sign in with OAuth:

```json
{
  "mcpServers": {
    "email-validation": {
      "type": "streamableHttp",
      "url": "https://api.email-validation.org/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_API_KEY"
      },
      "disabled": false,
      "autoApprove": []
    }
  }
}
```

By default Cline does not ask before a tool runs, and `validate_email` and `create_bulk_job` spend credits. An empty
`autoApprove` does not change that. To be asked before each call, turn off **Use MCP servers** in Cline's auto-approve
menu, and start the Cline CLI with `--auto-approve false`. Tell the user this, and keep the key's daily credit cap.

### Cursor

Add the server to `~/.cursor/mcp.json` (every project) or `.cursor/mcp.json` (one project). Cursor fills in
`${env:EV_API_KEY}` from its environment:

```json
{
  "mcpServers": {
    "email-validation": {
      "url": "https://api.email-validation.org/mcp",
      "headers": {
        "Authorization": "Bearer ${env:EV_API_KEY}"
      }
    }
  }
}
```

To sign in instead of using a key, leave out `headers`: Cursor shows a button to sign in when it connects.

### Any other remote-MCP client

Give it the endpoint URL and the `Authorization` header. Many clients accept this form:

```json
{
  "mcpServers": {
    "email-validation": {
      "type": "http",
      "url": "https://api.email-validation.org/mcp",
      "headers": {
        "Authorization": "Bearer ${EV_API_KEY}"
      }
    }
  }
}
```

For EU data residency, use `https://api-eu.email-validation.org/mcp` as the `url` in any of these.

## 4. The tools

The server offers seven tools:

| Tool | What it does | Cost |
|---|---|---|
| `validate_email` | Checks one address: status, reason and recommended action | 1 credit; `unknown` results are free |
| `get_credits` | The account's credit balance | Free |
| `create_bulk_job` | Checks a list of up to 10,000 addresses as one job | 1 credit per unique address that needs a check |
| `get_bulk_job` | A job's state; a completed job comes with its dashboard page, where the person downloads the results CSV | Free |
| `start_bulk_job` | Starts a job that waits for your approval | Spends the job's credits |
| `cancel_bulk_job` | Cancels a job that has not finished | Free |
| `suggest_typo_fix` | A likely fix for a mistyped domain; checks nothing | Free |

Every check returns one of five statuses: `valid`, `invalid`, `catch_all`, `unknown` or `disposable`.

## 5. Test it (free)

Addresses on `sandbox.email-validation.org` return a fixed answer and never use a credit
(https://email-validation.org/docs/test-addresses/). After connecting, check that the server lists seven tools, then
call `validate_email` with `accepted@sandbox.email-validation.org`. The answer starts with:

```text
accepted@sandbox.email-validation.org is valid (accepted: Mailbox accepts mail). Recommended action: send. free (no credit used).
```

`no_mailbox@sandbox.email-validation.org` returns `invalid`. From a terminal, this request lists the tools:

```bash
printf 'Authorization: Bearer %s\n' "$EV_API_KEY" | curl https://api.email-validation.org/mcp \
  -H @- \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "MCP-Protocol-Version: 2025-06-18" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

## Troubleshooting

- `401`: no key was sent, or the key is wrong, revoked or expired. The client may offer the OAuth sign-in instead.
- `400` with "Malformed Authorization header": the value must be `Bearer ` (with the space) followed by the key. An
  empty `EV_API_KEY` gives a `400` that says "no API key after Bearer".
- The client shows no tools: check that the server is enabled in the client's MCP settings and, in Cline, that
  `type` is `streamableHttp`.
- More: https://email-validation.org/docs/mcp/#troubleshooting

# email-validation.org plugin for Claude

Validate email addresses and whole lists from Claude with the [email-validation.org](https://email-validation.org/)
API. The plugin adds these in one install:

- **The `email-validation` MCP server** (`https://api.email-validation.org/mcp`) with seven tools: `validate_email`
  (one address), `get_credits` (your balance), `create_bulk_job`, `get_bulk_job`, `start_bulk_job` and
  `cancel_bulk_job` (a list of up to 10,000 addresses), and `suggest_typo_fix` (a likely fix for a mistyped domain; free,
  checks nothing).
- **The `clean-email-list` skill**, for a CSV or XLSX file on your computer: type
  `/email-validation:clean-email-list contacts.csv`. It shows the cost, starts only after your yes, and writes the clean
  rows, the ones to look at, the unknown ones and the removed ones as new files beside the original.
- **The `add-email-checks` skill**, for your own app: type `/email-validation:add-email-checks`. It finds the sign-up on your
  server, shows its plan, adds the check after your yes, and tests it for free on your own computer.
- **The `move-email-checks` skill**, for an app that uses another verification service: type
  `/email-validation:move-email-checks`. It finds the calls, proposes each change, and tests the result for free.
- **Four skills for lists**, each with the cost first: `check-users-table` (how many addresses in a users table are dead, from a
  sample), `check-before-sending` (the recipients of a mail before another tool sends it), `read-bounce-logs` (a mail log
  becomes a list to check again) and `clean-up-crm` (our result beside each contact). Guide:
  https://email-validation.org/docs/guides/assistant-list-skills/
- **Five skills for developers and support**, all free: `set-up-webhooks` (a handler, tested with signed events), `test-sign-up-form`
  (unit and browser tests), `explain-a-result` (what a result means, in plain words), `find-wasted-checks` (one address, one
  check) and `review-email-code` (lost plus tags, changed capitals, refused international domains). Guide:
  https://email-validation.org/docs/guides/assistant-developer-skills/
- **The `validate-email-list` skill**, which tells Claude how to check a whole list (a CSV file, a text file or pasted
  addresses): show the cost first, start only after your yes, then sort the results into keep, review and remove.

Every check returns one of five statuses: `valid`, `invalid`, `catch_all`, `unknown` or `disposable`, with a reason
and a suggested action.

## Install in Claude Code

```
/plugin marketplace add email-validation-dev/email-validation-claude
/plugin install email-validation@email-validation
```

This repository holds two plugin folders for Claude:

- **`plugin/`, the `email-validation` plugin** (this one, installed by the commands above): for Claude Code, with an
  API key from the `EV_API_KEY` environment variable (a daily credit cap of your choice) and the skill's script for
  list files on your computer.
- **`directory/`, the `email-validation-lists` plugin, "Email Validation (bulk list skill)"**: the variant for
  Claude's plugin directory (claude.ai, Cowork, Claude Desktop and Claude Code). It holds no code and no key: the
  skill uses the MCP tools only, and you connect the server by signing in to your email-validation.org account
  (OAuth). See `directory/README.md`.

Install one of the two, not both: each adds the same `email-validation` server.

`cursor/` is a plugin for Cursor, and `gemini-extension.json` makes this repository an extension of Gemini CLI, which
asks for your API key (`EV_API_KEY`) when you install it.

## Before you start

1. Sign in or create an account at https://email-validation.org/signin/, then create an API key under **API keys**
   (https://email-validation.org/docs/authentication/). Give it the **Bulk** permission to check lists.
2. Set the key as the environment variable `EV_API_KEY` where Claude Code runs, for example in your shell profile:
   `export EV_API_KEY="your key"`. The plugin never asks for the key in the chat and never writes it to a file.

Try it for free with the test addresses on `sandbox.email-validation.org`
(https://email-validation.org/docs/test-addresses/): they always give the same answer and use no credits.
For example: "Check accepted@sandbox.email-validation.org and no_mailbox@sandbox.email-validation.org."

## Other MCP clients (Cline, Cursor, any remote-MCP client)

The MCP server is remote, so any client that supports remote (Streamable HTTP) servers can use it without this
plugin. Step-by-step setup for an AI agent is in `llms-install.md` at the root of this repository.

- **Endpoint:** `https://api.email-validation.org/mcp`, or `https://api-eu.email-validation.org/mcp` for EU data
  residency (https://email-validation.org/docs/eu-data-residency/).
- **Sign-in:** in a client that supports OAuth, add the server with only its URL and sign in in your browser. Or
  send an API key (created under **API keys** → **Create API key**) as `Authorization: Bearer <your API key>`.
- **Tools:** `validate_email`, `get_credits`, `create_bulk_job`, `get_bulk_job`, `start_bulk_job`,
  `cancel_bulk_job` and `suggest_typo_fix`.
- **Test:** ask it to validate `accepted@sandbox.email-validation.org` (`valid`, no credit used).

Cline (`cline_mcp_settings.json`, opened with **Customize**, **MCP**, **Edit Configuration**; leave out `headers` to sign in):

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

Cursor (`~/.cursor/mcp.json`; leave out `headers` to sign in):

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

Every client: https://email-validation.org/docs/mcp/#connect

## What it sends, and where

- The MCP server's tools send the addresses you ask Claude to check, and your API key in the `Authorization` header,
  to `https://api.email-validation.org/mcp`.
- The skill's script (`skills/validate-email-list/scripts/validate_list.py`, Python 3.11 or later, standard library only)
  reads the list file you name on your computer, uploads it to `https://api.email-validation.org/v1/bulk` (or
  `https://api-eu.email-validation.org/v1/bulk` with `--eu`, where the list is stored and checked in the EU), starts
  the check only after your yes, and downloads the results to a CSV file on your computer. It reads the key from
  `EV_API_KEY`, sends it only to those two hosts and follows no redirects.
- The script of `clean-email-list` does the same with the addresses of the list alone, without its other columns. It keeps
  `contacts.csv.email-check.json` beside the list, without any address or key, so that no list is paid for twice. Set
  `EV_REGION` to `eu` or `us`; without it Claude asks first where the list may be checked.
- The skills `add-email-checks` and `move-email-checks` send nothing. The code they add sends each new address from your server to our API, with your key.
- `check-before-sending` sends the recipients to our API, after your yes, and keeps `~/.email-validation/recipients.json` with
  checksums of the addresses, so that no recipient is paid for twice. The other three send nothing themselves:
  `clean-email-list` checks their lists.
- The five for developers and support send nothing to us. Their tests run against a stand-in on your own computer.
- With the MCP tools instead of a script, Claude itself reads every address of the list, so Anthropic receives them.
- Nothing else: no other host, no analytics.

How email-validation.org handles the addresses you check is described in the privacy policy:
https://email-validation.org/legal/privacy/

## Cost

One credit per unique address that needs a check. Duplicates, malformed addresses and test addresses are free, and
credits for `unknown` results come back when a list finishes. Prices: https://email-validation.org/pricing/

## Help

- MCP server and tools: https://email-validation.org/docs/mcp/
- Bulk lists and the results file: https://email-validation.org/docs/bulk/
- Support: support@email-validation.org

## License

MIT, see `LICENSE`.

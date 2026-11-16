# email-validation.org plugin for Claude

Validate email addresses and whole lists from Claude with the [email-validation.org](https://email-validation.org/)
API. The plugin adds two things in one install:

- **The `email-validation` MCP server** (`https://api.email-validation.org/mcp`) with four tools: `validate_email`
  (one address), `get_credits` (your balance), `create_bulk_job` and `get_bulk_job` (a list of up to 10,000 addresses).
- **The `validate-email-list` skill**, which tells Claude how to check a whole list (a CSV file, a text file or pasted
  addresses): show the cost first, start only after your yes, then sort the results into keep, review and remove.

Every check returns one of five statuses: `valid`, `invalid`, `catch_all`, `unknown` or `disposable`, with a reason
and a suggested action.

## Install in Claude Code

```
/plugin marketplace add email-validation-dev/email-validation-claude
/plugin install email-validation@email-validation
```

## Before you start

1. Sign in or create an account at https://email-validation.org/signin/, then create an API key under **API keys**
   (https://email-validation.org/docs/authentication/). Give it the **Bulk** permission to check lists.
2. Set the key as the environment variable `EV_API_KEY` where Claude Code runs, for example in your shell profile:
   `export EV_API_KEY="your key"`. The plugin never asks for the key in the chat and never writes it to a file.

Try it for free with the test addresses on `sandbox.email-validation.org`
(https://email-validation.org/docs/test-addresses/): they always give the same answer and use no credits.
For example: "Check accepted@sandbox.email-validation.org and no_mailbox@sandbox.email-validation.org."

## What it sends, and where

- The MCP server's tools send the addresses you ask Claude to check, and your API key in the `Authorization` header,
  to `https://api.email-validation.org/mcp`.
- The skill's script (`skills/validate-email-list/scripts/validate_list.py`, Python 3.8+, standard library only)
  reads the list file you name on your computer, uploads it to `https://api.email-validation.org/v1/bulk` (or
  `https://api-eu.email-validation.org/v1/bulk` with `--eu`, where the list is stored and checked in the EU), starts
  the check only after your yes, and downloads the results to a CSV file on your computer. It reads the key from
  `EV_API_KEY`, sends it only to those two hosts and follows no redirects.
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

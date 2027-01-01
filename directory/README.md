# Email Validation (bulk list skill)

Check whole email lists from Claude with [email-validation.org](https://email-validation.org/). This plugin adds two
things in one install:

- **The `validate-email-list` skill**, which tells Claude how to check a list (a CSV file, a text file or pasted
  addresses): show the cost first, start only after your yes, wait for the job, then report how many addresses to
  keep, review and remove, with the dashboard page that has the per-address results.
- **The `email-validation` MCP server** (`https://api.email-validation.org/mcp`) with seven tools: `validate_email`
  (one address), `get_credits` (your balance), `create_bulk_job`, `get_bulk_job`, `start_bulk_job` and
  `cancel_bulk_job` (a list of up to 10,000 addresses), and `suggest_typo_fix` (a likely fix for a mistyped domain; free,
  checks nothing).

Every check returns one of five statuses: `valid`, `invalid`, `catch_all`, `unknown` or `disposable`, with a reason
and a suggested action.

## Use it

1. Add the plugin from Claude's plugin directory.
2. Connect the `email-validation` server when Claude asks (on claude.ai and in Cowork: under **Connectors** on the
   plugin's page). You sign in at email-validation.org, check the permissions the app asks for and allow it. There is
   no API key to create or paste. On Team and Enterprise plans an admin adds the connector for the organization
   first, and each member then connects with their own email-validation.org account.
3. Ask, for example: "Validate the addresses in contacts.csv" or "Check accepted@sandbox.email-validation.org and
   no_mailbox@sandbox.email-validation.org." Addresses on `sandbox.email-validation.org` are free test addresses
   (https://email-validation.org/docs/test-addresses/).

A signed-in app has no daily credit cap unless you set one when you allow it: without one it can spend up to your
balance, so keep tool confirmations on. Claude shows the cost of a list and asks before it starts one. Disconnect the
app at any time under **API keys** → **Connected apps** in the email-validation.org dashboard.

Accounts with EU-only processing connect to `https://api-eu.email-validation.org/mcp` instead, as a custom connector
(https://email-validation.org/docs/eu-data-residency/).

## What it sends, and where

- The plugin holds no code: only this skill's instructions and the server's address. Nothing runs on your computer.
- The MCP tools send the addresses you ask Claude to check to `https://api.email-validation.org/mcp`, with the
  sign-in token Claude received when you connected. The sign-in itself happens on `https://email-validation.org`.
- A finished list comes back as counts and the address of its page in the email-validation.org dashboard, where you
  sign in and download the results.
- Nothing else: no other host, no analytics.

How email-validation.org handles the addresses you check is described in the privacy policy:
https://email-validation.org/legal/privacy/

## Cost

One credit per unique address that needs a check. Duplicates, malformed addresses and test addresses are free, and
credits for `unknown` results come back when a list finishes. Prices: https://email-validation.org/pricing/

## Claude Code with an API key

This plugin signs in. To use an API key with a daily credit cap in Claude Code instead, install the plugin from its
GitHub repository, `email-validation-dev/email-validation-claude` (the `email-validation` plugin in the `plugin/`
folder): https://email-validation.org/docs/mcp/#claude-code

## Help

- MCP server and tools: https://email-validation.org/docs/mcp/
- Bulk lists and the results file: https://email-validation.org/docs/bulk/
- Support: support@email-validation.org

## License

MIT, see `LICENSE`.

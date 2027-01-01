# Email Validation for Cursor

Helps you add an email address check to **your own project, on your own server**, with
[email-validation.org](https://email-validation.org/). A mistyped or dead address is stopped at sign-up; everyone else gets
through, also when our service does not answer.

| What | When Cursor uses it |
|---|---|
| Skill `add-email-validation` | You type `/add-email-validation`, or you ask for an email check |
| Rule `email-validation` | Code that calls email-validation.org is written or changed |

## Use it

1. Save your work in version control first: Cursor changes files without asking.
2. In the chat, type `/add-email-validation` and say where, for example "to our sign-up form".
3. Read the change. Make an API key at https://email-validation.org/app/api-keys/ with **Validate addresses** alone and a
   **daily credit cap**, and put it into your server's environment as `EV_API_KEY`. Never paste it into the chat. Only if
   your project checks whole lists, such as an import, does the key need **Bulk lists** too.

A check of a real address uses one credit; `unknown` results, errors and test addresses are free. Prices:
https://email-validation.org/pricing/

## What it sends

The plugin sends nothing, to us or to anyone. It is text for the agent: it has no code that runs, no hook, no MCP server
and no key. What you write in the chat and the code Cursor reads for it go to Cursor and its AI providers, as in every
chat.

The code you add sends the address to `https://api.email-validation.org` (or `https://api-eu.email-validation.org`) from your
server, with your key. Privacy: https://email-validation.org/legal/privacy/

## Optional: checks in the chat

Our MCP server lets the agent check addresses itself. It is not in this plugin: you switch it on yourself, and it can
spend credits. Read first when Cursor asks and when it does not: https://email-validation.org/docs/guides/cursor/#mcp

## Take it out

Remove the plugin in Cursor under **Customize**, or delete its folder. Your project stays as it is. To take the check out
of your project: https://email-validation.org/docs/guides/cursor/#remove

## Help

support@email-validation.org. Licence: MIT, see `LICENSE`.

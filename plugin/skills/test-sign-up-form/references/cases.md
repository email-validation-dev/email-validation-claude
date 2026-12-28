# What each address should do

The stand-in, and our API for free, answer these addresses always in the same way. "Goes on" is our advice for a sign-up; the app's own rule
wins when the developer says so.

| Address | `status` | `action` | The form |
|---|---|---|---|
| `accepted@sandbox.email-validation.org` | `valid` | `send` | goes on |
| `alias@sandbox.email-validation.org` | `valid` | `send` | goes on |
| `normalized@sandbox.email-validation.org` | `valid` | `send` | goes on |
| `low_engagement@sandbox.email-validation.org` | `valid` | `send_with_caution` | goes on; mark the address if you like |
| `high_engagement@sandbox.email-validation.org` | `valid` | `send` | goes on |
| `trusted_catch_all@sandbox.email-validation.org` | `valid` | `send` | goes on |
| `ai_agent@sandbox.email-validation.org` | `valid` | `send_with_caution` | goes on; mark the address if you like |
| `role_account@sandbox.email-validation.org` | `valid` | `send_with_caution` | goes on; mark the address if you like |
| `abuse_linked@sandbox.email-validation.org` | `valid` | `remove` | stops and asks for another address |
| `suppressed@sandbox.email-validation.org` | `valid` | `remove` | stops and asks for another address |
| `trap_pattern@sandbox.email-validation.org` | `valid` | `remove` | stops and asks for another address |
| `spamtrap@sandbox.email-validation.org` | `valid` | `remove` | stops and asks for another address |
| `complainer@sandbox.email-validation.org` | `valid` | `remove` | stops and asks for another address |
| `no_mailbox@sandbox.email-validation.org` | `invalid` | `remove` | stops and asks for another address |
| `no_inbound_mail@sandbox.email-validation.org` | `invalid` | `remove` | stops and asks for another address |
| `invalid_syntax@sandbox.email-validation.org` | `invalid` | `remove` | stops and asks for another address |
| `likely_typo@sandbox.email-validation.org` | `invalid` | `remove` | stops and asks for another address; offers the suggestion in `did_you_mean` |
| `no_dns@sandbox.email-validation.org` | `invalid` | `remove` | stops and asks for another address |
| `mailbox_full@sandbox.email-validation.org` | `invalid` | `remove` | stops and asks for another address |
| `unroutable@sandbox.email-validation.org` | `invalid` | `remove` | stops and asks for another address |
| `unspecified@sandbox.email-validation.org` | `invalid` | `remove` | stops and asks for another address |
| `catch_all@sandbox.email-validation.org` | `catch_all` | `send_with_caution` | goes on; mark the address if you like |
| `role_catch_all@sandbox.email-validation.org` | `catch_all` | `send_with_caution` | goes on; mark the address if you like |
| `forwarding_domain@sandbox.email-validation.org` | `catch_all` | `send_with_caution` | goes on; mark the address if you like |
| `disposable@sandbox.email-validation.org` | `disposable` | `remove` | stops and asks for another address |
| `server_unavailable@sandbox.email-validation.org` | `unknown` | `retry_later` | goes on; store the address as not checked |
| `temporary_error@sandbox.email-validation.org` | `unknown` | `retry_later` | goes on; store the address as not checked |
| `greylisted@sandbox.email-validation.org` | `unknown` | `retry_later` | goes on; store the address as not checked |
| `anti_spam_block@sandbox.email-validation.org` | `unknown` | `retry_later` | goes on; store the address as not checked |
| `timeout@sandbox.email-validation.org` | `unknown` | `retry_later` | goes on; store the address as not checked |
| `internal_error@sandbox.email-validation.org` | `unknown` | `retry_later` | goes on; store the address as not checked |

And without a check: an empty field, `no at sign`, and `two@@example.com` are for the form's own first look, before any check.

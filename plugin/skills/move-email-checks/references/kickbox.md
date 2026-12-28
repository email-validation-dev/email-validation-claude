# Kickbox: its words and ours

From its own public documentation, read 2026-12-23:

- README of the kickbox-node library: https://github.com/kickboxio/kickbox-node/blob/master/README.md
- README of the kickbox-php library: https://github.com/kickboxio/kickbox-php/blob/master/README.md
- README of the kickbox-python library: https://github.com/kickboxio/kickbox-python/blob/master/README.md
- README of the kickbox-ruby library: https://github.com/kickboxio/kickbox-ruby/blob/master/README.md
- Source of the kickbox-php library (the address of their API): https://github.com/kickboxio/kickbox-php/blob/master/lib/Kickbox/HttpClient/HttpClient.php

Kickbox is a trademark of the company behind it. email-validation.org is not affiliated with or endorsed by Kickbox.

## The call

- Before: their library: `kickbox.verify(address)`, with a `timeout` in milliseconds.
- After: `POST https://api.email-validation.org/v1/validate` with the key in the `Authorization` header, see `http.md`.

## Fields

| Theirs | Ours | What to change |
|---|---|---|
| `result` | `status`, and decide by `action` | See the words below. `risky` has no counterpart: look at `disposable` and the accept-all flag below. |
| `reason` | `reason` | Other words. Do not compare them with ours. |
| `disposable` | `disposable` |  |
| `role` | `role_account` |  |
| `free` | `free_email` |  |
| the accept-all flag (its two words with an underscore between them) | `catch_all_domain` |  |
| `did_you_mean` | `did_you_mean` | Both are `null` without a suggestion. |
| `user`, `domain` | `account`, `domain` |  |
| `sendex` | no counterpart | A score. Take out what depends on it, or ask the developer for a rule with `action`. |
| `success` | no counterpart | Test our HTTP status instead: 200 is a result. |
| `X-Kickbox-Balance` | `X-Credits-Remaining` | A response header on both sides. |

## Words

`result`:

| Theirs | Our `status` | Note |
|---|---|---|
| `deliverable` | `valid` |  |
| `undeliverable` | `invalid` |  |
| `risky` | — | disposable when `disposable` is true, catch_all when the accept-all flag is true; otherwise a person decides |
| `unknown` | `unknown` |  |

`reason`:

| Theirs | Our `status` | Note |
|---|---|---|
| `invalid_email` | `invalid` |  |
| `invalid_domain` | `invalid` |  |
| `rejected_email` | `invalid` |  |
| `accepted_email` | `valid` |  |
| `low_quality` | — |  |
| `low_deliverability` | — |  |
| `no_connect` | `unknown` |  |
| `timeout` | `unknown` |  |
| `invalid_smtp` | `unknown` |  |
| `unavailable_smtp` | `unknown` |  |
| `unexpected_error` | `unknown` |  |

`—` means: no counterpart, a person decides. A word that is not here has no counterpart either.

## Look out for

- Their `timeout` is in milliseconds, ours in seconds (5 to 15).

# Bouncer: its words and ours

From its own public documentation, read 2026-12-23:

- Verify email: https://docs.usebouncer.com/api-reference/real-time/verify-email
- Terminology: https://docs.usebouncer.com/terminology

Bouncer is a trademark of the company behind it. email-validation.org is not affiliated with or endorsed by Bouncer.

## The call

- Before: `GET https://api.usebouncer.com/v1.1/email/verify` with `email` in the web address and the key in the header `x-api-key`.
- After: `POST https://api.email-validation.org/v1/validate` with the key in the `Authorization` header, see `http.md`.

## Fields

| Theirs | Ours | What to change |
|---|---|---|
| `status` | `status`, and decide by `action` | The same field name with other words, see below. |
| `reason` | `reason` | Other words. Do not compare them with ours. |
| `domain.disposable` | `disposable` | Theirs is `yes`, `no` or `unknown`; ours is `true`, `false` or `null`. |
| `domain.acceptAll` | `catch_all_domain` | The same difference. |
| `domain.free` | `free_email` | The same difference. |
| `account.role` | `role_account` | The same difference. |
| `account.fullMailbox` | `reason: mailbox_full` | With us the status is then `invalid`. It can take mail again: hold the address, do not remove it, and check it again when it is next needed, 24 hours later at the earliest. |
| `didYouMean` | `did_you_mean` | Theirs is missing without a suggestion, ours is `null`. |
| `score`, `toxic`, `toxicity` | no counterpart | Take out what depends on them, or ask the developer for a rule with `action`. |
| `provider`, `dns.record` | `smtp_provider`, `mx_record` |  |
| `retryAfter` | `action: retry_later` | Theirs is a time. Check an `unknown` address again later. |

## Words

`status`:

| Theirs | Our `status` | Note |
|---|---|---|
| `deliverable` | `valid` |  |
| `risky` | — | disposable when `domain.disposable` is yes, catch_all when `domain.acceptAll` is yes; otherwise a person decides |
| `undeliverable` | `invalid` |  |
| `unknown` | `unknown` |  |

`reason`:

| Theirs | Our `status` | Note |
|---|---|---|
| `accepted_email` | `valid` |  |
| `low_deliverability` | — |  |
| `low_quality` | — |  |
| `invalid_email` | `invalid` |  |
| `invalid_domain` | `invalid` |  |
| `rejected_email` | `invalid` |  |
| `dns_error` | `unknown` |  |
| `unavailable_smtp` | `unknown` |  |
| `unsupported` | `unknown` |  |
| `timeout` | `unknown` |  |
| `unknown` | `unknown` |  |

`—` means: no counterpart, a person decides. A word that is not here has no counterpart either.

## Look out for

- The text `"no"` is true in most languages. Code that tests `if (domain.disposable)` was wrong before; with our `true` and `false` it is right.

# NeverBounce: its words and ours

From its own public documentation, read 2026-12-23:

- Single: check: https://developers.neverbounce.com/reference/single-check
- Verifying an email: https://developers.neverbounce.com/docs/verifying-an-email
- Error handling: https://developers.neverbounce.com/reference/error-handling
- README of the composer library: https://github.com/NeverBounce/NeverBounceApi-PHP/blob/master/README.md
- README of the NuGet library: https://github.com/NeverBounce/NeverBounceApi-DotNet/blob/master/README.md
- README of the Go library: https://github.com/NeverBounce/NeverBounceApi-Go/blob/master/README.md

NeverBounce is a trademark of the company behind it. email-validation.org is not affiliated with or endorsed by NeverBounce.

## The call

- Before: `GET https://api.neverbounce.com/v4.2/single/check` with `key` and `email` in the web address.
- After: `POST https://api.email-validation.org/v1/validate` with the key in the `Authorization` header, see `http.md`.

## Fields

| Theirs | Ours | What to change |
|---|---|---|
| `status: success` | no counterpart | Theirs says that the request worked. Test our HTTP status instead: 200 is a result. |
| `result` | `status`, and decide by `action` | See the words below. |
| `flags` with `disposable_email` | `disposable` | A field of its own. It can be `true` beside `invalid` and `unknown`. |
| `flags` with `role_account` | `role_account` |  |
| `flags` with `free_email_host` | `free_email` |  |
| `flags` with `accepts_all` | `catch_all_domain` |  |
| `suggested_correction` | `did_you_mean` | Theirs is an empty text without a suggestion, ours is `null`. |
| `execution_time`, `retry_token` | no counterpart | Remove them. |

## Words

`result`:

| Theirs | Our `status` | Note |
|---|---|---|
| `valid` | `valid` |  |
| `invalid` | `invalid` |  |
| `disposable` | `disposable` |  |
| `catchall` | `catch_all` |  |
| `unknown` | `unknown` |  |

`—` means: no counterpart, a person decides. A word that is not here has no counterpart either.

## Look out for

- Their errors come as `status: auth_failure`, `temp_unavail`, `throttle_triggered` or `general_failure` in the body. With us they are HTTP codes: 401, 503, 429 and so on.
- Their guide lets `catchall` and `unknown` pass on a form. Keep the person in, but do not store such an address as confirmed.

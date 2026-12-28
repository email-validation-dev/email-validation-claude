# DeBounce: its words and ours

From its own public documentation, read 2026-12-23:

- Single Email Validation: https://developers.debounce.com/api-reference/endpoint/single-validation
- Result Codes: https://help.debounce.com/understanding-results/result-codes/
- API Responses: https://developers.debounce.com/api-concepts/responses

DeBounce is a trademark of the company behind it. email-validation.org is not affiliated with or endorsed by DeBounce.

## The call

- Before: `GET https://api.debounce.io/v1/` with `api` (the key) and `email` in the web address.
- After: `POST https://api.email-validation.org/v1/validate` with the key in the `Authorization` header, see `http.md`.

## Fields

| Theirs | Ours | What to change |
|---|---|---|
| `success: "1"` | no counterpart | Test our HTTP status instead: 200 is a result. |
| `debounce.code` | `status`, and decide by `action` | A text with a number. Read it before `result`: it says more. |
| `debounce.result`, `debounce.reason` | `status`, `reason` | `reason` can hold two words, such as `Bounce, Role`. |
| `debounce.send_transactional` | no counterpart | `1` does not mean that the mailbox exists: their guide counts accept-all and unknown addresses as good enough for a sign-up. Use `action`. |
| `debounce.role` | `role_account` | Theirs is a text, `"true"` or `"false"`. |
| `debounce.free_email` | `free_email` | The same. |
| `debounce.did_you_mean` | `did_you_mean` | Theirs is an empty text without a suggestion, ours is `null`. |
| `balance` | `X-Credits-Remaining` | With us a response header. |

## Words

`code`:

| Theirs | Our `status` | Note |
|---|---|---|
| `1` | `invalid` | Syntax |
| `2` | `valid`, action `remove` | Spam Trap: with us `valid`, with the reason `spamtrap` and the action `remove` |
| `3` | `disposable` | Disposable |
| `4` | `catch_all` | Accept-All |
| `5` | `valid` | Deliverable |
| `6` | `invalid` | Invalid |
| `7` | `unknown` | Unknown |

`result`:

| Theirs | Our `status` | Note |
|---|---|---|
| `Safe to Send` | `valid` |  |
| `Invalid` | `invalid` |  |
| `Risky` | — | read `code`; without it a person decides |
| `Unknown` | `unknown` |  |

`—` means: no counterpart, a person decides. A word that is not here has no counterpart either.

## Look out for

- The text `"0"` is true in some languages. Compare it, never test it alone.
- Code 8 (role) does not come from their API: they give `role` instead.

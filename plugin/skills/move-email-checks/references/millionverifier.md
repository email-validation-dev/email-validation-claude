# MillionVerifier: its words and ours

From its own public documentation, read 2026-12-23:

- MillionVerifier API (3.1.0), with its OpenAPI file: https://developer.millionverifier.com/

MillionVerifier is a trademark of the company behind it. email-validation.org is not affiliated with or endorsed by MillionVerifier.

## The call

- Before: `GET https://api.millionverifier.com/api/v3` with `api` (the key) and `email` in the web address.
- After: `POST https://api.email-validation.org/v1/validate` with the key in the `Authorization` header, see `http.md`.

## Fields

| Theirs | Ours | What to change |
|---|---|---|
| `result`, `resultcode` | `status`, and decide by `action` | See the words below. |
| `quality` | no counterpart | Their page lists `good`, `bad` and `risky` without saying what they mean. Do not decide by it. |
| `subresult` | no counterpart | Their page lists the words without a meaning. Our `reason` says why. |
| `free` | `free_email` |  |
| `role` | `role_account` |  |
| `didyoumean` | `did_you_mean` | Ours is `null` without a suggestion. |
| `credits` | `X-Credits-Remaining` | With us a response header. |
| `error` | the HTTP status and `error.code` |  |
| `executiontime`, `livemode` | no counterpart | Remove them. Our free test addresses are on `sandbox.email-validation.org`. |

## Words

`result`:

| Theirs | Our `status` | Note |
|---|---|---|
| `ok` | `valid` |  |
| `catch_all` | `catch_all` |  |
| `unknown` | `unknown` |  |
| `error` | `unknown` |  |
| `disposable` | `disposable` |  |
| `invalid` | `invalid` |  |

`resultcode`:

| Theirs | Our `status` | Note |
|---|---|---|
| `1` | `valid` |  |
| `2` | `catch_all` |  |
| `3` | `unknown` |  |
| `4` | `unknown` |  |
| `5` | `disposable` |  |
| `6` | `invalid` |  |

`—` means: no counterpart, a person decides. A word that is not here has no counterpart either.

## Look out for

- `result: error` is a result of theirs. With us an error has an HTTP error code and no result.

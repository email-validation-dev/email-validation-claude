# Sign-up table and acceptance criteria

| Our answer | `ok` | `checked` | What the app does |
|---|---|---|---|
| `send` | yes | yes | Goes on. |
| `send_with_caution` | yes | yes | Goes on. A team address, or a domain that takes every address. |
| `remove` | **no** | yes | Asks for another address and makes no account, also when `status` is `valid`. Dead, mistyped and throwaway addresses, spam traps, frequent complainers, do-not-contact lists, a full mailbox. |
| `retry_later` | yes | no | Goes on (`status` is `unknown`). The address may be checked again later. |
| an error, no answer, no key | yes | no | Goes on. |

## Acceptance criteria

`scripts/acceptance.py` checks each of them.

1. **Given** an address with the action `remove`, **when** a person signs up, **then** no account is made and the form asks for
   another address. This holds for `spamtrap` and `complainer` too, whose status is `valid`.
2. **Given** a team address or a domain that takes every address, **then** the person gets in.
3. **Given** an answer `unknown`, **then** the person gets in and the address is kept as not checked.
4. **Given** a trouble that passes (a time limit, a lost connection, HTTP 429, 500 or 503, an answer that is broken or no result), **then** the person
   gets in, and the same address is not refused afterwards either.
5. **Given** a trouble the developer has to mend (no key, a wrong key, no credits, a wrong or an empty region), **then** the person gets in
   and the log says so, without the address and without the key.
6. **Given** any address, **then** the app asks at most once, with a POST and the key in the `Authorization` header, never with
   the address or the key in a web address, and follows no redirect.

## If the project wants another rule

`send_with_caution` can be refused, for example where team addresses are not allowed. That is the developer's choice: ask, and
write it into the project as their rule. Never refuse `retry_later` or an error: these say nothing about the person.

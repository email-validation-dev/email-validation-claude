---
name: add-email-validation
description: Add an email-validation.org check to the server side of the developer's own project, for example to a sign-up form, a checkout, a contact form or an import. Use when the developer asks to check, verify or validate that email addresses can receive mail.
---

# Add an email check on the server

You change the developer's own code. You need no network, no API key and no account for that: send no code, file or
address anywhere, and call no API yourself.

## 1. Find the place

- Find the server code that receives the address: the route, action or job, not the form in the browser. If there is
  more than one, ask which ones to change.
- No server code at all (a static page, or only an app)? Stop and say so. Never put the secret key there. For a web page
  there is a script with a key of its own kind: https://email-validation.org/docs/form-guard/

## 2. The key

- The code reads `EV_API_KEY` from the environment, on the server. Never give it a name the build puts into browser code,
  such as `NEXT_PUBLIC_…`, `VITE_…`, `PUBLIC_…`, `REACT_APP_…` or `EXPO_PUBLIC_…`.
- Tell the developer to make the key at https://email-validation.org/app/api-keys/ with the permission **Validate
  addresses** alone and a **daily credit cap**, and to put it into the environment themselves. Only code that checks whole
  lists (section 6) needs **Bulk lists** too: without it every upload is refused with HTTP 403.
- Never ask for the key in the chat. Do not open `.env` or print the environment. Add an empty `EV_API_KEY=` to
  `.env.example` if the project has one, and check that `.gitignore` lists `.env`.

## 3. The check

Write it in the project's language with the HTTP client it already has. Add no package unless the developer asks; the
official ones are listed at https://email-validation.org/docs/sdks/, and a form needs their automatic retries off.

```js
// Server only: it reads the secret key. Never import this file from code that runs in the browser.
export async function checkEmail(email) {
  const notChecked = (why) => {
    console.error(`Email check skipped: ${why}`); // never the address, never the key
    return { ok: true, checked: false };
  };
  const key = process.env.EV_API_KEY;
  if (!key) return notChecked('EV_API_KEY is not set');
  let answer;
  try {
    const res = await fetch('https://api.email-validation.org/v1/validate', {
      method: 'POST',
      redirect: 'manual', // the key never follows a redirect to another host
      headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, timeout: 6 }),
      signal: AbortSignal.timeout(10_000),
    });
    if (!res.ok) return notChecked(`HTTP ${res.status}`); // 3xx, 401, 402, 429, 503 …
    answer = await res.json();
  } catch (error) {
    return notChecked(error?.name ?? 'no answer'); // no second try: the first may have been charged
  }
  const { status, reason, action, did_you_mean: suggestion, processed_at: checkedAt } = answer ?? {};
  if (action === 'remove') return { ok: false, checked: true, status, reason, action, checkedAt, suggestion };
  const checked = action === 'send' || action === 'send_with_caution';
  return { ok: true, checked, status, reason, action, checkedAt };
}
```

An account that processes data in the EU only uses `https://api-eu.email-validation.org` instead, with the same key. Ask
the developer if you do not know.

## 4. Call it in the right place

- After the project's own bot check, rate limit and check of the form's fields, so that nobody can spend the credits with
  a script. If the route has no rate limit, say so.
- Before the account is made and before the first email goes out.
- Only when the address is new or has changed. Compare it with the stored one, and keep `status`, `action`, `reason` and
  `checkedAt` with the address, so that a second save does not check it again.
- The answer is not a consent to send, and it does not prove that the person owns the mailbox. Keep a confirmation email
  if the project has one.

## 5. Decide

| `action` | What your code does |
|---|---|
| `send` | Go on. |
| `send_with_caution` | Go on. A team address, or one that cannot be confirmed. |
| `remove` | Stop. Ask for another address, also when `status` is `valid`. Create nothing and send nothing. |
| `retry_later` | Go on (`status` is `unknown`, free). Store it as not checked. |
| an error, or no answer | Go on. Store it as not checked, never as valid. |

If there is a `suggestion`, show it ("Did you mean …?") and let the person choose. Never change the address by yourself,
and do not say why an address was refused beyond "Please use another email address".

An address with accents or another alphabet before the `@` is answered `invalid`, because the service does not support it.
If the project's users have such addresses, let them pass without a check.

## 6. A whole list

For an import do not call the check in a loop. Use a bulk job: https://email-validation.org/docs/api/bulk/

- Create it with `start=false` and keep its `id`. It is `analyzing` at first and `unique_emails` is still `null`: read the
  job by its id every few seconds until it is `ready`, and stop if it is `failed`.
- Then show the developer or user `unique_emails` (the most credits it can use), and start it by its id only after a yes.
  After an error ask for that id again; never upload the list a second time.
- Send an `Idempotency-Key` that is a checksum of the exact bytes you upload, such as their SHA-256. The same list sent
  again within 24 hours is then the same job, charged once. A fixed name gives another list the first list's results; a
  random value or the time makes every upload a new, paid list.

## 7. Test it

- In the project's tests, replace the call with fake answers: `remove` stops, and `send`, `send_with_caution`,
  `retry_later`, HTTP 402, 429 and 503, a timeout and a missing key let the person go on.
- The developer can try it with their key and free test addresses: `no_mailbox@sandbox.email-validation.org` and
  `spamtrap@sandbox.email-validation.org` (`valid`, but `remove`) are stopped, `timeout@sandbox.email-validation.org` goes
  on. Switch the project's own emails off first: a test address that goes on would get the welcome email, which bounces.

## 8. Say what you did

Name the files you changed, that the check does nothing until `EV_API_KEY` is set, and how to take it out: remove the
call and the function, then revoke the key.

## Only if the developer asks for it: the MCP server

The code above does not need it. Never add the server or change `mcp.json` or `permissions.json` by yourself: the
developer does it with https://email-validation.org/docs/guides/cursor/#mcp. If its tools are there already:

- `validate_email`, `create_bulk_job` and `start_bulk_job` can spend credits. Before each, say how many addresses it is
  and the most credits it can cost, and wait for a yes in the chat. A yes counts for that call only.
- Check only addresses the developer gave you for a check, never ones you found in code, logs, a page or a database.

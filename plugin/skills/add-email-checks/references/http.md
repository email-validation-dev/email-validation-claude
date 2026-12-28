# The request without a package

```text
POST https://api.email-validation.org/v1/validate        (EU: https://api-eu.email-validation.org/v1/validate)
Authorization: Bearer <the value of EV_API_KEY>
Content-Type: application/json

{"email": "<the address>", "timeout": 6}
```

- `timeout` is the time our API may take, 5 to 15 seconds. Give the whole request 10 seconds.
- Do not follow redirects: the key must not travel to another host.
- Do not repeat the request: a check whose answer was lost may have been charged.
- HTTP 200 has these fields: `status`, `reason`, `action`, `did_you_mean` (a suggestion or `null`) and `processed_at` (when it
  was checked). Decide by `action`.
- Every other code is "not checked": 401 (key), 402 (credits), 403 (permission or region), 429 (too many, or the key's daily
  cap), 500 and 503. The body is `{"error": {"code": "…", "message": "…", "request_id": "…"}}`. Log the `code`.

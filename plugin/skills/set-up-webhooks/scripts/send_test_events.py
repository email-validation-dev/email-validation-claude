#!/usr/bin/env python3
"""Send signed test events to a webhook handler that runs on this computer, and say what it does wrong.

  send_test_events.py http://127.0.0.1:3000/webhooks/email-validation

Start the handler with the test secret below as its signing secret. It is published in our documentation and opens nothing. The
events go to this computer only: any other address is refused. No key and no credit is used.

Python 3.11 or later, standard library only. Prints one JSON object. Exit codes: 0 passed, 1 failed, 2 usage.
"""

import base64
import hashlib
import hmac
import http.client
import json
import sys
import time
import urllib.parse

SECRET = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"
OTHER_SECRET = "whsec_" + base64.b64encode(b"another secret, 24 bytes").decode()
LIMIT_S = 10  # what our deliveries wait
JOB = "job_3Fv8QpL2xM7nC1rT9kW4yB"
EVENTS = {
    "webhook.test": {"endpoint_id": "whk_9Lp4XcV2nB7mQ1tR6zK3wF"},
    "bulk.completed": {
        "job_id": JOB, "status": "completed", "total_rows": 3, "unique_emails": 3, "processed": 3, "credits_charged": 2,
        "counts": {"valid": 1, "invalid": 1, "catch_all": 0, "unknown": 1, "disposable": 0}, "error_code": None},
    "bulk.failed": {
        "job_id": JOB, "status": "failed", "total_rows": 3, "unique_emails": 3, "processed": 0, "credits_charged": 0,
        "counts": {"valid": 0, "invalid": 0, "catch_all": 0, "unknown": 0, "disposable": 0}, "error_code": "internal_error"},
    "credits.low": {"balance": 480, "threshold": 500},
    "credits.expiring": {"credits": 1200, "expires_at": "2027-01-22T00:00:00.000Z"},
}


def body_of(kind):
    # spaces that a parser drops: a handler that signs its own copy of the JSON is found out
    event = {"type": kind, "timestamp": "2026-10-20T09:52:08.000Z", "data": EVENTS.get(kind, {})}
    return json.dumps(event, separators=(", ", " : ")).encode()


def sign(secret, event_id, at, body):
    key = base64.b64decode(secret[len("whsec_"):])
    return "v1," + base64.b64encode(hmac.new(key, f"{event_id}.{at}.".encode() + body, hashlib.sha256).digest()).decode()


def cases():
    """(name, event id, headers, body, whether a 2xx is right, what to do otherwise)"""
    now, run = int(time.time()), hashlib.sha256(str(time.time_ns()).encode()).hexdigest()[:12]
    out = []

    def add(name, kind="bulk.completed", good=False, todo="", at=now, secret=SECRET, sent=None, signature=None, event_id=None,
            drop=()):
        event_id, body = event_id or f"msg_{run}{len(out)}", body_of(kind)
        head = {"webhook-id": event_id, "webhook-timestamp": str(at),
                "webhook-signature": signature or sign(secret, event_id, at, body)}
        out.append((name, {k: v for k, v in head.items() if k not in drop}, sent or body, good, todo))
        return event_id

    add("webhook.test", "webhook.test", True, "Answer every event with a 2xx, also one you do not use. Is the test secret set, and is "
        "the signature made over the raw body, before any JSON parsing?")
    first = add("bulk.completed", "bulk.completed", True, "Answer with a 2xx after the signature is checked. Do slow work afterwards.")
    add("the same event again", "bulk.completed", True, "The same webhook-id can come more than once: answer 2xx, and do the work "
        "only the first time.", event_id=first)
    for kind in ("bulk.failed", "credits.low", "credits.expiring"):
        add(kind, kind, True, "Answer every event with a 2xx, also one you do not use.")
    add("an event nobody knows yet", "something.new", True, "Answer a new kind of event with a 2xx and leave it alone.")
    good = sign(SECRET, f"msg_{run}{len(out)}", now, body_of("bulk.completed"))
    add("two signatures, the second one right", good=True, signature="v1," + "A" * 43 + "= " + good,
        todo="The header can hold more than one signature, with a space between them. One match is enough.")
    refuse = "Refuse it with a 4xx: anybody could have sent it."
    add("signed with another secret", secret=OTHER_SECRET, todo=refuse)
    add("a changed body", sent=body_of("bulk.completed").replace(b"job_3", b"job_4"), todo=refuse)
    add("no signature", drop=("webhook-signature",), todo=refuse)
    add("no headers at all", drop=("webhook-id", "webhook-timestamp", "webhook-signature"), todo=refuse)
    old = "Refuse a webhook-timestamp more than 5 minutes away from your clock: somebody may send an old event again."
    add("an old event", at=now - 3600, todo=old)
    add("an event from the future", at=now + 3600, todo=old)
    return out


def deliver(url, headers, body):
    """(HTTP status, seconds), or (None, seconds) without an answer in time."""
    connection = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=LIMIT_S)
    started = time.monotonic()
    try:
        connection.request("POST", (url.path or "/") + (f"?{url.query}" if url.query else ""), body,
                           {"Content-Type": "application/json", "User-Agent": "email-validation-skill-test", **headers})
        return connection.getresponse().status, time.monotonic() - started
    except (OSError, http.client.HTTPException):
        return None, time.monotonic() - started
    finally:
        connection.close()


def main(argv):
    url = urllib.parse.urlsplit(argv[0]) if len(argv) == 1 else None
    if url is None or url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1") or url.username:
        print(json.dumps({"error": {"code": "usage", "message": "Give the address of the handler on this computer, for example "
                                    "http://127.0.0.1:3000/webhooks. For a public one, press Send test in the dashboard."}}, indent=2))
        return 2
    failures, sent = [], cases()
    for name, headers, body, good, todo in sent:
        status, seconds = deliver(url, headers, body)
        problem = ""
        if status is None:
            problem = f"No answer within {LIMIT_S} seconds. Is the handler running?" if seconds < LIMIT_S - 1 else (
                f"No answer within {LIMIT_S} seconds: answer first, and do the slow work afterwards.")
        elif 300 <= status < 400:
            problem = "A redirect is not followed: register the address it leads to."
        elif (200 <= status < 300) != good:
            problem = todo
        elif not good and status >= 500:
            problem = "The handler broke. Refuse such a delivery with a 4xx."
        if problem:
            failures.append({"case": name, "expected": "2xx" if good else "4xx", "got": status, "problem": problem})
    print(json.dumps({"passed": not failures, "cases": len(sent), "failures": failures}, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

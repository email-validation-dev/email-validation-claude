#!/usr/bin/env python3
"""Runs a project's own email check against a stand-in for the email-validation.org API on this computer.

  acceptance.py -- COMMAND [ARGUMENT ...]      for example: acceptance.py -- node check-once.mjs

COMMAND is started once per case, with one address added as its last argument. It calls the project's check and prints the
result as one line of JSON: {"ok": true or false, "checked": true or false, ...}. The stand-in listens on 127.0.0.1 only; the
command gets its address in EV_API_BASE and a made-up key in EV_API_KEY. No credit is used, and nothing leaves this computer
as long as the check uses EV_API_BASE; a check that does not is reported.

Python 3.11 or later, standard library only. Prints one JSON object. Exit codes: 0 passed, 1 failed, 2 usage.
"""

import http.server
import json
import os
import subprocess
import sys
import threading
import time

KEY = "a-made-up-key-for-this-test"
DOMAIN = "sandbox.email-validation.org"
CHECKED_AT = "2026-10-20T09:30:00.000Z"
RUN_LIMIT_S = 60
# our API's answers: reason -> (status, action)
ANSWERS = {
    "accepted": ("valid", "send"),
    "role_account": ("valid", "send_with_caution"),
    "catch_all": ("catch_all", "send_with_caution"),
    "no_mailbox": ("invalid", "remove"),
    "likely_typo": ("invalid", "remove"),
    "spamtrap": ("valid", "remove"),
    "complainer": ("valid", "remove"),
    "disposable": ("disposable", "remove"),
    "timeout": ("unknown", "retry_later"),
    "server_unavailable": ("unknown", "retry_later"),
}
REFUSALS = {
    "http_401": (401, "unauthorized"),
    "http_402": (402, "insufficient_credits"),
    "http_403": (403, "forbidden"),
    "http_429": (429, "rate_limited"),
    "http_500": (500, "internal_error"),
    "http_503": (503, "service_unavailable"),
}
PASSING = "A trouble that passes must not keep a person out: let them in and keep the address as not checked."
BROKEN = "A trouble the developer has to mend must not keep a person out: let them in and write it to the log."
SURE = "Go on, and keep the address as checked."
STOP = "The action is remove: ask for another address, whatever the status is."
UNKNOWN = "unknown is neither good nor bad: let the person in and keep the address as not checked."

# (name, address, expected ok, expected checked, requests, environment, what to do)
CASES = [
    *((r, r, a != "remove", a != "retry_later", 1, {}, STOP if a == "remove" else UNKNOWN if a == "retry_later" else SURE)
      for r, (_, a) in ANSWERS.items()),
    *((r, r, True, False, 1, {}, BROKEN if s < 429 else PASSING) for r, (s, _) in REFUSALS.items()),
    ("no answer", "no_answer", True, False, 1, {}, PASSING),
    ("lost connection", "cut", True, False, 1, {}, PASSING),
    ("broken answer", "broken", True, False, 1, {}, PASSING),
    ("an empty answer", "null", True, False, 1, {}, PASSING),
    ("an answer that is a list", "list", True, False, 1, {}, PASSING),
    ("an action nobody knows", "new_action", True, False, 1, {}, "What the check does not know is not checked."),
    ("redirect", "redirect", True, False, 1, {}, "Do not follow a redirect: the key would travel to another host."),
    ("trouble first", "later", True, False, 1, {}, PASSING),
    ("the same address afterwards", "later", True, True, 1, {}, "A trouble that passed must not block the address for good."),
    ("no key", "accepted", True, False, 0, {"EV_API_KEY": ""}, BROKEN),
    ("wrong region", "accepted", True, False, 0, {"EV_REGION": "mars"}, "A region that is not us or eu sends nothing."),
    ("empty region", "accepted", True, False, 0, {"EV_REGION": ""},
     "An empty EV_REGION is a mistake, not the default: send nothing. Only a variable that is not there means the default."),
]


class StandIn(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.seen, self.later = [], 0
        self.closing = threading.Event()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self, status, body, headers=()):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.handle_any(None)

    def do_POST(self):
        self.handle_any(self.rfile.read(int(self.headers.get("Content-Length") or 0)))

    def handle_any(self, raw):
        try:
            email = json.loads(raw or b"{}").get("email")
        except (ValueError, AttributeError):
            email = None
        self.server.seen.append((self.command, self.path, self.headers.get("Authorization"), email))
        name = str(email).split("@")[0]
        if name == "later":
            self.server.later += 1
            name = "http_503" if self.server.later == 1 else "accepted"
        if name in REFUSALS:
            status, code = REFUSALS[name]
            self.answer(status, {"error": {"code": code, "message": "Test.", "request_id": "req_test"}})
        elif name == "no_answer":
            self.server.closing.wait(RUN_LIMIT_S)
        elif name == "cut":
            self.close_connection = True
            self.connection.close()
        elif name == "broken":
            self.answer(200, b"<html>")
        elif name in ("null", "list"):
            self.answer(200, b"null" if name == "null" else b"[]")
        elif name == "redirect":
            self.answer(302, {}, [("Location", "/another-host")])
        else:
            status, action = ANSWERS.get(name, ("valid", "something_new"))
            self.answer(200, {
                "email": email, "status": status, "reason": name, "action": action, "processed_at": CHECKED_AT,
                "did_you_mean": f"accepted@{DOMAIN}" if name == "likely_typo" else None, "credits_used": 0,
            })


def run_case(server, command, case):
    name, local, ok, checked, requests, extra, todo = case
    email = f"{local}@{DOMAIN}"
    base = f"http://127.0.0.1:{server.server_address[1]}"
    env = {**os.environ, "EV_API_KEY": KEY, "EV_REGION": "us", "EV_API_BASE": base, **extra}
    before = len(server.seen)
    problems = []
    started = time.monotonic()
    try:
        done = subprocess.run([*command, email], env=env, capture_output=True, timeout=RUN_LIMIT_S, check=False)
    except subprocess.TimeoutExpired:
        return [f"No result after {RUN_LIMIT_S} s: give the request a time limit of 10 seconds."]
    except OSError as err:
        raise SystemExit(f"The command cannot be started: {err.strerror}") from None
    out, errors = done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")
    try:
        result = json.loads(out.strip().splitlines()[-1])
        got = (result["ok"], result["checked"])
    except (ValueError, KeyError, IndexError, TypeError):
        result, got = {}, None
        problems.append("The command printed no line of JSON with ok and checked: the check failed, and a person at the form "
                        "would see an error." if done.returncode else "The last line is no JSON with ok and checked.")
    if got is not None and got != (ok, checked):
        problems.append(f"Expected ok {ok} and checked {checked}, got ok {got[0]} and checked {got[1]}. {todo}")
    seen = server.seen[before:]
    if len(seen) != requests:
        problems.append(f"Expected {requests} request(s), saw {len(seen)}." + (
            " Is the check's address taken from EV_API_BASE?" if not seen else " Ask once, and do not try again."))
    for method, path, auth, sent in seen:
        if (method, path) != ("POST", "/v1/validate"):
            problems.append("Expected a POST to /v1/validate" + (
                ": do not follow a redirect." if path == "/another-host" else ", with nothing else in the web address."))
        elif auth != f"Bearer {KEY}" or sent != email:
            problems.append('Expected the header "Authorization: Bearer <key>" and the address as it was typed, in the body.')
    if KEY in out + errors:
        problems.append("The key stands in the output.")
    # the result may name the address; every other line is a log
    log = errors + "\n".join(out.strip().splitlines()[:-1])
    if email in log:
        problems.append("The address stands in the log.")
    if (todo is BROKEN or "EV_REGION" in extra) and not log.strip():
        problems.append("The log says nothing: without a line there, nobody learns that no address is checked.")
    if local == "no_answer" and time.monotonic() - started > 25:
        problems.append("The person waited more than 25 seconds: give the request a time limit of 10 seconds.")
    return problems


def main(argv):
    if len(argv) < 2 or argv[0] != "--":
        print(__doc__.split("\n\n")[1].strip(), file=sys.stderr)
        return 2
    server = StandIn()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failures = []
    try:
        for case in CASES:
            problems = run_case(server, argv[1:], case)
            if problems:
                failures.append({"case": case[0], "address": f"{case[1]}@{DOMAIN}", "problems": problems})
    finally:
        server.closing.set()
        server.shutdown()
    print(json.dumps({"passed": not failures, "cases": len(CASES), "failures": failures}, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""A stand-in for the email-validation.org API on this computer, for tests: it answers for free and counts the checks.

  stand_in.py [--port 8787] [--delay SECONDS]     runs until it is stopped (Ctrl-C)

It prints one line of JSON with the settings the app under test needs: EV_API_BASE and a made-up EV_API_KEY. The part before the
"@" of an address says the answer, as with our real test addresses: accepted@…, no_mailbox@…, timeout@…. Any other address is
accepted. --delay makes every answer slow.

  GET  /_checks    the checks so far: how many, which address was checked how often, and which came while somebody typed
  POST /_reset     forget them

It listens on 127.0.0.1 only and sends nothing. Python 3.11 or later, standard library only.
"""

import argparse
import http.server
import json
import re
import sys
import threading
import time
import unicodedata

KEY = "a-made-up-key-for-this-test"
# our API's answers: reason -> (status, action)
ANSWERS = {
    "accepted": ("valid", "send"),
    "alias": ("valid", "send"),
    "normalized": ("valid", "send"),
    "low_engagement": ("valid", "send_with_caution"),
    "high_engagement": ("valid", "send"),
    "trusted_catch_all": ("valid", "send"),
    "ai_agent": ("valid", "send_with_caution"),
    "role_account": ("valid", "send_with_caution"),
    "abuse_linked": ("valid", "remove"),
    "suppressed": ("valid", "remove"),
    "trap_pattern": ("valid", "remove"),
    "spamtrap": ("valid", "remove"),
    "complainer": ("valid", "remove"),
    "no_mailbox": ("invalid", "remove"),
    "no_inbound_mail": ("invalid", "remove"),
    "invalid_syntax": ("invalid", "remove"),
    "likely_typo": ("invalid", "remove"),
    "no_dns": ("invalid", "remove"),
    "mailbox_full": ("invalid", "remove"),
    "unroutable": ("invalid", "remove"),
    "unspecified": ("invalid", "remove"),
    "catch_all": ("catch_all", "send_with_caution"),
    "role_catch_all": ("catch_all", "send_with_caution"),
    "forwarding_domain": ("catch_all", "send_with_caution"),
    "disposable": ("disposable", "remove"),
    "server_unavailable": ("unknown", "retry_later"),
    "temporary_error": ("unknown", "retry_later"),
    "greylisted": ("unknown", "retry_later"),
    "anti_spam_block": ("unknown", "retry_later"),
    "timeout": ("unknown", "retry_later"),
    "internal_error": ("unknown", "retry_later"),
}


def address_key(address):
    """Two spellings with the same key are one address: a check of each is one too many."""
    text = address.strip()
    at = text.rfind("@") + 1
    name = text[:at].translate({c: c + 32 for c in range(65, 91)})
    domain = re.sub("[^\u0530-\u1dff\u1f00-\U0010ffff]+", lambda typed: typed[0].lower(), text[at:])
    own = "\u03c2" in domain or domain != unicodedata.normalize("NFC", domain)
    return name + (text[at:] + " " if own else domain)


def summary(seen):
    """What the checks were: `needed` is one for each different finished address."""
    keys = [address_key(email) for _, _, email in seen]
    # "a@example.co" and then "a@example.com": the first one was checked while somebody typed
    typing = {k for n, k in enumerate(keys) if any(later != k and later.startswith(k) for later in keys[n + 1:])}
    addresses = {}
    for n, (key, (at, where, email)) in enumerate(zip(keys, seen), 1):
        entry = addresses.setdefault(key, {"address": email, "checks": 0, "while_typing": key in typing, "at": [], "from": []})
        entry["checks"] += 1
        entry["at"].append(round(at - seen[0][0], 2))
        if where not in entry["from"]:
            entry["from"].append(where)
    needed = len(addresses) - len(typing)
    return {"checks": len(seen), "needed": needed, "too_many": len(seen) - needed, "addresses": list(addresses.values())}


class StandIn(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=0, delay=0.0):
        super().__init__(("127.0.0.1", port), Handler)
        self.delay, self.seen, self.guard = delay, [], threading.Lock()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self, status, body):
        raw = json.dumps(body, indent=2 if self.path.startswith("/_") else None).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass  # nobody waited for the answer

    def refuse(self, status, code, message):
        self.answer(status, {"error": {"code": code, "message": message, "request_id": "req_test"}})

    def do_GET(self):
        if self.path == "/_checks":
            with self.server.guard:
                return self.answer(200, summary(self.server.seen))
        return self.refuse(405, "method_not_allowed", "The stand-in takes POST /v1/validate, with the address in the body.")

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/_reset":
            with self.server.guard:
                self.server.seen.clear()
            return self.answer(200, {"checks": 0})
        if self.path != "/v1/validate":
            return self.refuse(404, "not_found", "The stand-in knows /v1/validate alone.")
        if self.headers.get("Authorization") != f"Bearer {KEY}":
            return self.refuse(401, "unauthorized", "Use the made-up key that the stand-in printed. Never a real one here.")
        try:
            email = json.loads(raw)["email"].strip()
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.refuse(400, "invalid_request", "Send {\"email\": \"…\"}.")
        with self.server.guard:
            self.server.seen.append((time.monotonic(), self.headers.get("User-Agent") or "no User-Agent", email))
        time.sleep(self.server.delay)
        reason = email.rpartition("@")[0]
        reason = reason if reason in ANSWERS else "accepted" if "@" in email else "invalid_syntax"
        status, action = ANSWERS[reason]
        return self.answer(200, {
            "email": email, "status": status, "reason": reason, "action": action, "processed_at": "2026-10-20T09:30:00.000Z",
            "did_you_mean": "accepted@sandbox.email-validation.org" if reason == "likely_typo" else None, "credits_used": 0,
        })


def main(argv=None):
    p = argparse.ArgumentParser(prog="stand_in.py", description=__doc__.split("\n\n")[0])
    p.add_argument("--port", type=int, default=8787, help="default 8787; 0 takes a free one")
    p.add_argument("--delay", type=float, default=0.0, help="seconds before each answer")
    args = p.parse_args(argv)
    try:
        server = StandIn(args.port, max(0.0, args.delay))
    except OSError as err:
        print(json.dumps({"error": {"code": "port_taken", "message": f"{err.strerror}. Take another one with --port."}}))
        return 1
    print(json.dumps({"EV_API_BASE": f"http://127.0.0.1:{server.server_address[1]}", "EV_API_KEY": KEY, "EV_REGION": "us"}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Check the recipients of an email before somebody else's tool sends it. This script never sends one.

Python 3.11 or later, standard library only. The API key is read from the EV_API_KEY environment variable.

  check_recipients.py cost [FILE] [--us | --eu]                 how many checks it takes; sends nothing
  check_recipients.py check [FILE] --approve CREDITS [--us | --eu]   checks each address once

FILE has one recipient in a line ("ann@example.com" or "Ann <ann@example.com>"); without it they are read from standard
input. The answer names a recipient by its line, empty lines not counted, never by its address. ~/.email-validation/recipients.json
remembers each answer under a keyed checksum, without the address: for 30 days it is not asked, and not paid, again. A full
mailbox and a catch-all count for 24 hours, an unknown result not at all.

Exit codes: 0 all may be written to, 1 error, 2 usage, 3 a person has to decide (approve the cost, or a recipient is not
clear or must not be written to), 4 not now: run the same command later.
"""

import argparse
import concurrent.futures
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import unicodedata

from skill_tools import Stop, api, finish, lists

VERSION = lists.VERSION
FOLDER = os.path.join("~", ".email-validation")
KEEP_S = 30 * 24 * 3600
MAX_RECIPIENTS = 40
WORKERS = 8
SANDBOX = "@sandbox.email-validation.org"
STATUSES, ACTIONS = api.STATUSES, api.ACTIONS
LOCK_WAIT_S = 30
LOCK_OLD_S = 180
# One address and nothing around it: no link, list, display name or other text.
# At most 64 ASCII characters before the @; behind it no sign but `-` and `.`.
ADDRESS = re.compile(r"[A-Za-z0-9!$%&'*+.=^_`{|}~-]{1,64}@[^\s!-,/:-@\[-`{-~]+\.[^\s.!-,/:-@\[-`{-~]{2,}")
# Letters and marks that nobody sees: fillers and variation selectors.
UNSEEN = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")


def seen(c):
    """A sign of ASCII, or a letter, mark or digit of another alphabet that shows, or a dot inside a word."""
    return "!" <= c <= "~" or c in "\u00b7\u30fb" or (unicodedata.category(c)[0] in "LMN" and not UNSEEN.match(c))


def is_address(text):
    return len(text) <= 254 and ADDRESS.fullmatch(text) is not None and all(map(seen, text))


def recipients_in(text):
    """[address, or None for a line that cannot be read]. One line is one position, whatever its name holds ("Smith, Ann <ann@…>"):
    a line counted twice would give the next one another's answer."""
    out = []
    for line in re.split(r"\r\n|\r|\n", text):
        if not line.strip():
            continue
        line = re.sub(r"\s*\([^()]*\)$", "", line.strip().rstrip(",; "))
        unquoted = re.sub(r'"[^"]*"', "", line)
        if len({a.lower() for a in re.findall(r"[^\s@<>,;:]+@[^\s@<>,;]+", unquoted)}) > 1:
            raise Stop("one_in_a_line", "A line holds more than one address. Nothing was sent: write one recipient in each line.",
                       api.EXIT_USAGE, position=len(out) + 1)
        inside = re.search(r"<([^<>]*)>$", line)
        address = re.sub(r"^\s*mailto:", "", inside.group(1) if inside else line, flags=re.IGNORECASE).strip()
        out.append(address if is_address(address) else None)
    return out


def time_of(value):
    return value if isinstance(value, str) and re.fullmatch(r"[0-9TZ:.-]{20,30}", value) else ""


def decision_of(status, action, reason):
    if status == "unknown" or action == "retry_later":
        return "not_known"
    if action == "remove":
        return "not_now" if reason == "mailbox_full" else "stop"
    return "send" if (status, action) == ("valid", "send") else "ask"


class Memory:
    """The answers already paid for, by a checksum with a key of this computer: the file names no address."""

    def __init__(self, folder=None):
        self.folder = folder or os.path.expanduser(FOLDER)
        self.path, self.lock = os.path.join(self.folder, "recipients.json"), os.path.join(self.folder, "recipients.lock")
        self.guard, self.data, self.held = threading.Lock(), None, False
        self.unsaved = False  # an answer that was paid for is not in the file

    def __enter__(self):
        """One run at a time: two that check the same address side by side would pay twice."""
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        until = time.monotonic() + LOCK_WAIT_S
        while not self.held:
            try:
                os.close(os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                self.held = True
            except FileExistsError:
                try:
                    if time.time() - os.stat(self.lock).st_mtime > LOCK_OLD_S:
                        os.remove(self.lock)  # left behind by a run that was stopped
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() > until:
                    raise Stop("busy", "Another check is running. Run the same command again in a moment.",
                               api.EXIT_WAITING) from None
                time.sleep(0.1)
        try:
            self.load()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        if self.held:
            self.held = False
            try:
                os.remove(self.lock)
            except OSError:
                pass  # gone already, or it stays and is too old in a moment: no reason to lose the results

    def load(self):
        self.data = {"format": 1, "salt": secrets.token_hex(32), "answers": {}}
        if os.path.lexists(self.path):
            try:
                with open(self.path, encoding="utf-8") as f:
                    data = json.load(f)
                ok = data["format"] == 1 and len(bytes.fromhex(data["salt"])) == 32 and all(
                    answer["status"] in STATUSES and answer["action"] in ACTIONS and isinstance(answer["asked"], (int, float))
                    for answer in data["answers"].values())
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                ok = False
            if not ok:
                raise Stop("memory_unreadable", f"{self.path} cannot be read, so it is not known what was paid for. Ask the "
                           "person before you move it away: then every address is asked, and paid, again.")
            for answer in data["answers"].values():
                if answer.get("reason") not in api.REASONS:
                    answer["reason"] = ""  # only a word of ours
                answer["checked_at"] = time_of(answer.get("checked_at"))
            self.data = data
        # an old answer goes only when the run that saved last found it old too: one run with a wrong clock deletes nothing
        # that was paid for
        saved, now = self.data.get("saved"), time.time()
        self.data["answers"] = {k: a for k, a in self.data["answers"].items() if abs(now - a["asked"]) < KEEP_S
                                or not isinstance(saved, (int, float)) or abs(saved - a["asked"]) < KEEP_S}

    @staticmethod
    def _counts(answer, now):
        short = answer.get("reason") == "mailbox_full" or answer["status"] == "catch_all"
        # a clock that was set back is no reason to pay again: a time ahead counts as one as far behind
        return abs(now - answer["asked"]) < (lists.ASK_AGAIN_S if short else KEEP_S)

    def _name(self, region, address):
        text = f"{region}|{lists.address_key(address)}".encode("utf-8")
        return hmac.new(bytes.fromhex(self.data["salt"]), text, hashlib.sha256).hexdigest()

    def get(self, region, address):
        answer = self.data["answers"].get(self._name(region, address))
        return answer if answer and self._counts(answer, time.time()) else None

    def put(self, region, address, answer):
        """Keeps an answer that was paid for. `unsaved` says whether the file could not be written."""
        if answer["status"] == "unknown":
            return
        with self.guard:
            self.data["answers"][self._name(region, address)] = {**answer, "asked": time.time()}
            self.save()

    def save(self):
        self.data["saved"] = time.time()
        try:
            lists.write_file(self.path, json.dumps(self.data).encode("utf-8"), replace=True)
            self.unsaved = False
        except OSError:
            self.unsaved = True


def is_free(address):
    return lists.address_key(address).endswith(SANDBOX)


def ask(client, address):
    """One check. (answer, credits it used, domain it may have meant)."""
    body = json.dumps({"email": address, "timeout": 10}).encode("utf-8")
    got = client.json("POST", "/v1/validate", body, "application/json")
    got = got if isinstance(got, dict) else {}
    status, action, reason = got.get("status"), got.get("action"), got.get("reason")
    if status not in STATUSES or action not in ACTIONS:
        raise api.ApiError(None, "network_error", "The answer could not be read.")
    at, used, meant = got.get("processed_at"), got.get("credits_used"), got.get("did_you_mean")
    answer = {"status": status, "action": action, "reason": reason if reason in api.REASONS else "",
              "checked_at": time_of(at)}
    domain = meant.rpartition("@")[2] if isinstance(meant, str) else ""
    return answer, used if type(used) is int else 0, domain if lists.is_domain(domain) else ""


def may_have_cost(err):
    """No answer, or a 5xx that does not say what became of the check. Only a 503 is never charged."""
    return err.code == "network_error" or err.status is not None and err.status >= 500 and err.status != 503


def check_all(client, memory, region, addresses):
    """{address key: (answer or None, from memory, domain it may have meant)}, credits, lost answers, the error that ended it.

    An answer that is lost may have been charged; it is never asked for again in the same run."""
    out, todo, credits, lost, error, over = {}, {}, 0, 0, None, threading.Event()
    for address in addresses:
        key = lists.address_key(address)
        known = memory.get(region, address)
        if known:
            out[key] = (known, True, "")
        elif key not in out:
            todo.setdefault(key, address)

    def one(address):
        if over.is_set():
            return None
        try:
            answer, used, domain = ask(client, address)
        except api.ApiError as err:
            if err.status is not None and err.code not in ("invalid_request",):
                over.set()  # the account, the key or our API says no: the next address would get the same answer
            return err
        memory.put(region, address, answer)
        if memory.unsaved:
            over.set()  # nothing more is paid for that could not be kept
        return answer, used, domain

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        for key, got in zip(todo, pool.map(one, todo.values())):
            if isinstance(got, tuple):
                out[key] = (got[0], False, got[2])
                credits += got[1]
                continue
            out[key] = (None, False, "")
            if got is not None:
                lost += may_have_cost(got)
                error = error if error is not None and error.status is not None else got
    if memory.unsaved:
        memory.save()
    return out, credits, lost, error


def run(args, env):
    if args.file:
        with open(args.file, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    else:
        text = api.piped()
    found = recipients_in(text)
    addresses = {lists.address_key(a): a for a in reversed(found) if a}
    if not found:
        raise Stop("no_recipients", "No recipient was given.", api.EXIT_USAGE)
    if len(addresses) > MAX_RECIPIENTS:
        raise Stop("too_many", f"At most {MAX_RECIPIENTS} different recipients. Check a longer list with the skill "
                   "clean-email-list.", api.EXIT_USAGE, different=len(addresses))
    region = lists.region_of(env, args)
    if region is None:
        raise Stop("region_needed", "Nothing was sent. Ask the person whether the addresses must be checked in the EU, then "
                   "add --eu, or --us if not.", api.EXIT_ACTION)
    client = api.Client(lists.origin_of(env, region), api.api_key(env), timeout=15, agent=f"email-validation-skill/{VERSION}")
    with Memory() as memory:
        needed = sum(1 for a in addresses.values() if not is_free(a) and not memory.get(region, a))
        out = {"recipients": len(found), "different": len(addresses), "unreadable": found.count(None), "region": region}
        if args.command == "cost":
            out.update(credits_needed=needed, next=f"check --approve {needed}")
            try:
                out["balance"] = client.json("GET", "/v1/credits").get("balance")
            except api.ApiError:
                pass  # a key without that permission still checks
            return out, 0
        if needed and (args.approve is None or args.approve < needed):
            raise Stop("approval_needed", "These checks cost credits. Show the person the number, wait for a yes to it, then "
                       "run check with --approve and that number.", api.EXIT_ACTION, credits_needed=needed)
        answers, credits, lost, error = check_all(client, memory, region, list(addresses.values()))
    rows, stop = [], {}
    for position, address in enumerate(found, 1):
        answer, kept, domain = answers[lists.address_key(address)] if address else (None, False, "")
        decision = decision_of(answer["status"], answer["action"], answer["reason"]) if answer else "not_known"
        row = {"position": position, "decision": decision}
        if answer:
            row.update({name: answer[name] for name in ("status", "action", "reason", "checked_at")}, from_memory=kept)
        else:
            row["note"] = "not checked" if address else "no address could be read"
        if domain:
            row["did_you_mean_domain"] = domain
        rows.append(row)
        if decision != "send":
            stop.setdefault(decision, []).append(position)
    out.update(all_clear=not stop, decide=stop, results=rows, credits_charged=credits)
    if memory.unsaved:
        out["not_remembered"] = {"note": f"{memory.path} could not be written, so the checks stopped. The results here were paid for "
                                 "and stand nowhere else: use them, and check that the disk has room before you run this again."}
    if lost:
        out["answers_lost"] = {"checks": lost, "note": "No usable answer came, so these may have used a credit. Ask before you try again."}
    if error is not None:
        out.update(error.as_json())
        if lists.retry_after(error) is not None:
            out["error"]["retry_after_s"] = lists.retry_after(error)
    return out, api.EXIT_ACTION if stop else 0


def main(argv=None, env=None):
    p = argparse.ArgumentParser(prog="check_recipients.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("cost", "check"):
        s = sub.add_parser(name)
        s.add_argument("file", nargs="?")
        s.add_argument("--us", action="store_true", help="the addresses may be checked in the US")
        s.add_argument("--eu", action="store_true", help="the addresses are checked in the EU")
        if name == "check":
            s.add_argument("--approve", type=int, help="the credits the person said yes to, as cost showed them")
    args = p.parse_args(argv)
    return finish(lambda: run(args, os.environ if env is None else env))


if __name__ == "__main__":
    sys.exit(main())

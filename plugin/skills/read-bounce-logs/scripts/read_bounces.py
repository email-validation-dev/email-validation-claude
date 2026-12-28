#!/usr/bin/env python3
"""Turn mail server logs or a bounce export into a list to check again.

Python 3.11 or later, standard library only. It sends nothing and prints counts, never an address or a line of the log.

  read_bounces.py FILE [FILE …] [--column C] [--sheet S] [--with-no-mailbox]

FILE is a log of Postfix, Sendmail or Exim (also .gz; the oldest file first), or a CSV or XLSX export with one bounce in
a row. Beside the first file it writes
  NAME-recheck.csv      addresses whose bounce does not say that they are dead: worth a check
  NAME-no-mailbox.csv   the receiving server said that there is no such mailbox or domain: a check would cost for nothing
Only the last thing that happened to an address counts: one that took a mail after its bounce is in neither file.
"""

import argparse
import gzip
import io
import os
import re
import sys

from skill_tools import Stop, api, finish, lists, write_own

HEADER = lists.BOUNCES_HEADER
EXPORTS = (*lists.LIST_FILES, ".tsv")
# RFC 3463 and the IANA registry: the mailbox or its domain does not exist. 556 (RFC 7504): the domain takes no mail
NO_MAILBOX = ("5.1.1", "5.1.2", "5.1.3", "5.1.6", "5.1.10")
CLASSES = ("no_mailbox", "mailbox_full", "refused", "temporary", "unclear")
DELIVERED = "delivered"

_ADDRESS = re.compile(r"[^\s<>,;:\"()\[\]]+@[^\s<>,;:\"()\[\]]+")
# an enhanced code stands after a basic one (RFC 2034), or alone in a cell; an IP address or a version is none
_AFTER_BASIC = re.compile(r"(?<![\d.])[245]\d\d[ -]#?([245]\.\d{1,3}\.\d{1,3})(?!\.?\d)")
_ALONE = re.compile(r"^\W*([245]\.\d{1,3}\.\d{1,3})\W*$")
# a reply code stands after ": " in a line of Exim. An address, an id or a size can hold the same digits
_REPLY = re.compile(r": ([245]\d\d)(?=[ -])")
# in an export it starts a cell, and only a column whose header speaks of answers counts: an id or a postcode can be 556 too
_CELL_REPLY = re.compile(r"\s*(?:smtp;\s*)?([245]\d\d)(?![\d.])", re.IGNORECASE)
_ANSWERS = {"smtp", "bounce", "reply", "response", "diagnostic", "diagnostics", "dsn", "error", "reason", "status", "message",
            "description", "detail", "details"}
_NUMBERS = {"id", "number", "no", "count", "size", "date", "time"}

# "%s: to=<%s>, orig_to=<%s>, relay=%s, delay=…, delays=…, dsn=%s, status=%s (%s)"
_POSTFIX = re.compile(r"\bpostfix[^\s\[]*/\w+\[\d+\]: \w+: to=<([^>]*)>,.*?, dsn=([245]\.\d+\.\d+), status=(\w+)")
_SENDMAIL = re.compile(r"\b(?:sendmail|sm-mta|sm-msp-queue|sm-que)\[\d+\]: \w+: to=(.+?), (?:ctladdr|delay|xdelay|mailer)=.*?"
                       r"\bdsn=([245]\.\d+\.\d+), stat=(\w+)")
_EXIM = re.compile(r"^(?:.*?\s)?\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d+)?(?: [+-]\d{4})?(?: \[\d+\])? "
                   r"\w{6}-\w{6,11}-\w{2,4} (=>|->|>>|\*\*|==) (\S+)(?: \([^)]*\))?(?: <([^>]*)>)?(.*)$")


def class_of(code, reply=""):
    if code in NO_MAILBOX or not code and reply == "556":
        return "no_mailbox"
    if code.endswith(".2.2") and code.count(".") == 2:
        return "mailbox_full"
    if code.startswith("5.7."):
        return "refused"
    return "temporary" if code.startswith("4.") else "unclear"


def not_yet(what):
    """The server still tries: such an address is never dead."""
    return "temporary" if what in ("no_mailbox", "unclear") else what


def code_in(text):
    found = _AFTER_BASIC.search(text)
    return found.group(1) if found else ""


def reply_in(text):
    """The code of the first answer in the end of an Exim line."""
    found = _REPLY.search(text)
    return found.group(1) if found else ""


def holds_answers(header):
    """Whether a column holds codes or texts of mail servers, by the words of its header."""
    words = set(re.findall("[a-z]+", re.sub("(?<=[a-z])(?=[A-Z])", " ", header).lower()))
    return words == {"code"} or bool(words & _ANSWERS) and not words & _NUMBERS


def from_line(line):
    """[(address, class or "delivered", code)] of one line of a log; None when it is no line about a delivery."""
    found = _POSTFIX.search(line)
    if found:
        address, code, status = found.groups()
        if status in ("sent", "deliverable"):
            return [(address, DELIVERED, code)]
        what = not_yet(class_of(code)) if status == "deferred" else class_of(code)
        return [(address, what, code)] if status in ("bounced", "deferred", "undeliverable") else []
    found = _SENDMAIL.search(line)
    if found:
        to, code, stat = found.groups()
        what = DELIVERED if stat == "Sent" else not_yet(class_of(code)) if stat == "Deferred" else class_of(code)
        # "queued" is no attempt yet
        return [] if stat == "queued" else [(address, what, code) for address in _ADDRESS.findall(to)]
    found = _EXIM.match(line)
    if found:
        flag, final, original, rest = found.groups()
        address = original if original and "@" in original else final.rstrip(":")
        if flag in ("=>", "->", ">>"):
            return [(address, DELIVERED, "")]
        code = code_in(rest)
        what = class_of(code, reply_in(rest))
        return [(address, not_yet(what) if flag == "==" else what, code)]
    return None


class Bounces:
    """What happened last to each address."""

    def __init__(self):
        self.last, self.count, self.names, self.lines = {}, {}, {}, 0

    def add(self, address, what, code, ordered):
        address = lists.address_of(address)
        if not _ADDRESS.fullmatch(address):
            return False
        key = lists.address_key(address)
        self.lines += 1
        self.names.setdefault(key, address)
        if what != DELIVERED:
            self.count[key] = self.count.get(key, 0) + 1
        before = self.last.get(key)
        # an export has no order we know: two bounces that say different things leave it open
        self.last[key] = (what, code) if ordered or before is None or before[0] == what else ("unclear", "")
        return True


def opened(path):
    with open(path, "rb") as f:
        packed = f.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rb") if packed else open(path, "rb")


def read_log(path, bounces):
    """How many lines are about a delivery."""
    found = 0
    try:
        with opened(path) as raw:
            for line in io.TextIOWrapper(raw, encoding="utf-8", errors="replace"):
                events = from_line(line)
                if events is not None:
                    found += 1
                    for address, what, code in events:
                        bounces.add(address, what, code, True)
    except (gzip.BadGzipFile, EOFError):
        raise Stop("unsupported_file", "The packed log is damaged or cut off.") from None
    return found


def read_export(path, bounces, args):
    table = lists.EmailList(path, args.column, args.sheet, EXPORTS)
    answers = [i for i, name in enumerate(table.header) if i != table.column and holds_answers(name)]
    without = 0
    for row in table.rows:
        cells = [cell for i, cell in enumerate(row) if i != table.column]
        code = next((m.group(1) for m in map(_ALONE.match, cells) if m), "") or next(filter(None, map(code_in, cells)), "")
        address = row[table.column] if table.column < len(row) else ""
        # the row is a bounce, whatever a code of success beside it says
        replies = [m.group(1) for m in (_CELL_REPLY.match(row[i]) for i in answers if i < len(row)) if m]
        what = class_of(code, replies[0] if replies else "")
        without += not bounces.add(address, what, code, False)
    return without


def run(args):
    bounces, logs, without = Bounces(), 0, 0
    for path in args.files:
        lines = read_log(path, bounces)
        if lines:
            logs += 1
            continue
        if not path.lower().endswith(EXPORTS):
            raise Stop("no_deliveries", f"{os.path.basename(path)} has no delivery line of Postfix, Sendmail or Exim.")
        without += read_export(path, bounces, args)
    classes, recheck, dead, delivered = dict.fromkeys(CLASSES, 0), [], [], 0
    for key, (what, code) in bounces.last.items():
        if what == DELIVERED:
            delivered += key in bounces.count
            continue
        classes[what] += 1
        row = [bounces.names[key], what, code, bounces.count[key]]
        (dead if what == "no_mailbox" and not args.with_no_mailbox else recheck).append(row)
    stem = os.path.splitext(args.files[0][:-3] if args.files[0].endswith(".gz") else args.files[0])[0]
    files = {}
    for name, rows in (("recheck", recheck), ("no-mailbox", dead)):
        path = f"{stem}-{name}.csv"
        # an older file of that name is brought up to date also when nothing is left for it
        if rows or os.path.lexists(path):
            files[name] = {"file": write_own(path, HEADER, rows), "addresses": len(rows)}
    return {"files_read": len(args.files), "logs": logs, "events": bounces.lines, "bounced_addresses": sum(classes.values()),
            "classes": classes, "delivered_after_a_bounce": delivered, "rows_without_address": without, "files": files,
            "next": "check NAME-recheck.csv with the skill clean-email-list" if recheck else "nothing to check"}, 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="read_bounces.py", description=__doc__.split("\n\n")[0])
    p.add_argument("files", nargs="+", metavar="FILE")
    p.add_argument("--column", help="the email column of an export: its header name or its number, counted from 1")
    p.add_argument("--sheet", help="the sheet of an XLSX workbook with more than one")
    p.add_argument("--with-no-mailbox", action="store_true", help="put those the receiving server called dead into the list too")
    args = p.parse_args(argv)
    return finish(lambda: run(args))


if __name__ == "__main__":
    sys.exit(main())

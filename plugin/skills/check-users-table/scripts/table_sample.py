#!/usr/bin/env python3
"""Draw a fair sample from an export of a users table, and say what its results mean for the whole table.

Python 3.11 or later, standard library only. It sends nothing and prints counts, never an address.

  table_sample.py draw FILE [--size 1000] [--column C]   write FILE's sample beside it: users-sample.csv
  table_sample.py report FILE [--column C]               after the sample was checked: the shares, each with its range

The same export gives the same sample, and a larger one holds the smaller one: so when the sample grows, only the new
addresses are checked and paid. The export itself is only read.
"""

import argparse
import math
import os
import sys

from skill_tools import Stop, api, checked_rows, finish, lists, write_own

HEADER = lists.SAMPLE_HEADER
SIZE = 1000
# fewer answers than this say little about a table
FEW = 100


def sample_path(path):
    return os.path.splitext(path)[0] + "-sample.csv"


def draw(args):
    if args.size < 1:
        raise Stop("usage", "--size must be at least 1.", api.EXIT_USAGE)
    table = lists.EmailList(args.file, args.column)
    # the name of an address is its checksum, so their order has nothing to do with the table's: the first ones are a fair draw
    chosen = sorted(table.addresses)[:args.size]
    path = write_own(sample_path(args.file), HEADER, [[n, table.addresses[key]] for n, key in enumerate(chosen, 1)])
    return {"table": lists.counts(table), "sample": {"file": path, "addresses": len(chosen)},
            "whole_table": len(chosen) == len(table.addresses), "next": "check the sample with the skill clean-email-list"}, 0


def group_of(status, action, reason):
    if status == "unknown":
        return "not_checked"
    if reason == "mailbox_full":
        return "mailbox_full"
    if status in ("invalid", "disposable"):
        return {"invalid": "dead", "disposable": "disposable"}[status]
    if action == "remove":
        return "other_remove"
    return "good" if (status, action) == ("valid", "send") else "not_sure"


def between(hits, of):
    """The 95 % range of a share (Wilson), as two numbers from 0 to 1."""
    z, share = 1.96, hits / of
    middle = share + z * z / (2 * of)
    spread = z * math.sqrt(share * (1 - share) / of + z * z / (4 * of * of))
    return max(0.0, (middle - spread) / (1 + z * z / of)), min(1.0, (middle + spread) / (1 + z * z / of))


def report(args):
    table = lists.EmailList(args.file, args.column)
    path = sample_path(args.file)
    header, rows = checked_rows(path)
    at = {name: header.index(name) for name in ("email", "ev_status", "ev_action", "ev_reason")}
    groups = {}
    for row in rows:
        name = group_of(row[at["ev_status"]], row[at["ev_action"]], row[at["ev_reason"]])
        groups[name] = groups.get(name, 0) + 1
    size = len(rows)
    known = set(table.addresses)
    cells = [row[at["email"]] for row in rows]
    # some of these files have an apostrophe in front of a cell that could start a formula
    if not all(known & {lists.key_of(cell), lists.key_of(lists.as_typed(cell))} for cell in cells):
        raise Stop("table_changed", "The export is not the one the sample was drawn from. Draw again: addresses that have a "
                   "result are not paid for again.", api.EXIT_ACTION)
    unknown = groups.pop("not_checked", 0)
    answered, whole = size - unknown, len(table.addresses)
    out = {"table": lists.counts(table), "sample": size, "with_an_answer": answered, "not_checked": unknown,
           "addresses_not_in_the_sample": whole - size}
    if not answered:
        raise Stop("no_answers", "No address of the sample got an answer yet. Check the unknown ones again later.",
                   api.EXIT_ACTION)
    shares = {}
    for name in ("dead", "disposable", "other_remove", "mailbox_full", "not_sure", "good"):
        hits = groups.get(name, 0)
        shares[name] = {"addresses": hits, "percent": round(100 * hits / answered, 1)}
        if answered < whole:
            low, high = between(hits, answered)
            shares[name]["percent_in_the_table"] = [round(100 * low, 1), round(100 * high, 1)]
            shares[name]["addresses_in_the_table"] = [max(hits, math.floor(low * whole)), math.ceil(high * whole)]
    out["shares"] = shares
    if answered < min(FEW, whole):
        out["note"] = f"Fewer than {FEW} answers: the ranges are wide. Say so, or draw a larger sample."
    return out, 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="table_sample.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("draw", "report"):
        s = sub.add_parser(name)
        s.add_argument("file")
        s.add_argument("--column", help="the email column: its header name or its number, counted from 1")
        if name == "draw":
            s.add_argument("--size", type=int, default=SIZE, help=f"how many different addresses (default {SIZE})")
    args = p.parse_args(argv)
    return finish(lambda: (draw if args.command == "draw" else report)(args))


if __name__ == "__main__":
    sys.exit(main())

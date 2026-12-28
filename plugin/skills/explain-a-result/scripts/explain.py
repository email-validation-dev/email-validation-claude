#!/usr/bin/env python3
"""Say in plain words what a result of email-validation.org means, and what your own rules make of it.

  explain.py --status valid --reason spamtrap --action remove [--rules rules.json]
  explain.py --file results.csv --row 17 [--rules rules.json]

A row is counted as a spreadsheet does: the header is row 1. Of a file only the result columns (ev_status and so on) are read;
the address is never read out. The decision by your rules is made here, not by an assistant: the same row and the same rules
always give the same answer, with the version and the number of the rule. Nothing is sent.

Python 3.11 or later, standard library only. Prints one JSON object. Exit codes: 0 done, 1 error, 2 usage.
"""

import argparse
import csv
import datetime
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELDS = ("status", "reason", "action", "checked_at")
CHOICES = ("accept", "review", "refuse")
CHANGES_SOON = ("mailbox_full", "catch_all", "role_catch_all")


class Stop(Exception):
    def __init__(self, code, message, exit_code=1):
        super().__init__(message)
        self.code, self.message, self.exit_code = code, message, exit_code


def words():
    with open(os.path.join(HERE, "assets", "answers.json"), encoding="utf-8") as f:
        return json.load(f)


def row_of(path, number):
    """The result columns of one row. Everything else in the row is dropped here."""
    with open(path, "rb") as f:
        text = f.read().decode("utf-8-sig", "replace")
    first = text.split("\n", 1)[0]
    delimiter = max(",;\t|", key=first.count)
    csv.field_size_limit(1024 * 1024)
    # the csv module finds the line ends itself: a name can hold characters that only look like one
    rows = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header = [name.strip().lower() for name in next(rows, [])]
    # a results file that was checked again has these names twice: the newest columns stand last
    at = {name[3:]: i for i, name in enumerate(header) if name[:3] == "ev_" and name[3:] in FIELDS}
    if not {"status", "reason", "action"} <= set(at):
        raise Stop("no_results", "The file has no columns ev_status, ev_reason and ev_action. Use the results file of a list.")
    for n, row in enumerate(rows, 2):
        if n == number:
            return {field: row[i].strip() if i < len(row) else "" for field, i in at.items()}
    raise Stop("no_such_row", "The file has no such row. The header is row 1.", 2)


def explain(result, book):
    status, reason, action = result["status"], result["reason"], result["action"]
    if status not in book["statuses"] or action not in book["actions"]:
        raise Stop("not_ours", "This status or action is not one of ours. Copy both as they stand in the result.")
    known = book["reasons"].get(reason)
    out = {"result": {k: v for k, v in result.items() if v}, "status_means": book["statuses"][status]["meaning"],
           "we_advise": book["actions"][action]}
    if known is None:
        out["note"] = "This skill does not know the reason. See https://email-validation.org/docs/statuses/"
        return out
    out.update(reason_means=known["meaning"], tell_the_person=known["say"], more=known["docs"])
    if reason == "mailbox_full":
        out["only_for_now"] = ("A full mailbox can take mail again later. Do not write to it now, check it again after 24 hours, and "
                               "never delete an account because of it.")
    if known["inside"]:
        out["keep_inside"] = "Do not tell the person this reason: it can be wrong about them, and it helps those who abuse forms."
    if known["status"] != status or action != known["action"]:
        out["note"] = "Our API does not give these three together. The row may have been changed: look at the original file."
    elif book["statuses"][status]["action"] != action:
        out["why_status_and_action_differ"] = ("The status says whether mail arrives. The action says whether we advise to "
                                               f"write to the address. Here the reason decides: {known['meaning']}")
    return out


def age_note(result, now):
    try:
        at = datetime.datetime.strptime(result.get("checked_at", "")[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None
    hours = (now - at.replace(tzinfo=datetime.timezone.utc)).total_seconds() / 3600
    if result["status"] == "unknown" and hours >= 1:
        return "It could not be checked then. A new check often gets an answer."
    if (result["reason"] in CHANGES_SOON or result["status"] == "catch_all") and hours >= 24:
        return "This answer is older than a day, and one of this kind can change. A new check may say something else."
    return f"This answer is {int(hours // 24)} days old. A mailbox can change in that time." if hours >= 90 * 24 else None


def read_rules(path, book):
    """{"version": "…", "rules": [{"when": {"reason": ["role_account"]}, "decision": "accept", "because": "…"}], "otherwise": {…}}"""
    try:
        with open(path, encoding="utf-8") as f:
            rules = json.load(f)
        known = {"status": book["statuses"], "reason": book["reasons"], "action": book["actions"]}
        if not isinstance(rules["version"], str) or not rules["version"].strip():
            raise ValueError("version is missing")
        if set(rules["otherwise"]) != set(book["actions"]) or not set(rules["otherwise"].values()) <= set(CHOICES):
            raise ValueError("otherwise needs one of accept, review, refuse for each of our four actions")
        for n, rule in enumerate(rules["rules"], 1):
            if rule["decision"] not in CHOICES or not isinstance(rule["because"], str) or not rule["when"]:
                raise ValueError(f"rule {n} needs when, because, and accept, review or refuse in decision")
            for field, values in rule["when"].items():
                if field not in known or not isinstance(values, list) or not values or not set(values) <= set(known[field]):
                    raise ValueError(f"rule {n} names something that is not a status, reason or action of ours")
        return rules
    except (ValueError, KeyError, TypeError, AttributeError) as err:
        raise Stop("rules_unreadable", f"The rules cannot be used: {err}. Nothing was decided.") from None


def decide(result, rules):
    """The first rule that fits, else what stands beside our action. Nothing else has a say."""
    out = {"rules_version": rules["version"]}
    for n, rule in enumerate(rules["rules"], 1):
        if all(result[field] in values for field, values in rule["when"].items()):
            out.update(decision=rule["decision"], by=f"rule {n}", because=rule["because"])
            break
    else:
        out.update(decision=rules["otherwise"][result["action"]], by="otherwise", because=f"our action is {result['action']}")
    if result["status"] == "unknown":
        out["not_checked"] = "The address was not checked. Whatever the decision is, never call it valid."
    return out


def run(args):
    book = words()
    if args.file:
        if args.row is None or args.row < 2 or args.status or args.reason or args.action:
            raise Stop("usage", "With --file give --row alone, from 2 on.", 2)
        result = row_of(args.file, args.row)
    else:
        if not (args.status and args.reason and args.action):
            raise Stop("usage", "Give --status, --reason and --action, or --file and --row.", 2)
        result = {"status": args.status, "reason": args.reason, "action": args.action, "checked_at": args.checked_at or ""}
    out = explain(result, book)
    note = age_note(result, datetime.datetime.now(datetime.timezone.utc))
    if note:
        out["age"] = note
    if args.rules:
        out["your_rules"] = decide(result, read_rules(args.rules, book))
    if args.file:
        out["row"] = args.row
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="explain.py", description=__doc__.split("\n\n")[0])
    for name in ("status", "reason", "action", "checked-at", "file", "rules"):
        p.add_argument(f"--{name}")
    p.add_argument("--row", type=int)
    try:
        out, code = run(p.parse_args(argv)), 0
    except Stop as err:
        out, code = {"error": {"code": err.code, "message": err.message}}, err.exit_code
    except (OSError, csv.Error) as err:
        out, code = {"error": {"code": "file_error", "message": getattr(err, "strerror", None) or "The file cannot be read."}}, 1
    print(json.dumps(out, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())

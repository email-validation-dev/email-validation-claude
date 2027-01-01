#!/usr/bin/env python3
"""Translates result words another service gave into ours. A word it does not know goes to review, never to "good".

  map_words.py SERVICE [--field FIELD] [--own FILE] WORD [WORD ...]
  map_words.py SERVICE                                        every word the service documents
  map_words.py other --own FILE WORD [WORD ...]               a service without a table here

--own FILE is the developer's own translation for words that are not in the table, in any language, as JSON:
{"有效": "valid", "maybe": "review"}. Its values are valid, invalid, catch_all, unknown, disposable or review. It cannot change
a word the service documents in any field, and it cannot call "unknown" or a catch-all word valid. Nothing is sent anywhere. Python 3.11 or later, standard library only.

Prints one JSON object. Per word: our `status` (or null), and `decision`: confirmed, not_confirmed, stop or review.
Exit codes: 0 done, 1 the own file is wrong, 2 usage.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# "confirmed" is only for an address the old service found to exist: whatever is not sure is never that
VERDICTS = {"valid": "confirmed", "catch_all": "not_confirmed", "unknown": "not_confirmed", "invalid": "stop",
             "disposable": "stop", None: "review"}


def plain(word):
    """`Safe to Send`, `safe-to-send` and `safe_to_send` are one word."""
    return re.sub(r"[\s-]+", "_", word.strip().lower())


def entry(status, action=None, note=None):
    out = {"status": status, "decision": "stop" if action == "remove" else VERDICTS[status]}
    if note:
        out["note"] = note
    return out


def table_of(service, field=None):
    """The words of one field, or of every field the service documents: no word means two things in them."""
    fields = service["results"]
    if field and field not in fields:
        raise SystemExit(f"{service['name']} documents the fields {', '.join(fields)}.")
    out = {}
    for name in [field] if field else fields:
        for r in fields[name]:
            out.setdefault(plain(r["word"]), entry(r["status"], r.get("action"), r.get("note")))
    return out


def not_sure(services):
    """Words that never mean a good address, whoever says so: what any service here uses for "not sure"."""
    words = {w for s in services for w, e in table_of(s).items() if e["decision"] in ("not_confirmed", "review")}
    return lambda word: word in words and not word.isdigit() or bool(re.search("unknown|catch_?all|accept_?all", word))


def own_words(path, table, unsure):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        assert isinstance(data, dict)
    except (OSError, ValueError, AssertionError):
        return None, "The own file cannot be read as a JSON object."
    out = {}
    for word, status in data.items():
        if status != "review" and status not in VERDICTS:
            return None, "A value of the own file is none of valid, invalid, catch_all, unknown, disposable, review."
        if plain(word) in table:
            return None, "The own file translates a word that the service documents. Take it out: the table counts."
        if status == "valid" and unsure(plain(word)):
            return None, "The own file calls a word valid that means \"not sure\". Use unknown, catch_all or review."
        out[plain(word)] = {**entry(None if status == "review" else status), "from": "own file"}
    return out, None


def main(argv):
    with open(os.path.join(HERE, "..", "assets", "services.json"), encoding="utf-8") as f:
        services = {s["id"]: s for s in json.load(f)["services"]}
    p = argparse.ArgumentParser(prog="map_words.py", description=__doc__.split("\n\n")[0])
    p.add_argument("service", choices=[*services, "other"])
    p.add_argument("words", nargs="*", metavar="WORD")
    p.add_argument("--field", help="the field the words come from (default: every field the service documents)")
    p.add_argument("--own", help="the developer's own translation, a JSON file")
    # Python 3.11's parse_args takes no word after an option that follows SERVICE
    args = p.parse_intermixed_args(argv)
    service = services.get(args.service)
    table = table_of(service, args.field) if service else {}
    if args.own:
        own, problem = own_words(args.own, table_of(service) if service else {}, not_sure(services.values()))
        if problem:
            print(json.dumps({"error": problem}))
            return 1
        table = {**table, **own}
    words = {w: table.get(plain(w), entry(None)) for w in args.words or table}
    unknown = [w for w in args.words if plain(w) not in table]
    print(json.dumps({"service": args.service, "words": words, "not_in_the_table": unknown}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

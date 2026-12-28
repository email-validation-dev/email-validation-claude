#!/usr/bin/env python3
"""Hand out the results of a checked CRM list in small batches, by record id, and remember which ones are written.

Python 3.11 or later, standard library only. It sends nothing. It prints record ids and results, never an address.

  crm_updates.py plan FILE --id COLUMN                     how many records there are, and how many are still to write
  crm_updates.py next FILE --id COLUMN [--count 50]        the next batch: id, status, action, reason, checked_at
  crm_updates.py done FILE --id COLUMN --batch NAME [--failed=ID …]   after the batch was written to the CRM

FILE is the list that the skill clean-email-list has checked. FILE.crm-updates.json remembers what was written, as
checksums: a run that stops goes on where it was, and after a later check only the records whose result changed come again.
"""

import argparse
import hashlib
import json
import os
import sys

from skill_tools import Stop, api, checked_rows, finish, lists

SUFFIX = ".crm-updates.json"
COUNT = 50
FIELDS = ("status", "action", "reason", "checked_at")


def digest(*parts):
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:32]


class Written:
    """FILE.crm-updates.json: {checksum of a record id: checksum of the result it has in the CRM}."""

    def __init__(self, path):
        self.path = path + SUFFIX
        self.data = {"format": 1, "written": {}, "failed": {}, "open": None}
        if os.path.lexists(self.path):
            try:
                with open(self.path, encoding="utf-8") as f:
                    data = json.load(f)
                ok = data["format"] == 1 and isinstance(data["written"], dict) and isinstance(data["failed"], dict)
                data["open"]
            except (OSError, ValueError, KeyError, TypeError):
                ok = False
            if not ok:
                raise Stop("state_unreadable", f"{os.path.basename(self.path)} cannot be read, so it is not known what was "
                           "written. Ask the person before you move it away: then every record is written again.")
            self.data = data

    def save(self):
        lists.write_file(self.path, json.dumps(self.data, indent=1).encode("utf-8") + b"\n", replace=True)


def result_in(row, at):
    """The result of a row, in the words of our API: any other one is left empty."""
    known = (("status", api.STATUSES), ("action", api.ACTIONS), ("reason", api.REASONS))
    return {**{field: row[at[field]] if row[at[field]] in words else "" for field, words in known},
            "checked_at": lists.time_of(row[at["checked_at"]])}


def records(path, column):
    """({checksum of the id: record}, rows without an id or a result). An id that stands twice is an error."""
    header, rows = checked_rows(path)
    names = [i for i, name in enumerate(header) if lists.header_name(column) in (
        lists.header_name(name), lists.header_name(lists.as_typed(name)))]
    if len(names) != 1:
        raise Stop("column_not_found", "The list has no column of that name, or more than one.", api.EXIT_USAGE)
    at = {field: header.index(f"ev_{field}") for field in FIELDS}
    out, without = {}, 0
    for row in rows:
        record = lists.as_typed(row[names[0]]).strip()
        result = result_in(row, at)
        if not record or not result["status"]:
            without += 1
            continue
        if "@" in record or "\uff20" in record:
            raise Stop("id_is_address", "This column holds addresses, and an id is shown in the chat. Nothing was shown. Ask the "
                       "person for the column with the CRM's record id.", api.EXIT_USAGE)
        if digest(record) in out:
            raise Stop("id_not_unique", "The same id stands in more than one row, so it is not the CRM's record id. Ask the "
                       "person which column is.", api.EXIT_USAGE)
        out[digest(record)] = {"id": record, **result}
    return out, without


def result_of(record):
    return digest(*(record[field] for field in FIELDS))


def run(args):
    found, without = records(args.file, args.id)
    written = Written(args.file)
    data = written.data
    left = [key for key, r in found.items() if data["written"].get(key) != result_of(r)]
    fresh = [key for key in left if data["failed"].get(key) != result_of(found[key])]
    if args.command == "plan":
        statuses = {}
        for r in found.values():
            statuses[r["status"]] = statuses.get(r["status"], 0) + 1
        return {"records": len(found), "statuses": statuses, "rows_without_id_or_result": without,
                "written": len(found) - len(left), "failed": len(left) - len(fresh), "to_write": len(fresh)}, 0
    if args.command == "next":
        if args.count < 1:
            raise Stop("usage", "--count must be at least 1.", api.EXIT_USAGE)
        batch = (left if args.failed_ones else fresh)[:args.count]
        if not batch:
            return {"batch": None, "records": [], "failed": len(left), "note": "Nothing is left to write."}, 0
        # the name holds the ids and the results: a batch that was not confirmed comes again under the same name
        data["open"] = {"batch": digest(*(k + result_of(found[k]) for k in batch))[:12],
                        "records": {k: result_of(found[k]) for k in batch}}
        written.save()
        return {"batch": data["open"]["batch"], "records": [found[k] for k in batch], "left_after_it": len(fresh) - len(batch)
                if not args.failed_ones else len(left) - len(batch)}, 0
    if not data["open"] or data["open"]["batch"] != args.batch:
        raise Stop("batch_unknown", "This is not the batch that next gave last. Run next again.", api.EXIT_USAGE)
    batch = data["open"]["records"]
    failed = {digest(i.strip()) for i in args.failed}
    if not failed <= set(batch):
        raise Stop("usage", "--failed names an id that is not in this batch. Nothing was noted.", api.EXIT_USAGE)
    for key, result in batch.items():
        (data["failed"] if key in failed else data["written"])[key] = result
        if key not in failed:
            data["failed"].pop(key, None)
    data["open"] = None
    written.save()
    return {"noted": len(batch) - len(failed), "failed": len(failed)}, 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="crm_updates.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("plan", "next", "done"):
        s = sub.add_parser(name)
        s.add_argument("file")
        s.add_argument("--id", required=True, help="the header of the column with the CRM's record id")
        if name == "next":
            s.add_argument("--count", type=int, default=COUNT, help=f"records in the batch (default {COUNT})")
            s.add_argument("--failed-ones", action="store_true", help="include the records whose update failed before")
        if name == "done":
            s.add_argument("--batch", required=True)
            s.add_argument("--failed", action="extend", nargs="*", default=[], metavar="ID",
                           help="an id the CRM refused; --failed=ID, once for each, takes one that starts with a minus")
    args = p.parse_args(argv)
    return finish(lambda: run(args))


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Find lines in a project, or in a change, that may spoil email addresses.

  find_email_code.py [FOLDER]                              every file of the project
  git diff main... | find_email_code.py --diff             only the lines a change adds

It looks for four things: a "+" tag that is cut off, an address that is put in lower case, a pattern that lets only a to z into the
domain, and a pattern that lets only short endings through. A place it names is a question, not a mistake: read the code there.
It names files and lines and never prints one, because a key can stand in it. It opens no .env and the like, and sends nothing.

Python 3.11 or later, standard library only. Prints one JSON object. Exit codes: 0 done, 2 usage.
"""

import argparse
import json
import os
import re
import sys

SKIP_FOLDERS = {".git", ".hg", ".svn", "node_modules", "vendor", "dist", "build", "out", "target", ".next", ".venv", "venv",
                "__pycache__", "coverage"}
CODE = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".astro", ".html", ".py", ".rb", ".php", ".go",
        ".java", ".kt", ".kts", ".scala", ".cs", ".fs", ".vb", ".rs", ".swift", ".dart", ".ex", ".exs", ".erl", ".pl", ".lua", ".sql",
        ".prisma", ".graphql", ".gql", ".c", ".cc", ".cpp", ".h", ".m", ".sh", ".ps1", ".erb", ".twig", ".liquid")
MAX_BYTES = 1024 * 1024
MAX_PLACES = 300

ABOUT_MAIL = re.compile(r"e-?mail|mailbox|recipient|local_?part|\buser_?name\b|\blogin\b|@", re.I)
KINDS = {
    "plus_tag_cut": (
        re.compile(r"""(?:split|explode|partition|indexOf|index|strpos|strtok|IndexOf|Split|Index|Cut|find|locate|substring_index)\s*\(?[^)\n]{0,60}['"`/]\\?\+['"`/]"""
                   r"""|\\\+(?:\.|\[\^@\]|\[\^\\s@\]|\\w)[*+]\??\)?(?:\(\?=)?@"""),
        "plus_tag", "Is the tag cut off before the address is stored or written to? Cutting it to find doubles sends mail to another address."),
    "lower_case": (
        re.compile(r"""\.to(?:Locale)?LowerCase\(|\.lower\(\)|\.casefold\(|\bstrtolower\(|\bmb_strtolower\(|\.downcase\b|\bToLower(?:Invariant)?\(|"""
                   r"""\bLOWER\s*\(|\.lowercase\(|\.lowercased\(|\bto_lowercase\(|\bString\.downcase\("""),
        "capitals_before_the_at", "Is the changed text stored or sent to? The part before the @ belongs to the receiving server. For comparing it is fine."),
    "ascii_domain": (
        re.compile(r"""@\)?(?:\(\?:|\()*\[(?!\^)[^\]\n]*[aA]-[zZ][^\]\n]*\]"""),
        "international_domain", "Does the pattern refuse a domain with letters such as ü or 例? Let the domain hold any letter, or test only for one @ with text on both sides."),
    "short_ending": (
        re.compile(r"""\\?\.\)?\(?\[[^\]\n]*[aA]-[zZ][^\]\n]*\]\{2,(?:[2-9]|1\d)\}|\\\.\((?:\?:)?(?:com|net|org)\|"""),
        "long_ending", "Does the pattern refuse a longer or a newer ending? The last part of a domain can have 63 characters."),
}


def kinds_in(line):
    if len(line) > 2000 or not ABOUT_MAIL.search(line):
        return []
    return [name for name, (pattern, _, _) in KINDS.items() if pattern.search(line)]


def in_project(folder):
    """[(file, line number, kind)], files that were not read."""
    places, skipped = [], 0
    for base, folders, names in os.walk(folder):
        folders[:] = sorted(f for f in folders if f not in SKIP_FOLDERS)
        for name in sorted(names):
            if not name.lower().endswith(CODE) or ".min." in name:
                continue
            path = os.path.join(base, name)
            if os.path.islink(path) or os.path.getsize(path) > MAX_BYTES:
                skipped += 1
                continue
            with open(path, encoding="utf-8", errors="replace") as f:
                for n, line in enumerate(f, 1):
                    places += [(os.path.relpath(path, folder).replace(os.sep, "/"), n, kind) for kind in kinds_in(line)]
    return places, skipped


def in_change(lines):
    """The same for the lines a unified diff adds."""
    places, name, number, left = [], None, 0, 0
    for line in lines:
        hunk = re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line) if left <= 0 else None
        if hunk:
            number = int(hunk.group(2))
            left = int(hunk.group(1) or 1) + int(hunk.group(3) or 1)
        elif left > 0:
            if line.startswith("\\"):
                continue
            left -= 2 if line[:1] not in ("+", "-") else 1
            if line.startswith("+") and name:
                places += [(name, number, kind) for kind in kinds_in(line[1:])]
            number += not line.startswith("-")
        elif line.startswith("+++ "):
            target = line[4:].split("\t")[0].strip().strip('"')
            name = None if target == "/dev/null" else re.sub(r"^b/", "", target)
            if name and (not name.lower().endswith(CODE) or SKIP_FOLDERS & set(name.split("/"))):
                name = None
    return places, 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="find_email_code.py", description=__doc__.split("\n\n")[0])
    p.add_argument("folder", nargs="?", default=".")
    p.add_argument("--diff", action="store_true", help="read a unified diff from standard input")
    args = p.parse_args(argv)
    if args.diff:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        places, skipped = in_change(sys.stdin)
    elif os.path.isdir(args.folder):
        places, skipped = in_project(args.folder)
    else:
        print(json.dumps({"error": {"code": "usage", "message": "There is no such folder."}}))
        return 2
    found = {kind for _, _, kind in places}
    print(json.dumps({
        "places": [{"file": file, "line": line, "kind": kind} for file, line, kind in places[:MAX_PLACES]],
        "more_places": max(0, len(places) - MAX_PLACES),
        "ask": {kind: {"question": KINDS[kind][2], "case": KINDS[kind][1]} for kind in KINDS if kind in found},
        "files_not_read": skipped,
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

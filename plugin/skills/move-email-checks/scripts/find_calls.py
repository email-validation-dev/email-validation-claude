#!/usr/bin/env python3
"""Finds the places of a project that call another email verification service, and those that read its words.

  find_calls.py [FOLDER]      the project's folder, or a part of it (default: the current one)

It only reads. It never opens a file that may hold secrets (.env and the like: they are only named) and never prints a line of
a file, because an old API key can stand in it: each place is a file, a line number and what was found there. Python 3.11 or
later, standard library only. Prints one JSON object. Exit codes: 0 done (also when nothing was found), 2 usage.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_FOLDERS = {".git", ".hg", ".svn", "node_modules", "bower_components", "vendor", "venv", ".venv", "env", "__pycache__", "dist",
                "build", "target", "coverage", ".next", ".nuxt", ".cache", "Pods"}
SECRET = re.compile(r"^\.env|^\.envrc$|\.(pem|key|p12|pfx|jks|keystore)$|^(credentials|secrets?)(\.|$)|^\.(npmrc|netrc|pypirc)$", re.I)
LOCKS = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "composer.lock", "Gemfile.lock", "poetry.lock", "uv.lock", "go.sum",
         "bun.lock", "Cargo.lock"}
MAX_FILE = 1024 * 1024
MAX_PLACES = 500


def load_services():
    with open(os.path.join(HERE, "..", "assets", "services.json"), encoding="utf-8") as f:
        return json.load(f)["services"]


def patterns(service):
    """(what, pattern): the service's hosts, its packages in quotes or after an import, and its words for "not sure"."""
    out = [("host", re.compile("|".join(re.escape(h) for h in service["hosts"]), re.I))]
    names = "|".join(re.escape(p) for p in service["packages"])
    if names:
        out.append(("package", re.compile(rf"""["'<]({names})["'>/:@]|^\s*(?:import|from|require|use|gem|go get)\b.*\b({names})\b"""
                                          rf"|^\s*({names})\s*(?:[=<>~!^]=?|$)", re.I)))
    unsure = sorted({r["word"] for rows in service["results"].values() for r in rows
                     if r["status"] in (None, "unknown", "catch_all") and not r["word"].isdigit()})
    unsure += [w for w in ("send_transactional", "sendex", "toxicity", "quality") if any(w in f[0] for f in service["fields"])]
    out.append(("word", re.compile(rf"""["'`]({"|".join(map(re.escape, unsure))})["'`]|\b(send_transactional|sendex|toxicity)\b""")))
    return out


def files_of(folder):
    """(path, readable): every file below the folder; links are not followed."""
    for base, folders, names in os.walk(folder):
        folders[:] = sorted(d for d in folders if d not in SKIP_FOLDERS and not os.path.islink(os.path.join(base, d)))
        for name in sorted(names):
            path = os.path.join(base, name)
            if not os.path.islink(path):
                yield path, not SECRET.search(name)


def lines_of(path):
    try:
        if os.path.getsize(path) > MAX_FILE:
            return None
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return None
    return None if b"\x00" in raw[:4096] else raw.decode("utf-8", "replace").splitlines()


def search(folder):
    services = [(s, patterns(s)) for s in load_services()]
    places, closed, skipped, found = [], [], 0, {}
    for path, readable in files_of(folder):
        shown = os.path.relpath(path, folder)
        if not readable:
            closed.append(shown)
            continue
        if os.path.basename(path) in LOCKS:
            continue
        lines = lines_of(path)
        if lines is None:
            skipped += 1
            continue
        for service, rules in services:
            hits = [(n, what, m) for n, line in enumerate(lines, 1) for what, rule in rules for m in [rule.search(line)] if m]
            # a word alone, such as "unknown", says nothing: it counts beside the service itself
            if not any(what != "word" for _, what, _ in hits):
                hits = []
            for n, what, m in hits:
                found[service["id"]] = found.get(service["id"], 0) + 1
                place = {"service": service["id"], "file": shown, "line": n, "found": what}
                if what == "word":
                    place["word"] = m.group(1) or m.group(2)
                places.append(place)
    return {"services": found, "places": places[:MAX_PLACES], "more_places": max(0, len(places) - MAX_PLACES),
            "not_opened": closed, "too_large_or_binary": skipped}


def main(argv):
    if len(argv) > 1 or argv and (argv[0].startswith("-") or not os.path.isdir(argv[0])):
        print(__doc__.split("\n\n")[1].strip(), file=sys.stderr)
        return 2
    print(json.dumps(search(argv[0] if argv else "."), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

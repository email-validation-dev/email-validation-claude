"""What the scripts of these skills share: the reader, the region and the files of the skill clean-email-list.

That skill has to lie beside this one, in the same folder of skills: it checks the lists and remembers what was paid for.
"""

import csv
import io
import json
import os
import sys

_SKILLS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(_SKILLS, "clean-email-list", "scripts"))

try:
    import clean_list as lists
except ImportError:
    print(json.dumps({"error": {"code": "skill_missing", "message": "The skill clean-email-list has to lie beside this one. "
                                "It is in the same download: https://email-validation.org/docs/guides/agent-skills/"}}, indent=2))
    sys.exit(1)

api = lists.api
Stop = lists.Stop


def write_own(path, header, rows):
    """Writes a CSV file, and no cell of it starts a formula. One of that name is replaced only when it has our header: a
    file of the person's stays."""
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(header)
    first = out.getvalue().encode("utf-8")
    writer.writerows([lists._safe(c) if isinstance(c, str) else c for c in row] for row in rows)
    if os.path.lexists(path):
        ours = False
        if os.path.isfile(path) and not os.path.islink(path):
            with open(path, "rb") as f:
                ours = f.read(len(first)) == first
        if not ours:
            raise Stop("file_exists", f"{os.path.basename(path)} exists and is not from this script. Ask the person to move it.",
                       api.EXIT_ACTION)
    lists.write_file(path, out.getvalue().encode("utf-8"), replace=True)
    return path


def checked_rows(path):
    """(header, rows) of the files that clean-email-list wrote for the list: all its rows, each with its result."""
    state = lists.State(path)
    if state.data is None or not state.data["files"]:
        raise Stop("not_checked", "This list has no results yet. Check it with the skill clean-email-list first.", api.EXIT_ACTION)
    header, rows, size = None, [], len(lists.RESULT_COLUMNS)
    for entry in state.data["files"].values():
        name = os.path.join(os.path.dirname(os.path.abspath(path)), os.path.basename(str(entry.get("name"))))
        try:
            with open(name, "rb") as f:
                table = lists.read_table(name, f.read())
        except FileNotFoundError:
            table = None
        if table is None or not table.rows or tuple(table.rows[0][-size:]) != lists.RESULT_COLUMNS or (
                header is not None and table.rows[0] != header):
            raise Stop("files_changed", f"{os.path.basename(name)} is missing or was changed. Run clean of the skill "
                       "clean-email-list again: it writes the files anew and costs nothing.", api.EXIT_ACTION)
        header = table.rows[0]
        rows += [row + [""] * (len(header) - len(row)) for row in table.rows[1:]]
    return header, rows


def finish(command):
    """Runs the command, prints its one JSON object and gives the exit code."""
    try:
        result, code = command()
    except Stop as err:
        result, code = err.as_json(), err.exit_code
    except api.ApiError as err:
        result, code = err.as_json(), lists.exit_code_of(err)
    except OSError as err:
        result, code = {"error": {"code": "file_error", "message": err.strerror or "The file cannot be used."}}, api.EXIT_ERROR
    print(json.dumps(result, indent=2))
    return code

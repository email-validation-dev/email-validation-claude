#!/usr/bin/env python3
"""Clean a list of email addresses (CSV, text or XLSX) with the email-validation.org bulk API.

Python 3.11 or later, standard library only. The API key is read from the EV_API_KEY environment variable, never from
the command line. The original file is only read; every new file is written beside it, never over a file of yours.

  clean_list.py check FILE --us | --eu [--column C] [--sheet S]   show the cost; starts nothing and spends nothing
  clean_list.py clean FILE --approve CREDITS                 start what "check" showed, wait, write the files
  clean_list.py check FILE --retry                           show the cost of checking the "unknown" addresses again
  clean_list.py check FILE --new                             show the cost without those of a day ago (also with --retry)
  clean_list.py clean FILE --no-check                        after a "no": start nothing, write the files from the answers
  clean_list.py clean FILE --exact                           also write contacts-clean-exact.csv, for a tool and no spreadsheet

"check" sends the addresses of the list, and no other column, to our API as a list that is not started. "clean" starts
it only when --approve is exactly the number of credits "check" showed; run it again with the same words while it
answers with exit code 4. --approve 0 is the yes to a check that costs nothing. --no-check starts nothing; it writes the
files when every address has an answer. For contacts.csv it writes contacts-clean.csv, contacts-review.csv, contacts-retry.csv,
contacts-removed.csv and contacts-duplicates.csv: every row with an address is in exactly one of them. In all of them a cell that
a spreadsheet would run as a formula has an apostrophe in front; addresses and plain telephone numbers in the clean file never
have one of ours. --exact adds the rows of the clean file with every cell under the header as it came: import that file, never open it in a
spreadsheet.

FILE.email-check.json keeps the ids of the list's checks and no address, so that a list is never paid for twice: an
address that has a result is not sent again, a new or changed one is. A full mailbox and a catch-all count for 24 hours:
after that the next "check" counts them in again. Keep the file beside the list.

Every command prints one JSON object with counts and file names, never an address. Exit codes: 0 done, 1 error, 2 usage,
3 a person has to act (approve the cost, buy credits), 4 not finished: run the same command again.

The addresses go only to https://api.email-validation.org (--us or EV_REGION=us) or to
https://api-eu.email-validation.org (--eu or EV_REGION=eu). Without a region nothing is sent. A list keeps the region it was
first checked in.
"""

import argparse
import csv
import datetime
import hashlib
import io
import json
import os
import posixpath
import re
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import xml.parsers.expat
import zipfile

import validate_list as api

VERSION = "1.5.10"
STATE_SUFFIX = ".email-check.json"
STATE_FORMAT = 1
# the credits of an "unknown" result come back, but a mail server that refused to answer needs time before the next try
RETRY_AFTER_S = 3600
# how long a full mailbox and a catch-all count, as in our API: they may soon be another answer
ASK_AGAIN_S = 24 * 3600
MAX_TRIES = 3
MAX_COLUMNS = 512
MAX_ADDRESS = 320
MAX_ROWS = 1_000_000
MAX_CELL = 1024 * 1024
MAX_XLSX_PART = 1024 * 1024 * 1024
RESULT_COLUMNS = ("ev_status", "ev_action", "ev_reason", "ev_did_you_mean", "ev_checked_at")
# how a check can end without results; "expired" too when it was never started
ENDED = ("failed", "cancelled", "expired")
# what our test address for a typo suggests: the one suggestion of ours with another name
TEST_SUGGESTION = "accepted@sandbox.email-validation.org"
# answers of our API that say no: a person has to act, and the same command would get the same answer
FOR_A_PERSON = ("unauthorized", "forbidden", "forbidden_origin", "insufficient_credits", "key_daily_cap", "conflict",
                "payload_too_large")
# answers of our API that say "not now": nothing was done
NOT_NOW = ("rate_limited", "abuse_throttled")
# why a list that waits can never start any more: it is uploaded again (free)
CANNOT_START = ("upload_expired", "invalid_key", "forbidden_scope")
# the first columns of the lists our other scripts write
SAMPLE_HEADER = ["sample", "email"]
BOUNCES_HEADER = ["email", "bounce_class", "bounce_code", "bounces"]
# only a file of these kinds is a list: any other may hold what must never leave the computer
LIST_FILES = (".csv", ".txt", ".xlsx")
BUCKETS = ("clean", "review", "retry", "removed", "duplicates")
# the clean file once more, with no apostrophe of ours: only when it is asked for
EXACT = "clean-exact"
EMAIL_HEADERS = ("email", "e-mail", "email address", "e-mail address", "emailaddress", "email_address", "mail")


class Stop(api.ApiError):
    """A refusal of this script itself: nothing was sent or written because of it."""

    def __init__(self, code, message, exit_code=api.EXIT_ERROR, **details):
        super().__init__(None, code, message)
        self.exit_code, self.details = exit_code, details

    def as_json(self):
        return {"error": {"code": self.code, "message": self.message}, **self.details}


# --- reading the list ------------------------------------------------------------------------------------------------


class Table:
    """The rows of a file as text cells. `delimiter` is what the new files are written with."""

    def __init__(self, rows, delimiter, bom, from_xlsx):
        self.rows, self.delimiter, self.bom, self.from_xlsx = rows, delimiter, bom, from_xlsx


def read_table(path, raw, sheet=None):
    if raw[:4] == b"PK\x03\x04":
        return Table(read_xlsx(raw, sheet), ",", True, True)
    if raw[:4] == b"\xd0\xcf\x11\xe0" or b"\x00" in raw[:4096] and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise Stop("unsupported_file", "Only CSV, text and XLSX files can be read. Save the list as CSV or XLSX (without "
                   "a password) and use that file.")
    if sheet is not None:
        raise Stop("usage", "--sheet is for XLSX files.", api.EXIT_USAGE)
    text, bom = decode(raw)
    delimiter = guess_delimiter(text)
    csv.field_size_limit(MAX_CELL)
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))
    except csv.Error as err:
        raise Stop("invalid_csv", f"The file is not a valid CSV: {err}.") from None
    return Table(rows, delimiter, bom, False)


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        encodings = ("utf-16",)
    else:
        encodings = ("utf-8-sig", "cp1252")
    for encoding in encodings:
        try:
            # a file that was not plain UTF-8 gets a byte order mark, so that a spreadsheet reads the new files right
            return raw.decode(encoding), encoding != "utf-8-sig" or raw[:3] == b"\xef\xbb\xbf"
        except UnicodeDecodeError:
            continue
    raise Stop("unsupported_file", "The file's text encoding is not known. Save it as CSV in UTF-8.")


def guess_delimiter(text):
    """The separator that splits the first lines into the same number of cells; a comma when none does."""
    sample = [line for line in text[:64 * 1024].splitlines()[:50] if line.strip()]
    best, columns = ",", 1
    for delimiter in (",", ";", "\t", "|"):
        try:
            widths = {len(row) for row in csv.reader(sample[:-1] or sample, delimiter=delimiter)}
        except csv.Error:
            continue
        if len(widths) == 1 and max(widths) > columns:
            best, columns = delimiter, max(widths)
    if columns == 1 and sample:
        counts = {d: sample[0].count(d) for d in (",", ";", "\t", "|")}
        best = max(counts, key=counts.get) if max(counts.values()) else ","
    return best


class _Xml:
    """One part of an XLSX read with expat: a document type (and so any entity of its own) is refused."""

    def __init__(self, archive, name):
        try:
            info = archive.getinfo(name)
        except KeyError:
            raise Stop("unsupported_file", "The XLSX file is incomplete. Save it again and use the new file.") from None
        if info.file_size > MAX_XLSX_PART:
            raise Stop("too_large", "The XLSX file is too large to read here. Save the sheet as CSV.")
        self.archive, self.name = archive, name

    def parse(self, start, end=None, text=None):
        parser = xml.parsers.expat.ParserCreate()
        parser.buffer_text = True

        def refuse(*_):
            raise Stop("unsupported_file", "The XLSX file holds a document type, which no spreadsheet program writes.")

        parser.StartDoctypeDeclHandler = refuse
        parser.StartElementHandler = lambda tag, attrs: start(tag.rsplit(":", 1)[-1], attrs)
        if end:
            parser.EndElementHandler = lambda tag: end(tag.rsplit(":", 1)[-1])
        if text:
            parser.CharacterDataHandler = text
        try:
            with self.archive.open(self.name) as part:
                parser.ParseFile(part)
        except (xml.parsers.expat.ExpatError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError):
            raise Stop("unsupported_file", "The XLSX file cannot be read (damaged, or locked with a password).") from None


def read_xlsx(raw, wanted):
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise Stop("unsupported_file", "The XLSX file is damaged. Save it again and use the new file.") from None
    names = set(archive.namelist())
    if "xl/workbook.xml" not in names:
        raise Stop("unsupported_file", "This is not an XLSX file. Save the list as CSV or XLSX.")
    sheets, date1904 = [], [False]

    def workbook(tag, attrs):
        if tag == "sheet":
            rel = next((v for k, v in attrs.items() if k.endswith(":id")), None)
            sheets.append((attrs.get("name", ""), rel))
        elif tag == "workbookPr":
            date1904[0] = attrs.get("date1904") in ("1", "true")

    _Xml(archive, "xl/workbook.xml").parse(workbook)
    targets = {}
    _Xml(archive, "xl/_rels/workbook.xml.rels").parse(
        lambda tag, attrs: targets.update({attrs.get("Id"): attrs.get("Target", "")}) if tag == "Relationship" else None)
    # the names come from the file: only their beginning, on one line, goes to the assistant
    listed = [re.sub(r"[^\w .-]", "?", name)[:40] for name, _ in sheets[:20]]
    if wanted is None and len(sheets) != 1:
        raise Stop("sheet_needed", "The workbook has more than one sheet: give the number of the one with the list with --sheet.",
                   api.EXIT_USAGE, sheets=listed)
    chosen = [rel for name, rel in sheets if wanted is None or name == wanted]
    if not chosen and wanted.isdigit() and 1 <= int(wanted) <= len(sheets):
        chosen = [sheets[int(wanted) - 1][1]]
    if not chosen:
        raise Stop("sheet_not_found", "The workbook has no sheet of that name.", api.EXIT_USAGE,
                   sheets=listed)
    target = targets.get(chosen[0], "")
    part = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
    shared = _shared_strings(archive) if "xl/sharedStrings.xml" in names else []
    dates = _date_styles(archive) if "xl/styles.xml" in names else set()
    return _sheet_rows(archive, part, shared, dates, date1904[0])


def _shared_strings(archive):
    out, parts, state = [], [], {"text": False, "skip": 0}

    def start(tag, _):
        if tag == "si":
            parts.clear()
        elif tag == "rPh":  # the reading aid of an East Asian text, not part of it
            state["skip"] += 1
        state["text"] = tag == "t" and state["skip"] == 0

    def end(tag):
        if tag == "si":
            out.append("".join(parts))
        elif tag == "rPh":
            state["skip"] -= 1
        elif tag == "t":
            state["text"] = False

    _Xml(archive, "xl/sharedStrings.xml").parse(start, end, lambda s: parts.append(s) if state["text"] else None)
    return out


def _date_styles(archive):
    """The cell styles that show a number as a date or time: {style index}."""
    custom, styles, state = {}, [], {"in": False}

    def start(tag, attrs):
        if tag == "numFmt":
            code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", attrs.get("formatCode", ""))
            custom[attrs.get("numFmtId")] = bool(re.search(r"[ymdhs]", code, re.I)) and "general" not in code.lower()
        elif tag == "cellXfs":
            state["in"] = True
        elif tag == "xf" and state["in"]:
            styles.append(attrs.get("numFmtId", "0"))

    def end(tag):
        if tag == "cellXfs":
            state["in"] = False

    _Xml(archive, "xl/styles.xml").parse(start, end)
    builtin = {str(n) for n in (*range(14, 23), 45, 46, 47)}
    return {i for i, fmt in enumerate(styles) if custom.get(fmt, fmt in builtin)}


def _cell_text(kind, value, style, shared, dates, date1904):
    if kind == "s":
        try:
            return shared[int(value)]
        except (ValueError, IndexError):
            raise Stop("unsupported_file", "The XLSX file is damaged. Save it again and use the new file.") from None
    if kind == "b":
        return "TRUE" if value == "1" else "FALSE"
    if kind in ("str", "inlineStr", "e", "d") or value == "":
        return value
    try:
        number = float(value)
        if style in dates and 0 <= number < 2958466:
            day = datetime.datetime(1904, 1, 1) if date1904 else datetime.datetime(1899, 12, 30)
            moment = day + datetime.timedelta(seconds=round(number * 86400))
            if number < 1:
                return moment.strftime("%H:%M:%S")
            return moment.strftime("%Y-%m-%d" if number == int(number) else "%Y-%m-%d %H:%M:%S")
        return str(int(number)) if number == int(number) and abs(number) < 1e15 else value
    except (ValueError, OverflowError):
        return value


def _sheet_rows(archive, part, shared, dates, date1904):
    rows, row, text = [], {}, []
    cell = {"column": -1, "kind": "", "style": 0, "take": False}

    def start(tag, attrs):
        if tag == "row":
            row.clear()
            cell["column"] = -1
        elif tag == "c":
            letters = re.match(r"[A-Z]+", attrs.get("r", ""))
            column = cell["column"] + 1
            if letters:
                column = 0
                for letter in letters.group():
                    column = column * 26 + ord(letter) - 64
                column -= 1
            if column >= MAX_COLUMNS:
                raise Stop("too_large", f"The sheet has more than {MAX_COLUMNS} columns. Keep only those you need.")
            cell.update(column=column, kind=attrs.get("t", "n"), style=int(attrs.get("s", "0") or 0))
            text.clear()
        cell["take"] = tag in ("v", "t")

    def end(tag):
        if tag == "c":
            value = _cell_text(cell["kind"], "".join(text), cell["style"], shared, dates, date1904)
            if value != "":
                row[cell["column"]] = value
        elif tag == "row":
            if len(rows) > MAX_ROWS:
                raise Stop("too_large", f"The sheet has more than {MAX_ROWS} rows. Split it.")
            rows.append([row.get(i, "") for i in range(max(row) + 1)] if row else [])
        cell["take"] = False

    _Xml(archive, part).parse(start, end, lambda s: text.append(s) if cell["take"] else None)
    return rows


# --- finding the addresses -------------------------------------------------------------------------------------------

_ANGLE = re.compile(r"<([^<>\s]+@[^<>\s]+)>\s*$")
# What may be one plain address, the only kind of cell that is ever sent. A link, a path, a setting (NAME=value) or a text
# is none: such a cell may hold a password. Its row goes to the review file.
_PLAIN = re.compile(r"[^\s@:/\\=<>()\[\],;\"]+@[^\s@:/\\=<>()\[\],;\"]+[.\u3002\uff0e\uff61][^\s@:/\\=<>()\[\],;\"]+")


def address_of(cell):
    """The address in a cell as our API reads it: without "mailto:" and without the name in "Name <address>"."""
    value = cell.strip()
    if value[:7].lower() == "mailto:":
        value = value[7:].strip()
    found = _ANGLE.search(value) if value.endswith(">") else None
    return found.group(1) if found else value


def address_key(address):
    """An address as two are compared: before the "@" A to Z in lower case, the domain in lower case. A domain's letters
    from U+0530 on stay as typed: which of them have a capital depends on the version of Python."""
    text = address.strip()
    at = text.rfind("@") + 1
    name = text[:at].translate({c: c + 32 for c in range(65, 91)})
    domain = re.sub("[^\u0530-\u1dff\u1f00-\U0010ffff]+", lambda typed: typed[0].lower(), text[at:])
    own = "\u03c2" in domain or domain != unicodedata.normalize("NFC", domain)
    return name + (text[at:] + " " if own else domain)


def key_of(address):
    """The name of an address in the upload: a checksum, so that results are joined by it and not by position."""
    return hashlib.sha256(address_key(address).encode("utf-8")).hexdigest()[:32]


def header_name(cell):
    return cell.strip().lower()


def find_column(rows, wanted):
    """(index of the email column, whether the first row is a header). Never a guess between two columns."""
    width = max(len(row) for row in rows)
    first = rows[0] + [""] * (width - len(rows[0]))
    if wanted is not None:
        # a person reads the name in a file of ours, where it can have an apostrophe in front
        matches = [i for i, name in enumerate(first) if header_name(wanted) in (header_name(name), header_name(_safe(name)))]
        if len(matches) > 1:
            raise Stop("column_ambiguous", "More than one column has that name: give its number.", api.EXIT_USAGE)
        if matches:
            return matches[0], True
        if wanted.isdigit() and 1 <= int(wanted) <= width:
            index = int(wanted) - 1
            return index, "@" not in first[index]
        raise Stop("column_not_found", "The list has no such column.", api.EXIT_USAGE, columns=width)
    filled = [0] * width
    for row in rows[:1000]:
        for i, cell in enumerate(row):
            filled[i] += "@" in cell
    candidates = [i for i in range(width) if filled[i]]
    named = [i for i in candidates if header_name(first[i]) in EMAIL_HEADERS]
    if len(named) == 1:
        return named[0], True
    if len(candidates) == 1:
        return candidates[0], "@" not in first[candidates[0]]
    if not candidates:
        raise Stop("no_addresses", "No column with email addresses was found. Name it with --column.", api.EXIT_USAGE)
    raise Stop("column_ambiguous", "More than one column holds email addresses. Ask the person which one to check and "
               "give its number with --column.", api.EXIT_USAGE, columns=[i + 1 for i in candidates])


class EmailList:
    """The list: its header, its rows, and each row's address key ("" for a row without an address).

    Every script of these skills reads a list here, so what is no list or no address stops here, before anything is sent
    or written: another kind of file, also behind a link with the name of a list, and a cell that is no plain address."""

    def __init__(self, path, column=None, sheet=None, kinds=LIST_FILES):
        for name in (path, os.path.realpath(path)):
            if os.path.splitext(name)[1].lower() not in kinds:
                raise Stop("unsupported_file", "A list is a .csv, .txt or .xlsx file, and no link to another kind of file. "
                           "Nothing was sent. Save the list as one of them.")
        with open(path, "rb") as f:
            raw = f.read()
        self.path = path
        self.table = read_table(path, raw, sheet)
        rows = [row for row in self.table.rows if any(cell.strip() for cell in row)]
        header_guarded, self.guarded = guarded(path, rows[0] if rows else [])
        if header_guarded:
            rows[0] = [as_typed(cell) for cell in rows[0]]
        self.blank_lines = len(self.table.rows) - len(rows)
        if not rows:
            raise Stop("empty_list", "The list is empty.")
        if len(rows) > MAX_ROWS + 1:
            raise Stop("too_large", f"The list has more than {MAX_ROWS} rows. Split it.")
        self.column, has_header = find_column(rows, column)
        self.width = max(len(row) for row in rows)
        header = rows[0] if has_header else []
        self.header = [header[i] if i < len(header) and header[i].strip() else self._name(i) for i in range(self.width)]
        self.rows = rows[1:] if has_header else rows
        if self.guarded:
            self.rows = [[typed_address(c) if i == self.column else c for i, c in enumerate(row)] for row in self.rows]
        self.addresses, self.keys = {}, []
        for row in self.rows:
            address = address_of(row[self.column]) if self.column < len(row) else ""
            address = address if len(address) <= MAX_ADDRESS and _PLAIN.fullmatch(address) else ""
            key = key_of(address) if address else ""
            self.keys.append(key)
            if key and key not in self.addresses:
                self.addresses[key] = address
        if not self.addresses:
            raise Stop("no_addresses", "There is no email address in this column. Nothing was sent. Name another one with "
                       "--column.", api.EXIT_USAGE)

    def _name(self, i):
        return "email" if i == self.column else f"column_{i + 1}"


# --- what was checked before -----------------------------------------------------------------------------------------


def ev_region(*value):
    """The region a setting names. Not set (no value given) is "us"; "us" and "eu" count in any case, with spaces around.
    None for any other value, a blank one too: then nothing is checked."""
    if not value:
        return "us"
    named = value[0].strip().lower() if isinstance(value[0], str) else ""
    return named if named in ("us", "eu") else None


def region_of(env, args):
    """The region the person asked for: "us", "eu", or None when nobody said one: then the assistant asks."""
    asked = {region for region in ("us", "eu") if getattr(args, region)}
    if "EV_REGION" in env:
        value = ev_region(env["EV_REGION"])
        if value is None:
            raise Stop("invalid_region", "EV_REGION is set, and it is not us or eu. Write one of them, or remove it. "
                       "Nothing was sent.")
        asked.add(value)
    if len(asked) > 1:
        raise Stop("invalid_region", "--us, --eu and EV_REGION contradict each other. Nothing was sent.")
    return asked.pop() if asked else None


def origin_of(env, region):
    """The API of the list's region. EV_API_BASE may only name a loopback address (tests) or that same API."""
    origin = api.api_origin(env, region == "eu")
    if origin in api.API_ORIGINS and origin != api.API_ORIGINS[region == "eu"]:
        raise Stop("invalid_region", "EV_API_BASE names the API of another region. Nothing was sent.")
    return origin


class State:
    """FILE.email-check.json: the region and the ids of the list's checks. It never holds an address or the key."""

    def __init__(self, path):
        self.path = path + STATE_SUFFIX
        self.data = None
        if not os.path.lexists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            ok = (data["format"] == STATE_FORMAT and data["region"] in ("us", "eu") and
                  all(isinstance(job["id"], str) and isinstance(job["key"], str) and
                      isinstance(job["key_set"], str) and isinstance(job["addresses"], int) for job in data["jobs"]) and
                  isinstance(data["files"], dict))
        except (OSError, ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            raise Stop("state_unreadable", f"{os.path.basename(self.path)} cannot be read, so it is not known what was "
                       "checked and paid, or in which region. Restore the file, or ask the person before you move it "
                       "away: the whole list is then checked and paid again.")
        self.data = data

    def open(self, region):
        """Settles the region: the list's own one, else the one asked for. Without any, nothing is sent."""
        region = region or (self.data["region"] if self.data else None)
        if region is None:
            raise Stop("region_needed", "Nothing was sent. Ask the person whether the list must be stored and checked in the "
                       "EU, then add --eu, or --us if not.", api.EXIT_ACTION)
        if self.data is None:
            self.data = {"format": STATE_FORMAT, "region": region, "jobs": [], "files": {}}
        return region

    def move(self, client, region, again):
        """To another region. To the EU it is free while nothing was started: the list waiting in the US is deleted there.
        Once something was started, its results are in the old region, and only `again` leaves them; so does the way out of
        the EU, always."""
        stays = Stop("region_differs", f"This list belongs to the region \"{self.data['region']}\", with any results it has: "
                     "run the command without another region. To check it in the other one, all of it costs again: ask the "
                     "person first, then run check with that region and --again.", api.EXIT_ACTION)
        if region == "us" and not again:
            raise stays
        waiting = []
        for record in self.data["jobs"]:
            if record.get("ended"):
                continue
            try:
                status = client.json("GET", job_path(record["id"])).get("status")
            except api.ApiError as err:
                if err.status not in (403, 404, 410):
                    raise
                status = "completed" if record.get("started") else "expired"  # not to be read there any more
            if status in ("analyzing", "ready"):
                waiting.append(record)
            elif status not in ENDED and not again:
                raise stays
        for record in waiting:
            _drop(client, record)
        self.data.update(region=region, jobs=[])
        self.save()

    def save(self):
        write_file(self.path, json.dumps(self.data, indent=1).encode("utf-8") + b"\n", replace=True)


def write_file(path, body, replace):
    """Writes a whole file or none. Without `replace` an existing file (or link) of that name makes it fail."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".email-check.", suffix=".part", dir=folder)
    claimed = False
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(body)
        if not replace:
            # claims the name: fails when anything, a link included, has it already
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            claimed = True
        os.replace(tmp, path)
    except BaseException:
        for leftover in (tmp, path if claimed else tmp):
            if os.path.exists(leftover):
                os.remove(leftover)
        raise


def job_path(job_id, rest=""):
    return f"/v1/bulk/{urllib.parse.quote(job_id, safe='')}{rest}"


def is_domain(text):
    return re.fullmatch(r"(?!.{254})([A-Za-z0-9-]{1,63}\.)+[A-Za-z0-9-]{2,63}", text) is not None


def is_suggestion(text, email):
    """A suggestion of ours: the name that was asked before the "@", and a domain after it."""
    name, at, domain = text.rpartition("@")
    same = address_key(f"{name}@") == address_key(f"{email.rpartition('@')[0]}@")
    return at != "" and is_domain(domain) and (same or text == TEST_SUGGESTION)


def load_results(client, job, expected):
    """{address key: result} of a completed job. A download that is not complete is an error, never a short list."""
    out = {}
    with client.request("GET", job_path(job["id"], "/results?filter=all&columns=original"), accept="text/csv") as res:
        length = res.headers.get("Content-Length")
        try:
            raw = res.read()
        except (OSError, api.http.client.HTTPException) as err:
            raise api._network_error(client.origin, err, client.key) from None
    if length is not None and length.isdigit() and len(raw) != int(length):
        raise api.ApiError(None, "network_error", "The results were cut off. Run the same command again (free).")
    at = time_of(job.get("finished_at"))
    try:
        for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True):
            # only words of ours. A status or an action we do not know is left empty and sends the row to the review file; an
            # unknown reason is left empty, and the action decides
            if not all(re.fullmatch("[a-z_]{0,64}", row[name] or "") for name in ("ev_status", "ev_action", "ev_reason")):
                raise KeyError
            meant = row.get("ev_did_you_mean") or ""
            ours = is_suggestion(meant, row["email"]) and not api._shares_key(meant, client.key)
            # a full mailbox can take mail again tomorrow: nobody is told to remove it
            full = row["ev_reason"] == "mailbox_full" and row["ev_action"] == "remove"
            status, action, reason = (row[name] if row[name] in known else "" for name, known in (
                ("ev_status", api.STATUSES), ("ev_action", api.ACTIONS), ("ev_reason", api.REASONS)))
            out[row["key"]] = {
                "ev_status": status, "ev_action": "retry_later" if full else action, "ev_reason": reason,
                "ev_did_you_mean": meant if ours else "", "ev_checked_at": at,
            }
    except (KeyError, csv.Error, UnicodeDecodeError):
        raise Stop("results_unreadable", "The results are not in the expected form. No file was written. If "
                   "it stays so, ask the person, then run check with --again: these addresses cost again.") from None
    if len(out) != expected:
        raise Stop("results_incomplete", f"The results name {len(out)} addresses instead of {expected}. No file was "
                   "written; run the same command again (free).")
    return out


class Checks:
    """All checks of the list so far: the results, how often an address stayed unknown, and the check still open.

    A check that ended without results (canceled, failed, never started) is left out: its addresses have no result and are
    sent again after a new yes, and nothing else is. A check whose results are gone stops everything until `again`."""

    def __init__(self, client, state, again=False):
        self.results, self.tries, self.last_unknown, self.open, self.ended = {}, {}, 0.0, None, []
        self.asked = {}  # when each address was checked last
        self.records = state.data["jobs"]
        for record in self.records:
            if record.get("ended"):
                continue
            try:
                job = client.json("GET", job_path(record["id"]))
            except api.ApiError as err:
                if err.status not in (404, 410):
                    raise
                job = {"status": "expired"}
            status = job.get("status")
            if status not in ("analyzing", "ready", "expired"):
                record["started"] = True
            if status == "completed":
                record["charged"] = job.get("credits_charged") or 0
                try:
                    self._add(load_results(client, job, record["addresses"]), job)
                except Stop:
                    if not again:
                        raise
                    record["ended"] = "gone"
            elif status == "expired" and record.get("started"):
                if not again:
                    raise Stop("check_not_found", "Our API no longer has the results of an earlier check of this list (they "
                               "are kept for 30 days), or the key belongs to another account: then use that account's key. "
                               "To check and pay for these addresses again, ask the person first, then run check with "
                               "--again.", api.EXIT_ACTION, job_id=record["id"])
                record["ended"] = "gone"
            elif status in ENDED:
                record.update(ended=status, charged=job.get("credits_charged") or 0)
                self.ended.append({"status": status, "error_code": job.get("error_code"),
                                   "credits_charged": record["charged"]})
            else:
                self.open = (record, job)
        if self.records:
            state.save()

    def charged(self):
        """(credits of the last check that ended, credits of all checks of this list)."""
        charges = [record["charged"] for record in self.records if "charged" in record]
        return (charges[-1] if charges else 0), sum(charges)

    def _add(self, results, job):
        for key, result in results.items():
            self.asked[key] = _epoch(job.get("finished_at"))
            if is_unknown(result):
                self.tries[key] = self.tries.get(key, 0) + 1
                self.last_unknown = max(self.last_unknown, _epoch(job.get("finished_at")))
                if key in self.results and not is_unknown(self.results[key]):
                    continue  # an answer is never replaced by "unknown"
            self.results[key] = result

    def unresolved(self, email_list):
        return [k for k in email_list.addresses if k in self.results and is_unknown(self.results[k])]

    def missing(self, email_list):
        return [k for k in email_list.addresses if k not in self.results]

    def old(self, email_list, at):
        """The addresses with a full mailbox or a catch-all that were asked for a day or more before `at`; none for None."""
        return [] if at is None else [k for k in email_list.addresses if k in self.results and may_change(self.results[k])
                and at - self.asked[k] >= ASK_AGAIN_S]

    def wanted(self, email_list, retry, at):
        """The addresses a check has to send: those without a result, the old ones and, for a retry, the unknown ones."""
        again = {k for k in self.unresolved(email_list) if self.tries.get(k, 0) < MAX_TRIES} if retry else set()
        again.update(self.old(email_list, at))
        return [k for k in email_list.addresses if k not in self.results or k in again]


def _epoch(text):
    try:
        moment = datetime.datetime.strptime((text or "")[:19], "%Y-%m-%dT%H:%M:%S")
        return moment.replace(tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        return time.time()  # unknown: count the pause from now, never skip it


def upload_body(email_list, keys):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["key", "email"])
    writer.writerows([k, email_list.addresses[k]] for k in keys)
    return out.getvalue().encode("utf-8")


# --- the commands ----------------------------------------------------------------------------------------------------


def counts(email_list):
    with_address = sum(1 for k in email_list.keys if k)
    return {
        "rows": len(email_list.rows), "addresses": len(email_list.addresses),
        "duplicates": with_address - len(email_list.addresses), "rows_without_address": len(email_list.keys) - with_address,
        "blank_lines": email_list.blank_lines, "email_column": email_list.column + 1,
    }


def cmd_check(client, state, email_list, args):
    data = state.data
    checks = Checks(client, state, args.again)
    # a check that runs is that check, whatever is asked for now, and was made for the addresses that were old then
    running = checks.open is not None and checks.open[1].get("status") not in ("analyzing", "ready")
    retry = args.retry or bool(checks.open and checks.open[0].get("retry") and (running or not args.new))
    now = None if args.new else time.time()  # None: the new addresses alone, no old one with them
    at = checks.open[0].get("at", now) if running else now
    keys = checks.wanted(email_list, retry, at)
    result = {"list": counts(email_list), "region": data["region"]}
    old = checks.old(email_list, at)
    if old:
        result.update(asked_again_after_a_day=len(old), without_result=len(checks.missing(email_list)))
    if checks.ended:
        result["ended_without_results"] = checks.ended
    if checks.open:
        record, job = checks.open
        waiting = job.get("status") in ("analyzing", "ready")
        stuck = waiting and (record.get("refused") or job.get("error_code") in CANNOT_START)
        if record["key_set"] == _key_set(keys) and not stuck:
            return _show_cost(client, result, record, args, state)
        if not waiting:
            raise Stop("still_running", "The list was changed while its check runs. Run clean first, then check again.",
                       api.EXIT_ACTION, job_id=record["id"])
        _drop(client, record)  # never started, so it cost nothing
        state.save()
    if not keys:
        unknown = checks.unresolved(email_list)
        result.update(credits_needed=0, unknown=len(unknown), next="clean --approve 0")
        if args.retry and unknown:
            result["note"] = f"These addresses stayed unknown {MAX_TRIES} times. They are not sent again."
        return result, 0
    if set(keys) & set(checks.unresolved(email_list)) and time.time() < checks.last_unknown + RETRY_AFTER_S:
        wait_s = int(checks.last_unknown + RETRY_AFTER_S - time.time()) + 1
        raise Stop("too_early", "A mail server that did not answer needs time. Try the unknown addresses again later.",
                   api.EXIT_WAITING, retry_after_s=wait_s, unknown=len(checks.unresolved(email_list)))
    if not os.access(os.path.dirname(os.path.abspath(email_list.path)), os.W_OK):
        raise Stop("file_error", "The folder of the list cannot be written to. Nothing was sent: put the list into a folder "
                   "where new files may stand beside it.", api.EXIT_ACTION)
    body = upload_body(email_list, keys)
    query = urllib.parse.urlencode({"start": "false", "column": "email", "has_header": "true"})
    while True:
        # the same upload sent twice has the same key and is one list; a retry of the same addresses is a new one
        key = hashlib.sha256(f"{data['region']}|{len(data['jobs'])}|".encode() + body).hexdigest()
        # asked first, and without an address in it: a key or an account this API refuses is told before the list leaves
        job = _uploaded_before(client, key)
        fresh = job is None
        if fresh:
            job = client.json("POST", f"/v1/bulk?{query}", body, "text/csv", idempotency_key=key)
        record = {"id": job["id"], "key": key, "key_set": _key_set(keys), "addresses": len(keys), "retry": retry,
                  "at": now}
        data["jobs"].append(record)
        state.save()
        if fresh or job.get("status") not in ENDED:
            return _show_cost(client, result, record, args, state)
        record["ended"] = job.get("status")  # the same list from another folder, canceled there: left out


def _uploaded_before(client, key):
    """The list an upload with this key made, when its answer was lost or another folder holds the same list."""
    try:
        return client.json("GET", "/v1/bulk/lookup", idempotency_key=key)
    except api.ApiError as err:
        if err.status == 404:
            return None
        raise


def _drop(client, record):
    """Cancels a check that waits, so that it does not take one of the account's waiting places."""
    record["ended"] = "replaced"
    try:
        client.json("DELETE", job_path(record["id"]))
    except api.ApiError:
        pass  # it stays, unstarted and free; our API deletes it after 30 days


def _key_set(keys):
    return hashlib.sha256("\n".join(sorted(keys)).encode()).hexdigest()


def _show_cost(client, result, record, args, state):
    client.set_wait(args.wait)
    job = api.wait(client, record["id"], lambda j: j.get("status") != "analyzing", args.wait)
    result["job_id"] = record["id"]
    if job is None:
        result["note"] = "Our API is still reading the list. Run the same check again: it does not upload a second one."
        return result, api.EXIT_WAITING
    result["status"] = job.get("status")
    if job.get("status") in ENDED:
        record.update(ended=job.get("status"), charged=job.get("credits_charged") or 0)
        state.save()
        result.update(error={"code": job.get("error_code") or "check_ended", "message": "Our API could not take the list. "
                             "Nothing was started."}, job=api.summary(job))
        return result, api.EXIT_ERROR
    if job.get("status") != "ready":
        record["started"] = True
        state.save()
        result.update(credits_needed=0, next="clean --approve 0", note="This list was started before.")
        return result, 0
    record["credits_needed"] = job.get("unique_emails")
    state.save()
    result.update(credits_needed=job.get("unique_emails"), next=f"clean --approve {job.get('unique_emails')}")
    try:
        result["balance"] = client.json("GET", "/v1/credits").get("balance")
    except api.ApiError:
        pass  # a key without that permission still checks lists
    return result, 0


def cmd_clean(client, state, email_list, args):
    client.set_wait(args.wait)
    deadline = client.deadline
    checks = Checks(client, state)
    if checks.open and not args.no_check:
        record, job = checks.open
        if record["key_set"] != _key_set(checks.wanted(email_list, bool(record.get("retry")),
                                                       record.get("at", time.time()))):
            raise Stop("list_changed", "The list is not the one that was checked. Run check again: it sends only the new "
                       "addresses.", api.EXIT_ACTION)
        if job.get("status") == "analyzing":
            job = api.wait(client, record["id"], lambda j: j.get("status") != "analyzing", args.wait)
        if job is not None and job.get("status") == "ready":
            _start(client, state, record, job, args)
            job = None
        if job is None or job.get("status") not in api.TERMINAL:
            job = api.wait(client, record["id"], lambda j: j.get("status") in api.TERMINAL,
                           max(0.0, deadline - time.monotonic()))
        if job is None:
            return {"job_id": record["id"], "note": "Still running. Run the same command again; it is never started or "
                    "charged twice."}, api.EXIT_WAITING
        if job.get("status") == "ready":
            code = job.get("error_code") or "not_started"
            raise Stop(code, "The check did not start, and nothing was charged for it.",
                       api.EXIT_WAITING if code.endswith("_capacity") else api.EXIT_ACTION, job=api.summary(job))
        client.deadline = None  # the results are ready and free: the download is not cut off by --wait
        checks = Checks(client, state)
    if checks.ended:
        raise Stop("check_ended", "The check ended before it was finished. What it had checked is charged and has no "
                   "results; results of earlier checks are kept. Tell the person, then run check: it shows the cost of the "
                   "addresses without a result.", api.EXIT_ACTION, ended_without_results=checks.ended)
    left = {}
    if checks.open:  # only after a "no": it was left as it is
        record, job = checks.open
        left["left_waiting" if job.get("status") in ("analyzing", "ready") else "still_running"] = record["id"]
    missing = checks.missing(email_list)
    if missing and args.no_check:
        raise Stop("not_checked", "Nothing was started by this \"no\", and no file was written: the list has addresses without an "
                   "answer. Do not run check again unless the person asks for it.", api.EXIT_ACTION, addresses=len(missing), **left)
    if missing:
        raise Stop("not_checked", "The list has addresses that were not checked. Run check first: it shows the cost.",
                   api.EXIT_ACTION, addresses=len(missing))
    return {**write_lists(state, email_list, checks, args.exact), **left}, 0


def _start(client, state, record, job, args):
    needed = job.get("unique_emails")
    if needed is None or args.approve != needed:
        raise Stop("approval_needed", "Show the person what this check costs and wait for a yes to that number, then run "
                   "clean with --approve and exactly that number. After a no, run clean with --no-check.", api.EXIT_ACTION, credits_needed=needed,
                   job_id=record["id"])
    # before the request: an answer that is lost may have started it
    record["started"] = True
    state.save()
    try:
        client.json("POST", job_path(record["id"], "/start"), long=True)
    except api.ApiError as err:
        err.job_id = record["id"]
        if isinstance(err, api.OutOfTime) or err.code in FOR_A_PERSON + NOT_NOW:
            # not sent, or our API said no: it is not started
            record["started"] = False
            record["refused"] = err.code == "conflict"
            state.save()
            raise
        if not err.transient():
            raise
        raise Stop("start_unknown", "The answer to the start was lost, so it may run already. Run the same command "
                   "again: it never starts or charges a list twice.", api.EXIT_WAITING, job_id=record["id"],
                   retry_after_s=retry_after(err) or 0) from None


def retry_after(err):
    """The seconds our API asks to wait, or None."""
    value = getattr(err, "retry_after", None)
    return int(value) if isinstance(value, str) and value.isdigit() else None


def exit_code_of(err):
    """What an answer of our API, or none, means for the assistant: 4 the same command later, 3 a person, 1 neither."""
    if isinstance(err, api.OutOfTime) or err.code == "network_error":
        return api.EXIT_WAITING
    if err.code in ("conflict", "abuse_throttled"):
        # with a time it ends by itself (an upload still arriving, a pause); without one it does not
        return api.EXIT_ACTION if retry_after(err) is None else api.EXIT_WAITING
    if err.code in FOR_A_PERSON:
        return api.EXIT_ACTION
    return api.EXIT_WAITING if err.transient() else api.EXIT_ERROR


def is_unknown(result):
    return result["ev_status"] == "unknown" or (result["ev_action"] == "retry_later" and not may_change(result))


def may_change(result):
    """A full mailbox or a catch-all: an answer that counts for a day."""
    return result["ev_reason"] == "mailbox_full" or result["ev_status"] == "catch_all"


def bucket_of(result):
    """Where a row goes. Only what is surely good is clean; what this script does not know is for a person."""
    status, action = result["ev_status"], result["ev_action"]
    if status == "unknown" or action == "retry_later":
        return "retry"
    if action == "remove":
        return "removed"
    return "clean" if status == "valid" and action == "send" else "review"


def write_lists(state, email_list, checks, with_exact=False):
    empty = dict.fromkeys(RESULT_COLUMNS, "")
    buckets, exact = {name: [] for name in BUCKETS}, []
    seen = set()
    for row, key in zip(email_list.rows, email_list.keys):
        result = checks.results[key] if key else empty
        name = "review" if not key else "duplicates" if key in seen else bucket_of(result)
        seen.add(key)
        # a list that has our apostrophes already gets no second one: only its addresses were read without
        kept = email_list.column if key and is_plain(row[email_list.column]) else None
        typed = [as_typed(c) if email_list.guarded and i != kept else c for i, c in enumerate(row)]
        cells = list(typed)
        # a person may open any of these files. An address that needs an apostrophe is another address with it, and a mailing
        # tool would write to that one: a person decides, unless only the space around it needs one
        if kept is not None and _safe(cells[kept]) != cells[kept]:
            cells[kept] = cells[kept].strip()
            if name == "clean" and _safe(cells[kept]) != cells[kept]:
                name = "review"
        rest = [""] * (email_list.width - len(row)) + [result[c] for c in RESULT_COLUMNS]
        buckets[name].append([_safe(c) for c in cells + rest])
        if name == "clean":
            exact.append(typed + rest)
    # columns of an earlier check keep their values under another name; the first line follows the rule of the cells
    header = [f"previous_{h}" if h in RESULT_COLUMNS else _safe(h) for h in email_list.header]
    stem = os.path.splitext(email_list.path)[0]
    written = {}

    def write(name, rows, before):
        """Writes one file; what the state remembers of it."""
        out = io.StringIO(newline="")
        writer = csv.writer(out, delimiter=email_list.table.delimiter, lineterminator="\r\n")
        writer.writerow(header + list(RESULT_COLUMNS))
        writer.writerows(rows)
        body = (b"\xef\xbb\xbf" if email_list.table.bom else b"") + out.getvalue().encode("utf-8")
        path = _write_beside(f"{stem}-{name}.csv", body, before)
        written[name] = {"rows": len(rows), "file": path}
        return {"name": os.path.basename(path), "sha256": hashlib.sha256(body).hexdigest()}

    for name in BUCKETS:
        before = state.data["files"].get(name)
        if not buckets[name] and not before:
            written[name] = {"rows": 0}
            continue
        entry = state.data["files"][name] = write(name, buckets[name], before)
        # so that our apostrophes are known when this file is cleaned itself
        state.data["guarded"] = sorted({*_names(state.data.get("guarded")), entry["name"]})
        state.save()
    # not among "files", which hold each row once. While it is there it is kept up to date: an old one would name addresses
    # that are not clean any more. One that the person deleted comes back only when it is asked for
    before = state.data.get("exact")
    if with_exact or isinstance(before, dict) and os.path.lexists(_beside(email_list.path, before)):
        state.data["exact"] = write(EXACT, exact, before)
        state.save()
    reasons = {}
    for result in checks.results.values():
        reasons[result["ev_reason"]] = reasons.get(result["ev_reason"], 0) + 1
    unknown = checks.unresolved(email_list)
    last, total = checks.charged()
    out = {"list": counts(email_list), "files": written, "reasons": reasons, "credits_charged_last_check": last,
           "credits_charged_all_checks": total, "original": "not changed"}
    if unknown:
        out["unknown"] = {"addresses": len(unknown),
                          "can_be_tried_again": sum(1 for k in unknown if checks.tries.get(k, 0) < MAX_TRIES),
                          "retry_after_s": max(0, int(checks.last_unknown + RETRY_AFTER_S - time.time()))}
    return out


# What a spreadsheet reads as the start of a formula, at the start of a cell and of a part of it. An apostrophe that is typed
# there counts with it, so that as_typed takes off exactly those of _safe
_AT_START = re.compile(r"""[\s"']*[=+\-@\t\r＝＋－＠]""")
# (a part that is a telephone number and nothing else stays too: "+1 555, +1 556"). An extension follows a digit: +X12 is a cell
_EXTENSION = r"""(?:(?:(?<=\d)|(?<=\d ))(?:[xX]|[eE]xt\.?) ?\d{1,6})?"""
_IN_A_PART = rf"""(?=[ "']*[=+\-@\t\r＝＋－＠])(?![ ]*[+-][\d ()./-]*{_EXTENSION}(?:[,;\t\r\n]|\Z))"""
# A telephone number or more than one, and an address with nothing in it that a formula could use. They stay as they are, or another address
# would be checked, or mailed
_NO_FORMULA = re.compile(
    rf"""[ "']*[+-](?:[\d\s().,;/-]|(?<=[,;\n])\+|(?<=[,;] )\+)*{_EXTENSION}|'*[+\-＋－][\w.'+-]*\w@[\w.-]+""")


def _safe(cell):
    """A text cell that a spreadsheet would turn into a formula gets an apostrophe in front, and so does a part of it."""
    starts = _AT_START.match(cell) and not _NO_FORMULA.fullmatch(cell)
    return ("'" if starts else "") + re.sub(rf"(?<=[,;\t\r\n]){_IN_A_PART}", "'", cell)


def as_typed(cell):
    """The cell as it was before _safe, such as a record id that starts with a minus."""
    text = re.sub(rf"(?<=[,;\t\r\n])'{_IN_A_PART}", "", cell)
    return next((t for t in (text[1:] if text[:1] == "'" else text, text) if _safe(t) == cell), cell)


def time_of(value):
    """A time as our API writes it, else an empty text."""
    return value if isinstance(value, str) and re.fullmatch(r"[0-9T:.-]{19,29}Z", value) else ""


def is_plain(cell):
    return _PLAIN.fullmatch(cell.strip()) is not None


def typed_address(cell):
    """The cell without our apostrophe when it is an address and nothing else, or is one only with the apostrophe
    ('@a.test): nobody typed that one. Any other keeps it."""
    text = as_typed(cell)
    return text if is_plain(text) or is_plain(cell) else cell


def guarded(path, header):
    """Whether _safe wrote (the header, the rows) of this list. In any other list an apostrophe is part of what was typed."""
    if any(header[:len(own)] == own for own in (SAMPLE_HEADER, BOUNCES_HEADER)):
        return True, True
    if tuple(header[-len(RESULT_COLUMNS):]) != RESULT_COLUMNS:
        return False, False
    # write_lists: every file whose name the list's state has. Before 1.5.10 it had none, and only every review file and every
    # file of an XLSX list had apostrophes of ours
    name = re.fullmatch(rf"(.*)-({'|'.join(BUCKETS)})(-\d+)?\.csv", path, re.DOTALL)
    return True, bool(name) and (name[2] == "review" or os.path.lexists(f"{name[1]}.xlsx{STATE_SUFFIX}") or any(
        os.path.basename(path) in _guarded_names(name[1] + kind + STATE_SUFFIX) for kind in LIST_FILES + tuple(map(str.upper, LIST_FILES))))


def _names(value):
    return [name for name in value if isinstance(name, str)] if isinstance(value, list) else []


def _guarded_names(path):
    """The files with apostrophes of ours that a state names; none when it cannot be read."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    return _names(data.get("guarded")) if isinstance(data, dict) else []


def _beside(path, entry):
    """The path of a file that the state names."""
    return os.path.join(os.path.dirname(path), os.path.basename(str(entry.get("name"))))


def _write_beside(path, body, before):
    """Writes a new file. Only a file this script wrote, and nobody changed since, is replaced."""
    if before and isinstance(before, dict):
        mine = _beside(path, before)
        try:
            if not os.path.islink(mine):
                with open(mine, "rb") as f:
                    unchanged = hashlib.sha256(f.read()).hexdigest() == before.get("sha256")
                # after it is closed: Windows does not replace a file that is open
                if unchanged:
                    write_file(mine, body, replace=True)
                    return mine
        except FileNotFoundError:
            pass
    stem, ext = os.path.splitext(path)
    for n in range(1, 1000):
        target = path if n == 1 else f"{stem}-{n}{ext}"
        try:
            write_file(target, body, replace=False)
            return target
        except FileExistsError:
            continue
    raise Stop("file_error", "No free file name was found beside the list.")


def parser():
    p = argparse.ArgumentParser(prog="clean_list.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("check", "clean"):
        s = sub.add_parser(name)
        s.add_argument("file")
        s.add_argument("--column", help="the email column: its header name or its number, counted from 1")
        s.add_argument("--sheet", help="the sheet of an XLSX workbook with more than one: its name or its number")
        s.add_argument("--us", action="store_true", help="the list may be stored and checked in the US")
        s.add_argument("--eu", action="store_true", help="the list is stored and checked in the EU")
        s.add_argument("--wait", type=api._wait_seconds, default=api.DEFAULT_WAIT_S,
                       help=f"seconds to wait (default {api.DEFAULT_WAIT_S})")
        if name == "check":
            s.add_argument("--retry", action="store_true", help="include the addresses that stayed unknown")
            s.add_argument("--new", action="store_true",
                           help="leave out the addresses with a full mailbox or a catch-all of a day ago")
            s.add_argument("--again", action="store_true", help="check addresses again whose results are gone, or move the list to another region: they cost again")
        else:
            answer = s.add_mutually_exclusive_group()
            answer.add_argument("--approve", type=int, help="the credits the person said yes to, as check showed them")
            answer.add_argument("--no-check", action="store_true",
                                help="the person said no: start nothing, write the files from the answers there are")
            s.add_argument("--exact", action="store_true", help="also write the clean rows with every cell as it came, for a "
                           "tool that imports them: a spreadsheet may run a formula in that file")
    return p


def main(argv=None, env=None):
    args = parser().parse_args(argv)
    env = os.environ if env is None else env
    try:
        region = region_of(env, args)
        key = api.api_key(env)
        state = State(args.file)
        if state.data is None and args.command == "clean":
            raise Stop("not_checked", "This list was not checked yet. Run check first: it shows the cost.", api.EXIT_ACTION)
        region = state.open(region)
        data = state.data
        # the same column and sheet as the first time, unless others are named
        for name in ("column", "sheet"):
            if getattr(args, name) is None:
                setattr(args, name, data.get(name))
        email_list = EmailList(args.file, args.column, args.sheet)
        data.update(column=args.column, sheet=args.sheet)
        agent = f"email-validation-skill/{VERSION}"
        if region != data["region"]:
            if args.command == "clean":
                raise Stop("region_differs", f"This list was checked in the region \"{data['region']}\". Run the command "
                           "without another region.", api.EXIT_ACTION)
            state.move(api.Client(origin_of(env, data["region"]), key, agent=agent), region, args.again)
        client = api.Client(origin_of(env, region), key, agent=agent)
        result, code = (cmd_check if args.command == "check" else cmd_clean)(client, state, email_list, args)
    except Stop as err:
        print(json.dumps(err.as_json(), indent=2))
        return err.exit_code
    except api.ApiError as err:
        out = err.as_json()
        if retry_after(err) is not None:
            out["error"]["retry_after_s"] = retry_after(err)
        print(json.dumps(out, indent=2))
        return exit_code_of(err)
    except OSError as err:
        print(json.dumps({"error": {"code": "file_error", "message": err.strerror or "The file cannot be used."}}))
        return api.EXIT_ERROR
    print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())

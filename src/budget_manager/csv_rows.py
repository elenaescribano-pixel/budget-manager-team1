# csv_rows.py: read a CSV file into (line number, fields) pairs with the standard csv module.
#
# Shared by Release 1 (storage.py) and Release 2 (analysis.py), so both releases:
#   - detect rows with EXTRA or MISSING fields the same way, BEFORE any row is interpreted;
#   - report the REAL line number of each row, the one a text editor shows (1 = first line).
#
# Why the line number is taken from the csv reader and not counted with enumerate():
#   - blank lines are skipped (pandas also skips them), but they still take a line in the file;
#   - a quoted value can contain a line break, so one row can take two lines.
# reader.line_num = how many lines the reader has consumed so far, so the row that is read
# next STARTS on line (line_num + 1).

import csv
from pathlib import Path


def is_blank(record):
    # [] = an empty line; [" "] = a line with only spaces or tabs. Both are skipped.
    # A line with only two quotes ("") is NOT blank: it is a row with one empty field.
    return len(record) == 0 or (len(record) == 1 and record[0] != "" and record[0].strip(" \t") == "")


def read_rows(path):
    # Returns (header, rows):
    #   header -> list of column names, or None if the file has no lines at all
    #   rows   -> list of (line, fields) for every data row, line = where the row starts
    # Raises ValueError (one clear message) if the file is not readable UTF-8 CSV.
    file = Path(path)
    rows = []
    try:
        with open(file, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            next_line = 1
            for record in reader:
                line = next_line
                next_line = reader.line_num + 1
                if not is_blank(record):
                    rows.append((line, record))
    except (csv.Error, UnicodeDecodeError) as error:
        raise ValueError(f"File could not be read as a UTF-8 CSV file: {file} ({error})")
    if not rows:
        return None, []
    header = rows[0][1]
    return header, rows[1:]


def shape_problem(fields, header):
    # A row must have exactly one value per header column. Returns "" when it does.
    expected, got = len(header), len(fields)
    if got > expected:
        return f"extra fields (expected {expected}, got {got})"
    if got < expected:
        return f"missing fields (expected {expected}, got {got})"
    return ""


def duplicate_reason(id_, lines):
    # Same text in Release 1 and Release 2, e.g.
    # "duplicate id 'T102' (rows 3, 4; all copies excluded until resolved)"
    rows_text = ", ".join(str(line) for line in lines)
    return f"duplicate id '{id_}' (rows {rows_text}; all copies excluded until resolved)"

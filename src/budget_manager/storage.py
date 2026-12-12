# storage.py: SAVE to and LOAD from the CSV file (Release 1). Nothing else.
#
# File contract:
#   Format:   CSV          Encoding: UTF-8
#   Columns:  id,date,kind,category,amount,currency
#   Errors:   bad rows are NOT accepted, and each one is reported with its real line number.
#   Safety:   bad rows are NEVER dropped when the file is saved again (professor feedback,
#             Alejo): they are written back unchanged, so the user can still fix them.

import csv
from dataclasses import dataclass, field
from pathlib import Path

from budget_manager import csv_rows
from budget_manager.models import FIELDS, Transaction


@dataclass
class RejectedRow:
    line: int     # real line in the file where the row starts
    fields: list  # the values EXACTLY as they are in the file (also extra / missing ones)
    reason: str

    def raw_id(self):
        return self.fields[0].strip() if self.fields else ""


@dataclass
class LoadedFile:
    transactions: list = field(default_factory=list)  # valid Transaction objects
    rejected: list = field(default_factory=list)      # RejectedRow objects, in file order
    file_error: str = ""  # header or encoding problem: nothing could be read safely

    @property
    def errors(self):
        # One message per problem, e.g. "Row 4: amount must be > 0 (got -5.0)".
        messages = [self.file_error] if self.file_error else []
        return messages + [f"Row {row.line}: {row.reason}" for row in self.rejected]

    def used_ids(self):
        # Ids that appear in the file, valid OR not. A new transaction must not reuse any
        # of them, or fixing the bad row later would create a duplicate.
        return [t.id for t in self.transactions] + [row.raw_id() for row in self.rejected if row.raw_id()]


def read_file(path):
    file = Path(path)
    loaded = LoadedFile()
    if not file.exists():
        return loaded  # first run: there is no file yet

    try:
        header, rows = csv_rows.read_rows(file)
    except ValueError as error:
        loaded.file_error = str(error)
        return loaded
    if header is None:
        return loaded  # 0-byte file: nothing to lose

    # 1. First check that the columns are the right ones.
    if header != FIELDS:
        loaded.file_error = f"Row 1: columns must be {FIELDS} (got {header})"
        return loaded

    # 2. Duplicate ids: count every row (also malformed ones). ALL copies are rejected:
    #    file order does not prove which one is right.
    lines_by_id = {}
    for line, fields in rows:
        id_ = fields[0].strip() if fields else ""
        if id_:
            lines_by_id.setdefault(id_, []).append(line)

    # 3. Then validate row by row: number of fields, duplicate id, then the values.
    for line, fields in rows:
        reasons = []
        shape = csv_rows.shape_problem(fields, header)
        if shape:
            reasons.append(shape)
        id_ = fields[0].strip() if fields else ""
        if len(lines_by_id.get(id_, [])) > 1:
            reasons.append(csv_rows.duplicate_reason(id_, lines_by_id[id_]))
        if not reasons:
            try:
                loaded.transactions.append(Transaction(*fields))
            except ValueError as error:
                reasons.append(str(error))
        if reasons:
            loaded.rejected.append(RejectedRow(line, list(fields), "; ".join(reasons)))
    return loaded


def load_transactions(path):
    # Practice 1 interface: returns TWO things: (valid transactions, list of errors).
    loaded = read_file(path)
    return loaded.transactions, loaded.errors


def save_transactions(path, transactions, keep_rows=()):
    # keep_rows: the RejectedRow objects of the loaded file. They are written back
    # UNCHANGED after the valid transactions, so saving never deletes data the user
    # still has to fix.
    #
    # Safe write (session 5): first write a temporary file, and only when it is
    # complete swap it in place of the real file.
    # If the program stops halfway, the good file is still intact.
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp_file = file.parent / (file.name + ".tmp")

    with open(temp_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        for t in transactions:
            writer.writerow([t.to_dict()[column] for column in FIELDS])
        for row in keep_rows:
            writer.writerow(row.fields)

    temp_file.replace(file)

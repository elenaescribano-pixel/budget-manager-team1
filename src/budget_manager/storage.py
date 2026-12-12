# storage.py: SAVE to and LOAD from the CSV file (Release 1). Nothing else.
#
# File contract:
#   Format:   CSV          Encoding: UTF-8
#   Columns:  id,date,kind,category,amount,currency
#   Errors:   bad rows are NOT accepted, and each one is reported.

import csv
from pathlib import Path

from budget_manager.models import FIELDS, Transaction


def load_transactions(path):
    # Returns TWO things: (valid transactions, list of errors).
    # Each bad row gives a message like "Row 4: amount must be > 0 (got -5.0)".
    file = Path(path)
    transactions = []
    errors = []
    if not file.exists():
        return transactions, errors  # first run: there is no file yet

    with open(file, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)

        # 1. First check that the columns are the right ones.
        if reader.fieldnames != FIELDS:
            errors.append(f"Row 1: columns must be {FIELDS} (got {reader.fieldnames})")
            return transactions, errors

        # 2. Then validate row by row.
        # start=2 because row 1 of the file is the header.
        for row_number, row in enumerate(reader, start=2):
            existing_ids = [t.id for t in transactions]
            try:
                t = Transaction(row["id"], row["date"], row["kind"],
                                row["category"], row["amount"], row["currency"],
                                existing_ids)
                transactions.append(t)
            except ValueError as error:
                errors.append(f"Row {row_number}: {error}")
    return transactions, errors


def save_transactions(path, transactions):
    # Safe write (session 5): first write a temporary file, and only when it is
    # complete swap it in place of the real file.
    # If the program stops halfway, the good file is still intact.
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp_file = file.parent / (file.name + ".tmp")

    with open(temp_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for t in transactions:
            writer.writerow(t.to_dict())

    temp_file.replace(file)

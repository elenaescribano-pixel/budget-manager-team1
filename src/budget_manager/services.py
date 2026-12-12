# services.py: the business LOGIC of Release 1. No input(), no print(), no files here.
# Functions receive the list of transactions and return results.

from budget_manager.models import Transaction


def next_id(transactions, reserved_ids=()):
    # Finds the highest number and adds 1: "T007" -> the next one is "T008".
    # reserved_ids: ids used by INVALID rows that are still in the file. They count too,
    # so a new transaction never takes the id of a row the user has not fixed yet.
    highest = 0
    for id_ in [t.id for t in transactions] + list(reserved_ids):
        if not (id_.startswith("T") and len(id_) == 4 and id_[1:].isdigit()):
            continue  # a malformed id like "abc" or "t018" has no number to compare
        number = int(id_[1:])  # "T007" -> "007" -> 7
        if number > highest:
            highest = number
    return f"T{highest + 1:03d}"  # :03d = a number with 3 digits, e.g. 8 -> "008"


def add_transaction(transactions, date, kind, category, amount, currency="EUR", reserved_ids=()):
    existing_ids = [t.id for t in transactions] + list(reserved_ids)
    new = Transaction(next_id(transactions, reserved_ids), date, kind, category, amount,
                      currency, existing_ids)
    # We only get here if Transaction did not raise any error.
    transactions.append(new)
    return new


def total_income(transactions):
    total = 0
    for t in transactions:
        if t.kind == "income":
            total += t.amount
    return round(total, 2)


def total_expenses(transactions):
    total = 0
    for t in transactions:
        if t.kind == "expense":
            total += t.amount
    return round(total, 2)


def balance(transactions):
    return round(total_income(transactions) - total_expenses(transactions), 2)


def expenses_by_category(transactions):
    # Returns a dictionary, e.g. {"food": 18.5, "housing": 450.0}
    totals = {}
    for t in transactions:
        if t.kind == "expense":
            totals[t.category] = round(totals.get(t.category, 0) + t.amount, 2)
    return totals

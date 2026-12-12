# validation.py: check that data is correct BEFORE accepting it (Release 1, one value at a time).
#
# Rule: if something is wrong, raise an error with a CLEAR message.
#   Good: "amount must be > 0 (got -5.0)"
#   Bad:  "invalid input"
#
# Each function receives the value as it arrives (usually text),
# checks it and returns the clean value. It never corrects silently.
#
# The allowed lists below are also imported by analysis.py (Release 2),
# so both releases follow the same rules and a rule changes in one place only.

import math
from datetime import date

ALLOWED_KINDS = ["expense", "income"]
ALLOWED_CATEGORIES = ["food", "transport", "housing", "leisure", "health", "salary", "other"]
# Two currencies. Totals are ALWAYS calculated separately for each one.
ALLOWED_CURRENCIES = ["EUR", "USD"]


def validate_id(value, existing_ids):
    # Format: "T" + 3 digits, e.g. "T001". services.next_id depends on this format.
    text = str(value).strip()
    if text == "":
        raise ValueError("id must not be empty")
    if not (text.startswith("T") and len(text) == 4 and text[1:].isdigit()):
        raise ValueError(f"id must be 'T' followed by 3 digits, e.g. T001 (got '{text}')")
    if text in existing_ids:
        raise ValueError(f"id must be unique ('{text}' is repeated)")
    return text


def validate_date(value):
    text = str(value).strip()
    try:
        date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"date must be YYYY-MM-DD (got '{text}')")
    return text


def validate_kind(value):
    text = str(value).strip().lower()
    if text not in ALLOWED_KINDS:
        raise ValueError(f"kind must be one of {ALLOWED_KINDS} (got '{text}')")
    return text


def validate_category(value):
    # Policy: an unknown category is REJECTED (never accepted silently).
    # If nothing fits, the user can choose "other".
    text = str(value).strip().lower()
    if text not in ALLOWED_CATEGORIES:
        raise ValueError(f"category must be one of {ALLOWED_CATEGORIES} (got '{text}')")
    return text


def validate_amount(value):
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"amount must be a number (got '{value}')")
    # "inf" and "nan" convert to float without an error, but they are not real amounts.
    # This check goes BEFORE "<= 0": inf is greater than 0, and nan is False in every comparison.
    if not math.isfinite(amount):
        raise ValueError(f"amount must be a finite number (got '{value}')")
    if amount <= 0:
        raise ValueError(f"amount must be > 0 (got {amount})")
    return amount


def validate_currency(value):
    text = str(value).strip().upper()
    if text not in ALLOWED_CURRENCIES:
        raise ValueError(f"currency must be one of {ALLOWED_CURRENCIES} (got '{text}')")
    return text

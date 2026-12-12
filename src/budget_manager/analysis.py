# analysis.py: Release 2, analysis of transactions with pandas.
#
# No print() and no input() in this file: functions take DataFrames and return DataFrames.
# Showing the results is the job of cli.py.
#
# Order of use:
#   1. load_csv            -> read the file (every cell as text, with its real line number)
#   2. check_columns       -> are the 6 columns there?
#   3. check_not_empty     -> is there at least one transaction?
#   4. split_valid_invalid -> split valid and invalid rows (with the reason)
#   5. filter_transactions -> (optional) keep one month and/or one category
#   6. overview / monthly_summary / category_ranking -> summaries PER CURRENCY
#   7. export_reports      -> save the summaries as CSV files

from pathlib import Path

import pandas as pd

from budget_manager import csv_rows
from budget_manager.models import FIELDS
from budget_manager.validation import ALLOWED_CATEGORIES, ALLOWED_CURRENCIES, ALLOWED_KINDS


# ---------- 1-3. Load and check the file ----------

# Keys used in df.attrs (extra information that travels with the DataFrame).
ROW_NUMBERS = "row_numbers"    # real line in the file where each row starts
SHAPE_ERRORS = "shape_errors"  # "" or "extra fields (...)" / "missing fields (...)" per row


def load_csv(path):
    # Step A (csv module): split every line into fields and check the NUMBER of fields
    # BEFORE anything else. pandas.read_csv would shift the columns of a row with an extra
    # field (or stop with ParserError), and would number the rows without counting blank
    # lines. csv_rows.read_rows gives us each row with its real line number.
    # Step B (pandas): build the DataFrame, every cell as text.
    file = Path(path)
    if not file.exists():
        raise FileNotFoundError(f"File not found: {file}")
    header, rows = csv_rows.read_rows(file)
    if header is None:
        raise ValueError(f"File is empty (no header and no rows): {file}")
    if len(set(header)) != len(header):
        raise ValueError(f"The header has repeated column names: {', '.join(header)}")

    width = len(header)
    # A row with the wrong number of fields is cut / padded to the header width ONLY so it
    # fits in the table (and its values can be shown in the report). It is marked as
    # invalid in split_valid_invalid and never analysed.
    table = [(fields + [""] * width)[:width] for _, fields in rows]
    df = pd.DataFrame(table, columns=header, dtype=str)
    df.attrs[ROW_NUMBERS] = [line for line, _ in rows]
    df.attrs[SHAPE_ERRORS] = [csv_rows.shape_problem(fields, header) for _, fields in rows]
    return df


def check_columns(df):
    missing = [column for column in FIELDS if column not in df.columns]
    if missing:
        raise ValueError(
            f"Missing columns: {', '.join(missing)}. "
            f"The file must have these columns: {', '.join(FIELDS)}"
        )


def check_not_empty(df):
    # Malformed rows are still rows: a file whose only row has an extra field is not empty.
    if len(df) == 0:
        raise ValueError("Dataset is empty: the file has a header but no transactions")


# ---------- 4. Valid and invalid rows ----------

def add_reason(data, mask, messages):
    # Adds a reason to the rows where mask is True.
    # messages is a Series with one text per row (it includes the wrong value).
    data.loc[mask, "reason"] = data.loc[mask, "reason"] + messages[mask] + "; "


def split_valid_invalid(df):
    # Work on a copy: the original DataFrame (and the file) are never modified.
    data = df[FIELDS].copy().astype(object)
    count = len(data)
    # Real line numbers from load_csv. Fallback for a DataFrame built by hand in a test:
    # one row per line, line 1 = header.
    data["row"] = df.attrs.get(ROW_NUMBERS, list(range(2, count + 2)))
    shape = pd.Series(df.attrs.get(SHAPE_ERRORS, [""] * count), index=data.index, dtype=object)
    data["reason"] = ""

    # Only NON-ambiguous cleaning: spaces at both ends, and upper/lower case.
    for column in FIELDS:
        data[column] = data[column].str.strip()
    data["kind"] = data["kind"].str.lower()
    data["category"] = data["category"].str.lower()
    data["currency"] = data["currency"].str.upper()

    # Rule A: wrong number of fields (found BEFORE pandas, in load_csv). The values of such
    # a row may be shifted, so the value rules below are NOT applied to it: one clear reason.
    broken = shape != ""
    add_reason(data, broken, shape)
    well_formed = ~broken

    # Rule 0: no cell may be empty.
    for column in FIELDS:
        empty = well_formed & (data[column] == "")
        # Same text for every row: a Series with the same value repeated.
        add_reason(data, empty, pd.Series(column + " is missing", index=data.index))
    # filled["date"] is True in the well-formed rows where the date is NOT empty.
    # This way an empty cell only gets "is missing", not also "wrong format".
    filled = {column: well_formed & (data[column] != "") for column in FIELDS}

    # Rule 1: id = "T" + 3 digits. The id is NOT upper-cased: it is a key, and
    # changing it could silently turn "t018" into a copy of an existing "T018".
    good_id = (
        data["id"].str.startswith("T")
        & (data["id"].str.len() == 4)
        & data["id"].str[1:].str.isdigit()
    )
    add_reason(data, filled["id"] & ~good_id,
               "id must be 'T' followed by 3 digits (got '" + data["id"] + "')")

    # Rule 2: repeated id -> EVERY row with that id is invalid (keep=False), also the
    # malformed ones: we cannot know which copy is right, so we pick none, nothing is
    # counted twice, and every copy is reported until the user resolves it.
    has_id = data["id"] != ""
    repeated = has_id & data["id"].duplicated(keep=False)
    # For each repeated id, the lines where it appears: {"T102": [3, 4]}
    lines_by_id = data[repeated].groupby("id")["row"].apply(list).to_dict()
    messages = data["id"].map(lambda id_: csv_rows.duplicate_reason(id_, lines_by_id.get(id_, [])))
    add_reason(data, repeated, messages)

    # Rule 3: date in format YYYY-MM-DD that really exists (2026-13-45 does not).
    # errors="coerce": a date that cannot be read becomes NaT instead of crashing.
    dates = pd.to_datetime(data["date"], format="%Y-%m-%d", errors="coerce")
    add_reason(data, filled["date"] & dates.isna(),
               "date must be a real date in format YYYY-MM-DD (got '" + data["date"] + "')")

    # Rules 4-6: values from closed lists.
    add_reason(data, filled["kind"] & ~data["kind"].isin(ALLOWED_KINDS),
               "kind must be one of " + ", ".join(ALLOWED_KINDS) + " (got '" + data["kind"] + "')")
    add_reason(data, filled["category"] & ~data["category"].isin(ALLOWED_CATEGORIES),
               "category must be one of " + ", ".join(ALLOWED_CATEGORIES) + " (got '" + data["category"] + "')")
    add_reason(data, filled["currency"] & ~data["currency"].isin(ALLOWED_CURRENCIES),
               "currency must be one of " + ", ".join(ALLOWED_CURRENCIES) + " (got '" + data["currency"] + "')")

    # Rule 7: amount = a number, finite and greater than 0.
    numbers = pd.to_numeric(data["amount"], errors="coerce")  # "abc" -> NaN
    not_a_number = filled["amount"] & numbers.isna()
    not_finite = filled["amount"] & numbers.isin([float("inf"), float("-inf")])
    not_positive = filled["amount"] & numbers.notna() & ~not_finite & (numbers <= 0)
    add_reason(data, not_a_number, "amount must be a number (got '" + data["amount"] + "')")
    add_reason(data, not_finite, "amount must be a finite number (got '" + data["amount"] + "')")
    add_reason(data, not_positive, "amount must be > 0 (got '" + data["amount"] + "')")

    # Remove the last "; " from each reason.
    data["reason"] = data["reason"].str.rstrip("; ")

    invalid = data[data["reason"] != ""]
    invalid = invalid[["row"] + FIELDS + ["reason"]].reset_index(drop=True)
    invalid["row"] = invalid["row"].astype(int)

    valid = data[data["reason"] == ""].copy()
    # astype(float): money is always a float, also when it was typed as "5".
    valid["amount"] = pd.to_numeric(valid["amount"]).astype(float)
    valid["month"] = valid["date"].str[:7]  # derived column: "2026-09-04" -> "2026-09"
    valid = valid[["row"] + FIELDS + ["month"]].reset_index(drop=True)
    valid["row"] = valid["row"].astype(int)
    return valid, invalid


# ---------- 5. Filter ----------

def filter_transactions(valid, month=None, category=None):
    result = valid
    if month:
        month = month.strip()
        parsed = pd.to_datetime(month, format="%Y-%m", errors="coerce")
        if len(month) != 7 or pd.isna(parsed):
            raise ValueError(f"month must be in format YYYY-MM, e.g. 2026-10 (got '{month}')")
        result = result[result["month"] == month]
    if category:
        category = category.strip().lower()
        if category not in ALLOWED_CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(ALLOWED_CATEGORIES)} (got '{category}')")
        result = result[result["category"] == category]
    return result.reset_index(drop=True)


# ---------- 6. Summaries (always per currency) ----------

def add_income_expense(valid):
    # Two derived columns: the amount goes to "income" or to "expense" depending on kind.
    data = valid.copy()
    data["income"] = 0.0
    data["expense"] = 0.0
    is_income = data["kind"] == "income"
    is_expense = data["kind"] == "expense"
    data.loc[is_income, "income"] = data.loc[is_income, "amount"]
    data.loc[is_expense, "expense"] = data.loc[is_expense, "amount"]
    return data


def overview(valid):
    data = add_income_expense(valid)
    # currency is ALWAYS a group column: EUR and USD are never added together.
    result = data.groupby("currency", as_index=False).agg(
        transactions=("id", "size"),
        total_income=("income", "sum"),
        total_expenses=("expense", "sum"),
    )
    result["balance"] = result["total_income"] - result["total_expenses"]
    return result.round(2)


def monthly_summary(valid):
    data = add_income_expense(valid)
    result = data.groupby(["currency", "month"], as_index=False).agg(
        transactions=("id", "size"),
        income=("income", "sum"),
        expenses=("expense", "sum"),
    )
    result["balance"] = result["income"] - result["expenses"]
    return result.round(2)


NO_EXPENSES = "(no expenses)"


def category_ranking(valid):
    # Expense ranking by category and the % of each one.
    # Denominator of the %: total expenses of THAT currency (not of all currencies).
    expenses = valid[valid["kind"] == "expense"]
    ranking = expenses.groupby(["currency", "category"], as_index=False).agg(
        total_expenses=("amount", "sum"),
    )
    # transform("sum") puts the currency total on every row of that currency.
    ranking["currency_total_expenses"] = ranking.groupby("currency")["total_expenses"].transform("sum")
    ranking["share_pct"] = ranking["total_expenses"] / ranking["currency_total_expenses"] * 100

    # EVERY supported currency appears in the ranking (professor feedback, Felipe): a currency
    # with no expenses (only income, no rows at all, or nothing left after a filter) gets one
    # "(no expenses)" row with rank N/A and share_pct N/A (0 / 0 cannot be calculated),
    # instead of disappearing from the exported file.
    without_expenses = [c for c in ALLOWED_CURRENCIES if c not in set(ranking["currency"])]
    if without_expenses:
        empty_rows = pd.DataFrame({
            "currency": without_expenses,
            "category": [NO_EXPENSES] * len(without_expenses),
            "total_expenses": [0.0] * len(without_expenses),
            "currency_total_expenses": [0.0] * len(without_expenses),
            "share_pct": [float("nan")] * len(without_expenses),  # shown and exported as N/A
        })
        ranking = empty_rows if ranking.empty else pd.concat([ranking, empty_rows], ignore_index=True)

    # Highest spending first inside each currency; a tie -> alphabetical order.
    ranking = ranking.sort_values(
        ["currency", "total_expenses", "category"], ascending=[True, False, True]
    ).reset_index(drop=True)

    # Position inside each currency: 1 = the category with the most spending (Juan Camilo's idea).
    # cumcount() numbers the rows of each group 0, 1, 2...; +1 makes it start at 1.
    # "(no expenses)" rows get no position: "N/A".
    rank = ranking.groupby("currency").cumcount() + 1
    has_expenses = ranking["total_expenses"] > 0
    ranking.insert(1, "rank", rank.astype(object).where(has_expenses, "N/A"))
    return ranking.round(2)


# ---------- 7. Export ----------

def export_reports(valid, invalid, out_dir, input_path):
    folder = Path(out_dir)
    reports = {
        "monthly_summary.csv": monthly_summary(valid),
        "category_ranking.csv": category_ranking(valid),
        "invalid_rows.csv": invalid,
    }
    # First check ALL the paths: never overwrite the original file.
    # resolve() turns both paths into full paths, so "data/x.csv" and "./data/x.csv" match.
    original = Path(input_path).resolve()
    for name in reports:
        if (folder / name).resolve() == original:
            raise ValueError(f"Refusing to overwrite the input file: {original}")

    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, table in reports.items():
        path = folder / name
        table.to_csv(path, index=False, na_rep="N/A")
        written.append(path)
    return written

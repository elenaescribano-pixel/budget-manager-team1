# analysis.py: Release 2, analysis of transactions with pandas.
#
# No print() and no input() in this file: functions take DataFrames and return DataFrames.
# Showing the results is the job of cli.py.
#
# Order of use:
#   1. load_csv            -> read the file (every cell as text)
#   2. check_columns       -> are the 6 columns there?
#   3. check_not_empty     -> is there at least one transaction?
#   4. split_valid_invalid -> split valid and invalid rows (with the reason)
#   5. filter_transactions -> (optional) keep one month and/or one category
#   6. overview / monthly_summary / category_ranking -> summaries PER CURRENCY
#   7. export_reports      -> save the summaries as CSV files

import csv
import io
from pathlib import Path

import pandas as pd

from budget_manager.models import FIELDS
from budget_manager.validation import ALLOWED_CATEGORIES, ALLOWED_CURRENCIES, ALLOWED_KINDS


# ---------- 1-3. Load and check the file ----------

# Key used in df.attrs to keep the rows with extra fields that were taken out before pandas.
EXTRA_FIELD_ROWS = "extra_field_rows"


def is_blank_line(record):
    # pandas skips blank lines (and lines with only spaces or tabs), so we skip them too.
    # A line with only two quotes is NOT blank for pandas: it is an empty row, so it is kept.
    return len(record) == 0 or (len(record) == 1 and record[0] != "" and record[0].strip(" 	") == "")


def find_extra_field_rows(file):
    # Pre-scan with the standard csv module BEFORE pandas reads the file.
    # A row with more fields than the header makes pandas shift the columns (and fail
    # with TypeError) or stop with ParserError, so those rows are found here first.
    # Returns (rows with extra fields, row numbers of the rows that pandas will read).
    with open(file, "r", encoding="utf-8-sig", newline="") as f:
        records = [record for record in csv.reader(f) if not is_blank_line(record)]
    if not records:
        return [], []  # empty file: pandas reports it below
    header = records[0]
    extra_rows = []
    kept_rows = []
    # Row 1 of the file is the header, so the first data row is row 2.
    for row_number, record in enumerate(records[1:], start=2):
        if len(record) > len(header):
            row = {"row": row_number}
            # Keep the values that are under a header column, to show them in the report.
            for position, column in enumerate(header):
                row[column] = record[position]
            row["reason"] = f"extra fields (expected {len(header)}, got {len(record)})"
            extra_rows.append(row)
        else:
            kept_rows.append(row_number)
    return extra_rows, kept_rows


def load_csv(path):
    file = Path(path)
    if not file.exists():
        raise FileNotFoundError(f"File not found: {file}")
    try:
        extra_rows, kept_rows = find_extra_field_rows(file)
    except (csv.Error, UnicodeDecodeError):
        extra_rows, kept_rows = [], []  # let pandas read the file and report the problem
    try:
        if not extra_rows:
            # dtype=str: every cell is read as text (we convert it ourselves when validating).
            # keep_default_na=False: an empty cell is read as "" and not as NaN.
            df = pd.read_csv(file, dtype=str, keep_default_na=False)
        else:
            # Give pandas ONLY the well-formed rows, written again with the csv module
            # (so quotes and commas inside values stay correct).
            with open(file, "r", encoding="utf-8-sig", newline="") as f:
                records = [record for record in csv.reader(f) if not is_blank_line(record)]
            header = records[0]
            text = io.StringIO()
            writer = csv.writer(text)
            writer.writerow(header)
            for record in records[1:]:
                if len(record) <= len(header):
                    writer.writerow(record)
            text.seek(0)
            df = pd.read_csv(text, dtype=str, keep_default_na=False)
            # The rows that are left keep their ORIGINAL row number in the file.
            df.attrs["row_numbers"] = kept_rows
            df.attrs[EXTRA_FIELD_ROWS] = extra_rows
    except pd.errors.EmptyDataError:
        raise ValueError(f"File is empty (no header and no rows): {file}")
    return df


def check_columns(df):
    missing = [column for column in FIELDS if column not in df.columns]
    if missing:
        raise ValueError(
            f"Missing columns: {', '.join(missing)}. "
            f"The file must have these columns: {', '.join(FIELDS)}"
        )


def check_not_empty(df):
    # A file whose rows ALL have extra fields still has transactions: they are invalid rows,
    # not an empty dataset.
    if len(df) == 0 and not df.attrs.get(EXTRA_FIELD_ROWS):
        raise ValueError("Dataset is empty: the file has a header but no transactions")


# ---------- 4. Valid and invalid rows ----------

def add_reason(data, mask, messages):
    # Adds a reason to the rows where mask is True.
    # messages is a Series with one text per row (it includes the wrong value).
    data.loc[mask, "reason"] = data.loc[mask, "reason"] + messages[mask] + "; "


def split_valid_invalid(df):
    # Work on a copy: the original DataFrame (and the file) are never modified.
    extra_rows = df.attrs.get(EXTRA_FIELD_ROWS, [])
    data = df[FIELDS].copy()
    if "row_numbers" in df.attrs:
        # Some rows with extra fields were taken out when loading: use the saved row numbers.
        data["row"] = list(df.attrs["row_numbers"])
    else:
        data["row"] = data.index + 2  # row 1 of the file is the header
    data["reason"] = ""

    # Only NON-ambiguous cleaning: spaces at both ends, and upper/lower case.
    for column in FIELDS:
        data[column] = data[column].str.strip()
    data["kind"] = data["kind"].str.lower()
    data["category"] = data["category"].str.lower()
    data["currency"] = data["currency"].str.upper()

    # Rule 0: no cell may be empty.
    for column in FIELDS:
        empty = data[column] == ""
        # Same text for every row: a Series with the same value repeated.
        add_reason(data, empty, pd.Series(column + " is missing", index=data.index))
    # filled["date"] is True in the rows where the date is NOT empty.
    # This way an empty cell only gets "is missing", not also "wrong format".
    filled = {column: data[column] != "" for column in FIELDS}

    # Rule 1: id = "T" + 3 digits. The id is NOT upper-cased: it is a key, and
    # changing it could silently turn "t018" into a copy of an existing "T018".
    good_id = (
        data["id"].str.startswith("T")
        & (data["id"].str.len() == 4)
        & data["id"].str[1:].str.isdigit()
    )
    add_reason(data, filled["id"] & ~good_id,
               "id must be 'T' followed by 3 digits (got '" + data["id"] + "')")

    # Rule 2: repeated id -> EVERY row with that id is invalid (keep=False).
    # We cannot know which copy is right, so we pick none and nothing is counted twice.
    # (Group decision, taken from Alejandro's and Mads's versions.)
    repeated = filled["id"] & data["id"].duplicated(keep=False)
    # For each repeated id, the rows where it appears: {"T102": "3, 4"}
    rows_by_id = {}
    for id_, row in zip(data.loc[repeated, "id"], data.loc[repeated, "row"]):
        rows_by_id[id_] = f"{rows_by_id[id_]}, {row}" if id_ in rows_by_id else str(row)
    rows_text = data["id"].map(lambda id_: rows_by_id.get(id_, ""))
    add_reason(data, repeated,
               "duplicate id '" + data["id"] + "' (rows " + rows_text + "; all copies excluded)")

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
    not_finite = numbers.isin([float("inf"), float("-inf")])
    not_positive = numbers.notna() & ~not_finite & (numbers <= 0)
    add_reason(data, not_a_number, "amount must be a number (got '" + data["amount"] + "')")
    add_reason(data, not_finite, "amount must be a finite number (got '" + data["amount"] + "')")
    add_reason(data, not_positive, "amount must be > 0 (got '" + data["amount"] + "')")

    # Remove the last "; " from each reason.
    data["reason"] = data["reason"].str.rstrip("; ")

    invalid = data[data["reason"] != ""]
    invalid = invalid[["row"] + FIELDS + ["reason"]].reset_index(drop=True)

    valid = data[data["reason"] == ""].copy()
    # astype(float): money is always a float, also when it was typed as "5".
    valid["amount"] = pd.to_numeric(valid["amount"]).astype(float)
    valid["month"] = valid["date"].str[:7]  # derived column: "2026-09-04" -> "2026-09"
    valid = valid[["row"] + FIELDS + ["month"]].reset_index(drop=True)

    # Add the rows with extra fields (found when loading) and keep the file order.
    if extra_rows:
        extra = pd.DataFrame(extra_rows)
        for column in FIELDS:
            if column not in extra.columns:
                extra[column] = ""
        extra = extra[["row"] + FIELDS + ["reason"]].fillna("")
        invalid = pd.concat([invalid, extra], ignore_index=True)
        invalid = invalid.sort_values("row", kind="stable").reset_index(drop=True)
        invalid["row"] = invalid["row"].astype(int)  # concat with an empty table can turn ints into 2.0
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

    # Currencies without any expense: total 0 -> the % cannot be calculated (N/A).
    without_expenses = [c for c in sorted(valid["currency"].unique()) if c not in ranking["currency"].values]
    if without_expenses:
        empty_rows = pd.DataFrame({
            "currency": without_expenses,
            "category": ["(no expenses)"] * len(without_expenses),
            "total_expenses": [0.0] * len(without_expenses),
            "currency_total_expenses": [0.0] * len(without_expenses),
            "share_pct": [float("nan")] * len(without_expenses),  # shown as N/A
        })
        ranking = pd.concat([ranking, empty_rows], ignore_index=True)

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

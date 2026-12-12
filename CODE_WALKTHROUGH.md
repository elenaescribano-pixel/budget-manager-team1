# Code walkthrough

A plain-language tour of the final version, so any of us can explain any line in the Q&A.
Read it top to bottom once (about 25 minutes), with `src/budget_manager/analysis.py` open next to it.

## The map

```
budget-manager/
  cli.py                     shortcut: "python cli.py ..." works without PYTHONPATH
  src/budget_manager/
    models.py                Release 1: the Transaction class + FIELDS (the 6 column names)
    validation.py            Release 1: one check per field + the allowed lists
    services.py              Release 1: add, totals, balance (no print, no files)
    storage.py               Release 1: load/save CSV with the csv module
    analysis.py              Release 2: ALL the pandas code (no print, no files read except load_csv)
    cli.py                   argparse commands; the only file that prints
  tests/
    test_budget.py           13 tests, Release 1
    test_analysis.py         17 tests, Release 2 functions
    test_cli.py              8 tests, the real commands
  data/                      sample_valid (22 rows), sample_invalid (15 rows), stress_test (24 rows),
                             sample_transactions (Release 1 sample)
  results/                   committed example exports
```

One sentence to remember: **data flows down a pipeline in `analysis.py`, and only `cli.py` talks to the user.**

---

## 1. `cli.py` at the root (10 lines)

```python
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from budget_manager.cli import main
```

- `Path(__file__)` is this file. `.resolve().parent` is the folder it is in. `/ "src"` adds the
  `src` folder. `sys.path` is the list of folders Python searches for imports; putting `src`
  first means `import budget_manager` works without `PYTHONPATH`.
- `if __name__ == "__main__": main()` runs only when the file is executed, not when imported.

## 2. `analysis.py`: the pipeline

### `load_csv(path)`

```python
if not file.exists():
    raise FileNotFoundError(f"File not found: {file}")
df = pd.read_csv(file, dtype=str, keep_default_na=False)
except pd.errors.EmptyDataError: raise ValueError(...)
```

- We raise, we do not print: printing is the CLI's job.
- `dtype=str`: pandas must not guess types. Without it `62.40` becomes the number `62.4` and an
  id like `001` could lose its zeros. We want to see exactly what was typed.
- `keep_default_na=False`: without it, an empty cell and the text `NaN` both become `NaN`, and
  we could not tell "amount is missing" from "amount is the word NaN". With it, empty is `""`.
- `EmptyDataError` is what pandas raises for a 0-byte file (no header at all). We turn it into a
  `ValueError` with a clear message.

### `check_columns(df)` and `check_not_empty(df)`

```python
missing = [column for column in FIELDS if column not in df.columns]
```

A list comprehension: keep every expected column that is not in the file. If the list is not
empty, raise one error naming all of them. `check_not_empty` raises if there is a header but
`len(df) == 0`.

### `add_reason(data, mask, messages)` (the helper behind all validation)

```python
data.loc[mask, "reason"] = data.loc[mask, "reason"] + messages[mask] + "; "
```

- `mask` is a True/False Series, one value per row.
- `data.loc[mask, "reason"]` selects the `reason` cell of only the True rows.
- We **add** text to what is already there, so a row can collect several reasons.

### `split_valid_invalid(df)`: the core

Read it as five steps.

**Step 1. Copy and number the rows.**

```python
data = df[FIELDS].copy()
data["row"] = data.index + 2
data["reason"] = ""
```

`.copy()` so we never change the caller's DataFrame. The index starts at 0 and line 1 of the
file is the header, so the first data row is file row 2. `reason` starts empty for every row.

**Step 2. Harmless cleaning.**

```python
data[column] = data[column].str.strip()
data["kind"] = data["kind"].str.lower()
data["currency"] = data["currency"].str.upper()
```

`.str` gives string methods for a whole column at once. Spaces at both ends are removed from
every column; case is fixed only for kind, category and currency. The id is **not** upper-cased
(decision D3).

**Step 3. Missing cells first.**

```python
empty = data[column] == ""
add_reason(data, empty, pd.Series(column + " is missing", index=data.index))
filled = {column: data[column] != "" for column in FIELDS}
```

- `pd.Series(text, index=data.index)` repeats the same text on every row, so it has the same
  shape as `mask` (add_reason expects a Series).
- `filled` is a dictionary of masks: `filled["date"]` is True where the date is not empty. Every
  later rule uses `filled[...] & ...`, so an empty cell gets only "is missing", not also
  "wrong format".

**Step 4. One mask per rule.**

| Rule | Key line | How it works |
|---|---|---|
| id format | `str.startswith("T") & (str.len() == 4) & str[1:].str.isdigit()` | Three masks joined with `&` (and). `~good_id` means "not good". |
| duplicates | `data["id"].duplicated(keep=False)` | `keep=False` marks **every** copy, not just the later ones. |
| date | `pd.to_datetime(..., format="%Y-%m-%d", errors="coerce")` | Anything that is not a real date in that exact format becomes `NaT` (not a time). `2026-02-30` is not real, so `NaT`. Then `.isna()` finds them. |
| kind, category, currency | `~data["kind"].isin(ALLOWED_KINDS)` | `isin` is True when the value is in the list; `~` flips it. |
| amount | `pd.to_numeric(..., errors="coerce")` | Text that is not a number (`abc`, `12,50`) becomes `NaN`. |

The messages are built for the whole column at once:

```python
"date must be a real date in format YYYY-MM-DD (got '" + data["date"] + "')"
```

Text + Series + text gives a Series with one message per row, each with that row's value.
`add_reason` then keeps only the rows where the mask is True.

The duplicate message lists all the rows with the same id. A small dictionary is built first:

```python
rows_by_id = {}
for id_, row in zip(data.loc[repeated, "id"], data.loc[repeated, "row"]):
    rows_by_id[id_] = f"{rows_by_id[id_]}, {row}" if id_ in rows_by_id else str(row)
```

`zip` walks the ids and row numbers of the repeated rows in pairs. The conditional expression
(`x if condition else y`, Session 7) either starts the text (`"3"`) or adds to it (`"3, 4"`).
Result: `{"T102": "3, 4"}`. Then `.map(...)` looks up that text for every row.

The amount needs three masks, in this order:

```python
not_a_number = filled["amount"] & numbers.isna()
not_finite = numbers.isin([float("inf"), float("-inf")])
not_positive = numbers.notna() & ~not_finite & (numbers <= 0)
```

- `inf` passes `to_numeric` (it is a float), so it needs its own check.
- `~not_finite` stops `-inf` from also getting "must be > 0": one clear reason, not two.

**Step 5. Split.**

```python
data["reason"] = data["reason"].str.rstrip("; ")
invalid = data[data["reason"] != ""]
valid = data[data["reason"] == ""].copy()
valid["amount"] = pd.to_numeric(valid["amount"]).astype(float)
valid["month"] = valid["date"].str[:7]
```

- Remove the trailing `"; "`.
- A row with any reason goes to `invalid`, the rest to `valid`. Every row lands in exactly one
  (a test checks this: `test_no_row_disappears`).
- Only now do we convert the amount to a number, because now we know it is a valid one.
  `.astype(float)` so `5` becomes `5.0`.
- `month` is a **derived column**: the first 7 characters of `2026-10-06` are `2026-10`.

### `filter_transactions(valid, month, category)`

Checks the filter values first (a wrong month is an error, not an empty result), then keeps the
matching rows with boolean indexing: `result[result["month"] == month]`. Category is
lower-cased so `--category Food` works.

### `add_income_expense(valid)`

```python
data["income"] = 0.0
data.loc[is_income, "income"] = data.loc[is_income, "amount"]
```

Two derived columns. Each row puts its amount in `income` or in `expense`, the other stays 0.
This lets us sum income and expenses in one `groupby`.

### `overview`, `monthly_summary`

```python
data.groupby("currency", as_index=False).agg(
    transactions=("id", "size"),
    total_income=("income", "sum"),
    total_expenses=("expense", "sum"),
)
```

- **Named aggregation**: `new_column=(source_column, function)`. `"size"` counts rows.
- `as_index=False` keeps `currency` as a normal column (same as `.reset_index()`).
- `currency` is always a group column, so EUR and USD are never in the same sum.
- `monthly_summary` is the same with `groupby(["currency", "month"])`.
- `.round(2)` at the end: money with 2 decimals.

### `category_ranking(valid)`

```python
ranking["currency_total_expenses"] = ranking.groupby("currency")["total_expenses"].transform("sum")
ranking["share_pct"] = ranking["total_expenses"] / ranking["currency_total_expenses"] * 100
```

- `transform("sum")` is like `sum`, but instead of one row per currency it returns the total
  **on every row** of that currency, so we can divide row by row. That total is the
  denominator, and we keep it as a column so anyone can check the %.
- Currencies with only income have no expense rows, so they would vanish. We add a
  `(no expenses)` row for them with `share_pct = NaN`; the CLI prints NaN as `N/A`
  (`na_rep="N/A"`) and the export writes `N/A`.
- `sort_values([...], ascending=[True, False, True])`: currency A to Z, biggest spending
  first, ties alphabetical.

```python
rank = ranking.groupby("currency").cumcount() + 1
ranking.insert(1, "rank", rank.astype(object).where(has_expenses, "N/A"))
```

- `cumcount()` numbers the rows inside each currency 0, 1, 2...; `+ 1` starts at 1.
- `.where(condition, other)` keeps the value where the condition is True, otherwise puts
  `"N/A"`. `astype(object)` lets one column hold both numbers and the text `"N/A"`.
- `insert(1, ...)` puts the column in position 1 (right after currency).

### `export_reports(valid, invalid, out_dir, input_path)`

```python
original = Path(input_path).resolve()
for name in reports:
    if (folder / name).resolve() == original:
        raise ValueError(...)
folder.mkdir(parents=True, exist_ok=True)
table.to_csv(path, index=False, na_rep="N/A")
```

- `resolve()` gives the full absolute path, so two spellings of the same file compare equal.
- **All** paths are checked before **any** file is written: either everything is exported or
  nothing is.
- `mkdir(parents=True, exist_ok=True)`: create the folder and its parents; no error if it exists.
- `index=False`: do not write pandas' 0, 1, 2 index as a column.

## 3. `src/budget_manager/cli.py`

- `build_parser()`: argparse with a global `--file` and subcommands
  (`add_subparsers(dest="command", required=True)`, Session 7). Release 1: `add`, `list`,
  `report`. Release 2: `analyse`, `validate`, `export`.
- `main(argv=None)`: `parse_args(argv)`. With `None`, argparse reads the real terminal; tests
  pass a list like `["--file", "x.csv", "analyse"]`. Then it sends the command to
  `run_release_1` or `run_release_2`.
- `run_release_2`: runs the pipeline inside one `try`. Any `FileNotFoundError` or `ValueError`
  becomes `Error: ...` on `sys.stderr` and `sys.exit(1)`. That is why a missing file never shows
  a traceback.
- `run_analyse`: filter first (so a bad filter fails before printing anything), then the
  quality report, then the three tables. `show_table` prints with `to_string(index=False,
  na_rep="N/A", float_format="{:.2f}".format)`.
- `run_validate`: quality report only; exit code 1 if anything is invalid, so a script can stop
  before analysing a bad file.
- `run_release_1`: blocks `add` when the file has invalid rows, because saving would rewrite
  the file without them.

## 4. Release 1 files (from Practice 1, unchanged except comments)

- `models.py`: `Transaction.__init__` calls one `validate_*` function per field, so an invalid
  transaction can never exist. `to_dict()` for saving, `__str__` for printing.
- `validation.py`: `validate_amount` uses `math.isfinite` before `<= 0`, because `nan <= 0`
  is False and would slip through. The allowed lists here are imported by `analysis.py`.
- `services.py`: `next_id` finds the highest number and formats `T{n:03d}`.
- `storage.py`: `csv.DictReader`, `enumerate(reader, start=2)` for row numbers, and a safe save
  (write a `.tmp` file, then `replace` the real file).

## 5. Tests (38)

Run: `python -m pytest -q`. `pyproject.toml` sets `pythonpath = ["src"]`, so pytest finds
the package.

- Expected values are written by hand from the CSV files (EUR income 3 x 2000 + 200 = 6200).
- `with pytest.raises(ValueError) as error:` then `str(error.value) == "..."` checks the exact
  message.
- Fixtures: `tmp_path` (a fresh temporary folder), `capsys` (captures printed text).
- `test_root_shortcut_runs_like_a_user` starts `python cli.py` as a separate program with
  `subprocess.run` and checks the exit code and output.
- Lesson we learned: if two test functions in one file have the same name, the second
  replaces the first and pytest silently runs one fewer test. Check the "N passed" number.

## 6. Questions we might get, and the line that answers them

| Question | Answer | Where |
|---|---|---|
| Why read everything as text? | So validation sees exactly what was typed; empty stays `""` | `load_csv` |
| How does a row get several reasons? | `add_reason` appends with `+`, it never replaces | `add_reason` |
| Why `errors="coerce"`? | Bad values become NaN/NaT instead of crashing; then we report them | `to_numeric`, `to_datetime` |
| Why is `2026-02-30` invalid? | `to_datetime` with a fixed format only accepts real calendar dates | rule 3 |
| What is the denominator? | Total expenses of the same currency, after filters | `transform("sum")` |
| Why both copies of a duplicate? | Order is not evidence; nothing counted twice | `duplicated(keep=False)` |
| How do you protect the input file? | Compare resolved paths before writing anything | `export_reports` |
| Why does `main` take `argv`? | So tests can run the real commands | `main(argv=None)` |
| What happens with `1e2`? | It is a valid number (100); documented as a limitation | README |
| What if the file has a blank line? | pandas skips it, so later row numbers are one lower; documented | README |
| Why float, not Decimal? | pandas stores Decimal as Python objects; we round to 2 decimals; stress test gives the same 262.80 as Decimal | D6 |

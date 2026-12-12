# Personal Budget Manager: group final version (Practice 2)

Command-line app to record personal income and expenses (**Release 1**) and to analyse a
transactions file with **pandas** (**Release 2**): data-quality checks, per-currency summaries,
a category ranking with percentages, filters and CSV exports.

**Team:** Alejandro, Elena, Felipe, Juan Camilo, Lorena, Mads (Programming with Python, MSc Fintech & MSc in Computer Science & Digital Innovation, IE University)
**Reviewed submission:** commit `2eb9be2` (latest commit before the Practice 2 deadline, the one the professor reviewed).
**This version:** the feedback release on `main` that follows it ("Apply professor feedback"); `git log --oneline -3` shows its hash.

## Changes after the professor's feedback (Practice 2 review)

| Feedback | From | What changed | Test |
|---|---|---|---|
| Exported ranking: include `N/A` for currencies with no expenses | Felipe · Mads | Every supported currency (EUR, USD) always appears in `category_ranking.csv`. A currency with no expenses (only income, no rows, or nothing left after a filter) gets one `(no expenses)` row with `rank = N/A` and `share_pct = N/A`. | `test_ranking_lists_currency_with_no_rows_as_na`, `test_exported_ranking_writes_na_text` |
| Duplicate ids: exclude and flag **all** copies until the user resolves them | Felipe · Lorena · Juan Camilo · Elena | Release 2 already excluded all copies; now malformed copies count too, and the reason lists every line. Release 1 (`storage.py`) used to keep the first copy: now it rejects every copy as well. | `test_three_copies_are_all_flagged_and_excluded`, `test_duplicate_with_a_malformed_copy_flags_both`, `test_sample_file_reports_bad_rows` |
| Detect rows with extra fields before deriving line numbers | Juan Camilo · Alejandro · Elena | New `csv_rows.py` reads the file with the `csv` module first: rows with extra **or missing** fields are flagged, and every row keeps the **real line number** of the file (blank lines and quoted line breaks counted). Shared by both releases. | `test_line_numbers_count_blank_lines`, `test_line_numbers_with_a_quoted_line_break`, `test_row_with_missing_fields_is_reported_not_shifted` |
| Protect invalid records when the Practice 1 menu saves | Alejo | `add` no longer has to be blocked: invalid rows are written back **unchanged** (at the end of the file) and the user is warned. New ids skip the ids of invalid rows, so no new duplicate is created. A wrong header still blocks `add`. | `test_load_and_save_cycle_keeps_invalid_rows`, `test_add_keeps_invalid_rows_and_warns` |
| Replace the commit placeholder with a real reference; complete the second AI check; explain grouping, % and invalid-row logic | Alejandro · Lorena · Elena | This README (see "How the analysis works") and `AI_DISCLOSURE.md` (checks with expected value, actual value and correction). | |

## Where this version comes from

Each of us built Practice 2 alone. To choose fairly, we ran all six versions on the same
24-row stress-test file (`data/stress_test.csv`: impossible dates, `12,50`, `NaN`, `inf`,
duplicates, lowercase ids, a row with four errors). Elena's version was the strongest base, and
we added the best idea from five other versions:

| Idea | From |
|---|---|
| Exclude every copy of a duplicate id | Alejandro, Mads |
| `main(argv)` and CLI tests in `tests/test_cli.py` | Alejandro |
| Root `cli.py`, so `python cli.py ...` works without `PYTHONPATH` | Mads |
| `validate` command, exit code 1 if any row is invalid | Lorena, Juan Camilo |
| `rank` column in the expense ranking | Juan Camilo |
| `test_no_row_disappears` + uv setup (`pyproject.toml`) | Felipe |

The full reasoning, with the alternatives we rejected, is in [`DECISIONS.md`](DECISIONS.md).

## Setup

Python 3.11 or newer (pandas 3 needs it). From the `budget-manager` folder, either with uv:

```bash
uv sync                          # creates .venv and installs pandas + pytest
uv run python cli.py --help
uv run pytest -q
```

or with pip:

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python cli.py --help
python -m pytest -q
```

The commands below use the pip form; with uv, put `uv run` in front.

## Release 2: analysis with pandas

### Analyse a file

```bash
python cli.py --file data/sample_valid.csv analyse
```

Prints a data-quality report (valid and invalid rows, with the row number, the reason and the
wrong value), then an overview, a monthly summary and an expense ranking with percentages,
**all per currency**.

### Filter (year-month and/or category)

```bash
python cli.py --file data/sample_valid.csv analyse --month 2026-10
python cli.py --file data/sample_valid.csv analyse --category food
python cli.py --file data/sample_valid.csv analyse --month 2026-10 --category food
```

The filter runs before the summaries, so all totals and percentages are for the filtered rows.

### Only check data quality

```bash
python cli.py --file data/sample_invalid.csv validate     # exit code 1: 13 invalid rows
python cli.py --file data/sample_valid.csv validate       # "All rows are valid."
```

### Export the reports

```bash
python cli.py --file data/sample_valid.csv export --out-dir results
python cli.py --file data/sample_invalid.csv export --out-dir results/invalid_sample
python cli.py --file data/stress_test.csv export --out-dir results/stress_test
python cli.py --file data/sample_malformed.csv export --out-dir results/malformed_sample
```

`data/sample_malformed.csv` shows the feedback cases: a row with an extra field (line 3), a blank line (5),
a row with missing fields (6), an id used three times (7-9) and a duplicate whose first copy
has extra fields (10-11). Its `results/malformed_sample/category_ranking.csv`:

```
currency,rank,category,total_expenses,currency_total_expenses,share_pct
EUR,1,transport,12.0,12.0,100.0
USD,N/A,(no expenses),0.0,0.0,N/A
```

Each export writes three files (`--month` and `--category` also work here):

| File | Columns |
|---|---|
| `monthly_summary.csv` | currency, month, transactions, income, expenses, balance |
| `category_ranking.csv` | currency, rank, category, total_expenses, currency_total_expenses, share_pct |
| `invalid_rows.csv` | row, id, date, kind, category, amount, currency, reason |

The exported examples are committed in [`results/`](results/). The input file is only read,
never modified, and `export` refuses to write a report over the input file.

### Example output

```
$ python cli.py --file data/sample_valid.csv analyse
File: data/sample_valid.csv
Data quality: 22 valid rows, 0 invalid rows

== Overview (per currency) ==
currency  transactions  total_income  total_expenses  balance
     EUR            18       6200.00         3440.00  2760.00
     USD             4        500.00          300.00   200.00

== Monthly summary (per currency) ==
currency   month  transactions  income  expenses  balance
     EUR 2026-09             6 2000.00   1100.00   900.00
     EUR 2026-10             7 2200.00   1140.00  1060.00
     EUR 2026-11             5 2000.00   1200.00   800.00
     USD 2026-10             2  500.00    150.00   350.00
     USD 2026-11             2    0.00    150.00  -150.00

== Expense ranking by category (per currency) ==
currency rank  category  total_expenses  currency_total_expenses  share_pct
     EUR    1   housing         2400.00                  3440.00      69.77
     EUR    2      food          480.00                  3440.00      13.95
     EUR    3   leisure          370.00                  3440.00      10.76
     EUR    4 transport          140.00                  3440.00       4.07
     EUR    5    health           50.00                  3440.00       1.45
     USD    1   leisure          150.00                   300.00      50.00
     USD    2 transport          100.00                   300.00      33.33
     USD    3      food           50.00                   300.00      16.67
share_pct = total_expenses / currency_total_expenses * 100 (denominator: total expenses of the same currency; N/A when it is 0)
```

```
$ python cli.py --file data/sample_invalid.csv analyse
File: data/sample_invalid.csv
Data quality: 2 valid rows, 13 invalid rows
  Row 3 (id 'T102'): duplicate id 'T102' (rows 3, 4; all copies excluded until resolved)
  Row 4 (id 'T102'): duplicate id 'T102' (rows 3, 4; all copies excluded until resolved)
  Row 5 (id 'T103'): date must be a real date in format YYYY-MM-DD (got '2026-13-45')
  Row 6 (id 'T104'): amount must be a number (got 'abc')
  Row 7 (id 'T105'): amount must be > 0 (got '-5')
  Row 8 (id 'T106'): amount must be > 0 (got '0')
  Row 9 (id 'T107'): amount must be a finite number (got 'inf')
  Row 10 (id 'T108'): kind must be one of expense, income (got 'gift')
  Row 11 (id 'T109'): category must be one of food, transport, housing, leisure, health, salary, other (got 'unicorns')
  Row 12 (id 'T110'): currency must be one of EUR, USD (got 'GBP')
  Row 13 (id 'abc'): id must be 'T' followed by 3 digits (got 'abc')
  Row 14 (id 'T111'): date is missing
  Row 15 (id 'T112'): date must be a real date in format YYYY-MM-DD (got '05/09/2026')

== Overview (per currency) ==
currency  transactions  total_income  total_expenses  balance
     EUR             1       1500.00            0.00  1500.00
     USD             1          0.00           25.00   -25.00
...
== Expense ranking by category (per currency) ==
currency rank      category  total_expenses  currency_total_expenses  share_pct
     EUR  N/A (no expenses)            0.00                     0.00        N/A
     USD    1        health           25.00                    25.00     100.00
```

### Error messages (exit code 1, never a traceback)

| Situation | Message |
|---|---|
| File does not exist | `Error: File not found: nope.csv` |
| File of 0 bytes | `Error: File is empty (no header and no rows): ...` |
| Header but no rows | `Error: Dataset is empty: the file has a header but no transactions` |
| File is not UTF-8 | `Error: File could not be read as a UTF-8 CSV file: ...` |
| Missing columns | `Error: Missing columns: date, kind, category, currency. The file must have these columns: ...` |
| Wrong filter | `Error: month must be in format YYYY-MM, e.g. 2026-10 (got '10-2026')` |
| No valid rows | `No valid transactions to analyse.` |
| `validate` finds invalid rows | `Fix these rows in the source file; the analysis ignores them.` |

### Validation rules

| Column | Rule |
|---|---|
| (row) | Exactly 6 fields. A row with **extra** or **missing** fields is invalid (`extra fields (expected 6, got 7)`); its values are not checked further because they may be shifted. |
| id | `T` followed by 3 digits (`T001`). Case is not changed: `t018` is invalid. **Duplicates:** every row that shares an id is invalid, malformed copies included, and the reason lists all their lines ("all copies excluded until resolved"). No copy is kept until the user fixes the file. |
| date | A real date in format `YYYY-MM-DD` (`2026-13-45`, `2026-02-30` and `05/09/2026` are invalid) |
| kind | `expense` or `income` |
| category | `food`, `transport`, `housing`, `leisure`, `health`, `salary`, `other` |
| amount | A number, finite (`inf`, `NaN` are invalid) and greater than 0. A decimal comma (`12,50`) is invalid. |
| currency | `EUR` or `USD`. Totals and percentages are always calculated separately per currency. |

Every cell is required. A row can break several rules: all of them are listed, separated by `;`.
Cleaning is limited to changes that cannot alter the meaning: spaces at both ends are removed,
`kind` and `category` are lower-cased and `currency` is upper-cased. Dates and amounts are
never guessed.

### How the analysis works

- **Reading and line numbers:** `csv_rows.read_rows` reads the file with Python's `csv` module
  **before** pandas. Each row keeps the real line where it starts (`reader.line_num`), so blank
  lines and line breaks inside quotes never shift the numbers. Rows with more or fewer fields
  than the header are flagged here, before anything is interpreted. Then pandas builds the
  table with every cell as text (`dtype=str`), so empty stays `""`.
- **Invalid rows:** a `reason` column starts empty; each rule builds a True/False mask and adds its
  message (with the wrong value) to the rows that break it. Rows whose `reason` is still empty
  are valid; every other row goes to `invalid_rows.csv` with its file line and **all** its reasons.
  Every row ends in exactly one of the two tables.
- **Duplicate ids:** `duplicated(keep=False)` marks **every** copy, including malformed ones. None is
  analysed, and the reason lists all lines, until the user decides which copy is right.
- **Monthly grouping:** `month` is the first 7 characters of the date (`2026-10-06` -> `2026-10`).
  Valid rows are grouped by `currency` and `month`; income and expenses are summed separately.
- **Category percentage:** expenses are grouped by `currency` and `category`.
  `share_pct = total_expenses / currency_total_expenses * 100`; the denominator is the total
  expenses **of the same currency, after filters** (computed with `transform("sum")`).
- **Currencies with no expenses:** every supported currency is in the ranking. If its total
  expenses are 0 (only income, no rows, or nothing left after a filter), its row is
  `(no expenses)` with `rank` and `share_pct` = `N/A` (0 / 0 cannot be calculated), on screen and in the CSV.

### Interpretation of the sample data (`data/sample_valid.csv`)

1. **Housing dominates spending:** in EUR, housing is 2,400 of 3,440 total expenses, **69.77%**.
   The next category, food, is only 13.95%.
2. **November had the lowest EUR balance:** 800 EUR, against 900 in September and 1,060 in
   October. Expenses rose to 1,200 EUR, mainly because leisure went from 60 (September) to 210
   (November); October was the best month because of an extra 200 EUR income.

**Limitation:** the data are synthetic and small (22 transactions over 3 months, only 4 in
USD), so they show how the tool works rather than real habits. EUR and USD cannot be compared
or combined because there is no exchange rate in the data.

## Release 1: record transactions

```bash
python cli.py add expense food 18.50
python cli.py add income salary 1200 --date 2026-09-01
python cli.py add expense food 20 --currency USD
python cli.py list
python cli.py report
```

Data is saved in `data/transactions.csv` (created automatically, not committed). Use `--file`
to choose another file, e.g. `--file data/sample_transactions.csv` (Release 1 sample with
valid and invalid rows).

**Invalid rows are protected when Release 1 saves.** `list` and `report` skip invalid rows and
print each one with its file line. `add` saves the valid transactions plus the new one, and writes
every invalid row (bad values, extra or missing fields, all copies of a duplicate id) back
**unchanged** at the end of the file, with a warning: nothing is silently dropped. The new id
also skips ids used by invalid rows (e.g. `T010` when `T009` is an invalid row), so saving never
creates a new duplicate. If the header or the encoding is wrong, no row can be read safely and
`add` is refused without touching the file.

## Tests

```bash
python -m pytest -q        # 58 tests: Release 1 (17), Release 2 analysis (31), CLI (10)
```

`pyproject.toml` tells pytest where the code is, so no `PYTHONPATH` is needed. Tests use
pytest's `tmp_path` for temporary files, so nothing is written into the project.

- `tests/test_analysis.py`: normal summary (EUR 6200 / 3440 / 2760, USD separate), monthly
  summary, ranking and percentages, filter (October + food = T009, 150 EUR), wrong month,
  boundary cases (only income -> N/A, header-only file, 0-byte file, whole-number amounts),
  invalid sample with reasons, duplicate rule, no row disappears, the full stress test,
  missing columns, missing file, export + read-back, refusal to overwrite the input, rows with
  extra/missing fields, real line numbers (blank lines, quoted line breaks), every copy of a
  duplicate id flagged (also malformed copies), `N/A` for currencies with no expenses, non-UTF-8 file.
- `tests/test_cli.py`: the real commands through `main(argv)`, exit codes, the one-line error
  for a missing file, `python cli.py` run as a separate program, `add` keeping invalid rows, and
  `add` refused (file untouched) when the header is wrong.
- `tests/test_budget.py`: Release 1 rules, round trip save/load, sample with bad rows, load-and-save
  cycle that keeps every invalid row, ids of invalid rows never reused.

## Known limitations

- Only EUR and USD; there is no currency conversion, so totals are never combined.
- Money is a float rounded to 2 decimals in every report (see `DECISIONS.md`, D6).
- When Release 1 saves, invalid rows are kept but moved to the end of the file, so their line
  numbers can change after an `add` (the warning says so).
- `1e2` is read as the number 100 (scientific notation is a valid number in Python and pandas).
- Categories and currencies are fixed lists in `validation.py`; new ones need a code change.
- Extra columns in the CSV are ignored. Release 1 has no edit, delete or undo.

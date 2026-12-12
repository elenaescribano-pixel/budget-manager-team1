# Design rationale

The full decision log, with every alternative from the six team versions, is in
[`DECISIONS.md`](DECISIONS.md). This file explains the two choices the brief asks for.

## Cleaning decision: fix only what is unambiguous, report everything else

The analysis only makes changes that cannot alter the meaning of a value: spaces at both ends
are removed, `kind` and `category` are lower-cased and `currency` is upper-cased (`" Food "` and
`"food"` are clearly the same category). Anything that would need a guess is never corrected:
an impossible date (`2026-13-45`), a date in another format (`05/09/2026`), a decimal comma
(`12,50`), a non-numeric, non-finite or non-positive amount, an id in lower case, or an unknown
currency is reported as an invalid row, with its file row number, every reason and the wrong
value. A row with extra or missing fields is reported before any value is read. For duplicate ids,
every row that shares the id (malformed copies included) is reported and excluded until the user
resolves it, in both releases: the program
cannot know which copy is right, must not silently pick one, and must never count a
transaction twice. The original file is never modified; invalid rows are listed and exported to
`invalid_rows.csv` so the user can fix the source.

## Architectural choice: one pipeline, one job per module

```
CSV file
  -> load_csv            (csv module first: extra/missing fields + real line numbers; then every cell as text)
  -> check_columns       (6 columns present?)
  -> check_not_empty     (any rows?)
  -> split_valid_invalid (one mask per rule -> valid table + invalid table with reasons)
  -> filter_transactions (optional --month / --category)
  -> overview / monthly_summary / category_ranking   (always grouped by currency)
  -> cli.py prints them, or export_reports writes 3 CSV files
```

All pandas code lives in `analysis.py` and only receives and returns DataFrames: no `print`,
no `input`. `cli.py` only parses commands with argparse and prints or exports what
`analysis.py` returns, the same split as Release 1 (`services.py` and `storage.py` hold the
logic, `cli.py` talks to the user). The allowed kinds, categories, currencies and the column
list are imported from `validation.py` and `models.py`, so both releases apply the same rules
and a rule changes in one place. This makes the analysis testable without a terminal
(`tests/test_analysis.py` calls the functions directly), and `main(argv)` makes the commands
testable too (`tests/test_cli.py`).

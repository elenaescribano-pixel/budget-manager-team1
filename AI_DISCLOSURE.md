# AI disclosure (group final version)

## Individual versions

Each member's individual Practice 2 repository has its own AI disclosure. Those versions are
the inputs to this one.

## Group final version

**Tool:** Claude (Anthropic, model Claude Opus 5.5), through Claude Code and the Claude app.

**What the AI did:**
- Cloned and ran all six individual versions on the shared stress-test CSV and summarised the
  differences (the table in `DECISIONS.md`).
- Wrote the two group patches that merge ideas from other versions into Elena's code
  (exclude-all duplicates, `main(argv)` + CLI tests, root `cli.py`, `validate`, `rank`).
- Translated the comments to English, added `pyproject.toml`, moved the tests to pytest
  `tmp_path` and added six tests, including the stress-test regression test.
- Drafted `README.md`, `DESIGN.md`, `DECISIONS.md`, `CODE_WALKTHROUGH.md`, the presentation and
  the demo script.

**What we did and checked ourselves:**
- Each of us wrote and submitted our own version; the ideas being merged are ours.
- We chose the rules (duplicate policy, cleaning, closed lists) after discussing the stress
  test results, and every member can explain the module they present.
- We reran `python -m pytest -q` (38 passed at that point; 58 after the feedback round) and the four demo commands on our own laptops and
  compared the numbers with the hand-calculated values in the tests
  (EUR 6200 / 3440 / 2760, housing 2400 / 3440 = 69.77%).

**Verification examples:**
- `2400 / 3440 * 100 = 69.767...` rounds to 69.77, which is what the ranking prints.
- Stress test: EUR expenses 40.50 + 100 + 10 + 12 + 100 + 0.10 + 0.20 = 262.80, matching
  Alejandro's Decimal version.


## Feedback round (12 Dec 2026, after the Practice 2 review)

**Tool:** Grok Bot (AI assistant), working on a copy of the repository.

**What the AI did:** implemented the five feedback points (N/A rows in the ranking, all copies
of a duplicate id excluded and flagged in both releases, the shared csv pre-scan with real line
numbers, invalid rows kept when Release 1 saves, documentation), wrote 16 new tests and
updated 3, regenerated `results/` and updated these documents.

**What we checked ourselves:** for every check below we wrote the expected value by hand
**before** running the code, ran the old version and the new version, and compared.

### Check 1: Release 1 duplicates (keep-first was still there)

- **Input:** `data/sample_transactions.csv`, where `T001` is on lines 2 and 11.
- **Expected:** neither copy is loaded; valid ids `T002, T008`; both lines reported.
- **Actual (old code):** `T001, T002, T008` and only line 11 reported (`id must be unique ('T001' is repeated)`).
  Release 2 excluded all copies, but Release 1 (`storage.py`) still trusted the first one.
- **Correction:** `storage.read_file` counts the ids of all rows first and rejects every copy.
  New actual: `T002, T008`, errors for lines 2 and 11 (`test_sample_file_reports_bad_rows`).

### Check 2: line numbers with a blank line

- **Input:** header, a valid row, a blank line, a line with spaces, then `T002,...,abc,EUR` on line 5.
- **Expected:** the invalid row is reported as row **5** (what an editor shows).
- **Actual (old code):** row **3**. A quoted line break gave the same kind of error (rows 2 and 3
  instead of 2 and 4).
- **Correction:** line numbers now come from `csv.reader.line_num` in `csv_rows.read_rows`, before
  pandas. New actual: 5, and 2 / 4 (`test_line_numbers_count_blank_lines`, `test_line_numbers_with_a_quoted_line_break`).

### Check 3: extra and missing fields in Release 1

- **Input:** `T002,2026-09-02,expense,food,5.00,EUR,extra` (7 fields).
- **Expected:** rejected as `extra fields (expected 6, got 7)`.
- **Actual (old code):** accepted silently (`csv.DictReader` puts the extra value under the key `None`).
  A row with 4 fields was reported as "amount is missing; currency is missing" instead of
  as a broken row.
- **Correction:** both releases use `csv_rows.shape_problem`. New actual: rejected with the
  expected reason (`test_malformed_rows_survive_a_save`, `test_row_with_missing_fields_is_reported_not_shifted`).

### Check 4: N/A for a currency with no expenses

- **Input:** `data/sample_valid.csv` filtered to `--month 2026-09` (no USD rows that month).
- **Expected:** the ranking has a USD row with `rank = N/A`, `share_pct = N/A`.
- **Actual (old code):** only EUR rows; USD disappeared from `category_ranking.csv`.
- **Correction:** `category_ranking` adds a `(no expenses)` row for every supported currency without
  expenses. New actual: `USD,N/A,(no expenses),0.0,0.0,N/A`.

### Check 5: a mistake in an AI-written test

- **Expected (written by the AI in the test):** line 6 of `data/sample_malformed.csv` reported as
  `missing fields (expected 6, got 5)`.
- **Actual:** `got 4`. We counted the fields by hand: `T204,2026-10-05,expense,leisure` has 4.
- **Correction:** the code was right and the test was wrong; we fixed the test. This is why we
  never accept an expected value without counting it ourselves.

**Final run:** `python -m pytest -v` -> 58 passed.

### Logic we can explain without the AI

- **Grouping:** `groupby(["currency", "month"])` with named aggregation; income and expenses are two
  derived columns, so one `groupby` sums both. EUR and USD are never added together.
- **Percentage:** `total_expenses / currency_total_expenses * 100`; the denominator is put on every row
  with `transform("sum")` inside the same currency. Example: 2400 / 3440 * 100 = 69.77.
- **Invalid rows:** one boolean mask per rule; `add_reason` appends the message with the wrong value;
  empty reason = valid. A wrong number of fields is checked first and stops the other rules.

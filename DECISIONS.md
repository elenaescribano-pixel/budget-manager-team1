# Decisions: group final version

Every open decision for the final version, with the choice, the alternatives we had inside the
team, and why. The evidence comes from running all six repositories (cloned 12 Dec 2026, each
passes its own tests) on the same file, `data/stress_test.csv` (24 rows).

Left to the team: who presents which part, and who submits on Blackboard.

## Evidence: the six versions on the same stress test

| Version | Own tests | Reasons per bad row | Shows the wrong value | Duplicates | What the stress test exposed |
|---|---|---|---|---|---|
| Elena | 26 | all | yes | keep first | Lost the valid second copy of T017, because its broken first copy "owned" the id |
| Alejandro | 24 | first only | yes | exclude all | Cosmetic: totals printed as `2000` next to `262.80` (Decimal formatting) |
| Mads | 34 | all | no | exclude all | Nothing wrong; but no `invalid_rows.csv` export and messages without the bad value |
| Lorena | 16 | first only | yes | keep first valid | Accepted the lowercase id `t018` |
| Felipe | 24 | first only | no | keep first | Rejected ` 2026-10-08 ` (spaces) and `eur` instead of trimming them; accepted `t018` |
| Juan Camilo | 25 | all | yes | keep first | `analyze` crashed with a TypeError when one currency had expenses and another had none |

Final version on the same file: 9 valid rows, 15 invalid, EUR expenses 262.80, the same totals
as Alejandro's exact `Decimal` version. This is now a test (`test_stress_test_file`).

---

## D1. Base version: Elena's

**Chosen:** Elena's repository, plus one idea each from Alejandro, Mads, Lorena and Juan Camilo.

**Alternatives:**
- *Felipe's or Juan Camilo's* (the first proposal: both vectorized and both use uv).
  Felipe's gives one reason per row without the wrong value, rejects harmless spaces, and does
  not export invalid rows. Juan Camilo's crashed in exactly the case the brief asks us to handle
  (a currency with no expenses must show N/A).
- *Mads's* (runner-up). Equally robust on the stress test, but its messages do not show the
  wrong value ("amount must be numeric" instead of "got '12,50'"), it does not export invalid
  rows, and it validates row by row.
- *Alejandro's* (best documentation and decision log, `Decimal`). First reason only, needs
  Python 3.14, and keeps more machinery (Decimal, menu) than the brief needs.
- *Lorena's.* First reason only, accepts lowercase ids, no invalid-rows export.

**Why:** Elena's was the only version that lists every reason for a bad row, shows the wrong
value, and safely trims spaces and capitals. It already exported `invalid_rows.csv`, showed the
percentage denominator as a column, and served Release 1 and 2 from one CLI. Its one real weak
spot (keep-first duplicates) was easy to fix.

## D2. Duplicate ids: exclude every copy

**Chosen:** if an id appears more than once, every row with that id is invalid
(`duplicated(keep=False)`), and the message lists all the rows: `duplicate id 'T102' (rows 3, 4; all copies excluded)`.

**Alternatives:** keep the first copy (Elena, Felipe, Juan Camilo, Lorena: four of six);
keep the first *valid* copy (Lorena's version in practice).

**Why:**
1. File order is not evidence of which copy is right. Keeping the first is a guess, and our
   rule is to guess nothing.
2. Nothing can be counted twice, and no copy silently wins.
3. The stress test showed the cost of keep-first: T017's first copy has a broken date, so the
   valid second copy was rejected as "the duplicate". The data that survived was decided by
   accident.
4. Nothing is lost: both rows appear in the report and in `invalid_rows.csv`, so the user
   fixes the source and reruns.

**Cost we accept:** until the user fixes the file, a real transaction is missing from the
totals. We prefer a visible gap to an invisible wrong number.

## D3. Cleaning: only what cannot change the meaning

**Chosen:** strip spaces at both ends of every cell; lower-case `kind` and `category`;
upper-case `currency`. Never change the case of the `id`, never guess a date or an amount.

**Alternatives:** fully strict, reject `" Food "` and `eur` (Felipe, Juan Camilo); normalise
more, e.g. upper-case ids (Lorena's version accepted `t018`).

**Why:** `" Food "` and `food` cannot mean different things, so rejecting them only creates
work for the user. A date like `05/09/2026` can mean 5 September or 9 May, and `12,50` can be
12.5 or 1250 in different locales, so those are reported. The id is a key: upper-casing `t018`
could silently turn it into a copy of an existing `T018`.

## D4. Validation technique: vectorized masks, every reason, the wrong value

**Chosen:** one boolean mask per rule over the whole column; `add_reason` appends the message
(with the wrong value) to the rows where the mask is True. A row is valid when its `reason` is
still empty.

**Alternatives:** row by row with `iterrows`, reusing the Release 1 `validate_*` functions
(Alejandro, Lorena, Mads); vectorized but stopping at the first reason (Felipe).

**Why:** it is the pandas way taught in Sessions 14 to 18 (masks, `isin`, `to_numeric` with
`errors="coerce"`), every row ends in exactly one table, and the user fixes all problems of a
row in one go. Row-by-row has one real advantage: one set of rule functions for both releases.
We keep the shared part (the allowed lists in `validation.py` and the column list in
`models.py`) and accept that the rules are written twice, once per release, with tests on both.

## D5. Closed lists: EUR and USD; seven categories

**Chosen:** currencies `EUR`, `USD`; categories `food, transport, housing, leisure, health, salary, other`.

**Alternatives:** any three letters (Juan Camilo, Lorena), adding COP (Alejandro) or GBP (Mads);
other category names (`entertainment`, `shopping` in Mads's version).

**Why:** an open pattern accepts `XYZ` or a typo like `EUE` as a new currency, which then
gets its own silent total. A closed list reports it. The two lists are in one place
(`validation.py`), so adding a currency is one line plus a test.

## D6. Money as float, rounded to 2 decimals in reports

**Chosen:** `float`, rounded with `.round(2)` in every report.

**Alternative:** `Decimal` (Alejandro).

**Why:** pandas stores `Decimal` values as slow Python objects (dtype `object`), not as numbers. The stress test includes `0.1` and `0.2` on purpose: our EUR total is 262.80,
the same as Alejandro's exact Decimal version. For a personal budget with 2-decimal output this
is enough. Amounts typed without decimals (`5`) are converted to float so every report shows
two decimals.

## D7. Totals per currency, denominator visible, N/A when it is zero

**Chosen:** `currency` is a group column in every summary. The ranking has a
`currency_total_expenses` column (the denominator) and a `(no expenses)` row with `share_pct`
N/A when a currency has income only. The CLI prints the formula under the table.

**Alternatives:** denominator only in the README (Felipe); N/A printed but not exported (Mads).

**Why:** there is no exchange rate in the data, so adding EUR and USD would be a guess. Showing
the denominator makes every percentage checkable by hand from the exported file.

## D8. Export safety: never overwrite the input file

**Chosen:** before writing, compare the resolved path of every report with the input file;
refuse if they match. Reports go to `results/` by default.

**Alternative:** also refuse to overwrite any existing report unless `--force` (Mads).

**Why:** the brief forbids overwriting the original file, and that is what we block. Reports
are derived data: they can always be rebuilt from the source, and overwriting them is what a
user expects when they rerun `export`. A `--force` flag would add friction without protecting
any data that cannot be regenerated.

## D9. Running it: `python cli.py`, uv or pip, Python 3.11+

**Chosen:** a root `cli.py` that adds `src` to the path (Mads), `pyproject.toml` for uv
(`uv sync`, `uv run`), `requirements.txt` for pip, and pytest configured with
`pythonpath = ["src"]`.

**Alternatives:** `PYTHONPATH=src python -m ...` (Elena, Felipe, Lorena); uv only with Python
3.14 (Alejandro, Juan Camilo).

**Why:** every teammate can run the demo commands the same way on macOS and Windows, with no
environment variable. Python 3.11 is the real minimum because pandas 3 requires it (the base
README said 3.10).

## D10. Tests: pytest, temporary folders, the stress test as a test

**Chosen:** 38 pytest tests. `main(argv)` lets tests call the real commands (Alejandro).
`tmp_path` for temporary files. One test runs `python cli.py` as a separate program (Mads).
`test_stress_test_file` and `test_no_row_disappears` lock in the evidence behind D1 to D3.

**Alternatives:** plain `assert` scripts run with `python tests/test_x.py` (Elena's original),
writing into `tests/tmp/`.

**Why:** pytest is what the course uses, `tmp_path` never leaves files in the project, and a
CLI test checks what the user really types.

## D11. One language in the code: English

**Chosen:** all comments translated to English; messages were already English.

**Why:** the team writes in four first languages, and the course is taught in English.

## Left out on purpose

| Idea | From | Why not now |
|---|---|---|
| `Decimal` money | Alejandro | See D6 |
| `--force` / refuse existing reports | Mads | See D8 |
| Interactive menu | Alejandro, Lorena | The brief makes it optional; subcommands are testable |
| `filter --export` | Alejandro | `export` already accepts `--month` and `--category` |
| Currency conversion | nobody | No exchange rates in the data |
| Choosing the duplicate rule with a flag | (idea for later) | One clear rule is easier to defend and test |

## Changes made after the team patch (12 Dec)

The two patches the team agreed (exclude-all duplicates, CLI tests, root `cli.py`, `validate`,
`rank`) are unchanged. On top of them:

1. Comments translated to English (D11). No logic changed by this.
2. Amounts always stored as float (`astype(float)`), so `5` prints as `5.00` (D6).
3. `pyproject.toml` for uv and pytest; `requirements.txt` now `pandas>=3.0`, Python 3.11+ (D9).
4. Tests moved to pytest style with `tmp_path`; new tests: stress test, no row disappears,
   0-byte file, whole-number amounts, missing-file message, `python cli.py` subprocess (D10).
   32 -> 38 tests.
5. `data/stress_test.csv` added to the repo and exported to `results/stress_test/`.
6. README, DESIGN.md and AI_DISCLOSURE.md rewritten for the group version.

# test_analysis.py: Release 2 tests (pandas).
# Every test has its expected result written by hand from the CSV files in data/.
# Run from the budget-manager folder:  python -m pytest -q

from pathlib import Path

import pandas as pd
import pytest

from budget_manager import analysis

PROJECT = Path(__file__).parent.parent
VALID_FILE = PROJECT / "data" / "sample_valid.csv"
INVALID_FILE = PROJECT / "data" / "sample_invalid.csv"
STRESS_FILE = PROJECT / "data" / "stress_test.csv"
MALFORMED_FILE = PROJECT / "data" / "sample_malformed.csv"
HEADER = "id,date,kind,category,amount,currency\n"


def load_valid(path):
    df = analysis.load_csv(path)
    analysis.check_columns(df)
    valid, invalid = analysis.split_valid_invalid(df)
    return valid, invalid


# --- 1. Normal summary ---
def test_overview_normal_summary():
    valid, invalid = load_valid(VALID_FILE)
    assert len(valid) == 22
    assert len(invalid) == 0
    result = analysis.overview(valid)
    eur = result[result["currency"] == "EUR"].iloc[0]
    usd = result[result["currency"] == "USD"].iloc[0]
    # EUR: income 3 x 2000 + 200 = 6200; expenses 1100 + 1140 + 1200 = 3440
    assert eur["transactions"] == 18
    assert eur["total_income"] == 6200.0
    assert eur["total_expenses"] == 3440.0
    assert eur["balance"] == 2760.0
    # USD stays separate: it is never added to EUR
    assert usd["total_income"] == 500.0
    assert usd["total_expenses"] == 300.0
    assert usd["balance"] == 200.0


def test_monthly_summary():
    valid, _ = load_valid(VALID_FILE)
    result = analysis.monthly_summary(valid)
    eur = result[result["currency"] == "EUR"]
    assert eur["month"].tolist() == ["2026-09", "2026-10", "2026-11"]
    assert eur["income"].tolist() == [2000.0, 2200.0, 2000.0]
    assert eur["expenses"].tolist() == [1100.0, 1140.0, 1200.0]
    assert eur["balance"].tolist() == [900.0, 1060.0, 800.0]


def test_category_ranking_and_percentages():
    valid, _ = load_valid(VALID_FILE)
    ranking = analysis.category_ranking(valid)
    eur = ranking[ranking["currency"] == "EUR"]
    assert eur["category"].tolist() == ["housing", "food", "leisure", "transport", "health"]
    assert eur["total_expenses"].tolist() == [2400.0, 480.0, 370.0, 140.0, 50.0]
    # Denominator = total EUR expenses (3440): 2400 / 3440 * 100 = 69.77
    assert eur["share_pct"].tolist() == [69.77, 13.95, 10.76, 4.07, 1.45]
    assert eur["rank"].tolist() == [1, 2, 3, 4, 5]
    usd = ranking[ranking["currency"] == "USD"]
    assert usd["currency_total_expenses"].tolist() == [300.0, 300.0, 300.0]
    assert usd["share_pct"].tolist() == [50.0, 33.33, 16.67]


# --- 2. Filter ---
def test_filter_month_and_category():
    valid, _ = load_valid(VALID_FILE)
    october_food = analysis.filter_transactions(valid, month="2026-10", category="food")
    assert october_food["id"].tolist() == ["T009"]
    assert october_food["amount"].sum() == 150.0
    all_food = analysis.filter_transactions(valid, category="Food")  # capital letter: accepted
    assert all_food["id"].tolist() == ["T003", "T006", "T009", "T016", "T021"]  # 4 EUR + 1 USD
    totals = analysis.overview(all_food)
    assert totals["total_expenses"].tolist() == [480.0, 50.0]  # EUR, USD


def test_filter_rejects_bad_month():
    valid, _ = load_valid(VALID_FILE)
    with pytest.raises(ValueError) as error:
        analysis.filter_transactions(valid, month="10-2026")
    assert str(error.value) == "month must be in format YYYY-MM, e.g. 2026-10 (got '10-2026')"


# --- 3. Boundary cases ---
def test_only_income_gives_na_percentage():
    valid, _ = load_valid(VALID_FILE)
    only_income = valid[valid["kind"] == "income"]
    ranking = analysis.category_ranking(only_income)
    assert ranking["category"].tolist() == ["(no expenses)", "(no expenses)"]
    assert ranking["currency_total_expenses"].tolist() == [0.0, 0.0]
    assert ranking["share_pct"].isna().all()  # printed and exported as "N/A"


def test_header_only_file_is_empty_dataset(tmp_path):
    path = tmp_path / "header_only.csv"
    path.write_text(HEADER, encoding="utf-8")
    df = analysis.load_csv(path)
    analysis.check_columns(df)
    with pytest.raises(ValueError) as error:
        analysis.check_not_empty(df)
    assert str(error.value) == "Dataset is empty: the file has a header but no transactions"


def test_completely_empty_file_is_reported(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError) as error:
        analysis.load_csv(path)
    assert str(error.value).startswith("File is empty (no header and no rows)")


def test_amount_without_decimals_is_still_money(tmp_path):
    # "5" is read as the float 5.0, so every report shows 2 decimals.
    path = tmp_path / "whole_numbers.csv"
    path.write_text(HEADER + "T001,2026-09-01,expense,food,5,EUR\n", encoding="utf-8")
    valid, _ = load_valid(path)
    assert valid["amount"].dtype == float
    assert valid["amount"].tolist() == [5.0]


# --- 4. Invalid data ---
def test_invalid_rows_and_reasons():
    valid, invalid = load_valid(INVALID_FILE)
    assert valid["id"].tolist() == ["T101", "T113"]
    assert invalid["row"].tolist() == [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
    reasons = dict(zip(invalid["row"], invalid["reason"]))
    assert reasons[5] == "date must be a real date in format YYYY-MM-DD (got '2026-13-45')"
    assert reasons[6] == "amount must be a number (got 'abc')"
    assert reasons[9] == "amount must be a finite number (got 'inf')"
    assert reasons[12] == "currency must be one of EUR, USD (got 'GBP')"
    assert reasons[14] == "date is missing"


def test_duplicate_id_excludes_all_copies():
    valid, invalid = load_valid(INVALID_FILE)
    assert "T102" not in valid["id"].tolist()    # no copy enters the analysis
    rejected = invalid[invalid["id"] == "T102"]
    assert rejected["row"].tolist() == [3, 4]    # both rows are listed as invalid
    assert set(rejected["reason"]) == {"duplicate id 'T102' (rows 3, 4; all copies excluded until resolved)"}


def test_no_row_disappears():
    # Every row of the file ends up in exactly one of the two tables.
    df = analysis.load_csv(STRESS_FILE)
    valid, invalid = analysis.split_valid_invalid(df)
    assert len(valid) + len(invalid) == len(df)
    assert set(valid["row"]).isdisjoint(set(invalid["row"]))


def test_stress_test_file():
    # The shared 24-row file that we ran on all six versions to choose the base.
    valid, invalid = load_valid(STRESS_FILE)
    assert valid["id"].tolist() == ["T001", "T002", "T003", "T004", "T005", "T006", "T019", "T020", "T021"]
    assert len(invalid) == 15
    reasons = dict(zip(invalid["row"], invalid["reason"]))
    # Harmless spaces and capitals are cleaned: T005 and T006 are valid.
    t005 = valid[valid["id"] == "T005"].iloc[0]
    assert (t005["date"], t005["category"]) == ("2026-10-08", "transport")
    assert valid[valid["id"] == "T006"].iloc[0]["currency"] == "EUR"
    # Anything that needs a guess is reported with the wrong value.
    assert reasons[10] == "amount must be a number (got '12,50')"
    assert reasons[21] == "id must be 'T' followed by 3 digits (got 't018')"
    # A row with four problems lists all four.
    assert reasons[16].count(";") == 3
    # T017: the first copy has a bad date, the second is fine. Both are excluded.
    assert reasons[19] == ("duplicate id 'T017' (rows 19, 20; all copies excluded until resolved); "
                           "date must be a real date in format YYYY-MM-DD (got 'bad-date')")
    assert reasons[20] == "duplicate id 'T017' (rows 19, 20; all copies excluded until resolved)"
    eur = analysis.overview(valid).iloc[0]
    assert (eur["currency"], eur["total_expenses"]) == ("EUR", 262.8)


def test_missing_columns_are_reported(tmp_path):
    path = tmp_path / "missing_columns.csv"
    path.write_text("id,fecha,amount\nT001,2026-09-01,10\n", encoding="utf-8")
    df = analysis.load_csv(path)
    with pytest.raises(ValueError) as error:
        analysis.check_columns(df)
    assert str(error.value).startswith("Missing columns: date, kind, category, currency.")


def test_missing_file_is_reported():
    with pytest.raises(FileNotFoundError) as error:
        analysis.load_csv(PROJECT / "data" / "does_not_exist.csv")
    assert "File not found" in str(error.value)


# --- 5. Export and read back ---
def test_export_and_read_back(tmp_path):
    original_bytes = VALID_FILE.read_bytes()
    valid, invalid = load_valid(VALID_FILE)
    out = tmp_path / "export"
    written = analysis.export_reports(valid, invalid, out, VALID_FILE)
    assert [p.name for p in written] == ["monthly_summary.csv", "category_ranking.csv", "invalid_rows.csv"]

    monthly = pd.read_csv(out / "monthly_summary.csv")
    assert monthly.columns.tolist() == ["currency", "month", "transactions", "income", "expenses", "balance"]
    assert monthly["balance"].tolist() == [900.0, 1060.0, 800.0, 350.0, -150.0]

    ranking = pd.read_csv(out / "category_ranking.csv")
    assert ranking.columns.tolist() == ["currency", "rank", "category", "total_expenses",
                                        "currency_total_expenses", "share_pct"]
    assert ranking["share_pct"].tolist() == analysis.category_ranking(valid)["share_pct"].tolist()

    assert VALID_FILE.read_bytes() == original_bytes  # the original file was not touched


def test_export_refuses_to_overwrite_input(tmp_path):
    input_file = tmp_path / "monthly_summary.csv"
    input_file.write_text(VALID_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    before = input_file.read_bytes()
    valid, invalid = load_valid(input_file)
    with pytest.raises(ValueError) as error:
        analysis.export_reports(valid, invalid, tmp_path, input_file)
    assert "Refusing to overwrite the input file" in str(error.value)
    assert input_file.read_bytes() == before


# --- 6. Rows with extra fields (professor feedback on Practice 2) ---
def test_row_with_one_extra_field_trailing_comma(tmp_path):
    # Before the fix, this row shifted the columns and crashed with TypeError.
    path = tmp_path / "one_extra_field.csv"
    path.write_text(HEADER
                    + "T001,2026-09-01,income,salary,2000.00,EUR\n"
                    + "T002,2026-09-03,expense,food,10.00,EUR,\n"      # trailing comma: 7 fields
                    + "T003,2026-09-04,expense,food,20.00,EUR\n", encoding="utf-8")
    valid, invalid = load_valid(path)
    assert invalid["row"].tolist() == [3]
    assert invalid["id"].tolist() == ["T002"]
    assert invalid["reason"].tolist() == ["extra fields (expected 6, got 7)"]
    # The other rows keep their real row numbers and are analysed correctly.
    assert list(zip(valid["row"], valid["id"])) == [(2, "T001"), (4, "T003")]
    eur = analysis.overview(valid).iloc[0]
    assert (eur["total_income"], eur["total_expenses"], eur["balance"]) == (2000.0, 20.0, 1980.0)


def test_row_with_two_extra_fields(tmp_path):
    # Before the fix, pandas stopped with ParserError: Expected 6 fields, saw 8.
    path = tmp_path / "two_extra_fields.csv"
    path.write_text(HEADER
                    + "T001,2026-09-01,income,salary,2000.00,EUR\n"
                    + "T002,2026-09-03,expense,food,10.00,EUR,,x\n"    # 8 fields
                    + "T003,2026-09-04,expense,food,20.00,EUR\n", encoding="utf-8")
    valid, invalid = load_valid(path)
    assert invalid["row"].tolist() == [3]
    assert invalid["reason"].tolist() == ["extra fields (expected 6, got 8)"]
    assert valid["id"].tolist() == ["T001", "T003"]
    eur = analysis.overview(valid).iloc[0]
    assert (eur["total_income"], eur["total_expenses"]) == (2000.0, 20.0)


def test_extra_field_rows_are_merged_in_file_order(tmp_path):
    # Extra-field rows and normal invalid rows appear together, sorted by row number,
    # and the rows after them keep their original row numbers.
    path = tmp_path / "mixed.csv"
    path.write_text(HEADER
                    + "T001,2026-09-01,income,salary,2000.00,EUR\n"
                    + "T002,2026-09-03,expense,food,abc,EUR\n"
                    + "T003,2026-09-04,expense,food,20.00,EUR,\n"
                    + "T004,2026-13-45,expense,food,20.00,EUR\n"
                    + "T005,2026-09-06,expense,food,5.00,EUR,x,y\n"
                    + "T006,2026-09-07,expense,food,7.00,EUR\n", encoding="utf-8")
    valid, invalid = load_valid(path)
    assert invalid["row"].tolist() == [3, 4, 5, 6]
    assert invalid["reason"].tolist() == [
        "amount must be a number (got 'abc')",
        "extra fields (expected 6, got 7)",
        "date must be a real date in format YYYY-MM-DD (got '2026-13-45')",
        "extra fields (expected 6, got 8)",
    ]
    assert list(zip(valid["row"], valid["id"])) == [(2, "T001"), (7, "T006")]
    out = tmp_path / "out"
    analysis.export_reports(valid, invalid, out, path)
    exported = pd.read_csv(out / "invalid_rows.csv")
    assert exported["row"].tolist() == [3, 4, 5, 6]


def test_file_with_only_extra_field_rows_is_not_an_empty_dataset(tmp_path):
    # Before the fix, a file whose only row had one extra field crashed with TypeError.
    path = tmp_path / "only_extra.csv"
    path.write_text(HEADER + "T002,2026-09-03,expense,food,10.00,EUR,\n", encoding="utf-8")
    df = analysis.load_csv(path)
    analysis.check_columns(df)
    analysis.check_not_empty(df)  # there is a transaction, even if it is invalid
    valid, invalid = analysis.split_valid_invalid(df)
    assert len(valid) == 0
    assert invalid["row"].tolist() == [2]
    assert invalid["row"].dtype == int
    assert invalid["reason"].tolist() == ["extra fields (expected 6, got 7)"]


# --- 7. Professor feedback round (Felipe, Alejo, Lorena, Juan) ---
# 7a. Exported ranking: every currency appears; no expenses -> rank N/A, share_pct N/A.
def test_ranking_lists_currency_with_no_rows_as_na():
    valid, _ = load_valid(VALID_FILE)
    september = analysis.filter_transactions(valid, month="2026-09")  # no USD rows at all
    ranking = analysis.category_ranking(september)
    usd = ranking[ranking["currency"] == "USD"]
    assert usd["category"].tolist() == ["(no expenses)"]
    assert usd["rank"].tolist() == ["N/A"]
    assert usd["total_expenses"].tolist() == [0.0]
    assert usd["share_pct"].isna().all()
    eur = ranking[ranking["currency"] == "EUR"]
    assert eur["rank"].tolist() == [1, 2, 3, 4]  # EUR keeps its normal ranking


def test_ranking_with_no_valid_rows_shows_every_currency_as_na():
    valid, _ = load_valid(VALID_FILE)
    nothing = valid[valid["id"] == "none"]
    ranking = analysis.category_ranking(nothing)
    assert ranking["currency"].tolist() == ["EUR", "USD"]
    assert ranking["rank"].tolist() == ["N/A", "N/A"]
    assert ranking["share_pct"].isna().all()


def test_exported_ranking_writes_na_text(tmp_path):
    valid, invalid = load_valid(INVALID_FILE)  # EUR has only income
    analysis.export_reports(valid, invalid, tmp_path, INVALID_FILE)
    lines = (tmp_path / "category_ranking.csv").read_text(encoding="utf-8").splitlines()
    assert lines[1] == "EUR,N/A,(no expenses),0.0,0.0,N/A"
    assert lines[2] == "USD,1,health,25.0,25.0,100.0"


# 7b. Duplicate ids: ALL copies excluded and flagged, also malformed copies.
def test_three_copies_are_all_flagged_and_excluded(tmp_path):
    path = tmp_path / "three_copies.csv"
    path.write_text(HEADER
                    + "T001,2026-09-01,income,salary,100.00,EUR\n"
                    + "T002,2026-09-02,expense,food,10.00,EUR\n"
                    + "T002,2026-09-03,expense,food,20.00,EUR\n"
                    + "T002,2026-09-04,expense,food,30.00,EUR\n", encoding="utf-8")
    valid, invalid = load_valid(path)
    assert valid["id"].tolist() == ["T001"]
    assert invalid["row"].tolist() == [3, 4, 5]
    assert set(invalid["reason"]) == {"duplicate id 'T002' (rows 3, 4, 5; all copies excluded until resolved)"}
    eur = analysis.overview(valid).iloc[0]
    assert eur["total_expenses"] == 0.0  # no copy is counted, not even the first


def test_duplicate_with_a_malformed_copy_flags_both(tmp_path):
    # The first copy has an extra field, the second looks fine. Keeping the "fine" one
    # would still be a guess: both are excluded and both reasons are listed.
    path = tmp_path / "dup_malformed.csv"
    path.write_text(HEADER
                    + "T001,2026-09-01,expense,food,10.00,EUR,x\n"
                    + "T001,2026-09-01,expense,food,10.00,EUR\n", encoding="utf-8")
    valid, invalid = load_valid(path)
    assert len(valid) == 0
    assert invalid["reason"].tolist() == [
        "extra fields (expected 6, got 7); duplicate id 'T001' (rows 2, 3; all copies excluded until resolved)",
        "duplicate id 'T001' (rows 2, 3; all copies excluded until resolved)",
    ]


# 7c. Rows with extra / missing fields are found BEFORE line numbers are derived,
#     and every reported row number is the real line in the file.
def test_line_numbers_count_blank_lines(tmp_path):
    path = tmp_path / "blank_lines.csv"
    path.write_text(HEADER
                    + "T001,2026-09-01,income,salary,100.00,EUR\n"
                    + "\n"
                    + "   \n"
                    + "T002,2026-09-02,expense,food,abc,EUR\n", encoding="utf-8")
    valid, invalid = load_valid(path)
    assert valid["row"].tolist() == [2]
    assert invalid["row"].tolist() == [5]  # line 5 in an editor (two blank lines before it)


def test_line_numbers_with_a_quoted_line_break(tmp_path):
    # One row that takes two lines (a line break inside quotes) must not shift the rows after it.
    path = tmp_path / "multiline.csv"
    path.write_text(HEADER
                    + 'T001,2026-09-01,expense,"fo\nod",10.00,EUR\n'
                    + "T002,2026-09-02,expense,food,-1,EUR\n", encoding="utf-8")
    _, invalid = load_valid(path)
    assert invalid["row"].tolist() == [2, 4]


def test_row_with_missing_fields_is_reported_not_shifted(tmp_path):
    path = tmp_path / "missing_fields.csv"
    path.write_text(HEADER
                    + "T001,2026-09-01,expense,food\n"
                    + "T002,2026-09-02,expense,food,5.00,EUR\n", encoding="utf-8")
    valid, invalid = load_valid(path)
    assert invalid["row"].tolist() == [2]
    assert invalid["reason"].tolist() == ["missing fields (expected 6, got 4)"]
    assert list(zip(valid["row"], valid["id"])) == [(3, "T002")]


def test_malformed_sample_matches_the_file_lines():
    # Every row number in the report points at the line of the file that has that id.
    valid, invalid = load_valid(MALFORMED_FILE)
    lines = MALFORMED_FILE.read_text(encoding="utf-8").splitlines()
    for row, id_ in zip(invalid["row"], invalid["id"]):
        assert lines[row - 1].startswith(id_ + ",")
    assert valid["id"].tolist() == ["T201", "T203", "T207"]
    assert invalid["row"].tolist() == [3, 6, 7, 8, 9, 10, 11]
    reasons = dict(zip(invalid["row"], invalid["reason"]))
    assert reasons[3] == "extra fields (expected 6, got 7)"
    assert reasons[6] == "missing fields (expected 6, got 4)"
    assert reasons[9] == "duplicate id 'T205' (rows 7, 8, 9; all copies excluded until resolved)"
    assert reasons[10] == ("extra fields (expected 6, got 8); "
                           "duplicate id 'T206' (rows 10, 11; all copies excluded until resolved)")
    ranking = analysis.category_ranking(valid)
    assert ranking["rank"].tolist() == [1, "N/A"]  # EUR transport; USD only income


def test_non_utf8_file_is_one_clear_error(tmp_path):
    path = tmp_path / "latin1.csv"
    path.write_bytes((HEADER + "T001,2026-09-01,expense,caf\xe9,1,EUR\n").encode("latin-1"))
    with pytest.raises(ValueError) as error:
        analysis.load_csv(path)
    assert "could not be read as a UTF-8 CSV file" in str(error.value)


# test_budget.py: Release 1 tests (plain Python). One normal case + boundary cases,
# each with its expected result written by hand.
# Run from the budget-manager folder:  python -m pytest -q

from pathlib import Path

import pytest

from budget_manager import services, storage
from budget_manager.models import Transaction

PROJECT = Path(__file__).parent.parent
SAMPLE = PROJECT / "data" / "sample_transactions.csv"


# --- Normal case ---
def test_balance_income_minus_expenses():
    transactions = []
    services.add_transaction(transactions, "2026-09-01", "income", "salary", "1200")
    services.add_transaction(transactions, "2026-09-02", "expense", "food", "18.50")
    assert services.total_income(transactions) == 1200.0
    assert services.total_expenses(transactions) == 18.5
    assert services.balance(transactions) == 1181.5
    assert transactions[1].id == "T002"


# --- Boundary cases ---
def test_negative_amount_is_rejected():
    with pytest.raises(ValueError) as error:
        services.add_transaction([], "2026-09-01", "expense", "food", "-5")
    assert str(error.value) == "amount must be > 0 (got -5.0)"


def test_zero_amount_is_rejected():
    with pytest.raises(ValueError) as error:
        services.add_transaction([], "2026-09-01", "expense", "food", "0")
    assert str(error.value) == "amount must be > 0 (got 0.0)"


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError) as error:
        services.add_transaction([], "2026-09-01", "gift", "food", "10")
    assert "kind must be one of" in str(error.value)


def test_unknown_category_is_rejected():
    with pytest.raises(ValueError) as error:
        services.add_transaction([], "2026-09-01", "expense", "unicorns", "3")
    assert "category must be one of" in str(error.value)


def test_infinite_amount_is_rejected():
    with pytest.raises(ValueError) as error:
        services.add_transaction([], "2026-09-01", "expense", "food", "inf")
    assert str(error.value) == "amount must be a finite number (got 'inf')"


def test_nan_amount_is_rejected():
    with pytest.raises(ValueError) as error:
        services.add_transaction([], "2026-09-01", "expense", "food", "nan")
    assert str(error.value) == "amount must be a finite number (got 'nan')"


def test_bad_id_format_is_rejected():
    with pytest.raises(ValueError) as error:
        Transaction("abc", "2026-09-01", "expense", "food", "10", "EUR")
    assert str(error.value) == "id must be 'T' followed by 3 digits, e.g. T001 (got 'abc')"


def test_usd_is_accepted_and_kept_separate():
    transactions = []
    services.add_transaction(transactions, "2026-09-01", "income", "salary", "1000", "EUR")
    services.add_transaction(transactions, "2026-09-02", "income", "salary", "500", "USD")
    eur = [t for t in transactions if t.currency == "EUR"]
    usd = [t for t in transactions if t.currency == "USD"]
    assert services.total_income(eur) == 1000.0
    assert services.total_income(usd) == 500.0


def test_failed_add_does_not_change_the_list():
    transactions = []
    with pytest.raises(ValueError):
        services.add_transaction(transactions, "2026-09-01", "expense", "food", "-5")
    assert transactions == []


# --- Files ---
def test_save_and_load_round_trip(tmp_path):
    # tmp_path: a fresh temporary folder from pytest, deleted automatically.
    path = tmp_path / "roundtrip.csv"
    transactions = []
    services.add_transaction(transactions, "2026-09-01", "income", "salary", "1200")
    services.add_transaction(transactions, "2026-09-02", "expense", "food", "18.50")
    storage.save_transactions(path, transactions)
    loaded, errors = storage.load_transactions(path)
    assert errors == []
    assert [t.to_dict() for t in loaded] == [t.to_dict() for t in transactions]


def test_missing_file_gives_empty_list(tmp_path):
    loaded, errors = storage.load_transactions(tmp_path / "this_file_does_not_exist.csv")
    assert loaded == []
    assert errors == []


def test_sample_file_reports_bad_rows():
    loaded, errors = storage.load_transactions(SAMPLE)
    assert [t.id for t in loaded] == ["T001", "T002", "T008"]
    assert len(errors) == 7
    assert errors[0] == "Row 4: amount must be > 0 (got -5.0)"

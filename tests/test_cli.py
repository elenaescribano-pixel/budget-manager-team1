# test_cli.py: tests the real commands by calling main(argv) with a list.
# (Alejandro's idea: main accepts argv, so tests do not need to type in a terminal.)
# capsys is a pytest fixture that captures what the program prints.
import subprocess
import sys
from pathlib import Path

import pytest

from budget_manager.cli import main

ROOT = Path(__file__).resolve().parent.parent
VALID_FILE = ROOT / "data" / "sample_valid.csv"
INVALID_FILE = ROOT / "data" / "sample_invalid.csv"


def test_analyse_command_prints_per_currency_reports(capsys):
    main(["--file", str(VALID_FILE), "analyse"])
    out = capsys.readouterr().out
    assert "Overview (per currency)" in out
    assert "EUR" in out and "USD" in out
    assert "share_pct" in out


def test_analyse_reports_invalid_rows(capsys):
    main(["--file", str(INVALID_FILE), "analyse"])
    out = capsys.readouterr().out
    assert "Data quality: 2 valid rows, 13 invalid rows" in out
    assert "all copies excluded" in out


def test_bad_month_exits_with_code_1(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--file", str(VALID_FILE), "analyse", "--month", "2026-13"])
    assert stop.value.code == 1
    assert "month must be in format YYYY-MM" in capsys.readouterr().err


def test_missing_file_is_one_clear_line(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--file", "nope.csv", "analyse"])
    assert stop.value.code == 1
    err = capsys.readouterr().err
    assert err == "Error: File not found: nope.csv\n"   # one line, no traceback


def test_export_writes_three_csv_files(tmp_path, capsys):
    main(["--file", str(VALID_FILE), "export", "--out-dir", str(tmp_path)])
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["category_ranking.csv", "invalid_rows.csv", "monthly_summary.csv"]


def test_validate_exits_1_when_rows_are_invalid(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--file", str(INVALID_FILE), "validate"])
    assert stop.value.code == 1
    assert "13 invalid rows" in capsys.readouterr().out


def test_validate_clean_file(capsys):
    main(["--file", str(VALID_FILE), "validate"])
    assert "All rows are valid." in capsys.readouterr().out


def test_root_shortcut_runs_like_a_user(tmp_path):
    # Mads's idea: run "python cli.py ..." as a real separate program, exactly like in the demo.
    result = subprocess.run(
        [sys.executable, str(ROOT / "cli.py"), "--file", str(VALID_FILE), "analyse"],
        capture_output=True, text=True, cwd=tmp_path,
    )
    assert result.returncode == 0
    assert "Data quality: 22 valid rows, 0 invalid rows" in result.stdout



def test_add_keeps_invalid_rows_and_warns(tmp_path, capsys):
    # Professor feedback (Alejo): the Practice 1 commands must not drop invalid rows on save.
    path = tmp_path / "with_bad_rows.csv"
    original = (ROOT / "data" / "sample_transactions.csv").read_text(encoding="utf-8")
    path.write_text(original, encoding="utf-8")
    main(["--file", str(path), "add", "expense", "food", "12", "--date", "2026-09-30"])
    captured = capsys.readouterr()
    assert "Added T010" in captured.out
    assert "Kept 8 invalid row(s) unchanged" in captured.err
    saved = path.read_text(encoding="utf-8").splitlines()
    for bad in ["T003,2026-09-06,expense,transport,-5.00,EUR", "T007,2026-09-10,expense,leisure,abc,EUR",
                "T001,2026-09-04,expense,food,18.50,EUR", "T001,2026-09-13,expense,food,5.00,EUR"]:
        assert bad in saved


def test_add_is_blocked_when_header_is_wrong(tmp_path, capsys):
    path = tmp_path / "bad_header.csv"
    path.write_text("id,fecha,amount\nT001,2026-09-01,10\n", encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(SystemExit) as stop:
        main(["--file", str(path), "add", "expense", "food", "12"])
    assert stop.value.code == 1
    assert "Cannot add" in capsys.readouterr().err
    assert path.read_bytes() == before  # file untouched


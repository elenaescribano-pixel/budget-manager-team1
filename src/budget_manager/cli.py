# cli.py: TALKS to the user. argparse reads the commands, print shows the results.
# No calculations here: it calls services.py and storage.py (Release 1)
# and analysis.py (Release 2, pandas).
#
# Examples (from the budget-manager folder, with the virtual environment active):
#   Release 1:
#     python cli.py add expense food 18.50
#     python cli.py list
#     python cli.py report
#   Release 2:
#     python cli.py --file data/sample_valid.csv analyse
#     python cli.py --file data/sample_valid.csv analyse --month 2026-10 --category food
#     python cli.py --file data/sample_invalid.csv validate
#     python cli.py --file data/sample_valid.csv export --out-dir results
#   (python cli.py is the root shortcut, Mads's idea. The long form also works:
#    PYTHONPATH=src python -m budget_manager.cli ...)
#
# Exit codes: 0 = all good, 1 = error (invalid data, a problem with the file...).

import argparse
import sys
from datetime import date

from budget_manager import analysis, services, storage

# Command names as constants, so they are never spelled differently in two places.
COMMAND_ADD = "add"
COMMAND_LIST = "list"
COMMAND_REPORT = "report"
COMMAND_ANALYSE = "analyse"
COMMAND_EXPORT = "export"
COMMAND_VALIDATE = "validate"
DEFAULT_FILE = "data/transactions.csv"
DEFAULT_OUT_DIR = "results"


def build_parser():
    parser = argparse.ArgumentParser(description="Personal budget manager")
    parser.add_argument("--file", default=DEFAULT_FILE, help="CSV file to use")
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser(COMMAND_ADD, help="add a transaction")
    add.add_argument("kind", help="expense or income")
    add.add_argument("category", help="food, transport, housing, leisure, health, salary, other")
    add.add_argument("amount", help="positive number, e.g. 18.50")
    add.add_argument("--date", default=date.today().isoformat(), help="YYYY-MM-DD (default: today)")
    add.add_argument("--currency", default="EUR", help="EUR or USD")

    commands.add_parser(COMMAND_LIST, help="show all transactions")
    commands.add_parser(COMMAND_REPORT, help="show totals and balance")

    analyse = commands.add_parser(COMMAND_ANALYSE, help="data quality check and pandas summaries")
    analyse.add_argument("--month", help="only this year-month, e.g. 2026-10")
    analyse.add_argument("--category", help="only this category, e.g. food")

    # validate: only the data-quality report (Lorena's and Juan Camilo's idea). Exit code 1 if any row is invalid.
    commands.add_parser(COMMAND_VALIDATE, help="only check data quality (exit code 1 if any row is invalid)")

    export = commands.add_parser(COMMAND_EXPORT, help="export monthly summary and category ranking as CSV")
    export.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help="folder for the CSV files (default: results)")
    export.add_argument("--month", help="only this year-month, e.g. 2026-10")
    export.add_argument("--category", help="only this category, e.g. food")
    return parser


# ---------- Release 1: plain Python ----------

def show_list(transactions):
    if not transactions:
        print("No transactions yet.")
    for t in transactions:
        print(t)  # uses Transaction.__str__


def show_report(transactions):
    if not transactions:
        print("No transactions yet.")
    # One block per currency: EUR and USD are never added together.
    # {...} is a set: each currency appears only once; sorted puts them in order.
    for currency in sorted({t.currency for t in transactions}):
        same_currency = [t for t in transactions if t.currency == currency]
        print(f"== {currency} ==")
        print(f"Income:   {services.total_income(same_currency):>9.2f} {currency}")
        print(f"Expenses: {services.total_expenses(same_currency):>9.2f} {currency}")
        print(f"Balance:  {services.balance(same_currency):>9.2f} {currency}")
        by_category = services.expenses_by_category(same_currency)
        if by_category:
            print("Expenses by category:")
            for category, amount in by_category.items():
                print(f"  {category:<10} {amount:>9.2f}")


def run_release_1(args):
    loaded = storage.read_file(args.file)
    transactions = loaded.transactions

    # Warn about the rows that could not be loaded (on the error channel, stderr).
    for error in loaded.errors:
        print(f"Skipped {error}", file=sys.stderr)

    if args.command == COMMAND_ADD:
        if loaded.file_error:
            # The header or the encoding is wrong: no row could be read, so saving now
            # would replace the whole file. Refuse and leave the file untouched.
            print("Cannot add: fix the file problem above first (the file was not changed).",
                  file=sys.stderr)
            sys.exit(1)
        try:
            new = services.add_transaction(transactions, args.date, args.kind,
                                           args.category, args.amount, args.currency,
                                           reserved_ids=loaded.used_ids())
        except ValueError as error:
            print(f"Error: {error}", file=sys.stderr)
            sys.exit(1)
        # Invalid rows are written back unchanged (professor feedback): saving never deletes them.
        storage.save_transactions(args.file, transactions, keep_rows=loaded.rejected)
        print(f"Added {new}")
        if loaded.rejected:
            print(f"Kept {len(loaded.rejected)} invalid row(s) unchanged at the end of "
                  f"{args.file}; they are not counted until you fix them.", file=sys.stderr)

    elif args.command == COMMAND_LIST:
        show_list(transactions)

    elif args.command == COMMAND_REPORT:
        show_report(transactions)


# ---------- Release 2: pandas ----------

def show_table(title, table):
    print(f"\n== {title} ==")
    if len(table) == 0:
        print("(no rows)")
    else:
        # na_rep="N/A": a % that cannot be calculated is shown as N/A.
        print(table.to_string(index=False, na_rep="N/A", float_format="{:.2f}".format))


def describe_filter(args):
    parts = []
    if args.month:
        parts.append(f"month={args.month}")
    if args.category:
        parts.append(f"category={args.category}")
    return ", ".join(parts)


def show_quality(args, valid, invalid):
    print(f"File: {args.file}")
    print(f"Data quality: {len(valid)} valid rows, {len(invalid)} invalid rows")
    for _, row in invalid.iterrows():
        print(f"  Row {row['row']} (id '{row['id']}'): {row['reason']}")


def run_validate(args, valid, invalid):
    show_quality(args, valid, invalid)
    if len(invalid) > 0:
        print("Fix these rows in the source file; the analysis ignores them.", file=sys.stderr)
        sys.exit(1)
    print("All rows are valid.")


def run_analyse(args, valid, invalid):
    # Filter first: if --month or --category is wrong, the error comes before anything else.
    selected = analysis.filter_transactions(valid, args.month, args.category)

    show_quality(args, valid, invalid)
    if len(valid) == 0:
        print("No valid transactions to analyse.", file=sys.stderr)
        sys.exit(1)

    if args.month or args.category:
        show_table(f"Filtered transactions ({describe_filter(args)})",
                   selected.drop(columns=["row", "month"]))
        if len(selected) == 0:
            print("No transactions match this filter.")
            return

    show_table("Overview (per currency)", analysis.overview(selected))
    show_table("Monthly summary (per currency)", analysis.monthly_summary(selected))
    show_table("Expense ranking by category (per currency)", analysis.category_ranking(selected))
    print("share_pct = total_expenses / currency_total_expenses * 100 "
          "(denominator: total expenses of the same currency; N/A when it is 0)")


def run_export(args, valid, invalid):
    selected = analysis.filter_transactions(valid, args.month, args.category)
    written = analysis.export_reports(selected, invalid, args.out_dir, args.file)
    if args.month or args.category:
        print(f"Filter: {describe_filter(args)} ({len(selected)} transactions)")
    for path in written:
        print(f"Exported {path}")


def run_release_2(args):
    # Every expected problem (missing file, missing column, bad filter...) is raised as
    # FileNotFoundError or ValueError, and becomes ONE clear line + exit code 1. No traceback.
    try:
        df = analysis.load_csv(args.file)
        analysis.check_columns(df)
        analysis.check_not_empty(df)
        valid, invalid = analysis.split_valid_invalid(df)
        if args.command == COMMAND_ANALYSE:
            run_analyse(args, valid, invalid)
        elif args.command == COMMAND_VALIDATE:
            run_validate(args, valid, invalid)
        else:
            run_export(args, valid, invalid)
    except (FileNotFoundError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)


def main(argv=None):
    # argv=None -> argparse reads the terminal; tests pass a list instead (Alejandro's idea).
    args = build_parser().parse_args(argv)
    if args.command in (COMMAND_ANALYSE, COMMAND_EXPORT, COMMAND_VALIDATE):
        run_release_2(args)
    else:
        run_release_1(args)


if __name__ == "__main__":
    main()

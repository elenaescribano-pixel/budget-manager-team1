# models.py: WHAT a transaction is, as a class (Release 1).
#
# Every transaction ALWAYS has these 6 attributes:
#   id        -> unique text, e.g. "T001"
#   date      -> ISO date, e.g. "2026-09-04"
#   kind      -> "expense" or "income"
#   category  -> from a fixed list (see validation.ALLOWED_CATEGORIES)
#   amount    -> decimal number greater than 0, e.g. 18.50
#   currency  -> ISO code, e.g. "EUR"

from budget_manager import validation

# Order of the columns in the CSV file. Release 2 (analysis.py) uses the same list.
FIELDS = ["id", "date", "kind", "category", "amount", "currency"]


class Transaction:
    def __init__(self, transaction_id, date, kind, category, amount, currency, existing_ids=()):
        # Validation happens WHEN THE OBJECT IS CREATED: if any value is wrong,
        # ValueError is raised and the object never exists.
        # existing_ids = ids already in use (none by default).
        self.id = validation.validate_id(transaction_id, existing_ids)
        self.date = validation.validate_date(date)
        self.kind = validation.validate_kind(kind)
        self.category = validation.validate_category(category)
        self.amount = validation.validate_amount(amount)
        self.currency = validation.validate_currency(currency)

    def to_dict(self):
        # Dictionary with the same keys as the CSV columns.
        return {
            "id": self.id,
            "date": self.date,
            "kind": self.kind,
            "category": self.category,
            "amount": self.amount,
            "currency": self.currency,
        }

    def __str__(self):
        # Text shown by print(transaction).
        return f"{self.id}  {self.date}  {self.kind:<8} {self.category:<10} {self.amount:>9.2f} {self.currency}"

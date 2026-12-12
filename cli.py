"""Shortcut entry point: `python cli.py --help` works without setting PYTHONPATH."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from budget_manager.cli import main  # noqa: E402

if __name__ == "__main__":
    main()

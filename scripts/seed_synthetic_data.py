"""Seed clearly labeled synthetic financial data for local testing and demos."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.config import get_settings  # noqa: E402
from backend.db.session import SessionLocal, init_db  # noqa: E402
from backend.schemas.financial import FinancialStatementInput  # noqa: E402
from backend.services.financial_service import save_financial_analysis  # noqa: E402


def main() -> None:
    """Load synthetic companies into the local SQLite database for testing."""
    settings = get_settings()
    settings.ensure_directories()
    init_db()

    dataset_path = ROOT_DIR / "data" / "sample_synthetic" / "synthetic_financials.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    with SessionLocal() as db:
        for item in dataset["companies"]:
            payload = FinancialStatementInput(**item)
            result = save_financial_analysis(db, payload)
            print(f"Seeded synthetic financials: {result.company_name} ({result.period_label})")


if __name__ == "__main__":
    main()

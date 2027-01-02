from __future__ import annotations

import sqlite3
from pathlib import Path

import httpx
import pytest

DB = Path(__file__).resolve().parents[1] / "data" / "app.db"

# As in seeds/seed.sql.
AMOUNTS = {"p-1": 4200, "p-2": 18500, "p-3": 9990, "p-4": 26000, "p-5": 1350, "p-6": 41000}


@pytest.fixture(scope="session", autouse=True)
def running_app():
    from browser import APP   # not at the top: see pages.Provider

    try:
        problem = None if httpx.get(f"{APP}/v1/ready", timeout=2).is_success else "it isn't ready"
    except httpx.HTTPError as error:
        problem = error
    if problem:
        pytest.fail(f"nothing at {APP}, start it with ./start.sh: {problem}", pytrace=False)


@pytest.fixture(autouse=True)
def waiting_payouts():
    """Every payout waiting, at its seeded amount, before each test."""
    with sqlite3.connect(DB) as db:
        for payout, amount in AMOUNTS.items():
            db.execute("UPDATE payout SET amount = ?, approved_by = NULL, approved_at = NULL, "
                       "approved_acr = NULL WHERE id = ?", (amount, payout))


@pytest.fixture
def change_amount():
    """change_amount(payout, euros): someone edits the payout behind finance's back."""
    def change(payout: str, amount: int) -> None:
        with sqlite3.connect(DB) as db:
            db.execute("UPDATE payout SET amount = ? WHERE id = ?", (amount, payout))
    return change

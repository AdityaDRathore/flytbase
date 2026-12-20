from pathlib import Path

import pytest

from daybook.pipeline import DaybookEngine
from daybook.scenario import day_ticks


@pytest.fixture(autouse=True)
def isolate_live_model(monkeypatch: pytest.MonkeyPatch) -> None:
    # Local .env may contain a real key. Tests stay offline unless a case sets one.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


@pytest.fixture()
def engine(tmp_path: Path) -> DaybookEngine:
    eng = DaybookEngine(tmp_path / "test.db")
    eng.run_day(day_ticks())
    return eng

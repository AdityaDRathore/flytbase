from pathlib import Path

import pytest

from daybook.pipeline import DaybookEngine
from daybook.scenario import day_ticks


@pytest.fixture()
def engine(tmp_path: Path) -> DaybookEngine:
    eng = DaybookEngine(tmp_path / "test.db")
    eng.run_day(day_ticks())
    return eng

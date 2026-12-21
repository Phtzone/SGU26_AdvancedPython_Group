from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.exporters import CSVExporter, ExcelExporter
from src.models import SAMPLE, Analysis
from src.repositories import SQLiteAnalysisRepository
from src.services import AnalysisService
from src.services.behavior import BehaviorMetrics
from src.services.repurchase import screen
from src.validators import DataValidator


@pytest.fixture(scope="module")
def original() -> Analysis:
    return AnalysisService().analyze("Gốc", "2026-01", *DataValidator().read(SAMPLE.read_bytes()))


def test_original_exports(original: Analysis) -> None:
    result = screen(BehaviorMetrics.compute(original.rows))
    assert result.funnel["Còn lại"].tolist() == [665, 663, 602, 408, 368, 367, 318]
    assert result.candidates.Cluster.value_counts().to_dict() == {1: 251, 2: 66, 0: 1}
    assert "C15508" not in result.candidates.index
    tables = result.tables()
    for exporter, reader in [(CSVExporter(), pd.read_csv), (ExcelExporter(), pd.read_excel)]:
        exported = reader(BytesIO(exporter.export(tables)))
        assert exported.CUST_ID.tolist() == result.candidates.index.tolist()


def test_boundaries_and_priority(original: Analysis) -> None:
    rows = original.rows.iloc[:8].copy()
    rows = rows.assign(
        PURCHASES_TRX=1,
        PURCHASES=10.01,
        ONEOFF_PURCHASES=0.0,
        INSTALLMENTS_PURCHASES=10.0,
        PURCHASES_FREQUENCY=0.1,
        PAYMENTS=10.0,
        MINIMUM_PAYMENTS=10.0,
        BALANCE=80.0,
        CREDIT_LIMIT=100.0,
        Cluster=1,
    )
    for idx, (name, value) in zip(
        rows.index[1:],
        [
            ("PURCHASES_FREQUENCY", 0.2),
            ("PURCHASES_FREQUENCY", 0),
            ("CREDIT_LIMIT", 0),
            ("MINIMUM_PAYMENTS", None),
            ("BALANCE", 81),
            ("PURCHASES", 10.02),
            ("Cluster", 2),
        ],
        strict=True,
    ):
        rows.loc[idx, name] = value
    data = BehaviorMetrics.compute(rows)
    result = screen(data)
    assert result.priority.iloc[[0, -1]].tolist() == ["R02", "R05"]
    assert result.candidates.index.tolist() == [rows.CUST_ID.iloc[0]]
    assert screen(data.iloc[1:]).tables()["Mua lại"].empty
    with pytest.raises(ValueError):
        screen(pd.concat([data, data]))


def test_source_switch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    original: Analysis,
) -> None:
    path = tmp_path / "study.db"
    monkeypatch.setenv("CREDITSEG_DB", str(path))
    db = SQLiteAnalysisRepository(path)
    sample = original.rows.loc[original.rows.PURCHASES_TRX.ne(1)].head(10)
    run_id = db.save(replace(original, rows=sample, name="Mô phỏng"))
    app = AppTest.from_file("views/repurchase.py", default_timeout=40).run()
    assert not app.exception
    assert len(app.session_state["study"].candidates) == 318
    app.selectbox[0].select(run_id).run()
    assert not app.exception
    assert app.session_state["study"].candidates.empty
    assert any("Chỉ dùng minh họa" in s for s in app.caption.values)
    assert len(db.list_runs()) == 1

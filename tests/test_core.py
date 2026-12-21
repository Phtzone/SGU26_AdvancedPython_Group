import hashlib
import sqlite3
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from generate_demo import simulate
from src.application import CreditSegApplication
from src.exporters import CSVExporter, ExcelExporter, ExporterFactory
from src.models import (
    METRICS,
    SAMPLE,
    Analysis,
    ComparisonError,
    CreditSegError,
    CustomerStatus,
    ExportFormat,
    Quality,
    RepositoryError,
    RunNotFoundError,
    ValidationError,
)
from src.repositories import InMemoryAnalysisRepository, SQLiteAnalysisRepository
from src.services import AnalysisService, ComparisonService, CustomerService
from src.validators import DataValidator


def example(ids: list[str], groups: list[int]) -> Analysis:
    rows = pd.DataFrame(
        {
            "CUST_ID": ids,
            "Cluster": groups,
            "Persona": "Regular",
            **{field: 1.5 for field in METRICS},
        }
    )
    return Analysis("Mẫu", "2026-01", "v1", rows, Quality(0, 0, []))


def test_full_prediction() -> None:
    frame, quality = DataValidator().read(SAMPLE.read_bytes())
    assert len(frame) == 8950 and quality.missing == 314
    service = AnalysisService()
    result = service.analyze("Test", "2026-01", frame, quality)
    labels = result.rows.Cluster.to_numpy().astype("<i4").tobytes()
    # Predictions from the original pipeline with sklearn 1.5.2
    assert (
        hashlib.sha256(labels).hexdigest()
        == "626f4514764d90ea0556daa43a884d33e71a75fcc0a3532b568dc997fd5b8049"
    )
    assert result.summary().Percent.sum() == pytest.approx(100)
    with pytest.raises(ValidationError):
        service.analyze(" ", "2026-01", frame, quality)
    for period, data in simulate(frame):
        parsed, quality = DataValidator().read(data.to_csv(index=False).encode())
        next_result = service.analyze("Mô phỏng", period, parsed, quality)
        comparison = ComparisonService.compare(result, next_result)
        assert comparison.switch_rate is not None and 0 < comparison.switch_rate < 100
        assert comparison.matrix.values.sum() == 8950 - 8950 // 20
        result = next_result


@pytest.mark.parametrize(
    "content",
    [b"", b"X,Y\n", b"X,Y\n1,2", b"X,X\n1,2", b"X,Y\n1,2,3", b"\xff"],
)
def test_bad_csv(content: bytes) -> None:
    with pytest.raises(ValidationError):
        DataValidator().read(content)


@pytest.mark.parametrize(
    "column,value",
    [
        ("CUST_ID", " "),
        ("CUST_ID", "C10002"),
        ("PAYMENTS", "abc"),
        ("BALANCE", "-1"),
        ("BALANCE_FREQUENCY", "2"),
        ("TENURE", "0"),
        ("PURCHASES_TRX", "2.5"),
        ("CREDIT_LIMIT", "inf"),
    ],
)
def test_bad_value(column: str, value: str) -> None:
    data = pd.read_csv(SAMPLE, nrows=2, dtype=str)
    data.loc[0, column] = value
    with pytest.raises(ValidationError):
        DataValidator().read(data.to_csv(index=False).encode())


def test_transitions() -> None:
    a = example(["1", "2", "3"], [0, 1, 2])
    b = example(["4", "2", "1"], [3, 1, 2])
    compare = ComparisonService.compare
    assert compare(a, a).switch_rate == 0
    assert compare(a, example(["5"], [1])).switch_rate is None
    result = compare(a, b)
    assert result.matrix.loc[0, 2] == 1 and result.matrix.values.sum() == 2
    assert result.switch_rate == 50
    assert set(result.customers.Status) == {s.value for s in CustomerStatus}
    assert result.shares["Δ điểm %"].sum() == pytest.approx(0)
    b.version = "v2"
    with pytest.raises(ComparisonError):
        compare(a, b)


def test_storage(tmp_path: Path) -> None:
    path = tmp_path / "history.db"
    db = SQLiteAnalysisRepository(path)
    with pytest.raises(sqlite3.IntegrityError):
        db.save(example(["1", "1"], [1, 2]))
    assert db.list_runs() == []
    run_id = db.save(example(["001", "002"], [0, 1]))
    db = SQLiteAnalysisRepository(path)
    assert db.load(run_id).rows.CUST_ID.tolist() == ["001", "002"]
    assert len(db.trend("v1")) == 4
    service = CustomerService(db)
    row = service.history(" 001 ").iloc[0]
    assert service.profile(row).shape == (5, 2)
    db.delete(run_id)
    assert service.history("001").empty and db.trend("v1").empty
    with pytest.raises(RunNotFoundError):
        db.load(run_id)


def test_in_memory_repository_and_facade() -> None:
    repo = InMemoryAnalysisRepository()
    with pytest.raises(RepositoryError):
        repo.save(example(["1", "1"], [0, 1]))
    app = CreditSegApplication(repository=repo)
    raw = pd.read_csv(SAMPLE, nrows=10).to_csv(index=False).encode("utf-8")
    first = app.analyze_csv(raw, "Kỳ 1", "2026-01", source="Test")
    second = app.analyze_csv(raw, "Kỳ 2", "2026-02", source="Test")
    first_id = app.save_run(first)
    second_id = app.save_run(second)
    assert len(repo.list_runs()) == 2
    assert len(repo.trend(first.version)) == 8
    history = app.customers.history(first.rows.CUST_ID.iloc[0])
    assert len(history) == 2
    before, after, comparison = app.compare_runs(first_id, second_id)
    assert before.period == "2026-01" and after.period == "2026-02"
    assert comparison.switch_rate == 0
    v1 = repo.save_rules({"R04": 90})
    assert repo.save_rules({"R04": 90}) == v1
    assert repo.rule_versions()[v1] == {"R04": 90}
    screening = app.screen_repurchase(first.rows)
    assert len(screening.data) == 10
    csv_bytes = app.export_report({"Data": first.rows}, ExportFormat.CSV)
    assert len(pd.read_csv(BytesIO(csv_bytes))) == 10
    repo.delete(first_id)
    with pytest.raises(CreditSegError):
        repo.load(first_id)


def test_exports_and_factory() -> None:
    rows = example(["=1+1", "002"], [0, 1]).rows
    tables = {"Data": rows, "Counts": rows[["Cluster"]]}
    assert isinstance(ExporterFactory.create("csv"), CSVExporter)
    assert isinstance(ExporterFactory.create(ExportFormat.EXCEL), ExcelExporter)
    with pytest.raises(ValueError):
        ExporterFactory.create("pdf")
    assert len(pd.read_csv(BytesIO(ExporterFactory.create("csv").export(tables)))) == len(rows)
    book = pd.read_excel(BytesIO(ExporterFactory.create("xlsx").export(tables)), sheet_name=None, dtype=str)
    assert list(book) == list(tables)
    assert book["Data"].CUST_ID.tolist() == ["=1+1", "002"]

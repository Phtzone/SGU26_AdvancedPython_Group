from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.exporters import ExcelExporter
from src.models import SAMPLE, Analysis, Quality
from src.repositories import SQLiteAnalysisRepository
from src.services.behavior import (
    BehaviorMetrics,
    CustomerScoringService,
    InsightGenerator,
    SegmentProfiler,
    TransitionAnalyzer,
)
from src.services.briefing import campaign_brief
from src.services.campaigns import (
    DEFAULT_REGISTRY,
    DEFAULTS,
    RecommendationEngine,
    RuleRegistry,
    ThresholdRule,
    campaign_data,
    periods,
    register_rule,
    strategy_tables,
)


def sample() -> pd.DataFrame:
    rows = pd.read_csv(SAMPLE, nrows=12)
    rows["Cluster"] = np.arange(12) % 4
    rows["Persona"] = "Example"
    return rows


def test_metrics_and_scores() -> None:
    rows = sample()
    rows.loc[0, ["CREDIT_LIMIT", "PURCHASES", "PURCHASES_TRX", "MINIMUM_PAYMENTS"]] = 0
    data = BehaviorMetrics.compute(rows)
    assert (
        data.iloc[0][
            [
                "Utilization",
                "PaymentRatio",
                "CashRatio",
                "InstallmentShare",
                "AverageTransaction",
                "SpendingCapacity",
            ]
        ]
        .isna()
        .all()
    )
    scores = CustomerScoringService.score(data)
    assert pd.isna(scores.iloc[0]["Thanh toán"])
    assert scores.stack().between(0, 100).all()
    pd.testing.assert_frame_equal(scores.iloc[:2], CustomerScoringService.score(data.iloc[:2]))
    assert SegmentProfiler.profile(data)["Đóng góp chi tiêu (%)"].sum() == pytest.approx(100)
    assert SegmentProfiler.pareto(data).iloc[-1, 1] == pytest.approx(100)
    assert SegmentProfiler.pareto(data.iloc[:1]).empty
    assert SegmentProfiler.projection(data.iloc[:1]) is None
    projection = SegmentProfiler.projection(data)
    assert projection is not None and projection[0].shape == (12, 4)
    bands = SegmentProfiler.utilization_bands(data)
    assert len(bands) == 4 and bands["Số KH"].sum() == int(data["Utilization"].notna().sum())
    assert SegmentProfiler.utilization_bands(data.iloc[:1])["Số KH"].sum() == 0
    ledger = SegmentProfiler.financial_ledger(data)
    assert ledger.iloc[-1]["Phân khúc"] == "Tổng danh mục"
    assert ledger.iloc[-1]["Số KH"] == len(data)


@pytest.mark.parametrize(
    "code,field,limit,match",
    [
        ("R01", "Growth_PURCHASES", -0.3, -0.31),
        ("R02", "PURCHASES_FREQUENCY", 0.2, 0.19),
        ("R03", "Utilization", 0.8, 0.81),
        ("R04", "PaymentRatio", 1, 0.99),
        ("R05", "InstallmentShare", 0.7, 0.71),
        ("R06", "Growth_CASH_ADVANCE", 0.5, 0.51),
        ("R07", "Growth_PURCHASES", 0.3, 0.31),
    ],
)
def test_trigger(code: str, field: str, limit: float, match: float) -> None:
    data = BehaviorMetrics.compute(sample().iloc[:1])
    data["Cluster"] = int(code == "R02")
    data["Prior_PAYMENTS"] = data.PAYMENTS
    engine = RecommendationEngine()
    for value in [np.nan, limit, match]:
        data[field] = value
        matches = engine.recommend(data)
        assert (code in set(matches["Luật"])) == (value == match)
        assert matches["Ưu tiên"].sum() == int(len(matches) > 0)
    if code == "R07":
        data["Prior_PAYMENTS"] += 1
        assert code not in set(engine.recommend(data)["Luật"])


def test_rule_registry_extensibility() -> None:
    registry = RuleRegistry()
    custom = ThresholdRule(
        code="R99",
        title="Ưu đãi thử nghiệm",
        goal="Thử nghiệm luật mới",
        field="Utilization",
        reason="Sử dụng hạn mức",
        operator=">",
        default=50,
        action="Gửi thông báo tùy chỉnh.",
        kpi="Tỷ lệ mở",
        observation_template="Khách dùng {typical} hạn mức",
    )
    register_rule(registry)(custom)
    assert registry.by_code("R99") == custom
    assert registry.defaults() == {"R99": 50}
    assert registry.goals() == {"R99": "Thử nghiệm luật mới"}
    with pytest.raises(ValueError):
        registry.register(custom)
    with pytest.raises(KeyError):
        registry.by_code("MISSING")

    data = BehaviorMetrics.compute(sample().iloc[:2])
    data["Utilization"] = [0.6, 0.2]
    matches = RecommendationEngine(rules=registry.all()).recommend(data)
    assert matches["Luật"].tolist() == ["R99"]
    brief = campaign_brief(data, matches, "R99", registry=registry)
    assert brief is not None and "60,0%" in brief.evidence
    assert DEFAULT_REGISTRY.by_code("R07").code == "R07"


def test_priority_and_missing_history(tmp_path: Path) -> None:
    db = SQLiteAnalysisRepository(tmp_path / "history.db")
    rows = sample()
    rows["MINIMUM_PAYMENTS"] = 100
    rows["PAYMENTS"] = 50
    rows["CREDIT_LIMIT"] = 100
    rows["BALANCE"] = 90
    for month, spend in [(1, 800), (3, 600), (4, 400), (5, 200)]:
        rows["PURCHASES"] = spend
        run = db.save(Analysis("Mô phỏng", f"2026-0{month}", "v1", rows, Quality(0, 0, [])))
        data = campaign_data(*periods(db, run))
        matches = RecommendationEngine().recommend(data)
        assert ("R08" in set(matches["Luật"])) == (month == 5)
        assert set(matches.loc[matches["Ưu tiên"], "Luật"]) == {"R04"}
    version = db.save_rules({**DEFAULTS, "R04": 40})
    settings = db.rule_versions()[version]
    tables = strategy_tables(data, version, settings)
    assert "R04" not in set(tables["Đề xuất"]["Luật"])
    workbook = pd.read_excel(BytesIO(ExcelExporter().export(tables)), sheet_name=None)
    assert list(workbook) == list(tables)
    assert workbook["Chiến dịch"]["Ưu tiên"].sum() == len(rows)


def test_transitions() -> None:
    a = sample()
    b = a.copy()
    b.loc[0, "Cluster"] = 1
    b.loc[0, "BALANCE"] += 20
    b.loc[0, "PAYMENTS"] -= 10
    data = BehaviorMetrics.compute(b, a)
    assert "Dư nợ tăng" in InsightGenerator.describe(data.iloc[0])
    flows = TransitionAnalyzer.flows(a, b)
    assert flows.query("A == 0 and B == 1").iloc[0]["Tỷ lệ hàng (%)"] == pytest.approx(100 / 3)
    assert flows["Số KH"].sum() == len(b)
    assert TransitionAnalyzer.flows(a, b.assign(CUST_ID="X" + b.CUST_ID)).empty


def test_strategy_views(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "ui.db"
    monkeypatch.setenv("CREDITSEG_DB", str(path))
    db = SQLiteAnalysisRepository(path)
    for month in ("2026-01", "2026-02"):
        db.save(Analysis("Mô phỏng", month, "v1", sample(), Quality(0, 0, [])))
    for page in ("insights", "reports", "marketing"):
        app = AppTest.from_file(f"views/{page}.py", default_timeout=30).run()
        assert not app.error and not app.exception and app.dataframe
    assert len(app.get("plotly_chart")) == 3
    app.selectbox[3].select_index(1).run()
    assert not app.exception and app.radio
    app.selectbox[2].select_index(1).run()
    assert not app.exception and len(app.get("plotly_chart")) == 1
    assert app.selectbox[3].value == app.selectbox[3].options[0]
    assert len(app.get("progress")) == 1
    app.number_input[0].set_value(95)
    next(button for button in app.button if button.label == "Lưu và áp dụng").click().run()
    assert not app.exception
    assert len(db.rule_versions()) == 1
    assert app.selectbox[1].value == 1

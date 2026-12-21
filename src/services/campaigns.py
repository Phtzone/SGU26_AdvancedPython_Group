"""Explainable campaign experiments using Strategy and Registry patterns."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import pandas as pd

from src.models import Analysis
from src.repositories import AnalysisRepository
from src.services.behavior import GROUPS, BehaviorMetrics, CustomerScoringService, SegmentProfiler
from src.utils import timed


class StrategyRule(ABC):
    """Abstract strategy defining eligibility criteria, evidence, and executive copy for a campaign."""

    code: str
    title: str
    goal: str
    action: str
    kpi: str
    field: str | None
    cluster: int | None

    @abstractmethod
    def evidence(self, rows: pd.DataFrame) -> pd.Series:
        """Describe measured values for matched customers."""

    @abstractmethod
    def evaluate(
        self,
        data: pd.DataFrame,
        thresholds: Mapping[str, int],
    ) -> tuple[pd.Series, str]:
        """Return a boolean match mask and plain-language condition."""

    @abstractmethod
    def brief_observation(self, typical: str | None = None) -> str:
        """Format median observation text for decision panels."""


@dataclass(frozen=True)
class ThresholdRule(StrategyRule):
    """Configurable percentage-threshold campaign rule."""

    code: str
    title: str
    goal: str
    field: str
    reason: str
    operator: str
    default: int
    action: str
    kpi: str
    observation_template: str
    cluster: int | None = None

    def evaluate(
        self,
        data: pd.DataFrame,
        thresholds: Mapping[str, int],
    ) -> tuple[pd.Series, str]:
        limit = thresholds[self.code]
        value = data[self.field]
        match = value.lt(limit / 100) if self.operator == "<" else value.gt(limit / 100)
        condition = f"{self.reason} {self.operator} {limit:g}%"
        if self.cluster is not None:
            match &= data.Cluster.eq(self.cluster)
            condition = f"Nhóm {GROUPS[self.cluster].lower()} và " + condition
        return match, condition

    def evidence(self, rows: pd.DataFrame) -> pd.Series:
        text = self.reason + " " + (rows[self.field] * 100).round(4).astype(str) + "%"
        if self.field.startswith("Growth_"):
            name = self.field.removeprefix("Growth_")
            text += " (" + rows["Prior_" + name].astype(str) + " → " + rows[name].astype(str) + ")"
        return text

    def brief_observation(self, typical: str | None = None) -> str:
        return self.observation_template.format(typical=typical or "")


@dataclass(frozen=True)
class GrowthWithPaymentRule(ThresholdRule):
    """Loyalty rule requiring spending growth alongside non-decreasing positive payments."""

    def evaluate(
        self,
        data: pd.DataFrame,
        thresholds: Mapping[str, int],
    ) -> tuple[pd.Series, str]:
        match, condition = super().evaluate(data, thresholds)
        match &= data.PAYMENTS.ge(data.Prior_PAYMENTS) & data.Prior_PAYMENTS.gt(0)
        return match, condition + " và thanh toán không giảm từ mức dương"

    def evidence(self, rows: pd.DataFrame) -> pd.Series:
        base = super().evidence(rows)
        return base + ", thanh toán " + rows.Prior_PAYMENTS.astype(str) + " → " + rows.PAYMENTS.astype(str)


@dataclass(frozen=True)
class DeclineRule(StrategyRule):
    """Multi-period rule detecting two consecutive months of declining purchases."""

    code: str = "R08"
    title: str = "Tìm hiểu nguyên nhân giảm hoạt động"
    goal: str = "Tìm hiểu lý do giảm mua sắm"
    action: str = "Mời khách hàng phản hồi về trải nghiệm sử dụng thẻ."
    kpi: str = "Tỷ lệ phản hồi khảo sát"
    field: str | None = None
    cluster: int | None = None

    def evaluate(
        self,
        data: pd.DataFrame,
        thresholds: Mapping[str, int],
    ) -> tuple[pd.Series, str]:
        mask = (data.Earlier > data.Prior_PURCHASES) & (data.Prior_PURCHASES > data.PURCHASES)
        return mask, "Chi tiêu giảm trong hai tháng liên tiếp"

    def evidence(self, rows: pd.DataFrame) -> pd.Series:
        return (
            rows.Earlier.astype(str)
            + " → "
            + rows.Prior_PURCHASES.astype(str)
            + " → "
            + rows.PURCHASES.astype(str)
        )

    def brief_observation(self, typical: str | None = None) -> str:
        return "Chi tiêu của từng người giảm hai tháng liên tiếp."


class RuleRegistry:
    """Ordered registry of campaign rules supporting extensible registration without engine edits."""

    def __init__(self, rules: Sequence[StrategyRule] = ()) -> None:
        self._rules: list[StrategyRule] = []
        self._by_code: dict[str, StrategyRule] = {}
        for rule in rules:
            self.register(rule)

    def register(self, rule: StrategyRule) -> StrategyRule:
        if rule.code in self._by_code:
            raise ValueError(f"Trùng mã luật: {rule.code}")
        self._rules.append(rule)
        self._by_code[rule.code] = rule
        return rule

    def all(self) -> tuple[StrategyRule, ...]:
        return tuple(self._rules)

    def by_code(self, code: str) -> StrategyRule:
        if code not in self._by_code:
            raise KeyError(f"Không tìm thấy luật {code}")
        return self._by_code[code]

    def defaults(self) -> dict[str, int]:
        return {rule.code: rule.default for rule in self._rules if isinstance(rule, ThresholdRule)}

    def goals(self) -> dict[str, str]:
        return {rule.code: rule.goal for rule in self._rules}


def register_rule(registry: RuleRegistry) -> Callable[[StrategyRule], StrategyRule]:
    """Decorator/helper registering a rule instance into the given RuleRegistry."""

    def _attach(rule: StrategyRule) -> StrategyRule:
        return registry.register(rule)

    return _attach


# Support messages take precedence over offers when several rules match.
DEFAULT_REGISTRY = RuleRegistry(
    (
        ThresholdRule(
            code="R04",
            title="Kiểm tra thanh toán",
            goal="Kiểm tra nhu cầu nhắc thanh toán",
            field="PaymentRatio",
            reason="Thanh toán / tối thiểu",
            operator="<",
            default=100,
            action="Đối chiếu sao kê và ngày đến hạn. Chỉ thử gửi lời nhắc nếu còn khoản cần thanh toán.",
            kpi="Tỷ lệ khách hàng thanh toán đủ mức tối thiểu đúng hạn ở kỳ sau",
            observation_template="Số tiền thanh toán bằng {typical} mức tối thiểu",
        ),
        ThresholdRule(
            code="R03",
            title="Theo dõi dư nợ",
            goal="Hỗ trợ theo dõi hạn mức",
            field="Utilization",
            reason="Sử dụng hạn mức",
            operator=">",
            default=80,
            action="Thử gửi hướng dẫn kiểm tra số dư và hạn mức còn lại.",
            kpi="Tỷ lệ khách hàng mở hướng dẫn",
            observation_template="Khách hàng đã dùng {typical} hạn mức",
        ),
        ThresholdRule(
            code="R06",
            title="Thông tin chi phí",
            goal="Giải thích chi phí ứng tiền",
            field="Growth_CASH_ADVANCE",
            reason="Thay đổi ứng tiền",
            operator=">",
            default=50,
            action="Thử gửi đường dẫn đến bảng phí ứng tiền kèm ví dụ tính phí.",
            kpi="Tỷ lệ khách hàng xem bảng phí",
            observation_template="Số tiền ứng trước tăng {typical}",
        ),
        DeclineRule(),
        ThresholdRule(
            code="R01",
            title="Giữ chân",
            goal="Giữ chân khách giảm chi tiêu",
            field="Growth_PURCHASES",
            reason="Thay đổi chi tiêu",
            operator="<",
            default=-30,
            action="Hỏi lý do giảm mua sắm và giới thiệu quyền lợi phù hợp.",
            kpi="Tỷ lệ khách hàng có chi tiêu kỳ sau cao hơn kỳ này",
            observation_template="Chi tiêu giảm {typical}",
            cluster=0,
        ),
        ThresholdRule(
            code="R02",
            title="Kích hoạt giao dịch",
            goal="Khuyến khích mua sắm trở lại",
            field="PURCHASES_FREQUENCY",
            reason="Tần suất mua sắm",
            operator="<",
            default=20,
            action="Thử giới thiệu ưu đãi thanh toán hóa đơn định kỳ.",
            kpi="Tần suất mua sắm bình quân kỳ sau",
            observation_template="Tần suất mua sắm là {typical}",
            cluster=1,
        ),
        ThresholdRule(
            code="R05",
            title="Đối tác trả góp",
            goal="Giới thiệu đối tác trả góp",
            field="InstallmentShare",
            reason="Tỷ trọng trả góp",
            operator=">",
            default=70,
            action="Thử giới thiệu danh sách đối tác kèm chi phí và điều kiện trả góp.",
            kpi="Tỷ lệ khách hàng sử dụng ưu đãi kỳ sau",
            observation_template="Mua trả góp chiếm {typical} chi tiêu",
        ),
        GrowthWithPaymentRule(
            code="R07",
            title="Khách hàng thân thiết",
            goal="Duy trì khách hàng thân thiết",
            field="Growth_PURCHASES",
            reason="Thay đổi chi tiêu",
            operator=">",
            default=30,
            action="Thử gửi ưu đãi tích điểm cho giao dịch kế tiếp.",
            kpi="Tỷ lệ khách hàng tiếp tục mua sắm kỳ sau",
            observation_template="Chi tiêu tăng {typical} và số tiền thanh toán không giảm",
        ),
    )
)

RULES: tuple[StrategyRule, ...] = DEFAULT_REGISTRY.all()
DEFAULTS: dict[str, int] = DEFAULT_REGISTRY.defaults()


class RecommendationEngine:
    """Evaluate registered campaign rules in priority order and assign one primary recommendation."""

    def __init__(
        self,
        thresholds: Mapping[str, int] | None = None,
        rules: Sequence[StrategyRule] | None = None,
    ) -> None:
        self.rules: tuple[StrategyRule, ...] = DEFAULT_REGISTRY.all() if rules is None else tuple(rules)
        default_thresholds = {
            rule.code: rule.default for rule in self.rules if isinstance(rule, ThresholdRule)
        }
        self.thresholds: dict[str, int] = (
            default_thresholds if thresholds is None else dict(thresholds)
        )

    @timed
    def recommend(self, data: pd.DataFrame) -> pd.DataFrame:
        tables: list[pd.DataFrame] = []
        for rule in self.rules:
            match, condition = rule.evaluate(data, self.thresholds)
            rows = data.loc[match]
            tables.append(
                pd.DataFrame(
                    {
                        "CUST_ID": rows.index,
                        "Cluster": rows.Cluster,
                        "Luật": rule.code,
                        "Chiến dịch": rule.title,
                        "Điều kiện": condition,
                        "Quan sát": rule.evidence(rows),
                        "Hành động": rule.action,
                        "KPI đề xuất": rule.kpi,
                    }
                )
            )
        if not tables:
            return pd.DataFrame(
                columns=[
                    "CUST_ID",
                    "Cluster",
                    "Luật",
                    "Chiến dịch",
                    "Điều kiện",
                    "Quan sát",
                    "Hành động",
                    "KPI đề xuất",
                    "Ưu tiên",
                ]
            )
        matches = pd.concat(tables, ignore_index=True)
        matches["Ưu tiên"] = ~matches.CUST_ID.duplicated()
        return matches


class CampaignAnalyzer:
    """Aggregate eligible and prioritized customer counts per campaign rule."""

    @staticmethod
    def summary(matches: pd.DataFrame) -> pd.DataFrame:
        return (
            matches.groupby(["Luật", "Chiến dịch", "KPI đề xuất"], sort=False)
            .agg(**{"Đủ điều kiện": ("CUST_ID", "size"), "Ưu tiên": ("Ưu tiên", "sum")})
            .reset_index()
        )


def periods(
    db: AnalysisRepository,
    run_id: int,
) -> tuple[Analysis, Analysis | None, Analysis | None]:
    """Resolve current, immediate prior, and two-months-prior runs sharing the same model version."""
    current = db.load(run_id)
    earlier: dict[str, int] = {}
    for run in db.list_runs():
        if run["model_version"] == current.version and run["period"] < current.period:
            earlier.setdefault(run["period"], int(run["id"]))
    previous = db.load(next(iter(earlier.values()))) if earlier else None
    month = pd.Period(current.period, freq="M")
    oldest = None
    if str(month - 1) in earlier and str(month - 2) in earlier:
        oldest = db.load(earlier[str(month - 2)])
    return current, previous, oldest


def campaign_data(
    current: Analysis,
    previous: Analysis | None,
    oldest: Analysis | None,
) -> pd.DataFrame:
    """Compute behavioral metrics for a period given optional prior snapshots."""
    return BehaviorMetrics.compute(
        current.rows,
        previous.rows if previous else None,
        oldest.rows if oldest else None,
    )


def strategy_tables(
    data: pd.DataFrame,
    version: int,
    thresholds: Mapping[str, int],
) -> dict[str, pd.DataFrame]:
    """Build exportable strategy, scoring, and segment profile tables."""
    matches = RecommendationEngine(thresholds).recommend(data)
    scores = CustomerScoringService.score(data)
    return {
        "Đề xuất": matches,
        "Chiến dịch": CampaignAnalyzer.summary(matches),
        "Hồ sơ nhóm": SegmentProfiler.profile(data),
        "Điểm hành vi": scores.reset_index(),
        "Chỉ số hành vi": data.assign(Persona=data.Cluster.map(dict(enumerate(GROUPS)))).reset_index(),
        "Bộ luật": pd.DataFrame([{"Phiên bản": version, **thresholds}]),
    }

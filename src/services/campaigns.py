"""Explainable campaign experiments. All thresholds are configurable percentages."""
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

from src.services.behavior import BehaviorMetrics, CustomerScoringService, GROUPS, SegmentProfiler
from src.utils import timed


class StrategyRule(ABC):
    @abstractmethod
    def evidence(self, rows):
        """Describe measured values for matched customers."""

    @abstractmethod
    def evaluate(self, data, thresholds):
        """Return a matching mask and plain-language condition."""


@dataclass(frozen=True)
class ThresholdRule(StrategyRule):
    code: str
    title: str
    field: str
    reason: str
    operator: str
    default: int
    action: str
    kpi: str
    cluster: int | None = None

    def evaluate(self, data, thresholds):
        limit = thresholds[self.code]
        value = data[self.field]
        match = value.lt(limit / 100) if self.operator == "<" else value.gt(limit / 100)
        condition = f"{self.reason} {self.operator} {limit:g}%"
        if self.cluster is not None:
            match &= data.Cluster.eq(self.cluster)
            condition = f"Nhóm {GROUPS[self.cluster].lower()} và " + condition
        if self.code == "R07":
            match &= data.PAYMENTS.ge(data.Prior_PAYMENTS) & data.Prior_PAYMENTS.gt(0)
            condition += " và thanh toán không giảm từ mức dương"
        return match, condition

    def evidence(self, rows):
        text = self.reason + " " + (rows[self.field] * 100).round(4).astype(str) + "%"
        if self.field.startswith("Growth_"):
            name = self.field.removeprefix("Growth_")
            text += " (" + rows["Prior_" + name].astype(str) + " → " + rows[name].astype(str) + ")"
        if self.code == "R07":
            text += ", thanh toán " + rows.Prior_PAYMENTS.astype(str) + " → " + rows.PAYMENTS.astype(str)
        return text


class DeclineRule(StrategyRule):
    code = "R08"
    title = "Tìm hiểu nguyên nhân giảm hoạt động"
    action = "Mời khách hàng phản hồi về trải nghiệm sử dụng thẻ."
    kpi = "Tỷ lệ phản hồi khảo sát"

    def evaluate(self, data, thresholds):
        return ((data.Earlier > data.Prior_PURCHASES) & (data.Prior_PURCHASES > data.PURCHASES),
                "Chi tiêu giảm trong hai tháng liên tiếp")

    def evidence(self, rows):
        return (rows.Earlier.astype(str) + " → " + rows.Prior_PURCHASES.astype(str)
                + " → " + rows.PURCHASES.astype(str))


# Support messages take precedence over offers when several rules match.
RULES = (
    ThresholdRule("R04", "Kiểm tra thanh toán", "PaymentRatio", "Thanh toán / tối thiểu", "<", 100,
                  "Đối chiếu sao kê và ngày đến hạn. Chỉ thử gửi lời nhắc nếu còn khoản cần thanh toán.",
                  "Tỷ lệ khách hàng thanh toán đủ mức tối thiểu đúng hạn ở kỳ sau"),
    ThresholdRule("R03", "Theo dõi dư nợ", "Utilization", "Sử dụng hạn mức", ">", 80,
                  "Thử gửi hướng dẫn kiểm tra số dư và hạn mức còn lại.", "Tỷ lệ khách hàng mở hướng dẫn"),
    ThresholdRule("R06", "Thông tin chi phí", "Growth_CASH_ADVANCE", "Thay đổi ứng tiền", ">", 50,
                  "Thử gửi đường dẫn đến bảng phí ứng tiền kèm ví dụ tính phí.", "Tỷ lệ khách hàng xem bảng phí"),
    DeclineRule(),
    ThresholdRule("R01", "Giữ chân", "Growth_PURCHASES", "Thay đổi chi tiêu", "<", -30,
                  "Hỏi lý do giảm mua sắm và giới thiệu quyền lợi phù hợp.", "Tỷ lệ khách hàng có chi tiêu kỳ sau cao hơn kỳ này", 0),
    ThresholdRule("R02", "Kích hoạt giao dịch", "PURCHASES_FREQUENCY", "Tần suất mua sắm", "<", 20,
                  "Thử giới thiệu ưu đãi thanh toán hóa đơn định kỳ.", "Tần suất mua sắm bình quân kỳ sau", 1),
    ThresholdRule("R05", "Đối tác trả góp", "InstallmentShare", "Tỷ trọng trả góp", ">", 70,
                  "Thử giới thiệu danh sách đối tác kèm chi phí và điều kiện trả góp.", "Tỷ lệ khách hàng sử dụng ưu đãi kỳ sau"),
    ThresholdRule("R07", "Khách hàng thân thiết", "Growth_PURCHASES", "Thay đổi chi tiêu", ">", 30,
                  "Thử gửi ưu đãi tích điểm cho giao dịch kế tiếp.", "Tỷ lệ khách hàng tiếp tục mua sắm kỳ sau"),
)
DEFAULTS = {rule.code: rule.default for rule in RULES if isinstance(rule, ThresholdRule)}


class RecommendationEngine:
    def __init__(self, thresholds=None):
        self.thresholds = DEFAULTS if thresholds is None else thresholds

    @timed
    def recommend(self, data):
        tables = []
        for rule in RULES:
            match, condition = rule.evaluate(data, self.thresholds)
            rows = data.loc[match]
            tables.append(pd.DataFrame({
                "CUST_ID": rows.index, "Cluster": rows.Cluster, "Luật": rule.code,
                "Chiến dịch": rule.title, "Điều kiện": condition, "Quan sát": rule.evidence(rows),
                "Hành động": rule.action, "KPI đề xuất": rule.kpi,
            }))
        matches = pd.concat(tables, ignore_index=True)
        matches["Ưu tiên"] = ~matches.CUST_ID.duplicated()
        return matches


class CampaignAnalyzer:
    @staticmethod
    def summary(matches):
        return matches.groupby(["Luật", "Chiến dịch", "KPI đề xuất"], sort=False).agg(
            **{"Đủ điều kiện": ("CUST_ID", "size"), "Ưu tiên": ("Ưu tiên", "sum")}
        ).reset_index()


def periods(db, run_id):
    current = db.load(run_id)
    earlier = {}
    for run in db.list_runs():
        if run["model_version"] == current.version and run["period"] < current.period:
            earlier.setdefault(run["period"], run["id"])
    previous = db.load(next(iter(earlier.values()))) if earlier else None
    month = pd.Period(current.period, freq="M")
    oldest = None
    if str(month - 1) in earlier and str(month - 2) in earlier:
        oldest = db.load(earlier[str(month - 2)])
    return current, previous, oldest


def campaign_data(current, previous, oldest):
    return BehaviorMetrics.compute(current.rows, previous.rows if previous else None,
                                   oldest.rows if oldest else None)


def strategy_tables(data, version, thresholds):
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

"""Behavioral indicators calculated on observed data, independently of K-Means."""
from functools import lru_cache

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from src.models import METRICS, SAMPLE

GROUPS = ["Chi tiêu cao", "Mua sắm không thường xuyên", "Thiên về ứng tiền mặt", "Ưa chuộng trả góp"]
SEGMENT_PLANS = [
    ("Duy trì giá trị", "Thử tích điểm cho khách hàng chi tiêu cao ổn định. Khảo sát khi chi tiêu giảm.",
     "Tỷ lệ giữ C0 và mức phục hồi chi tiêu"),
    ("Tái kích hoạt", "Thử ưu đãi giao dịch quay lại hoặc thanh toán dịch vụ định kỳ.",
     "Tần suất mua sắm và tỷ lệ chuyển sang C0, C3"),
    ("Hỗ trợ thanh toán", "Giải thích phí ứng tiền, lịch thanh toán và cách theo dõi dư nợ.",
     "Thay đổi tỷ lệ ứng tiền và thanh toán trên mức tối thiểu"),
    ("Chương trình đối tác", "Thử tích điểm tại đối tác và hướng dẫn theo dõi khoản trả góp.",
     "Tần suất mua trả góp và tỷ lệ chuyển sang C0"),
]
RATIOS = {
    "Utilization": ("BALANCE", "CREDIT_LIMIT"),
    "PaymentRatio": ("PAYMENTS", "MINIMUM_PAYMENTS"),
    "CashRatio": ("CASH_ADVANCE", "CREDIT_LIMIT"),
    "InstallmentShare": ("INSTALLMENTS_PURCHASES", "PURCHASES"),
    "AverageTransaction": ("PURCHASES", "PURCHASES_TRX"),
    "SpendingCapacity": ("PURCHASES", "CREDIT_LIMIT"),
}
WEIGHTS = {
    "Chi tiêu": {"PURCHASES": 40, "PURCHASES_FREQUENCY": 35, "PURCHASES_TRX": 25},
    "Gắn kết": {"PURCHASES_FREQUENCY": 50, "PURCHASES_INSTALLMENTS_FREQUENCY": 20, "PURCHASES_TRX": 30},
    "Thanh toán": {"PRC_FULL_PAYMENT": 40, "PaymentRatio": 35, "Utilization": 25},
}
FEATURES = [*METRICS, "PURCHASES_FREQUENCY", "PURCHASES_TRX", "CASH_ADVANCE_FREQUENCY",
            "PURCHASES_INSTALLMENTS_FREQUENCY", "PRC_FULL_PAYMENT", *RATIOS]


def divide(numerator, denominator):
    return (numerator / denominator.where(denominator > 0)).replace([np.inf, -np.inf], np.nan)


class BehaviorMetrics:
    @staticmethod
    def compute(rows, previous=None, earlier=None):
        data = rows.set_index("CUST_ID").copy()
        for name, (numerator, denominator) in RATIOS.items():
            data[name] = divide(data[numerator], data[denominator])
        for metric in METRICS:
            old = np.nan if previous is None else previous.set_index("CUST_ID")[metric]
            data["Prior_" + metric] = old
            base = data["Prior_" + metric]
            data["Growth_" + metric] = divide(data[metric] - base, base)
        data["Earlier"] = np.nan if earlier is None else earlier.set_index("CUST_ID").PURCHASES
        return data


@lru_cache(maxsize=1)
def reference():
    return BehaviorMetrics.compute(pd.read_csv(SAMPLE))


class CustomerScoringService:
    @staticmethod
    def percentiles(data, columns):
        ranks = pd.DataFrame(index=data.index)
        for column in columns:
            sample = np.sort(reference()[column].dropna().to_numpy())
            # Tied observations share the midpoint of their empirical percentile interval.
            left = sample.searchsorted(data[column], side="left")
            right = sample.searchsorted(data[column], side="right")
            ranks[column] = (left + right) / (2 * len(sample))
            ranks.loc[data[column].isna(), column] = np.nan
        return ranks

    @classmethod
    def score(cls, data):
        columns = sorted(set().union(*WEIGHTS.values()))
        ranks = cls.percentiles(data, columns)
        ranks["Utilization"] = 1 - ranks.Utilization
        scores = pd.DataFrame(index=data.index)
        for key, weights in WEIGHTS.items():
            scores[key] = ranks[list(weights)].dot(pd.Series(weights))
        return scores.round(2)


class SegmentProfiler:
    @staticmethod
    def profile(data):
        groups = data.groupby("Cluster")
        summary = groups[FEATURES].median()
        summary.insert(0, "Số KH", groups.size())
        summary.insert(1, "Tỷ trọng (%)", groups.size() * 100 / len(data))
        total = data.PURCHASES.sum()
        summary.insert(2, "Đóng góp chi tiêu (%)", groups.PURCHASES.sum() * 100 / total if total else np.nan)
        summary["Không mua sắm (%)"] = data.PURCHASES.eq(0).groupby(data.Cluster).mean() * 100
        summary.insert(3, "Chênh tần suất với trung vị", summary.PURCHASES_FREQUENCY - data.PURCHASES_FREQUENCY.median())
        summary.insert(0, "Nhóm", summary.index.map(dict(enumerate(GROUPS))))
        return summary.reset_index()

    @staticmethod
    def pareto(data):
        amounts = data.PURCHASES.sort_values(ascending=False)
        if amounts.sum() == 0:
            return pd.DataFrame()
        return pd.DataFrame({"% khách hàng": np.arange(1, len(data) + 1) * 100 / len(data),
                             "% chi tiêu": amounts.cumsum() * 100 / amounts.sum()})

    @staticmethod
    def projection(data):
        # Use logged amounts to limit the influence of extreme transaction sizes.
        values = np.log1p(data[FEATURES]).dropna(axis=1, how="all")
        values = values.fillna(values.median())
        if len(values) < 2 or not values.std().gt(0).any():
            return None
        model = PCA(n_components=2, svd_solver="full")
        points = model.fit_transform(StandardScaler().fit_transform(values))
        frame = pd.DataFrame(points, columns=["PC1", "PC2"], index=data.index)
        frame["Nhóm"] = data.Cluster.map(dict(enumerate(GROUPS)))
        return frame.reset_index(), model.explained_variance_ratio_.sum()


class TransitionAnalyzer:
    @staticmethod
    def rates(matrix):
        return matrix.div(matrix.sum(axis=1).replace(0, np.nan), axis=0) * 100

    @staticmethod
    def flows(before, after):
        old = BehaviorMetrics.compute(before)
        new = BehaviorMetrics.compute(after)
        common = new.index.intersection(old.index)
        delta = new.loc[common, FEATURES] - old.loc[common, FEATURES]
        scale = reference()[FEATURES].std().replace(0, np.nan)
        groups = delta.groupby([old.loc[common, "Cluster"].rename("A"),
                                new.loc[common, "Cluster"].rename("B")])
        medians = groups.median()
        counts = groups.size()
        medians.insert(0, "Số KH", counts)
        medians.insert(1, "Tỷ lệ hàng (%)", counts / counts.groupby(level=0).transform("sum") * 100)
        top = []
        for _, row in medians[FEATURES].iterrows():
            impact = (row / scale).abs().dropna()
            top.append(", ".join(f"{name} {row[name]:+.3g}" for name in impact[impact > 0].nlargest(3).index))
        medians.insert(2, "Thay đổi nổi bật", top)
        return medians.reset_index()


class InsightGenerator:
    @staticmethod
    def describe(row):
        messages = []
        for field, label in zip(METRICS, ["Dư nợ", "Chi tiêu", "Hạn mức", "Thanh toán", "Ứng tiền"]):
            prior, value = row["Prior_" + field], row[field]
            if pd.isna(prior) or pd.isna(value) or value == prior:
                continue
            change = row["Growth_" + field]
            direction = "tăng" if value > prior else "giảm"
            amount = f" {abs(change):.2%}" if pd.notna(change) else ""
            link = "lên" if value > prior else "xuống"
            messages.append(f"{label} {direction}{amount} từ {prior:,.2f} {link} {value:,.2f}.")
        if row.BALANCE > row.Prior_BALANCE and row.PAYMENTS < row.Prior_PAYMENTS:
            messages.append("Dư nợ tăng trong khi thanh toán giảm. Cần theo dõi kỳ tiếp theo.")
        return " ".join(messages)

"""Behavioral indicators calculated on observed data, independently of K-Means."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from src.models import METRICS, SAMPLE

GROUPS: list[str] = [
    "Chi tiêu cao",
    "Mua sắm không thường xuyên",
    "Thiên về ứng tiền mặt",
    "Ưa chuộng trả góp",
]
SEGMENT_PLANS: list[tuple[str, str, str]] = [
    (
        "Duy trì giá trị",
        "Thử tích điểm cho khách hàng chi tiêu cao ổn định. Khảo sát khi chi tiêu giảm.",
        "Tỷ lệ giữ C0 và mức phục hồi chi tiêu",
    ),
    (
        "Tái kích hoạt",
        "Thử ưu đãi giao dịch quay lại hoặc thanh toán dịch vụ định kỳ.",
        "Tần suất mua sắm và tỷ lệ chuyển sang C0, C3",
    ),
    (
        "Hỗ trợ thanh toán",
        "Giải thích phí ứng tiền, lịch thanh toán và cách theo dõi dư nợ.",
        "Thay đổi tỷ lệ ứng tiền và thanh toán trên mức tối thiểu",
    ),
    (
        "Chương trình đối tác",
        "Thử tích điểm tại đối tác và hướng dẫn theo dõi khoản trả góp.",
        "Tần suất mua trả góp và tỷ lệ chuyển sang C0",
    ),
]
RATIOS: dict[str, tuple[str, str]] = {
    "Utilization": ("BALANCE", "CREDIT_LIMIT"),
    "PaymentRatio": ("PAYMENTS", "MINIMUM_PAYMENTS"),
    "CashRatio": ("CASH_ADVANCE", "CREDIT_LIMIT"),
    "InstallmentShare": ("INSTALLMENTS_PURCHASES", "PURCHASES"),
    "AverageTransaction": ("PURCHASES", "PURCHASES_TRX"),
    "SpendingCapacity": ("PURCHASES", "CREDIT_LIMIT"),
}
WEIGHTS: dict[str, dict[str, int]] = {
    "Chi tiêu": {"PURCHASES": 40, "PURCHASES_FREQUENCY": 35, "PURCHASES_TRX": 25},
    "Gắn kết": {"PURCHASES_FREQUENCY": 50, "PURCHASES_INSTALLMENTS_FREQUENCY": 20, "PURCHASES_TRX": 30},
    "Thanh toán": {"PRC_FULL_PAYMENT": 40, "PaymentRatio": 35, "Utilization": 25},
}
FEATURES: list[str] = [
    *METRICS,
    "PURCHASES_FREQUENCY",
    "PURCHASES_TRX",
    "CASH_ADVANCE_FREQUENCY",
    "PURCHASES_INSTALLMENTS_FREQUENCY",
    "PRC_FULL_PAYMENT",
    *RATIOS,
]


def divide(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """Safely divide two series, returning NaN where denominator <= 0."""
    return (numerator / denominator.where(denominator > 0)).replace([np.inf, -np.inf], np.nan)


class BehaviorMetrics:
    """Compute observed behavioral ratios and period-over-period growth metrics."""

    @staticmethod
    def compute(
        rows: pd.DataFrame,
        previous: pd.DataFrame | None = None,
        earlier: pd.DataFrame | None = None,
    ) -> pd.DataFrame:
        data = rows.set_index("CUST_ID").copy()
        for name, (numerator, denominator) in RATIOS.items():
            data[name] = divide(data[numerator], data[denominator])
        for metric in METRICS:
            old: pd.Series | float = np.nan if previous is None else previous.set_index("CUST_ID")[metric]
            data["Prior_" + metric] = old
            base = data["Prior_" + metric]
            data["Growth_" + metric] = divide(data[metric] - base, base)
        data["Earlier"] = np.nan if earlier is None else earlier.set_index("CUST_ID").PURCHASES
        return data


@lru_cache(maxsize=1)
def reference() -> pd.DataFrame:
    """Load and compute reference behavioral distribution from the baseline snapshot."""
    return BehaviorMetrics.compute(pd.read_csv(SAMPLE))


class CustomerScoringService:
    """Compute percentile-based Spending, Engagement, and Payment scores (0-100)."""

    @staticmethod
    def percentiles(
        data: pd.DataFrame,
        columns: list[str],
        reference_data: pd.DataFrame | None = None,
    ) -> pd.DataFrame:
        baseline = reference() if reference_data is None else reference_data
        ranks = pd.DataFrame(index=data.index)
        for column in columns:
            sample = np.sort(baseline[column].dropna().to_numpy())
            # Tied observations share the midpoint of their empirical percentile interval.
            left = sample.searchsorted(data[column], side="left")
            right = sample.searchsorted(data[column], side="right")
            ranks[column] = (left + right) / (2 * len(sample))
            ranks.loc[data[column].isna(), column] = np.nan
        return ranks

    @classmethod
    def score(
        cls,
        data: pd.DataFrame,
        reference_data: pd.DataFrame | None = None,
    ) -> pd.DataFrame:
        columns = sorted(set().union(*WEIGHTS.values()))
        ranks = cls.percentiles(data, columns, reference_data=reference_data)
        ranks["Utilization"] = 1 - ranks.Utilization
        scores = pd.DataFrame(index=data.index)
        for key, weights in WEIGHTS.items():
            scores[key] = ranks[list(weights)].dot(pd.Series(weights))
        return scores.round(2)


class SegmentProfiler:
    """Aggregate segment medians, Pareto spending curve, and 2D PCA projection."""

    @staticmethod
    def profile(data: pd.DataFrame) -> pd.DataFrame:
        groups = data.groupby("Cluster")
        summary = groups[FEATURES].median()
        summary.insert(0, "Số KH", groups.size())
        summary.insert(1, "Tỷ trọng (%)", groups.size() * 100 / len(data))
        total = float(data.PURCHASES.sum())
        summary.insert(2, "Đóng góp chi tiêu (%)", groups.PURCHASES.sum() * 100 / total if total else np.nan)
        summary["Không mua sắm (%)"] = data.PURCHASES.eq(0).groupby(data.Cluster).mean() * 100
        summary.insert(
            3,
            "Chênh tần suất với trung vị",
            summary.PURCHASES_FREQUENCY - data.PURCHASES_FREQUENCY.median(),
        )
        summary.insert(0, "Nhóm", summary.index.map(dict(enumerate(GROUPS))))
        return summary.reset_index()

    @staticmethod
    def pareto(data: pd.DataFrame) -> pd.DataFrame:
        amounts = data.PURCHASES.sort_values(ascending=False)
        if amounts.sum() == 0:
            return pd.DataFrame()
        return pd.DataFrame(
            {
                "% khách hàng": np.arange(1, len(data) + 1) * 100 / len(data),
                "% chi tiêu": amounts.cumsum() * 100 / amounts.sum(),
            }
        )

    @staticmethod
    def projection(data: pd.DataFrame) -> tuple[pd.DataFrame, float] | None:
        # Use logged amounts to limit the influence of extreme transaction sizes.
        values = np.log1p(data[FEATURES]).dropna(axis=1, how="all")
        values = values.fillna(values.median())
        if len(values) < 2 or not values.std().gt(0).any():
            return None
        model = PCA(n_components=2, svd_solver="full")
        points = model.fit_transform(StandardScaler().fit_transform(values))
        frame = pd.DataFrame(points, columns=["PC1", "PC2"], index=data.index)
        frame["Nhóm"] = data.Cluster.map(dict(enumerate(GROUPS)))
        return frame.reset_index(), float(model.explained_variance_ratio_.sum())

    @staticmethod
    def utilization_bands(data: pd.DataFrame) -> pd.DataFrame:
        """Bucket customers into standard banking credit-utilization risk bands."""
        labels = ["< 30% · An toàn", "30% – 60% · Ổn định", "60% – 80% · Cận ngưỡng", "> 80% · Cảnh báo"]
        valid = data.dropna(subset=["Utilization"])
        if valid.empty:
            return pd.DataFrame(
                {"Mức sử dụng": labels, "Số KH": [0] * 4, "Tỷ trọng (%)": [0.0] * 4, "Tổng dư nợ": [0.0] * 4}
            )
        bins = [-np.inf, 0.30, 0.60, 0.80, np.inf]
        buckets = pd.cut(valid["Utilization"], bins=bins, labels=labels, right=True)
        grouped = valid.groupby(buckets, observed=False)
        counts = grouped.size().reindex(labels, fill_value=0)
        balances = grouped["BALANCE"].sum().reindex(labels, fill_value=0.0)
        return pd.DataFrame(
            {
                "Mức sử dụng": labels,
                "Số KH": counts.to_numpy(dtype=int),
                "Tỷ trọng (%)": (counts * 100.0 / len(valid)).to_numpy(dtype=float),
                "Tổng dư nợ": balances.to_numpy(dtype=float),
            }
        )

    @staticmethod
    def financial_ledger(data: pd.DataFrame) -> pd.DataFrame:
        """Build a bank-style financial portfolio summary table by segment with a total row."""
        total_customers = len(data)
        total_purchases = float(data["PURCHASES"].sum())
        total_balance = float(data["BALANCE"].sum())
        total_limit = float(data["CREDIT_LIMIT"].sum())
        total_cash = float(data["CASH_ADVANCE"].sum())
        rows: list[dict[str, object]] = []
        for cluster, group in data.groupby("Cluster"):
            c_idx = int(cluster)
            limit_sum = float(group["CREDIT_LIMIT"].sum())
            balance_sum = float(group["BALANCE"].sum())
            purchases_sum = float(group["PURCHASES"].sum())
            cash_sum = float(group["CASH_ADVANCE"].sum())
            valid_pay = group["PaymentRatio"].dropna()
            under_min = float((valid_pay < 1).mean() * 100.0) if len(valid_pay) else np.nan
            rows.append(
                {
                    "Phân khúc": GROUPS[c_idx] if c_idx < len(GROUPS) else f"C{c_idx}",
                    "Số KH": len(group),
                    "Tỷ trọng KH (%)": len(group) * 100.0 / total_customers if total_customers else 0.0,
                    "Tổng chi tiêu": purchases_sum,
                    "Tỷ trọng chi tiêu (%)": purchases_sum * 100.0 / total_purchases if total_purchases else 0.0,
                    "Tổng dư nợ": balance_sum,
                    "Tỷ trọng dư nợ (%)": balance_sum * 100.0 / total_balance if total_balance else 0.0,
                    "Tổng ứng tiền": cash_sum,
                    "Sử dụng hạn mức (%)": balance_sum * 100.0 / limit_sum if limit_sum > 0 else np.nan,
                    "TT < tối thiểu (%)": under_min,
                }
            )
        valid_all_pay = data["PaymentRatio"].dropna()
        rows.append(
            {
                "Phân khúc": "Tổng danh mục",
                "Số KH": total_customers,
                "Tỷ trọng KH (%)": 100.0 if total_customers else 0.0,
                "Tổng chi tiêu": total_purchases,
                "Tỷ trọng chi tiêu (%)": 100.0 if total_purchases else 0.0,
                "Tổng dư nợ": total_balance,
                "Tỷ trọng dư nợ (%)": 100.0 if total_balance else 0.0,
                "Tổng ứng tiền": total_cash,
                "Sử dụng hạn mức (%)": total_balance * 100.0 / total_limit if total_limit > 0 else np.nan,
                "TT < tối thiểu (%)": float((valid_all_pay < 1).mean() * 100.0) if len(valid_all_pay) else np.nan,
            }
        )
        return pd.DataFrame(rows)


class TransitionAnalyzer:
    """Analyze transition rates and median feature shifts for each cluster flow."""

    @staticmethod
    def rates(matrix: pd.DataFrame) -> pd.DataFrame:
        return matrix.div(matrix.sum(axis=1).replace(0, np.nan), axis=0) * 100

    @staticmethod
    def flows(
        before: pd.DataFrame,
        after: pd.DataFrame,
        reference_data: pd.DataFrame | None = None,
    ) -> pd.DataFrame:
        old = BehaviorMetrics.compute(before)
        new = BehaviorMetrics.compute(after)
        common = new.index.intersection(old.index)
        delta = new.loc[common, FEATURES] - old.loc[common, FEATURES]
        baseline = reference() if reference_data is None else reference_data
        scale = baseline[FEATURES].std().replace(0, np.nan)
        groups = delta.groupby(
            [
                old.loc[common, "Cluster"].rename("A"),
                new.loc[common, "Cluster"].rename("B"),
            ]
        )
        medians = groups.median()
        counts = groups.size()
        medians.insert(0, "Số KH", counts)
        medians.insert(1, "Tỷ lệ hàng (%)", counts / counts.groupby(level=0).transform("sum") * 100)
        top: list[str] = []
        for _, row in medians[FEATURES].iterrows():
            impact = (row / scale).abs().dropna()
            top.append(", ".join(f"{name} {row[name]:+.3g}" for name in impact[impact > 0].nlargest(3).index))
        medians.insert(2, "Thay đổi nổi bật", top)
        return medians.reset_index()


class InsightGenerator:
    """Generate plain-language change summaries for a single customer row."""

    @staticmethod
    def describe(row: pd.Series) -> str:
        messages: list[str] = []
        for field, label in zip(
            METRICS,
            ["Dư nợ", "Chi tiêu", "Hạn mức", "Thanh toán", "Ứng tiền"],
            strict=True,
        ):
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

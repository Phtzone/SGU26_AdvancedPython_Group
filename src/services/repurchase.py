"""Single-period repurchase screening shared by the notebook and UI."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

import pandas as pd

from src.services.behavior import GROUPS
from src.services.campaigns import RecommendationEngine


def selection_steps(
    frame: pd.DataFrame,
    frequency: float = 0.20,
    utilization: float = 0.80,
) -> pd.DataFrame:
    """Evaluate the first five behavioral screening conditions."""
    return pd.DataFrame(
        {
            "Mua đúng một lần, giá trị dương": frame.PURCHASES_TRX.eq(1) & frame.PURCHASES.gt(0),
            f"Tần suất mua trên 0 và dưới {frequency:.0%}": frame.PURCHASES_FREQUENCY.between(
                0, frequency, inclusive="neither"
            ),
            "Tính được cả hai tỷ lệ": frame.PaymentRatio.notna() & frame.Utilization.notna(),
            "Thanh toán đạt mức tối thiểu": frame.PaymentRatio.ge(1),
            f"Dư nợ tối đa {utilization:.0%} hạn mức": frame.Utilization.le(utilization),
        }
    ).fillna(False)


@dataclass
class Screening:
    """Structured result of the 7-step repurchase screening funnel."""

    data: pd.DataFrame
    checks: pd.DataFrame
    priority: pd.Series
    difference: pd.Series

    @property
    def funnel(self) -> pd.DataFrame:
        remaining = self.checks.cummin(axis=1).sum().astype(int)
        return pd.DataFrame(
            {
                "Còn lại": remaining,
                "Loại ở bước này": remaining.shift(fill_value=len(self.data)) - remaining,
            }
        )

    @property
    def candidates(self) -> pd.DataFrame:
        return self.data.loc[self.checks.all(axis=1)]

    def evidence(self, ids: pd.Index | Sequence[Hashable]) -> pd.DataFrame:
        rows = self.data.loc[ids]
        return pd.DataFrame(
            {
                "Phân khúc": rows.Cluster.map(dict(enumerate(GROUPS))),
                "Số lần mua": rows.PURCHASES_TRX,
                "Giá trị mua": rows.PURCHASES,
                "Tần suất (%)": rows.PURCHASES_FREQUENCY * 100,
                "Thanh toán / tối thiểu (%)": rows.PaymentRatio * 100,
                "Dư nợ / hạn mức (%)": rows.Utilization * 100,
                "Sai lệch tổng mua": self.difference.loc[ids],
                "Ưu tiên V0": self.priority.loc[ids],
            }
        ).reset_index()

    def tables(self) -> dict[str, pd.DataFrame]:
        return {
            "Mua lại": self.evidence(self.candidates.index),
            "Các bước chọn": self.funnel.rename_axis("Điều kiện").reset_index(),
        }


def screen(
    data: pd.DataFrame,
    engine: RecommendationEngine | None = None,
) -> Screening:
    """Screen a single-period BehaviorMetrics DataFrame indexed by customer ID."""
    if not data.index.is_unique:
        raise ValueError("Mã khách hàng phải duy nhất")
    checks = selection_steps(data)
    # Round off floating-point noise when comparing amounts at the one-cent boundary.
    difference = (data.PURCHASES - data.ONEOFF_PURCHASES - data.INSTALLMENTS_PURCHASES).abs().round(10)
    checks["Tổng mua khớp trong mức 0,01"] = difference.le(0.01).fillna(False)
    active_engine = RecommendationEngine() if engine is None else engine
    matches = active_engine.recommend(data)
    priority = matches.loc[matches["Ưu tiên"]].set_index("CUST_ID")["Luật"]
    priority = priority.reindex(data.index).fillna("Chưa có ưu tiên")
    checks["Tách khách ưu tiên trả góp"] = priority.ne("R05")
    return Screening(data, checks, priority, difference)

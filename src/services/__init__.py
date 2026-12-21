"""Core segmentation, period comparison, and customer history services."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.models import (
    METRICS,
    MODEL,
    Analysis,
    ComparisonError,
    CustomerStatus,
    Quality,
    ValidationError,
)
from src.models.segmentation_model import SegmentationModel
from src.repositories import AnalysisRepository
from src.utils import timed


class AnalysisService:
    """Run packaged K-Means segmentation model and tag results with SHA-256 version."""

    def __init__(self, path: Path = MODEL) -> None:
        self.version: str = hashlib.sha256(path.read_bytes()).hexdigest()
        self.model: SegmentationModel = SegmentationModel.load(str(path))

    @timed
    def analyze(self, name: str, period: str, data: pd.DataFrame, quality: Quality) -> Analysis:
        if not name.strip():
            raise ValidationError("Hãy nhập tên lần phân tích.")
        if self.model.k < 2:
            raise ValidationError("Ứng dụng cần mô hình K-Means có ít nhất 2 cụm.")
        rows = data.copy()
        rows["Cluster"] = self.model.predict(data).astype(int)
        rows["Persona"] = rows.Cluster.map(self.model.get_cluster_names())
        return Analysis(name.strip(), period, self.version, rows, quality, n_clusters=self.model.k)


@dataclass
class Comparison:
    """Comparison metrics, transition matrix, and customer-level deltas between two periods."""

    shares: pd.DataFrame
    matrix: pd.DataFrame
    customers: pd.DataFrame

    @property
    def switch_rate(self) -> float | None:
        common = int(self.matrix.values.sum())
        if common:
            switched = int(self.customers.Status.eq(CustomerStatus.SWITCHED).sum())
            return 100.0 * switched / common
        return None


class ComparisonService:
    """Compare two segmentation runs produced by the same model version."""

    @staticmethod
    @timed
    def compare(before: Analysis, after: Analysis) -> Comparison:
        if before.version != after.version:
            raise ComparisonError("Chọn hai kỳ có cùng phiên bản mô hình.")
        n_clusters = max(before.n_clusters, after.n_clusters)
        shares = before.summary()[["Cluster", "Percent"]].rename(columns={"Percent": "A (%)"})
        shares["B (%)"] = after.summary().Percent
        shares["Δ điểm %"] = shares["B (%)"] - shares["A (%)"]
        columns = ["CUST_ID", "Cluster", *METRICS]
        pairs = before.rows[columns].merge(
            after.rows[columns],
            how="outer",
            on="CUST_ID",
            suffixes=("_A", "_B"),
            validate="one_to_one",
        )
        pairs["Status"] = CustomerStatus.RETAINED.value
        pairs.loc[pairs.Cluster_A != pairs.Cluster_B, "Status"] = CustomerStatus.SWITCHED.value
        pairs.loc[pairs.Cluster_A.isna(), "Status"] = CustomerStatus.NEW.value
        pairs.loc[pairs.Cluster_B.isna(), "Status"] = CustomerStatus.ABSENT.value
        for metric in METRICS:
            pairs["Δ " + metric] = pairs[metric + "_B"] - pairs[metric + "_A"]
        common = pairs.dropna(subset=["Cluster_A", "Cluster_B"])
        matrix = pd.crosstab(common.Cluster_A, common.Cluster_B).reindex(
            index=range(n_clusters), columns=range(n_clusters), fill_value=0
        )
        return Comparison(shares, matrix, pairs)


class CustomerService:
    """Query individual customer history and compare against segment averages."""

    def __init__(self, repository: AnalysisRepository) -> None:
        self.repository = repository

    def history(self, customer: str) -> pd.DataFrame:
        return self.repository.customer(customer.strip())

    @staticmethod
    def profile(row: pd.Series) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "Khách hàng": row[METRICS].astype(float),
                "Trung bình nhóm": pd.Series(row.means),
            }
        )


__all__ = [
    "AnalysisService",
    "Comparison",
    "ComparisonService",
    "CustomerService",
]

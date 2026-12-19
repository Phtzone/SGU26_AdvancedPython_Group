from dataclasses import dataclass
import hashlib

import pandas as pd

from src.models import Analysis, ComparisonError, METRICS, MODEL, Quality, ValidationError
from src.models.segmentation_model import SegmentationModel
from src.repositories import SQLiteAnalysisRepository
from src.utils import timed


class AnalysisService:
    def __init__(self, path=MODEL):
        self.version = hashlib.sha256(path.read_bytes()).hexdigest()
        self.model = SegmentationModel.load(str(path))

    @timed
    def analyze(self, name: str, period: str, data: pd.DataFrame, quality: Quality) -> Analysis:
        if not name.strip():
            raise ValidationError("Hãy nhập tên lần phân tích.")
        if self.model.k != 4:
            raise ValidationError("Ứng dụng cần mô hình K-Means có 4 cụm.")
        rows = data.copy()
        rows["Cluster"] = self.model.predict(data).astype(int)
        rows["Persona"] = rows.Cluster.map(self.model.get_cluster_names())
        return Analysis(name.strip(), period, self.version, rows, quality)


@dataclass
class Comparison:
    shares: pd.DataFrame
    matrix: pd.DataFrame
    customers: pd.DataFrame

    @property
    def switch_rate(self):
        common = self.matrix.values.sum()
        if common:
            return 100 * self.customers.Status.eq("Chuyển nhóm").sum() / common
        return None


class ComparisonService:
    @staticmethod
    @timed
    def compare(before: Analysis, after: Analysis) -> Comparison:
        if before.version != after.version:
            raise ComparisonError("Chọn hai kỳ có cùng phiên bản mô hình.")
        shares = before.summary()[["Cluster", "Percent"]].rename(columns={"Percent": "A (%)"})
        shares["B (%)"] = after.summary().Percent
        shares["Δ điểm %"] = shares["B (%)"] - shares["A (%)"]
        columns = ["CUST_ID", "Cluster", *METRICS]
        pairs = before.rows[columns].merge(after.rows[columns], how="outer", on="CUST_ID",
                                           suffixes=("_A", "_B"), validate="one_to_one")
        pairs["Status"] = "Giữ nhóm"
        pairs.loc[pairs.Cluster_A != pairs.Cluster_B, "Status"] = "Chuyển nhóm"
        pairs.loc[pairs.Cluster_A.isna(), "Status"] = "Mới"
        pairs.loc[pairs.Cluster_B.isna(), "Status"] = "Vắng ở kỳ sau"
        for metric in METRICS:
            pairs["Δ " + metric] = pairs[metric + "_B"] - pairs[metric + "_A"]
        common = pairs.dropna(subset=["Cluster_A", "Cluster_B"])
        matrix = pd.crosstab(common.Cluster_A, common.Cluster_B).reindex(
            index=range(4), columns=range(4), fill_value=0)
        return Comparison(shares, matrix, pairs)


class CustomerService:
    def __init__(self, repository: SQLiteAnalysisRepository):
        self.repository = repository

    def history(self, customer: str) -> pd.DataFrame:
        return self.repository.customer(customer.strip())

    @staticmethod
    def profile(row: pd.Series) -> pd.DataFrame:
        return pd.DataFrame({"Khách hàng": row[METRICS].astype(float),
                             "Trung bình nhóm": pd.Series(row.means)})


def marketing(persona):
    for keyword, message in {
        "VIP": "Ưu tiên chương trình tích điểm và chăm sóc khách hàng thân thiết.",
        "Cash-Advance": "Gửi thông báo chi phí ứng tiền và nhắc lịch thanh toán.",
        "Installment": "Giới thiệu ưu đãi trả góp tại các đối tác mua sắm.",
    }.items():
        if keyword in persona:
            return message
    return "Gợi ý ưu đãi thanh toán định kỳ và tích điểm."

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "artifacts/credit_segmentation_k4.joblib"
SAMPLE = ROOT / "data/raw/CC GENERAL.csv"
METRICS = ["BALANCE", "PURCHASES", "CREDIT_LIMIT", "PAYMENTS", "CASH_ADVANCE"]


class ValidationError(ValueError):
    """Dữ liệu đầu vào không hợp lệ."""


class ComparisonError(ValueError):
    """Hai lần phân tích không tương thích."""


@dataclass
class Quality:
    missing: int
    duplicates: int
    warnings: list[str]
    source: str = "Chưa ghi nhận nguồn"


@dataclass
class Analysis:
    name: str
    period: str
    version: str
    rows: pd.DataFrame
    quality: Quality

    def summary(self):
        groups = self.rows.groupby("Cluster")
        result = groups[METRICS].mean().reindex(range(4))
        result["Count"] = groups.size().reindex(range(4), fill_value=0)
        result["Percent"] = result.Count * 100 / len(self.rows)
        return result.reset_index()

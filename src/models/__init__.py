"""Core domain models, constants, and exception hierarchy."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.models.enums import CustomerStatus, ExportFormat

ROOT: Path = Path(__file__).resolve().parents[2]
MODEL: Path = ROOT / "artifacts/credit_segmentation_k4.joblib"
SAMPLE: Path = ROOT / "data/raw/CC GENERAL.csv"
METRICS: list[str] = ["BALANCE", "PURCHASES", "CREDIT_LIMIT", "PAYMENTS", "CASH_ADVANCE"]


class CreditSegError(Exception):
    """Base exception for all domain errors in CreditSeg Analytics."""


class ValidationError(CreditSegError, ValueError):
    """Input dataset failed structural or domain validation."""


class ComparisonError(CreditSegError, ValueError):
    """Two analysis runs are incompatible for comparison."""


class RepositoryError(CreditSegError):
    """Persistence-layer failure."""


class RunNotFoundError(RepositoryError, LookupError):
    """Requested analysis run does not exist or has been deleted."""


@dataclass
class Quality:
    """Data-quality summary collected during CSV ingestion."""

    missing: int
    duplicates: int
    warnings: list[str]
    source: str = "Chưa ghi nhận nguồn"


@dataclass
class Analysis:
    """Result of running customer segmentation on a single period."""

    name: str
    period: str
    version: str
    rows: pd.DataFrame
    quality: Quality
    n_clusters: int = 4

    def summary(self) -> pd.DataFrame:
        groups = self.rows.groupby("Cluster")
        result = groups[METRICS].mean().reindex(range(self.n_clusters))
        result["Count"] = groups.size().reindex(range(self.n_clusters), fill_value=0)
        result["Percent"] = result.Count * 100 / len(self.rows)
        return result.reset_index()


__all__ = [
    "Analysis",
    "ComparisonError",
    "CreditSegError",
    "CustomerStatus",
    "ExportFormat",
    "METRICS",
    "MODEL",
    "Quality",
    "ROOT",
    "RepositoryError",
    "RunNotFoundError",
    "SAMPLE",
    "ValidationError",
]

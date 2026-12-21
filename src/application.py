"""Application facade coordinating validation, segmentation, persistence, and export."""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

from src.exporters import ExporterFactory
from src.models import Analysis, ExportFormat, Quality
from src.repositories import AnalysisRepository, SQLiteAnalysisRepository
from src.services import AnalysisService, Comparison, ComparisonService, CustomerService
from src.services.behavior import BehaviorMetrics
from src.services.campaigns import RecommendationEngine
from src.services.repurchase import Screening, screen
from src.validators import DataValidator


class CreditSegApplication:
    """High-level facade with dependency injection decoupling UI/CLI from core services."""

    def __init__(
        self,
        repository: AnalysisRepository | None = None,
        validator: DataValidator | None = None,
        analysis_service: AnalysisService | None = None,
    ) -> None:
        self.repository: AnalysisRepository = (
            SQLiteAnalysisRepository() if repository is None else repository
        )
        self.validator: DataValidator = DataValidator() if validator is None else validator
        self._analysis_service: AnalysisService | None = analysis_service
        self.customers = CustomerService(self.repository)

    @property
    def analysis_service(self) -> AnalysisService:
        if self._analysis_service is None:
            self._analysis_service = AnalysisService()
        return self._analysis_service

    def validate_csv(self, content: bytes) -> tuple[pd.DataFrame, Quality]:
        """Parse and validate raw UTF-8 CSV bytes."""
        return self.validator.read(content)

    def analyze_csv(
        self,
        content: bytes,
        name: str,
        period: str,
        source: str = "CSV tải lên",
    ) -> Analysis:
        """Validate raw CSV bytes and execute K-Means segmentation."""
        frame, quality = self.validate_csv(content)
        quality.source = source
        return self.analysis_service.analyze(name, period, frame, quality)

    def save_run(self, analysis: Analysis) -> int:
        """Persist an Analysis run and return its identifier."""
        return self.repository.save(analysis)

    def compare_runs(self, before_id: int, after_id: int) -> tuple[Analysis, Analysis, Comparison]:
        """Load two persisted runs and compute their transition comparison."""
        before = self.repository.load(before_id)
        after = self.repository.load(after_id)
        return before, after, ComparisonService.compare(before, after)

    def screen_repurchase(
        self,
        rows: pd.DataFrame,
        engine: RecommendationEngine | None = None,
    ) -> Screening:
        """Run the 7-step repurchase screening pipeline on a single period."""
        return screen(BehaviorMetrics.compute(rows), engine=engine)

    @staticmethod
    def export_report(tables: Mapping[str, pd.DataFrame], fmt: ExportFormat | str) -> bytes:
        """Export one or more tables into the requested format via ExporterFactory."""
        return ExporterFactory.create(fmt).export(tables)

"""Report exporters (CSV, Excel), ExporterFactory, and table builders."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from io import BytesIO
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from src.models import Analysis, CustomerStatus, ExportFormat
from src.services import Comparison
from src.services.behavior import GROUPS, TransitionAnalyzer


class ReportExporter(ABC):
    """Abstract exporter producing binary payload for a dictionary of DataFrames."""

    @abstractmethod
    def export(self, tables: Mapping[str, pd.DataFrame]) -> bytes: ...


class CSVExporter(ReportExporter):
    """Export the primary table as UTF-8 with BOM CSV bytes."""

    def export(self, tables: Mapping[str, pd.DataFrame]) -> bytes:
        return next(iter(tables.values())).to_csv(index=False).encode("utf-8-sig")


class ExcelExporter(ReportExporter):
    """Export all tables into a multi-sheet write-only Excel workbook."""

    @staticmethod
    def cell(sheet: Any, value: Any) -> Any:
        if pd.isna(value):
            return None
        if isinstance(value, str):
            cell = WriteOnlyCell(sheet, value=value)
            cell.data_type = "s"
            return cell
        return value

    def export(self, tables: Mapping[str, pd.DataFrame]) -> bytes:
        output = BytesIO()
        workbook = Workbook(write_only=True)
        for name, frame in tables.items():
            sheet = workbook.create_sheet(name)
            sheet.freeze_panes = "B2"
            sheet.append([str(column) for column in frame.columns])
            for row in frame.itertuples(index=False, name=None):
                sheet.append([self.cell(sheet, value) for value in row])
        workbook.save(output)
        return output.getvalue()


class ExporterFactory:
    """Factory resolving a concrete ReportExporter for a requested ExportFormat."""

    _REGISTRY: dict[ExportFormat, type[ReportExporter]] = {
        ExportFormat.CSV: CSVExporter,
        ExportFormat.EXCEL: ExcelExporter,
    }

    @classmethod
    def create(cls, fmt: ExportFormat | str) -> ReportExporter:
        try:
            key = ExportFormat(fmt)
        except ValueError as error:
            raise ValueError(f"Định dạng xuất không hỗ trợ: {fmt}") from error
        return cls._REGISTRY[key]()


def analysis_tables(result: Analysis) -> dict[str, pd.DataFrame]:
    """Assemble standard export tables for a single segmentation run."""
    quality = result.quality
    report = pd.DataFrame(
        [
            {
                "Tên": result.name,
                "Kỳ": result.period,
                "Nguồn": quality.source,
                "Mô hình": result.version,
                "Ô trống": quality.missing,
                "Mã trùng": quality.duplicates,
                "Cảnh báo": " | ".join(quality.warnings),
            }
        ]
    )
    rows = result.rows.assign(Persona=result.rows.Cluster.map(dict(enumerate(GROUPS))))
    return {"Phân khúc": rows, "Thống kê": result.summary(), "Chất lượng": report}


def comparison_tables(
    before: Analysis,
    after: Analysis,
    comparison: Comparison,
) -> dict[str, pd.DataFrame]:
    """Assemble comprehensive multi-sheet comparison tables for two periods."""
    pairs = comparison.customers
    return {
        "Đối chiếu": pairs,
        "Chuyển nhóm": pairs[pairs.Status == CustomerStatus.SWITCHED],
        "Tỷ trọng": comparison.shares.assign(Nhóm=GROUPS[: len(comparison.shares)]),
        "Ma trận": comparison.matrix.reset_index(),
        "Tỷ lệ hàng": TransitionAnalyzer.rates(comparison.matrix).reset_index(),
        "Luồng chuyển": TransitionAnalyzer.flows(before.rows, after.rows),
        **{name + " A": data for name, data in analysis_tables(before).items()},
        **{name + " B": data for name, data in analysis_tables(after).items()},
    }


__all__ = [
    "CSVExporter",
    "ExcelExporter",
    "ExporterFactory",
    "ReportExporter",
    "analysis_tables",
    "comparison_tables",
]

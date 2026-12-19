from abc import ABC, abstractmethod
from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell


class ReportExporter(ABC):
    @abstractmethod
    def export(self, tables: dict[str, pd.DataFrame]) -> bytes: ...


class CSVExporter(ReportExporter):
    def export(self, tables):
        return next(iter(tables.values())).to_csv(index=False).encode("utf-8-sig")


class ExcelExporter(ReportExporter):
    @staticmethod
    def cell(sheet, value):
        if pd.isna(value):
            return None
        if isinstance(value, str):
            cell = WriteOnlyCell(sheet, value=value)
            cell.data_type = "s"
            return cell
        return value

    def export(self, tables):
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

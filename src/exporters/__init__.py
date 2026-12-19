from abc import ABC, abstractmethod
from io import BytesIO

import pandas as pd


class ReportExporter(ABC):
    @abstractmethod
    def export(self, tables: dict[str, pd.DataFrame]) -> bytes: ...


class CSVExporter(ReportExporter):
    def export(self, tables):
        return next(iter(tables.values())).to_csv(index=False).encode("utf-8-sig")


class ExcelExporter(ReportExporter):
    def export(self, tables):
        output = BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            for name, frame in tables.items():
                frame.to_excel(writer, sheet_name=name, index=False, freeze_panes=(1, 1))
                for row in writer.sheets[name].iter_rows():
                    for cell in row:
                        if cell.data_type == "f":
                            cell.data_type = "s"
        return output.getvalue()

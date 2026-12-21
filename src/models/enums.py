"""Domain enumerations replacing scattered magic strings."""

from enum import StrEnum


class CustomerStatus(StrEnum):
    """Transition state of a customer between two consecutive analysis periods."""

    RETAINED = "Giữ nhóm"
    SWITCHED = "Chuyển nhóm"
    NEW = "Mới"
    ABSENT = "Vắng ở kỳ sau"


class ExportFormat(StrEnum):
    """Supported report export formats."""

    CSV = "csv"
    EXCEL = "xlsx"

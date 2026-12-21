"""CSV schema and domain validation for credit card customer snapshots."""

from __future__ import annotations

import csv
import io

import numpy as np
import pandas as pd

from src.models import Quality, ValidationError

COLUMNS: list[str] = """CUST_ID BALANCE BALANCE_FREQUENCY PURCHASES ONEOFF_PURCHASES
INSTALLMENTS_PURCHASES CASH_ADVANCE PURCHASES_FREQUENCY ONEOFF_PURCHASES_FREQUENCY
PURCHASES_INSTALLMENTS_FREQUENCY CASH_ADVANCE_FREQUENCY CASH_ADVANCE_TRX PURCHASES_TRX
CREDIT_LIMIT PAYMENTS MINIMUM_PAYMENTS PRC_FULL_PAYMENT TENURE""".split()


class DataValidator:
    """Validate raw UTF-8 CSV bytes against the 18-column credit card schema."""

    def read(self, content: bytes) -> tuple[pd.DataFrame, Quality]:
        try:
            reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
            header = next(reader, [])
            rows: list[list[str]] = []
            for row in reader:
                if not row:
                    continue
                if len(row) != len(header):
                    raise ValidationError(f"Dòng {reader.line_num} có số cột khác tiêu đề.")
                rows.append(row)
            frame = pd.DataFrame(rows, columns=header)
        except (csv.Error, UnicodeError) as error:
            raise ValidationError("Cần tệp CSV UTF-8 có tiêu đề và dữ liệu.") from error
        if frame.empty:
            raise ValidationError("Tệp không có khách hàng.")
        if frame.columns.has_duplicates:
            raise ValidationError("Tiêu đề chứa cột trùng tên.")
        if set(frame.columns) != set(COLUMNS):
            missing = sorted(set(COLUMNS) - set(frame.columns))
            extra = sorted(set(frame.columns) - set(COLUMNS))
            raise ValidationError(f"Sai cấu trúc 18 cột. Thiếu {missing}, thừa {extra}.")
        frame = frame[COLUMNS].copy()
        ids = frame["CUST_ID"].str.strip()
        duplicates = int(ids.duplicated().sum())
        if ids.eq("").any() or duplicates:
            raise ValidationError(f"CUST_ID có {ids.eq('').sum()} mã trống, {duplicates} mã trùng.")
        frame["CUST_ID"] = ids
        warnings: list[str] = []
        for column in COLUMNS[1:]:
            raw = frame[column].str.strip()
            values = pd.to_numeric(raw, errors="coerce")
            invalid = ~np.isfinite(values) | (values < 0)
            if column in ("CREDIT_LIMIT", "MINIMUM_PAYMENTS"):
                invalid &= raw.ne("")
            if column in ("TENURE", "PURCHASES_TRX", "CASH_ADVANCE_TRX"):
                invalid |= values.mod(1).ne(0)
            if column == "TENURE":
                invalid |= values.eq(0)
            if column.endswith("FREQUENCY") or column == "PRC_FULL_PAYMENT":
                if column == "CASH_ADVANCE_FREQUENCY":
                    # The reference data includes values up to 1.5.
                    if values.gt(1).any():
                        warnings.append(f"{values.gt(1).sum()} dòng có {column} > 1, cần rà soát.")
                else:
                    invalid |= values.gt(1)
            if invalid.any():
                first_bad = int(invalid.idxmax()) + 2
                raise ValidationError(f"{column} sai kiểu hoặc ngoài miền tại dòng {first_bad}.")
            frame[column] = values
        over = int((frame.BALANCE > frame.CREDIT_LIMIT).sum())
        if over:
            warnings.append(f"{over} dòng có dư nợ vượt hạn mức.")
        return frame, Quality(int(frame.isna().sum().sum()), duplicates, warnings)

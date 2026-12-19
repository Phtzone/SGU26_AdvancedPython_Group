import pandas as pd
import streamlit as st

from src.services import ComparisonService
from src.services.campaigns import campaign_data, periods, strategy_tables
from src.ui import comparison_tables, downloads, formulas, repository, rule_selector, select_run, tables_for

st.title("Trung tâm báo cáo")
db = repository()
run_id = select_run(db.list_runs())
current, previous, oldest = periods(db, run_id)
version, thresholds = rule_selector(db)
formulas()
st.caption("Báo cáo dùng lần lưu gần nhất mỗi tháng, cùng phiên bản mô hình. "
           "CSV chứa bảng đang chọn. Excel gồm tất cả các bảng bên dưới.")
context = [run for run in (oldest, previous, current) if run is not None]
tables = tables_for(current)
tables["Các kỳ sử dụng"] = pd.DataFrame([{"Kỳ": run.period, "Tên": run.name, "Nguồn": run.quality.source,
                                          "Mô hình": run.version} for run in context])
tables.update(strategy_tables(campaign_data(current, previous, oldest), version, thresholds))
if previous:
    comparison = ComparisonService.compare(previous, current)
    for name, frame in comparison_tables(previous, current, comparison).items():
        if not name.endswith(" B"):
            tables[name] = frame
sheet = st.selectbox("Bảng dữ liệu", list(tables))
st.dataframe(tables[sheet], hide_index=True, use_container_width=True)
downloads({sheet: tables[sheet], **tables}, f"report_{run_id}_v{version}")

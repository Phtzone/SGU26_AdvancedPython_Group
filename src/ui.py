import os

import pandas as pd
import plotly.express as px
import streamlit as st

from src.exporters import CSVExporter, ExcelExporter
from src.models import Analysis, METRICS, ROOT
from src.repositories import SQLiteAnalysisRepository
from src.services import marketing

COLORS = ["#007E77", "#3869B1", "#E08335", "#9958AF"]
GROUPS = ["Chi tiêu cao", "Thường xuyên", "Ứng tiền mặt", "Trả góp"]


def repository():
    return SQLiteAnalysisRepository(os.getenv("CREDITSEG_DB", ROOT / "database/analytics.db"))


def select_run(runs, label="Kỳ phân tích"):
    if not runs:
        st.info("Hãy lưu một kỳ ở trang Phân tích mới để xem kết quả tại đây.")
        st.stop()
    options = {r["id"]: f"{r['period']} · {r['name']} (#{r['id']})" for r in runs}
    return st.selectbox(label, list(options), format_func=options.get)


def downloads(tables, key):
    first, second = st.columns([1, 3])
    first.download_button("Tải CSV", CSVExporter().export(tables), f"{key}.csv", "text/csv")
    if second.button("Tạo báo cáo Excel", key="excel_" + key):
        with st.spinner("Đang tạo các trang báo cáo…"):
            report = ExcelExporter().export(tables)
        second.download_button("Tải Excel", report, f"{key}.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def tables_for(result: Analysis):
    quality = result.quality
    report = pd.DataFrame([{"Tên": result.name, "Kỳ": result.period, "Mô hình": result.version,
                            "Ô trống": quality.missing, "Mã trùng": quality.duplicates,
                            "Cảnh báo": " | ".join(quality.warnings)}])
    return {"Phân khúc": result.rows, "Thống kê": result.summary(), "Chất lượng": report}


def comparison_tables(before, after, comparison):
    pairs = comparison.customers
    return {
        "Đối chiếu": pairs,
        "Chuyển nhóm": pairs[pairs.Status == "Chuyển nhóm"],
        "Tỷ trọng": comparison.shares.assign(Nhóm=GROUPS),
        "Ma trận": comparison.matrix.reset_index(),
        **{name + " A": data for name, data in tables_for(before).items()},
        **{name + " B": data for name, data in tables_for(after).items()},
    }


def results(result: Analysis):
    st.subheader(f"{result.period} · {result.name}")
    st.caption(f"{len(result.rows):,} khách hàng · K-Means · Phiên bản {result.version[:12]}")
    summary = result.summary()
    summary["Nhóm"] = GROUPS
    left, right = st.columns([2, 3])
    donut = px.pie(summary, values="Count", names="Nhóm", hole=.62,
                   color="Nhóm", color_discrete_map=dict(zip(GROUPS, COLORS)))
    donut.update_layout(height=330, margin=dict(t=10, b=10), legend_orientation="h")
    left.plotly_chart(donut, use_container_width=True)
    metric = right.selectbox("Trung bình theo phân khúc", METRICS)
    chart = px.bar(summary, x="Nhóm", y=metric, color="Nhóm",
                   color_discrete_sequence=COLORS, text_auto=".2f")
    chart.update_layout(showlegend=False, height=265, margin=dict(t=15,b=0))
    right.plotly_chart(chart, use_container_width=True)
    st.dataframe(summary.round(2), hide_index=True, use_container_width=True)
    with st.expander("So sánh chỉ số và gợi ý tiếp thị"):
        values = summary[METRICS]
        scaled = (values - values.min()) / (values.max() - values.min()).replace(0, 1)
        st.plotly_chart(px.imshow(scaled.to_numpy(), x=METRICS, y=GROUPS, color_continuous_scale="Teal",
                                  labels={"color": "Chuẩn hóa"}), use_container_width=True)
        for label, group in result.rows.groupby("Cluster"):
            st.write(f"**C{label} · {GROUPS[label]}**  {marketing(group.Persona.iloc[0])}")
    show = st.checkbox("Hiển thị tên phân khúc trong bảng và tệp tải về", value=True)
    tables = tables_for(result)
    if not show:
        tables["Phân khúc"] = result.rows.drop(columns="Persona")
    st.dataframe(tables["Phân khúc"], hide_index=True, use_container_width=True, height=280)
    downloads(tables, "creditseg")

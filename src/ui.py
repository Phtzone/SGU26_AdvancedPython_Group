import os

import pandas as pd
import plotly.express as px
import streamlit as st

from src.exporters import CSVExporter, ExcelExporter
from src.models import Analysis, METRICS, ROOT
from src.repositories import SQLiteAnalysisRepository
from src.services.behavior import GROUPS, WEIGHTS, RATIOS, TransitionAnalyzer
from src.services.campaigns import DEFAULTS, RULES, ThresholdRule

COLORS = ["#007E77", "#3869B1", "#E08335", "#9958AF"]


def rule_selector(db):
    versions = db.rule_versions()
    versions[0] = DEFAULTS
    selected = st.session_state.get("rule_id", next(iter(versions)))
    if "pending_rules" in st.session_state:
        selected = st.session_state.pop("pending_rules")
    if selected not in versions:
        selected = 0
    if st.session_state.get("rule_widget") != selected:
        st.session_state.rule_widget = selected
    version = st.selectbox("Phiên bản luật thử nghiệm", list(versions), key="rule_widget",
                           on_change=_remember_version,
                           format_func=lambda i: f"V{i}" if i else "V0 · Mặc định")
    st.session_state.rule_id = version
    return version, versions[version]


def _remember_version():
    st.session_state.rule_id = st.session_state.rule_widget


def rule_editor(db, version, settings):
    with st.expander("Điều chỉnh ngưỡng và lưu phiên bản"):
        st.caption("Đơn vị %. R01 dùng ngưỡng âm. R08 yêu cầu ba tháng liên tiếp.")
        with st.form(f"settings_{version}"):
            columns = st.columns(2)
            updated = {}
            for i, rule in enumerate(RULES):
                if isinstance(rule, ThresholdRule):
                    low, high = (-100, 0) if rule.code == "R01" else (0, 1000)
                    updated[rule.code] = columns[i % 2].number_input(
                        f"{rule.code} · {rule.reason} {rule.operator}", low, high, settings[rule.code])
            if st.form_submit_button("Lưu và áp dụng"):
                st.session_state.pending_rules = db.save_rules(updated)
                st.rerun()


def formulas():
    with st.expander("Công thức và trọng số thử nghiệm"):
        st.write("Điểm dùng thứ hạng phần trăm trên 8.950 hồ sơ mẫu. Các giá trị bằng nhau "
                 "dùng hạng giữa. Điểm thanh toán đảo chiều mức sử dụng hạn mức.")
        st.dataframe(pd.DataFrame(WEIGHTS).fillna(0), use_container_width=True)
        for name, (a, b) in RATIOS.items():
            st.write(f"{name} = {a} / {b}")
        st.caption("Growth = (kỳ sau − kỳ trước) / kỳ trước. Thiếu thành phần hoặc mẫu số bằng 0 "
                   "thì để trống. Các điểm mô tả hành vi, chưa được kiểm định để dự báo.")


def repository():
    return SQLiteAnalysisRepository(os.getenv("CREDITSEG_DB", ROOT / "database/analytics.db"))


def select_run(runs, label="Kỳ phân tích", default_id=None):
    if not runs:
        st.info("Hãy lưu một kỳ ở trang Phân tích mới để xem kết quả tại đây.")
        st.stop()
    options = {r["id"]: f"{r['period']} · {r['name']} (#{r['id']})" for r in runs}
    ids = list(options)
    return st.selectbox(label, ids, index=ids.index(default_id) if default_id in ids else 0,
                        format_func=options.get)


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
    report = pd.DataFrame([{"Tên": result.name, "Kỳ": result.period, "Nguồn": quality.source, "Mô hình": result.version,
                            "Ô trống": quality.missing, "Mã trùng": quality.duplicates,
                            "Cảnh báo": " | ".join(quality.warnings)}])
    rows = result.rows.assign(Persona=result.rows.Cluster.map(dict(enumerate(GROUPS))))
    return {"Phân khúc": rows, "Thống kê": result.summary(), "Chất lượng": report}


def comparison_tables(before, after, comparison):
    pairs = comparison.customers
    return {
        "Đối chiếu": pairs,
        "Chuyển nhóm": pairs[pairs.Status == "Chuyển nhóm"],
        "Tỷ trọng": comparison.shares.assign(Nhóm=GROUPS),
        "Ma trận": comparison.matrix.reset_index(),
        "Tỷ lệ hàng": TransitionAnalyzer.rates(comparison.matrix).reset_index(),
        "Luồng chuyển": TransitionAnalyzer.flows(before.rows, after.rows),
        **{name + " A": data for name, data in tables_for(before).items()},
        **{name + " B": data for name, data in tables_for(after).items()},
    }


def results(result: Analysis):
    st.subheader(f"{result.period} · {result.name}")
    st.caption(f"{result.quality.source} · {len(result.rows):,} khách hàng · K-Means · Phiên bản {result.version[:12]}")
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
        st.caption("Lưu kỳ phân tích rồi mở Chiến lược Marketing để xem đề xuất theo từng mã.")
    show = st.checkbox("Hiển thị tên phân khúc trong bảng và tệp tải về", value=True)
    tables = tables_for(result)
    if not show:
        tables["Phân khúc"] = result.rows.drop(columns="Persona")
    st.dataframe(tables["Phân khúc"], hide_index=True, use_container_width=True, height=280)
    downloads(tables, "creditseg")

"""Reusable Streamlit UI components and chart helpers."""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from src.exporters import ExporterFactory, analysis_tables, comparison_tables
from src.models import METRICS, ROOT, Analysis, ExportFormat
from src.repositories import AnalysisRepository, SQLiteAnalysisRepository
from src.services.behavior import GROUPS, RATIOS, WEIGHTS
from src.services.campaigns import DEFAULTS, RULES, ThresholdRule
from src.theme import SEGMENT_COLORS

COLORS: list[str] = SEGMENT_COLORS

# Re-export pure table builders for views
tables_for = analysis_tables


def rule_selector(db: AnalysisRepository) -> tuple[int, dict[str, int]]:
    versions = db.rule_versions()
    versions[0] = DEFAULTS
    selected = int(st.session_state.get("rule_id", next(iter(versions))))
    if "pending_rules" in st.session_state:
        selected = int(st.session_state.pop("pending_rules"))
    if selected not in versions:
        selected = 0
    if st.session_state.get("rule_widget") != selected:
        st.session_state.rule_widget = selected
    version = int(
        st.selectbox(
            "Phiên bản luật thử nghiệm",
            list(versions),
            key="rule_widget",
            on_change=_remember_version,
            format_func=lambda i: f"V{i}" if i else "V0 · Mặc định",
        )
    )
    st.session_state.rule_id = version
    return version, versions[version]


def _remember_version() -> None:
    st.session_state.rule_id = st.session_state.rule_widget


def rule_editor(db: AnalysisRepository, version: int, settings: Mapping[str, int]) -> None:
    with st.expander("Điều chỉnh ngưỡng và lưu phiên bản"):
        st.caption("Đơn vị %. R01 dùng ngưỡng âm. R08 yêu cầu ba tháng liên tiếp.")
        with st.form(f"settings_{version}"):
            columns = st.columns(2)
            updated: dict[str, int] = {}
            for i, rule in enumerate(RULES):
                if isinstance(rule, ThresholdRule):
                    low, high = (-100, 0) if rule.code == "R01" else (0, 1000)
                    updated[rule.code] = int(
                        columns[i % 2].number_input(
                            f"{rule.code} · {rule.reason} {rule.operator}",
                            low,
                            high,
                            settings[rule.code],
                        )
                    )
            if st.form_submit_button("Lưu và áp dụng"):
                st.session_state.pending_rules = db.save_rules(updated)
                st.rerun()


def formulas() -> None:
    with st.expander("Công thức và trọng số thử nghiệm"):
        st.write(
            "Điểm dùng thứ hạng phần trăm trên 8.950 hồ sơ mẫu. Các giá trị bằng nhau "
            "dùng hạng giữa. Điểm thanh toán đảo chiều mức sử dụng hạn mức."
        )
        st.dataframe(pd.DataFrame(WEIGHTS).fillna(0), use_container_width=True)
        for name, (a, b) in RATIOS.items():
            st.write(f"{name} = {a} / {b}")
        st.caption(
            "Growth = (kỳ sau − kỳ trước) / kỳ trước. Thiếu thành phần hoặc mẫu số bằng 0 "
            "thì để trống. Các điểm mô tả hành vi, chưa được kiểm định để dự báo."
        )


def repository() -> AnalysisRepository:
    return SQLiteAnalysisRepository(os.getenv("CREDITSEG_DB", str(ROOT / "database/analytics.db")))


def select_run(
    runs: Sequence[Mapping[str, Any]],
    label: str = "Kỳ phân tích",
    default_id: int | None = None,
) -> int:
    if not runs:
        st.info("Hãy lưu một kỳ ở trang Phân tích mới để xem kết quả tại đây.")
        st.stop()
    options = {int(r["id"]): f"{r['period']} · {r['name']} (#{r['id']})" for r in runs}
    ids = list(options)
    selected = st.selectbox(
        label,
        ids,
        index=ids.index(default_id) if default_id in ids else 0,
        format_func=lambda item: options[item],
    )
    return int(selected)


def downloads(tables: Mapping[str, pd.DataFrame], key: str) -> None:
    first, second = st.columns([1, 3])
    csv_bytes = ExporterFactory.create(ExportFormat.CSV).export(tables)
    first.download_button("Tải CSV", csv_bytes, f"{key}.csv", "text/csv")
    if second.button("Tạo báo cáo Excel", key="excel_" + key):
        with st.spinner("Đang tạo các trang báo cáo…"):
            report = ExporterFactory.create(ExportFormat.EXCEL).export(tables)
        second.download_button(
            "Tải Excel",
            report,
            f"{key}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


def results(result: Analysis) -> None:
    st.subheader(f"{result.period} · {result.name}")
    st.caption(
        f"{result.quality.source} · {len(result.rows):,} khách hàng · K-Means · Phiên bản {result.version[:12]}"
    )
    summary = result.summary()
    summary["Nhóm"] = GROUPS[: len(summary)]
    ordered = summary.sort_values("Count", ascending=True)
    left, right = st.columns([1.15, 1])
    dist = px.bar(
        ordered,
        x="Count",
        y="Nhóm",
        orientation="h",
        color="Nhóm",
        color_discrete_map=dict(zip(GROUPS, COLORS, strict=True)),
        text=[
            f"{int(c):,} KH ({p:.1f}%)"
            for c, p in zip(ordered["Count"], ordered["Percent"], strict=True)
        ],
    )
    max_count = max(float(ordered["Count"].max()), 1.0)
    dist.update_traces(textposition="outside", cliponaxis=False)
    dist.update_layout(
        title="Cơ cấu khách hàng theo phân khúc",
        showlegend=False,
        height=290,
        margin=dict(t=36, b=8, l=0, r=70),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(range=[0, max_count * 1.28], visible=False, fixedrange=True),
        yaxis=dict(title="", fixedrange=True),
    )
    left.plotly_chart(dist, use_container_width=True, config={"displayModeBar": False})
    metric = right.selectbox("Chỉ tiêu bình quân theo phân khúc", METRICS)
    metric_ordered = summary.sort_values(metric, ascending=True)
    chart = px.bar(
        metric_ordered,
        x=metric,
        y="Nhóm",
        orientation="h",
        color="Nhóm",
        color_discrete_map=dict(zip(GROUPS, COLORS, strict=True)),
        text_auto=",.1f",
    )
    max_metric = max(float(metric_ordered[metric].max()), 1.0)
    chart.update_traces(textposition="outside", cliponaxis=False)
    chart.update_layout(
        showlegend=False,
        height=230,
        margin=dict(t=10, b=8, l=0, r=55),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(range=[0, max_metric * 1.22], visible=False, fixedrange=True),
        yaxis=dict(title="", fixedrange=True),
    )
    right.plotly_chart(chart, use_container_width=True, config={"displayModeBar": False})
    st.dataframe(summary.round(2), hide_index=True, use_container_width=True)
    with st.expander("So sánh chỉ số và gợi ý tiếp thị"):
        values = summary[METRICS]
        scaled = (values - values.min()) / (values.max() - values.min()).replace(0, 1)
        st.plotly_chart(
            px.imshow(
                scaled.to_numpy(),
                x=METRICS,
                y=GROUPS[: len(summary)],
                color_continuous_scale="Teal",
                labels={"color": "Chuẩn hóa"},
            ),
            use_container_width=True,
        )
        st.caption("Lưu kỳ phân tích rồi mở trang Chiến dịch & Bộ luật hoặc Nghiên cứu mua lại để xem chi tiết.")
    show = st.checkbox("Hiển thị tên phân khúc trong bảng và tệp tải về", value=True)
    tables = analysis_tables(result)
    if not show:
        tables["Phân khúc"] = result.rows.drop(columns="Persona")
    st.dataframe(tables["Phân khúc"], hide_index=True, use_container_width=True, height=280)
    downloads(tables, "creditseg")


__all__ = [
    "COLORS",
    "GROUPS",
    "comparison_tables",
    "downloads",
    "formulas",
    "repository",
    "results",
    "rule_editor",
    "rule_selector",
    "select_run",
    "tables_for",
]

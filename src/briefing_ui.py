"""Executive summary widgets derived directly from the RuleRegistry."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from src.services.briefing import campaign_brief, number, percent, spending_summary
from src.services.campaigns import DEFAULT_REGISTRY
from src.theme import PALETTE

GOALS: dict[str, str] = DEFAULT_REGISTRY.goals()


def report_style() -> None:
    st.html("""
    <style>
    [data-testid="stMainBlockContainer"] {padding-top:4rem}
    .report-finding {font-size:clamp(22px,2.05vw,32px);line-height:1.24;font-weight:730;
      color:var(--text-primary);letter-spacing:-.025em;margin:0 0 8px}
    .report-detail {color:var(--text-secondary);font-size:16px;line-height:1.5}
    .report-table {width:100%;table-layout:fixed;border-collapse:collapse;color:var(--text-primary);font-size:15px}
    .report-table td,.report-table th {text-align:left!important;vertical-align:middle;
      padding:13px 7px!important;border:0!important;border-bottom:1px solid var(--border)!important}
    .report-table th {font-size:14px;color:var(--text-secondary);font-weight:600}
    .report-table td:first-child,.report-table th:first-child {width:34%;padding-left:0!important}
    .report-table tr.focus td {background:var(--teal-soft);font-weight:650}
    .report-table .track {height:9px;border-radius:3px;background:var(--track);margin-top:5px}
    .report-table .track div {height:100%;border-radius:3px}
    .decision {background:var(--navy);color:#FFFFFF;padding:22px 24px;border-radius:14px;
      font-size:15px;line-height:1.48}
    .decision strong {display:block;font-size:23px;line-height:1.26;margin:6px 0 10px;color:#FFFFFF}
    .decision .label {color:var(--teal-mint);font-weight:650;font-size:14px}
    .decision .step {margin-top:14px;border-top:1px solid var(--navy-border);padding-top:12px}
    .decision .step span {display:block;color:var(--teal-mint);font-weight:650;margin-bottom:3px}
    @media(max-width:680px){.report-table{font-size:14px}.decision{padding:18px}}
    </style>
    """)


def contribution_chart(profile: pd.DataFrame, group: int | None) -> None:
    headline, detail = spending_summary(profile, group)
    st.html(
        f'<div class="bank-section-tag">CƠ CẤU DANH MỤC &amp; TẬP TRUNG DOANH SỐ</div>'
        f'<div class="report-finding">{escape(headline)}</div>'
        f'<div class="report-detail">{escape(detail)}</div>'
    )
    rows: list[str] = []
    for _, row in profile.sort_values("Đóng góp chi tiêu (%)", ascending=False).iterrows():
        style = ' class="focus"' if row.Cluster == group else ""
        cells = [f"<td>{escape(str(row['Nhóm']))}</td>"]
        for field, color in [("Tỷ trọng (%)", PALETTE.info), ("Đóng góp chi tiêu (%)", PALETTE.teal)]:
            value = row[field]
            if value != value:
                cells.append("<td>—</td>")
                continue
            cells.append(
                f'<td>{number(value, 1)}%<div class="track" aria-hidden="true">'
                f'<div style="width:{value}%;background:{color}"></div></div></td>'
            )
        rows.append(f"<tr{style}>" + "".join(cells) + "</tr>")
    st.html(
        '<table class="report-table" aria-label="Tỷ trọng toàn kỳ theo nhóm">'
        "<thead><tr><th>Phân khúc khách hàng</th><th>Tỷ trọng KH</th><th>Đóng góp chi tiêu</th></tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table>"
    )


def decision_panel(scope: pd.DataFrame, matches: pd.DataFrame, code: str) -> None:
    brief = campaign_brief(scope, matches, code)
    if brief is None:
        st.info("Chưa có khách hàng được ưu tiên cho chiến dịch này.")
        return
    st.html(
        f"""
    <section class="decision">
      <div class="label">Đề xuất thử nghiệm · {escape(brief.title)}</div>
      <strong>{escape(brief.audience)}</strong>
      {escape(brief.evidence)}
      <div class="step"><span>Thử làm gì?</span>{escape(brief.action)}</div>
      <div class="step"><span>Đo kết quả bằng gì?</span>{escape(brief.measurement)}.</div>
    </section>"""
    )


def campaign_order(matches: pd.DataFrame) -> pd.Series:
    return (
        matches.loc[matches["Ưu tiên"]]
        .groupby("Luật", sort=False)
        .size()
        .sort_values(ascending=False, kind="stable")
    )


def experiment_notes(scope: pd.DataFrame, matches: pd.DataFrame, code: str) -> None:
    brief = campaign_brief(scope, matches, code)
    if brief is None:
        return
    rule = matches.loc[matches["Luật"] == code].iloc[0]
    st.write(f"**Điều kiện chọn** · {rule['Điều kiện']}.")
    if code == "R04":
        st.write("Số tiền tổng hợp trong tệp chưa đủ để kết luận khách hàng đã trễ hạn.")
    st.write(
        f"Trong {number(len(scope))} khách hàng đang xem, {number(brief.priority_count)} người "
        f"({percent(brief.priority_count / len(scope))}) được ưu tiên cho chiến dịch này. "
        "Đề xuất tập trung vào phân khúc có nhiều người được ưu tiên nhất."
    )
    if brief.count < 2:
        st.info("Chưa đủ người để chia thành hai nhóm thử nghiệm.")
    else:
        st.write(
            "**Cách kiểm chứng** · Chia ngẫu nhiên đối tượng thành hai nhóm. Một nhóm nhận "
            "thông điệp thử nghiệm, nhóm kia tiếp tục cách chăm sóc hiện tại. "
            "Đo cùng chỉ số trong cùng khoảng thời gian và so sánh hai nhóm."
        )
    st.caption("Dữ liệu hiện có mô tả hành vi. Hiệu quả chiến dịch cần được đo sau thử nghiệm.")

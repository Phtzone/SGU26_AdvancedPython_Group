from html import escape

import streamlit as st

from src.services.briefing import campaign_brief, number, percent, spending_summary

GOALS = {
    "R01": "Giữ chân khách giảm chi tiêu",
    "R02": "Khuyến khích mua sắm trở lại",
    "R03": "Hỗ trợ theo dõi hạn mức",
    "R04": "Kiểm tra nhu cầu nhắc thanh toán",
    "R05": "Giới thiệu đối tác trả góp",
    "R06": "Giải thích chi phí ứng tiền",
    "R07": "Duy trì khách hàng thân thiết",
    "R08": "Tìm hiểu lý do giảm mua sắm",
}


def report_style():
    st.html("""
    <style>
    [data-testid="stMainBlockContainer"] {padding-top:4rem}
    .report-finding {font-size:clamp(22px,2.05vw,32px);line-height:1.24;font-weight:730;
      color:#11314a;letter-spacing:-.025em;margin:0 0 8px}
    .report-detail {color:#385769;font-size:16px;line-height:1.5}
    .report-table {width:100%;table-layout:fixed;border-collapse:collapse;color:#15344a;font-size:15px}
    .report-table td,.report-table th {text-align:left!important;vertical-align:middle;
      padding:13px 7px!important;border:0!important;border-bottom:1px solid #e2e9ee!important}
    .report-table th {font-size:14px;color:#496174;font-weight:600}
    .report-table td:first-child,.report-table th:first-child {width:34%;padding-left:0!important}
    .report-table tr.focus td {background:#eef8f6;font-weight:650}
    .report-table .track {height:9px;border-radius:2px;background:#e5edf1;margin-top:5px}
    .report-table .track div {height:100%;border-radius:2px}
    .decision {background:#10354a;color:#fff;padding:22px 24px;border-radius:14px;
      font-size:15px;line-height:1.48}
    .decision strong {display:block;font-size:23px;line-height:1.26;margin:6px 0 10px;color:white}
    .decision .label {color:#95ead5;font-weight:650;font-size:14px}
    .decision .step {margin-top:14px;border-top:1px solid #416173;padding-top:12px}
    .decision .step span {display:block;color:#95ead5;font-weight:650;margin-bottom:3px}
    @media(max-width:680px){.report-table{font-size:14px}.decision{padding:18px}}
    </style>
    """)


def contribution_chart(profile, group):
    headline, detail = spending_summary(profile, group)
    st.html(f'<div class="report-finding">{headline}</div><div class="report-detail">{detail}</div>')
    rows = []
    for _, row in profile.sort_values("Đóng góp chi tiêu (%)", ascending=False).iterrows():
        style = ' class="focus"' if row.Cluster == group else ""
        cells = [f'<td>{escape(row["Nhóm"])}</td>']
        for field, color in [("Tỷ trọng (%)", "#4778ad"), ("Đóng góp chi tiêu (%)", "#087f76")]:
            value = row[field]
            if value != value:
                cells.append("<td>—</td>")
                continue
            cells.append(f'<td>{number(value, 1)}%<div class="track" aria-hidden="true">'
                         f'<div style="width:{value}%;background:{color}"></div></div></td>')
        rows.append(f'<tr{style}>' + "".join(cells) + "</tr>")
    st.html('<table class="report-table" aria-label="Tỷ trọng toàn kỳ theo nhóm">'
            '<thead><tr><th>Nhóm khách hàng</th><th>% khách hàng</th><th>% chi tiêu</th></tr></thead>'
            '<tbody>' + "".join(rows) + '</tbody></table>')


def decision_panel(scope, matches, code):
    brief = campaign_brief(scope, matches, code)
    if brief is None:
        st.info("Chưa có khách hàng được ưu tiên cho chiến dịch này.")
        return
    st.html(f"""
    <section class="decision">
      <div class="label">Đề xuất thử nghiệm · {escape(brief.title)}</div>
      <strong>{escape(brief.audience)}</strong>
      {escape(brief.evidence)}
      <div class="step"><span>Thử làm gì?</span>{escape(brief.action)}</div>
      <div class="step"><span>Đo kết quả bằng gì?</span>{escape(brief.measurement)}.</div>
    </section>""")


def campaign_order(matches):
    return (matches.loc[matches["Ưu tiên"]].groupby("Luật", sort=False)
            .size().sort_values(ascending=False, kind="stable"))


def experiment_notes(scope, matches, code):
    brief = campaign_brief(scope, matches, code)
    if brief is None:
        return
    rule = matches.loc[matches["Luật"] == code].iloc[0]
    st.write(f"**Điều kiện chọn** · {rule['Điều kiện']}.")
    if code == "R04":
        st.write("Số tiền tổng hợp trong tệp chưa đủ để kết luận khách hàng đã trễ hạn.")
    st.write(f"Trong {number(len(scope))} khách hàng đang xem, {number(brief.priority_count)} người "
             f"({percent(brief.priority_count / len(scope))}) được ưu tiên cho chiến dịch này. "
             "Đề xuất tập trung vào phân khúc có nhiều người được ưu tiên nhất.")
    if brief.count < 2:
        st.info("Chưa đủ người để chia thành hai nhóm thử nghiệm.")
    else:
        st.write("**Cách kiểm chứng** · Chia ngẫu nhiên đối tượng thành hai nhóm. Một nhóm nhận "
                 "thông điệp thử nghiệm, nhóm kia tiếp tục cách chăm sóc hiện tại. "
                 "Đo cùng chỉ số trong cùng khoảng thời gian và so sánh hai nhóm.")
    st.caption("Dữ liệu hiện có mô tả hành vi. Hiệu quả chiến dịch cần được đo sau thử nghiệm.")

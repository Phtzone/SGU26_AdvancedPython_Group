import pandas as pd
import plotly.express as px
import streamlit as st

from src.briefing_ui import GOALS, campaign_order, contribution_chart, decision_panel, experiment_notes, report_style
from src.services.briefing import number, percent
from src.models import METRICS
from src.services.behavior import SegmentProfiler
from src.services.campaigns import DEFAULTS, RecommendationEngine, campaign_data, periods
from src.ui import COLORS, GROUPS, repository, select_run


def show_metrics(rows, total, previous):
    cards = []
    for label, field in [("Khách hàng", None), ("Chi tiêu bình quân", "PURCHASES"),
                         ("Dư nợ bình quân", "BALANCE"), ("Hạn mức bình quân", "CREDIT_LIMIT"),
                         ("Thanh toán bình quân", "PAYMENTS")]:
        if field is None:
            value = number(len(rows))
            detail = (f"{percent(len(rows) / total)} toàn kỳ" if len(rows) < total
                      else f"{number(rows.PURCHASES.eq(0).sum())} chưa mua sắm")
            change = len(rows) - len(previous) if previous is not None else None
        else:
            mean = rows[field].mean()
            value = number(mean, 1) if pd.notna(mean) else "—"
            detail = f"Trung vị {number(rows[field].median(), 1)}" if pd.notna(mean) else "Thiếu dữ liệu"
            change = mean - previous[field].mean() if previous is not None else None
        if pd.notna(change):
            sign = "+" if change > 0 else ""
            detail = f"{sign}{number(change, 0 if field is None else 1)} so với kỳ trước"
        cards.append(f"<div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>")
    st.html('<div class="overview-kpis">' + "".join(cards) + "</div>")


def show_behavior(rows):
    indicators = [
        ("Có mua sắm", "PURCHASES", rows.PURCHASES > 0),
        ("Có mua trả góp", "INSTALLMENTS_PURCHASES", rows.INSTALLMENTS_PURCHASES > 0),
        ("Có ứng tiền mặt", "CASH_ADVANCE", rows.CASH_ADVANCE > 0),
        ("Dùng trên 80% hạn mức", "Utilization", rows.Utilization > .8),
        ("Thanh toán dưới mức tối thiểu", "PaymentRatio", rows.PaymentRatio < 1),
    ]
    for label, field, mask in indicators:
        valid = rows[field].count()
        count = mask.sum()
        if valid:
            rate = count / valid
            st.progress(float(rate), text=f"{label} · {number(count)} / {number(valid)} ({percent(rate)})")
        else:
            st.caption(f"{label} · Thiếu dữ liệu")
    st.caption("Mỗi tỷ lệ tính trên hồ sơ có đủ dữ liệu cho chỉ số đó. Một khách hàng có thể thuộc nhiều nhóm hành vi.")


def show_campaigns(rows, matches, version):
    priority = matches[matches["Ưu tiên"]]
    st.subheader("Có thể tiếp cận bao nhiêu người?")
    st.write(f"**{number(len(priority))} trên {number(len(rows))} khách hàng** phù hợp ít nhất một chiến dịch. "
             "Mỗi người chỉ được tính một lần theo thứ tự ưu tiên.")
    for name, count in priority["Chiến dịch"].value_counts().items():
        st.progress(count / len(priority), text=f"{name} · {number(count)} người ({percent(count / len(priority))})")
    st.caption(f"Tỷ lệ tính trên số người phù hợp · Bộ luật thử nghiệm V{version}")


report_style()
st.html("""
<style>
[data-testid="stMainBlockContainer"] {padding-top:4.2rem; padding-bottom:3rem}
.overview-kpis {display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}
.overview-kpis div {border:1px solid #dbe5eb;border-radius:12px;padding:13px 15px;background:#f8fbfc}
.overview-kpis span,.overview-kpis small {display:block;color:#486375;font-size:14px}
.overview-kpis strong {display:block;font-size:clamp(21px,2vw,32px);letter-spacing:-.04em;color:#102d42}
.overview-kpis small {font-size:13px}
@media(max-width:1050px){.overview-kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:620px){.overview-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
""")
db = repository()
runs = db.list_runs()
if not runs:
    st.title("Tổng quan khách hàng")
    st.info("Bắt đầu với 8.950 khách hàng mẫu hoặc tải dữ liệu CSV của bạn.")
    st.page_link("views/analysis.py", label="Tạo phân tích đầu tiên", icon=":material/add_chart:")
    st.stop()

heading, period_col, segment_col = st.columns([1.4, 1, 1], vertical_alignment="center")
heading.subheader("Tổng quan khách hàng")
with period_col:
    selected = select_run(runs)
result, previous, oldest = periods(db, selected)
data = campaign_data(result, previous, oldest)
options = {"Tất cả": None, **{GROUPS[i]: i for i in sorted(data.Cluster.unique())}}
group = options[segment_col.selectbox("Phân khúc", list(options))]
rows = data if group is None else data[data.Cluster == group]
prior = previous.rows if previous else None
if previous and group is not None:
    prior = prior[prior.Cluster == group]
source = result.quality.source if result.quality.source != "Chưa ghi nhận nguồn" else result.name
versions = db.rule_versions()
version = st.session_state.get("rule_id", next(iter(versions), 0))
matches = RecommendationEngine(versions.get(version, DEFAULTS)).recommend(rows)
ranked = campaign_order(matches)
profile = SegmentProfiler.profile(data)
context = f"Đối chiếu với {previous.period} · {previous.name}" if previous else "Có dữ liệu của một kỳ"
st.caption(f"{source} · {number(len(rows))} khách hàng đang xem · {context}")
left, right = st.columns([1.27, 1], gap="large")
with left:
    contribution_chart(profile, group)
    st.caption("Hai cột cùng thang 0–100%. Mỗi cột cộng lại xấp xỉ 100% sau khi làm tròn.")
with right:
    if ranked.empty:
        st.info("Chưa có chiến dịch phù hợp với các điều kiện hiện tại.")
    else:
        choices = {f"{GOALS[key]} · {number(count)} người": key for key, count in ranked.items()}
        code = choices[st.selectbox("Mục tiêu thử nghiệm", list(choices))]
        decision_panel(rows, matches, code)
        with st.expander("Vì sao chọn nhóm này? Cách kiểm chứng"):
            experiment_notes(rows, matches, code)
        if st.button("Xem danh sách khách hàng đề xuất", icon=":material/groups:"):
            st.session_state.marketing_context = (selected, group, code)
            st.switch_page("views/marketing.py")

st.subheader("Hành vi của khách hàng đang xem")
show_metrics(rows, len(data), prior)
st.caption("Số tiền theo đơn vị của tệp gốc. Trung vị là mức ở giữa khi xếp các giá trị từ thấp đến cao.")
left, right = st.columns(2, border=True)
with left:
    st.subheader("Khách hàng dùng thẻ thế nào?")
    show_behavior(rows)
with right:
    show_campaigns(rows, matches, version)

with st.container(border=True):
    if previous:
        st.subheader("Tỷ trọng khách hàng qua các kỳ")
        trend = db.trend(result.version)
        trend = trend[(trend.period < result.period) | (trend.id == selected)]
        trend = trend.drop_duplicates(["period", "cluster"], keep="last")
        trend["Nhóm"] = trend.cluster.map(dict(enumerate(GROUPS)))
        if group is not None:
            trend = trend[trend.cluster == group]
        fig = px.line(trend, x="period", y="percentage", color="Nhóm", markers=True,
                      color_discrete_map=dict(zip(GROUPS, COLORS)),
                      labels={"percentage": "Tỷ trọng (%)", "period": "Kỳ"})
        fig.update_layout(legend_orientation="h", height=290, margin=dict(t=10, b=0))
        fig.update_xaxes(type="category")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.subheader("Phân bố chi tiêu")
        curve = SegmentProfiler.pareto(rows)
        if curve.empty:
            st.caption("Kỳ này chưa ghi nhận chi tiêu trong phạm vi đã chọn.")
        else:
            fraction = curve.loc[curve["% chi tiêu"] >= 80, "% khách hàng"].iloc[0]
            st.write(f"**{number(fraction, 2)}% khách hàng** chi tiêu cao nhất đóng góp ít nhất 80% tổng chi tiêu.")
            fig = px.area(curve, x="% khách hàng", y="% chi tiêu", color_discrete_sequence=COLORS)
            fig.add_hline(y=80, line_dash="dot")
            fig.add_vline(x=fraction, line_dash="dot")
            fig.update_layout(height=220, margin=dict(t=8, b=0))
            st.plotly_chart(fig, use_container_width=True)
        st.caption("Biểu đồ xu hướng sẽ xuất hiện khi có kỳ trước cùng phiên bản mô hình.")

st.subheader("Số liệu đối chiếu")
st.caption("Số khách hàng, tỷ trọng và trung vị các chỉ số theo từng nhóm của toàn kỳ.")
labels = {"CUST_ID": "Mã khách hàng", "Persona": "Phân khúc", "BALANCE": "Dư nợ",
          "PURCHASES": "Chi tiêu", "CREDIT_LIMIT": "Hạn mức", "PAYMENTS": "Thanh toán",
          "CASH_ADVANCE": "Ứng tiền", "Số KH": "Số khách hàng"}
st.dataframe(profile[["Nhóm", "Số KH", "Tỷ trọng (%)", "Đóng góp chi tiêu (%)", *METRICS]]
             .rename(columns=labels).round(2), hide_index=True, use_container_width=True)
with st.expander("Xem toàn bộ chỉ số phân tích"):
    st.dataframe(profile.round(3), hide_index=True, use_container_width=True)
st.subheader("Danh sách khách hàng")
display = rows.reset_index()
display["Persona"] = display.Cluster.map(dict(enumerate(GROUPS)))
st.dataframe(display[["CUST_ID", "Cluster", "Persona", *METRICS]].rename(columns=labels), use_container_width=True, hide_index=True)
st.caption(f"Mô hình {result.version[:12]} · {result.quality.missing} ô trống khi nhập")

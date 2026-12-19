import plotly.express as px
import streamlit as st

from src.models import METRICS
from src.ui import COLORS, GROUPS, repository, select_run

st.title("Tổng quan khách hàng")
db = repository()
runs = db.list_runs()
if not runs:
    st.info("Bắt đầu với 8.950 khách hàng mẫu hoặc tải dữ liệu CSV của bạn.")
    st.page_link("views/analysis.py", label="Tạo phân tích đầu tiên", icon=":material/add_chart:")
    st.stop()
left, right = st.columns(2)
with left:
    selected = select_run(runs)
group = right.selectbox("Phân khúc", [None, *range(4)],
                        format_func=lambda k: "Tất cả" if k is None else GROUPS[k])
result = db.load(selected)
rows = result.rows if group is None else result.rows[result.rows.Cluster == group]
st.caption(f"{result.name} · {len(runs)} lần phân tích đã lưu · Mô hình {result.version[:12]}")
cols = st.columns(5)
cols[0].metric("Khách hàng", f"{len(rows):,}")
for col, label, metric in zip(cols[1:], ["Dư nợ TB", "Chi tiêu TB", "Hạn mức TB", "Thanh toán TB"], METRICS):
    col.metric(label, f"{rows[metric].mean():,.1f}" if rows[metric].count() else "—")

left, right = st.columns([2, 3], border=True)
summary = result.summary()
summary["Nhóm"] = GROUPS
left.subheader("Cơ cấu kỳ đã chọn")
chart = px.pie(summary, names="Nhóm", values="Count", hole=.58, color="Nhóm",
               color_discrete_map=dict(zip(GROUPS, COLORS)))
chart.update_traces(pull=[.08 if i == group else 0 for i in range(4)], sort=False)
chart.update_layout(legend_orientation="h", margin=dict(t=15,b=10), height=350)
left.plotly_chart(chart, use_container_width=True)
right.subheader("Tỷ trọng qua các kỳ")
trend = db.trend(result.version)
trend["Kỳ"] = trend.period + " #" + trend.id.astype(str)
trend["Nhóm"] = trend.cluster.map(dict(enumerate(GROUPS)))
if group is not None:
    trend = trend[trend.cluster == group]
fig = px.line(trend, x="Kỳ", y="percentage", color="Nhóm", markers=True,
              color_discrete_map=dict(zip(GROUPS, COLORS)), labels={"percentage": "Tỷ trọng (%)"})
fig.update_layout(legend_orientation="h", height=350, margin=dict(t=15,b=10))
right.plotly_chart(fig, use_container_width=True)
st.subheader("Danh sách khách hàng")
st.dataframe(rows[["CUST_ID", "Cluster", "Persona", *METRICS]], use_container_width=True, hide_index=True)

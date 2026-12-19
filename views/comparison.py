import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.services import ComparisonService
from src.ui import COLORS, GROUPS, comparison_tables, downloads, repository, select_run

st.title("So sánh hai kỳ")
db = repository()
runs = db.list_runs()
eligible = [run for run in runs if any(old["period"] < run["period"] and
            old["model_version"] == run["model_version"] for old in runs)]
if not eligible:
    st.info("Cần lưu ít nhất hai tháng khác nhau với cùng phiên bản mô hình.")
    st.stop()
left, right = st.columns(2)
with right:
    second = select_run(eligible, "Kỳ B · sau")
after = db.load(second)
with left:
    first = select_run([r for r in runs if r["period"] < after.period and
                        r["model_version"] == after.version], "Kỳ A · trước")
before = db.load(first)
comparison = ComparisonService.compare(before, after)
pairs = comparison.customers
matrix = comparison.matrix
counts = pairs.Status.value_counts()
rate = comparison.switch_rate
cols = st.columns(5)
for col, label in zip(cols, ["Giữ nhóm", "Chuyển nhóm", "Mới", "Vắng ở kỳ sau"]):
    col.metric(label, f"{counts.get(label, 0):,}")
cols[-1].metric("Tỷ lệ chuyển", "—" if rate is None else f"{rate:.2f}%")
st.caption(f"Tỷ lệ chuyển tính trên {matrix.values.sum():,} mã có mặt ở cả hai kỳ. "
           "Tỷ trọng từng nhóm tính trên toàn bộ khách hàng của mỗi kỳ.")
st.subheader("Biến động phân khúc")
shares = comparison.shares.assign(Nhóm=GROUPS)
left, right = st.columns(2)
left.plotly_chart(px.bar(shares, x="Nhóm", y=["A (%)", "B (%)"], barmode="group",
                         color_discrete_sequence=["#93B6D6", "#007E77"],
                         labels={"value": "Tỷ trọng (%)", "variable": "Kỳ"}), use_container_width=True)
right.dataframe(shares.round(2), hide_index=True, use_container_width=True)
if rate is not None:
    st.subheader("Dòng chuyển dịch từ A sang B")
    flow, heat = st.columns([3, 2])
    links = [(i, j + 4, int(matrix.loc[i, j])) for i in range(4) for j in range(4) if matrix.loc[i, j]]
    source, target, value = zip(*links)
    labels = [f"{period} · {group}" for period in ("A", "B") for group in GROUPS]
    sankey = go.Sankey(node=dict(label=labels, color=COLORS * 2, pad=24),
                       link=dict(source=source, target=target, value=value))
    flow.plotly_chart(go.Figure(sankey), use_container_width=True)
    heat.plotly_chart(px.imshow(matrix.to_numpy(), x=GROUPS, y=GROUPS, text_auto=True,
                                labels={"x": "Kỳ B", "y": "Kỳ A"}, color_continuous_scale="Teal"),
                      use_container_width=True)
else:
    st.info("Hai kỳ không có khách hàng chung.")
status = st.selectbox("Lọc khách hàng", ["Tất cả", "Chuyển nhóm", "Giữ nhóm", "Mới", "Vắng ở kỳ sau"])
st.dataframe(pairs if status == "Tất cả" else pairs[pairs.Status == status],
             use_container_width=True, hide_index=True)
downloads(comparison_tables(before, after, comparison), "comparison")

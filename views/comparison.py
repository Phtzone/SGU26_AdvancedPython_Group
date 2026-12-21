import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.models import CustomerStatus
from src.services import ComparisonService
from src.services.behavior import BehaviorMetrics, TransitionAnalyzer
from src.services.campaigns import RecommendationEngine
from src.theme import PALETTE
from src.ui import COLORS, GROUPS, comparison_tables, downloads, repository, rule_selector, select_run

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
for col, label in zip(
    cols,
    [
        CustomerStatus.RETAINED.value,
        CustomerStatus.SWITCHED.value,
        CustomerStatus.NEW.value,
        CustomerStatus.ABSENT.value,
    ],
    strict=False,
):
    col.metric(label, f"{counts.get(label, 0):,}")
cols[-1].metric("Tỷ lệ chuyển", "—" if rate is None else f"{rate:.2f}%")
st.caption(f"Tỷ lệ chuyển tính trên {matrix.values.sum():,} mã có mặt ở cả hai kỳ. "
           "Tỷ trọng từng nhóm tính trên toàn bộ khách hàng của mỗi kỳ.")
st.subheader("Biến động phân khúc")
shares = comparison.shares.assign(Nhóm=GROUPS)
left, right = st.columns(2)
left.plotly_chart(px.bar(shares, x="Nhóm", y=["A (%)", "B (%)"], barmode="group",
                         color_discrete_sequence=list(PALETTE.period_compare),
                         labels={"value": "Tỷ trọng (%)", "variable": "Kỳ"}), use_container_width=True)
right.dataframe(shares.round(2), hide_index=True, use_container_width=True)
if rate is not None:
    st.subheader("Dòng chuyển dịch từ A sang B")
    flow, heat = st.columns([3, 2])
    links = [(i, j + 4, int(matrix.loc[i, j])) for i in range(4) for j in range(4) if matrix.loc[i, j]]
    source, target, value = zip(*links, strict=True)
    labels = [f"{period} · {group}" for period in ("A", "B") for group in GROUPS]
    sankey = go.Sankey(node=dict(label=labels, color=COLORS * 2, pad=24),
                       link=dict(source=source, target=target, value=value))
    flow.plotly_chart(go.Figure(sankey), use_container_width=True)
    rates = TransitionAnalyzer.rates(matrix)
    heat.plotly_chart(px.imshow(rates.to_numpy(), x=GROUPS, y=GROUPS, text_auto=".1f",
                                zmin=0, zmax=100, title="Tỷ lệ theo hàng (%)",
                                labels={"x": "Kỳ B", "y": "Kỳ A"}, color_continuous_scale="Teal"),
                      use_container_width=True)
    st.subheader("Phân tích từng hướng chuyển")
    flows = TransitionAnalyzer.flows(before.rows, after.rows)
    st.caption("Mỗi hàng dùng số mã chung của nhóm xuất phát làm mẫu số. Các cột chỉ số là "
               "trung vị thay đổi B − A. Ba thay đổi lớn nhất xếp theo trị tuyệt đối sau khi "
               "chia cho độ lệch chuẩn tham chiếu, hiển thị theo đơn vị gốc.")
    st.dataframe(flows.round(4), hide_index=True, use_container_width=True)
    choices = [(int(i), int(j)) for i, j in zip(flows.A, flows.B, strict=True)]
    origin, target_group = st.selectbox("Luồng cần xem", choices,
        format_func=lambda pair: f"C{pair[0]} → C{pair[1]}")
    focus = pairs[(pairs.Cluster_A == origin) & (pairs.Cluster_B == target_group)]
    st.write(f"**{len(focus):,} khách hàng** · {rates.loc[origin, target_group]:.2f}% nhóm xuất phát")
    st.dataframe(focus, hide_index=True, use_container_width=True)
    _, thresholds = rule_selector(db)
    data = BehaviorMetrics.compute(after.rows, before.rows).loc[focus.CUST_ID]
    matches = RecommendationEngine(thresholds).recommend(data)
    st.caption("Đề xuất theo hai kỳ đã chọn. R08 cần ba kỳ và được xét trong Cấu hình chiến dịch.")
    if matches.empty:
        st.info("Không có khách hàng phù hợp các luật trong luồng này.")
    else:
        st.dataframe(matches, hide_index=True, use_container_width=True)
else:
    st.info("Hai kỳ không có khách hàng chung.")
status = st.selectbox(
    "Lọc khách hàng",
    [
        "Tất cả",
        CustomerStatus.SWITCHED.value,
        CustomerStatus.RETAINED.value,
        CustomerStatus.NEW.value,
        CustomerStatus.ABSENT.value,
    ],
)
st.dataframe(pairs if status == "Tất cả" else pairs[pairs.Status == status],
             use_container_width=True, hide_index=True)
downloads(comparison_tables(before, after, comparison), "comparison")

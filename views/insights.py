import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.services.behavior import FEATURES, BehaviorMetrics, CustomerScoringService, SegmentProfiler
from src.ui import COLORS, GROUPS, formulas, repository, select_run

st.title("Phân tích chuyên sâu")
db = repository()
result = db.load(select_run(db.list_runs()))
data = BehaviorMetrics.compute(result.rows)
profile = SegmentProfiler.profile(data)
st.subheader("Hồ sơ phân khúc")
st.caption("Các chỉ số hành vi là mức trung vị theo từng nhóm. Đóng góp chi tiêu tính trên tổng doanh số của kỳ.")
st.dataframe(profile.round(2), hide_index=True, use_container_width=True, column_config={"Cluster": None})
formulas()
overview, distribution, projection = st.tabs(["Hành vi", "Phân phối và Pareto", "Tương quan và PCA"])
with overview:
    axes = ["PURCHASES", "PURCHASES_FREQUENCY", "InstallmentShare", "CashRatio", "Utilization", "PaymentRatio"]
    labels = ["Mua sắm", "Tần suất", "Trả góp", "Ứng tiền", "Sử dụng hạn mức", "Thanh toán"]
    ranks = CustomerScoringService.percentiles(profile, axes) * 100
    radar = go.Figure()
    for i, row in profile.iterrows():
        values = ranks.loc[i].tolist()
        radar.add_trace(go.Scatterpolar(r=values + values[:1], theta=labels + labels[:1],
                                        name=row["Nhóm"], line_color=COLORS[row.Cluster]))
    radar.update_layout(polar={"radialaxis": {"range": [0, 100]}}, legend_orientation="h")
    st.plotly_chart(radar, use_container_width=True)
    st.caption("Vị trí trung vị của mỗi nhóm trong phân phối tham chiếu. Ô trống biểu thị thiếu dữ liệu.")
    scores = CustomerScoringService.score(data)
    st.subheader("Điểm trung vị theo nhóm (thang 0 – 100)")
    score_summary = scores.groupby(data.Cluster).median().round(1)
    score_summary.insert(0, "Phân khúc", score_summary.index.map(dict(enumerate(GROUPS))))
    st.dataframe(score_summary, hide_index=True, use_container_width=True)

with distribution:
    metric = st.selectbox("Chỉ số phân phối", FEATURES)
    chart = px.box(data, x=data.Cluster.map(dict(enumerate(GROUPS))), y=metric,
                   labels={"x": "Phân khúc"}, color_discrete_sequence=COLORS)
    st.plotly_chart(chart, use_container_width=True)
    group = st.selectbox("Phạm vi Pareto", ["Toàn bộ", *profile["Nhóm"]])
    sample = data if group == "Toàn bộ" else data[data.Cluster == GROUPS.index(group)]
    pareto = SegmentProfiler.pareto(sample)
    if pareto.empty:
        st.info("Tổng chi tiêu bằng 0.")
    else:
        point = pareto[pareto["% chi tiêu"] >= 80].iloc[0]
        st.write(f"{point['% khách hàng']:.2f}% khách hàng chi tiêu cao nhất đóng góp ít nhất 80% chi tiêu.")
        curve = px.line(pareto, x="% khách hàng", y="% chi tiêu")
        curve.add_hline(y=80, line_dash="dot")
        curve.add_vline(x=20, line_dash="dot")
        st.plotly_chart(curve, use_container_width=True)

with projection:
    st.subheader("Tương quan Spearman")
    st.plotly_chart(px.imshow(data[FEATURES].corr(method="spearman"), zmin=-1, zmax=1,
                              color_continuous_scale="RdBu_r", height=640), use_container_width=True)
    points = SegmentProfiler.projection(data)
    if points is None:
        st.info("PCA cần ít nhất hai hồ sơ có giá trị khác nhau.")
    else:
        frame, variance = points
        st.subheader(f"PCA · Hai thành phần giải thích {variance:.1%} phương sai")
        st.caption("Phép chiếu chỉ để minh họa. Các chỉ số dùng log1p, điền trung vị và chuẩn hóa trong kỳ.")
        st.plotly_chart(px.scatter(frame, x="PC1", y="PC2", color="Nhóm", hover_name="CUST_ID",
                                   opacity=.55, color_discrete_map=dict(zip(GROUPS, COLORS, strict=True))),
                        use_container_width=True)

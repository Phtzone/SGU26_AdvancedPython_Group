import pandas as pd
import plotly.express as px
import streamlit as st

from src.models import METRICS
from src.services import CustomerService
from src.services.behavior import RATIOS, CustomerScoringService, InsightGenerator
from src.services.campaigns import RecommendationEngine, campaign_data, periods
from src.ui import GROUPS, formulas, repository, rule_selector

st.title("Hồ sơ khách hàng")
code = st.text_input("Mã khách hàng", placeholder="Ví dụ C10001")
if not code.strip():
    st.stop()
db = repository()
service = CustomerService(db)
history = service.history(code)
if history.empty:
    st.warning("Không tìm thấy mã này trong lịch sử.")
    st.stop()
history["Kỳ"] = history.period + " #" + history.run.astype(str)
history["Persona"] = history.Cluster.map(dict(enumerate(GROUPS)))
period = st.selectbox("Hồ sơ tại kỳ", history["Kỳ"].tolist()[::-1])
latest = history.loc[history["Kỳ"] == period].iloc[0]
st.subheader(f"{latest.CUST_ID} · {GROUPS[latest.Cluster]}")
current, previous, oldest = periods(db, int(latest.run))
data = campaign_data(current, previous, oldest).loc[[latest.CUST_ID]]
scores = CustomerScoringService.score(data).iloc[0]
for col, (label, value) in zip(st.columns(3), scores.items(), strict=True):
    col.metric(label, "—" if pd.isna(value) else f"{value:.1f} / 100")
formulas()
st.dataframe(data[[*RATIOS, "Growth_PURCHASES", "Growth_BALANCE"]].round(4), use_container_width=True)
if previous:
    st.caption(f"Thay đổi so với {previous.period} · {previous.name}")
    explanation = InsightGenerator.describe(data.iloc[0])
    st.info(explanation or "Chưa có thay đổi quan sát được hoặc thiếu mã ở kỳ trước.")
_, settings = rule_selector(db)
recommendations = RecommendationEngine(settings).recommend(data)
if recommendations.empty:
    st.caption("Chưa có đề xuất phù hợp với bộ luật này.")
for _, rec in recommendations.iterrows():
    priority = "Ưu tiên" if rec["Ưu tiên"] else "Tham khảo"
    st.write(f"**{priority} · {rec['Luật']} · {rec['Chiến dịch']}**")
    st.write(f"{rec['Điều kiện']}. Quan sát được {rec['Quan sát']}. {rec['Hành động']}")
    st.caption(f"KPI đề xuất · {rec['KPI đề xuất']}")
st.caption(f"So với trung bình nhóm C{latest.Cluster} trong {latest['Kỳ']}")
st.dataframe(service.profile(latest).round(2), use_container_width=True)
st.subheader("Lịch sử phân khúc")
if history.version.nunique() > 1:
    st.warning("Các phiên bản mô hình khác nhau có thể đánh số cụm khác nhau.")
history["Mô hình"] = history.version.str[:12]
st.dataframe(history[["Kỳ", "Mô hình", "Cluster", "Persona", *METRICS]], hide_index=True,
             use_container_width=True)
metrics = st.multiselect("Chỉ số theo dõi", METRICS + ["PURCHASES_FREQUENCY", "PURCHASES_TRX",
                         "CASH_ADVANCE_FREQUENCY", "PRC_FULL_PAYMENT"], default=["BALANCE", "PAYMENTS"])
if metrics:
    st.plotly_chart(px.line(history, x="Kỳ", y=metrics, markers=True), use_container_width=True)

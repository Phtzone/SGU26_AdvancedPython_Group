import plotly.express as px
import streamlit as st

from src.models import METRICS
from src.services import CustomerService, marketing
from src.ui import repository

st.title("Hồ sơ khách hàng")
code = st.text_input("Mã khách hàng", placeholder="Ví dụ C10001")
if not code.strip():
    st.stop()
service = CustomerService(repository())
history = service.history(code)
if history.empty:
    st.warning("Không tìm thấy mã này trong lịch sử.")
    st.stop()
history["Kỳ"] = history.period + " #" + history.run.astype(str)
latest = history.iloc[-1]
st.subheader(f"{latest.CUST_ID} · {latest.Persona}")
st.info(marketing(latest.Persona))
st.caption(f"So với trung bình nhóm C{latest.Cluster} trong {latest['Kỳ']}")
st.dataframe(service.profile(latest).round(2), use_container_width=True)
st.subheader("Lịch sử phân khúc")
if history.version.nunique() > 1:
    st.warning("Các phiên bản mô hình khác nhau có thể đánh số cụm khác nhau.")
history["Mô hình"] = history.version.str[:12]
st.dataframe(history[["Kỳ", "Mô hình", "Cluster", "Persona", *METRICS]], hide_index=True,
             use_container_width=True)
metrics = st.multiselect("Chỉ số theo dõi", METRICS, default=["BALANCE", "PAYMENTS"])
if metrics:
    st.plotly_chart(px.line(history, x="Kỳ", y=metrics, markers=True), use_container_width=True)

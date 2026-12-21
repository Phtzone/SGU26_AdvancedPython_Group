"""CreditSeg Analytics Streamlit application entry point."""

import logging
import sqlite3
from logging.handlers import RotatingFileHandler

import streamlit as st

from src.models import ROOT, CreditSegError
from src.utils import logger

st.set_page_config(page_title="CreditSeg Analytics", page_icon=":material/insights:", layout="wide")
if not logger.handlers:
    (ROOT / "database").mkdir(exist_ok=True)
    handler = RotatingFileHandler(
        ROOT / "database/app.log",
        maxBytes=1_000_000,
        backupCount=2,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

st.html("<style>" + (ROOT / "src/report.css").read_text(encoding="utf8") + "</style>")

core_pages = [
    st.Page("views/dashboard.py", title="Tổng quan hệ thống", icon=":material/dashboard:", default=True),
    st.Page("views/analysis.py", title="Phân tích mới", icon=":material/add_chart:"),
    st.Page("views/comparison.py", title="So sánh hai kỳ", icon=":material/compare_arrows:"),
    st.Page("views/customers.py", title="Hồ sơ khách hàng", icon=":material/person_search:"),
    st.Page("views/marketing.py", title="Chiến dịch & Bộ luật", url_path="rules", icon=":material/campaign:"),
    st.Page("views/insights.py", title="Phân tích chuyên sâu", icon=":material/analytics:"),
    st.Page("views/history.py", title="Lịch sử phân tích", icon=":material/history:"),
    st.Page("views/reports.py", title="Trung tâm báo cáo", icon=":material/description:"),
]
special_pages = [
    st.Page(
        "views/repurchase.py",
        title="Nghiên cứu mua lại",
        url_path="repurchase",
        icon=":material/filter_alt:",
    ),
]

page = st.navigation(core_pages + special_pages, position="hidden")
with st.sidebar:
    st.html('<div class="brand"><i></i>CreditSeg</div><div class="navlabel">HỆ THỐNG PHÂN KHÚC</div>')
    for item in core_pages:
        st.page_link(item, icon=item.icon)
    st.html('<div class="navlabel" style="margin-top:20px">CHUYÊN ĐỀ</div>')
    for item in special_pages:
        st.page_link(item, icon=item.icon)

try:
    page.run()
except (CreditSegError, sqlite3.Error, OSError, LookupError) as error:
    logger.exception("Lỗi truy cập dữ liệu")
    st.error(f"Không thể truy cập dữ liệu. {error}")

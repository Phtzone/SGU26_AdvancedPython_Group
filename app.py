import logging
import sqlite3

import streamlit as st

from src.models import ROOT
from src.utils import logger

st.set_page_config(page_title="CreditSeg Analytics", page_icon=":material/insights:", layout="wide")
if not logger.handlers:
    from logging.handlers import RotatingFileHandler

    (ROOT / "database").mkdir(exist_ok=True)
    handler = RotatingFileHandler(ROOT / "database/app.log", maxBytes=1_000_000,
                                  backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

st.sidebar.title("CreditSeg")
st.sidebar.caption("Phân khúc khách hàng thẻ tín dụng")
page = st.navigation([
    st.Page("views/dashboard.py", title="Tổng quan", icon=":material/dashboard:"),
    st.Page("views/analysis.py", title="Phân tích mới", icon=":material/add_chart:"),
    st.Page("views/history.py", title="Lịch sử", icon=":material/history:"),
    st.Page("views/comparison.py", title="So sánh hai kỳ", icon=":material/compare_arrows:"),
    st.Page("views/customers.py", title="Hồ sơ khách hàng", icon=":material/person_search:"),
])
try:
    page.run()
except (sqlite3.Error, OSError, LookupError) as error:
    logger.exception("Lỗi truy cập dữ liệu")
    st.error(f"Không thể truy cập dữ liệu. {error}")

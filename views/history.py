import streamlit as st

from src.ui import repository, results, select_run
from src.utils import logger

st.title("Lịch sử phân tích")
db = repository()
runs = db.list_runs()
run_id = select_run(runs)
result = db.load(run_id)
run = next(item for item in runs if item["id"] == run_id)
st.caption(f"Đã lưu lúc {run['created_at']} UTC · {result.quality.missing} ô trống khi nhập")
for message in result.quality.warnings:
    st.caption(message)
results(result)
with st.expander("Xóa lần phân tích"):
    confirm = st.checkbox(f"Xác nhận xóa kết quả #{run_id} và toàn bộ dữ liệu của kỳ này", key=f"del{run_id}")
    if st.button("Xóa vĩnh viễn", disabled=not confirm):
        db.delete(run_id)
        logger.info("Đã xóa #%s", run_id)
        if st.session_state.get("saved") == run_id:
            st.session_state.saved = None
        st.rerun()

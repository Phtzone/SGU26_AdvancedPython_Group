import hashlib
from datetime import date

import streamlit as st

from src.models import MODEL, ROOT, SAMPLE, ValidationError
from src.services import AnalysisService
from src.ui import repository, results
from src.utils import logger
from src.validators import DataValidator


@st.cache_resource
def load_service(modified_ns):
    return AnalysisService()


st.title("Phân tích mới")
sources = {"Dữ liệu mẫu · 8.950 khách hàng": SAMPLE}
for path in sorted((ROOT / "data/demo").glob("simulation-????-??.csv")):
    sources[f"Mô phỏng · {path.stem[-7:]}"] = path
choice = st.radio("Nguồn CSV", [*sources, "Tải lên"], horizontal=True)
demo = choice.startswith("Mô phỏng")
if choice == "Tải lên":
    upload = st.file_uploader("CSV UTF-8 · 18 cột", type="csv")
    st.download_button("Tải dữ liệu mẫu", SAMPLE.read_bytes(), "CC GENERAL.csv")
    if upload is None:
        st.stop()
    content = upload.getvalue()
    default_name = upload.name
    demo = default_name.startswith("simulation-")
else:
    content = sources[choice].read_bytes()
    default_name = choice.split(" · ")[0]
fingerprint = hashlib.sha256(content).hexdigest()
left, right = st.columns(2)
name = left.text_input("Tên lần phân tích", default_name, key="name" + fingerprint)
month = date.today().replace(day=1)
if demo:
    st.info("Dữ liệu mô phỏng phục vụ trình diễn.")
    if choice in sources:
        month = date.fromisoformat(choice[-7:] + "-01")
elif choice in sources:
    month = date(2026, 1, 1)
    st.caption("Kỳ tháng 01/2026 được gán cho dữ liệu mẫu để minh họa.")
period = right.date_input("Kỳ phân tích (lấy tháng và năm)", month,
                          key="period" + fingerprint).strftime("%Y-%m")
if demo and "mô phỏng" not in name.lower():
    name = "Mô phỏng · " + name

try:
    frame, quality = DataValidator().read(content)
except ValidationError as error:
    st.error(str(error))
    st.stop()
quality.source = "Mô phỏng" if demo else ("CSV tải lên" if choice == "Tải lên" else "Mẫu gốc")
st.subheader("Chất lượng dữ liệu")
for col, label, number in zip(
    st.columns(3),
    ["Khách hàng", "Ô cần điền khi dự đoán", "Mã trùng"],
    [len(frame), quality.missing, quality.duplicates],
    strict=True,
):
    col.metric(label, f"{number:,}")
for warning in quality.warnings:
    st.warning(warning)
with st.expander("Xem trước dữ liệu và số ô trống theo cột"):
    st.dataframe(frame.head(10), use_container_width=True)
    st.write(frame.isna().sum().loc[lambda x: x > 0].to_dict())

version = MODEL.stat().st_mtime_ns
signature = (fingerprint, name, period, version, quality.source)
state = st.session_state
if st.button("Phân tích", type="primary", disabled=not name.strip()):
    with st.spinner("Đang phân khúc khách hàng…"):
        try:
            result = load_service(version).analyze(name, period, frame, quality)
        except (ValueError, RuntimeError, TypeError, EOFError) as error:
            logger.exception("Lỗi mô hình")
            st.error(f"Không thể phân tích dữ liệu. {error}")
            st.stop()
    state.preview = (signature, result)
    state.saved = None

if "preview" in state and state.preview[0] == signature:
    result = state.preview[1]
    if not state.saved and st.button("Lưu vào lịch sử"):
        state.saved = repository().save(result)
        state.study_id = state.saved
        logger.info("Đã lưu #%s", state.saved)
        st.rerun()
    if state.saved:
        st.success(f"Đã lưu lần phân tích #{state.saved}.")
    results(result)

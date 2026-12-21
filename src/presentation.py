"""Source selector for the single-period repurchase study view."""

from __future__ import annotations

import streamlit as st

from src.models import MODEL, SAMPLE, Analysis
from src.services import AnalysisService
from src.services.behavior import BehaviorMetrics
from src.services.repurchase import screen
from src.ui import repository
from src.validators import DataValidator


@st.cache_data(show_spinner="Đang đối chiếu hồ sơ gốc…")
def original(sample_time: int, model_time: int) -> Analysis:
    del sample_time, model_time
    raw, quality = DataValidator().read(SAMPLE.read_bytes())
    quality.source = "Mẫu gốc"
    return AnalysisService().analyze("Mẫu gốc", "Kỳ gốc", raw, quality)


def choose_source(title: str) -> None:
    db = repository()
    choices: dict[int, str] = {0: "Dữ liệu gốc · Một kỳ quan sát"}
    choices.update({int(r["id"]): f"{r['period']} · {r['name']} (#{r['id']})" for r in db.list_runs()})
    state = st.session_state
    if state.get("study_id") not in choices:
        state.study_id = 0
    left, right = st.columns([3, 2], vertical_alignment="center")
    left.title(title)
    selected = int(
        right.selectbox(
            "Nguồn phân tích",
            list(choices),
            format_func=lambda item: choices[item],
            index=list(choices).index(state.study_id),
            label_visibility="collapsed",
        )
    )
    state.study_id = selected
    result = db.load(selected) if selected else original(SAMPLE.stat().st_mtime_ns, MODEL.stat().st_mtime_ns)
    simulated = "mô phỏng" in (result.quality.source + result.name).lower()
    source = "Mô phỏng · Chỉ dùng minh họa" if simulated else result.quality.source
    if simulated:
        st.caption(source)
    state.study = screen(BehaviorMetrics.compute(result.rows))
    state.study_source = f"{choices[selected]} · {source}"

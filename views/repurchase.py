"""Consolidated single-period repurchase study view (funnel, audience, experiment)."""

from html import escape
from urllib.parse import quote

import streamlit as st

from src.presentation import choose_source
from src.services.behavior import GROUPS
from src.ui import downloads


def _fmt(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _metric_card(label: str, value: int, path: str) -> str:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="black" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="{path}"/></svg>'
    )
    return (
        f'<div class="stat"><i><span style="mask:url(data:image/svg+xml,{quote(svg)}) '
        f'center/contain no-repeat"></span></i>'
        f"<div><small>{escape(label)}</small><b>{_fmt(value)}</b></div></div>"
    )


choose_source("Nghiên cứu mua lại")
study = st.session_state.study
funnel = study.funnel
total = len(study.data)
once = int(funnel.iloc[0, 0])
selected = study.candidates
count = len(selected)

tab_funnel, tab_audience, tab_experiment = st.tabs(
    ["Phễu sàng lọc", "Phân tích đối tượng", "Kế hoạch thử nghiệm & Xuất file"]
)

with tab_funnel:
    stats = (
        _metric_card(
            "Tổng khách hàng",
            total,
            "M15 21v-2a6 5 0 0 0-12 0v2 M9 3a4 4 0 1 0 .01 0 M16 4q6 4 0 7 M17 14q5 1 5 6",
        )
        + _metric_card("Mua đúng một lần", once, "M3 7h18l-1 14H4L3 7 M8 10V6a4 4 0 0 1 8 0v4")
        + _metric_card("Cần xác minh", count, "M21 11v1a9 9 0 1 1-5-8 M9 11l3 3 9-10")
    )
    lines = ""
    for condition, (kept, lost) in funnel.iterrows():
        width = 100 * kept / max(once, 1)
        lines += (
            f'<div class="line"><span>{escape(str(condition))}</span>'
            f'<div class="track"><i style="width:{width}%"></i></div>'
            f"<b>{_fmt(int(kept))}</b><span>{_fmt(int(lost))}</span></div>"
        )
    losses = funnel["Loại ở bước này"].iloc[1:]
    note = "Chưa có hồ sơ phù hợp. Hãy kiểm tra dữ liệu hoặc chọn kỳ khác."
    if once and losses.max():
        top_reason = escape(str(losses.idxmax()))
        note = (
            f'Sau bước đầu, điều kiện “{top_reason}” loại nhiều nhất '
            f"với <b>{_fmt(int(losses.max()))} khách</b> chưa đạt."
        )
    elif once:
        note = "Tất cả khách mua một lần đều vượt qua các bước tiếp theo."
    share = 100 * count / once if once else 0.0
    percent = f"{share:.1f}%".replace(".", ",") if once else "—"
    action = (
        "Xác minh giao dịch và quyền liên hệ trước khi thử lời nhắc thanh toán hóa đơn trong 30 ngày."
        if count
        else "Tạm dừng tuyển mẫu. Chọn kỳ khác để kiểm tra lại."
    )
    st.html(
        f"""
    <div class="cs">
      <div class="stats">{stats}</div>
      <div class="split">
        <div class="panel">
          <h2>Ai phù hợp để thử nhắc mua lại?</h2>
          <div class="muted">Mỗi bước chỉ xét những khách đã qua bước trước.</div>
          <div class="line head"><span>Điều kiện</span><div></div><b>Còn lại</b><span>Loại</span></div>
          <div>{lines}</div>
          <div class="note">{note}</div>
        </div>
        <div class="focus">
          <div class="eyebrow">TỶ LỆ ĐẠT ĐIỀU KIỆN</div>
          <div class="ring" style="--share:{share}%"><b>{percent}</b></div>
          <strong>{_fmt(count)} trong {_fmt(once)} khách<br>mua đúng một lần</strong>
          <div class="detail">{escape(action)}</div>
        </div>
      </div>
    </div>
    """
    )
    with st.expander("Chất lượng dữ liệu và cách tính"):
        st.dataframe(funnel, use_container_width=True)
        rows = study.data
        st.write(
            f"Trong toàn kỳ, {rows.MINIMUM_PAYMENTS.isna().sum():,} hồ sơ thiếu mức thanh toán "
            f"tối thiểu và {rows.CREDIT_LIMIT.isna().sum():,} hồ sơ thiếu hạn mức. "
            "Mẫu số bằng 0 cũng khiến tỷ lệ không xác định."
        )
        st.caption(
            "Mỗi khách chỉ bị tính loại ở điều kiện đầu tiên chưa đạt. "
            "Số tiền tổng hợp chưa cho biết khách có trả đúng hạn hay không."
        )

with tab_audience:
    outside = int(selected.Cluster.ne(1).sum())
    if count:
        ratio = f"{outside / count:.1%}".replace(".", ",")
        st.html(
            f"""
        <div class="cs"><div class="panel">
          <h2>{count:,} khách đạt điều kiện mua lại</h2>
          <div class="stack"><i style="width:{100 * (count - outside) / count}%"></i></div>
          <div class="duo">
            <div><strong style="color:var(--teal)">{count - outside:,} khách</strong>{escape(GROUPS[1])}</div>
            <div><strong style="color:var(--info)">{outside:,} khách</strong>Các phân khúc khác</div>
          </div>
          <div class="note">Chỉ chọn nhóm mua sắm không thường xuyên sẽ bỏ sót <b>{ratio}</b> số khách đạt điều kiện.</div>
        </div></div>
        """
        )
        with st.expander(f"Xem danh sách {count:,} khách theo phân khúc"):
            st.dataframe(
                study.tables()["Mua lại"].sort_values("Phân khúc").round(1),
                hide_index=True,
                use_container_width=True,
                column_config={"CUST_ID": "Mã khách hàng"},
            )
    else:
        st.info("Không có mã đạt đủ điều kiện ở kỳ này. Bạn vẫn có thể tra lý do từng mã bị loại.")

    with st.container(border=True):
        st.subheader("Kiểm tra một khách hàng")
        ids = selected.index.append(study.data.index.difference(selected.index))
        customer = st.selectbox(
            "Nhập hoặc chọn mã khách hàng trong toàn kỳ",
            ids,
            key=f"customer_{st.session_state.study_id}",
        )
        checks = study.checks.loc[customer]
        if checks.all():
            st.success("Đạt cả 7 điều kiện. Cần kiểm tra quyền liên hệ.")
        else:
            st.warning(f"Điều kiện đầu tiên chưa đạt · {checks.idxmin()}")
        st.dataframe(
            study.evidence([customer]).round(1),
            hide_index=True,
            use_container_width=True,
            column_config={"CUST_ID": "Mã khách hàng"},
        )
        with st.expander("Đối chiếu số liệu gốc"):
            row = study.data.loc[customer]
            st.write(f"Mua một lần {row.ONEOFF_PURCHASES} · Mua trả góp {row.INSTALLMENTS_PURCHASES}")
            st.write(
                row[["PAYMENTS", "MINIMUM_PAYMENTS", "BALANCE", "CREDIT_LIMIT"]].rename(
                    {
                        "PAYMENTS": "Thanh toán",
                        "MINIMUM_PAYMENTS": "Mức tối thiểu",
                        "BALANCE": "Dư nợ",
                        "CREDIT_LIMIT": "Hạn mức",
                    }
                )
            )
    with st.expander("Phương pháp và giới hạn"):
        st.write(
            "Tỷ lệ thanh toán bằng tổng thanh toán chia mức tối thiểu. Mức sử dụng bằng dư nợ chia hạn mức. "
            "Đối chiếu tổng mua với tổng hai phần mua một lần và trả góp. "
            "Chỉ giữ riêng cho trả góp khi R05 đứng đầu danh sách ưu tiên V0 trong kỳ."
        )
        st.write(
            "Bốn nhóm K-Means giúp mô tả và chia mẫu. Các ngưỡng sàng lọc chưa được kiểm chứng bằng phản hồi."
        )

with tab_experiment:
    st.html(
        f"""
    <div class="cs">
      <div class="panel">
        <h2>Thử lời nhắc thanh toán hóa đơn</h2>
        <div class="muted">{count:,} hồ sơ cần xác minh · Chia ngẫu nhiên vào ngày bắt đầu</div>
        <div class="duo" style="margin-top:20px">
          <div class="panel" style="background:var(--info-soft)">
            <strong>A · Đối chứng</strong>Giữ nguyên chăm sóc thường lệ. Không gửi lời nhắc mới.
          </div>
          <div class="panel" style="background:var(--teal-soft)">
            <strong>B · Nhắc qua ứng dụng</strong>“Khi cần trả tiền điện hoặc nước, bạn có thể chọn thẻ trong mục Thanh toán hóa đơn.”
          </div>
        </div>
        <div class="muted" style="margin-top:14px">Tạm dừng chương trình kích hoạt R02 ở cả hai nhánh. Giữ các điều kiện chăm sóc khác như nhau.</div>
      </div>
      <div class="panel" style="margin-top:18px">
        <h2>Sau 30 ngày · Có thêm người mua lại không?</h2>
        <div class="note"><b>Tỷ lệ mua lại</b> = Số người có giao dịch mua mới hợp lệ trong 30 ngày ÷ Tổng số người đã phân vào nhánh</div>
        <p>Tính riêng từng nhánh, kể cả người chưa mở thông báo. So sánh B với A theo điểm phần trăm.</p>
        <div class="muted">Chưa thể tính hiệu quả. Cần ngày phân nhánh và giao dịch tiếp theo của từng khách hàng.</div>
      </div>
    </div>
    """
    )
    if not count:
        st.warning("Chưa có hồ sơ phù hợp. Kế hoạch dưới đây chỉ để tham khảo.")
    with st.expander("Điều kiện triển khai và quyết định mở rộng"):
        st.markdown(
            """
- Kiểm tra giao dịch ban đầu, sự đồng ý nhận tin, kênh liên hệ và lịch chiến dịch.
- Chốt tỷ lệ mua lại nền, mức cải thiện tối thiểu và cỡ mẫu. Bổ sung kỳ tuyển nếu thiếu người.
- Chia ngẫu nhiên theo phân khúc. Với nhóm chỉ có một người, chốt cách gộp tầng trước khi chia.
- Lưu mã khách, nhánh, thời điểm phân nhánh, nhật ký gửi, ngày giao dịch và trạng thái hoàn hoặc hủy.
- Khi cả hai nhánh đã đủ 30 ngày theo dõi, tính tỷ lệ B trừ tỷ lệ A theo điểm phần trăm cùng khoảng tin cậy.
  Đối chiếu mức cải thiện đã chốt, chi phí và tỷ lệ từ chối liên hệ trước khi mở rộng.
"""
        )
    if count:
        st.subheader(f"Danh sách xác minh · {count:,} mã")
        tables = study.tables()
        tables["Mua lại"]["Nguồn"] = st.session_state.study_source
        st.caption("CSV gồm các mã đạt đủ điều kiện và số liệu đối chiếu. Excel có thêm bảng các bước chọn.")
        downloads(tables, f"mua_lai_{st.session_state.study_id}")

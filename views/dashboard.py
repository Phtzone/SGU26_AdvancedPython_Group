"""Executive banking portfolio overview dashboard."""

from html import escape

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.briefing_ui import (
    GOALS,
    campaign_order,
    contribution_chart,
    decision_panel,
    experiment_notes,
    report_style,
)
from src.models import METRICS
from src.services.behavior import SegmentProfiler
from src.services.briefing import number, percent
from src.services.campaigns import DEFAULTS, RecommendationEngine, campaign_data, periods
from src.ui import COLORS, GROUPS, repository, select_run


def _compact_amount(value: float) -> str:
    if abs(value) >= 1_000_000:
        return f"{number(value / 1_000_000, 2)} triệu"
    if abs(value) >= 1_000:
        return f"{number(value / 1_000, 1)} nghìn"
    return number(value, 1)


def show_plain_summary(data: pd.DataFrame, rows: pd.DataFrame, profile: pd.DataFrame, group: int | None) -> None:
    """Render a 1-sentence plain-Vietnamese executive takeaway for non-technical readers."""
    top_row = profile.loc[profile["Đóng góp chi tiêu (%)"].idxmax()] if group is None else profile.loc[profile.Cluster == group].iloc[0]
    top_name = str(top_row["Nhóm"])
    top_spend = number(float(top_row["Đóng góp chi tiêu (%)"]), 1)
    valid_pay = rows["PaymentRatio"].dropna()
    under_min = int((valid_pay < 1).sum())
    under_rate = percent(under_min / len(valid_pay)) if len(valid_pay) else "—"
    scope_text = f"nhóm {GROUPS[group]}" if group is not None else f"toàn bộ {number(len(data))} khách hàng"
    st.html(
        f'<div style="background:#eef7f6;border-left:4px solid #087f76;border-radius:10px;'
        f'padding:13px 16px;margin:4px 0 14px;color:#102d42;font-size:15px;line-height:1.5">'
        f"<strong>Tóm tắt nhanh:</strong> Trong {escape(scope_text)}, nhóm <b>{escape(top_name)}</b> "
        f"tạo ra <b>{top_spend}%</b> tổng doanh số mua sắm. Hiện có <b>{number(under_min)} khách hàng</b> "
        f"({escape(under_rate)} số người có dữ liệu sao kê) đang thanh toán thấp hơn mức tối thiểu và cần ưu tiên theo dõi."
        f"</div>"
    )


def show_portfolio_kpis(rows: pd.DataFrame, total: int, previous: pd.DataFrame | None) -> None:
    """Render 5 top-level banking portfolio KPI cards in plain Vietnamese."""
    n_customers = len(rows)
    total_spend = float(rows["PURCHASES"].sum())
    total_balance = float(rows["BALANCE"].sum())
    total_limit = float(rows["CREDIT_LIMIT"].sum())
    port_util = total_balance / total_limit if total_limit > 0 else float("nan")
    valid_pay = rows["PaymentRatio"].dropna()
    under_min_count = int((valid_pay < 1).sum())
    under_min_rate = under_min_count / len(valid_pay) if len(valid_pay) else float("nan")
    missing_pay = n_customers - len(valid_pay)

    def _delta_html(current: float, prior_val: float | None) -> str:
        if prior_val is None or pd.isna(prior_val) or pd.isna(current):
            return ""
        diff = current - prior_val
        sign = "+" if diff > 0 else ""
        cls = "delta-pos" if diff >= 0 else "delta-neg"
        return f' · <span class="{cls}">{sign}{_compact_amount(diff)}</span>'

    prior_n = len(previous) if previous is not None else None
    prior_spend = float(previous["PURCHASES"].sum()) if previous is not None else None
    prior_balance = float(previous["BALANCE"].sum()) if previous is not None else None

    cust_sub = (
        f"Chiếm {percent(n_customers / total)} danh mục"
        if n_customers < total
        else f"{number(int(rows.PURCHASES.eq(0).sum()))} người chưa mua sắm"
    )
    if prior_n is not None:
        diff_n = n_customers - prior_n
        sign_n = "+" if diff_n > 0 else ""
        cust_sub = f"{sign_n}{number(diff_n)} người so với kỳ trước"

    spend_sub = f"Trung bình {number(rows['PURCHASES'].mean(), 0)} / người" + _delta_html(total_spend, prior_spend)
    bal_sub = f"Trung bình {number(rows['BALANCE'].mean(), 0)} / người" + _delta_html(total_balance, prior_balance)
    util_val = percent(port_util) if pd.notna(port_util) else "—"
    util_med = rows["Utilization"].median()
    util_sub = f"Mức phổ biến: {percent(float(util_med))}" if pd.notna(util_med) else "Chưa có dữ liệu hạn mức"
    util_cls = "warn" if pd.notna(port_util) and port_util > 0.55 else ""

    risk_val = percent(under_min_rate) if pd.notna(under_min_rate) else "—"
    if len(valid_pay):
        missing_note = f" ({number(missing_pay)} thiếu sao kê)" if missing_pay > 0 else ""
        risk_sub = f"{number(under_min_count)} / {number(len(valid_pay))} KH có sao kê{missing_note}"
    else:
        risk_sub = "Chưa có dữ liệu thanh toán"
    risk_cls = "risk" if pd.notna(under_min_rate) and under_min_rate >= 0.25 else "warn"

    cards = [
        ("", "Số lượng khách hàng", f"{number(n_customers)} KH", cust_sub),
        ("accent", "Tổng doanh số mua sắm", _compact_amount(total_spend), spend_sub),
        ("", "Tổng dư nợ hiện tại", _compact_amount(total_balance), bal_sub),
        (util_cls, "Tỷ lệ dùng hạn mức", util_val, util_sub),
        (risk_cls, "Trả dưới mức tối thiểu", risk_val, risk_sub),
    ]
    html_cards = "".join(
        f'<div class="bank-kpi {cls}">'
        f'<div class="kpi-label">{escape(label)}</div>'
        f'<div class="kpi-val">{escape(val)}</div>'
        f'<div class="kpi-sub">{sub}</div>'
        f"</div>"
        for cls, label, val, sub in cards
    )
    st.html(f'<div class="bank-kpis">{html_cards}</div>')


def show_utilization_bands(rows: pd.DataFrame) -> None:
    """Render banking credit-utilization risk-band horizontal bar chart."""
    bands = SegmentProfiler.utilization_bands(rows)
    high_risk = bands.iloc[-1]
    st.html(
        '<div class="bank-section-tag">MỨC ĐỘ AN TOÀN HẠN MỨC THẺ</div>'
        f'<div style="font-size:19px;font-weight:720;color:#0f2940;margin-bottom:4px">'
        f"{number(int(high_risk['Số KH']))} khách hàng ({number(float(high_risk['Tỷ trọng (%)']), 1)}%) "
        f"đang dùng trên 80% hạn mức được cấp</div>"
    )
    band_colors = ["#94A3B8", "#3869B1", "#D97706", "#C2410C"]
    fig = go.Figure(
        go.Bar(
            y=bands["Mức sử dụng"],
            x=bands["Tỷ trọng (%)"],
            orientation="h",
            marker_color=band_colors,
            text=[
                f"{number(int(c))} KH ({number(float(p), 1)}%)"
                for c, p in zip(bands["Số KH"], bands["Tỷ trọng (%)"], strict=True)
            ],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}<br>%{customdata[0]:,} KH · %{x:.1f}%<br>Tổng dư nợ: %{customdata[1]:,.0f}<extra></extra>",
            customdata=bands[["Số KH", "Tổng dư nợ"]].to_numpy(),
        )
    )
    max_pct = max(float(bands["Tỷ trọng (%)"].max()), 1.0)
    fig.update_layout(
        height=245,
        margin=dict(l=0, r=90, t=12, b=8),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(range=[0, max_pct * 1.38], visible=False, fixedrange=True),
        yaxis=dict(autorange="reversed", fixedrange=True, tickfont=dict(size=13, color="#15344a")),
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.caption("Khách dùng trên 80% hạn mức thường chịu áp lực tài chính cao hơn và dễ phát sinh nợ quá hạn.")


def show_spending_vs_cash(rows: pd.DataFrame, data: pd.DataFrame, group: int | None) -> None:
    """Compare retail purchase volume vs cash-advance volume across segments."""
    grouped = data.groupby("Cluster")[["PURCHASES", "CASH_ADVANCE"]].sum().reset_index()
    grouped["Phân khúc"] = grouped["Cluster"].map(dict(enumerate(GROUPS)))
    grouped = grouped.sort_values("PURCHASES", ascending=True)
    scope_purchases = float(rows["PURCHASES"].sum())
    scope_cash = float(rows["CASH_ADVANCE"].sum())
    cash_share = scope_cash / (scope_purchases + scope_cash) if (scope_purchases + scope_cash) > 0 else 0.0
    scope_label = f"nhóm {GROUPS[group].lower()}" if group is not None else "toàn danh mục"
    st.html(
        '<div class="bank-section-tag">MUA SẮM QUẸT THẺ VS RÚT TIỀN MẶT</div>'
        f'<div style="font-size:19px;font-weight:720;color:#0f2940;margin-bottom:4px">'
        f"Rút tiền mặt chiếm {percent(cash_share)} tổng giao dịch của {escape(scope_label)}</div>"
    )
    fig = go.Figure()
    fig.add_bar(
        y=grouped["Phân khúc"],
        x=grouped["PURCHASES"],
        name="Mua sắm quẹt thẻ",
        orientation="h",
        marker_color="#087F76",
        text=[_compact_amount(float(v)) for v in grouped["PURCHASES"]],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}<br>Mua sắm: %{x:,.0f}<extra></extra>",
    )
    fig.add_bar(
        y=grouped["Phân khúc"],
        x=grouped["CASH_ADVANCE"],
        name="Rút / ứng tiền mặt",
        orientation="h",
        marker_color="#D97706",
        text=[_compact_amount(float(v)) for v in grouped["CASH_ADVANCE"]],
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}<br>Rút tiền mặt: %{x:,.0f}<extra></extra>",
    )
    max_val = max(float(grouped[["PURCHASES", "CASH_ADVANCE"]].to_numpy().max()), 1.0)
    fig.update_layout(
        barmode="group",
        height=245,
        margin=dict(l=0, r=75, t=44, b=8),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=1.18, yanchor="bottom", x=0, font=dict(size=12)),
        xaxis=dict(range=[0, max_val * 1.32], visible=False, fixedrange=True),
        yaxis=dict(fixedrange=True, tickfont=dict(size=13, color="#15344a")),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.caption("Rút tiền mặt từ thẻ tín dụng thường chịu phí và lãi ngay lập tức, là tín hiệu cần theo dõi rủi ro.")


def show_behavior_signals(rows: pd.DataFrame) -> None:
    """Render semantic behavior and risk indicators (teal for activity, amber/rust for risk)."""
    indicators = [
        ("Có phát sinh mua sắm", "PURCHASES", rows.PURCHASES > 0, "#087F76"),
        ("Có mua hàng trả góp", "INSTALLMENTS_PURCHASES", rows.INSTALLMENTS_PURCHASES > 0, "#3869B1"),
        ("Có rút / ứng tiền mặt", "CASH_ADVANCE", rows.CASH_ADVANCE > 0, "#D97706"),
        ("Dùng trên 80% hạn mức", "Utilization", rows.Utilization > 0.8, "#C2410C"),
        ("Thanh toán dưới mức tối thiểu", "PaymentRatio", rows.PaymentRatio < 1, "#C2410C"),
    ]
    items: list[str] = []
    for label, field, mask, color in indicators:
        valid = int(rows[field].count())
        count = int(mask.sum())
        if valid:
            rate = count / valid
            items.append(
                f'<div class="bank-bar-row">'
                f'<div class="row-head"><span>{escape(label)}</span>'
                f"<strong>{percent(rate)}</strong></div>"
                f'<div class="row-track"><div class="row-fill" style="width:{rate * 100:.1f}%;background:{color}"></div></div>'
                f'<div style="font-size:12px;color:#5a7184;margin-top:2px">{number(count)} / {number(valid)} khách hàng</div>'
                f"</div>"
            )
        else:
            items.append(
                f'<div class="bank-bar-row"><div class="row-head"><span>{escape(label)}</span><span>Chưa có dữ liệu</span></div></div>'
            )
    st.html('<div class="bank-bar-list">' + "".join(items) + "</div>")
    st.caption("Màu xanh thể hiện mức độ sử dụng thẻ tích cực; màu cam/đỏ là các dấu hiệu rủi ro cần chú ý.")


report_style()
db = repository()
runs = db.list_runs()
if not runs:
    st.title("Báo cáo tổng quan danh mục thẻ")
    st.info("Bắt đầu với 8.950 khách hàng mẫu hoặc tải dữ liệu CSV của bạn để lập báo cáo danh mục.")
    st.page_link("views/analysis.py", label="Tạo phân tích đầu tiên", icon=":material/add_chart:")
    st.stop()

heading, period_col, segment_col = st.columns([1.45, 1, 1], vertical_alignment="center")
heading.subheader("Báo cáo tổng quan danh mục thẻ")
with period_col:
    selected = select_run(runs)
result, previous, oldest = periods(db, selected)
data = campaign_data(result, previous, oldest)
options = {"Toàn danh mục": None, **{GROUPS[i]: i for i in sorted(data.Cluster.unique())}}
group = options[segment_col.selectbox("Xem theo nhóm khách hàng", list(options))]
rows = data if group is None else data[data.Cluster == group]
prior = previous.rows if previous else None
if previous and group is not None:
    prior = prior[prior.Cluster == group]
source = result.quality.source if result.quality.source != "Chưa ghi nhận nguồn" else result.name
versions = db.rule_versions()
version = st.session_state.get("rule_id", next(iter(versions), 0))
matches = RecommendationEngine(versions.get(version, DEFAULTS)).recommend(rows)
ranked = campaign_order(matches)
profile = SegmentProfiler.profile(data)
context = f"So sánh với kỳ {previous.period}" if previous else "Dữ liệu 1 kỳ"
st.caption(f"Nguồn: {source} · Đang xem: {number(len(rows))} khách hàng · {context} · Đơn vị tiền tệ theo tệp gốc")

# Plain-language executive takeaway
show_plain_summary(data, rows, profile, group)

# Tier 1: Executive Portfolio KPI Strip
show_portfolio_kpis(rows, len(data), prior)

# Tier 2: Portfolio Concentration + Priority Action Panel
left, right = st.columns([1.27, 1], gap="large")
with left:
    with st.container(border=True):
        contribution_chart(profile, group)
        st.caption("So sánh trực tiếp tỷ lệ số người (xanh dương) và tỷ lệ doanh số chi tiêu (xanh ngọc) của từng nhóm.")
with right:
    if ranked.empty:
        st.info("Chưa có chiến dịch phù hợp với các điều kiện hiện tại.")
    else:
        choices = {f"{GOALS[key]} ({number(count)} KH)": key for key, count in ranked.items()}
        code = choices[st.selectbox("Hành động nên ưu tiên", list(choices))]
        decision_panel(rows, matches, code)
        with st.expander("Vì sao chọn nhóm này? Cách kiểm tra hiệu quả"):
            experiment_notes(rows, matches, code)
        if st.button("Mở danh sách khách hàng đề xuất", icon=":material/groups:"):
            st.session_state.marketing_context = (selected, group, code)
            st.switch_page("views/marketing.py")

# Tier 3: Banking Risk & Volume Mix
risk_col, mix_col = st.columns(2, border=True)
with risk_col:
    show_utilization_bands(rows)
with mix_col:
    show_spending_vs_cash(rows, data, group)

# Tier 4: Multi-period Trend / Pareto Concentration + Behavioral Risk Signals
trend_col, signal_col = st.columns([1.25, 1], border=True)
with trend_col:
    if previous:
        st.subheader("Tỷ trọng khách hàng qua các kỳ")
        trend = db.trend(result.version)
        trend = trend[(trend.period < result.period) | (trend.id == selected)]
        trend = trend.drop_duplicates(["period", "cluster"], keep="last")
        trend["Nhóm"] = trend.cluster.map(dict(enumerate(GROUPS)))
        if group is not None:
            trend = trend[trend.cluster == group]
        fig = px.line(
            trend,
            x="period",
            y="percentage",
            color="Nhóm",
            markers=True,
            color_discrete_map=dict(zip(GROUPS, COLORS, strict=True)),
            labels={"percentage": "Tỷ trọng (%)", "period": "Kỳ"},
        )
        fig.update_layout(
            legend_orientation="h",
            height=270,
            margin=dict(t=10, b=0, l=0, r=10),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            yaxis=dict(gridcolor="#edf2f7"),
        )
        fig.update_xaxes(type="category")
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    else:
        st.subheader("Phân bố chi tiêu")
        curve = SegmentProfiler.pareto(rows)
        if curve.empty:
            st.caption("Kỳ này chưa ghi nhận chi tiêu trong phạm vi đã chọn.")
        else:
            fraction = float(curve.loc[curve["% chi tiêu"] >= 80, "% khách hàng"].iloc[0])
            st.write(f"**Top {number(fraction, 1)}% khách hàng** chi tiêu nhiều nhất đã tạo ra **80% tổng doanh số**.")
            fig = px.area(curve, x="% khách hàng", y="% chi tiêu", color_discrete_sequence=["#087F76"])
            fig.add_hline(y=80, line_dash="dot", line_color="#64748B")
            fig.add_vline(x=fraction, line_dash="dot", line_color="#64748B")
            fig.add_annotation(
                x=fraction,
                y=80,
                text=f"Top {number(fraction, 1)}% KH → 80% doanh số",
                showarrow=True,
                arrowhead=2,
                ax=45,
                ay=25,
                bgcolor="#ffffff",
                bordercolor="#087F76",
                font=dict(size=12, color="#0f2940"),
            )
            fig.update_layout(
                height=240,
                margin=dict(t=8, b=0, l=0, r=10),
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                yaxis=dict(gridcolor="#edf2f7", tickvals=[0, 20, 40, 60, 80, 100]),
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
        st.caption("Khi lưu thêm kỳ mới ở mục Phân tích mới, biểu đồ sẽ tự chuyển sang theo dõi xu hướng qua các tháng.")
with signal_col:
    st.subheader("Tín hiệu sức khỏe danh mục")
    show_behavior_signals(rows)

# Tier 5: Financial Ledger & Customer Detail Tabs
tab_ledger, tab_customers = st.tabs(["Bảng tổng hợp tài chính theo nhóm", "Danh sách khách hàng chi tiết"])
with tab_ledger:
    ledger = SegmentProfiler.financial_ledger(data)
    st.caption("Tổng hợp số lượng khách hàng, tổng chi tiêu, dư nợ, rút tiền mặt và tỷ lệ rủi ro (có dòng Tổng danh mục ở cuối).")
    st.dataframe(
        ledger.round(1),
        hide_index=True,
        use_container_width=True,
        column_config={
            "Số KH": st.column_config.NumberColumn(format="%d"),
            "Tỷ trọng KH (%)": st.column_config.NumberColumn(format="%.1f%%"),
            "Tổng chi tiêu": st.column_config.NumberColumn(format="%.0f"),
            "Tỷ trọng chi tiêu (%)": st.column_config.NumberColumn(format="%.1f%%"),
            "Tổng dư nợ": st.column_config.NumberColumn(format="%.0f"),
            "Tỷ trọng dư nợ (%)": st.column_config.NumberColumn(format="%.1f%%"),
            "Tổng ứng tiền": st.column_config.NumberColumn(format="%.0f"),
            "Sử dụng hạn mức (%)": st.column_config.NumberColumn(format="%.1f%%"),
            "TT < tối thiểu (%)": st.column_config.NumberColumn(format="%.1f%%"),
        },
    )
    with st.expander("Xem chi tiết thông số kỹ thuật & trung vị hành vi"):
        st.dataframe(profile.round(2), hide_index=True, use_container_width=True)
        st.caption(f"Phiên bản mô hình: {result.version[:12]} · Quy tắc V{version} · {result.quality.missing} ô dữ liệu trống khi nhập")
with tab_customers:
    labels = {
        "CUST_ID": "Mã khách hàng",
        "Persona": "Phân khúc",
        "BALANCE": "Dư nợ",
        "PURCHASES": "Chi tiêu",
        "CREDIT_LIMIT": "Hạn mức",
        "PAYMENTS": "Thanh toán",
        "CASH_ADVANCE": "Rút tiền mặt",
    }
    display = rows.reset_index()
    display["Persona"] = display.Cluster.map(dict(enumerate(GROUPS)))
    st.dataframe(
        display[["CUST_ID", "Cluster", "Persona", *METRICS]].rename(columns=labels).round(1),
        use_container_width=True,
        hide_index=True,
        column_config={"Cluster": None},
    )

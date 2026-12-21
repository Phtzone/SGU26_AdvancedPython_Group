import plotly.graph_objects as go
import streamlit as st

from src.briefing_ui import GOALS, decision_panel, experiment_notes, report_style
from src.services.behavior import GROUPS, SEGMENT_PLANS
from src.services.briefing import number, percent
from src.services.campaigns import RULES, CampaignAnalyzer, RecommendationEngine, campaign_data, periods
from src.theme import PALETTE
from src.ui import COLORS, downloads, repository, rule_editor, rule_selector, select_run


def campaign_chart(summary):
    ranked = summary.sort_values("Ưu tiên", ascending=True)
    figure = go.Figure()
    for title, counts, color in [
        ("Ưu tiên", ranked["Ưu tiên"], PALETTE.campaign_stack[0]),
        ("Ưu tiên chiến dịch khác", ranked["Đủ điều kiện"] - ranked["Ưu tiên"], PALETTE.campaign_stack[1]),
    ]:
        figure.add_bar(
            y=ranked["Chiến dịch"], x=counts, name=title, orientation="h",
            marker_color=color, width=0.55,
            hovertemplate="%{y}<br>" + title + " · %{x:,} khách hàng<extra></extra>",
        )
    figure.update_traces(texttemplate="%{x:,}", textposition="inside", insidetextanchor="middle",
                         textangle=0)
    figure.update_layout(
        barmode="stack", height=max(275, 44 * len(ranked) + 90),
        uniformtext=dict(minsize=11, mode="hide"),
        legend=dict(orientation="h", y=1.04, x=0, yanchor="bottom", font_size=12, traceorder="normal"),
        margin=dict(l=0, r=5, t=50, b=25),
        xaxis=dict(rangemode="tozero", tickformat=",d", nticks=5, fixedrange=True),
        yaxis=dict(fixedrange=True, automargin=True),
    )
    return figure


def audience_chart(audience):
    counts = audience.Cluster.value_counts().sort_values(ascending=True)
    total = max(int(counts.sum()), 1)
    figure = go.Figure(
        go.Bar(
            y=[GROUPS[i] for i in counts.index],
            x=counts.values,
            orientation="h",
            marker_color=[COLORS[i] for i in counts.index],
            text=[f"{int(v):,} ({100 * v / total:.1f}%)" for v in counts.values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}<br>%{x:,} khách hàng<extra></extra>",
        )
    )
    max_val = max(float(counts.max()), 1.0)
    figure.update_layout(
        height=230,
        margin=dict(l=0, r=70, t=8, b=8),
        showlegend=False,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(range=[0, max_val * 1.32], visible=False, fixedrange=True),
        yaxis=dict(fixedrange=True, tickfont=dict(size=12, color=PALETTE.text_primary)),
    )
    st.plotly_chart(figure, use_container_width=True, config={"displayModeBar": False})
    st.caption(f"Tổng đối tượng ưu tiên: {len(audience):,} khách hàng (trục gốc bằng 0).")


def segment_strategy(data, cluster):
    group = data[data.Cluster == cluster]
    goal, action, kpi = SEGMENT_PLANS[cluster]
    st.markdown(f"**C{cluster} · {GROUPS[cluster]} — {goal}**")
    st.caption(f"{len(group):,} khách hàng · Chi tiêu trung vị {group.PURCHASES.median():,.2f}"
               f" · Tần suất mua sắm trung vị {group.PURCHASES_FREQUENCY.median():.1%}")
    st.write(action)
    st.caption(f"KPI đề xuất · {kpi}")


report_style()
st.title("Cấu hình chiến dịch")
st.caption("Các luật ở đây dùng cho phân tích mở rộng. Nghiên cứu mua lại luôn dùng ưu tiên mặc định V0.")
db = repository()
initial_run, initial_group, initial_code = st.session_state.get("marketing_context", (None, None, None))
period_col, version_col, segment_col = st.columns([1.2, 1, 1.2])
with period_col:
    run_id = select_run(db.list_runs(), default_id=initial_run)
with version_col:
    version, settings = rule_selector(db)
current, previous, oldest = periods(db, run_id)
data = campaign_data(current, previous, oldest)
segments = sorted(data.Cluster.unique().tolist())
options = {"Tất cả phân khúc": None, **{GROUPS[i]: i for i in segments}}
group_index = segments.index(initial_group) + 1 if initial_group in segments else 0
cluster = options[segment_col.selectbox("Phân khúc", list(options), index=group_index)]
scope = data if cluster is None else data[data.Cluster == cluster]
matches = RecommendationEngine(settings).recommend(scope)
priority = matches[matches["Ưu tiên"]]
summary = CampaignAnalyzer.summary(matches).sort_values("Ưu tiên", ascending=False)
campaigns = {f"{GOALS[row['Luật']]} · {number(row['Ưu tiên'])} người": row["Luật"]
             for _, row in summary.iterrows()}
if campaigns:
    codes = list(campaigns.values())
    code_index = codes.index(initial_code) if initial_code in codes else 0
    code = campaigns[st.selectbox("Mục tiêu thử nghiệm, xếp theo số người ưu tiên",
                                  list(campaigns), index=code_index)]
    eligible = matches[matches["Luật"] == code]
    targeted = eligible[eligible["Ưu tiên"]]
    strategy, audience = st.columns([1, 1.18], gap="large")
    with strategy:
        decision_panel(scope, matches, code)
    with audience:
        st.subheader("Nên bắt đầu từ nhóm nào?")
        if targeted.empty:
            st.write("Tất cả khách hàng thỏa điều kiện đã có chiến dịch khác được ưu tiên hơn.")
        else:
            if len(targeted) == len(eligible):
                st.write(f"**{number(len(targeted))} khách hàng** phù hợp với chiến dịch này.")
            else:
                st.write(f"Trong **{number(len(eligible))} người** thỏa điều kiện, "
                         f"**{number(len(targeted))} người** được ưu tiên cho chiến dịch này.")
            distribution = targeted.Cluster.value_counts()
            for i, count in distribution.items():
                st.progress(count / len(targeted),
                            text=f"{GROUPS[i]} · {number(count)} người ({percent(count / len(targeted))})")
            st.caption("Tỷ lệ tính trên danh sách ưu tiên của chiến dịch. Quy mô cho biết số người có thể "
                       "tiếp cận, hiệu quả cần được đo qua thử nghiệm.")
    with st.expander("Căn cứ chọn khách hàng và cách đo hiệu quả"):
        experiment_notes(scope, matches, code)
    if previous:
        st.caption(f"Đối chiếu {previous.period} · {previous.name} với {current.period} · {current.name}.")
    else:
        st.caption("Chỉ có dữ liệu một kỳ. Các chiến dịch cần lịch sử thay đổi chưa được xét.")
else:
    st.info("Chưa có khách hàng phù hợp. Đổi phân khúc hoặc điều chỉnh ngưỡng ở phần Bộ luật.")

details, overall, strategies, rules = st.tabs(
    ["Danh sách mục tiêu", "So sánh chiến dịch", "Định hướng phân khúc", "Bộ luật"]
)
with rules:
    rule_editor(db, version, settings)
    st.caption("Khi nhiều luật cùng khớp, hệ thống ưu tiên hỗ trợ thanh toán trước ưu đãi. "
               "Các luật dưới đây xếp theo thứ tự ưu tiên.")
    if not oldest:
        st.info("R08 cần ba tháng liên tiếp của cùng mô hình.")
    for rule in RULES:
        _, condition = rule.evaluate(scope, settings)
        with st.expander(f"{rule.code} · {rule.title}"):
            st.write(condition)
            st.write(rule.action)
            st.caption(f"KPI đề xuất · {rule.kpi}")

with strategies:
    if cluster is None and not priority.empty:
        mix = priority.groupby(["Chiến dịch", "Cluster"]).size().unstack(fill_value=0)
        mix = mix.reindex(index=summary["Chiến dịch"], columns=segments, fill_value=0)
        st.subheader("Khách hàng ưu tiên theo phân khúc")
        matrix = go.Figure(go.Heatmap(
            x=[f"C{i}" for i in segments], y=mix.index, z=mix.values,
            texttemplate="%{z:,}", colorscale=list(PALETTE.heatmap_scale), zmin=0,
            showscale=False, xgap=3, ygap=3,
            hovertemplate="%{x} · %{y}<br>%{z:,} khách hàng<extra></extra>",
        ))
        matrix.update_layout(height=60 + 44 * len(mix), xaxis_side="top",
                             yaxis=dict(autorange="reversed", automargin=True),
                             margin=dict(t=35, b=5, l=0, r=0))
        st.plotly_chart(matrix, use_container_width=True, config={"displayModeBar": False})
    for i in segments if cluster is None else [cluster]:
        with st.container(border=True):
            segment_strategy(data, i)

with overall:
    metrics = st.columns(3, border=True)
    metrics[0].metric("Khách hàng phù hợp", number(len(priority)))
    metrics[1].metric("Tỷ lệ đủ điều kiện", percent(len(priority) / len(scope)),
                      help=f"Tính trên {number(len(scope))} khách hàng trong phạm vi đang chọn.")
    metrics[2].metric("Phù hợp nhiều chiến dịch", number((matches.CUST_ID.value_counts() > 1).sum()))
    if not matches.empty:
        rank, distribution_col = st.columns([1.65, 1], border=True)
        with rank:
            st.subheader("Quy mô chiến dịch")
            st.plotly_chart(campaign_chart(summary), use_container_width=True, config={"displayModeBar": False})
            st.caption("Mỗi người chỉ có một chiến dịch ưu tiên. Phần màu nhạt là những người "
                       "đã được ưu tiên cho chiến dịch khác.")
        with distribution_col:
            if cluster is None:
                st.subheader("Cơ cấu khách hàng")
                audience_chart(priority)
            else:
                st.subheader("Hướng tiếp cận")
                segment_strategy(data, cluster)
        st.dataframe(summary, hide_index=True, use_container_width=True,
                     column_order=["Chiến dịch", "Ưu tiên", "Đủ điều kiện", "KPI đề xuất", "Luật"])
with details:
    if matches.empty:
        st.stop()
    choices = ["Chiến dịch đang xem", "Tất cả chiến dịch"]
    if not targeted.empty and cluster is None:
        choices.insert(0, "Nhóm đề xuất thử nghiệm")
    scope_label = st.radio("Đối tượng", choices, horizontal=True)
    selected = matches if scope_label == "Tất cả chiến dịch" else eligible
    if scope_label == "Nhóm đề xuất thử nghiệm":
        selected = targeted[targeted.Cluster == targeted.groupby("Cluster").size().idxmax()]
    elif st.checkbox("Chỉ hiện chiến dịch ưu tiên của mỗi khách hàng", value=True):
        selected = selected[selected["Ưu tiên"]]
    st.caption(f"{number(len(selected))} đề xuất sau khi lọc")
    display = selected.assign(Cluster=selected.Cluster.map(dict(enumerate(GROUPS))))
    st.dataframe(display, hide_index=True, use_container_width=True,
                 column_config={"Cluster": "Phân khúc", "CUST_ID": "Mã khách hàng", "KPI đề xuất": "Chỉ số theo dõi"},
                 column_order=["CUST_ID", "Cluster", "Chiến dịch", "Quan sát", "Điều kiện",
                               "Hành động", "KPI đề xuất", "Luật", "Ưu tiên"])
    downloads({"Đối tượng": selected, "Tổng hợp": summary}, f"campaigns_{run_id}_v{version}")

"""Summaries for presenting the selected cohort, independent of Streamlit."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.services.behavior import GROUPS
from src.services.campaigns import DEFAULT_REGISTRY, RuleRegistry


def number(value: float | int, decimals: int = 0) -> str:
    """Format a number using Vietnamese thousands/decimal separators."""
    return f"{value:,.{decimals}f}".translate(str.maketrans(".,", ",."))


def percent(fraction: float) -> str:
    """Format a ratio in [0, 1] as a Vietnamese percentage string."""
    return number(100 * fraction, 1) + "%"


@dataclass(frozen=True)
class CampaignBrief:
    """Structured executive brief for a single campaign rule."""

    title: str
    audience: str
    evidence: str
    action: str
    measurement: str
    count: int
    priority_count: int


def spending_summary(profile: pd.DataFrame, focus: int | None) -> tuple[str, str]:
    """Generate headline and detail copy describing spending contribution."""
    shares = profile["Đóng góp chi tiêu (%)"]
    if shares.isna().all():
        return "Kỳ này chưa ghi nhận chi tiêu", "Có thể so sánh số khách hàng giữa các nhóm."
    row = profile.loc[shares.idxmax()] if focus is None else profile.loc[profile.Cluster == focus].iloc[0]
    group = str(row["Nhóm"]).lower()
    spend = float(row["Đóng góp chi tiêu (%)"])
    population = float(row["Tỷ trọng (%)"])
    headline = f"Nhóm {group} đóng góp {number(spend, 1)}% tổng chi tiêu"
    detail = f"{number(row['Số KH'])} người, chiếm {number(population, 1)}% khách hàng toàn kỳ."
    ratio = spend / population
    if len(profile) > 1:
        detail += f" Mỗi người chi tiêu trung bình bằng {number(ratio, 2)} lần mức chung."
    return headline, detail


def campaign_brief(
    data: pd.DataFrame,
    matches: pd.DataFrame,
    code: str,
    registry: RuleRegistry = DEFAULT_REGISTRY,
) -> CampaignBrief | None:
    """Pick the largest segment by priority count, without inferring campaign lift."""
    rule = registry.by_code(code)
    eligible = matches.loc[matches["Luật"].eq(code)]
    priority = eligible.loc[eligible["Ưu tiên"]]
    if priority.empty:
        return None
    counts = priority.groupby("Cluster").size()
    group = int(counts.idxmax())
    target = data.loc[priority.loc[priority.Cluster == group, "CUST_ID"]]
    size = len(target)
    audience = f"{number(size)} khách hàng thuộc nhóm {GROUPS[group].lower()}"
    total = int(data.Cluster.eq(group).sum())
    evidence = f"Trong nhóm này, {percent(size / total)} được ưu tiên cho chiến dịch."
    if total < len(data) and rule.cluster is None:
        other = (len(priority) - size) / (len(data) - total)
        evidence += f" Ở các nhóm còn lại, tỷ lệ này là {percent(other)}."
    if rule.field is None:
        evidence += f" {rule.brief_observation()}"
    else:
        typical = percent(abs(float(target[rule.field].median())))
        evidence += f" {rule.brief_observation(typical)} (trung vị của {number(size)} người)."
    return CampaignBrief(rule.title, audience, evidence, rule.action, rule.kpi, size, len(priority))

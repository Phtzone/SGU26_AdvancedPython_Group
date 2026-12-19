"""Summaries for presenting the selected cohort, independent of Streamlit."""
from dataclasses import dataclass

from src.services.behavior import GROUPS
from src.services.campaigns import RULES


def number(value, decimals=0):
    return f"{value:,.{decimals}f}".translate(str.maketrans(".,", ",."))


def percent(fraction):
    return number(100 * fraction, 1) + "%"


@dataclass(frozen=True)
class CampaignBrief:
    title: str
    audience: str
    evidence: str
    action: str
    measurement: str
    count: int
    priority_count: int


def spending_summary(profile, focus):
    shares = profile["Đóng góp chi tiêu (%)"]
    if shares.isna().all():
        return "Kỳ này chưa ghi nhận chi tiêu", "Có thể so sánh số khách hàng giữa các nhóm."
    row = profile.loc[shares.idxmax()] if focus is None else profile.loc[profile.Cluster == focus].iloc[0]
    group = row["Nhóm"].lower()
    spend = row["Đóng góp chi tiêu (%)"]
    population = row["Tỷ trọng (%)"]
    headline = f"Nhóm {group} đóng góp {number(spend, 1)}% tổng chi tiêu"
    detail = f"{number(row['Số KH'])} người, chiếm {number(population, 1)}% khách hàng toàn kỳ."
    ratio = spend / population
    if len(profile) > 1:
        detail += f" Mỗi người chi tiêu trung bình bằng {number(ratio, 2)} lần mức chung."
    return headline, detail


def campaign_brief(data, matches, code):
    """Pick the largest segment by priority count, without inferring campaign lift."""
    rule = next(item for item in RULES if item.code == code)
    eligible = matches.loc[matches["Luật"].eq(code)]
    priority = eligible.loc[eligible["Ưu tiên"]]
    if priority.empty:
        return None
    counts = priority.groupby("Cluster").size()
    group = counts.idxmax()
    target = data.loc[priority.loc[priority.Cluster == group, "CUST_ID"]]
    size = len(target)
    audience = f"{number(size)} khách hàng thuộc nhóm {GROUPS[group].lower()}"
    total = data.Cluster.eq(group).sum()
    evidence = f"Trong nhóm này, {percent(size / total)} được ưu tiên cho chiến dịch."
    if total < len(data) and getattr(rule, "cluster", None) is None:
        other = (len(priority) - size) / (len(data) - total)
        evidence += f" Ở các nhóm còn lại, tỷ lệ này là {percent(other)}."
    if code == "R08":
        evidence += " Chi tiêu của từng người giảm hai tháng liên tiếp."
    else:
        typical = percent(abs(target[rule.field].median()))
        observations = {
            "R04": f"Số tiền thanh toán bằng {typical} mức tối thiểu",
            "R03": f"Khách hàng đã dùng {typical} hạn mức",
            "R06": f"Số tiền ứng trước tăng {typical}",
            "R01": f"Chi tiêu giảm {typical}",
            "R02": f"Tần suất mua sắm là {typical}",
            "R05": f"Mua trả góp chiếm {typical} chi tiêu",
            "R07": f"Chi tiêu tăng {typical} và số tiền thanh toán không giảm",
        }
        evidence += f" {observations[code]} (trung vị của {number(size)} người)."
    return CampaignBrief(rule.title, audience, evidence, rule.action, rule.kpi, size, len(priority))

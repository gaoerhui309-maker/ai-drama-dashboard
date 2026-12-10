"""业务计算模块：上线周期、IAP 评级、渠道评级、综合发行评级、授权判断。

所有阈值来自 config/rating_rules.yaml，不在代码中硬编码。
综合发行评级与 operation_status 完全独立。
"""

from __future__ import annotations

from typing import Any

from .config_loader import load_rating_rules


def compute_cycle(launch_days: int | None, launch_status: str | None = None) -> str:
    """上线周期分级。

    边界：3 属于 0-3天，7 属于 3-7天，14 属于 7-14天，30 属于 14-30天。
    未上线/缺失返回专门状态，不返回负天数。
    """
    rules = load_rating_rules()
    if launch_status == "not_yet_launched":
        return rules["special_cycle_codes"]["not_yet_launched"]
    if launch_days is None:
        return rules["special_cycle_codes"]["unknown"]
    for rule in rules["cycles"]:
        lo, hi = rule["min_days"], rule["max_days"]
        lower_ok = lo is None or (launch_days >= lo if rule["min_inclusive"] else launch_days > lo)
        upper_ok = hi is None or (launch_days <= hi if rule["max_inclusive"] else launch_days < hi)
        if lower_ok and upper_ok:
            return rule["code"]
    return rules["special_cycle_codes"]["unknown"]


def next_review_date(stat_date, cycle: str):
    """根据周期给出下次复核日期；stat_date 为空时返回 None。"""
    if stat_date is None:
        return None
    rules = load_rating_rules()
    offsets = {c["code"]: c["next_review_offset_days"] for c in rules["cycles"]}
    offset = offsets.get(cycle)
    if offset is None:
        return None
    from datetime import timedelta
    return stat_date + timedelta(days=offset)


def _compare(value: float, op: str, threshold: float) -> bool:
    return value > threshold if op == ">" else value >= threshold


def evaluate_iap(rec: dict[str, Any], cycle: str) -> dict[str, Any]:
    """IAP 评级：按周期选择唯一规则；严格大于阈值。

    返回 {iap_result, iap_rule_id, iap_rule_label, iap_eval_detail}
    缺少任一必需指标时返回“数据不足”，不推测、不按 0 处理。
    """
    rules = load_rating_rules()
    day = rec.get("launch_days")
    if day is None or cycle in (rules["special_cycle_codes"]["not_yet_launched"],
                                rules["special_cycle_codes"]["unknown"]):
        return {
            "iap_result": rules["iap_result_values"]["insufficient_data"],
            "iap_rule_id": None,
            "iap_rule_label": None,
            "iap_eval_detail": "上线周期未知或未上线，无法套用 IAP 规则",
        }

    rule_by_cycle = {r["cycle"]: r for r in rules["iap_rules"]}
    if day > 30:
        rule = rule_by_cycle["30天以上"]
    elif day > 7:
        rule = rule_by_cycle["7-14天"]
    elif day > 3:
        rule = rule_by_cycle["3-7天"]
    elif day >= 0:
        rule = rule_by_cycle["0-3天"]
    else:
        rule = None

    if rule is None:
        return {
            "iap_result": rules["iap_result_values"]["insufficient_data"],
            "iap_rule_id": None, "iap_rule_label": None,
            "iap_eval_detail": "无匹配规则",
        }

    cond = rule["conditions"]
    spend = rec.get(cond["spend_field"])
    roi = rec.get(cond["roi_field"])
    if spend is None or roi is None:
        missing = [f for f, v in ((cond["spend_field"], spend), (cond["roi_field"], roi)) if v is None]
        return {
            "iap_result": rules["iap_result_values"]["insufficient_data"],
            "iap_rule_id": rule["id"],
            "iap_rule_label": rule["label"],
            "iap_eval_detail": f"缺少指标：{', '.join(missing)}",
        }

    spend_ok = _compare(float(spend), cond["spend_op"], float(cond["spend_value"]))
    roi_ok = _compare(float(roi), cond["roi_op"], float(cond["roi_value"]))
    qualified = spend_ok and roi_ok
    detail = (
        f"{cond['spend_field']}={spend} {cond['spend_op']} {cond['spend_value']} -> {spend_ok}; "
        f"{cond['roi_field']}={roi} {cond['roi_op']} {cond['roi_value']} -> {roi_ok}"
    )
    if cond.get("spend_proxy_for"):
        detail += f"（{cond['spend_proxy_for']} 无数据源，使用 {cond['spend_field']} 代理，待业务确认）"
    return {
        "iap_result": rules["iap_result_values"]["qualified" if qualified else "not_qualified"],
        "iap_rule_id": rule["id"],
        "iap_rule_label": rule["label"],
        "iap_eval_detail": detail,
    }


def grade_channel(channel: str, value: Any) -> tuple[str | None, str | None]:
    """按《分渠道播放分级标准》评级。

    返回 (grade, alert)。无法归类（如 YT 恰好 30000）返回 (None, 原因)。
    """
    rules = load_rating_rules()
    cfg = rules["channel_grading"][channel]
    if value is None:
        return None, None
    num = float(value)
    for t in cfg["thresholds"]:
        lo, hi = t["min"], t["max"]
        lower_ok = lo is None or (num >= lo if t["min_inclusive"] else num > lo)
        upper_ok = hi is None or (num <= hi if t["max_inclusive"] else num < hi)
        if lower_ok and upper_ok:
            return t["grade"], None
    return None, f"{cfg['label']}播放量 {int(num)} 未落入任何标准区间（边界待确认）"


def evaluate_channels(rec: dict[str, Any]) -> dict[str, Any]:
    results: dict[str, Any] = {}
    alerts: list[str] = []
    for channel in ["tt_native", "tt_mini", "yt"]:
        cfg = load_rating_rules()["channel_grading"][channel]
        grade, alert = grade_channel(channel, rec.get(cfg["metric"]))
        results[f"{channel}_grade"] = grade
        if alert:
            alerts.append(alert)
    return {"channel_grades": results, "channel_alerts": alerts}


def compute_composite_grade(rec: dict[str, Any]) -> tuple[str | None, str | None]:
    """综合发行评级：优先实际评级，缺失时用预评级并标注来源。"""
    cfg = load_rating_rules()["composite_grade"]
    actual = rec.get(cfg["prefer"])
    if actual not in (None, ""):
        return actual, "actual_release_grade"
    pre = rec.get(cfg["fallback"])
    if pre not in (None, ""):
        return pre, cfg["fallback_label"]
    return cfg["unknown_label"], None


def license_allows(scope: Any, purpose: str) -> tuple[bool, str]:
    """IAA / 商务评估的授权范围判断。

    授权范围缺失时一律不进入（block），并说明原因。
    """
    rules = load_rating_rules()["license_scope"]
    if scope in (None, ""):
        return False, "授权范围缺失，按保守策略不进入"
    allowed = rules[f"{purpose}_allowed"]
    blocked = rules[f"{purpose}_blocked"]
    if scope in allowed:
        return True, f"授权范围 {scope} 允许"
    if scope in blocked:
        return False, f"授权范围 {scope} 不允许"
    return False, f"授权范围 {scope} 未在白名单内，按保守策略不进入"


def apply_ratings(rec: dict[str, Any]) -> dict[str, Any]:
    """对单条清洗后剧目应用全部业务评级，返回新增字段（不修改原对象）。"""
    cycle = compute_cycle(rec.get("launch_days"), rec.get("launch_status"))
    iap = evaluate_iap(rec, cycle)
    channels = evaluate_channels(rec)
    composite, grade_source = compute_composite_grade(rec)

    out = {
        "cycle": cycle,
        "iap_result": iap["iap_result"],
        "iap_rule_id": iap["iap_rule_id"],
        "iap_rule_label": iap["iap_rule_label"],
        "iap_eval_detail": iap["iap_eval_detail"],
        **channels["channel_grades"],
        "composite_grade": composite,
        "grade_source": grade_source,
        "next_review_date": next_review_date(rec.get("stat_date"), cycle),
        "_channel_alerts": channels["channel_alerts"],
    }
    return out

"""动态运营决策模块。

输出九类运营状态（外加常规观察兜底），每部剧生成：
  operation_status / operation_action / operation_reason /
  next_review_date / data_quality_status

综合发行评级与运营状态独立存储：本模块绝不改写 composite_grade。
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from .config_loader import load_rating_rules
from .rating import license_allows

ANOMALY_FLAGS = {
    "duplicate_records": "存在重复记录",
    "stat_date_inconsistent": "跨表统计日期不一致",
    # launch_date_after_stat_date 不再统一作为异常：
    #   无消耗 -> 待上线；已有消耗 -> 日期异常（在 determine_operation_tags 中单独处理）
    "revenue_parse_failed": "收入字段解析失败",
    # revenue_is_lower_bound（"$500+"）是合法业务记法，不作为数据异常，
    # 仅在 quality_flags / alerts 中提示，避免掩盖真实业务决策。
    "iap_daily_spend_parse_failed": "消耗解析失败",
}

REVIEW_FLAGS = {
    "fuzzy_candidate_needs_review": "存在模糊匹配候选，需人工确认是否同一剧目",
    "unmatched_or_single_source": "单表孤立记录，未跨表确认",
    "stat_date_missing": "统计日期缺失，无法计算周期",
    "first_launch_date_missing": "首发上线日期缺失",
    "iaa_days_unavailable_missing_stat_date": "IAA 天数因统计日期缺失无法计算",
}

ACTIONS = {
    "数据异常剧": "先修复/确认数据，再进入评级与投放决策",
    "待上线": "排期已定但未到上线日且无消耗；暂不进入 IAA/商务池，上线后再复核",
    "待人工确认剧": "人工核对剧名映射与缺失字段，确认后再评级",
    "首发黑马": "追加投放预算，进入 3-7 天观察池并每日复盘 ROI0",
    "IAP测出剧": "维持/加码投放，7 天后按累计 ROI 决定是否冲刺",
    "爆款冲刺剧": "集中资源冲刺，按渠道评级优化素材与分发",
    "成熟期优质剧": "转入长线运营，评估版权与商务合作机会",
    "商务评估剧": "提交商务评估，核对授权范围后推进发行合作",
    "IAA候选剧": "进入 IAA 观察池；缺少 IAA 收入/消耗数据，不得宣称转型成功",
    "综合低效剧": "缩减投放，保留自然流观察，14 天后复评",
    "常规观察": "按既定节奏观察，下个周期复核",
}


def _has_spend(rec: dict[str, Any]) -> bool:
    """是否已有消耗。null 与 0 均视为无消耗。"""
    spend = rec.get("iap_total_spend")
    return spend is not None and float(spend) > 0


def determine_operation_tags(rec: dict[str, Any]) -> list[dict[str, str]]:
    """返回该剧命中的全部运营标签（可多于一个）。"""
    tags: list[dict[str, str]] = []
    flags = set(rec.get("quality_flags") or [])
    rules = load_rating_rules()
    not_yet_launched = rec.get("launch_status") == "not_yet_launched"
    has_spend = _has_spend(rec)

    # ---- 数据异常：未上线且无消耗改为“待上线”，不算异常 ----
    reasons = [desc for flag, desc in ANOMALY_FLAGS.items() if flag in flags]
    reasons += rec.get("_channel_alerts") or []
    if not_yet_launched:
        if has_spend:
            reasons.append("上线日期晚于统计日期但已有消耗，日期异常需核查")
    elif "launch_date_after_stat_date" in flags:
        reasons.append("上线日期晚于统计日期且状态非未上线，日期异常需核查")
    if reasons:
        tags.append({"code": "数据异常剧", "reason": "；".join(reasons)})

    # ---- 待上线：排期已定、未到上线日且无任何消耗 ----
    if not_yet_launched and not has_spend:
        tags.append({
            "code": "待上线",
            "reason": f"首发上线日期 {rec.get('first_launch_date')} 晚于统计日期 "
                      f"{rec.get('stat_date')} 且无消耗，尚未进入投放期",
        })

    # ---- 待人工确认 ----
    review_reasons = [desc for flag, desc in REVIEW_FLAGS.items() if flag in flags]
    if review_reasons:
        tags.append({"code": "待人工确认剧", "reason": "；".join(review_reasons)})

    # ---- IAP 业务规则 ----
    rule_map = {
        "iap_black_horse_0_3d": "首发黑马",
        "iap_test_3_7d": "IAP测出剧",
        "iap_sprint_7d": "爆款冲刺剧",
        "iap_mature_30d": "成熟期优质剧",
    }
    if rec.get("iap_result") == "达标" and rec.get("iap_rule_id") in rule_map:
        tags.append({
            "code": rule_map[rec["iap_rule_id"]],
            "reason": f"IAP 规则达标（{rec.get('iap_rule_label')}）：{rec.get('iap_eval_detail')}",
        })

    # ---- IAA / 商务：未到上线日的剧一律不提前进入 ----
    if not not_yet_launched:
        allowed, license_reason = license_allows(rec.get("license_scope"), "iaa_candidate")
        if allowed and rec.get("iaa_date") is not None:
            tags.append({
                "code": "IAA候选剧",
                "reason": f"存在 IAA 日期且 {license_reason}；"
                          "但源数据无 IAA 实际收入/消耗，不可宣称 IAA 转型成功",
            })

    grade = rec.get("composite_grade") or ""
    if not not_yet_launched:
        allowed_biz, biz_reason = license_allows(rec.get("license_scope"), "business_eval")
        grade_rank = {"S+": 6, "S": 5, "S-": 4, "A+": 4, "A": 3, "A-": 2, "B": 1, "C": 0}
        if allowed_biz and grade_rank.get(grade, -1) >= 3 and rec.get("release_channels"):
            tags.append({
                "code": "商务评估剧",
                "reason": f"综合发行评级 {grade} 且 {biz_reason}，已有发行渠道记录",
            })

    # ---- 综合低效：ROI 上限 + 自然流 S/A 排除，避免误判潜力剧 ----
    low_cfg = rules["low_efficiency"]
    roi = rec.get("iap_roi")
    high_grades = set(low_cfg["natural_flow_high_grades"])
    strong_channels = [
        ch for ch in low_cfg["natural_flow_channels"] if rec.get(ch) in high_grades
    ]
    low_ok = (
        rec.get("launch_status") == "launched"
        and (not low_cfg["require_iap_not_qualified"] or rec.get("iap_result") == "未达标")
        and grade in low_cfg["grade_whitelist"]
        and roi is not None
        and float(roi) < low_cfg["roi_max_exclusive"]
    )
    if low_ok and not strong_channels:
        tags.append({
            "code": "综合低效剧",
            "reason": f"综合发行评级 {grade}，IAP 未达标，ROI={roi}"
                      f"<{low_cfg['roi_max_exclusive']}，且各渠道自然流均未达 S/A 级",
        })
    elif low_ok and strong_channels:
        # 不判低效，但保留一条说明，便于人工追溯为何被排除
        tags.append({
            "code": "常规观察",
            "reason": f"虽 ROI={roi}<{low_cfg['roi_max_exclusive']} 且评级为 {grade}，"
                      f"但 {'/'.join(strong_channels)} 达 S/A 级自然流，不判低效",
        })

    if not tags:
        tags.append({"code": "常规观察", "reason": "未命中任何专项决策规则"})
    return tags


def decide_operations(rec: dict[str, Any]) -> dict[str, Any]:
    """为一部剧生成最终运营决策字段。"""
    tags = determine_operation_tags(rec)
    rules = load_rating_rules()
    priority = {x["code"]: x["priority"] for x in rules["operation_categories"]}
    primary = min(tags, key=lambda t: priority.get(t["code"], 999))["code"]

    next_review = rec.get("next_review_date")
    if rec.get("launch_status") == "not_yet_launched" and rec.get("first_launch_date"):
        offset = rules["not_yet_launched"]["next_review_offset_days_after_launch"]
        next_review = rec["first_launch_date"] + dt.timedelta(days=offset)

    return {
        "operation_status": primary,
        "operation_tags": [t["code"] for t in tags],
        "operation_action": ACTIONS[primary],
        "operation_reason": "；".join(f"[{t['code']}] {t['reason']}" for t in tags),
        "next_review_date": next_review,
        "data_quality_status": rec.get("data_quality_status"),
        # 明确分离：综合发行评级来自评级模块，运营状态来自本模块
        "composite_grade": rec.get("composite_grade"),
    }


def summarize_operations(records: list[dict[str, Any]]) -> dict[str, Any]:
    from collections import Counter
    counter = Counter(r["operation_status"] for r in records)
    items: dict[str, list[str]] = {code: [] for code in counter}
    for rec in records:
        items.setdefault(rec["operation_status"], []).append(rec["drama_id"])
    return {
        "by_status": dict(counter),
        "drama_ids_by_status": items,
        "categories": [
            {"code": x["code"], "priority": x["priority"], "count": counter.get(x["code"], 0)}
            for x in load_rating_rules()["operation_categories"]
        ],
    }

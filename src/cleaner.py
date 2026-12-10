"""数据清洗模块。

实现：日期标准化 / 空值与 / 占位处理 / 数值类型 / ROI 统一 / 重复检测 /
统计日期检查 / 上线日期异常 / 跨表匹配（由 matcher 完成后传入）/ 数据质量评级。

硬性约束：
  - 缺失数据一律 null，绝不自动转 0。
  - 数值相同的两条记录不自动删除，只打标记。
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from .config_loader import load_rating_rules
from .matcher import DramaIdentity
from .utils import (
    days_between,
    dedupe,
    is_missing,
    jsonable,
    parse_date,
    parse_duration_minutes,
    parse_roi,
    to_number,
)

# 由原始行合并到标准剧目时的字段分组
METRIC_FIELDS = [
    "iap_publish_date", "iap_views", "iap_avg_watch_min", "iap_total_revenue_raw",
    "iap_total_revenue", "iap_total_spend", "iap_cpi", "iap_roi", "iap_roi0",
    "iap_roi3", "iap_roi7", "iaa_tt_mini_views", "iaa_test_views",
    "tt_native_valid_views", "yt_valid_views", "yt_avg_watch_min",
]
MASTER_FIELDS = [
    "drama_type", "license_scope", "copyright_owner", "approval_status",
    "online_status", "release_channels", "risk_flag", "audience_gender",
    "synopsis", "asset_link", "actual_release_grade", "pre_release_grade",
    "title_operational", "title_overseas_plan", "title_actual", "script_name",
]
DATE_FIELDS = ["first_launch_date", "iaa_date", "iap_publish_date"]


def _pick(rows: list[dict[str, Any]], field: str) -> Any:
    """按来源优先级取第一个非空值。发行总表优先提供主数据，明细表提供指标。"""
    ordered = sorted(rows, key=lambda r: 0 if r["source_sheet"] == "发行总表" else 1)
    for row in ordered:
        v = row.get(field)
        if not is_missing(v):
            return v
    return None


def _pick_metric(rows: list[dict[str, Any]], field: str) -> Any:
    """指标优先取海外表（唯一有 IAP 数据的表），其次取最新统计日期。"""
    ordered = sorted(
        rows,
        key=lambda r: (0 if r["source_sheet"] == "海外ai本土剧" else 1,
                       -(parse_date(r.get("stat_date")) or dt.date.min).toordinal()),
    )
    for row in ordered:
        v = row.get(field)
        if not is_missing(v):
            return v
    return None


def _contains_placeholder(row: dict[str, Any]) -> bool:
    raw = row.get("raw_values") or {}
    return any(is_missing(v) and v is not None for v in raw.values())


def clean_identity(
    identity: DramaIdentity,
    duplicate_ids: set[str],
) -> dict[str, Any]:
    """把一个身份（可能跨多表多行）清洗为一条标准剧目记录。"""
    rows = identity.rows
    flags: list[str] = []

    # ---- 主数据 ----
    rec: dict[str, Any] = {
        "drama_id": identity.drama_id,
        "title": identity.canonical_name,
        "title_operational": None,
        "title_overseas_plan": None,
        "title_actual": None,
        "script_name": None,
        "name_variants": identity.name_variants,
        "match_source": identity.match_source,
        "drama_type": None,
        "license_scope": None,
        "copyright_owner": None,
        "approval_status": None,
        "online_status": None,
        "release_channels": None,
        "risk_flag": None,
        "audience_gender": None,
        "synopsis": None,
        "asset_link": None,
        "source_sheets": sorted({r["source_sheet"] for r in rows}),
        "source_rows": [r["source_row"] for r in rows],
        "stat_dates_seen": [],
        "stat_date": None,
        "first_launch_date": None,
        "iaa_date": None,
        "launch_days": None,
        "iaa_days": None,
        "launch_status": None,
        "actual_release_grade": None,
        "pre_release_grade": None,
        "composite_grade": None,
        "grade_source": None,
        "iap_publish_date": None,
        "iap_views": None,
        "iap_avg_watch_min": None,
        "iap_total_revenue_raw": None,
        "iap_total_revenue": None,
        "iap_total_spend": None,
        "iap_cpi": None,
        "iap_roi": None,
        "iap_roi0": None,
        "iap_roi3": None,
        "iap_roi7": None,
        "iaa_tt_mini_views": None,
        "iaa_test_views": None,
        "tt_native_valid_views": None,
        "yt_valid_views": None,
        "yt_avg_watch_min": None,
        "iaa_actual_revenue": None,
        "iaa_actual_spend": None,
        "iaa_transition_success": None,
        "iap_daily_spend": None,
        "quality_flags": [],
        "data_quality_status": None,
    }

    for f in MASTER_FIELDS:
        rec[f] = _pick(rows, f)

    # 展示用剧名：取源表原值（保留正常空格与大小写）。
    # identity.canonical_name 仅用于匹配，已去除空格并小写，不能直接展示。
    rec["title"] = (
        _pick(rows, "title_operational")
        or _pick(rows, "title_overseas_plan")
        or _pick(rows, "title_actual")
        or _pick(rows, "script_name")
        or identity.canonical_name
    )
    rec["title_match_key"] = identity.canonical_name

    # ---- 日期标准化 ----
    for f in DATE_FIELDS:
        rec[f] = parse_date(_pick_metric(rows, f)) if f != "first_launch_date" else parse_date(_pick(rows, f))
    for f in ["first_launch_date", "iaa_date", "iap_publish_date"]:
        val = rec[f]
        if val is not None and not isinstance(val, dt.date):
            val = parse_date(val)
            rec[f] = val
            if val is None:
                flags.append(f"{f}_parse_failed")

    stat_dates = [parse_date(r.get("stat_date")) for r in rows]
    stat_dates = [d for d in stat_dates if d]
    rec["stat_dates_seen"] = sorted({d.isoformat() for d in stat_dates})
    if stat_dates:
        rec["stat_date"] = max(stat_dates)
        if len(set(stat_dates)) > 1:
            flags.append("stat_date_inconsistent")
    else:
        flags.append("stat_date_missing")

    # ---- 上线周期：缺失不补 0，未来上线不算负天数 ----
    delta = days_between(rec["first_launch_date"], rec["stat_date"])
    if rec["first_launch_date"] is None:
        flags.append("first_launch_date_missing")
        rec["launch_status"] = "unknown"
    elif rec["stat_date"] is None:
        rec["launch_status"] = "unknown"
    elif delta < 0:
        rec["launch_days"] = None
        rec["launch_status"] = "not_yet_launched"
        flags.append("launch_date_after_stat_date")
    else:
        rec["launch_days"] = delta
        rec["launch_status"] = "launched"

    if rec["iaa_date"] and rec["stat_date"]:
        iaa_delta = days_between(rec["iaa_date"], rec["stat_date"])
        rec["iaa_days"] = iaa_delta if iaa_delta >= 0 else None
        if iaa_delta is not None and iaa_delta < 0:
            flags.append("iaa_date_after_stat_date")
    elif rec["iaa_date"] and not rec["stat_date"]:
        flags.append("iaa_days_unavailable_missing_stat_date")

    # ---- 指标清洗 ----
    raw_revenue = _pick_metric(rows, "iap_total_revenue_raw")
    rec["iap_total_revenue_raw"] = raw_revenue
    rec["iap_total_revenue"] = to_number(raw_revenue)
    for f in ["iap_views", "iap_total_spend", "iap_cpi", "iaa_tt_mini_views",
              "iaa_test_views", "tt_native_valid_views", "yt_valid_views"]:
        rec[f] = to_number(_pick_metric(rows, f))
    for f in ["iap_avg_watch_min", "yt_avg_watch_min"]:
        # YT 列的 General 格式小数是 Excel 时间序列值（如 0.669444 = 16.07 分钟）；
        # IAP 列的小数是真实分钟（如 0.22 分钟），不做 ×24 转换。
        rec[f] = parse_duration_minutes(
            _pick_metric(rows, f), excel_time_serial=(f == "yt_avg_watch_min")
        )
    for f in ["iap_roi", "iap_roi0", "iap_roi3", "iap_roi7"]:
        rec[f] = parse_roi(_pick_metric(rows, f))
    rec["iap_publish_date"] = parse_date(_pick_metric(rows, "iap_publish_date"))

    if raw_revenue is not None and rec["iap_total_revenue"] is None:
        flags.append("revenue_parse_failed")
    if isinstance(raw_revenue, str) and "+" in raw_revenue:
        flags.append("revenue_is_lower_bound")
    # 当日消耗源表不存在：保留 null，不把总消耗伪装成当日消耗
    rec["iap_daily_spend"] = None
    flags.append("iap_daily_spend_source_missing")

    # ---- 跨表 / 重复 / 模糊标记 ----
    if identity.drama_id in duplicate_ids:
        flags.append("duplicate_records")
    if identity.review_candidates:
        flags.append("fuzzy_candidate_needs_review")
    if identity.unmatched_reason:
        flags.append("unmatched_or_single_source")
    if any(_contains_placeholder(r) for r in rows):
        flags.append("placeholder_present")

    rec["quality_flags"] = dedupe(flags)
    rec["data_quality_status"] = grade_quality(rec)
    return rec


def grade_quality(rec: dict[str, Any]) -> str:
    """数据质量评级 A/B/C/D（与业务评级无关）。"""
    rules = load_rating_rules()
    critical = rules["data_quality"]["critical_fields"]
    missing_critical = [f for f in critical if rec.get(f) in (None, "", [])]
    # drama_id 一定存在；title 可能为空
    grade = "A"

    if missing_critical:
        grade = "C" if len(missing_critical) == 1 else "D"
    flags = set(rec.get("quality_flags") or [])
    if "stat_date_inconsistent" in flags or "duplicate_records" in flags or "fuzzy_candidate_needs_review" in flags:
        grade = "C" if grade != "D" else "D"
    if "launch_date_after_stat_date" in flags:
        grade = "D"
    if grade == "A" and "placeholder_present" in flags:
        grade = "B"
    return grade


def clean_all(
    result: dict[str, Any],
) -> list[dict[str, Any]]:
    duplicate_ids = {d["drama_id"] for d in result["duplicates"]}
    return [clean_identity(identity, duplicate_ids) for identity in result["identities"]]


def collect_quality_stats(records: list[dict[str, Any]], match_result: dict[str, Any]) -> dict[str, Any]:
    from collections import Counter
    flags: Counter[str] = Counter()
    for rec in records:
        for f in rec["quality_flags"]:
            flags[f] += 1
    issue_names = {
        "stat_date_missing": "统计日期缺失",
        "stat_date_inconsistent": "统计日期不一致",
        "launch_date_after_stat_date": "上线日期晚于统计日期",
        "first_launch_date_missing": "首发上线日期缺失",
        "duplicate_records": "重复记录",
        "placeholder_present": "存在 / 等占位符",
        "fuzzy_candidate_needs_review": "模糊匹配待人工确认",
        "unmatched_or_single_source": "单表孤立记录",
        "iap_daily_spend_source_missing": "当日消耗字段无数据源",
        "iaa_days_unavailable_missing_stat_date": "IAA天数因统计日期缺失无法计算",
        "revenue_is_lower_bound": "收入为下界估计（$xxx+）",
        "iaa_date_after_stat_date": "IAA日期晚于统计日期",
        "revenue_parse_failed": "收入字段解析失败",
    }
    date_notes = [
        f"海外ai本土剧统计日期 2026-12-09；国内ai仿真剧 2026-12-11；国内真人剧统计日期列全空。",
        f"上线日期晚于对应统计日期的剧目：{flags['launch_date_after_stat_date']} 条（标记为未上线，不计算负天数）。",
        f"统计日期缺失剧目：{flags['stat_date_missing']} 条。",
        f"同一剧目跨表统计日期不一致：{flags['stat_date_inconsistent']} 条。",
    ]
    missing_metrics = [
        "IAA 实际收入与消耗：源表仅有 IAA 播放量，无法评估 IAA 转型是否成功。",
        "当日消耗：源表仅有“总消耗”，0-3 天规则使用总消耗作为代理，需业务确认。",
        "国内ai仿真剧 / 国内真人剧的渠道播放量、发行定级、预评级列几乎全空，无法评级。",
        "国内真人剧“实际上线剧名”列全空，无法使用优先级 4 匹配。",
        "《重复剧集更新》表为空，历史改名映射无数据源。",
        "发行总表 F/K/L/P/Q/R/S/X-AD 等列含义未确认（UNMAPPED），未进入标准模型。",
    ]
    return {
        "issues": {issue_names.get(k, k): v for k, v in flags.most_common()},
        "grade_counts": dict(Counter(r["data_quality_status"] for r in records)),
        "duplicate_groups": len(match_result["duplicates"]),
        "duplicate_rows": sum(len(d["source_rows"]) for d in match_result["duplicates"]),
        "matched_dramas": sum(1 for r in records if len(r["source_sheets"]) > 1),
        "unmatched_dramas": len(match_result["unmatched"]),
        "fuzzy_candidates": len(match_result["review_candidates"]),
        "date_notes": date_notes,
        "missing_metrics": missing_metrics,
    }

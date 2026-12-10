"""看板专用精简数据构建器。

从 pipeline 产出的完整 data.json 中只保留前端展示所需字段：
  - 丢弃 zh 冗余镜像、raw_values 等调试字段、跨表匹配原始细节
  - 保留剧目标识、筛选维度、IAP 指标、渠道评级、运营决策、简介等展示字段
  - 所有缺失值仍为 null，不做任何补齐或猜测
"""

from __future__ import annotations

from typing import Any


def _compact_drama(d: dict[str, Any]) -> dict[str, Any]:
    iap = d.get("iap") or {}
    ch = d.get("channels") or {}
    aliases = [
        d.get("title_operational"), d.get("title_overseas_plan"),
        d.get("title_actual"), d.get("script_name"),
    ]
    aliases.extend(d.get("name_variants") or [])
    seen: set[str] = set()
    clean_aliases = [a for a in aliases if isinstance(a, str) and a and not (a in seen or seen.add(a))]

    return {
        "drama_id": d.get("drama_id"),
        "title": d.get("title"),
        "script_name": d.get("script_name"),
        "aliases": clean_aliases,
        "drama_type": d.get("drama_type"),
        "license_scope": d.get("license_scope"),
        "copyright_owner": d.get("copyright_owner"),
        "stat_date": d.get("stat_date"),
        "first_launch_date": d.get("first_launch_date"),
        "iaa_date": d.get("iaa_date"),
        "launch_status": d.get("launch_status"),
        "launch_days": d.get("launch_days"),
        "cycle": d.get("cycle"),
        "iap": {
            "views": iap.get("iap_views"),
            "avg_watch_min": iap.get("iap_avg_watch_min"),
            "total_revenue": iap.get("iap_total_revenue"),
            "total_spend": iap.get("iap_total_spend"),
            "cpi": iap.get("iap_cpi"),
            "roi": iap.get("iap_roi"),
            "roi0": iap.get("iap_roi0"),
            "roi3": iap.get("iap_roi3"),
            "roi7": iap.get("iap_roi7"),
            "result": iap.get("iap_result"),
            "rule_label": iap.get("iap_rule_label"),
            "eval_detail": iap.get("iap_eval_detail"),
        },
        "channels": {
            "tt_native_grade": ch.get("tt_native_grade"),
            "tt_mini_grade": ch.get("tt_mini_grade"),
            "yt_grade": ch.get("yt_grade"),
            "tt_native_valid_views": ch.get("tt_native_valid_views"),
            "tt_mini_views": ch.get("iaa_tt_mini_views"),
            "yt_valid_views": ch.get("yt_valid_views"),
            "yt_avg_watch_min": ch.get("yt_avg_watch_min"),
        },
        "composite_grade": d.get("composite_grade"),
        "grade_source": d.get("grade_source"),
        "pre_release_grade": d.get("pre_release_grade"),
        "actual_release_grade": d.get("actual_release_grade"),
        "operation_status": d.get("operation_status"),
        "operation_tags": d.get("operation_tags") or [],
        "operation_action": d.get("operation_action"),
        "operation_reason": d.get("operation_reason"),
        "next_review_date": d.get("next_review_date"),
        "data_quality_status": d.get("data_quality_status"),
        "quality_flags": d.get("quality_flags") or [],
        "synopsis": d.get("synopsis"),
        "asset_link": d.get("asset_link"),
    }


def build_dashboard_data(full: dict[str, Any]) -> dict[str, Any]:
    """构造前端看板使用的精简 data.json。"""
    meta = full.get("meta") or {}
    summary = full.get("summary") or {}
    quality = (summary.get("quality_stats") or {})

    channel_summary: dict[str, Any] = {}
    for code, src in (full.get("channel_summary") or {}).items():
        channel_summary[code] = {
            "metric_label": src.get("metric_label"),
            "grade_counts": src.get("grade_counts") or {},
            "thresholds": [
                {"grade": t.get("grade"), "raw": t.get("raw"), "min": t.get("min"), "max": t.get("max")}
                for t in (src.get("thresholds") or [])
            ],
            "missing_value_count": src.get("missing_value_count"),
        }

    return {
        "meta": {
            "version": meta.get("version"),
            "generated_at": meta.get("generated_at"),
            "source_type": meta.get("source_type"),
            "source_file": meta.get("source_file"),
            "sheets_scanned": meta.get("sheets_scanned") or [],
            "rule_version": meta.get("rule_version"),
            "missing_value_policy": meta.get("missing_value_policy"),
            "feishu_status": meta.get("feishu_status"),
        },
        "summary": {
            "total_dramas": summary.get("total_dramas"),
            "by_drama_type": summary.get("by_drama_type") or {},
            "by_cycle": summary.get("by_cycle") or {},
            "by_iap_result": summary.get("by_iap_result") or {},
            "cross_sheet_matched": summary.get("cross_sheet_matched"),
            "quality_grade_counts": quality.get("grade_counts") or {},
            "missing_metrics": quality.get("missing_metrics") or [],
        },
        "cycles": full.get("cycles") or [],
        "channel_summary": channel_summary,
        "operations": {
            "by_status": (full.get("operations") or {}).get("by_status") or {},
        },
        "alerts": full.get("alerts") or [],
        "dramas": [_compact_drama(d) for d in (full.get("dramas") or [])],
    }

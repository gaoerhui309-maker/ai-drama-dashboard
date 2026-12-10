"""第一阶段完整流水线：Excel -> 画像 -> 匹配 -> 清洗 -> 评级 -> 运营决策 -> data.json。"""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .config_loader import load_field_mapping, load_rating_rules, load_feishu_schema
from .datasource import DataSource, build_datasource
from .cleaner import clean_all, collect_quality_stats
from .matcher import match_dramas, write_match_outputs
from .operations import decide_operations, summarize_operations
from .profiler import build_profile, build_quality_report
from .rating import apply_ratings
from .utils import iso_date, jsonable

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def run_pipeline(
    excel_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    reports_dir: str | Path | None = None,
    source_type: str = "excel",
) -> dict[str, Any]:
    """执行完整流水线，返回生成的 data.json 内容。"""
    excel_path = excel_path or PROJECT_ROOT / "input" / "数据总表.xlsx"
    output_dir = Path(output_dir or PROJECT_ROOT / "output")
    reports_dir = Path(reports_dir or PROJECT_ROOT / "reports")
    output_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    ds: DataSource = build_datasource(source_type, excel_path)
    try:
        # 1) 全量画像
        profile_summary = build_profile(ds, reports_dir)

        # 2) 加载标准行
        rows_by_sheet = ds.load_sheets()
        ds.load_grading_standard()

        # 3) 剧目统一匹配
        match_result = match_dramas(rows_by_sheet)
        write_match_outputs(match_result, output_dir)

        # 4) 数据清洗
        records = clean_all(match_result)

        # 5) 业务评级 + 运营决策
        dramas: list[dict[str, Any]] = []
        for rec in records:
            ratings = apply_ratings(rec)
            merged = {**rec, **ratings}
            decision = decide_operations(merged)
            merged.update(decision)
            merged["_channel_alerts"] = ratings.get("_channel_alerts", [])

            drama = {
                "drama_id": merged["drama_id"],
                "title": merged["title"],
                "title_operational": merged["title_operational"],
                "title_overseas_plan": merged["title_overseas_plan"],
                "title_actual": merged["title_actual"],
                "script_name": merged["script_name"],
                "name_variants": merged["name_variants"],
                "match_source": merged["match_source"],
                "drama_type": merged["drama_type"],
                "license_scope": merged["license_scope"],
                "copyright_owner": merged["copyright_owner"],
                "source_sheets": merged["source_sheets"],
                "stat_date": iso_date(merged["stat_date"]),
                "stat_dates_seen": merged["stat_dates_seen"],
                "first_launch_date": iso_date(merged["first_launch_date"]),
                "iaa_date": iso_date(merged["iaa_date"]),
                "launch_days": merged["launch_days"],
                "launch_status": merged["launch_status"],
                "cycle": merged["cycle"],
                "iap": {
                    "iap_publish_date": iso_date(merged["iap_publish_date"]),
                    "iap_views": merged["iap_views"],
                    "iap_avg_watch_min": merged["iap_avg_watch_min"],
                    "iap_total_revenue_raw": merged["iap_total_revenue_raw"],
                    "iap_total_revenue": merged["iap_total_revenue"],
                    "iap_total_spend": merged["iap_total_spend"],
                    "iap_daily_spend": merged["iap_daily_spend"],
                    "iap_cpi": merged["iap_cpi"],
                    "iap_roi": merged["iap_roi"],
                    "iap_roi0": merged["iap_roi0"],
                    "iap_roi3": merged["iap_roi3"],
                    "iap_roi7": merged["iap_roi7"],
                    "iap_result": merged["iap_result"],
                    "iap_rule_id": merged["iap_rule_id"],
                    "iap_rule_label": merged["iap_rule_label"],
                    "iap_eval_detail": merged["iap_eval_detail"],
                },
                "channels": {
                    "tt_native_grade": merged["tt_native_grade"],
                    "tt_mini_grade": merged["tt_mini_grade"],
                    "yt_grade": merged["yt_grade"],
                    "tt_native_valid_views": merged["tt_native_valid_views"],
                    "iaa_tt_mini_views": merged["iaa_tt_mini_views"],
                    "iaa_test_views": merged["iaa_test_views"],
                    "yt_valid_views": merged["yt_valid_views"],
                    "yt_avg_watch_min": merged["yt_avg_watch_min"],
                },
                "composite_grade": merged["composite_grade"],
                "grade_source": merged["grade_source"],
                "actual_release_grade": merged["actual_release_grade"],
                "pre_release_grade": merged["pre_release_grade"],
                "approval_status": merged["approval_status"],
                "online_status": merged["online_status"],
                "release_channels": merged["release_channels"],
                "risk_flag": merged["risk_flag"],
                "audience_gender": merged["audience_gender"],
                "synopsis": merged["synopsis"],
                "asset_link": merged["asset_link"],
                "iaa": {
                    "iaa_actual_revenue": merged["iaa_actual_revenue"],
                    "iaa_actual_spend": merged["iaa_actual_spend"],
                    "iaa_transition_success": merged["iaa_transition_success"],
                },
                "operation_status": merged["operation_status"],
                "operation_tags": merged["operation_tags"],
                "operation_action": merged["operation_action"],
                "operation_reason": merged["operation_reason"],
                "next_review_date": iso_date(merged["next_review_date"]),
                "data_quality_status": merged["data_quality_status"],
                "quality_flags": merged["quality_flags"],
                "zh": {
                    "剧名": merged["title"],
                    "上线日期": iso_date(merged["first_launch_date"]),
                    "上线周期": merged["cycle"],
                    "IAP指标": {
                        "总消耗": merged["iap_total_spend"],
                        "ROI": merged["iap_roi"],
                        "ROI0": merged["iap_roi0"],
                        "评级": merged["iap_result"],
                    },
                    "渠道评级": {
                        "TT原生": merged["tt_native_grade"],
                        "TT小程序": merged["tt_mini_grade"],
                        "YT": merged["yt_grade"],
                    },
                    "综合发行评级": merged["composite_grade"],
                    "运营状态": merged["operation_status"],
                    "运营建议": merged["operation_action"],
                },
            }
            dramas.append(drama)

        # 6) 汇总
        quality_stats = collect_quality_stats(records, match_result)
        build_quality_report(ds, reports_dir, rows_by_sheet, quality_stats)

        alerts: list[dict[str, Any]] = []
        for rec in records:
            for alert in rec.get("_channel_alerts", []):
                alerts.append({
                    "drama_id": rec["drama_id"], "severity": "info",
                    "type": "channel_boundary", "message": alert,
                })
            if "duplicate_records" in rec["quality_flags"]:
                alerts.append({
                    "drama_id": rec["drama_id"], "severity": "warning",
                    "type": "duplicate", "message": "检测到重复记录，未自动删除",
                })
            if "launch_date_after_stat_date" in rec["quality_flags"]:
                alerts.append({
                    "drama_id": rec["drama_id"], "severity": "warning",
                    "type": "not_yet_launched", "message": "上线日期晚于统计日期，周期未计算",
                })
        alerts.extend([
            {"drama_id": None, "severity": "warning", "type": "stat_date_missing",
             "message": "国内真人剧统计日期列全空，无法计算上线周期"},
            {"drama_id": None, "severity": "warning", "type": "empty_sheet",
             "message": "《重复剧集更新》表为空，历史改名映射暂无数据源"},
            {"drama_id": None, "severity": "info", "type": "iaa_guard",
             "message": "源表无 IAA 实际收入/消耗数据，不得宣称 IAA 转型成功"},
        ])

        mapping = load_field_mapping()
        feishu = load_feishu_schema()
        rules = load_rating_rules()

        data = {
            "meta": {
                "version": "1.0-phase1",
                "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
                "source_type": source_type,
                "source_file": Path(excel_path).name if source_type == "excel" else None,
                "sheets_scanned": list(profile_summary.keys()),
                "sheet_profile": profile_summary,
                "rule_version": rules["version"],
                "field_mapping_version": mapping["version"],
                "feishu_status": feishu["status"],
                "limitations": [
                    "统计日期三表不一致（12-09 / 12-11 / 缺失），未强行统一",
                    "源表无唯一ID字段，drama_id 由规范化剧名确定性生成",
                    "当日消耗无独立字段，0-3天规则使用总消耗代理，待业务确认",
                    "无 IAA 实际收入/消耗数据，iaa_transition_success 恒为 null",
                    "发行总表 14 列 UNMAPPED，未进入标准模型",
                ],
                "missing_value_policy": "所有缺失数据使用 null，不自动转 0",
            },
            "summary": {
                "total_dramas": len(dramas),
                "by_drama_type": dict(Counter(d["drama_type"] for d in dramas)),
                "by_cycle": dict(Counter(d["cycle"] for d in dramas)),
                "by_data_quality": dict(Counter(d["data_quality_status"] for d in dramas)),
                "by_iap_result": dict(Counter(d["iap"]["iap_result"] for d in dramas)),
                "cross_sheet_matched": sum(1 for d in dramas if len(d["source_sheets"]) > 1),
                "quality_stats": quality_stats,
            },
            "cycles": [
                {
                    "code": c["code"], "label": c["label"],
                    "min_days": c["min_days"], "max_days": c["max_days"],
                    "drama_count": sum(1 for d in dramas if d["cycle"] == c["code"]),
                }
                for c in rules["cycles"]
            ] + [
                {"code": code, "label": code, "min_days": None, "max_days": None,
                 "drama_count": sum(1 for d in dramas if d["cycle"] == code)}
                for code in ["未上线", "未知"]
            ],
            "channel_summary": {
                key: {
                    "metric": cfg["metric"],
                    "metric_label": cfg["metric_label"],
                    "thresholds": cfg["thresholds"],
                    "grade_counts": dict(Counter(
                        d["channels"][f"{key}_grade"] for d in dramas
                        if d["channels"][f"{key}_grade"] is not None
                    )),
                    "missing_value_count": sum(1 for d in dramas if d["channels"][f"{key}_grade"] is None),
                }
                for key, cfg in rules["channel_grading"].items()
            },
            "dramas": dramas,
            "alerts": alerts,
            "operations": summarize_operations(dramas),
        }

        data = jsonable(data)
        (output_dir / "data.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return data
    finally:
        ds.close()

"""新增修正测试：待上线拆分、综合低效剧 ROI 上限与自然流排除、标题空格。"""

from datetime import date

from src.datasource import ExcelDataSource
from src.matcher import DramaIdentity
from src.cleaner import clean_identity
from src.operations import decide_operations, determine_operation_tags


def _base(**kw):
    rec = {
        "drama_id": "DRM-T", "title": "测试剧",
        "first_launch_date": date(2026, 12, 20), "stat_date": date(2026, 12, 9),
        "launch_status": "launched", "launch_days": 10, "cycle": "7-14天",
        "iap_total_spend": None, "iap_roi": 0.3, "iap_result": "未达标",
        "composite_grade": "B", "license_scope": "海外可发", "iaa_date": date(2026, 12, 20),
        "release_channels": "TT端", "data_quality_status": "B",
        "next_review_date": date(2026, 12, 23), "quality_flags": [],
        "tt_native_grade": None, "tt_mini_grade": None, "yt_grade": None,
        "_channel_alerts": [],
    }
    rec.update(kw)
    return rec


def test_not_yet_launched_without_spend_becomes_waiting():
    rec = _base(launch_status="not_yet_launched", launch_days=None,
                cycle="未上线", iap_total_spend=None,
                quality_flags=["launch_date_after_stat_date"])
    tags = [t["code"] for t in determine_operation_tags(rec)]
    assert "待上线" in tags
    assert "数据异常剧" not in tags
    out = decide_operations(rec)
    assert out["operation_status"] == "待上线"
    assert out["next_review_date"] == date(2026, 12, 23)  # 上线后 3 天


def test_not_yet_launched_with_spend_stays_anomaly():
    rec = _base(launch_status="not_yet_launched", launch_days=None,
                cycle="未上线", iap_total_spend=56.07,
                quality_flags=["launch_date_after_stat_date"])
    tags = [t["code"] for t in determine_operation_tags(rec)]
    assert "数据异常剧" in tags
    assert "待上线" not in tags
    assert "上线日期晚于统计日期但已有消耗" in "".join(
        t["reason"] for t in determine_operation_tags(rec) if t["code"] == "数据异常剧"
    )


def test_not_yet_launched_does_not_enter_iaa_or_business_pool():
    rec = _base(launch_status="not_yet_launched", launch_days=None,
                cycle="未上线", iap_total_spend=None,
                quality_flags=["launch_date_after_stat_date"])
    tags = [t["code"] for t in determine_operation_tags(rec)]
    assert "IAA候选剧" not in tags
    assert "商务评估剧" not in tags


def test_low_efficiency_requires_roi_below_half():
    assert "综合低效剧" in [t["code"] for t in determine_operation_tags(_base(iap_roi=0.49))]
    assert "综合低效剧" not in [t["code"] for t in determine_operation_tags(_base(iap_roi=0.5))]
    assert "综合低效剧" not in [t["code"] for t in determine_operation_tags(_base(iap_roi=1.2))]


def test_high_roi_or_strong_natural_flow_not_low_efficiency():
    # 高 ROI 潜力剧
    assert "综合低效剧" not in [t["code"] for t in determine_operation_tags(_base(iap_roi=0.9))]
    # 自然流 S/A 级，即使 ROI 低也不判低效
    for field in ["tt_native_grade", "tt_mini_grade", "yt_grade"]:
        rec = _base(iap_roi=0.3, **{field: "A"})
        assert "综合低效剧" not in [t["code"] for t in determine_operation_tags(rec)], field
    # 全部 B/C 且 ROI 低才判低效
    rec = _base(iap_roi=0.3, tt_native_grade="B", tt_mini_grade="C", yt_grade="C")
    assert "综合低效剧" in [t["code"] for t in determine_operation_tags(rec)]


def test_title_keeps_original_spaces():
    row = {
        "source_sheet": "海外ai本土剧", "source_row": 4,
        "title_operational": "Too Late, Sun God — I'm Marrying Hades",
        "title_overseas_plan": "Too Late, Sun God — I'm Marrying Hades",
        "license_scope": "非独家", "stat_date": "2026-12-09",
        "first_launch_date": "2026-12-19", "raw_values": {},
    }
    ident = DramaIdentity(
        drama_id="DRM-SPACE", canonical_name="toolate,sungod—i'mmarryinghades",
        name_variants=["toolate,sungod—i'mmarryinghades"],
        match_source="海外计划上线名", rows=[row],
    )
    rec = clean_identity(ident, set())
    assert rec["title"] == "Too Late, Sun God — I'm Marrying Hades"
    assert rec["title_match_key"] == "toolate,sungod—i'mmarryinghades"


def test_yt_watch_time_from_excel_is_mm_ss():
    ds = ExcelDataSource("input/数据总表.xlsx")
    try:
        rows = ds.load_sheets()["海外ai本土剧"]
        sample = [r for r in rows if r["source_row"] == 61][0]
        # 源单元格 22:09 (h:mm) 应解释为 22 分 09 秒（清洗在 cleaner 阶段完成）
        from src.utils import parse_duration_minutes
        assert abs(parse_duration_minutes(sample["yt_avg_watch_min"]) - (22 + 9 / 60.0)) < 1e-6
    finally:
        ds.close()

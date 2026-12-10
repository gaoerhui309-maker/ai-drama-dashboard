"""测试 4/7/8：空值处理、未上线剧目识别、缺失数据不误判。"""

import datetime as dt
from datetime import date

from src.cleaner import clean_identity, grade_quality
from src.matcher import DramaIdentity
from src.utils import is_missing, parse_date, parse_duration_minutes, parse_roi, to_number


def _identity(rows, name="测试剧"):
    return DramaIdentity(
        drama_id="DRM-TEST0001",
        canonical_name=name,
        name_variants=[name],
        match_source="运营版上线名",
        rows=rows,
    )


def test_placeholder_helpers():
    for v in ["/", "—", "-", "\\", "N/A", "无简介", "", None]:
        assert is_missing(v), v
    assert not is_missing(0)
    assert not is_missing("0")
    assert to_number(0) == 0
    assert to_number("0") == 0
    assert parse_roi("/") is None
    assert parse_roi("82.95%") == 0.8295
    assert parse_roi(0.8295) == 0.8295
    # 源表 h:mm 实为 mm:ss：23:44 = 23 分 44 秒
    assert parse_duration_minutes("23:44:00") == 23 + 44 / 60.0
    assert parse_duration_minutes("22:09") == 22 + 9 / 60.0
    assert parse_duration_minutes(dt.time(22, 9)) == 22 + 9 / 60.0
    assert parse_duration_minutes(dt.datetime(1900, 1, 1, 0, 40)) == 40 / 60.0
    assert parse_date("2026-12-09 08:00:00") == date(2026, 12, 9)
    assert parse_date("not-a-date") is None


def test_excel_time_serial_watch_minutes():
    """YT 列的 <=2 小数是 Excel 时间序列值，需 ×24；IAP 列的小数是真实分钟。"""
    # 0.669444 天 = 16:04 (mm:ss) = 16.07 分钟
    assert abs(parse_duration_minutes(0.6694444444444444, excel_time_serial=True)
               - (0.6694444444444444 * 24)) < 1e-9
    assert parse_duration_minutes(1.09375, excel_time_serial=True) == 26.25
    assert abs(parse_duration_minutes("0.6694444444444444", excel_time_serial=True)
               - 16.066666666666666) < 1e-9
    # 未开启开关（iap_avg_watch_min）时保持原值，0.22/0.74 是真实分钟
    assert parse_duration_minutes(0.22) == 0.22
    assert parse_duration_minutes(0.74) == 0.74
    # 边界与非小数不误转
    assert parse_duration_minutes(2, excel_time_serial=True) == 2
    assert parse_duration_minutes(22.09, excel_time_serial=True) == 22.09
    assert parse_duration_minutes(0, excel_time_serial=True) == 0
    assert parse_duration_minutes(None, excel_time_serial=True) is None
    assert parse_duration_minutes(dt.time(22, 9), excel_time_serial=True) == 22 + 9 / 60.0


def test_empty_values_stay_none():
    row = {
        "source_sheet": "海外ai本土剧", "source_row": 4,
        "stat_date": "2026-12-09", "first_launch_date": "2026-12-01",
        "license_scope": "非独家", "title_operational": "测试剧",
        "iap_total_spend": "/", "iap_roi": "/", "iap_roi0": "—",
        "iap_views": None, "tt_native_valid_views": "/", "raw_values": {"M": "/"},
    }
    rec = clean_identity(_identity([row]), set())
    assert rec["iap_total_spend"] is None
    assert rec["iap_roi"] is None
    assert rec["iap_roi0"] is None
    assert rec["iap_views"] is None
    assert rec["tt_native_valid_views"] is None
    assert "placeholder_present" in rec["quality_flags"]


def test_not_yet_launched_detection():
    row = {
        "source_sheet": "海外ai本土剧", "source_row": 5,
        "stat_date": "2026-12-09", "first_launch_date": "2026-12-19",
        "license_scope": "非独家", "title_operational": "未来剧",
        "raw_values": {},
    }
    rec = clean_identity(_identity([row], "未来剧"), set())
    assert rec["launch_status"] == "not_yet_launched"
    assert rec["launch_days"] is None          # 不产生负天数
    assert "launch_date_after_stat_date" in rec["quality_flags"]
    assert rec["data_quality_status"] == "D"


def test_missing_data_not_judged_as_zero():
    row = {
        "source_sheet": "国内ai仿真剧", "source_row": 6,
        "stat_date": None, "first_launch_date": None,
        "license_scope": "海外可发", "title_operational": "缺数据剧",
        "raw_values": {},
    }
    rec = clean_identity(_identity([row], "缺数据剧"), set())
    assert rec["stat_date"] is None
    assert rec["first_launch_date"] is None
    assert rec["launch_days"] is None
    assert rec["iap_roi"] is None
    assert "stat_date_missing" in rec["quality_flags"]
    assert "first_launch_date_missing" in rec["quality_flags"]


def test_quality_grade_separation_from_business_grade():
    # 数据质量 A 不代表业务评级达标
    row = {
        "source_sheet": "海外ai本土剧", "source_row": 7,
        "stat_date": "2026-12-09", "first_launch_date": "2026-12-01",
        "license_scope": "非独家", "title_operational": "优质数据剧",
        "actual_release_grade": "S", "iap_total_spend": 0, "iap_roi": 0,
        "raw_values": {},
    }
    rec = clean_identity(_identity([row], "优质数据剧"), set())
    assert rec["data_quality_status"] in ("A", "B")
    assert rec["actual_release_grade"] == "S"
    assert grade_quality(rec) in ("A", "B")

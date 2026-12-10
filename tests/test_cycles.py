"""测试 1：上线周期边界。"""

from datetime import date

from src.rating import compute_cycle, next_review_date


def test_cycle_boundaries():
    assert compute_cycle(0, "launched") == "0-3天"
    assert compute_cycle(3, "launched") == "0-3天"       # 3 归入 0-3天
    assert compute_cycle(4, "launched") == "3-7天"
    assert compute_cycle(7, "launched") == "3-7天"       # 7 归入 3-7天
    assert compute_cycle(8, "launched") == "7-14天"
    assert compute_cycle(14, "launched") == "7-14天"     # 14 归入 7-14天
    assert compute_cycle(15, "launched") == "14-30天"
    assert compute_cycle(30, "launched") == "14-30天"    # 30 归入 14-30天
    assert compute_cycle(31, "launched") == "30天以上"


def test_cycle_special_states():
    assert compute_cycle(None, "not_yet_launched") == "未上线"
    assert compute_cycle(None, "unknown") == "未知"
    assert compute_cycle(-5, "not_yet_launched") == "未上线"  # 负天数不进入任何周期


def test_next_review_date():
    d = date(2026, 12, 1)
    assert next_review_date(d, "0-3天") == date(2026, 12, 4)
    assert next_review_date(d, "3-7天") == date(2026, 12, 8)
    assert next_review_date(d, "30天以上") == date(2026, 12, 31)
    assert next_review_date(None, "0-3天") is None

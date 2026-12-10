"""测试 2/3：ROI 评级边界 与 渠道评级边界。"""

from src.rating import evaluate_iap, grade_channel


def _rec(day, spend, roi=None, roi0=None):
    return {
        "launch_days": day,
        "launch_status": "launched",
        "iap_total_spend": spend,
        "iap_roi": roi,
        "iap_roi0": roi0,
    }


def test_roi_boundary_0_3_days():
    # 0-3天：消耗 > 1000 且 ROI0 > 50%，严格大于
    assert evaluate_iap(_rec(1, 1000, roi0=0.6), "0-3天")["iap_result"] == "未达标"
    assert evaluate_iap(_rec(1, 1001, roi0=0.5), "0-3天")["iap_result"] == "未达标"
    assert evaluate_iap(_rec(1, 1001, roi0=0.51), "0-3天")["iap_result"] == "达标"
    assert evaluate_iap(_rec(3, 20000, roi0=0.9), "0-3天")["iap_result"] == "达标"


def test_roi_boundary_3_7_days():
    # 3-7天：累计消耗 > 5000 且 ROI0 > 60%
    assert evaluate_iap(_rec(5, 5000, roi0=0.8), "3-7天")["iap_result"] == "未达标"
    assert evaluate_iap(_rec(5, 5001, roi0=0.6), "3-7天")["iap_result"] == "未达标"
    assert evaluate_iap(_rec(5, 5001, roi0=0.61), "3-7天")["iap_result"] == "达标"


def test_roi_boundary_7d_and_30d():
    # 7天以上：> 20000 且 ROI > 60%
    assert evaluate_iap(_rec(10, 20000, roi=0.8), "7-14天")["iap_result"] == "未达标"
    assert evaluate_iap(_rec(10, 20001, roi=0.6), "7-14天")["iap_result"] == "未达标"
    assert evaluate_iap(_rec(10, 20001, roi=0.61), "7-14天")["iap_result"] == "达标"
    # 30天以上：> 100000 且 ROI > 100%，优先级高于 7天以上
    r = evaluate_iap(_rec(40, 100001, roi=1.01), "30天以上")
    assert r["iap_result"] == "达标"
    assert r["iap_rule_id"] == "iap_mature_30d"
    assert evaluate_iap(_rec(40, 100000, roi=1.5), "30天以上")["iap_result"] == "未达标"


def test_missing_roi_is_insufficient_not_zero():
    r = evaluate_iap(_rec(5, 9000, roi0=None), "3-7天")
    assert r["iap_result"] == "数据不足"
    assert "缺少指标" in r["iap_eval_detail"]


def test_channel_boundaries_tt_native():
    assert grade_channel("tt_native", 10000000)[0] == "S"   # 1000W+ 含边界
    assert grade_channel("tt_native", 9999999)[0] == "A"
    assert grade_channel("tt_native", 1000000)[0] == "A"    # 100W 含边界
    assert grade_channel("tt_native", 999999)[0] == "B"
    assert grade_channel("tt_native", 100000)[0] == "B"
    assert grade_channel("tt_native", 99999)[0] == "C"


def test_channel_boundaries_tt_mini():
    assert grade_channel("tt_mini", 1000000)[0] == "S"
    assert grade_channel("tt_mini", 500000)[0] == "A"
    assert grade_channel("tt_mini", 100000)[0] == "B"
    assert grade_channel("tt_mini", 99999)[0] == "C"


def test_channel_boundaries_yt_and_30000_assignment():
    # YT 评级去掉“级”字，与 TT 渠道一致
    assert grade_channel("yt", 500000)[0] == "S"
    assert grade_channel("yt", 100000)[0] == "A"
    assert grade_channel("yt", 30001)[0] == "B"
    assert grade_channel("yt", 99999)[0] == "B"
    assert grade_channel("yt", 29999)[0] == "C"
    # 恰好 30000 归入 B 级
    assert grade_channel("yt", 30000) == ("B", None)
    assert grade_channel("yt", None) == (None, None)

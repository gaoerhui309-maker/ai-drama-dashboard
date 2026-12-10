"""测试 9/10：运营状态与评级分离、JSON 格式正确。"""

import json
import math
from pathlib import Path

from src.operations import decide_operations
from src.pipeline import PROJECT_ROOT


def test_operation_status_independent_from_composite_grade():
    rec = {
        "drama_id": "DRM-X", "title": "测试剧",
        "composite_grade": "S",
        "iap_result": "未达标", "iap_rule_id": None,
        "license_scope": "番茄独家", "iaa_date": None,
        "release_channels": None, "iap_roi": 0.1,
        "launch_status": "launched", "cycle": "14-30天",
        "data_quality_status": "A", "next_review_date": None,
        "quality_flags": ["placeholder_present"],
    }
    out = decide_operations(rec)
    assert out["composite_grade"] == "S"          # 评级不被运营状态改写
    assert out["operation_status"] != "S"         # 运营状态是独立维度
    assert out["operation_action"]
    assert out["operation_reason"]
    assert "data_quality_status" in out
    assert "next_review_date" in out


def test_composite_grade_prefers_actual_then_pre():
    from src.rating import compute_composite_grade
    assert compute_composite_grade({"actual_release_grade": "A", "pre_release_grade": "S"})[0] == "A"
    assert compute_composite_grade({"actual_release_grade": None, "pre_release_grade": "B"})[0] == "B"
    assert compute_composite_grade({"actual_release_grade": None, "pre_release_grade": None}) == (None, None)


def test_data_json_structure_and_strict_json():
    path = PROJECT_ROOT / "output" / "data.json"
    assert path.exists(), "请先运行 python3 main.py"
    text = path.read_text(encoding="utf-8")
    for token in ("NaN", "Infinity", "-Infinity"):
        assert token not in text, f"JSON 中不应出现 {token}"
    data = json.loads(text)
    for key in ["meta", "summary", "cycles", "channel_summary", "dramas", "alerts", "operations"]:
        assert key in data, key
    assert data["meta"]["missing_value_policy"] == "所有缺失数据使用 null，不自动转 0"
    assert len(data["dramas"]) > 0
    for d in data["dramas"]:
        for key in ["drama_id", "title", "first_launch_date", "cycle", "iap",
                    "channels", "composite_grade", "operation_status", "operation_action"]:
            assert key in d, (d.get("drama_id"), key)
        assert isinstance(d["drama_id"], str) and d["drama_id"].startswith("DRM-")
        assert isinstance(d["iap"], dict) and isinstance(d["channels"], dict)
        assert "zh" in d and "剧名" in d["zh"]
    assert isinstance(data["alerts"], list)
    assert "by_status" in data["operations"]


def test_watch_minutes_serial_conversion_in_output():
    data = json.loads((PROJECT_ROOT / "output" / "data.json").read_text(encoding="utf-8"))
    yt_vals = [d["channels"]["yt_avg_watch_min"] for d in data["dramas"]
               if d["channels"]["yt_avg_watch_min"] is not None]
    iap_vals = [d["iap"]["iap_avg_watch_min"] for d in data["dramas"]
                if d["iap"]["iap_avg_watch_min"] is not None]
    # 源表 0.6694444444444444 应转为 16.07 分钟，1.09375 转为 26.25 分钟
    assert any(abs(v - 0.6694444444444444 * 24) < 1e-6 for v in yt_vals)
    assert 26.25 in yt_vals
    assert max(yt_vals) < 30  # 不再出现 1438 分钟的误读
    # IAP 列的小数是真实分钟，保持 0.22/0.74，不被 ×24
    assert 0.22 in iap_vals
    assert 0.74 in iap_vals


def test_no_numeric_nan_in_dramas():
    data = json.loads((PROJECT_ROOT / "output" / "data.json").read_text(encoding="utf-8"))

    def walk(v):
        if isinstance(v, float):
            assert not math.isnan(v) and not math.isinf(v)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(data["dramas"])

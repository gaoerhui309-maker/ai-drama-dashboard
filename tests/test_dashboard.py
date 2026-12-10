"""看板精简数据、筛选与飞书播报卡片测试。"""

from __future__ import annotations

import json
from pathlib import Path

from src.dashboard_data import build_dashboard_data
from src.notifier import build_card, load_env, select_overseas
from src.pipeline import PROJECT_ROOT


def test_dashboard_payload_is_compact_and_keeps_nulls():
    full = json.loads((PROJECT_ROOT / "output" / "data.json").read_text(encoding="utf-8"))
    slim = build_dashboard_data(full)
    assert set(slim) >= {"meta", "summary", "cycles", "channel_summary", "dramas", "alerts"}
    drama = slim["dramas"][0]
    assert "raw_values" not in drama and "zh" not in drama and "name_variants" not in drama
    for key in ["drama_id", "title", "drama_type", "license_scope", "cycle", "iap", "channels",
                "composite_grade", "operation_status", "operation_action", "synopsis"]:
        assert key in drama, key
    assert drama["iap"]["total_spend"] is None or isinstance(drama["iap"]["total_spend"], (int, float))


def test_root_data_json_matches_compact_schema():
    path = PROJECT_ROOT / "data.json"
    assert path.exists(), "请先运行 python3 main.py 生成根目录 data.json"
    raw = path.read_text(encoding="utf-8")
    for token in ("NaN", "Infinity", "-Infinity"):
        assert token not in raw
    data = json.loads(raw)
    assert len(data["dramas"]) > 0
    assert all("raw_values" not in d and "zh" not in d for d in data["dramas"])
    assert data["meta"]["source_type"] == "excel"


def test_notifier_filters_overseas_and_builds_card():
    data = json.loads((PROJECT_ROOT / "data.json").read_text(encoding="utf-8"))
    selected = select_overseas(data["dramas"])
    assert selected
    assert all(d["drama_type"] == "海外ai本土剧" for d in selected)
    assert all(d["license_scope"] in ("番茄独家", "非独家") for d in selected)
    card = build_card(data, "https://example.github.io/dashboard/")
    assert card["msg_type"] == "interactive"
    elements = card["card"]["elements"]
    assert any("打开运营看板" in json.dumps(e, ensure_ascii=False) for e in elements)
    assert any("大盘概览" in json.dumps(e, ensure_ascii=False) for e in elements)
    assert any("首发黑马榜" in json.dumps(e, ensure_ascii=False) for e in elements)


def test_load_env_ignores_comments_and_quotes():
    env_file = Path(__file__).parent / "_env_test.tmp"
    try:
        env_file.write_text('# comment\nWB_TEST_FOO_9A7B="bar"\nEMPTY=\nWB_TEST_BAZ_9A7B=baz\n', encoding="utf-8")
        parsed = load_env(env_file)
        assert parsed == {"WB_TEST_FOO_9A7B": "bar", "WB_TEST_BAZ_9A7B": "baz"}
    finally:
        env_file.unlink(missing_ok=True)

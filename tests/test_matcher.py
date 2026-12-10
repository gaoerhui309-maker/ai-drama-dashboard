"""测试 5/6：剧名改名匹配、重复数据识别。"""

from src import matcher
from src.matcher import match_dramas


def test_rename_alias_matching(monkeypatch):
    monkeypatch.setattr(matcher, "load_aliases", lambda: [
        {"alias": "旧剧名", "canonical": "新剧名", "alias_type": "historical_rename"}
    ])
    rows = {
        "发行总表": [
            {"source_sheet": "发行总表", "source_row": 2, "title_operational": "新剧名",
             "script_name": None, "title_overseas_plan": None, "title_actual": None,
             "unique_id": None, "stat_date": None, "first_launch_date": None, "raw_values": {}},
        ],
        "国内ai仿真剧": [
            {"source_sheet": "国内ai仿真剧", "source_row": 4, "title_operational": "旧剧名",
             "script_name": None, "title_overseas_plan": None, "title_actual": None,
             "unique_id": None, "stat_date": "2026-12-11", "first_launch_date": None,
             "raw_values": {}},
        ],
    }
    result = match_dramas(rows)
    assert len(result["identities"]) == 1
    ident = result["identities"][0]
    assert ident.match_source == "运营版上线名"
    assert len(ident.rows) == 2
    assert "旧剧名" in ident.name_variants


def test_duplicate_detection_keeps_records():
    row = {
        "source_sheet": "国内真人剧", "source_row": 4,
        "title_operational": "重复剧", "script_name": "剧本A",
        "title_overseas_plan": None, "title_actual": None, "unique_id": None,
        "stat_date": None, "first_launch_date": "2026-11-01",
        "iap_total_spend": 100, "iap_roi": 0.5, "raw_values": {},
    }
    rows = {"国内真人剧": [dict(row), dict(row)]}
    result = match_dramas(rows)
    assert len(result["identities"]) == 1
    assert len(result["identities"][0].rows) == 2  # 未删除
    assert len(result["duplicates"]) == 1
    assert result["duplicates"][0]["source_rows"] == [4, 4]


def test_fuzzy_match_is_candidate_only(monkeypatch):
    monkeypatch.setattr(matcher, "load_aliases", lambda: [])
    rows = {
        "国内ai仿真剧": [
            {"source_sheet": "国内ai仿真剧", "source_row": 4, "title_operational": "归国姐妹并肩拆穿冒牌掌权者",
             "script_name": None, "title_overseas_plan": None, "title_actual": None,
             "unique_id": None, "raw_values": {}},
            {"source_sheet": "国内ai仿真剧", "source_row": 5, "title_operational": "归国姐妹并肩，拆穿冒牌掌权者",
             "script_name": None, "title_overseas_plan": None, "title_actual": None,
             "unique_id": None, "raw_values": {}},
        ]
    }
    result = match_dramas(rows)
    # 标点差异未被当作确定性匹配：保持两个身份，只生成人工审核候选
    assert len(result["identities"]) == 2
    assert len(result["review_candidates"]) == 1
    assert result["review_candidates"][0]["similarity"] >= 0.92
    assert result["duplicates"] == []  # 源行号不同，不算重复记录


def test_priority_order_unique_id_first():
    rows = {
        "发行总表": [{
            "source_sheet": "发行总表", "source_row": 2,
            "unique_id": "ID-001", "title_operational": "运营名",
            "title_overseas_plan": "海外名", "title_actual": None, "script_name": "剧本名",
            "raw_values": {},
        }]
    }
    result = match_dramas(rows)
    assert result["identities"][0].match_source == "唯一ID"

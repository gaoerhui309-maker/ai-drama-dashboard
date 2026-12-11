#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将「海外剧目数据雷达」三维度命中结果合并进看板 data.json 的 radar 字段，
并更新 meta 数据源标记。复用 monitor_overseas_radar.py 的读取/清洗/筛选逻辑。
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import monitor_overseas_radar as M

ROOT = Path(__file__).parent
DATA = ROOT / "data.json"


def main():
    rule_rows = M.fetch_sheet(M.SHEETS["rule"])
    thresholds = M.parse_rules(rule_rows)
    ha, hb, d1_total = M.dim1_iap(M.fetch_sheet(M.SHEETS["iap"]))
    tt_ok, tt_up, tt_th, tt_total = M.dim2_tt(M.fetch_sheet(M.SHEETS["iaa"]), thresholds)
    org_ok, org_th, org_total, org_stat = M.dim3_organic(M.fetch_sheet(M.SHEETS["organic"]), thresholds)

    def clean(rec):
        return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in rec.items()}

    radar = {
        "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "source_wiki": M.WIKI_URL,
        "source_spreadsheet_token": M.SPREADSHEET_TOKEN,
        "asof": "2026/12/10",
        "thresholds": thresholds,
        "clean_sample": {"iap": d1_total, "tt_native": tt_total, "organic": org_total},
        "dim1_iap": {
            "tier_a": [clean(r) for r in ha],
            "tier_b": [clean(r) for r in hb],
        },
        "dim2_tt": {
            "s_threshold": tt_th,  # 维度二达标线改为 S 级
            "reached": [clean(r) for r in tt_ok],
            "surge": [clean(r) for r in tt_up],
        },
        "dim3_organic": {
            "a_threshold": org_th,  # 维度三 YT爆款剧播报：A 级及以上
            "active_days": M.ORGANIC_ACTIVE_DAYS,
            "stat": org_stat,
            "reached": [clean(r) for r in org_ok],
        },
    }

    d = json.load(open(DATA, encoding="utf-8"))
    d["radar"] = radar
    if "meta" in d:
        d["meta"]["source_type"] = "feishu"
        d["meta"]["source_file"] = "数据总表（飞书 Wiki）"
        d["meta"]["feishu_status"] = "CONNECTED"
        d["meta"]["feishu_wiki"] = M.WIKI_URL
        d["meta"]["radar_rule"] = "三维度监控（IAP起量 / TT原生爆款S级 / YT爆款剧A级）"
    json.dump(d, open(DATA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    print("data.json radar 已更新:")
    print(f"  维度一 档位A {len(ha)} / 档位B {len(hb)}")
    print(f"  维度二 达标 {len(tt_ok)} / 爆量 {len(tt_up)}（S级阈值 {tt_th:,}）")
    print(f"  维度三 YT爆款达标 {len(org_ok)}（A级阈值 {org_th:,}，活跃窗口{M.ORGANIC_ACTIVE_DAYS}天，排除停更老剧{org_stat['stale']}部）")
    print(f"  文件: {DATA}")


if __name__ == "__main__":
    main()

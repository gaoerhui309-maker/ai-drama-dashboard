#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
海外剧目数据雷达 · 三维度监控播报
================================================================
数据源：飞书「数据总表」（wiki ZumKw1hVsi9WDjkkyKucNTasn7c
         -> spreadsheet Zm3xsDdpRhENHxteNATcE2Zun0f）
读取表：
  1) CHe4oP  海外ai本土剧-IAP   -> 维度一 IAP 起量信号
  2) YbneOB  全剧目-IAA（TT端原生有效播放量，含两期）-> 维度二 TT端原生爆款
  3) GR7ek8  全剧目-自然流（YT有效播放量，多语种行）-> 维度三 自然流达标
  4) 6KKK6g  分渠道播放分级标准  -> A 级及以上播放量阈值字典

三维度规则：
  维度一（海外AI本土剧 IAP 起量，OR）：
    档位A 早期黑马：上线天数 0-3 且 总消耗>1000 且 ROI>50%
    档位B 中期放量：上线天数 4-7 且 总消耗>5000 且 ROI>60%
  维度二（TT端原生爆款，OR）：
    规则1 达标：播放量 >= 该渠道 A 级阈值（动态查分级标准）
    规则2 增量预警：本周期播放量 - 上周期播放量 > 1,000,000
  维度三（自然流达标）：
    播放量 >= 对应渠道 A 级及以上阈值

数据清洗：剔除 消耗/ROI/播放量 核心指标缺失、空值、明显异常（负值/非法）的剧目。

用法：
  python3 monitor_overseas_radar.py                    # 读取+清洗+筛选+播报+发群卡片
  python3 monitor_overseas_radar.py --no-send          # 只打印播报，不发送
  python3 monitor_overseas_radar.py --print-map        # 只打印字段映射核对结果
  python3 monitor_overseas_radar.py --chat-id oc_xxx   # 指定群 chat_id

依赖：lark-cli（已登录）。全程只读表格，不做任何写入修改。
"""

import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# ---------------- 配置（新表格） ----------------
WIKI_URL = "https://tcnxqzjeks2p.feishu.cn/wiki/ZumKw1hVsi9WDjkkyKucNTasn7c"
SPREADSHEET_TOKEN = "Zm3xsDdpRhENHxteNATcE2Zun0f"

SHEETS = {
    "iap": "CHe4oP",        # 海外ai本土剧-IAP（维度一）
    "iaa": "YbneOB",        # 全剧目-IAA TT端原生（维度二）
    "organic": "GR7ek8",    # 全剧目-自然流（维度三）
    "rule": "6KKK6g",       # 分渠道播放分级标准
}

DEFAULT_GROUP_CHAT_ID = "oc_ed89db25fce6fb389e194e83d01c55eb"  # 运营小组
DEFAULT_USER_ID = "ou_610cfb85092d44e43cfc9d9f1b29569b"        # 高尔慧

# 字段映射核对（表头实际列名）
FIELD_MAP = {
    "6KKK6g": {
        "TT端原生": {"级别列": "A列(第1列)", "阈值列": "B列(第2列)", "A级": "100W-1000W -> 1,000,000"},
        "TT小程序": {"级别列": "C列(第3列)", "阈值列": "D列(第4列)", "A级": "50W-100W -> 500,000"},
        "YT渠道":   {"级别列": "E列(第5列)", "阈值列": "F列(第6列)", "A级": "10万≤x<50万 -> 100,000"},
    },
    "CHe4oP": ["截至日期","海外计划上线剧名","授权范围","首发上线日期","IAA日期",
               "投放时间（发布时间）","播放量","均看时长(分)","总收入","总消耗",
               "CPI","ROI","ROI0","ROI3","ROI7","备注"],
    "YbneOB": ["海外计划上线剧名","首发上线日期","IAA日期","上周期(11/30)TT端原生播放量",
               "本周期(12/7)TT端原生播放量","备注"],
    "GR7ek8": ["统计日期","剧目类型","首发上线日期","海外计划上线剧名","语种",
               "YT有效播放量","均看时长(分)"],
}


# ---------------- 工具函数 ----------------
def run_cli(args):
    p = subprocess.run(["lark-cli"] + args, capture_output=True, text=True)
    try:
        return json.loads(p.stdout)
    except Exception:
        if p.returncode != 0:
            raise RuntimeError(f"lark-cli 调用失败: {p.stderr[:400]} / {p.stdout[:400]}")
        raise RuntimeError(f"lark-cli 返回非 JSON: {p.stdout[:400]}")


def fetch_sheet(sheet_id, cache_dir=None):
    """读取整张子表，返回 [(row_no, [cells]), ...]"""
    cache = None
    if cache_dir:
        cache = Path(cache_dir) / f"sheet_{sheet_id}.json"
        if cache.exists():
            return json.load(open(cache, encoding="utf-8"))
    d = run_cli(["sheets", "+csv-get", "--spreadsheet-token", SPREADSHEET_TOKEN,
                 "--sheet-id", sheet_id, "--as", "user", "--format", "json"])
    if not d.get("ok"):
        raise RuntimeError(f"读取 {sheet_id} 失败: {d.get('error', {})}")
    rows = []
    for ln in d["data"]["annotated_csv"].split("\n"):
        m = re.match(r"\[row=(\d+)\] (.*)", ln)
        if not m:
            continue
        cells = next(csv.reader(io.StringIO(m.group(2))))
        rows.append([int(m.group(1)), cells])
    if cache:
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        json.dump(rows, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
    return rows


def num(s):
    """解析数值：$450,220.93 / 45022093 / 45.00% / 100W+ -> float；非法 -> None"""
    if s is None:
        return None
    s = str(s).strip().replace("$", "").replace(",", "").replace("+", "")
    if s in ("", "/", "—", "-", "null", "NaN", "无", "数据缺失"):
        return None
    mult = 1.0
    if s.endswith("%"):
        s = s[:-1].strip()
        mult = 1.0  # ROI 百分比按数值本身（50% -> 50）
    m = re.match(r"^([\d.]+)\s*([Ww万])?$", s)
    if m:
        try:
            v = float(m.group(1))
        except ValueError:
            return None
        if m.group(2):
            v *= 10000
        return v * mult
    try:
        return float(s) * mult
    except ValueError:
        return None


def roi_pct(s):
    """ROI 原始文本 -> 百分数数值（0.00% -> 0, 52.67% -> 52.67）"""
    v = num(s)
    return v  # num 已处理 % -> 数值本身


def parse_launch_date(s):
    m = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})", str(s))
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def launch_days(s, ref=None):
    d = parse_launch_date(s)
    if not d:
        return None
    ref = ref or datetime(2026, 12, 10)
    return (ref - d).days


def clean_ok(cost, roi, play, need_cost=True, need_play=False):
    """核心指标清洗：缺失/空/负值/明显异常 -> False"""
    if need_cost and (cost is None or cost < 0):
        return False
    if roi is not None and roi < 0:      # ROI 允许 0（未产生收入），但拒绝负值异常
        return False
    if need_play and (play is None or play < 0):
        return False
    return True


def norm(s):
    return str(s or "").strip().lower()


def money(v):
    return "${:,.2f}".format(v)


def wan(v):
    """播放量转万级可读"""
    if v >= 10000:
        return f"{v/10000:,.1f}万"
    return f"{v:,.0f}"


# ---------------- 分级标准字典 ----------------
def parse_rules(rule_rows):
    """从 6KKK6g 解析各渠道 A 级播放量阈值（含兜底值）"""
    thresholds = {"TT端原生": 1_000_000, "TT小程序": 500_000, "YT渠道": 100_000}
    # A级行：TT端原生 100W-1000W / TT小程序 50W-100W / YT A级 10万≤x<50万
    a_tt = a_mp = a_yt = None
    for rn, r in rule_rows:
        if len(r) < 6:
            continue
        # row4: S,1000W+,S,100W+,S级,≥50万 ; row5: A,100W-1000W,A,50W-100W,A级,10万≤播放量＜50万
        if r[0].strip() == "A" and "100W" in r[1]:
            a_tt = 1_000_000
        if len(r) > 3 and r[2].strip() == "A" and "50W" in r[3]:
            a_mp = 500_000
        if len(r) > 5 and r[4].strip() == "A级" and "10" in r[5]:
            a_yt = 100_000
    if a_tt:
        thresholds["TT端原生"] = a_tt
    if a_mp:
        thresholds["TT小程序"] = a_mp
    if a_yt:
        thresholds["YT渠道"] = a_yt
    return thresholds


# ---------------- 维度一：IAP 起量信号 ----------------
def dim1_iap(iap_rows):
    # 按剧名去重取最新截至快照
    latest = {}
    for rn, r in iap_rows[1:]:
        if len(r) < 16:
            continue
        name = r[1].strip()
        if not name:
            continue
        asof = r[0].strip()
        if name not in latest or asof > latest[name][1]:
            latest[name] = (rn, asof, r)

    hits_a, hits_b = [], []
    for name, (rn, asof, r) in latest.items():
        cost = num(r[9])
        roi = roi_pct(r[11])
        play = num(r[6])
        if not clean_ok(cost, roi, play, need_cost=True):
            continue
        days = launch_days(r[3])
        if days is None:
            continue
        rec = {"name": name, "auth": r[2].strip(), "days": days, "cost": cost,
               "roi": roi, "roi0": roi_pct(r[12]), "play": play,
               "asof": asof, "cost_raw": r[9], "roi_raw": r[11]}
        # 档位A 早期黑马：0-3天 & 消耗>1000 & ROI>50%
        if 0 <= days <= 3 and cost > 1000 and roi > 50:
            rec["tier"] = "档位A·首发黑马"
            hits_a.append(rec)
        # 档位B 中期放量：4-7天 & 消耗>5000 & ROI>60%
        elif 4 <= days <= 7 and cost > 5000 and roi > 60:
            rec["tier"] = "档位B·中期放量"
            hits_b.append(rec)
    hits_a.sort(key=lambda x: -x["cost"])
    hits_b.sort(key=lambda x: -x["cost"])
    return hits_a, hits_b, len(latest)


# ---------------- 维度二：TT端原生爆款 ----------------
def dim2_tt(iaa_rows, thresholds):
    a_th = thresholds.get("TT端原生", 1_000_000)
    # YbneOB: r[0]剧名 r[1]首发 r[2]IAA日期 r[3]上周期 r[4]本周期 r[5]备注
    agg = defaultdict(lambda: {"prev": 0.0, "cur": 0.0, "launch": "", "n": 0})
    for rn, r in iaa_rows[2:]:
        if len(r) < 5:
            continue
        name = r[0].strip()
        if not name:
            continue
        cur = num(r[4])
        prev = num(r[3])
        if cur is None and prev is None:
            continue  # 核心指标缺失剔除
        a = agg[name]
        a["cur"] += cur or 0.0
        a["prev"] += prev or 0.0
        a["n"] += 1
        if not a["launch"]:
            a["launch"] = r[1].strip()
    hit_ok, hit_surge = [], []
    for name, a in agg.items():
        if not clean_ok(a["cur"], None, a["cur"], need_cost=False, need_play=True):
            continue
        rec = {"name": name, "cur": a["cur"], "prev": a["prev"],
               "delta": a["cur"] - a["prev"], "launch": a["launch"]}
        if a["cur"] >= a_th:
            hit_ok.append(rec)
        if rec["delta"] > 1_000_000:
            hit_surge.append(rec)
    hit_ok.sort(key=lambda x: -x["cur"])
    hit_surge.sort(key=lambda x: -x["delta"])
    return hit_ok, hit_surge, a_th, len(agg)


# ---------------- 维度三：自然流达标 ----------------
def dim3_organic(organic_rows, thresholds):
    a_th = thresholds.get("YT渠道", 100_000)
    # GR7ek8: r[1]剧目类型 r[2]首发 r[3]剧名 r[4]语种 r[5]YT有效播放量
    agg = defaultdict(lambda: {"play": 0.0, "type": "", "launch": "", "langs": 0})
    for rn, r in organic_rows[3:]:
        if len(r) < 6:
            continue
        name = r[3].strip()
        if not name:
            continue
        p = num(r[5])
        if p is None:
            continue  # 播放缺失剔除
        a = agg[name]
        a["play"] += p
        a["langs"] += 1
        if not a["type"]:
            a["type"] = r[1].strip()
        if not a["launch"]:
            a["launch"] = r[2].strip()
    hits = []
    for name, a in agg.items():
        if not clean_ok(None, None, a["play"], need_cost=False, need_play=True):
            continue
        if a["play"] >= a_th:
            hits.append({"name": name, "play": a["play"], "type": a["type"],
                         "launch": a["launch"], "langs": a["langs"]})
    hits.sort(key=lambda x: -x["play"])
    return hits, a_th, len(agg)


# ---------------- 播报生成 ----------------
def build_report(d1, d2, d3):
    ha, hb, d1_total = d1
    tt_ok, tt_up, tt_th, tt_total = d2
    org_ok, org_th, org_total = d3
    L = []
    L.append("🎯 **【海外剧目数据雷达 · 三维度监控播报】**")
    L.append(f"数据源：数据总表（截至 2026/12/10）｜规则：分渠道播放分级标准")
    L.append("")

    # 维度一
    L.append("### 📶 维度一｜海外AI本土剧 · IAP起量信号")
    if not ha and not hb:
        L.append("（本维度暂无命中档位剧目）")
    if ha:
        L.append(f"**档位A·首发黑马（0-3天｜消耗>1000 且 ROI>50%）— {len(ha)} 部**")
        for i, r in enumerate(ha, 1):
            L.append(f"{i}. **《{r['name']}》**（上线{r['days']}天·{r['auth']}）— 消耗 **{money(r['cost'])}** ｜ ROI **{r['roi']:.2f}%**（ROI0 {r['roi0']:.2f}%）｜ 播放 {wan(r['play'])}")
    if hb:
        L.append(f"**档位B·中期放量（4-7天｜消耗>5000 且 ROI>60%）— {len(hb)} 部**")
        for i, r in enumerate(hb, 1):
            L.append(f"{i}. **《{r['name']}》**（上线{r['days']}天·{r['auth']}）— 消耗 **{money(r['cost'])}** ｜ ROI **{r['roi']:.2f}%**（ROI0 {r['roi0']:.2f}%）")
    L.append("")

    # 维度二
    L.append(f"### 🔥 维度二｜TT端原生爆款监控（A级阈值 {wan(tt_th)}）")
    if not tt_ok and not tt_up:
        L.append("（本维度暂无命中剧目）")
    if tt_ok:
        L.append(f"**规则1·达标播报（播放量≥A级）— {len(tt_ok)} 部**")
        for i, r in enumerate(tt_ok[:15], 1):
            L.append(f"{i}. **《{r['name']}》** — TT原生播放 **{wan(r['cur'])}**")
        if len(tt_ok) > 15:
            L.append(f"（另有 {len(tt_ok)-15} 部达标，明细见看板）")
    if tt_up:
        L.append(f"**规则2·爆量预警（单周期新增>100万）— {len(tt_up)} 部**")
        for i, r in enumerate(tt_up[:15], 1):
            L.append(f"{i}. ⚡ **《{r['name']}》** — 本周期 {wan(r['cur'])} ／ 上周期 {wan(r['prev'])} ｜ **新增 +{wan(r['delta'])}**")
        if len(tt_up) > 15:
            L.append(f"（另有 {len(tt_up)-15} 部爆量，明细见看板）")
    L.append("")

    # 维度三
    L.append(f"### 🌊 维度三｜自然流达标监控（YT A级阈值 {wan(org_th)}）")
    if not org_ok:
        L.append("（本维度暂无命中剧目）")
    else:
        L.append(f"**播放量≥A级 — {len(org_ok)} 部**")
        for i, r in enumerate(org_ok[:15], 1):
            L.append(f"{i}. **《{r['name']}》**（{r['type']}·{r['langs']}语种）— YT播放 **{wan(r['play'])}**")
        if len(org_ok) > 15:
            L.append(f"（另有 {len(org_ok)-15} 部达标，明细见看板）")
    L.append("")
    L.append(f"---")
    L.append(f"📊 清洗后样本：IAP {d1_total} 部 ｜ TT原生 {tt_total} 部 ｜ 自然流 {org_total} 部")
    return "\n".join(L)


def send_group_card(report, chat_id):
    cwd = Path.cwd()
    with tempfile.NamedTemporaryFile("w", suffix=".md", dir=cwd, delete=False, encoding="utf-8") as f:
        f.write(report)
        tmpname = os.path.basename(f.name)
    try:
        key = f"radar-{datetime.now().strftime('%Y%m%d%H%M%S')}-{abs(hash(chat_id)) % 10000}"
        r = run_cli(["im", "+messages-send", "--chat-id", chat_id,
                     "--markdown", "@./" + tmpname, "--as", "bot",
                     "--idempotency-key", key, "--format", "json"])
        if not r.get("ok"):
            raise RuntimeError(f"飞书群发送失败: {r.get('error', {})}")
        return r.get("data", {})
    finally:
        try:
            os.unlink(cwd / tmpname)
        except FileNotFoundError:
            pass


def main():
    ap = argparse.ArgumentParser(description="海外剧目数据雷达 · 三维度监控")
    ap.add_argument("--no-send", action="store_true", help="只打印播报，不发送")
    ap.add_argument("--print-map", action="store_true", help="只打印字段映射核对结果")
    ap.add_argument("--chat-id", default=DEFAULT_GROUP_CHAT_ID, help="播报群 chat_id")
    ap.add_argument("--cache-dir", help="读取表格数据的本地缓存目录（调试用）")
    args = ap.parse_args()

    if args.print_map:
        print("=== 字段映射核对结果 ===")
        print(json.dumps(FIELD_MAP, ensure_ascii=False, indent=2))
        return

    rule_rows = fetch_sheet(SHEETS["rule"], args.cache_dir)
    thresholds = parse_rules(rule_rows)
    print("=== 分级标准 A 级阈值 ===", json.dumps(thresholds, ensure_ascii=False), file=sys.stderr)

    d1 = dim1_iap(fetch_sheet(SHEETS["iap"], args.cache_dir))
    d2 = dim2_tt(fetch_sheet(SHEETS["iaa"], args.cache_dir), thresholds)
    d3 = dim3_organic(fetch_sheet(SHEETS["organic"], args.cache_dir), thresholds)

    report = build_report(d1, d2, d3)
    print(report)

    out = Path(__file__).parent / "海外剧目数据雷达_最新简报.md"
    out.write_text(report, encoding="utf-8")
    print(f"\n简报已保存: {out}", file=sys.stderr)

    if not args.no_send:
        sent = send_group_card(report, args.chat_id)
        print(f"飞书群卡片已发送: chat_id={args.chat_id} message_id={sent.get('message_id')}", file=sys.stderr)


if __name__ == "__main__":
    main()

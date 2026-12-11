#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
海外剧目数据雷达 · 三维度监控播报
================================================================
数据源：飞书「数据总表」（wiki ZumKw1hVsi9WDjkkyKucNTasn7c
         -> spreadsheet Zm3xsDdpRhENHxteNATcE2Zun0f）
说明：用户所指「全剧」统一明细表在工作簿中不存在，实际按三张真实表分维度取数：
  1) CHe4oP  海外ai本土剧-IAP   -> 维度一 IAP 起量信号
  2) YbneOB  全剧目-IAA（TT端原生有效播放量，含两期）-> 维度二 TT端原生爆款
  3) GR7ek8  全剧目-自然流（YT有效播放量，多语种行）-> 维度三 YT爆款剧播报
  4) 6KKK6g  分渠道播放分级标准  -> S/A 级播放量阈值字典

三维度规则：
  维度一（海外AI本土剧 IAP 起量，OR）：
    档位A 早期黑马：上线天数 0-3 且 总消耗>1000 且 ROI>50%
    档位B 中期放量：上线天数 4-7 且 总消耗>5000 且 ROI>60%
  维度二（TT端原生爆款，OR）：
    规则1 达标：播放量 >= 该渠道 S 级阈值（动态查分级标准，TT端原生 1000W+）
    规则2 增量预警：本周期播放量 - 上周期播放量 > 1,000,000
  维度三（自然流 YT爆款剧，A 级及以上）：
    播放量 >= 对应渠道 A 级阈值（YT 10万 ≤ x < 50万）

数据清洗：剔除 消耗/ROI/播放量 核心指标缺失、空值、明显异常（负值/非法）的剧目。

用法：
  python3 monitor_overseas_radar.py                    # 读取+清洗+筛选+播报+按 TEST_MODE 发送
  python3 monitor_overseas_radar.py --no-send          # 只打印播报，不发送
  python3 monitor_overseas_radar.py --print-map        # 只打印字段映射核对结果
  python3 monitor_overseas_radar.py --chat-id oc_xxx   # 指定群 chat_id（TEST_MODE=false 时生效）
  python3 monitor_overseas_radar.py --user-id ou_xxx   # 指定单聊 open_id（TEST_MODE=true 时生效）

发送目标由 .env 的 TEST_MODE 控制（默认 true）：
  TEST_MODE=true  -> 强制锁定单聊（open_id），任何 chat_id 群发都会被硬拒绝
  TEST_MODE=false -> 切回业务群（运营小组）播报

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


def _load_env(path=None):
    """读取脚本同目录 .env（简单 KEY=VALUE 解析），不覆盖已存在的环境变量。"""
    path = path or (Path(__file__).parent / ".env")
    cfg = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


_ENV_FILE = _load_env()

# 维度三活跃过滤窗口（天）：自然流表为单期快照（仅 2026/12/07 一列），
# 无本/上周期增量列、无在投状态列，故以「首发上线日期距今 <= N 天」
# 作为“近期活跃/在投”代理，排除已停更的僵尸老剧。可用 .env ORGANIC_ACTIVE_DAYS 覆盖。
ASOF_DATE = datetime(2026, 12, 7)          # 自然流表统计日期（活跃度计算基准）
ORGANIC_ACTIVE_DAYS = int(os.environ.get("ORGANIC_ACTIVE_DAYS")
                          or _ENV_FILE.get("ORGANIC_ACTIVE_DAYS") or "30")


def _env_bool(name, default=False):
    v = os.environ.get(name, _ENV_FILE.get(name))
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on")


# 测试模式：true=只发单聊给 DEFAULT_USER_ID；false=发业务群
TEST_MODE = _env_bool("TEST_MODE", default=True)
DEFAULT_USER_ID = (os.environ.get("TEST_USER_OPEN_ID") or _ENV_FILE.get("TEST_USER_OPEN_ID")
                   or "ou_610cfb85092d44e43cfc9d9f1b29569b")  # 高尔慧

# 字段映射核对（表头实际列名）
FIELD_MAP = {
    "_说明": "工作簿中不存在名为「全剧」的 sheet；按三张真实表分维度取数（用户已确认此映射）",
    "6KKK6g": {
        "TT端原生": {"级别列": "A列(第1列)", "阈值列": "B列(第2列)",
                 "S级": "1000W+ -> 10,000,000（维度二达标线）", "A级": "100W-1000W -> 1,000,000"},
        "TT小程序": {"级别列": "C列(第3列)", "阈值列": "D列(第4列)",
                 "S级": "100W+ -> 1,000,000", "A级": "50W-100W -> 500,000"},
        "YT渠道": {"级别列": "E列(第5列)", "阈值列": "F列(第6列)",
                 "S级": "≥50万 -> 500,000", "A级": "10万≤x<50万 -> 100,000（维度三达标线）"},
    },
    "CHe4oP": {"用途": "维度一 IAP起量信号（海外ai本土剧）",
             "列": ["截至日期","海外计划上线剧名","授权范围","首发上线日期","IAA日期",
               "投放时间（发布时间）","播放量","均看时长(分)","总收入","总消耗",
               "CPI","ROI","ROI0","ROI3","ROI7","备注"],
             "关键列": {"剧名":"B列(idx1)","首发上线日期":"D列(idx3)","播放量":"G列(idx6)",
                       "总消耗":"J列(idx9)","ROI":"L列(idx11)","ROI0":"M列(idx12)"}},
    "YbneOB": {"用途": "维度二 TT端原生爆款（含两期快照）",
             "列": ["海外计划上线剧名","首发上线日期","IAA日期","上周期(11/30)TT端原生播放量",
               "本周期(12/7)TT端原生播放量","备注"],
             "关键列": {"剧名":"A列(idx0)","上周期":"D列(idx3)","本周期":"E列(idx4)"}},
    "GR7ek8": {"用途": "维度三 YT爆款剧播报（自然流，剧名前向填充+多语种汇总去重；活跃窗口过滤）",
             "列": ["统计日期","剧目类型","首发上线日期","海外计划上线剧名","语种",
               "YT有效播放量","均看时长(分)"],
             "关键列": {"剧目类型":"B列(idx1)","剧名":"D列(idx3，仅剧首行有值需前向填充)",
                        "语种":"E列(idx4，含“小计”行需跳过)","YT有效播放量":"F列(idx5)"},
             "活跃口径": f"单期快照无增量列，以首发上线距统计日<= {ORGANIC_ACTIVE_DAYS}天为活跃代理(ORGANIC_ACTIVE_DAYS可配)"},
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


# ---------------- 量级脱敏（卡片仅给量级参考，不暴露精确值） ----------------
def mask_cost(v):
    """消耗脱敏：<$1k 约几百 / 1k-10k 约 $X.Xk / 10k-100k 约 $XXk / >=100k $100k+"""
    if v is None:
        return "—"
    if v < 1000:
        return f"约 ${int(round(v, -2))}"
    if v < 10000:
        return f"约 ${v/1000:.1f}k"
    if v < 100000:
        return f"约 ${int(v/1000)}k"
    return f"${int(v/10000)*10}k+"


def mask_roi(v):
    """ROI 脱敏：约 55% / 60%+ / 90%+，取整到 5 的档位"""
    if v is None:
        return "—"
    if v <= 60:
        return f"约 {int(round(v/5)*5)}%"
    return f"{int(v/10)*10}%+"


def mask_play(v):
    """播放量脱敏：约 2亿 / 约 320万 / 约 18万 / 约 8,000"""
    if v is None:
        return "—"
    if v >= 100_000_000:
        return f"约 {v/100_000_000:.1f}亿"
    if v >= 10000:
        return f"约 {int(round(v/10000))}万"
    return f"约 {int(v):,}"


def mask_delta(v):
    """增量脱敏：+100万以上 / +50万以上 / +X万"""
    if v is None or v <= 0:
        return "—"
    if v >= 1_000_000:
        return "+100万以上"
    if v >= 500_000:
        return "+50万以上"
    if v >= 10000:
        return f"+约 {int(v/10000)}万"
    return f"+约 {int(v):,}"


def prefer_english_name(name, en_name=None):
    """剧名展示：表中若有独立英文名字段则优先取英文名，否则取原剧名。

    当前 GR7ek8 无独立英文名字段，en_name 恒为 None -> 返回原剧名
    （表内本身已是英文剧名的如 Eighteen Years Hidden 天然保持英文）。
    不做跨表模糊猜测，避免把中文剧名错误替换成不对应的英文剧名。
    """
    if en_name is not None and str(en_name).strip():
        return str(en_name).strip()
    return str(name or "").strip()


def detect_col(rows, keywords):
    """在前 3 行表头中检测包含任一关键词的列索引；无则 None。

    用于未来若数据表新增「英文剧名」「上周期播放量」列时自动生效，
    当前表头不含这些关键词，故 en_col/prev_col 均为 None。
    """
    for _rn, r in rows[:3]:
        for i, c in enumerate(r):
            low = str(c).lower()
            if any(k in low for k in keywords):
                return i
    return None


# ---------------- 分级标准字典 ----------------
def parse_rules(rule_rows):
    """从 6KKK6g 解析各渠道 S/A 级播放量阈值（含兜底值）。

    返回 dict：
      TT原生_S / TT小程序_S / YT_S  —— 维度二 TT端原生用 S 级
      TT原生_A / TT小程序_A / YT_A  —— 维度三 YT爆款用 A 级
      TT端原生 / TT小程序 / YT渠道  —— 兼容旧键名（= S 级，供 build 脚本读取）
    """
    thresholds = {
        "TT原生_S": 10_000_000, "TT小程序_S": 1_000_000, "YT_S": 500_000,
        "TT原生_A": 1_000_000, "TT小程序_A": 500_000, "YT_A": 100_000,
        "TT原生_B": 100_000, "TT小程序_B": 100_000, "YT_B": 30_000,
    }
    def lower_bound(text):
        """从 '1000W+' / '100W-1000W' / '10万≤x<50万' / '≥50万' 提取下限数值。"""
        s = str(text or "")
        m = re.search(r"(\d+(?:\.\d+)?)\s*([Ww万])", s)
        if not m:
            return None
        v = float(m.group(1)) * 10000
        return int(v)

    for rn, r in rule_rows:
        if len(r) < 6:
            continue
        lvl = r[0].strip().upper()          # S / A / B / C
        lvl_yt = r[4].strip().upper()       # S级 / A级 / B级 / C级
        if lvl in ("S", "A", "B"):
            v = lower_bound(r[1])
            if v is not None:
                thresholds[f"TT原生_{lvl}"] = v
            v2 = lower_bound(r[3])
            if v2 is not None:
                thresholds[f"TT小程序_{lvl}"] = v2
        if lvl_yt in ("S级", "A级", "B级", "S", "A", "B"):
            v3 = lower_bound(r[5])
            if v3 is not None:
                thresholds[f"YT_{lvl_yt[0]}"] = v3
    # 兼容旧键名（维度二改用 S 级）
    thresholds["TT端原生"] = thresholds["TT原生_S"]
    thresholds["TT小程序"] = thresholds["TT小程序_S"]
    thresholds["YT渠道"] = thresholds["YT_S"]
    # 【强制校验】各级阈值必须为正数，否则拒绝运行（防止 0 阈值放行全表）
    for key, label in (("YT_A", "YT A级"), ("YT_B", "YT B级"),
                       ("TT原生_A", "TT原生 A级"), ("TT原生_B", "TT原生 B级")):
        check_threshold(thresholds.get(key), f"{label}阈值")
    return thresholds


def grade_of(value, prefix, thresholds):
    """依据播放量返回级别标签 S级/A级/B级/C级（只给标签，不暴露阈值数字）。

    prefix: 'TT原生' 或 'YT'；阈值按 S/A/B 三档下限逐级判定，低于 B 即为 C级。
    比对值统一为「次/播放量」数值，阈值来自 6KKK6g 分级标准表。
    """
    if value is None or value < 0:
        return "C级"
    s = check_threshold(thresholds.get(f"{prefix}_S"), f"{prefix} S级阈值")
    a = check_threshold(thresholds.get(f"{prefix}_A"), f"{prefix} A级阈值")
    b = check_threshold(thresholds.get(f"{prefix}_B"), f"{prefix} B级阈值")
    if value >= s:
        return "S级"
    if value >= a:
        return "A级"
    if value >= b:
        return "B级"
    return "C级"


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
    # 维度二达标线改为 S 级（TT端原生 1000W+）
    a_th = thresholds.get("TT原生_S", 10_000_000)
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
               "delta": a["cur"] - a["prev"], "launch": a["launch"],
               "grade": grade_of(a["cur"], "TT原生", thresholds)}
        # 仅 S 级剧目入选：取消「未达 S 级但单周期新增>100万」的单独触发条件。
        # 有近期增量的 S 级剧仍正常展示增量数字（由卡片按 delta>0 判断）。
        if a["cur"] >= a_th:
            hit_ok.append(rec)
            if rec["delta"] > 1_000_000:  # 仅作为 S 级内部的增量标记（子集，不单独入选）
                hit_surge.append(rec)
    hit_ok.sort(key=lambda x: -x["cur"])
    hit_surge.sort(key=lambda x: -x["delta"])
    return hit_ok, hit_surge, a_th, len(agg)


# ---------------- 维度三：自然流达标 ----------------
def check_threshold(value, label):
    """强制阈值合法性校验：<=0 或为空直接抛错，严禁按 0 阈值放行全表数据"""
    if value is None or value == "":
        raise ValueError(f"❌ 阈值校验失败：{label} 解析为空！拒绝以 0 阈值放行全表数据。")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"❌ 阈值校验失败：{label}={value!r} 非数值！拒绝放行全表数据。")
    if v <= 0:
        raise ValueError(f"❌ 阈值校验失败：{label}={v} <= 0！拒绝以 0 阈值放行全表数据。")
    return v


def dim3_organic(organic_rows, thresholds):
    """维度三 YT爆款剧播报（A级及以上）。

    修复要点（2026-12-11）：
      1) 阈值合法性强制校验，<=0/空直接抛错；
      2) 剧名只在该剧“首行”出现，其余语种行剧名为空 —— 采用前向填充，
         把同一剧的所有语种播放量汇总，杜绝“只用首行语种判断”；
      3) 跳过“小计”行，避免重复累计（每剧的小计=各语种之和，已交叉校验一致）；
      4) 活跃过滤：自然流表为单期快照，无本/上周期增量列、无在投状态列，
         以「首发上线日期距统计日 <= ORGANIC_ACTIVE_DAYS 天」作为活跃代理，
         排除停更僵尸老剧；
      5) 严格按去重后的剧目部数统计。
      6) 每部剧记录「达到高播门槛的具体语种」列表（单语种播放量 >= YT_A），
        卡片合并为一行展示，不拆成多条重复刷屏。
    """
    a_th = check_threshold(thresholds.get("YT_A"), "YT_A（YouTube A级阈值）")
    # 入选门槛收紧为 S 级（累计播放 >= 50万）；a_th 仍作「高播语种」的单语种门槛
    s_th = check_threshold(thresholds.get("YT_S"), "YT_S（YouTube S级阈值）")

    # 自动探测可选列：独立英文名字段 / 上周期播放量列（当前表均无 -> None）
    en_col = detect_col(organic_rows, ("英文剧名", "英语剧名", "english title", "english name", "英文名"))
    prev_col = detect_col(organic_rows, ("上周期", "上期播放", "previous", "上周"))

    # GR7ek8: r[1]剧目类型 r[2]首发 r[3]剧名(仅首行) r[4]语种 r[5]YT有效播放量
    agg = {}
    cur = None  # 前向填充的当前剧名
    for rn, r in organic_rows[3:]:
        if len(r) < 6:
            continue
        if r[3].strip():                # 剧名首行 -> 切换当前剧
            cur = r[3].strip()
        if not cur:
            continue
        lang = r[4].strip()
        if lang == "小计":              # 跳过小计行，避免重复累计
            continue
        p = num(r[5])
        if p is None or p < 0:          # 播放缺失/异常剔除
            continue
        if cur not in agg:
            agg[cur] = {"play": 0.0, "type": "", "launch": "", "langs": 0,
                        "top_lang": "", "top_lang_play": -1.0,
                        "hot_langs": {}, "en_name": "", "prev": 0.0}
        a = agg[cur]
        a["play"] += p
        a["langs"] += 1
        if not a["type"] and r[1].strip():
            a["type"] = r[1].strip()
        if not a["launch"] and r[2].strip():
            a["launch"] = r[2].strip()
        # 独立英文名字段（若表中存在则记录，优先于原剧名）
        if en_col is not None and len(r) > en_col and not a["en_name"]:
            a["en_name"] = r[en_col].strip()
        # 上周期播放量（若表中存在则累计，用于增量显隐判断）
        if prev_col is not None and len(r) > prev_col:
            pv = num(r[prev_col])
            a["prev"] += pv or 0.0
        # 记录各语种播放量 + 播放量最大的语种
        if lang and lang not in ("其他", "小计"):
            a["hot_langs"][lang] = a["hot_langs"].get(lang, 0.0) + p
            if p > a["top_lang_play"]:
                a["top_lang"] = lang
                a["top_lang_play"] = p

    total_unique = len(agg)             # 去重后的剧目部数
    hits, active_n, stale_n = [], 0, 0
    for name, a in agg.items():
        if not clean_ok(None, None, a["play"], need_cost=False, need_play=True):
            continue
        # 入选门槛收紧为 S 级（累计播放 >= 50万），A 级及以下全部过滤
        if a["play"] < s_th:
            continue
        # 活跃过滤：以首发上线天数作为“近期活跃/在投”代理
        launch_d = parse_launch_date(a["launch"])
        days = (ASOF_DATE - launch_d).days if launch_d else None
        if days is None or days < 0 or days > ORGANIC_ACTIVE_DAYS:
            stale_n += 1
            continue
        active_n += 1
        # 达到高播门槛的具体语种（单语种播放量 >= YT_A），按播放量降序
        hot_langs = sorted([l for l, v in a["hot_langs"].items() if v >= a_th],
                           key=lambda l: -a["hot_langs"][l])
        # 增量：仅当存在上周期对比列才计算，否则 None（卡片将隐藏增量段）
        delta = None
        if prev_col is not None and a["prev"] > 0:
            delta = a["play"] - a["prev"]
        hits.append({"name": name, "play": a["play"], "type": a["type"],
                     "launch": a["launch"], "langs": a["langs"], "days": days,
                     "top_lang": a["top_lang"], "hot_langs": hot_langs,
                     "en_name": a["en_name"], "delta": delta,
                     "grade": grade_of(a["play"], "YT", thresholds)})

    hits.sort(key=lambda x: -x["play"])
    return hits, a_th, total_unique, {"active": active_n, "stale": stale_n}


# ---------------- 播报生成 ----------------
ASOF = "2026/12/10"           # 数据统计日期
MAX_PER_DIM = 8               # 每维度卡片最多展示条数（其余引导看板，防卡片过长）


def _join_fields(*parts):
    """拼接剧目元信息，自动忽略空值/None/空字符串，不显示 'None'。"""
    return " · ".join(p for p in parts if p is not None and str(p).strip() != "")


def build_report(d1, d2, d3):
    ha, hb, d1_total = d1
    tt_ok, tt_up, tt_th, tt_total = d2
    org_ok, org_th, org_total, org_stat = d3

    # 各维度总数（TT 按剧名去重：达标/爆量重叠只算一部）
    iap_total = len(ha) + len(hb)
    tt_names = {r["name"] for r in tt_ok} | {r["name"] for r in tt_up}
    tt_count = len(tt_names)
    org_count = len(org_ok)

    L = []
    # ---- 卡片标题 ----
    L.append(f"# 📡 海外短剧发行起量雷达 | {ASOF}")
    L.append("")
    # ---- 顶部摘要（纯客观汇总，无角色/部门引导话术）----
    L.append(
        f"今日重点异动扫描完成：捕捉到 **{iap_total} 部** IAP起量信号剧、"
        f"**{tt_count} 部** TT端原生高热剧、**{org_count} 部** YouTube 高播爆款剧。"
        f"具体动态如下👇"
    )
    L.append("")
    L.append("---")
    L.append("")

    # ================= 1️⃣ IAP 起量信号 =================
    L.append(f"### 1️⃣ 海外AI本土剧 — IAP起量信号 📶 首发黑马 ⚠️（共 {iap_total} 部）")
    if iap_total == 0:
        L.append("今日暂无新增 IAP 起量信号剧目")
    else:
        items = []
        for r in ha:
            items.append((r, "早期起量黑马"))
        for r in hb:
            items.append((r, "稳步放量期"))
        for r, sig in items[:MAX_PER_DIM]:
            # 主投渠道=授权范围(近似)，语种=海外英语剧(表内无独立列)；空值自动隐藏
            meta = _join_fields(r.get("auth"), "海外英语剧")
            head = f"* **《{r['name']}》**"
            if meta:
                head += f" | {meta}"
            L.append(head)
            L.append(f"  * **信号状态**：{sig}（上线约 {r['days']} 天）")
            L.append(f"  * **量级参考**：累计消耗 **{mask_cost(r['cost'])}** | 回收表现 **{mask_roi(r['roi'])}**")
            L.append("")

    # ================= 2️⃣ TT 端原生爆款预警（仅 S 级）=================
    L.append(f"### 2️⃣ TT端原生爆款预警 🔥（共 {tt_count} 部）")
    if tt_count == 0:
        L.append("今日暂无新增 TT 端原生 S 级爆款剧目")
    else:
        merged = {}
        for r in tt_ok:
            merged.setdefault(r["name"], {"cur": r["cur"], "delta": r["delta"],
                                          "grade": r.get("grade", "C级")})
        for r in tt_up:
            if r["name"] in merged:
                merged[r["name"]]["delta"] = max(merged[r["name"]]["delta"], r["delta"])
        rank = sorted(merged.items(), key=lambda kv: -kv[1]["cur"])
        for name, info in rank[:MAX_PER_DIM]:
            L.append(f"* **《{name}》** | TT端原生 · **{info['grade']}**")
            # 量级参考：累计播放必有；近期增量仅当 >0 时拼接，否则整段省略
            ref = f"* **量级参考**：累计播放 **{mask_play(info['cur'])}**"
            delta = info["delta"]
            if delta is not None and delta > 0:
                ref += f" | 近期增量 **{mask_delta(delta)}**"
            L.append(ref)
            L.append("")

    # ================= 3️⃣ YouTube 高播爆款监控 =================
    # 模板：剧名优先英文名 + 具体高播语种合并一行；增量仅在 >0 时显示，否则整段去掉。
    L.append(f"### 3️⃣ YouTube 高播爆款监控 📺（共 {org_count} 部）")
    if org_count == 0:
        L.append("今日暂无新增 YouTube S 级爆款剧目")
    else:
        for r in org_ok[:MAX_PER_DIM]:
            title = prefer_english_name(r["name"], r.get("en_name"))
            # 具体高播语种：优先「达到高播门槛的语种」列表，缺失时回退到播放量最大语种
            langs = r.get("hot_langs") or ([r["top_lang"]] if r.get("top_lang") else [])
            lang_txt = " / ".join(langs)
            head = f"* **《{title}》** | YouTube"
            if lang_txt:
                head += f" · {lang_txt}"
            head += f" · **{r.get('grade', 'C级')}**"
            L.append(head)
            # 播放表现：累计播放必有；近期增量仅当 >0 时拼接，否则整段省略
            perf = f"* **播放表现**：累计播放 **{mask_play(r['play'])}**"
            delta = r.get("delta")
            if delta is not None and delta > 0:
                perf += f" | 近期增量 **{mask_delta(delta)}**"
            L.append(perf)
            L.append("")

    # 卡片在第三板块内容结束后直接收尾，底部不附加分割线/提示语/备注
    return "\n".join(L).rstrip()


def send_card(report, chat_id=None, user_id=None):
    """发送播报卡片：user_id -> 单聊(open_id)；chat_id -> 群聊。二者互斥。

    【硬闸】TEST_MODE=true 时，任何 chat_id（群聊）发送都会被拒绝，
    只能发到 user_id 单聊，杜绝测试期误发工作群。
    """
    if TEST_MODE:
        if chat_id:
            raise PermissionError(
                f"TEST_MODE=true：拒绝向任何群聊发送（已拦截 chat_id={chat_id}）。"
                f"测试期仅允许单聊 open_id={DEFAULT_USER_ID}。")
        if not user_id:
            raise PermissionError("TEST_MODE=true：必须指定 user_id（单聊 open_id）")
        user_id = DEFAULT_USER_ID  # 强制锁定为本人，忽略外部传入
    if bool(chat_id) == bool(user_id):
        raise ValueError("send_card 必须且只能指定 chat_id / user-id 之一")
    cwd = Path.cwd()
    with tempfile.NamedTemporaryFile("w", suffix=".md", dir=cwd, delete=False, encoding="utf-8") as f:
        f.write(report)
        tmpname = os.path.basename(f.name)
    try:
        if user_id:
            target_args = ["--user-id", user_id]
            target_label = f"单聊 {user_id}"
        else:
            target_args = ["--chat-id", chat_id]
            target_label = f"群聊 {chat_id}"
        key = f"radar-{datetime.now().strftime('%Y%m%d%H%M%S')}-{abs(hash(target_label)) % 10000}"
        r = run_cli(["im", "+messages-send"] + target_args +
                    ["--markdown", "@./" + tmpname, "--as", "bot",
                     "--idempotency-key", key, "--format", "json"])
        if not r.get("ok"):
            raise RuntimeError(f"飞书发送失败({target_label}): {r.get('error', {})}")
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
    ap.add_argument("--chat-id", default=DEFAULT_GROUP_CHAT_ID, help="播报群 chat_id（TEST_MODE=false 时生效）")
    ap.add_argument("--user-id", default=DEFAULT_USER_ID, help="测试模式单聊 open_id（TEST_MODE=true 时生效）")
    ap.add_argument("--cache-dir", help="读取表格数据的本地缓存目录（调试用）")
    args = ap.parse_args()

    mode_desc = (f"TEST_MODE=true → 强制锁定单聊 {DEFAULT_USER_ID}（群发已硬禁止）" if TEST_MODE
                 else f"TEST_MODE=false → 发业务群 {args.chat_id}")
    print(f"=== 发送模式: {mode_desc} ===", file=sys.stderr)

    if args.print_map:
        print("=== 字段映射核对结果 ===")
        print(json.dumps(FIELD_MAP, ensure_ascii=False, indent=2))
        return

    rule_rows = fetch_sheet(SHEETS["rule"], args.cache_dir)
    thresholds = parse_rules(rule_rows)
    check_threshold(thresholds.get("YT_A"), "YT_A（YouTube A级阈值）")
    print("=== 分级标准阈值（S/A）===", json.dumps(thresholds, ensure_ascii=False), file=sys.stderr)

    d1 = dim1_iap(fetch_sheet(SHEETS["iap"], args.cache_dir))
    d2 = dim2_tt(fetch_sheet(SHEETS["iaa"], args.cache_dir), thresholds)
    organic_rows = fetch_sheet(SHEETS["organic"], args.cache_dir)
    d3 = dim3_organic(organic_rows, thresholds)

    # ---- 维度三诊断：阈值 / 播放量原始格式 / 前5条命中（用户排查要求）----
    org_ok, org_th, org_total, org_stat = d3
    print("\n========== 维度三(YT)排查诊断 ==========", file=sys.stderr)
    # 1) 实际解析的 YouTube A级阈值原文 + 数值
    yt_rule_text = ""
    for _rn, _r in rule_rows:
        if len(_r) >= 6 and "A级" in _r[4]:
            yt_rule_text = _r[5]
            break
    print(f"[阈值] 分级标准YT A级原文 = {yt_rule_text!r} -> 解析数值 = {org_th:,}", file=sys.stderr)
    # 2) 播放量列原始格式样本（确认非“50万当成50/0”的单位Bug）
    samples = [r[5] for _rn, r in organic_rows[3:] if len(r) > 5 and r[5].strip() and "小计" not in r[4]][:5]
    parsed = [num(s) for s in samples]
    print(f"[播放量原始样本] {samples} -> num()解析 {parsed}", file=sys.stderr)
    # 3) 去重聚合 / 活跃过滤统计
    print(f"[去重聚合] 剧目部数(按剧名去重)={org_total} ｜ 达A级且活跃={len(org_ok)} ｜ 达A级但停更老剧排除={org_stat['stale']} ｜ 活跃窗口={ORGANIC_ACTIVE_DAYS}天", file=sys.stderr)
    # 4) 前5条命中明细
    print("[前5条命中明细]", file=sys.stderr)
    for _i, r in enumerate(org_ok[:5], 1):
        print(f"  {_i}. 《{r['name']}》 play={r['play']:,.0f} 上线{r['days']}天 语种行{r['langs']} 类型={r['type']}", file=sys.stderr)
    print("==========================================\n", file=sys.stderr)

    report = build_report(d1, d2, d3)
    print(report)

    out = Path(__file__).parent / "海外剧目数据雷达_最新简报.md"
    out.write_text(report, encoding="utf-8")
    print(f"\n简报已保存: {out}", file=sys.stderr)

    if not args.no_send:
        if TEST_MODE:
            tagged = "🧪 **【个人私信测试模式·仅发本人单聊，未发任何工作群】**\n" + report
            sent = send_card(tagged, user_id=DEFAULT_USER_ID)
            print(f"[TEST_MODE] 本人单聊卡片已发送: open_id={DEFAULT_USER_ID} message_id={sent.get('message_id')}", file=sys.stderr)
        else:
            sent = send_card(report, chat_id=args.chat_id)
            print(f"[正式模式] 业务群卡片已发送: chat_id={args.chat_id} message_id={sent.get('message_id')}", file=sys.stderr)


if __name__ == "__main__":
    main()

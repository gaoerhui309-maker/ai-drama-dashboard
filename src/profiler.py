"""全量数据画像与数据质量报告生成器。

扫描全部六张工作表的每一个单元格，不抽样、不只读前几行。
输出：
  - reports/data_profile.md
  - reports/data_quality_report.md
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from pathlib import Path
from typing import Any

from openpyxl.utils import get_column_letter

from .config_loader import load_field_mapping, load_rating_rules
from .datasource import DataSource
from .utils import is_missing, parse_date, to_number

SHEET_ORDER = ["海外ai本土剧", "国内ai仿真剧", "国内真人剧", "发行总表", "重复剧集更新", "分渠道播放分级标准"]


def _pct(n: int, total: int) -> str:
    return f"{(100.0 * n / total):.1f}%" if total else "0.0%"


def _header_preview(matrix: list[list[Any]], header_rows: list[int]) -> str:
    if not matrix:
        return "(空表)"
    parts = []
    for r in header_rows:
        if r > len(matrix):
            continue
        cells = [f"{get_column_letter(i + 1)}={str(v)[:26]}" for i, v in enumerate(matrix[r - 1]) if v is not None]
        if cells:
            parts.append(f"R{r}: " + " | ".join(cells))
    return "<br>".join(parts) if parts else "(无表头)"


def build_profile(ds: DataSource, output_dir: str | Path) -> dict[str, Any]:
    """生成 data_profile.md，返回结构化画像摘要。"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    raw = ds.load_raw_cells()
    mapping = load_field_mapping()
    sheet_cfg = mapping["sheets"]
    lines: list[str] = [
        "# 数据画像报告（第一阶段 / 本地 Excel）",
        "",
        "> 本报告由全量扫描生成：读取全部 6 张工作表的每一个单元格，未抽样。",
        f"> 生成时间：{dt.datetime.now().isoformat(timespec='seconds')}",
        "",
        "## 1. 工作表总览",
        "",
        "| 工作表 | 实际行数 | 实际列数 | 非空单元格 | 表头结构 | 数据起始行 |",
        "|---|---:|---:|---:|---|---:|",
    ]
    summary: dict[str, Any] = {}
    for name in SHEET_ORDER:
        matrix = raw.get(name, [])
        rows = len(matrix)
        cols = max((len(r) for r in matrix), default=0)
        nonempty = sum(1 for row in matrix for v in row if not is_missing(v))
        cfg = sheet_cfg.get(name, {})
        hr = cfg.get("header_rows") or []
        lines.append(
            f"| {name} | {rows} | {cols} | {nonempty} | "
            f"{'多级(' + str(len(hr)) + '级)' if len(hr) > 1 else ('单行' if hr else '无表头')} | "
            f"{cfg.get('data_start_row') or '-'} |"
        )
        summary[name] = {"rows": rows, "cols": cols, "nonempty_cells": nonempty}

    lines += ["", "## 2. 表头解析与多级结构", ""]
    for name in SHEET_ORDER:
        matrix = raw.get(name, [])
        cfg = sheet_cfg.get(name, {})
        lines.append(f"### {name}")
        lines.append("")
        lines.append(_header_preview(matrix, list(cfg.get("header_rows") or [])))
        lines.append("")
        if name == "海外ai本土剧":
            lines.append("- 三级表头：R1 为顶层分组，R2 为 IAP/IAA/渠道子表头，R3 为指标粒度。")
            lines.append("- I 列（上线天数）、K 列（IAA天数）仅有表头、无数据，标记为 DERIVED。")
        elif name in ("国内ai仿真剧", "国内真人剧"):
            lines.append("- 三级表头：I-M 列为渠道指标，R2/R3 构成渠道 × 指标组合。")
            lines.append("- G/H/N/O 列仅有表头、无数据；真人剧 A 列（统计日期）、C 列（实际上线剧名）全空。")
        elif name == "发行总表":
            lines.append("- R1 为空，R2 起即为数据，无标准字段名。")
            lines.append("- 含义确认依据：跨表逐行比对 + 取值语义；无法确认的列标记 UNMAPPED。")
        elif name == "重复剧集更新":
            lines.append("- 该表为空（1×1 且 A1 为空），历史改名映射暂无数据源。")
        lines.append("")

    lines += ["## 3. 逐列字段画像（全部列）", ""]
    for name in SHEET_ORDER:
        matrix = raw.get(name, [])
        cfg = sheet_cfg.get(name, {})
        fmap = {f["column_index"]: f for f in mapping["fields"] if f["sheet"] == name}
        start = cfg.get("data_start_row") or 1
        lines.append(f"### {name}")
        lines.append("")
        lines.append("| 列 | 原始字段 | 标准字段 | 状态 | 非空数 | 空/占位数 | 唯一值数 | 示例值 |")
        lines.append("|---|---|---|---|---:|---:|---:|---|")
        for c in range(1, max((len(r) for r in matrix), default=0) + 1):
            values = [row[c - 1] if c <= len(row) else None for row in matrix]
            data_values = values[start - 1:] if start > 1 else values
            nonempty = [v for v in data_values if not is_missing(v)]
            missing = len(data_values) - len(nonempty)
            uniq = len({str(v)[:80] for v in nonempty})
            f = fmap.get(c)
            orig = (f or {}).get("original_name") or f"(无表头)第{c}列"
            std = (f or {}).get("standard_field") or "—"
            status = (f or {}).get("mapping_status") or "UNMAPPED"
            sample = " / ".join(str(v)[:22].replace("\n", " ") for v in nonempty[:2]) or "—"
            lines.append(
                f"| {get_column_letter(c)} | {orig} | {std} | {status} | "
                f"{len(nonempty)} | {missing} | {uniq} | {sample} |"
            )
        lines.append("")

    lines += ["## 4. 统计日期与周期一致性", ""]
    lines.append("| 工作表 | 源表统计日期 | 观测到的唯一统计日期 | 说明 |")
    lines.append("|---|---|---|---|")
    for name in ["海外ai本土剧", "国内ai仿真剧", "国内真人剧"]:
        cfg = sheet_cfg[name]
        matrix = raw[name]
        c = cfg["stat_date_column"]
        idx = ord(c) - ord("A") + 1
        dates = [parse_date(row[idx - 1]) for row in matrix[(cfg["data_start_row"] - 1):]]
        uniq = sorted({d.isoformat() for d in dates if d})
        lines.append(
            f"| {name} | {cfg.get('stat_date_value') or '（源为空）'} | "
            f"{', '.join(uniq) if uniq else '（无）'} | "
            f"{'统计日期缺失，需人工确认' if not uniq else ('多统计日期混用' if len(uniq) > 1 else '单一统计日期')} |"
        )
    lines += [
        "",
        "- 三张剧目表统计周期不一致：海外 2026-12-09、仿真 2026-12-11、真人剧缺失。",
        "- 发行总表无统计日期字段；不为其虚构统计日期。",
        "",
    ]

    (output_dir / "data_profile.md").write_text("\n".join(lines), encoding="utf-8")
    return summary


def build_quality_report(
    ds: DataSource,
    output_dir: str | Path,
    rows_by_sheet: dict[str, list[dict[str, Any]]],
    quality_stats: dict[str, Any],
) -> None:
    """生成 data_quality_report.md。"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    raw = ds.load_raw_cells()
    mapping = load_field_mapping()
    rules = load_rating_rules()

    lines: list[str] = [
        "# 数据质量报告（第一阶段 / 本地 Excel）",
        "",
        f"> 生成时间：{dt.datetime.now().isoformat(timespec='seconds')}",
        "> 原则：缺失数据保持 null，不自动转 0；相同数值不直接删除记录。",
        "",
        "## 1. 关键问题总览",
        "",
        "| 问题 | 数量 | 处理方式 |",
        "|---|---:|---|",
    ]
    issues = quality_stats.get("issues", {})
    for k, v in issues.items():
        lines.append(f"| {k} | {v} | 见下文 |")

    lines += ["", "## 2. 占位符与空值分布", ""]
    lines.append("| 工作表 | 单元格总数 | 空/占位 | 占比 |")
    lines.append("|---|---:|---:|---:|")
    for name in SHEET_ORDER:
        matrix = raw.get(name, [])
        total = sum(len(r) for r in matrix)
        missing = sum(1 for row in matrix for v in row if is_missing(v))
        lines.append(f"| {name} | {total} | {missing} | {_pct(missing, total)} |")

    lines += ["", "## 3. 未映射列（禁止猜测）", ""]
    lines.append("| 工作表 | 列 | 原始名称 | 原因 |")
    lines.append("|---|---|---|---|")
    for f in mapping["fields"]:
        if f["mapping_status"] == "UNMAPPED":
            lines.append(
                f"| {f['sheet']} | {f['column_letter']} | {f['original_name']} | "
                f"{f.get('notes') or '无法确定含义'} |"
            )

    lines += ["", "## 4. 日期异常", ""]
    for line in quality_stats.get("date_notes", []):
        lines.append(f"- {line}")
    lines.append("")

    lines += ["## 5. 重复记录", ""]
    lines.append("- 检测到重复组数：{}；涉及行数：{}".format(
        quality_stats.get("duplicate_groups", 0), quality_stats.get("duplicate_rows", 0)
    ))
    lines.append("- 处理策略：全部保留并写入 output/duplicate_dramas.json，**不自动删除**。")
    lines.append("")

    lines += ["## 6. 剧目匹配", ""]
    lines.append("- 成功关联到跨表身份的剧目：{}".format(quality_stats.get("matched_dramas", 0)))
    lines.append("- 未匹配/单表孤立剧目：{}（清单见 output/unmatched_dramas.json）".format(
        quality_stats.get("unmatched_dramas", 0)
    ))
    lines.append("- 模糊匹配候选：{}（仅人工审核，不自动合并；见 output/review_candidates.json）".format(
        quality_stats.get("fuzzy_candidates", 0)
    ))
    lines.append("")

    lines += ["## 7. 数据质量评级分布", ""]
    lines.append("| 评级 | 含义 | 剧目数 |")
    lines.append("|---|---|---:|")
    for g, meaning in rules["data_quality"]["grades"].items():
        lines.append(f"| {g} | {meaning} | {quality_stats.get('grade_counts', {}).get(g, 0)} |")

    lines += ["", "## 8. 缺少数据支持的指标", ""]
    for item in quality_stats.get("missing_metrics", []):
        lines.append(f"- {item}")
    lines.append("")

    (output_dir / "data_quality_report.md").write_text("\n".join(lines), encoding="utf-8")

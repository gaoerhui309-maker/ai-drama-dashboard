"""剧目统一匹配模块 —— 生成 drama_id。

匹配优先级（严格按需求）：
  1. 唯一ID（源表当前无此字段，保留接口；一旦出现自动启用）
  2. 运营版上线名  title_operational
  3. 海外计划上线名 title_overseas_plan
  4. 实际上线名    title_actual
  5. 剧本名        script_name
  6. 历史改名映射  来自 config/drama_alias.yaml

模糊匹配只生成人工审核候选，绝不自动合并。
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .config_loader import load_aliases
from .utils import dedupe, normalize_text, stable_id

STRONG_KEYS = ["unique_id", "title_operational", "title_overseas_plan", "title_actual"]
ALL_KEYS = STRONG_KEYS + ["script_name"]
FUZZY_THRESHOLD = 0.92


@dataclass
class DramaIdentity:
    drama_id: str
    canonical_name: str | None
    name_variants: list[str]
    match_source: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    unmatched_reason: str | None = None
    review_candidates: list[dict[str, Any]] = field(default_factory=list)


class UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _identifiers(row: dict[str, Any]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for key in ALL_KEYS:
        raw = row.get(key)
        norm = normalize_text(raw) if raw else None
        out[key] = norm or None
    return out


def _primary_strong(ids: dict[str, str | None]) -> str | None:
    for key in STRONG_KEYS:
        if ids.get(key):
            return ids[key]
    return None


def _match_source(ids: dict[str, str | None], alias_hit: bool) -> str:
    for key in ALL_KEYS:
        if ids.get(key):
            return {"unique_id": "唯一ID", "title_operational": "运营版上线名",
                    "title_overseas_plan": "海外计划上线名", "title_actual": "实际上线名",
                    "script_name": "剧本名"}[key]
    return "历史改名映射" if alias_hit else "无标识"


def match_dramas(
    rows_by_sheet: dict[str, list[dict[str, Any]]],
    alias_threshold: float = FUZZY_THRESHOLD,
) -> dict[str, Any]:
    """对全部行执行身份归并。

    返回：
      identities: list[DramaIdentity]
      unmatched: 单表孤立/无标识剧目清单
      duplicates: 重复记录清单（不删除）
      review_candidates: 模糊匹配候选（仅人工审核）
    """
    all_rows: list[dict[str, Any]] = []
    for sheet in ["海外ai本土剧", "国内ai仿真剧", "国内真人剧", "发行总表"]:
        all_rows.extend(rows_by_sheet.get(sheet, []))

    n = len(all_rows)
    uf = UnionFind(n)
    ids_list = [_identifiers(r) for r in all_rows]

    # ---- 优先级 1~4：强标识（唯一ID / 运营版上线名 / 海外计划上线名 / 实际上线名） ----
    strong_groups: dict[str, list[int]] = defaultdict(list)
    for i, ids in enumerate(ids_list):
        primary = _primary_strong(ids)
        if primary:
            strong_groups[primary].append(i)
    for members in strong_groups.values():
        for j in members[1:]:
            uf.union(members[0], j)

    # ---- 优先级 5：剧本名（仅当不会合并两个不同强标识时使用） ----
    script_groups: dict[str, list[int]] = defaultdict(list)
    for i, ids in enumerate(ids_list):
        if ids.get("script_name") and not _primary_strong(ids):
            script_groups[ids["script_name"]].append(i)
    for script, members in script_groups.items():
        # 剧本名可能对应多个不同剧目，只有当目标唯一时才可以归并
        candidates = {uf.find(i) for i in members}
        if len(candidates) == 1:
            anchors = [i for i, ids in enumerate(ids_list) if ids.get("script_name") == script and _primary_strong(ids)]
            distinct_anchors = {uf.find(i) for i in anchors}
            if len(distinct_anchors) == 1:
                for i in members:
                    uf.union(i, anchors[0])
            elif len(distinct_anchors) == 0:
                for j in members[1:]:
                    uf.union(members[0], j)

    # ---- 优先级 6：历史改名映射 ----
    alias_hit_rows: set[int] = set()
    alias_map: dict[str, str] = {}
    for a in load_aliases():
        alias_norm = normalize_text(a.get("alias"))
        canonical_norm = normalize_text(a.get("canonical"))
        if alias_norm and canonical_norm:
            alias_map[alias_norm] = canonical_norm
    for i, ids in enumerate(ids_list):
        for key in ALL_KEYS:
            v = ids.get(key)
            if v and v in alias_map:
                target = alias_map[v]
                anchors = [j for j, other in enumerate(ids_list) if _primary_strong(other) == target]
                if anchors:
                    uf.union(i, anchors[0])
                    alias_hit_rows.add(i)
                break

    # ---- 组装身份 ----
    components: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        components[uf.find(i)].append(i)

    identities: list[DramaIdentity] = []
    unmatched: list[dict[str, Any]] = []
    for root, members in sorted(components.items()):
        names: list[str] = []
        variants: list[str] = []
        source_kind = "无标识"
        for i in members:
            ids = ids_list[i]
            for key in ALL_KEYS:
                v = ids.get(key)
                if v:
                    variants.append(v)
            if _primary_strong(ids) and _primary_strong(ids) not in names:
                names.append(_primary_strong(ids))
            kind = _match_source(ids, i in alias_hit_rows)
            if kind != "无标识":
                source_kind = kind
        variants = dedupe(variants)
        names = sorted(set(names))
        canonical = names[0] if names else (variants[0] if variants else None)
        # 统一 ID：基于规范化剧名确定性生成；源表无唯一ID字段
        drama_id = stable_id("DRM", canonical) if canonical else stable_id("DRM", f"row:{root + 1}")
        sheets = sorted({all_rows[i]["source_sheet"] for i in members})
        identity = DramaIdentity(
            drama_id=drama_id,
            canonical_name=canonical,
            name_variants=variants,
            match_source=source_kind,
            rows=[all_rows[i] for i in members],
        )
        if len(members) == 1 and canonical is None:
            identity.unmatched_reason = "无任何可识别字段"
            unmatched.append({
                "drama_id": drama_id,
                "title": None,
                "source_sheet": all_rows[members[0]]["source_sheet"],
                "source_row": all_rows[members[0]]["source_row"],
                "reason": identity.unmatched_reason,
            })
        elif len(sheets) == 1:
            identity.unmatched_reason = "单表孤立记录（未跨表匹配）"
            unmatched.append({
                "drama_id": drama_id,
                "title": canonical,
                "source_sheet": sheets[0],
                "source_row": all_rows[members[0]]["source_row"],
                "reason": identity.unmatched_reason,
            })
        identities.append(identity)

    # ---- 模糊匹配候选（不自动合并） ----
    named = [x for x in identities if x.canonical_name]
    candidates: list[dict[str, Any]] = []
    for a_i, a in enumerate(named):
        for b in named[a_i + 1:]:
            if a.drama_id == b.drama_id:
                continue
            score = SequenceMatcher(None, a.canonical_name, b.canonical_name).ratio()
            if score >= alias_threshold:
                entry = {
                    "drama_id_a": a.drama_id,
                    "title_a": a.canonical_name,
                    "drama_id_b": b.drama_id,
                    "title_b": b.canonical_name,
                    "similarity": round(score, 4),
                    "action": "人工审核后再决定是否合并",
                }
                candidates.append(entry)
                a.review_candidates.append(entry)
                b.review_candidates.append(entry)
    candidates.sort(key=lambda x: -x["similarity"])

    # ---- 重复记录检测（同一来源表内、同一剧目、字段值完全相同） ----
    duplicates: list[dict[str, Any]] = []
    for identity in identities:
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in identity.rows:
            metric_values = {
                k: str(v) for k, v in row.items()
                if k not in ("source_row", "raw_values") and not isinstance(v, (list, dict))
            }
            key = json.dumps(metric_values, sort_keys=True, ensure_ascii=False, default=str)
            groups[key].append(row)
        for _, group in groups.items():
            if len(group) > 1:
                duplicates.append({
                    "drama_id": identity.drama_id,
                    "title": identity.canonical_name,
                    "source_sheet": group[0]["source_sheet"],
                    "source_rows": [r["source_row"] for r in group],
                    "reason": "同表内字段值完全重复（未自动删除，需人工确认）",
                })

    return {
        "identities": identities,
        "unmatched": unmatched,
        "duplicates": duplicates,
        "review_candidates": candidates,
    }


def write_match_outputs(result: dict[str, Any], output_dir: str | Path) -> None:
    from .utils import jsonable
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "unmatched_dramas.json").write_text(
        json.dumps(jsonable({"count": len(result["unmatched"]), "items": result["unmatched"]}),
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out / "duplicate_dramas.json").write_text(
        json.dumps(jsonable({"count": len(result["duplicates"]), "items": result["duplicates"]}),
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out / "review_candidates.json").write_text(
        json.dumps(jsonable({"count": len(result["review_candidates"]), "items": result["review_candidates"]}),
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

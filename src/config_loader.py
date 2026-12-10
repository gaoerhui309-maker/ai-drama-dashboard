"""配置加载器：所有映射与规则均从 config/*.yaml 读取。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


@lru_cache(maxsize=None)
def load_yaml(filename: str) -> dict[str, Any]:
    """带缓存的 YAML 加载：配置在运行期间不变，避免逐剧目重复读盘。"""
    path = CONFIG_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"配置文件格式应为字典: {path}")
    return data


def load_field_mapping() -> dict[str, Any]:
    return load_yaml("field_mapping.yaml")


def load_rating_rules() -> dict[str, Any]:
    return load_yaml("rating_rules.yaml")


def load_feishu_schema() -> dict[str, Any]:
    return load_yaml("feishu_tables.yaml")


def load_aliases() -> list[dict[str, Any]]:
    data = load_yaml("drama_alias.yaml")
    return list(data.get("aliases") or [])


def fields_for_sheet(sheet: str) -> list[dict[str, Any]]:
    """返回某张表用于标准模型的列映射（排除 UNMAPPED）。"""
    return [
        f
        for f in load_field_mapping()["fields"]
        if f["sheet"] == sheet and f["mapping_status"] in ("MAPPED", "DERIVED")
    ]


def all_unmapped() -> list[dict[str, Any]]:
    return [f for f in load_field_mapping()["fields"] if f["mapping_status"] == "UNMAPPED"]

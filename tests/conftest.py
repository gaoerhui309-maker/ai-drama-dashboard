"""pytest 公共配置：保证从项目根目录导入 src。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def make_row(sheet: str, row: int, **kwargs) -> dict:
    base = {
        "source_sheet": sheet,
        "source_row": row,
        "stat_date": None,
        "first_launch_date": None,
        "iaa_date": None,
        "title_operational": None,
        "title_overseas_plan": None,
        "title_actual": None,
        "script_name": None,
        "unique_id": None,
        "license_scope": None,
        "raw_values": {},
    }
    base.update(kwargs)
    return base


@pytest.fixture
def project_root() -> Path:
    return PROJECT_ROOT

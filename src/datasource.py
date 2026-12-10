"""数据源抽象层。

第一阶段：ExcelDataSource 读取本地 Excel。
未来阶段：实现 DataSource 接口即可无缝切换飞书 API，业务模块无需改动。

接口约定（见 config/feishu_tables.yaml adapter_contract）：
  - load_sheets() -> {sheet_name: [row_dict, ...]}
  - load_grading_standard() -> dict
  - load_raw_cells() -> 用于数据画像的原始矩阵（可选）
  - 缺失值一律为 None；不删除重复记录；保留 source_sheet / source_row。
"""

from __future__ import annotations

import warnings
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.utils import get_column_letter

from .config_loader import load_field_mapping, load_rating_rules
from .utils import clean_placeholder

warnings.filterwarnings("ignore", message=".*extension is not supported.*")

DATA_SHEETS = ["海外ai本土剧", "国内ai仿真剧", "国内真人剧", "发行总表", "重复剧集更新"]
STANDARD_SHEET = "分渠道播放分级标准"


class DataSource(ABC):
    """统一数据源接口。"""

    @abstractmethod
    def load_sheets(self) -> dict[str, list[dict[str, Any]]]:
        """返回标准字段命名的行数据。"""

    @abstractmethod
    def load_grading_standard(self) -> dict[str, Any]:
        """返回渠道分级原始阈值（用于报告与校验）。"""

    @abstractmethod
    def load_raw_cells(self) -> dict[str, list[list[Any]]]:
        """返回每张表的原始单元格矩阵，用于完整数据画像。"""


class ExcelDataSource(DataSource):
    """本地 Excel 数据源（第一阶段唯一启用的实现）。"""

    def __init__(self, excel_path: str | Path):
        self.excel_path = Path(excel_path)
        if not self.excel_path.exists():
            raise FileNotFoundError(f"Excel 文件不存在: {self.excel_path}")
        self._field_mapping = load_field_mapping()
        self._sheet_cfg = self._field_mapping["sheets"]
        # read_only=False：该文件的 dimension 元数据不可靠，必须全量加载
        self._workbook = openpyxl.load_workbook(
            self.excel_path, read_only=False, data_only=True
        )

    def close(self) -> None:
        self._workbook.close()

    def _mapped_fields(self, sheet: str) -> list[dict[str, Any]]:
        return [
            f
            for f in self._field_mapping["fields"]
            if f["sheet"] == sheet and f["mapping_status"] in ("MAPPED", "DERIVED")
        ]

    def load_raw_cells(self) -> dict[str, list[list[Any]]]:
        cached = getattr(self, "_raw_cache", None)
        if cached is not None:
            return cached
        result: dict[str, list[list[Any]]] = {}
        for ws in self._workbook.worksheets:
            matrix: list[list[Any]] = []
            for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column):
                matrix.append([cell.value for cell in row])
            result[ws.title] = matrix
        self._raw_cache = result
        return result

    def load_grading_standard(self) -> dict[str, Any]:
        ws = self._workbook[STANDARD_SHEET]
        rows = []
        for r in range(1, ws.max_row + 1):
            rows.append([clean_placeholder(ws.cell(row=r, column=c).value) for c in range(1, 7)])
        return {"sheet": STANDARD_SHEET, "rows": rows}

    def load_sheets(self) -> dict[str, list[dict[str, Any]]]:
        result: dict[str, list[dict[str, Any]]] = {}
        for sheet in DATA_SHEETS:
            result[sheet] = self._load_sheet(sheet)
        return result

    def _load_sheet(self, sheet: str) -> list[dict[str, Any]]:
        ws = self._workbook[sheet]
        cfg = self._sheet_cfg.get(sheet, {})
        start = cfg.get("data_start_row") or 1
        # 以实际 max_row 为准，避免配置与实际文件不一致时漏读
        end = max(ws.max_row, cfg.get("data_end_row") or 0)
        fields = self._mapped_fields(sheet)
        if not fields:
            return []

        rows: list[dict[str, Any]] = []
        for r in range(start, end + 1):
            raw = {f["standard_field"]: clean_placeholder(ws.cell(row=r, column=f["column_index"]).value)
                   for f in fields}
            # 全空行跳过（发行总表存在 1 行全空）
            if all(v is None for v in raw.values()):
                continue
            raw["source_sheet"] = sheet
            raw["source_row"] = r
            raw["raw_values"] = {
                f"col_{get_column_letter(f['column_index'])}": ws.cell(
                    row=r, column=f["column_index"]
                ).value
                for f in self._field_mapping["fields"]
                if f["sheet"] == sheet
            }
            rows.append(raw)
        return rows


class FeishuDataSource(DataSource):
    """飞书数据源占位实现 —— 第一阶段禁止启用。

    未来接入步骤：
      1. 在 .env 中配置 APP_ID / APP_SECRET；
      2. 在 config/feishu_runtime.yaml 填入 app_token 与各 table_id；
      3. 用飞书 SDK 实现下列三个方法，返回与 ExcelDataSource 相同的结构；
      4. main.py 中通过 --source feishu 切换，业务模块零改动。
    """

    def __init__(self, *args: Any, **kwargs: Any):
        raise NotImplementedError(
            "飞书数据源尚未启用。第一阶段仅使用本地 Excel；"
            "请完成飞书应用权限配置后再实现本适配器。"
        )

    @abstractmethod
    def load_sheets(self) -> dict[str, list[dict[str, Any]]]:  # pragma: no cover
        pass

    @abstractmethod
    def load_grading_standard(self) -> dict[str, Any]:  # pragma: no cover
        pass

    @abstractmethod
    def load_raw_cells(self) -> dict[str, list[list[Any]]]:  # pragma: no cover
        pass


def build_datasource(source_type: str, excel_path: str | Path) -> DataSource:
    """数据源工厂。"""
    if source_type == "excel":
        return ExcelDataSource(excel_path)
    if source_type == "feishu":
        return FeishuDataSource()
    raise ValueError(f"未知数据源类型: {source_type}（可选 excel / feishu）")

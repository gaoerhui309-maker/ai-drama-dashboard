"""通用工具：标准化、占位符处理、数值/日期/ROI 解析。

设计原则：
  - 缺失就是 None，绝不自动变成 0。
  - 占位符（/、—、\\、N/A 等）一律视为缺失。
  - 真实数值 0 保留为 0，不与缺失混淆。
"""

from __future__ import annotations

import datetime as dt
import hashlib
import math
import re
import unicodedata
from collections.abc import Iterable
from typing import Any

# 与 config/rating_rules.yaml 中 data_quality.missing_placeholders 保持一致
PLACEHOLDERS = {"/", "—", "-", "\\", "n/a", "na", "无简介", "", "none", "null"}


def is_missing(value: Any) -> bool:
    """判断一个原始值是否应视为缺失。"""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str):
        return value.strip().lower() in PLACEHOLDERS
    return False


def clean_placeholder(value: Any) -> Any:
    """把占位符转换为 None；其他值原样返回。"""
    return None if is_missing(value) else value


def normalize_text(value: Any) -> str | None:
    """剧名标准化：去首尾空白、全角转半角、合并空白、统一大小写。

    仅用于匹配候选生成，不改写原始剧名。
    """
    if is_missing(value):
        return None
    s = unicodedata.normalize("NFKC", str(value)).strip()
    s = re.sub(r"\s+", "", s)
    s = s.replace("：", ":").replace("，", ",").replace("！", "!").replace("？", "?")
    return s.lower()


def stable_id(prefix: str, value: str, length: int = 10) -> str:
    """基于稳定输入生成确定性 ID，保证同一输入永远得到同一 ID。"""
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:length].upper()
    return f"{prefix}-{digest}"


def to_number(value: Any) -> float | int | None:
    """数值标准化。

    - 占位符 -> None
    - 真实 0 -> 0 / 0.0（不会被当作缺失）
    - '$500+'、'1,234'、'82.95%' 等做解析
    - 无法解析的字符串 -> None（不猜测）
    """
    if is_missing(value):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return value
    s = str(value).strip().replace(",", "").replace(" ", "")
    if s in PLACEHOLDERS:
        return None
    is_percent = s.endswith("%")
    s = s.rstrip("%").lstrip("+").replace("$", "")
    # 处理 "$500+" 这类区间下界
    s = s.replace("+", "")
    if s in ("", "-"):
        return None
    try:
        num = float(s)
    except ValueError:
        return None
    if is_percent:
        num = num / 100.0
    if num.is_integer() and not is_percent:
        return int(num)
    return num


def parse_roi(value: Any) -> float | None:
    """ROI 统一为 ratio。

    0.8295 -> 0.8295；'82.95%' -> 0.8295；'/' -> None；0 -> 0.0。
    """
    return to_number(value)


def parse_duration_minutes(value: Any, *, excel_time_serial: bool = False) -> float | None:
    """均看时长标准化为分钟。

    源表《海外ai本土剧》AB 列单元格格式为 h:mm，但业务含义是 mm:ss
    （例如 22:09 = 22 分 09 秒 = 22.15 分钟），不能按 22 小时 9 分钟解析。
    - datetime.time / datetime.datetime（Excel h:mm 读取结果）-> mm:ss
    - 字符串 'mm:ss' / 'mm:ss:ff' -> mm:ss
    - 纯数字 -> 已是分钟，原样保留
    - excel_time_serial=True 时，0 < 数值 <= 2 的非整数小数按 Excel 时间序列值
      处理（一天的小数部分），乘以 24 还原为分钟：0.669444 -> 16.07 分钟。
      该开关仅用于 yt_avg_watch_min；iap_avg_watch_min 中的 0.22/0.74 等是
      真实分钟值，不能乘 24。
    """
    if is_missing(value):
        return None
    if isinstance(value, dt.timedelta):
        return value.total_seconds() / 60.0
    if isinstance(value, (dt.datetime, dt.time)):
        return value.hour + value.minute / 60.0 + value.second / 3600.0
    s = str(value).strip()
    if re.fullmatch(r"\d{1,3}:\d{1,2}(:\d{1,2})?", s):
        parts = [int(p) for p in s.split(":")]
        if len(parts) == 3:
            # mm:ss:ff
            return parts[0] + (parts[1] * 60 + parts[2]) / 3600.0
        # mm:ss
        return parts[0] + parts[1] / 60.0
    num = to_number(value)
    if num is None:
        return None
    if excel_time_serial and 0 < num <= 2 and not float(num).is_integer():
        return num * 24.0
    return num


def parse_date(value: Any) -> dt.date | None:
    """日期标准化为 datetime.date；无法解析返回 None。"""
    if is_missing(value):
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    s = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def iso_date(value: dt.date | None) -> str | None:
    return value.isoformat() if value else None


def days_between(start: dt.date | None, end: dt.date | None) -> int | None:
    """end - start 的自然日差值；任一为空返回 None。"""
    if start is None or end is None:
        return None
    return (end - start).days


def jsonable(value: Any) -> Any:
    """把 Python 对象转为严格 JSON 可用的结构（NaN/Infinity -> None）。"""
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v) for v in value]
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


def dedupe(values: Iterable[str]) -> list[str]:
    """保序去重。"""
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        if v and v not in seen:
            seen.add(v)
            out.append(v)
    return out

"""飞书自定义机器人卡片播报（可选，--notify 触发）。

配置来源优先级：真实环境变量 > 项目根目录 .env
必需变量：
    FEISHU_WEBHOOK_URL   自定义机器人 webhook 地址
    DASHBOARD_URL        看板公开访问地址（GitHub Pages）

未配置时不发送、不猜测、不伪装成功。卡片聚焦海外ai本土剧（番茄独家/非独家）。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OVERSEAS_TYPE = "海外ai本土剧"
LICENSE_SCOPES = {"番茄独家", "非独家"}
WARN_STATUSES = {"数据异常剧", "综合低效剧", "爆款冲刺剧"}


def load_env(path: Path | None = None) -> dict[str, str]:
    """读取 .env 的 KEY=VALUE；不覆盖已存在的真实环境变量。"""
    env_file = path or (PROJECT_ROOT / ".env")
    result: dict[str, str] = {}
    if env_file.exists():
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value and key not in os.environ:
                result[key] = value
    return result


def get_config() -> tuple[str | None, str | None]:
    env = load_env()
    webhook = os.environ.get("FEISHU_WEBHOOK_URL") or env.get("FEISHU_WEBHOOK_URL")
    dashboard = os.environ.get("DASHBOARD_URL") or env.get("DASHBOARD_URL")
    return (webhook or None), (dashboard or None)


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _fmt(value: float | None, digits: int = 2, percent: bool = False) -> str:
    if value is None:
        return "—"
    text = f"{value * 100:.{digits}f}%" if percent else f"{value:,.{digits}f}"
    return text


def select_overseas(dramas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [d for d in dramas
            if d.get("drama_type") == OVERSEAS_TYPE and d.get("license_scope") in LICENSE_SCOPES]


def build_card(data: dict[str, Any], dashboard_url: str) -> dict[str, Any]:
    """构造飞书交互卡片；数据缺失显示 —，不推断、不补零。"""
    selected = select_overseas(data.get("dramas") or [])
    total = len(selected)
    spends = [v for d in selected if (v := _num((d.get("iap") or {}).get("total_spend"))) is not None]
    rois = [v for d in selected if (v := _num((d.get("iap") or {}).get("roi"))) is not None]
    avg_roi = sum(rois) / len(rois) if rois else None
    black_horses = [d for d in selected if d.get("operation_status") == "首发黑马"]
    warnings = [d for d in selected if d.get("operation_status") in WARN_STATUSES]
    iap_pass = [d for d in selected if (d.get("iap") or {}).get("result") == "达标"]

    meta = data.get("meta") or {}

    def line(text: str, tag: str = "lark_md") -> dict[str, Any]:
        return {"tag": "div", "text": {"tag": tag, "content": text}}

    def drama_line(d: dict[str, Any]) -> str:
        iap = d.get("iap") or {}
        suffix = f"ROI {_fmt(_num(iap.get('roi')), 2, percent=True)}" if _num(iap.get("roi")) is not None else "ROI —"
        return f"• {d.get('title') or d.get('drama_id')}｜{d.get('cycle') or '周期未知'}｜{suffix}"

    elements: list[dict[str, Any]] = [
        line(f"**数据截止**：{meta.get('generated_at') or '—'}　**数据源**：{meta.get('source_type') or '—'}"),
        {"tag": "hr"},
        line("**📊 大盘概览**（海外ai本土剧 · 番茄独家/非独家）"),
        line(
            f"有效监控剧数 **{total}** 　"
            f"总消耗 **{_fmt(sum(spends) if spends else None)}** 　"
            f"平均ROI **{_fmt(avg_roi, 2, percent=True)}**"
        ),
        line(f"首发黑马 **{len(black_horses)}** 　IAP测出 **{len(iap_pass)}** 　重点预警 **{len(warnings)}**"),
        {"tag": "hr"},
        line("**🔥 首发黑马榜**"),
    ]

    if black_horses:
        ranked = sorted(black_horses,
                        key=lambda d: _num((d.get("iap") or {}).get("roi")) or -1,
                        reverse=True)[:5]
        elements.append(line("\n".join(drama_line(d) for d in ranked)))
    else:
        elements.append(line("当前筛选范围暂无首发黑马"))

    elements += [{"tag": "hr"}, line("**⚠️ 重点异常预警**")]
    if warnings:
        elements.append(line("\n".join(
            f"• [{d.get('operation_status')}] {d.get('title') or d.get('drama_id')}"
            for d in warnings[:5]
        )))
    else:
        elements.append(line("当前筛选范围暂无重点异常预警"))

    elements += [
        {"tag": "hr"},
        line("数据说明：缺失指标以 — 展示；IAA 收入/消耗无数据源，未宣称 IAA 转型成功。"),
        {
            "tag": "action",
            "actions": [{
                "tag": "button",
                "text": {"tag": "plain_text", "content": "打开运营看板"},
                "url": dashboard_url,
                "type": "primary",
            }],
        },
    ]

    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": "短剧运营决策｜每日播报"},
                "template": "blue",
            },
            "elements": elements,
        },
    }


def send_card(webhook: str, card: dict[str, Any], timeout: int = 10) -> dict[str, Any]:
    """推送卡片；HTTP 非 2xx 或飞书 status_code 非 0 均抛错。"""
    req = urllib.request.Request(
        webhook,
        data=json.dumps(card, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"飞书 webhook HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"飞书 webhook 网络错误：{exc.reason}") from exc
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        parsed = {"raw": body[:200]}
    if isinstance(parsed, dict) and parsed.get("StatusCode") not in (None, 0):
        raise RuntimeError(f"飞书返回错误 StatusCode={parsed.get('StatusCode')}: {parsed.get('StatusMessage')}")
    return parsed

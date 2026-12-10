#!/usr/bin/env python3
"""全渠道短剧运营决策系统入口。

用法：
    python3 main.py                          # 本地 Excel，生成 output/data.json + 根目录 data.json
    python3 main.py --source excel
    python3 main.py --notify                 # 额外推送飞书群机器人卡片（需 .env 配置）
    python3 main.py --notify-dry-run         # 只打印卡片 JSON，不实际发送
    python3 main.py --source feishu          # 飞书应用过审后切换（当前明确拒绝）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.dashboard_data import build_dashboard_data  # noqa: E402
from src.notifier import build_card, get_config, send_card  # noqa: E402
from src.pipeline import run_pipeline  # noqa: E402
from src.utils import jsonable  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="全渠道短剧运营决策系统 - 数据底座与看板")
    parser.add_argument("--source", choices=["excel", "feishu"], default="excel",
                        help="数据源类型；飞书应用过审前仅支持 excel")
    parser.add_argument("--excel", default=str(PROJECT_ROOT / "input" / "数据总表.xlsx"),
                        help="Excel 文件路径")
    parser.add_argument("--output", default=str(PROJECT_ROOT / "output"), help="输出目录")
    parser.add_argument("--reports", default=str(PROJECT_ROOT / "reports"), help="报告目录")
    parser.add_argument("--notify", action="store_true", help="推送飞书群机器人卡片")
    parser.add_argument("--notify-dry-run", action="store_true", help="仅打印卡片 JSON，不发送")
    args = parser.parse_args()

    if args.source == "feishu":
        print("飞书数据源尚未启用。请先完成飞书应用权限配置与表 ID 填写，再切换。")
        return 2

    data = run_pipeline(
        excel_path=args.excel,
        output_dir=args.output,
        reports_dir=args.reports,
        source_type=args.source,
    )
    print(f"完成：共处理 {data['summary']['total_dramas']} 部剧目")
    print(f"  data.json          -> {Path(args.output) / 'data.json'}")
    print(f"  data_profile.md    -> {Path(args.reports) / 'data_profile.md'}")
    print(f"  data_quality_report.md -> {Path(args.reports) / 'data_quality_report.md'}")
    print(f"  运营状态分布       -> {data['operations']['by_status']}")

    # 前端看板专用精简数据（与 index.html 同目录，供 GitHub Pages 直接读取）
    dashboard_payload = jsonable(build_dashboard_data(data))
    dashboard_path = PROJECT_ROOT / "data.json"
    dashboard_path.write_text(
        json.dumps(dashboard_payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"  看板数据           -> {dashboard_path}")

    if args.notify or args.notify_dry_run:
        webhook, dashboard_url = get_config()
        if not dashboard_url:
            print("缺少 DASHBOARD_URL：请在 .env 中配置看板公开地址后再播报。")
            return 2
        card = build_card(dashboard_payload, dashboard_url)
        if args.notify_dry_run:
            print(json.dumps(card, ensure_ascii=False, indent=2))
            print("（dry-run：未发送任何消息）")
            return 0
        if not webhook:
            print("缺少 FEISHU_WEBHOOK_URL：请在 .env 中配置群机器人地址后再播报。")
            return 2
        try:
            result = send_card(webhook, card)
        except RuntimeError as exc:
            print(f"播报失败：{exc}")
            return 3
        print(f"播报已发送：{result if isinstance(result, dict) else str(result)[:120]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

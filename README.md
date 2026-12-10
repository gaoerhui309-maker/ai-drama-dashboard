# 全渠道短剧运营决策系统 · 数据底座 + 看板

> 当前状态：飞书开放平台应用仍在管理员审核中，继续以本地 Excel 为数据源。
> 已交付可部署 GitHub Pages 的单页看板、飞书自定义机器人播报模块（可选、需 `.env` 配置）。
> **未连接飞书多维表格 API；未提交任何 Token / `.env` / 原始 Excel。**

---

## 1. 环境要求与运行结果

| 项目 | 值 |
|---|---|
| Python | 3.13.12（要求 3.10+） |
| 依赖 | pandas 3.1.2、openpyxl 3.1.5、PyYAML 6.0.4、pytest 9.2.0 |
| 数据源 | `input/数据总表.xlsx`（6 张工作表，全量扫描） |
| 测试 | `python3 -m pytest tests/ -q` → **36 passed** |

### 快速开始

```bash
cd /Users/gangganghaoyingshi/WorkBuddy/2026-12-10-20-18-46
pip install -r requirements.txt
python3 main.py                    # 生成 output/data.json + 根目录看板 data.json
python3 -m pytest tests/ -q        # 运行测试
python3 -m http.server 8000        # 本地预览 http://localhost:8000/index.html

# 飞书群机器人播报（可选，需先在 .env 配置 FEISHU_WEBHOOK_URL 与 DASHBOARD_URL）
python3 main.py --notify-dry-run   # 只打印卡片 JSON，不发送
python3 main.py --notify           # 实际推送卡片
```

---

## 2. 项目结构

```
.
├── main.py                       # 入口（--source / --notify / --notify-dry-run）
├── index.html                    # 交互式单页看板（GitHub Pages 入口）
├── data.json                     # 看板专用精简数据（根目录，放行提交）
├── requirements.txt
├── .gitignore                    # 严格忽略 input/output/.env，放行 index.html 与根目录 data.json
├── .env.example                  # 环境变量示例（凭据一律留空）
├── input/
│   └── 数据总表.xlsx              # 原始 Excel（已被 .gitignore 忽略）
├── config/
│   ├── field_mapping.yaml        # 100 列字段映射（含状态与依据）
│   ├── rating_rules.yaml         # 评级/周期/授权规则（唯一规则来源）
│   ├── feishu_tables.yaml        # 飞书表结构模板（无凭据）
│   └── drama_alias.yaml          # 历史改名映射（当前为空模板）
├── src/
│   ├── utils.py                  # 标准化：日期/数值/ROI/占位符
│   ├── config_loader.py          # YAML 配置加载（带缓存）
│   ├── datasource.py             # 数据源抽象 + Excel 实现 + 飞书占位
│   ├── profiler.py               # 全量画像与质量报告
│   ├── matcher.py                # drama_id 统一匹配
│   ├── cleaner.py                # 数据清洗与质量评级
│   ├── rating.py                 # 业务计算（周期/IAP/渠道/综合）
│   ├── operations.py             # 动态运营决策
│   ├── dashboard_data.py         # 看板精简数据构建（剥离调试字段）
│   ├── notifier.py               # 飞书自定义机器人卡片播报（可选）
│   └── pipeline.py               # 流水线编排
├── reports/
│   ├── data_profile.md           # 数据画像（6 表每列统计）
│   └── data_quality_report.md    # 数据质量报告
├── output/
│   ├── data.json                 # 第一版数据底座
│   ├── unmatched_dramas.json     # 未匹配剧目清单
│   ├── duplicate_dramas.json     # 重复剧目清单（不自动删除）
│   └── review_candidates.json    # 模糊匹配人工审核候选
├── tests/                        # 36 个单元测试
└── docs/
    ├── feishu_integration.md     # 飞书 API 接入说明
    └── feishu_params_checklist.md# 下一阶段需提供的参数清单
```

---

## 3. 数据处理流水线

```
Excel 6 张表
   │
   ├─① 全量画像 → reports/data_profile.md
   │
   ├─② 剧目匹配 → drama_id（优先级：唯一ID → 运营版上线名 → 海外计划上线名
   │                → 实际上线名 → 剧本名 → 历史改名映射）
   │              模糊匹配只进 review_candidates.json
   │
   ├─③ 数据清洗 → 日期标准化 / 占位符 / 数值 / ROI / 周期 / 异常标记 / 质量评级
   │
   ├─④ 业务计算 → cycle / IAP / TT原生 / TT小程序 / YT / 综合发行评级
   │              （综合评级与运营状态独立存储）
   │
   └─⑤ 运营决策 → 9 类运营状态 + operation_action/reason/next_review_date
                  → output/data.json
```

---

## 4. 本阶段结果摘要

- 处理剧目：**2085 部**
- 跨表成功匹配：**1146 部**
- 单表孤立（发行总表独有）：**939 部** → 需人工确认
- 模糊匹配候选：**20 条** → 仅人工审核，未自动合并
- 数据质量分布：A 652 / B 118 / C 318 / D 997
- IAP 评级：达标 15 / 未达标 150 / 数据不足 1920
- 运营状态：待人工确认 1259 / IAA候选 489 / 商务评估 208 / 待上线 54 / 常规观察 47 / 综合低效 11 / 首发黑马 5 / 成熟期优质 9 / 爆款冲刺 1 / 数据异常 2
- 待上线 54 部（排期已定、未到上线日且无消耗）不进异常池，也不进 IAA/商务池；仅 2 部“未到上线日但已有消耗”保留日期异常提示（Too Late, Sun God / My Broke Groom Is a Billionaire）。

---

## 5. 明确回答：哪些字段已经匹配成功

**已确认并完成映射（80 列 MAPPED + 6 列 DERIVED）：**

1. **海外ai本土剧（28 列全部）**：统计日期、海外计划上线剧名、剧本名、剧目类型、授权范围、卡点集、剧目标签、首发上线日期、IAA日期、IAP 全部 10 个指标（投放时间/播放量/均看时长/总收入/总消耗/CPI/ROI/ROI0/ROI3/ROI7）、实际发行定级、发行预评级、TT小程序/IAA测试/TT原生/YT 播放与时长。
2. **国内ai仿真剧（18 列全部）**、**国内真人剧（18 列全部）**：上线剧名、剧本名、首发上线日期、IAA日期、渠道播放量组、实际发行定级(新)、发行预评级、剧目类型、授权范围、版权所属。
3. **发行总表（16 列经交叉验证）**：A 上线剧名（与海外表 208/208、仿真剧 724/724 完全一致）、B 剧本名、C 剧目类型、D 授权范围、E 版权所属、G 首发上线日期、H IAA日期、I 审核状态、J 上线状态、M 发行预评级（与海外表 103/103 一致）、N 实际发行定级（121/121 一致）、O 发行渠道、T 风险标记、U 频类、V 简介、W 网盘链接。
4. **分渠道播放分级标准（6 列）**：三套渠道的级别与阈值列，已解析为配置。

**6 个 DERIVED 列**：上线天数、IAA天数（源表仅有表头无数据，由统计日期 − 上线日期计算；未上线时为 `null`，不产生负数）。

---

## 6. 明确回答：哪些字段还需要人工确认

**14 列 UNMAPPED（未进入标准模型，禁止猜测）：**

| 工作表 | 列 | 原因 |
|---|---|---|
| 发行总表 | F | 日期值，早于首发上线日期；疑似立项/制作/交付日期 |
| 发行总表 | K | 非空值全部为“是”，无表头，标志位含义不明 |
| 发行总表 | L | 评级值，与 M/N 均不一致，疑似剧本/制作端评级 |
| 发行总表 | P、Q | 整列为空且无表头 |
| 发行总表 | R | 混合文本（原名/原简介/重点测试剧标记） |
| 发行总表 | S | 更新备注类文本 |
| 发行总表 | X–AD（7 列） | 标签组，无表头，具体分类名不能确认 |

**其他需人工确认项：**

- **939 部单表孤立剧目**：仅存在于发行总表，未在三张运营表中出现 → `output/unmatched_dramas.json`
- **20 条模糊匹配候选**：相似度 ≥0.92 但未确定性合并 → `output/review_candidates.json`
- **历史改名映射**：《重复剧集更新》工作表为空，`config/drama_alias.yaml` 为空模板。
- **统计日期不一致**：海外 2026-12-09、仿真 2026-12-11、真人剧缺失。
- **当日消耗**：源表只有“总消耗”，0-3 天规则使用总消耗代理，需业务确认。

---

## 7. 明确回答：哪些业务规则可以自动执行

| 规则 | 状态 | 依据 |
|---|---|---|
| 上线周期 0-3 / 3-7 / 7-14 / 14-30 / 30天以上 | ✅ 自动 | 边界：3→0-3，7→3-7，14→7-14，30→14-30 |
| IAP 四档评级（严格大于阈值） | ✅ 自动 | 1000/ROI0 50%、5000/ROI0 60%、20000/ROI 60%、100000/ROI 100% |
| TT原生 S/A/B/C | ✅ 自动 | 1000W+/100W-1000W/10W-100W/<10W（有效累计播放量） |
| TT小程序 S/A/B/C | ✅ 自动 | 100W+/50W-100W/10W-50W/<10W（累计播放量） |
| YT S/A/B/C | ✅ 自动 | 评级去掉“级”字；恰好 30000 播放量归 B 级 |
| 综合发行评级 | ✅ 自动 | 优先实际评级，缺失时用预评级并标注来源 |
| 待上线拆分 | ✅ 自动 | 上线日晚于统计日且无消耗 → 待上线；有消耗 → 日期异常 |
| 综合低效剧 | ✅ 自动 | 必须 ROI<0.5 且 IAP 未达标 且评级 B/C 且无 S/A 自然流渠道 |
| 授权范围判断 | ✅ 自动 | IAA/商务白名单；缺失时保守不进入；待上线剧不提前进入 |
| IAA 转型声明 | 🚫 禁止 | 无 IAA 收入/消耗数据，`iaa_transition_success` 恒为 `null` |
| 重复记录删除 | 🚫 禁止 | 只标记不删除 |

---

## 8. 明确回答：哪些指标缺少数据支持

1. **IAA 实际收入、IAA 消耗** —— 源表仅有 IAA 播放量，无法评估转型成败。
2. **当日消耗** —— 只有“总消耗”，0-3 天“当日消耗>1000”使用代理值。
3. **国内ai仿真剧 / 国内真人剧的渠道播放量、实际发行定级、发行预评级** —— 数据区几乎全空。
4. **国内真人剧统计日期、实际上线剧名** —— 整列为空。
5. **历史改名映射** —— 《重复剧集更新》表为空。
6. **发行总表 14 个 UNMAPPED 列** —— 含义未确认。
7. **发行总表统计日期** —— 无此字段，未虚构。

---

## 9. 下一步接入飞书需要你完成什么

详见 [`docs/feishu_params_checklist.md`](docs/feishu_params_checklist.md) 与 [`docs/feishu_integration.md`](docs/feishu_integration.md)。

简要：
1. 在飞书开放平台创建企业自建应用，开通**多维表格**权限（`bitable:app`、`bitable:app:readonly`）。
2. 发布版本并通过管理员审核。
3. 提供 **App ID / App Secret / App Token / 4 张表的 table_id / 字段 ID 映射**。
4. 确认 6 张源表在飞书中的表结构与第一阶段的字段映射是否一致。
5. 以上完成后，实现 `FeishuDataSource` 的三个方法即可切换，**业务模块零改动**。

> 多维表格 API 接入仍待应用过审；群机器人播报使用独立的自定义机器人 Webhook，与多维表格权限无关。

---

## 10. 交互式看板（index.html）

- 纯 HTML + Tailwind CSS / ECharts / SheetJS CDN，读取同目录 `data.json`，无构建步骤。
- 默认筛选：`剧目类型 = 海外ai本土剧` 且 `授权范围 ∈ [番茄独家, 非独家]`（205 部）；授权标签可切换/清空，另有周期、评级、运营状态、剧名/剧本名搜索。
- 五大模块：① 6 项 KPI；② 首发黑马榜 + 分类预警 tab；③ 综合评级/预评级对比/三大渠道分级；④ 周期消耗与测出率 + 可排序分页明细（展开简介）；⑤ 2–5 部剧 ROI 成长曲线与播放/消耗对比。
- 「导出当前筛选结果 (Excel)」按当前筛选条件即时生成 xlsx。
- GitHub Pages：仓库根目录保留 `index.html` 与 `data.json`，开启 Pages → Deploy from a branch → `main` / root 即可。

## 11. 群机器人播报（src/notifier.py）

- 配置读取顺序：真实环境变量 > 项目根目录 `.env`；必需 `FEISHU_WEBHOOK_URL`、`DASHBOARD_URL`（见 `.env.example`）。
- 卡片只统计 `海外ai本土剧 ∩ (番茄独家|非独家)`：大盘概览、首发黑马榜（Top5）、重点异常预警、看板跳转按钮。
- 未配置变量时明确报错退出，不发送、不伪装成功；`--notify-dry-run` 只打印卡片 JSON，便于联调。

## 12. 设计约束回顾

- ✅ 缺失数据一律 `null`，不自动转 0；真实 `0` 保留为 0。
- ✅ 两条数值相同的记录不直接删除，只写入重复清单。
- ✅ 综合发行评级与 `operation_status` 独立字段存储。
- ✅ 未上线剧目不计算负天数，不进入周期评级；无消耗者归“待上线”，不进 IAA/商务池。
- ✅ `title` 展示保留源表正常空格与大小写；匹配用的规范化名单独存于 `title_match_key`。
- ✅ YT 时长按 mm:ss 解析（22:09 = 22.15 分钟）；General 格式的小数是 Excel 时间序列值（0.669444 → 16.07 分钟，×24），仅对 `yt_avg_watch_min` 生效——`iap_avg_watch_min` 的 0.22/0.74 等是真实分钟，不做转换。
- ✅ 所有规则阈值集中在 `config/rating_rules.yaml`，代码不硬编码。
- ✅ 数据源通过 `DataSource` 接口隔离，Excel → 飞书可无缝切换。

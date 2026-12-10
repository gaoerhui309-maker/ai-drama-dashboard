# 数据画像报告（第一阶段 / 本地 Excel）

> 本报告由全量扫描生成：读取全部 6 张工作表的每一个单元格，未抽样。
> 生成时间：2026-12-10T21:37:16

## 1. 工作表总览

| 工作表 | 实际行数 | 实际列数 | 非空单元格 | 表头结构 | 数据起始行 |
|---|---:|---:|---:|---|---:|
| 海外ai本土剧 | 211 | 28 | 4362 | 多级(3级) | 4 |
| 国内ai仿真剧 | 727 | 18 | 5616 | 多级(3级) | 4 |
| 国内真人剧 | 466 | 18 | 1506 | 多级(3级) | 4 |
| 发行总表 | 2087 | 30 | 27793 | 无表头 | 2 |
| 重复剧集更新 | 1 | 1 | 0 | 无表头 | - |
| 分渠道播放分级标准 | 15 | 6 | 47 | 多级(3级) | 4 |

## 2. 表头解析与多级结构

### 海外ai本土剧

R1: A=统计日期 | B=海外计划上线剧名 | C=剧本名 | D=剧目类型 | E=授权范围 | F=卡点集 | G=剧目标签 | H=首发上线日期 | I=上线天数 | J=IAA日期 | K=IAA天数 | L=    IAP（周一、周三、周五更）11.17 | V=实际发行定级 | W=发行预评级 | X=IAA（周四更） | AA=自然流（周四更）<br>R2: L=投放时间（发布时间） | M=播放量 | N=均看时长(分) | O=总收入 | P=总消耗 | Q=CPI | R=ROI | S=ROI0 | T=ROI3 | U=ROI7 | X=TT小程序 | Y=IAA测试数据 | Z=TT端原生11.30 | AA=YT(25/1/1-26/11/29)<br>R3: X=播放量 | Y=播放量 | Z=有效播放量 | AA=有效播放量 | AB=均看时长(分)

- 三级表头：R1 为顶层分组，R2 为 IAP/IAA/渠道子表头，R3 为指标粒度。
- I 列（上线天数）、K 列（IAA天数）仅有表头、无数据，标记为 DERIVED。

### 国内ai仿真剧

R1: A=统计日期 | B=上线剧名 | C=剧本名 | D=首发上线日期 | E=实际发行日期 | F=IAA日期 | G=上线天数 | H=IAA天数 | I=IAA | L=自然流 | N=实际发行定级(新) | O=发行预评级 | P=剧目类型 | Q=授权范围 | R=版权所属<br>R2: I=TT小程序 | J=IAA测试数据 | K=TT端原生 | L=YT(25/1/1-26/11/29)<br>R3: I=播放量 | J=播放量 | K=有效播放量 | L=有效播放量 | M=均看时长(分)

- 三级表头：I-M 列为渠道指标，R2/R3 构成渠道 × 指标组合。
- G/H/N/O 列仅有表头、无数据；真人剧 A 列（统计日期）、C 列（实际上线剧名）全空。

### 国内真人剧

R1: A=统计日期 | B=上线剧名 | C=实际上线剧名 | D=剧本名 | E=首发上线日期 | F=IAA日期 | G=上线天数 | H=IAA天数 | I=IAA | L=自然流 | N=实际发行定级(新) | O=发行预评级 | P=剧目类型 | Q=授权范围 | R=版权所属<br>R2: I=TT小程序 | J=IAA测试数据 | K=TT端原生 | L=YT(25/1/1-26/11/29)<br>R3: I=播放量 | J=播放量 | K=有效播放量 | L=有效播放量 | M=均看时长(分)

- 三级表头：I-M 列为渠道指标，R2/R3 构成渠道 × 指标组合。
- G/H/N/O 列仅有表头、无数据；真人剧 A 列（统计日期）、C 列（实际上线剧名）全空。

### 发行总表

(无表头)

- R1 为空，R2 起即为数据，无标准字段名。
- 含义确认依据：跨表逐行比对 + 取值语义；无法确认的列标记 UNMAPPED。

### 重复剧集更新

(无表头)

- 该表为空（1×1 且 A1 为空），历史改名映射暂无数据源。

### 分渠道播放分级标准

R1: A=TT业务 | E=YT渠道<br>R2: A=TT端原生 | C=TT小程序 | E=YT评级标准<br>R3: A=级别 | B=有效累计播放量 | C=级别 | D=累计播放量 | E=级别 | F=累计播放量


## 3. 逐列字段画像（全部列）

### 海外ai本土剧

| 列 | 原始字段 | 标准字段 | 状态 | 非空数 | 空/占位数 | 唯一值数 | 示例值 |
|---|---|---|---|---:|---:|---:|---|
| A | 统计日期 | stat_date | MAPPED | 208 | 0 | 1 | 2026-12-09 00:00:00 / 2026-12-09 00:00:00 |
| B | 海外计划上线剧名 | title_overseas_plan | MAPPED | 208 | 0 | 208 | Before I Divorce Him I / 48 Hours To Call Off T |
| C | 剧本名 | script_name | MAPPED | 208 | 0 | 208 | 不离婚 / 48 Hours Before Our We |
| D | 剧目类型 | drama_type | MAPPED | 208 | 0 | 1 | 海外ai本土剧 / 海外ai本土剧 |
| E | 授权范围 | license_scope | MAPPED | 208 | 0 | 3 | 番茄独家 / 番茄独家 |
| F | 卡点集 | paywall_point | MAPPED | 198 | 10 | 12 | 卡9付10 / 卡5付6 |
| G | 剧目标签 | drama_tags | MAPPED | 194 | 14 | 187 | 女频、出轨、亲情、大女主、伦理、悬疑 / 女频、虐恋、心动拉扯、一夜情、禁忌恋、后宫 |
| H | 首发上线日期 | first_launch_date | MAPPED | 203 | 5 | 134 | 2026-12-19 08:00:00 / 2026-12-19 08:00:00 |
| I | 上线天数 | launch_days | DERIVED | 0 | 208 | 0 | — |
| J | IAA日期 | iaa_date | MAPPED | 203 | 5 | 115 | 2026-12-19 08:00:00 / 2026-12-19 08:00:00 |
| K | IAA天数 | iaa_days | DERIVED | 0 | 208 | 0 | — |
| L | 投放时间（发布时间） | iap_publish_date | MAPPED | 169 | 39 | 94 | 2026-12-09 00:00:00 / 2026-12-10 00:00:00 |
| M | 播放量 | iap_views | MAPPED | 169 | 39 | 111 | 560 / 82 |
| N | 均看时长(分) | iap_avg_watch_min | MAPPED | 167 | 41 | 104 | 5.88 / 0.74 |
| O | 总收入 | iap_total_revenue_raw | MAPPED | 169 | 39 | 42 | 24.99 / 0 |
| P | 总消耗 | iap_total_spend | MAPPED | 169 | 39 | 67 | 56.07 / 0 |
| Q | CPI | iap_cpi | MAPPED | 150 | 58 | 63 | 4 / 4 |
| R | ROI | iap_roi | MAPPED | 169 | 39 | 64 | 0.4457 / 0 |
| S | ROI0 | iap_roi0 | MAPPED | 169 | 39 | 61 | 0.4457 / 0 |
| T | ROI3 | iap_roi3 | MAPPED | 169 | 39 | 60 | 0.4457 / 0 |
| U | ROI7 | iap_roi7 | MAPPED | 169 | 39 | 61 | 0.4457 / 0 |
| V | 实际发行定级 | actual_release_grade | MAPPED | 121 | 87 | 5 | C / C |
| W | 发行预评级 | pre_release_grade | MAPPED | 103 | 105 | 5 | A / B |
| X | TT小程序播放量 | iaa_tt_mini_views | MAPPED | 148 | 60 | 143 | 0 / 0 |
| Y | IAA测试数据播放量 | iaa_test_views | MAPPED | 158 | 50 | 147 | 0 / 677 |
| Z | TT端原生有效播放量 | tt_native_valid_views | MAPPED | 158 | 50 | 153 | 446 / 1826 |
| AA | YT有效播放量 | yt_valid_views | MAPPED | 66 | 142 | 66 | 4107 / 26210 |
| AB | YT均看时长(分) | yt_avg_watch_min | MAPPED | 66 | 142 | 65 | 0.6694444444444444 / 22:09:00 |

### 国内ai仿真剧

| 列 | 原始字段 | 标准字段 | 状态 | 非空数 | 空/占位数 | 唯一值数 | 示例值 |
|---|---|---|---|---:|---:|---:|---|
| A | 统计日期 | stat_date | MAPPED | 724 | 0 | 1 | 2026-12-11 00:00:00 / 2026-12-11 00:00:00 |
| B | 上线剧名 | title_operational | MAPPED | 724 | 0 | 724 | 半百从军，我掌乱世风云 / 只是打卡骑行，为何全员针对我 |
| C | 剧本名 | script_name | MAPPED | 704 | 20 | 691 | 当兵就发媳妇，我怒娶十八房老婆 / 打卡双人骑行圈，开局拿捏假名媛 |
| D | 首发上线日期 | first_launch_date | MAPPED | 640 | 84 | 223 | 2026-12-20 15:00:00 / 2026-12-20 15:00:00 |
| E | 实际发行日期 | actual_release_date | MAPPED | 0 | 724 | 0 | — |
| F | IAA日期 | iaa_date | MAPPED | 628 | 96 | 222 | 2026-12-20 15:00:00 / 2026-12-20 15:00:00 |
| G | 上线天数 | launch_days | DERIVED | 0 | 724 | 0 | — |
| H | IAA天数 | iaa_days | DERIVED | 0 | 724 | 0 | — |
| I | TT小程序播放量 | iaa_tt_mini_views | MAPPED | 0 | 724 | 0 | — |
| J | IAA测试数据播放量 | iaa_test_views | MAPPED | 0 | 724 | 0 | — |
| K | TT端原生有效播放量 | tt_native_valid_views | MAPPED | 0 | 724 | 0 | — |
| L | YT有效播放量 | yt_valid_views | MAPPED | 0 | 724 | 0 | — |
| M | YT均看时长(分) | yt_avg_watch_min | MAPPED | 0 | 724 | 0 | — |
| N | 实际发行定级(新) | actual_release_grade | MAPPED | 0 | 724 | 0 | — |
| O | 发行预评级 | pre_release_grade | MAPPED | 0 | 724 | 0 | — |
| P | 剧目类型 | drama_type | MAPPED | 724 | 0 | 1 | 国内ai仿真剧 / 国内ai仿真剧 |
| Q | 授权范围 | license_scope | MAPPED | 724 | 0 | 1 | 海外可发 / 海外可发 |
| R | 版权所属 | copyright_owner | MAPPED | 724 | 0 | 1 | 刚刚好 / 刚刚好 |

### 国内真人剧

| 列 | 原始字段 | 标准字段 | 状态 | 非空数 | 空/占位数 | 唯一值数 | 示例值 |
|---|---|---|---|---:|---:|---:|---|
| A | 统计日期 | stat_date | MAPPED | 0 | 463 | 0 | — |
| B | 上线剧名 | title_operational | MAPPED | 214 | 249 | 214 | 这个婆婆她超护短 / 归国姐妹并肩,拆穿冒牌掌权者 |
| C | 实际上线剧名 | title_actual | MAPPED | 0 | 463 | 0 | — |
| D | 剧本名 | script_name | MAPPED | 202 | 261 | 202 | 金丝雀上门挑衅想让我离婚 / 假期回国撞见妹妹被骂职场妲己，我反手一巴掌杀 |
| E | 首发上线日期 | first_launch_date | MAPPED | 212 | 251 | 204 | 2026-12-11 10:00:00 / 2026-12-07 10:00:00 |
| F | IAA日期 | iaa_date | MAPPED | 212 | 251 | 204 | 2026-12-11 10:00:00 / 2026-12-07 10:00:00 |
| G | 上线天数 | launch_days | DERIVED | 0 | 463 | 0 | — |
| H | IAA天数 | iaa_days | DERIVED | 0 | 463 | 0 | — |
| I | TT小程序播放量 | iaa_tt_mini_views | MAPPED | 0 | 463 | 0 | — |
| J | IAA测试数据播放量 | iaa_test_views | MAPPED | 0 | 463 | 0 | — |
| K | TT端原生有效播放量 | tt_native_valid_views | MAPPED | 0 | 463 | 0 | — |
| L | YT有效播放量 | yt_valid_views | MAPPED | 0 | 463 | 0 | — |
| M | YT均看时长(分) | yt_avg_watch_min | MAPPED | 0 | 463 | 0 | — |
| N | 实际发行定级(新) | actual_release_grade | MAPPED | 0 | 463 | 0 | — |
| O | 发行预评级 | pre_release_grade | MAPPED | 0 | 463 | 0 | — |
| P | 剧目类型 | drama_type | MAPPED | 214 | 249 | 1 | 国内真人剧 / 国内真人剧 |
| Q | 授权范围 | license_scope | MAPPED | 214 | 249 | 1 | 海外可发 / 海外可发 |
| R | 版权所属 | copyright_owner | MAPPED | 214 | 249 | 1 | 刚刚好 / 刚刚好 |

### 发行总表

| 列 | 原始字段 | 标准字段 | 状态 | 非空数 | 空/占位数 | 唯一值数 | 示例值 |
|---|---|---|---|---:|---:|---:|---|
| A | (无表头)第1列 | title_operational | MAPPED | 2084 | 2 | 2084 | 半百从军，我掌乱世风云 / 只是打卡骑行，为何全员针对我 |
| B | (无表头)第2列 | script_name | MAPPED | 1114 | 972 | 1093 | 当兵就发媳妇，我怒娶十八房老婆 / 打卡双人骑行圈，开局拿捏假名媛 |
| C | (无表头)第3列 | drama_type | MAPPED | 2084 | 2 | 3 | 国内ai仿真剧 / 国内ai仿真剧 |
| D | (无表头)第4列 | license_scope | MAPPED | 1146 | 940 | 4 | 海外可发 / 海外可发 |
| E | (无表头)第5列 | copyright_owner | MAPPED | 2082 | 4 | 13 | 刚刚好 / 刚刚好 |
| F | (无表头)第6列 | — | UNMAPPED | 1045 | 1041 | 284 | 2026-10-08 00:00:00 / 2026-10-10 00:00:00 |
| G | (无表头)第7列 | first_launch_date | MAPPED | 1315 | 771 | 635 | 2026-12-20 15:00:00 / 2026-12-20 15:00:00 |
| H | (无表头)第8列 | iaa_date | MAPPED | 1054 | 1032 | 477 | 2026-12-20 15:00:00 / 2026-12-20 15:00:00 |
| I | (无表头)第9列 | approval_status | MAPPED | 1136 | 950 | 3 | 已过审 / 已过审 |
| J | (无表头)第10列 | online_status | MAPPED | 1002 | 1084 | 3 | 已上线 / 已上线 |
| K | (无表头)第11列 | — | UNMAPPED | 1175 | 911 | 1 | 是 / 是 |
| L | (无表头)第12列 | — | UNMAPPED | 318 | 1768 | 6 | A / B |
| M | (无表头)第13列 | pre_release_grade | MAPPED | 471 | 1615 | 8 | A / B |
| N | (无表头)第14列 | actual_release_grade | MAPPED | 123 | 1963 | 5 | C / C |
| O | (无表头)第15列 | release_channels | MAPPED | 1085 | 1001 | 8 | TT端,YT油管,TT小程序 / TT端,YT油管,TT小程序 |
| P | (无表头)第16列 | — | UNMAPPED | 0 | 2086 | 0 | — |
| Q | (无表头)第17列 | — | UNMAPPED | 0 | 2086 | 0 | — |
| R | (无表头)第18列 | — | UNMAPPED | 46 | 2040 | 3 | 原名：五十从军：我于乱世铸宏图 原简介：乱世 / 原名：我只想进圈打卡，竟成为圈内公敌 原简介 |
| S | (无表头)第19列 | — | UNMAPPED | 51 | 2035 | 36 | 亲密行为 / 18+/嫂子 |
| T | (无表头)第20列 | risk_flag | MAPPED | 14 | 2072 | 1 | TT封禁 / TT封禁 |
| U | (无表头)第21列 | audience_gender | MAPPED | 1560 | 526 | 3 | 男频 / 男频 |
| V | (无表头)第22列 | synopsis | MAPPED | 1748 | 338 | 1733 | 年过半百的穿越者李万年，身处纷乱世道，机缘觉 / 高考落幕，何欢意外激活圈层观察系统。为完成任 |
| W | (无表头)第23列 | asset_link | MAPPED | 26 | 2060 | 26 | https://pan.baidu.com/ / https://pan.baidu.com/ |
| X | (无表头)第24列 | — | UNMAPPED | 1432 | 654 | 22 | 历史｜Historical / 现代｜Modern |
| Y | (无表头)第25列 | — | UNMAPPED | 1431 | 655 | 1006 | 权力斗争｜Power Struggle,身份 / 逆袭｜Comeback,阴谋｜Conspir |
| Z | (无表头)第26列 | — | UNMAPPED | 725 | 1361 | 245 | 带娃恋爱｜Romance with Chil / 多角恋｜Love Polygon |
| AA | (无表头)第27列 | — | UNMAPPED | 671 | 1415 | 226 | 霸总宠妻｜CEO Spoils Her,甜宠 / 多人恋爱｜Polyamory |
| AB | (无表头)第28列 | — | UNMAPPED | 1419 | 667 | 838 | 穿越主角｜Time-Traveling Pr / 超能力主角｜Superpower Prota |
| AC | (无表头)第29列 | — | UNMAPPED | 936 | 1150 | 201 | 军人｜Soldier,军官｜Military / 学生｜Student,运动员｜Athlete |
| AD | (无表头)第30列 | — | UNMAPPED | 500 | 1586 | 190 | 穿越｜Transmigration,超能力｜ / 超能力｜Superpowers |

### 重复剧集更新

| 列 | 原始字段 | 标准字段 | 状态 | 非空数 | 空/占位数 | 唯一值数 | 示例值 |
|---|---|---|---|---:|---:|---:|---|
| A | (无表头)第1列 | — | UNMAPPED | 0 | 1 | 0 | — |

### 分渠道播放分级标准

| 列 | 原始字段 | 标准字段 | 状态 | 非空数 | 空/占位数 | 唯一值数 | 示例值 |
|---|---|---|---|---:|---:|---:|---|
| A | TT端原生级别 | rule_tt_native_grade | MAPPED | 10 | 2 | 10 | S / A |
| B | TT端原生有效累计播放量阈值 | rule_tt_native_threshold | MAPPED | 9 | 3 | 9 | 1000W+ / 100W-1000W |
| C | TT小程序级别 | rule_tt_mini_grade | MAPPED | 4 | 8 | 4 | S / A |
| D | TT小程序累计播放量阈值 | rule_tt_mini_threshold | MAPPED | 5 | 7 | 5 | 100W+ / 50W-100W |
| E | YT级别 | rule_yt_grade | MAPPED | 4 | 8 | 4 | S级 / A级 |
| F | YT累计播放量阈值 | rule_yt_threshold | MAPPED | 4 | 8 | 4 | ≥50万 / 10万≤播放量＜50万 |

## 4. 统计日期与周期一致性

| 工作表 | 源表统计日期 | 观测到的唯一统计日期 | 说明 |
|---|---|---|---|
| 海外ai本土剧 | 2026-12-09 | 2026-12-09 | 单一统计日期 |
| 国内ai仿真剧 | 2026-12-11 | 2026-12-11 | 单一统计日期 |
| 国内真人剧 | （源为空） | （无） | 统计日期缺失，需人工确认 |

- 三张剧目表统计周期不一致：海外 2026-12-09、仿真 2026-12-11、真人剧缺失。
- 发行总表无统计日期字段；不为其虚构统计日期。

# 飞书 API 接入说明（下一阶段）

> 第一阶段状态：**未连接**。本文件只描述接入方法，不包含任何真实凭据。
> 当前 `config/feishu_tables.yaml` 中 `status: NOT_CONNECTED`，所有 token 为 `null`。
> `main.py --source feishu` 会明确拒绝运行，直至适配器实现完成。

---

## 1. 为什么现在还不能接

1. 飞书应用权限尚未配置完成（用户已说明）。
2. 尚未提供多维表格的 `app_token` 和各 `table_id`。
3. 尚未确认标准字段与飞书字段 ID 的对应关系。
4. 因此本阶段使用本地 Excel，但**业务代码完全不知道数据来自哪里**。

---

## 2. 架构上的无缝切换设计

```
              ┌──────────────────────────┐
              │  业务模块（零改动）        │
              │  matcher / cleaner /      │
              │  rating / operations      │
              └────────────▲─────────────┘
                           │ 统一行结构
              ┌────────────┴─────────────┐
              │   DataSource 接口          │
              │  load_sheets()             │
              │  load_grading_standard()   │
              │  load_raw_cells()          │
              └────────────▲─────────────┘
                 ┌─────────┴─────────┐
         ┌───────┴───────┐   ┌───────┴───────┐
         │ ExcelDataSource│   │ FeishuDataSource│
         │  ✅ 第一阶段    │   │  ⏳ 下一阶段    │
         └───────────────┘   └───────────────┘
```

`src/datasource.py` 中 `FeishuDataSource` 已定义接口，仅 `__init__` 抛出 `NotImplementedError`。
切换时只需实现三个方法，返回与 Excel 实现完全相同的结构：

```python
{
  "海外ai本土剧": [
    {
      "stat_date": "2026-12-09",
      "title_overseas_plan": "...",
      "iap_total_spend": 1530.32,   # 缺失必须是 None，不能是 0
      "source_sheet": "海外ai本土剧",
      "source_row": 4,
      "raw_values": {"A": "...", "B": "..."}
    }
  ],
  ...
}
```

**接口硬约束**（与 `config/feishu_tables.yaml` 中 `adapter_contract` 一致）：
- 缺失值统一 `None`，不得返回 0 或空字符串。
- 不自动删除重复记录，必须保留 `source_row`。
- 保留 `source_sheet` / `source_row` 用于溯源。

---

## 3. 切换到飞书的步骤

### 步骤 A：应用与权限（需要你完成）

1. 打开 [飞书开放平台](https://open.feishu.cn/app) → 创建企业自建应用。
2. 「权限管理」开通多维表格权限：
   - `bitable:app:readonly`（读取，最低要求）
   - 如需回写运营结果：`bitable:app`
3. 「版本管理与发布」创建版本 → 提交管理员审核 → 发布。
4. 将应用添加为多维表格的协作者，授予对应表格读取权限。

### 步骤 B：填写配置（需要你提供参数）

1. 复制 `.env.example` 为 `.env`，填写 `FEISHU_APP_ID` / `FEISHU_APP_SECRET`。
   - `.env` 已加入 `.gitignore`，不会提交。
2. 创建 `config/feishu_runtime.yaml`（已被 `.gitignore` 忽略），填写：
   ```yaml
   app_token: "待填写"
   tables:
     drama_master: {table_id: "待填写"}
     metric_snapshot: {table_id: "待填写"}
     grading_result: {table_id: "待填写"}
     alias_mapping: {table_id: "待填写"}
   ```
3. 在 `config/feishu_tables.yaml` 的 `tables[].field_map` 中填写
   `{标准字段名: 飞书字段ID}`。

### 步骤 C：实现适配器（开发工作）

```python
# src/datasource.py
class FeishuDataSource(DataSource):
    def load_sheets(self): ...
    def load_grading_standard(self): ...
    def load_raw_cells(self): ...
```

- 鉴权：App ID + App Secret → `tenant_access_token`，缓存并按有效期刷新。
- 分页：多维表格记录接口默认每页 20 条，必须循环至 `has_more=false`。
- 字段：飞书返回字段名为 key，需通过 `field_map` 转成标准字段名。
- 复杂字段（多选/人员/附件）需要按飞书类型解析后再进入清洗层。

### 步骤 D：验证

```bash
python3 main.py --source feishu
python3 -m pytest tests/ -q     # 全部测试仍应通过
```

比对飞书版与 Excel 版 `data.json` 的 `summary` 差异，确认无数据丢失。

---

## 4. 建议的回写策略（下一阶段再定）

| 标准表 | 同步模式 | 说明 |
|---|---|---|
| drama_master | upsert | 按 `drama_id` 更新 |
| metric_snapshot | append | 每次统计日期追加快照，不覆盖历史 |
| grading_result | upsert | 按 `drama_id + stat_date` 更新 |
| alias_mapping | upsert | 人工确认后的改名关系 |

> 本阶段**不配置 Webhook**，不自动推送任何消息到群聊。

---

## 5. 安全提醒

- 不要把 App Secret、tenant_access_token、Webhook 地址写入任何会被提交的文件。
- `.env`、`config/feishu_runtime.yaml`、`output/*.json` 均已在 `.gitignore` 中。
- 飞书权限遵循最小必要原则：只读阶段不要申请写权限。

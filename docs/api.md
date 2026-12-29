# API 参考

- Base URL：`http://127.0.0.1:8000`
- 交互式文档：`GET /docs`（Swagger UI）、`GET /redoc`、`GET /openapi.json`
- 请求/响应均为 JSON（`Content-Type: application/json; charset=utf-8`），导入与导出接口为 `multipart/form-data` 或二进制流
- 金额与比率在 JSON 中以十进制字符串返回（如 `"80.22"`、`"0.2030"`），避免浮点误差

## 统一错误格式

```json
{
  "detail": "输入校验失败",
  "code": "validation_error",
  "errors": [
    { "field": "marketplace", "message": "平台必须是以下编码之一：amazon、tiktok_shop、ebay、shopify、other" }
  ]
}
```

| HTTP | `code` | 说明 |
| --- | --- | --- |
| 404 | `not_found` | 产品 / 报告不存在 |
| 409 | `conflict` | SKU 已存在（`errors.field = "sku"`） |
| 422 | `validation_error` | 请求体校验失败、导入校验失败、未知决策筛选值、不支持的 AI Provider、AI 设置校验失败、模型列表请求缺少/写错接口地址 |
| 502 | `ai_provider_error` | AI 引擎失败、输出不可解析，或 `/api/ai/models` 上游返回错误；`errors = { "report_id": 12, "provider": "openai_compatible" }`（报告生成）或 `{ "status": 401 }`（模型列表） |

---

## 1. 元数据与总览

### `GET /api/health`

```json
{
  "status": "ok",
  "app": "Vellora 跨境选品工作台",
  "version": "1.0.0",
  "database": "ok",
  "frozen": false,
  "rules_version": "1.0.0",
  "default_provider": "mock",
  "providers": [
    { "name": "mock", "label": "Mock 离线报告", "available": true, "is_default": true, "message": "内置离线报告生成器…", "model": "mock-selection-v1" },
    { "name": "openai_compatible", "label": "OpenAI 兼容接口", "available": false, "is_default": false, "message": "缺少配置：AI_BASE_URL、AI_API_KEY、AI_MODEL。…", "model": "" },
    { "name": "opencode", "label": "OpenCode CLI", "available": false, "is_default": false, "message": "未找到 OpenCode 可执行文件…", "model": "" }
  ]
}
```

- `version` 为应用版本（`backend/app/version.py`）；`frozen=true` 表示在打包 exe 中运行（`Vellora.exe` 的完整自更新依赖它）

### `GET /api/meta`

平台、决策、维度、国家、评分提示、规则版本、默认币种与国家。

### `GET /api/rules`

返回 `rules/selection_rules.json` 原文（含 `weights`、`decision_thresholds`、`hard_gates`、`profit`、`ratings`、`version`）。

### `GET /api/dashboard`

```json
{
  "total_products": 6,
  "by_decision": { "key_development": 1, "small_batch_test": 1, "watch": 1, "reject": 3 },
  "avg_score": "72.47",
  "avg_net_margin": "0.1889",
  "gate_passed": 3,
  "report_count": 0,
  "by_category": [{ "category": "皮卡外部改装件", "c": 6, "avg_score": "72.47" }],
  "recent": [ /* 最近更新的 5 个产品，同列表项结构 */ ]
}
```

---

## 2. 产品

### `GET /api/products`

| 查询参数 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `search` | string(≤200) | `""` | 模糊匹配名称、SKU、品类、供应商 |
| `decision` | enum | `""` | `key_development` / `small_batch_test` / `watch` / `reject`；其他值返回 422 |
| `marketplace` | string | `""` | 平台编码 |
| `category` | string(≤100) | `""` | 品类 |
| `status` | enum | `""` | `active` / `archived` |
| `limit` | int(1–200) | `100` | 每页条数 |
| `offset` | int(≥0) | `0` | 偏移 |

响应 `ProductListResponse`：

```json
{
  "items": [
    {
      "id": 1, "sku": "PT-FENDER-001", "name": "Dodge Ram 1500 …", "category": "皮卡外部改装件",
      "marketplace": "amazon", "marketplace_label": "Amazon", "country": "US", "supplier_name": "宁波某汽配厂",
      "estimated_sell_price": "169.99", "purchase_price": "58.00",
      "demand_rating": 5, "demand_verified": true, "notes": "…", "status": "active",
      "created_at": "2026-12-28T09:47:00.000000Z", "updated_at": "2026-12-28T09:47:00.000000Z",
      "score_id": 1, "total_score": "82.32", "decision": "key_development", "decision_label": "重点开发",
      "hard_gate_passed": true, "net_profit": "34.74", "net_margin": "0.2044", "breakeven_acos": "0.0367",
      "scored_at": "2026-12-28T09:47:00.000000Z"
    }
  ],
  "total": 6, "limit": 20, "offset": 0,
  "categories": ["皮卡外部改装件"],
  "marketplaces": [{ "code": "amazon", "label": "Amazon" }]
}
```

### `POST /api/products` → `201 ProductDetail`

请求体（`ProductBase`，`extra="forbid"`，未知字段 422）：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `sku` | string(1–64) | 是 | 自动转大写；不能含空白；全局唯一 |
| `name` | string(1–200) | 是 | |
| `category` | string(1–100) | 是 | |
| `marketplace` | enum | 是 | `amazon` / `tiktok_shop` / `ebay` / `shopify` / `other` |
| `country` | 2 位字母 | 否(US) | 自动转大写，如 `US`、`CA`、`DE` |
| `product_url` / `supplier_name` / `notes` | string | 否 | |
| `purchase_price` | decimal ≥0 | 是 | 采购价（USD），quantize 到分 |
| `estimated_sell_price` | decimal >0 | 是 | 预计售价 |
| `first_leg_shipping_cost` / `last_leg_shipping_cost` | decimal ≥0 | 否(0) | 头程 / 尾程 |
| `platform_fee_rate` / `return_rate` / `tax_rate` / `exchange_loss_rate` | decimal 0–1 | 否(0) | 比率的小数形式：15% 传 `0.15` |
| `advertising_cost` / `storage_cost` / `return_handling_cost` / `warranty_cost` | decimal ≥0 | 否(0) | 广告（每件）/ 仓储 / 退货处理费 / 质保售后 |
| `moq` | int 1–1000000 | 否(1) | |
| `weight_kg`、`package_length_cm`、`package_width_cm`、`package_height_cm` | decimal ≥0 | 否(0) | 仅档案与物流复核 |
| `demand_rating`、`competition_rating`、`supply_chain_rating`、`logistics_rating`、`compliance_rating`、`after_sales_rating`、`growth_rating` | int 1–5 | 是 | 专家评分 |
| `demand_verified` | bool | 否(false) | 门槛：需求已验证 |
| `platform_matched` | bool | 否(false) | 门槛：平台与模式匹配 |
| `status` | `active` / `archived` | 否(active) | |

响应 `ProductDetail` = 产品字段 + `latest_score` + `score_history`（按 id 倒序，最多 50 条）：

```json
{
  "id": 7, "sku": "PT-DEMO-001", "name": "…", "latest_score": {
    "id": 7, "product_id": 7,
    "demand_score": "100.00", "competition_score": "80.00", "profit_score": "81.76",
    "supply_chain_score": "80.00", "logistics_score": "60.00", "compliance_score": "80.00",
    "after_sales_score": "80.00", "growth_score": "80.00",
    "total_score": "82.32", "hard_gate_passed": true,
    "hard_gates": [{ "code": "stable_demand", "name": "真实稳定需求", "passed": true, "reason": "需求已验证，需求强度评分 5/5 达到门槛 3/5" }],
    "decision": "key_development", "decision_label": "重点开发",
    "reasons": ["全部硬性门槛通过；综合得分 82.32 不低于重点开发阈值 80。"],
    "net_profit": "34.74", "net_margin": "0.2044", "breakeven_acos": "0.0367",
    "profit": { "currency": "USD", "sell_price": "169.99", "gross_profit": "34.74", "…": "…" },
    "calculation": { "dimensions": [ { "key": "demand", "name": "需求强度", "rating": 5, "raw_score": "100.00", "weight": "0.2", "weighted_score": "20.00", "explanation": "专家评分 5/5 × 20 = 100.00" } ], "total_score": "82.32", "rules_version": "1.0.0" },
    "rules_version": "1.0.0", "created_at": "2026-12-28T10:00:00.000000Z"
  },
  "score_history": [ /* 同上结构，倒序 */ ]
}
```

### `GET /api/products/{product_id}` → `200 ProductDetail`（不存在 404）

### `PUT /api/products/{product_id}` → `200 ProductDetail`

请求体同 `POST`（全量字段）。更新后**追加**一条新评分快照，历史不覆盖。

### `DELETE /api/products/{product_id}` → `204`

级联删除该产品的评分历史与 AI 报告；不存在 404。

### `POST /api/products/{product_id}/recalculate` → `200 ProductDetail`

按当前规则重新计算并追加一条快照（用于规则调整后刷新结论）。

### `GET /api/products/{product_id}/export/excel`

返回 `.xlsx`（`选品评分卡_{SKU}_{YYYYMMDD}.xlsx`，含「选品评分卡」「利润测算」两个工作表）。产品不存在 404；尚无评分 422。

---

## 3. AI 报告

### `GET /api/ai/providers` → `200 ProviderHealth[]`

```json
[{ "name": "mock", "label": "Mock 离线报告", "available": true, "is_default": true, "message": "…", "model": "mock-selection-v1" }]
```

### `GET /api/ai/settings` → `200 AISettingsPublic`

读取当前 AI 引擎配置（**密钥只返回掩码**）。页面「AI 设置」使用。

```json
{
  "provider": "openai_compatible",
  "provider_source": "settings",
  "ai_proxy": "http://127.0.0.1:7897",
  "openai": {
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "api_key_set": true,
    "api_key_masked": "sk-…7890",
    "api_key_source": "settings",
    "timeout_seconds": 90.0
  },
  "opencode": {
    "command": "opencode",
    "model": "",
    "agent": "",
    "workdir": "D:\\your-path\\product-selector",
    "timeout_seconds": 120.0
  },
  "settings_file": "D:\\your-path\\product-selector\\data\\ai_settings.json",
  "settings_file_exists": true,
  "detected": { "opencode_command": "C:\\Users\\you\\AppData\\Local\\Programs\\ai.opencode.desktop\\opencode-cli.exe", "proxies": ["http://127.0.0.1:7897"] },
  "env_defaults": { "provider": "mock" },
  "note": "配置只保存在本机（已加入 .gitignore）；API Key 写入后只显示掩码…",
  "engines": [ /* 同 GET /api/ai/providers */ ]
}
```

- `provider_source`：`settings`（来自本机设置文件）/ `env`（来自环境变量或默认 `mock`）
- `openai.api_key_source`：`settings` / `env` / 空字符串（未配置）
- `detected.opencode_command`：自动探测到的本机 OpenCode CLI 路径，未找到为空字符串
- `ai_proxy`：当前生效的 AI 接口 HTTP(S) 代理（页面「网络代理」保存值 > 环境变量 `AI_PROXY` / `VELLORA_AI_PROXY` > 空）。空表示沿用系统 / 环境变量代理
- `detected.proxies`：本机常见代理端口（7897 / 7890 / 10809 等）探测结果，供页面「一键填入」

### `PUT /api/ai/settings` → `200 AISettingsPublic`

保存本机配置并**立即重建引擎**（无需重启）。请求体 `AISettingsUpdate`（`extra="forbid"`）：

```json
{
  "provider": "openai_compatible",
  "openai": {
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "api_key": "sk-xxxx",
    "clear_api_key": false,
    "timeout_seconds": 90
  },
  "opencode": {
    "command": "C:\\Users\\you\\AppData\\Local\\Programs\\ai.opencode.desktop\\opencode-cli.exe",
    "model": "",
    "agent": "",
    "workdir": ".",
    "timeout_seconds": 120
  }
}
```

| 字段 | 说明 |
| --- | --- |
| `provider` | `mock` / `openai_compatible` / `opencode`，作为新的默认引擎 |
| `openai.api_key` | 省略、`null` 或空字符串 = **保持已保存的密钥不变**；非空 = 覆盖为新密钥 |
| `openai.clear_api_key` | `true` 时删除已保存的密钥（此时 `api_key` 被忽略；若环境变量有 `AI_API_KEY` 会回落到环境变量） |
| `openai.base_url` | 非空时须为 `http://` 或 `https://` 且含主机名；空 = 回落到环境变量 |
| `openai.timeout_seconds` / `opencode.timeout_seconds` | 5–900 |
| `opencode.workdir` | 空 = 默认目录（源码运行为项目根目录，打包版为用户数据目录）；相对路径按项目根目录解析；必须已存在。读取时若已保存的旧路径失效（如旧版打包版写入的 `_MEIxxxx` 临时目录），会自动回落到默认目录并在返回中体现 |
| `ai_proxy` | AI 接口 HTTP(S) 代理，可省略（默认空）。允许省略协议（`127.0.0.1:7897` 自动补 `http://`）；须为 http/https 且包含端口；不支持 socks |

- 语义校验失败返回 `422`，`detail = "AI 设置校验失败"`，`errors` 为字段列表：`[{ "field": "openai.base_url", "message": "接口地址需以 http:// 或 https:// 开头…" }, { "field": "opencode.workdir", "message": "工作目录不存在或不是文件夹：…" }]`，且**不写文件**。
- Pydantic 校验失败同样 422（如 `provider` 取值非法、超时越界、未知字段）。
- 成功响应与 `GET /api/ai/settings` 结构相同（`engines` 反映重建后的引擎状态，`provider_source = "settings"`）。响应正文、日志均不含完整密钥。
- 写入本机 `data/ai_settings.json`（`AI_SETTINGS_PATH` 可改），文件权限尽量 0600；该文件已加入 `.gitignore`。

### `DELETE /api/ai/settings` → `200 AISettingsPublic`

删除本机配置文件并重建引擎，回到环境变量 / 默认（`mock`）状态；文件不存在时同样返回 200。不影响产品、评分与历史报告。

### `POST /api/ai/models` → `200 AIModelsResult`

请求 OpenAI 兼容接口的 `GET {base_url}/models` 并归一化返回。不修改任何配置。请求体（可省略）：

```json
{ "base_url": "https://openrouter.ai/api/v1", "api_key": "sk-or-v1-…", "ai_proxy": "http://127.0.0.1:7897" }
```

- `base_url` / `api_key` 留空时分别回落到当前生效的配置（已保存或环境变量）；`api_key` 只用于本次请求，**不会写入文件、日志或响应**；`ai_proxy` 省略（null）时用当前生效代理，传空串表示强制直连/系统代理；代理不可达时自动回退直连
- 响应：`{ "base_url": "…", "count": 460, "models": [{ "id": "deepseek/deepseek-chat", "name": "DeepSeek V3", "context_length": 163840, "prompt_usd_per_m": "0.2574", "completion_usd_per_m": "1.03" }] }`（按 `id` 排序去重，最多 800 个；无价格字段时为空字符串，免费模型为 `"0"`）
- 上游错误返回 `502 ai_provider_error`（`errors.status` 为上游 HTTP 状态码），消息为中文原因：「API Key 无效或已过期（HTTP 401）…」；404 提示该接口不支持 `/models`，可手动填写模型；网络错误提示无法连接及原因

### `POST /api/ai/test` → `200 AITestResult`

测试引擎是否真的可用（不保存配置）。请求体：

```json
{ "provider": "openai_compatible", "ai_proxy": "http://127.0.0.1:7897", "openai": { "base_url": "", "model": "", "api_key": "", "clear_api_key": false, "timeout_seconds": 90 }, "opencode": null }
```

- `openai` / `opencode` 段可省略或留空，留空字段回落到当前生效配置；`provider` 取 `mock` / `openai_compatible` / `opencode`；`ai_proxy` 省略时用当前生效代理，空串表示强制直连/系统代理
- `openai_compatible`：先请求 `/models` 校验地址与 Key（返回模型数量），若填写/保存了模型则再用该模型发送一次极小对话（`max_tokens=16`）确认可调用；模型不在列表、地区受限（403）、余额不足（402）、Key 无效（401）、限流（429）等都会返回 `ok=false` 与中文原因
- `opencode`：解析可执行文件路径并执行 `--version` 校验
- 响应：`{ "ok": true, "provider": "openai_compatible", "message": "连接成功：…", "latency_ms": 4912, "model": "deepseek/deepseek-chat", "models_count": 460, "detail": { "base_url": "…", "models_count": 460, "chat_ok": true, "chat_latency_ms": 1843, "upstream_provider": "StreamLake" } }`
- 失败时仍返回 200，`ok=false`，`message` 给出可操作原因（如「模型连通性测试失败：没有访问权限（HTTP 403）：可能是 Key 被限制、地区受限或该模型未开放。详情：This model is not available in your region.」）；`detail.chat_ok=false` 表示接口与 Key 有效但该模型无法调用；模型 ID 以 `:free` 结尾且遇到 429 时，消息会提示免费模型易限流并建议换 `deepseek/deepseek-chat`
- 响应中不包含完整 API Key

### `POST /api/products/{product_id}/reports` → `201 AIReportOut`

请求体可选：`{ "provider": "mock" }`（`extra="forbid"`）；不传或传 `null` 时使用当前默认引擎（「AI 设置」保存的 `provider`，否则环境变量 `AI_PROVIDER`，否则 `mock`）。不支持的 provider → 422。

```json
{
  "id": 3, "product_id": 7, "score_id": 7, "provider": "mock", "model_name": "mock-selection-v1",
  "prompt_version": "selection-report-v1", "status": "success", "error_message": "",
  "created_at": "2026-12-28T10:05:00.000000Z",
  "report_markdown": "# … · 选品分析报告\n\n> SKU：…\n\n## 1. 最终结论\n…",
  "structured_result": {
    "final_decision": "重点开发", "final_decision_code": "key_development",
    "hard_gates": [ { "code": "stable_demand", "name": "真实稳定需求", "passed": true, "reason": "…" } ],
    "score_table": [ { "key": "demand", "dimension": "需求强度", "score": "100.00", "weight": "20%", "weighted_score": "20.00" } ],
    "profit_summary": { "currency": "USD", "sell_price": "169.99", "gross_profit": "34.74", "net_margin": "20.44%", "breakeven_acos": "3.67%", "advertising_rate": "8.24%", "target_net_margin": "25.00%" },
    "summary": "…", "biggest_risk": "…",
    "differentiation": ["…", "…"], "keywords": ["…"], "next_actions": ["…"],
    "missing_data": ["真实搜索量…", "…"]
  },
  "raw_response": "…"
}
```

失败时返回 `502`：

```json
{ "detail": "AI 报告生成失败：模拟上游超时", "code": "provider_error", "errors": { "report_id": 4, "provider": "openai_compatible" } }
```

失败记录已写入数据库（`status = "failed"`，含 `error_message` 与 `raw_response` 片段），调用 `GET /api/reports/{report_id}` 可查看；直接再次 `POST` 即可重试。

### `GET /api/products/{product_id}/reports` → `200 AIReportSummary[]`

不含正文，仅 `id / product_id / score_id / provider / model_name / prompt_version / status / error_message / created_at`。

### `GET /api/reports/{report_id}` → `200 AIReportOut`（不存在 404）

### `GET /api/reports/{report_id}/export/markdown`

返回 `text/markdown; charset=utf-8`，`Content-Disposition` 同时带 ASCII 回退名与 UTF-8 文件名（`选品报告_{SKU}_报告{id}_{YYYYMMDD}.md`）。失败报告 422。

---

## 3.1 应用内更新与系统信息

更新源默认是 GitHub 最新 Release：`https://api.github.com/repos/Sjzbusj/Vellora/releases/latest`（`VELLORA_UPDATE_URL` 可覆盖；`VELLORA_UPDATE_CHECK=0` 关闭检查）。

### `GET /api/update/info` → `200 UpdateInfo`

不联网，返回当前版本、运行模式、更新源、最近一次检查结果与下载状态。

```json
{
  "app": "Vellora", "current_version": "1.0.0", "repo": "Sjzbusj/Vellora",
  "repo_url": "https://github.com/Sjzbusj/Vellora",
  "check_url": "https://api.github.com/repos/Sjzbusj/Vellora/releases/latest",
  "enabled": true, "frozen": true, "can_self_update": true, "mode": "windows-exe",
  "platform": "win32", "updates_dir": "C:\\Users\\you\\AppData\\Local\\Vellora\\updates",
  "proxy_configured": false, "token_configured": false,
  "last_check": null,
  "download": { "state": "idle", "version": "", "file_name": "", "saved_path": "", "downloaded": 0, "total": 0, "percent": 0.0, "error": "", "can_apply": false }
}
```

- `mode`：`windows-exe`（可一键下载并重启安装）/ `source`（源码运行，只能跳转手动下载）/ `packaged-other`
- `proxy_configured` / `token_configured`：是否设置了 `VELLORA_UPDATE_PROXY` / `VELLORA_GITHUB_TOKEN`（只返回布尔值，不返回具体值）
- `download.state`：`idle` → `downloading` → `ready` → `installing`；失败为 `error`

### `POST /api/update/check` → `200 UpdateCheckResult`

请求体（可选）：`{ "force": true }`（默认 `false`；非强制时 10 分钟内复用上次结果）。`extra="forbid"`。

```json
{
  "status": "update_available",
  "current_version": "1.0.0",
  "checked_at": "2026-12-29T07:00:00.000000Z",
  "error": "",
  "cached": false,
  "latest": {
    "version": "1.0.1", "tag": "v1.0.1", "name": "Vellora v1.0.1",
    "published_at": "2026-12-29T06:30:00Z",
    "html_url": "https://github.com/Sjzbusj/Vellora/releases/tag/v1.0.1",
    "prerelease": false,
    "notes": "## 更新内容\n\n- 新增：…\n- 修复：…\n",
    "asset": { "name": "Vellora-v1.0.1-win-x64.exe", "size": 17855839, "download_url": "https://github.com/…/Vellora-v1.0.1-win-x64.exe" }
  }
}
```

- `status`：`update_available`（有新版本）/ `up_to_date`（已是最新或远端更旧）/ `disabled`（`VELLORA_UPDATE_CHECK=0`）/ `error`（`error` 给出中文原因，`latest=null`：404 仓库不存在/私有/还没有发布 Release、403/429 限流或私有、网络不可达并附原因、超时、无法识别的数据、非法 tag 等）。上游请求失败会自动重试一次；设置 `VELLORA_UPDATE_PROXY` 走代理、`VELLORA_GITHUB_TOKEN` 访问私有仓库或提高限额
- `latest.notes` 即 GitHub Release 正文（Markdown 原文，≤20000 字符），前端渲染为「更新说明」
- `latest.asset`：从 Release 资产里挑选的 Windows 安装包（`.exe`，优先含 `win-x64` / `windows` / `setup` / `installer` 字样）；没有 exe 时为 `null`（前端提供「前往发布页面」）
- `up_to_date` 时 `latest.notes` 为空、`asset=null`；`prerelease` 为 true 时页面会标注「预发布版本」

### `POST /api/update/download` → `200 UpdateDownloadState`

开始下载「最近一次检查结果」中的安装包（后台线程）。无请求体。

- 尚未检查 / 不是 `update_available` → 422 `validation_error`
- 正在下载时重复调用 → 409 `conflict`
- 该版本无 exe 资产 → 422（`errors.html_url` 指向发布页）
- 下载地址只允许 `https://` 或本机回环 `http://127.0.0.1 / localhost`，否则 422
- 已就绪（`ready`）时再次调用直接返回当前状态

### `GET /api/update/download` → `200 UpdateDownloadState`

轮询下载进度：

```json
{ "state": "downloading", "version": "1.0.1", "file_name": "Vellora-v1.0.1-win-x64.exe",
  "saved_path": "C:\\Users\\you\\AppData\\Local\\Vellora\\updates\\Vellora-v1.0.1-win-x64.exe",
  "downloaded": 7340032, "total": 17855839, "percent": 41.1, "error": "", "can_apply": false }
```

`ready` 时 `percent=100`、`downloaded=total`、`can_apply` 在 `windows-exe` 模式下为 `true`；下载校验失败（不完整 / 超限 / HTTP 错误）进入 `error` 并清理 `.part` 临时文件。

### `POST /api/update/apply` → `200 UpdateApplyResult`

把已下载的安装包覆盖到当前 exe 并重启（仅 `windows-exe`）。

- 未就绪 → 409；更新包丢失 → 409 并把下载状态复位；文件不是有效 PE（开头不是 `MZ`）→ 422
- 非打包 / 非 Windows → 422，`detail` 说明原因，`errors = { "download_url": "...", "reason": "not_frozen" | "unsupported_platform" }`
- 成功：`{ "ok": true, "message": "正在安装更新并重启，请稍候…", "version": "1.0.1" }`；约 1 秒后旧进程退出，由后台脚本替换 exe 并启动新版本（保留数据目录与端口）；前端随后轮询 `/api/health` 直到 `version` 变为新版本

### `GET /api/system/info` → `200 SystemInfo`

```json
{ "app": "Vellora", "version": "1.0.0", "tagline": "跨境选品工作台", "frozen": false,
  "os": "Windows 11", "python": "3.13.14", "data_dir": "D:\\…\\data", "db_path": "D:\\…\\data\\products.db",
  "updates_dir": "D:\\…\\data\\updates", "repo_url": "https://github.com/Sjzbusj/Vellora",
  "lan_urls": ["http://192.168.1.20:8000"] }
```

`lan_urls` 为本机非回环 IPv4 地址拼出的访问地址，配合 `--lan`（监听 `0.0.0.0`）给同一 Wi-Fi 下的手机使用。

## 4. 导入与导出

### `GET /api/import/template`

返回导入模板 `.xlsx`（工作表：「导入数据」34 列 + 6 行示例 + 数据验证；「填写说明」）。

### `POST /api/import/preview` → `200 ImportResult`

`multipart/form-data`，字段名 `file`，支持 `.xlsx` / `.xlsm` / `.csv`，≤ 8MB。只校验不写库（`dry_run = true`、`batch_id = null`）。

### `POST /api/import/commit` → `201 ImportResult`

同上传格式。仅导入有效行并写批次；单个事务内二次校验 SKU 冲突。

```json
{
  "batch_id": 2, "filename": "产品导入.xlsx", "file_type": "xlsx", "dry_run": false,
  "total_rows": 6, "valid_rows": 5, "imported_rows": 5, "error_rows": 1,
  "errors": [{ "row": 4, "sku": "PT-MIRROR-003", "field": "平台", "message": "不支持的平台“Walmart”，可选：Amazon、TikTok Shop、eBay、独立站、其他" }],
  "preview": [],
  "status": "partial"
}
```

- `row` 为 Excel 行号（表头是第 1 行，首条数据是第 2 行）
- `status`：`preview`（预览）/ `completed`（全部成功）/ `partial`（部分成功）/ `failed`（全部失败或全为重复）
- 预览时 `preview` 返回前 20 条有效行的测算结果：

```json
{ "row": 2, "sku": "PT-FENDER-001", "name": "…", "category": "皮卡外部改装件", "marketplace": "amazon",
  "marketplace_label": "Amazon", "estimated_sell_price": "169.99", "net_profit": "34.74", "net_margin": "0.2044",
  "breakeven_acos": "0.0367", "total_score": "82.32", "decision": "key_development", "decision_label": "重点开发", "hard_gate_passed": true }
```

### `GET /api/import/batches` → `200 ImportBatchOut[]`

最近 20 个批次（新→旧），含 `errors` 明细数组。

### `GET /api/export/scores.xlsx`

汇总评分表：`选品评分表_{YYYYMMDD_HHMM}.xlsx`，含「选品评分表」（26 列）与「规则与说明」两个工作表。表头：序号、SKU、产品名称、品类、平台、国家/市场、供应商、采购价、预计售价、8 个维度得分、综合得分、硬性门槛、决策、单件毛利、净利率、保本ACOS、需求已验证、平台匹配、更新时间。

---

## 5. 页面与静态资源

| 路径 | 说明 |
| --- | --- |
| `GET /` | 单页应用入口 `index.html`（`Cache-Control: no-cache`） |
| `GET /static/*` | `app.js`、`styles.css`、`favicon.png`、`brand/vellora-logo-light.png`、`icons/icon-192.png` / `icon-512.png` / `icon-maskable-512.png` / `apple-touch-icon.png`、`manifest.webmanifest`、`sw.js` |
| `GET /favicon.ico` | 返回 PNG 图标（`favicon.png`） |
| `GET /manifest.webmanifest` | PWA 清单（`application/manifest+json`，`short_name=Vellora`、`display=standalone`、`start_url=/#/dashboard`） |
| `GET /sw.js` | Service Worker 脚本（`Service-Worker-Allowed: /`；只缓存页面与静态资源，`/api/*` 不缓存） |

## 6. curl 快速验证

```bash
curl -s http://127.0.0.1:8000/api/health
curl -s "http://127.0.0.1:8000/api/products?search=FENDER"
curl -s -X POST http://127.0.0.1:8000/api/products/1/reports -H "Content-Type: application/json" -d "{\"provider\":\"mock\"}"
curl -s -o scores.xlsx http://127.0.0.1:8000/api/export/scores.xlsx
curl -s -X POST http://127.0.0.1:8000/api/import/preview -F "file=@data/templates/product_import_template.xlsx"

# AI 设置：查看（密钥只显示掩码）→ 保存 → 删除本机设置
curl -s http://127.0.0.1:8000/api/ai/settings
curl -s -X PUT http://127.0.0.1:8000/api/ai/settings -H "Content-Type: application/json" -d "{\"provider\":\"openai_compatible\",\"openai\":{\"base_url\":\"https://api.deepseek.com/v1\",\"model\":\"deepseek-chat\",\"api_key\":\"sk-xxxx\"}}"
curl -s -X DELETE http://127.0.0.1:8000/api/ai/settings

# AI 模型列表与连接测试（api_key 留空时使用已保存/环境变量密钥）
curl -s -X POST http://127.0.0.1:8000/api/ai/models -H "Content-Type: application/json" -d '{"base_url":"https://openrouter.ai/api/v1","api_key":""}'
curl -s -X POST http://127.0.0.1:8000/api/ai/test -H "Content-Type: application/json" -d '{"provider":"openai_compatible"}'

# 应用内更新与系统信息
curl -s http://127.0.0.1:8000/api/update/info
curl -s -X POST http://127.0.0.1:8000/api/update/check -H "Content-Type: application/json" -d "{\"force\":true}"
curl -s http://127.0.0.1:8000/api/system/info
```

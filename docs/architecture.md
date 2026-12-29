# 架构说明

## 1. 目标与原则

这个项目把“选品判断”拆成三层，互不越界：

```text
输入（人工录入 / Excel 导入）
        │
        ▼
确定性计算层  ProfitService（Decimal 利润）→ ScoringService（8 项门槛 + 八维加权 + 决策）
        │  只输出结构化数字与判定，不调用任何模型
        ▼
解释层        AIReportService（Provider 抽象）→ 仅生成文本解释 → 与确定性字段合成 → 9 章节 Markdown
        │
        ▼
持久化与导出  SQLite（产品 / 评分快照 / 报告 / 导入批次）+ Excel / Markdown
```

设计原则：

1. **确定性在前，AI 在后**：AI 拿不到“改分”的权力。`compose_structured` 用系统结果覆盖 `final_decision`、`final_decision_code`、`hard_gates`、`score_table`、`profit_summary`；AI 只贡献 `summary`、`biggest_risk`、`differentiation`、`keywords`、`next_actions`、`missing_data`。
2. **规则与代码分离**：权重、阈值、门槛、净利率参数位于 `rules/selection_rules.json`，`RulesService.load()` 在启动与每次读取时校验（权重合计必须为 1、阈值必须递减、门槛顺序固定、评价范围 1–5、净利率 0–1），配置损坏直接失败而不是带病运行。
3. **金额不用浮点**：计算全程 `Decimal`，金额 `ROUND_HALF_UP` 到分；入库以 TEXT 十进制字符串保存，读出后由 Pydantic 转 `Decimal`，杜绝对账尾差。
4. **历史不可变**：`product_scores` 与 `ai_reports` 只追加。更新产品或“重新计算”会插入新快照，旧快照连同 `rules_version` 保留，便于解释“当时为什么是这个结论”。
5. **单机、少依赖**：后端仅 FastAPI / openpyxl / Pydantic；AI 的 OpenAI 兼容调用使用标准库 `urllib`，OpenCode 通过 `subprocess` 调 CLI；前端为手写原生 JS，无构建步骤、无外部 CDN，离线可用。

## 2. 分层与模块

```text
backend/app/
├── main.py            create_app()：异常处理器（DomainError / RequestValidationError 中文化）、路由注册、静态资源、/manifest.webmanifest、/sw.js
├── version.py         APP_NAME / VERSION / GITHUB_REPO / DEFAULT_UPDATE_URL（发版只改这里）
├── config.py          Settings.from_env()：路径、规则、导出、AI 兜底、更新配置；源码与打包（frozen：资源在 _MEIPASS，数据在用户目录，基准目录取 exe 所在目录而非临时解包目录，OpenCode 默认工作目录取数据目录）
├── container.py       build_container(settings)：一次性装配 Database、仓储、服务、AI 引擎、AI 设置服务与更新服务
├── database.py        Database.connect/session/migrate；session() 负责提交、回滚与关闭（Windows 下避免文件句柄占用）
├── errors.py          DomainError 体系：NotFound(404) / Conflict(409) / Validation(422) / Provider(502)
├── constants.py       平台枚举与别名、决策标签、维度字段顺序与权重键、字段分组
├── serialization.py   to_jsonable：Decimal → 字符串，供 JSON 列与导出使用
├── api/               deps.py（容器依赖、下载响应头）与五组路由（meta / products / reports / import-export / update）
├── services/
│   ├── rules_service.py    规则加载、mtime 缓存、严格校验
│   ├── profit_service.py   利润模型（纯函数式，无 IO）
│   ├── scoring_service.py  利润 → 八维 → 门槛 → 决策；build_snapshot 生成落库行
│   ├── product_service.py  产品 CRUD、列表筛选、重算、总览统计；事务内“写产品 + 写首条快照”
│   ├── ai_settings_service.py 本机 AI 配置（ai_settings.json）：读取/合并/校验/0600 原子写入、密钥掩码、OpenCode 路径探测；已保存但已失效的 OpenCode 工作目录自动回落到有效默认目录
│   ├── ai_report_service.py Provider 注册与编排、reload_providers、失败留痕、结构化合成与 Markdown 渲染
│   ├── update_service.py   应用内更新：检查 Release（失败重试一次、代理/Token、中文诊断）、语义化版本比较、缓存、下载进度、MZ 校验、安装脚本与重启
│   ├── import_service.py   表头归一化映射、逐行解析校验、预览/提交（BEGIN IMMEDIATE）、批次记录
│   └── export_service.py   导入模板、汇总评分表、单产品评分卡（openpyxl，带样式与数据验证）
├── repositories/      SQL 集中处：products / product_scores / ai_reports / import_batches
├── models/entities.py dataclass：GateResult / DimensionResult / ProfitResult / ScoreResult
├── schemas/           Pydantic v2 请求/响应模型（product / ai / update）
├── ai/
│   ├── base.py           AIProvider 抽象（analyze_product / health / health_dict）、AIResult、AIProviderError
│   ├── probe.py          AI 连通性探测：/models 归一化（价格换算、排序去重）、最小对话探测、OpenCode --version、上游错误翻译
│   ├── prompting.py      SYSTEM_PROMPT、build_context、derive_missing_data、deterministic_fields、compose_structured
│   ├── parsing.py        extract_json_object：整体 JSON → 代码块 → 扫描 raw_decode
│   ├── renderer.py       render_markdown：9 个固定章节
│   ├── mock_provider.py  离线确定性解释（无网络、无密钥）
│   ├── openai_provider.py POST {AI_BASE_URL}/chat/completions
│   └── opencode_provider.py  opencode run [--model][--agent] <prompt>
└── static/            index.html / styles.css / app.js / favicon.png / brand/ / icons/ / manifest.webmanifest / sw.js
```

项目根目录还有 `run.py`（启动器：自动开浏览器、单实例、`--lan/--port/--no-browser`，源码与打包共用）、`scripts/`（模板 / 品牌素材 / exe 构建 / 发布说明 / 示例数据）、`mobile/`（Capacitor 壳工程）与 `.github/workflows/`（CI / Release / Mobile builds）。

## 3. 数据模型

数据库：`data/products.db`（SQLite，WAL 未启用、单连接短事务）。迁移由 `backend/app/database.py::migrate()` 执行：读取 `backend/migrations/*.sql` 并按文件名顺序执行，已执行的记录在 `schema_migrations` 表；每次启动幂等。

```text
products ──1:N──> product_scores      （ON DELETE CASCADE）
   │
   └────1:N──> ai_reports             （ON DELETE CASCADE；score_id → product_scores ON DELETE SET NULL）

import_batches                         （独立，只记录批次与错误明细）
```

| 表 | 关键列 | 说明 |
| --- | --- | --- |
| `products` | `sku UNIQUE`、`marketplace`、`country`、13 个金额/比率 TEXT 列、7 个评分 INTEGER（1–5 CHECK）、`demand_verified`、`platform_matched`、`status`、`created_at/updated_at` | 金额/比率为十进制字符串；布尔以 0/1 存储 |
| `product_scores` | 8 个维度分、`total_score`、`hard_gate_passed`、`hard_gates_json`、`decision`、`decision_label`、`reasons_json`、`net_profit`、`net_margin`、`breakeven_acos`、`profit_json`、`calculation_json`、`rules_version`、`created_at` | 一次评分的完整可审计快照；`calculation_json` 保留每维原始分、权重、加权分与说明 |
| `ai_reports` | `product_id`、`score_id`、`provider`、`model_name`、`prompt_version`、`status(success/failed)`、`report_markdown`、`structured_result_json`、`raw_response`、`error_message`、`created_at` | 失败也入库（`status=failed`），用于审计与重试 |
| `import_batches` | `filename`、`file_type`、`total_rows`、`valid_rows`、`imported_rows`、`error_rows`、`status(completed/partial/failed)`、`errors_json`、`created_at` | 每次 preview 不写；commit 必写一条 |

索引：`products(category)`、`products(marketplace)`、`products(updated_at)`、`product_scores(product_id, id DESC)`、`product_scores(decision)`、`ai_reports(product_id, id DESC)`。

## 4. 关键流程

### 4.1 新增 / 更新产品

```text
POST /api/products (ProductCreate)
  → Pydantic 校验（SKU 大写去空白、平台枚举、金额 quantize 到分、比率 0–1、评分 1–5）
  → ProductService.create：SKU 冲突检查（409）
  → ScoringService.score(data, rules)
        ├─ ProfitService.calculate（全部 Decimal）
        ├─ 八维加权（逐维 round 2 位后求和）
        ├─ 8 项门槛逐项判定 → all() 得到 hard_gate_passed
        └─ 决策：门槛未过 → reject（一票否决）；否则按 80 / 65 / 50 阈值分级
  → 单事务：INSERT products + INSERT product_scores（build_snapshot）
  → 返回 ProductDetail（产品 + latest_score + score_history）
```

`PUT /api/products/{id}` 走同一套评分逻辑并追加新快照；`POST /{id}/recalculate` 不改产品，只按当前规则重算并追加快照（规则文件更新后用它批量刷新结论）。

### 4.2 导入

```text
POST /api/import/preview (dry_run=True)      POST /api/import/commit (dry_run=False, 201)
  → read_table：xlsx/xlsm（openpyxl read_only）或 csv（utf-8-sig → gb18030）
  → 表头归一化（去空白、去星号、全角括号转半角）→ HEADER_TO_FIELD
  → 必填列缺失 → 422（整份拒绝）
  → 逐行：解析各列（金额/百分比/评分/是-否/平台/国家/SKU）→ 收集字段错误
          → SKU 文件内重复 / 库内已存在 → 行级错误
          → ProductCreate 二次校验（如 MOQ 范围等）
  → 预览：返回前 20 条有效行预览（含测算后的得分/毛利/净利率/结论），不写库
  → 提交：BEGIN IMMEDIATE → 事务内再次确认 SKU 未被并发写入 → 每行 INSERT 产品 + 首条快照
          → 写入 import_batches（含全部错误明细）→ COMMIT；任何异常整体回滚
```

### 4.3 AI 报告

```text
POST /api/products/{id}/reports {provider?}
  → 读取产品、最新评分（无评分则先算一次）、规则
  → build_context：产品档案 + 评分/门槛/维度 + 利润 + 规则摘要 + derive_missing_data
  → provider.analyze_product(context)
        ├─ MockProvider：按上下文确定性拼装解释文本
        ├─ OpenAICompatibleProvider：system + user prompt → /chat/completions（OpenRouter 自动带 Referer/X-Title）→ extract_json_object；401/402/403/404/429/5xx、超时与网络错误均转为中文原因
        └─ OpenCodeProvider：opencode run → 从 stdout 提取 JSON
  → compose_structured(ai_fields, context)：校验 AI 文本字段，并以 deterministic_fields 覆盖结论/门槛/评分/利润
  → render_markdown(structured, context, meta)：固定 9 章节
  → 成功：INSERT ai_reports(status=success) → 返回报告
  → 失败：INSERT ai_reports(status=failed, error_message, raw_response 片段) → 抛 502（details 含 report_id 与 provider）
```

`derive_missing_data` 的规则（结果必进第 9 章且进入 AI 上下文）：需求证据、供应链（评分 ≤ 3 时）、合规与知识产权（汽配类目始终提示）、平台匹配（未确认时）、重量/包装尺寸不完整、利润假设复核。

### 4.4 AI 引擎配置（页面「AI 设置」）

```text
GET    /api/ai/settings  → AISettingsService.public_view()（只含掩码）+ 当前三引擎健康状态
PUT    /api/ai/settings  → 校验（Pydantic + 语义）→ 合并写 data/ai_settings.json（0600、原子替换）
                         → AIReportService.reload_providers()：self.settings = effective()，重建三个标准 Provider
DELETE /api/ai/settings  → 删除本机配置文件 → reload_providers() → 回到环境变量/默认
POST   /api/ai/models    → fetch_remote_models(base_url, api_key)：GET {base}/models（Key 仅用于本次请求）
                           → 归一化 id / name / context_length / prompt_usd_per_m / completion_usd_per_m → 按 id 排序去重（≤800）
POST   /api/ai/test      → mock：直接可用
                           openai_compatible：/models 校验地址与 Key → 若指定模型再发一次 max_tokens=16 的极小对话
                                               （可发现地区限制 403、无权限、模型下线、余额不足 402 等）
                           opencode：解析可执行文件并执行 --version
```

- **优先级**：`effective()` = 页面保存的非空值 > 环境变量 > 内置默认（`mock`）。配置文件损坏或取值非法时按未设置处理，不影响启动。
- **密钥处理**：`ai_api_key` 可省略/留空（保持原值）、`clear_api_key=true`（删除）；`public_view()` 只返回 `api_key_masked`（如 `sk-…7890`）与来源（`settings` / `env`）；Provider 健康文案、接口响应、日志均不含完整密钥。文件以 0600 权限原子写入，已加入 `.gitignore`。
- **生效方式**：保存即重建 `MockProvider` / `OpenAICompatibleProvider` / `OpenCodeProvider`（外部注入的自定义 Provider 保留），默认引擎标记、`/api/health` 的 `default_provider`、详情页默认选项立即跟随，无需重启。
- **OpenCode 路径自动探测**：`shutil.which("opencode"/"opencode-cli")` → `%LOCALAPPDATA%\Programs\ai.opencode.desktop\opencode-cli.exe` 等常见安装位置（只检查文件存在，不执行）；页面可一键填入。
- **模型列表与连接测试**：页面「获取模型列表」调用 `POST /api/ai/models`，支持关键词筛选与价格展示；「测试连接」调用 `POST /api/ai/test`，不保存配置、不回显密钥，用最小对话提前发现模型级问题（1.0.1 起）。
- **失效工作目录回落**：`effective()` 读取已保存的 `opencode_workdir` 时若目录已不存在（例如旧版打包版写入的 `_MEIxxxx` 临时解包目录），回落到 `base.opencode_workdir`（打包版为数据目录），`public_view()` 也返回回落后的值，因此后续保存不会再被 422 拦住。

### 4.5 应用内更新（GitHub Release → 下载 → 覆盖安装重启）

```text
GET  /api/update/info    → UpdateService.info()：当前版本、mode（windows-exe / source）、最近检查结果、下载状态
POST /api/update/check   → 读取 check_url（默认 GitHub releases/latest；10 分钟缓存，force 强制）
                           → parse_version / is_newer 比较 → 解析 tag/name/body(notes)/html_url/published_at/prerelease
                           → 资产挑选：.exe 且优先含 win-x64/windows/setup → 返回 update_available / up_to_date / disabled / error
POST /api/update/download→ 仅用「最近一次检查结果」里的 asset URL（https 或本机回环 http）
                           → 后台线程分块写入 updates/<name>.part，记录 downloaded/total/percent → 完整性校验 → 原子替换为 <name>
GET  /api/update/download→ 轮询进度（idle / downloading / ready / error / installing）
POST /api/update/apply   → 仅 frozen 且 Windows：MZ 校验 → 写 apply_update.ps1（等待旧进程释放 → Move-Item 覆盖 exe →
                           清除继承的 _PYI_* 解包变量 → 以原参数/数据目录重启新 exe）→ CREATE_NO_WINDOW|CREATE_NEW_PROCESS_GROUP 启动脚本
                           → 通过 app.state.shutdown_callback 让 uvicorn 退出；前端轮询 /api/health 等 version 变为新版本后刷新
```

- **数据目录与冻结环境**：`Settings.from_env()` 在 `sys.frozen` 时把资源根设为 `_MEIPASS`、数据根设为 `%LOCALAPPDATA%\Vellora`（`VELLORA_DATA_DIR` 可覆盖）；基准目录与 OpenCode 默认工作目录取 exe 目录 / 数据目录（不能指向 `_MEIPASS`，否则 exe 退出后路径失效）；`run.py` 作为 PyInstaller 入口，挂载 `app.state.shutdown_callback`，并用 `--port/--lan/--no-browser` 与单实例探测控制启动行为。
- **实现教训（踩过的坑）**：启动更新脚本不能带 `DETACHED_PROCESS`（本机会令系统脚本引擎静默退出、脚本不执行），用 `CREATE_NO_WINDOW|CREATE_NEW_PROCESS_GROUP`；旧进程退出后新版本继承的 PyInstaller 环境变量（`_PYI_ARCHIVE_FILE`、`_PYI_APPLICATION_HOME_DIR` 等）必须先清除，否则新 exe 会尝试复用已删除的旧解包目录而启动失败。
- **诊断**：`updates/apply_update.log` 记录移动与启动结果；下载失败/不完整会清理 `.part`。源码运行 `apply` 返回 422 与手动下载地址；前端据此展示「下载新版本」。
- **网络访问**：`_fetch_release` 使用 `settings.update_proxy`（`VELLORA_UPDATE_PROXY`）构建 opener，可附带 `VELLORA_GITHUB_TOKEN` / `GITHUB_TOKEN` 的 Bearer 头；网络错误或 5xx 自动重试一次；错误按 404（仓库/私有/未发布 Release）、403/429（限流或私有）、URLError（附原因）、超时分别给出中文提示，`/api/update/info` 只暴露 `proxy_configured` / `token_configured` 布尔值。
- **发布链路**：`version.py`（版本号）+ `CHANGELOG.md`（更新说明）→ tag `vX.Y.Z` → `.github/workflows/release.yml` 校验 tag 与版本一致、运行测试、构建 exe、生成 `SHA256SUMS.txt`、把 CHANGELOG 段落作为 Release 正文发布；`scripts/release_notes.py` 可在本地复现同样的说明提取。

## 5. 前端

单页应用，`index.html` 只有侧边栏与 `#view` 容器，`app.js` 用 hash 路由（`#/dashboard`、`#/products`、`#/products/{id}`、`#/import`、`#/rules`、`#/ai-settings`）渲染。要点：

- `api()` 统一处理 `{detail, code, errors}` 错误格式，表单内联展示字段错误；
- 所有拼进 HTML 的文本经 `esc()` 转义；Markdown 渲染器为自行实现的转义安全版本（先转义再应用有限的块级/行内规则）；
- 状态集中在 `state` 对象（meta / rules / providers / filters / detail / importState），刷新页面即可恢复；
- 弹窗支持 Esc 关闭、遮罩点击关闭、焦点管理；`data-action` 驱动交互；
- 视觉：暖纸色背景 + 深墨侧边栏 + 等宽数字，决策四色（重点开发绿 / 小批量蓝 / 观察琥珀 / 淘汰红），1180 / 1020 / 780 / 520 四个响应式断点。
- 品牌：软件名 **Vellora**。侧边栏使用 `/static/brand/vellora-logo-light.png`（深色底专用：由 `scripts/build_brand_assets.py` 从 `brand/vellora-logo-source.jpg` 还原透明通道并把藏蓝替换为暖白、保留亮绿箭头），页签图标 `/static/favicon.png`（奶油底圆角方块 + 原始图标）；浅色背景素材在 `brand/vellora-logo-dark.png`，文档用 `docs/assets/vellora-logo.png`。
- 更新入口：侧边栏底部 `#shell-update-btn`（显示当前版本；有新版本时带绿点与 `新版本 vX`）；`#modal-root` 内的更新弹窗由 `renderUpdateModal()` 渲染；`localStorage.vellora_skip_version` 记录「跳过此版本」；下载时按 350ms 轮询进度，安装后轮询 `/api/health` 直至 `version` 等于目标版本再刷新页面。
- 移动端 / PWA：`manifest.webmanifest`（standalone、主题色、192/512/maskable 图标）、`sw.js`（网络优先，只缓存外壳，`/api/*` 不缓存；仅在 https/localhost 注册）、`index.html` 的 apple-touch-icon / apple-mobile-web-app-* / `viewport-fit=cover`，以及 ≤1020px 时顶栏与视图的 `env(safe-area-inset-*)` 安全区内边距。`mobile/` 是 Capacitor 壳（`server.url` 来自 `VELLORA_MOBILE_SERVER_URL`），由 `.github/workflows/mobile.yml` 在 CI 构建 Android 调试 APK 与 iOS 模拟器包（本机未验证原生构建）。

## 6. 错误处理与响应格式

统一由 `main.py` 的两个异常处理器输出：

```json
{ "detail": "输入校验失败", "code": "validation_error", "errors": [{ "field": "marketplace", "message": "平台必须是以下编码之一：…" }] }
```

| HTTP | code | 触发 |
| --- | --- | --- |
| 404 | `not_found` | 产品 / 报告 / 评分不存在 |
| 409 | `conflict` | SKU 已存在（`errors.field = "sku"`） |
| 422 | `validation_error` | 请求体/查询参数校验失败、导入文件校验失败、未知决策筛选值、不支持的 Provider、AI 设置校验失败（`errors` 为字段列表）、模型列表请求的接口地址非法 |
| 502 | `ai_provider_error` | AI 上游失败或输出不可解析（`errors` 含 `report_id`、`provider`）；`/api/ai/models` 上游错误（`errors` 含 `status`） |

Pydantic 常用错误类型（missing / greater_than_equal / less_than_equal / string_too_short / decimal_parsing / literal_error / value_error 等）被翻译为中文提示，字段名保留英文字段名便于定位。

## 7. 扩展点

- **新增 AI Provider**：实现 `AIProvider`（`name`、`label`、`model_name`、`analyze_product`、`health`），在 `AIReportService._register_default_providers` 注册，并在 `ai_settings_service.PROVIDERS`、前端 `AI_PROVIDER_OPTIONS` 与 `schemas.ai.AISettingsUpdate` 的枚举中补上；不要绕过 `compose_structured`。配置项可复用「AI 设置」的写法（在 `AISettingsService` 增加字段并合并进 `effective()`）。
- **调整规则**：改 `rules/selection_rules.json`（建议同步升 `version`），重启后对产品点“重新计算”。`RulesService` 会拒绝不合法配置。
- **平台数据适配器（下一阶段）**：在 `services/` 增加只读适配器，将搜索量/销量/竞品价写入产品证据字段，并让 `derive_missing_data` 按证据完整度收敛提示；不要在接口层直接发外部请求。
- **MCP Server（下一阶段）**：把 `ProductService`、`ScoringService`、`ExportService` 封装成 stdio MCP 工具（查询产品库、算利润、评分、保存报告、导出 Excel），并在 `opencode.jsonc` 的 `mcp` 中登记；工具只访问本项目数据库，不执行任意 shell。
- **桌面打包**：`uvicorn` 可用 PyInstaller 打包，前端静态文件已随包分发；或保留 `start.bat` 作为最轻方案。

## 8. 已知边界

- 无用户体系与操作日志（单机单用户），默认仅监听 `127.0.0.1`；
- 产品 `archived` 状态仅存储，列表默认不区分展示，未做归档视图；
- 导入不支持 `.xls`（提示另存为 `.xlsx`），单文件上限 8MB；
- 规则更新后不会自动重算全部产品，需要逐个“重新计算”或调用接口（保留历史快照是有意为之）；
- 汇总评分表最多导出前 10000 个产品，单产品评分卡要求已有评分；
- AI 引擎页配置存于本机明文文件 `data/ai_settings.json`（靠 `.gitignore` 与 0600 权限保护，非加密存储）；多人共用或暴露到公网的场景请只用环境变量并限制文件访问；
- 应用内更新：自动覆盖安装只支持 Windows 单文件 exe；macOS / Linux 打包与签名分发未实现（界面会提示手动下载）；下载未做独立签名校验（依赖 GitHub Release 的 HTTPS 来源，可在发布页自行比对 `SHA256SUMS.txt`）；
- 手机端：PWA / 响应式已实现并可本机验证（局域网 http 下 Service Worker 不注册，属于浏览器安全上下文限制，https 部署后自动启用）；原生 APK / IPA 由 `mobile/` + `.github/workflows/mobile.yml` 构建，属脚手架，未在本机验证，上架需自备签名证书。

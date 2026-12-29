# Vellora 跨境选品工作台 · 项目说明（AGENTS.md）

本文件是给 AI 编程助手（OpenCode 等）与后续维护者的项目级指令。开始改动前请先读完本文件、`rules/selection_rules.json` 与 `docs/architecture.md`。

## 项目目标

**Vellora** 是一个本地优先的跨境电商选品工作台（软件名固定为 Vellora，界面/导出/文档中的产品名统一使用 Vellora，不再使用旧名“选品台”），支持：产品录入、Excel/CSV 批量导入、硬性门槛检查、八维加权评分、Decimal 利润测算、AI 选品报告（结构化 JSON + 9 章节 Markdown）、评分与报告历史、Excel 评分表导出、页面「AI 设置」接入真实模型。

## 业务背景

用户从事皮卡及北美重卡外部改装件跨境电商，目标市场以美国为主，后续可能扩展 Amazon、TikTok Shop、eBay、独立站。软件服务于小批量测款、海外仓备货、供应商评估与售后风险控制，**不是**自动爬虫，也不替用户做最终投资决策。

## 技术栈与运行方式

- Python 3.11+（已在 3.13 验证）、FastAPI、SQLite（标准库 `sqlite3`）、openpyxl、Pydantic v2
- 前端：`backend/app/static/` 下原生 HTML/CSS/JS 单页应用（hash 路由），**不引入任何前端构建工具与外部 CDN**；含 PWA（manifest / sw.js）与手机自适应
- 启动：`.venv\Scripts\python.exe run.py`（自动开浏览器；`--lan` 局域网、`--port N`、`--no-browser`；Windows 可双击 `start.bat`）；也能 `python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`
- 打包：`.venv\Scripts\python.exe scripts\build_exe.py` → `dist/Vellora.exe`（PyInstaller 单文件；需 `requirements-build.txt`）
- 测试：`.venv\Scripts\python.exe -m pytest`（配置见 `pyproject.toml`，测试位于 `backend/tests/`）
- 发版：改 `backend/app/version.py` 的 `VERSION` + `CHANGELOG.md` 新增 `## [版本号] - 日期` 段落 → 提交并推 `vX.Y.Z` 标签 → `.github/workflows/release.yml` 自动构建 exe、创建 Release（正文=CHANGELOG 段落）。详见 `docs/release.md`

## 硬性约束（不得违反）

1. **所有金额计算使用 `Decimal`**：金额 `ROUND_HALF_UP` 保留到分（0.01），比率保留 4 位小数（入库 6 位）。禁止用 float 参与计算或比较。
2. **先确定性计算，后 AI 解释**：结论、硬性门槛、八维评分、利润数字只来自 `ScoringService` / `ProfitService`。AI 输出中的同名字段必须在 `backend/app/ai/prompting.py::compose_structured` 被系统字段覆盖。
3. **硬性门槛一票否决**：8 项门槛任一未通过 → `decision = reject`，总分不参与最终决策。
4. **AI 不得编造市场数据**：搜索量、销量、认证、专利、真实退货率等未接入数据必须出现在「缺失数据和待验证项」；系统派生项（`derive_missing_data`）必须保留。
5. **规则配置化**：权重、决策阈值、8 项门槛、最低/目标净利率放在 `rules/selection_rules.json`，通过 `RulesService` 读取（带 mtime 缓存与严格校验，坏配置启动即失败）。禁止在代码里硬编码这些数值。
6. **密钥只允许两种来源**：环境变量，或页面「AI 设置」保存到本机 `data/ai_settings.json`（`backend/app/services/ai_settings_service.py`；已加入 `.gitignore`，写入权限 0600，接口与页面只返回掩码如 `sk-…7890`）。禁止把 API Key 写入代码、迁移、文档、数据库、日志或仓库；健康检查与接口响应只能提示缺少的变量名，绝不回显完整密钥（`GET /api/ai/settings` 不得出现明文）。保存设置后必须调用 `AIReportService.reload_providers()` 让新配置立即生效。页面保存的值优先于环境变量，留空项回落到环境变量。`POST /api/ai/models` 与 `POST /api/ai/test` 只能把 Key 放在请求头（`Authorization: Bearer`），密钥仅用于本次请求，不得写入文件、日志、数据库或任何响应/错误文案；错误提示中只允许出现变量名或字段名。
7. **数据不可丢**：数据库变更只能以新增迁移脚本的方式进行（`backend/migrations/00N_*.sql`，由 `schema_migrations` 表跟踪），禁止删除或覆盖旧表；评分与 AI 报告只追加不覆盖。
8. **分层**：`api`（路由/参数/响应）→ `services`（业务编排，利润与评分独立成服务）→ `repositories`（SQL）→ `models/schemas`。路由函数里不写业务规则与 SQL。
8.1 **打包版路径安全**：`sys.frozen` 下默认工作目录 / 基准目录不得指向 `_MEIPASS` 临时解包目录（exe 退出即失效）；读取已保存的 `opencode_workdir` 若不存在必须回落到有效默认目录，避免表单保存被永久性 422 拦截。
9. **导入导出兼容 WPS / Microsoft Excel**：保持 `.xlsx`、中文表头与数据验证可用。
10. **版本与更新纪律**：
    - 发版必须同时改 `backend/app/version.py` 的 `VERSION` 与 `CHANGELOG.md` 对应段落（用户会在软件内更新弹窗看到这段「更新了啥」），tag 必须为 `vX.Y.Z` 且与 `VERSION` 一致；禁止只打 tag 不改版本或不写更新说明。
    - 更新下载只能使用「最近一次检查结果」里的资产链接，且只允许 https 或本机回环 http（`update_service._download_url_allowed`）；`apply` 前必须校验文件 `MZ` 头；源码/非 Windows 模式不得尝试替换文件（返回 422 与手动下载地址）。
    - 更新安装脚本必须保留执行后的诊断日志（`updates/apply_update.log`）；不要加 `DETACHED_PROCESS`，启动新 exe 前必须清理 `_PYI_*` 环境变量（详见 `docs/architecture.md` 4.5 的踩坑说明）。
    - 更新检查失败要区分并说明原因（404 仓库/私有/未发布 Release、403/429 限流或私有、网络不可达附原因、超时）；`VELLORA_UPDATE_PROXY` 与 `VELLORA_GITHUB_TOKEN`/`GITHUB_TOKEN` 属于敏感配置，只允许用于请求，`/api/update/info` 只能返回 `proxy_configured`/`token_configured` 布尔值，禁止回显 Token 值。
    - 压缩包/安装包、AI Key、`data/` 运行期数据一律不能提交进仓库。

## 关键口径速查

- 决策阈值：`key_development ≥ 80`、`small_batch_test ≥ 65`、`watch ≥ 50`、其余或门槛失败 `reject`
- 维度权重：需求 20% / 竞争 18% / 利润 18% / 供应链 12% / 物流 10% / 合规 10% / 售后 8% / 增长 4%
- 维度得分：评分(1–5) × 20；利润维度 = min(100, 净利率 ÷ 目标净利率 × 100)（目标 25%）
- 总分：逐维 `round(维度得分 × 权重, 2)` 后求和
- 退货摊销 = 退货率 ×（采购 + 头程 + 尾程 + 退货处理费）
- 保本 ACOS =（预计售价 − 非广告成本 − 目标利润）÷ 预计售价，目标利润 = 预计售价 × 目标净利率
- 8 项门槛：`stable_demand`（需求已验证且需求评分 ≥ 3）、`competition_enterable`、`profit_meets_minimum`（净利率 ≥ 15%）、`supply_chain_stable`、`logistics_suitable`、`compliance_low_risk`、`after_sales_manageable`（均要求评分 ≥ 3）、`platform_matched`

## 目录与职责

```text
run.py                      启动器（源码与打包共用）：自动开浏览器、单实例、--lan/--port/--no-browser，挂接更新重启回调
backend/app/api/            路由（meta / products / reports / import_export / update）与统一异常响应
backend/app/services/       rules / profit / scoring / product / ai_report / ai_settings / update / import / export
backend/app/repositories/   products / scores / reports / import_batches 的 SQLite 读写
backend/app/ai/             base(接口) / prompting(上下文与覆盖) / parsing / renderer / probe(模型列表·连通性探测) / mock / openai / opencode
backend/app/schemas/        Pydantic 校验（product / ai / update；中文错误翻译入口在 main.py）
backend/app/version.py      应用名、版本号、GitHub 仓库与默认更新源
backend/app/static/         index.html / styles.css / app.js（无构建）/ favicon.png / brand/ / icons/ / manifest.webmanifest / sw.js
backend/migrations/         SQL 迁移脚本
backend/tests/              pytest（利润、评分、导入导出、AI、AI 设置、更新、API）
rules/                      规则与利润口径 JSON
brand/                      品牌 Logo 源图 vellora-logo-source.jpg（生成物：static/brand、static/icons、static/favicon.png、docs/assets）
scripts/                    build_assets.py / build_brand_assets.py（品牌素材，需 Pillow）/ build_exe.py（打包 exe）/ release_notes.py / seed_demo.py
mobile/                     Capacitor 壳工程（Android / iOS，加载 VELLORA_MOBILE_SERVER_URL；见 mobile/README.md）
.github/workflows/          ci.yml / release.yml（tag → exe + Release）/ mobile.yml（Android APK、iOS 模拟器包）
docs/                       architecture.md / api.md / usage.md / release.md / assets / screenshots
CHANGELOG.md                每个版本的更新说明（Release 正文 / 软件内更新弹窗内容）
data/                       products.db、ai_settings.json（本机 AI 配置，已 gitignore）、templates、exports（运行期数据，不提交）
```

## 常见任务落点

| 任务 | 主要改动位置 |
| --- | --- |
| 调整权重/阈值/门槛/最低净利率 | `rules/selection_rules.json` + 对应测试期望值 |
| 修改利润公式 | `services/profit_service.py` + `rules/profit_formulas.json` + `tests/test_profit.py` |
| 修改评分或决策 | `services/scoring_service.py` + `tests/test_scoring.py` |
| 新增/调整导入列 | `services/import_service.py`（`IMPORT_FIELDS`）→ `services/export_service.py`（模板/汇总/评分卡）→ `tests/test_import_export.py` |
| 新增 AI Provider | 在 `backend/app/ai/` 实现 `AIProvider` 并在 `AIReportService._register_default_providers` 注册；不得绕过 `compose_structured` |
| 调整 AI 接入 / 设置页 | `services/ai_settings_service.py`、`ai/probe.py`（模型列表 / 对话探测 / OpenCode 探测）、`ai/openai_provider.py`、`api/routes_reports.py`（`/api/ai/settings`、`/api/ai/models`、`/api/ai/test`）、`schemas/ai.py`、`static/app.js::renderAISettings`、`tests/test_ai_settings.py`、`tests/test_ai_probe.py` |
| 调整提示词或报告章节 | `backend/app/ai/prompting.py` / `renderer.py`，同步更新 `PROMPT_VERSION` 与测试 |
| 页面交互 | `backend/app/static/app.js`（对应 `render*` 函数）与 `styles.css` |
| 应用内更新 | `services/update_service.py`（含代理 / Token / 错误诊断）、`api/routes_update.py`、`schemas/update.py`、`static/app.js` 的「软件更新」区块、`tests/test_update.py` |
| 发版 / 打包 | `backend/app/version.py`、`CHANGELOG.md`、`scripts/release_notes.py`、`scripts/build_exe.py`、`.github/workflows/release.yml`、`docs/release.md` |
| 移动端 / PWA | `static/manifest.webmanifest`、`static/sw.js`、`static/icons/`、`index.html` 的 PWA 元数据、`mobile/`、`.github/workflows/mobile.yml` |
| 品牌素材 | `brand/vellora-logo-source.jpg` → `scripts/build_brand_assets.py`（生成 `static/brand`、`favicon.png`、`static/icons/*`、`docs/assets`），不要手改生成物 |
| 数据库结构变化 | 新增 `backend/migrations/00N_xxx.sql`，不要改旧迁移 |

## 改动流程（给 AI 助手）

1. 读 `AGENTS.md`、相关服务代码、规则 JSON 与已有测试，确认改动范围属于：导入、评分、利润、API、前端、AI、导出、测试。
2. 先用几句话说明影响范围与计划，再动手改。
3. 保持分层与既有命名风格；新增业务规则必须能追溯到规则文件或测试。
4. 改完运行：
   - `python -m pytest`（必须全绿）
   - `node --check backend/app/static/app.js`（若改了前端 JS）
   - `python -m compileall backend/app scripts`（可选，快速语法检查）
5. 汇报：新增/修改的文件、口径是否变化、测试结果、用户在页面上如何验证。

## 验收清单

- [ ] 示例 Excel 可预览、可导入，错误行有行号/字段/原因
- [ ] 利润、净利率、保本 ACOS、加权总分与手算一致（Decimal 到分）
- [ ] 硬性门槛不通过时结论一定是淘汰（即使总分 ≥ 80）
- [ ] AI 报告包含 9 个章节，结论/门槛/评分/利润与系统计算一致，缺失项标为待验证
- [ ] AI 调用失败时写入 failed 报告，产品与评分不受影响，可重试
- [ ] 「AI 设置」保存后引擎立即生效；密钥只显示掩码、不进页面源码/日志；清除密钥与删除本机设置行为正确
- [ ] 模型列表 / 测试连接：401、404、403 地区限制、429、超时均返回中文原因且不回显 Key；`/api/ai/test` 用极小对话验证模型可调用
- [ ] 打包版路径：默认工作目录不在 `_MEIxxxx` 临时目录；失效的已保存工作目录自动回落且可再次保存
- [ ] 应用内更新：检查/缓存/错误提示（404 / 限流 / 网络原因分开）、更新说明与资产展示、跳过版本、下载进度与完整性、源码模式拒绝一键安装、打包版覆盖重启后数据保留；`VELLORA_UPDATE_PROXY` / `VELLORA_GITHUB_TOKEN` 生效且不泄漏 Token
- [ ] 发版：`version.py`、`CHANGELOG.md`、tag、`scripts/release_notes.py` 输出与 Release 正文一致；`.github/workflows` YAML 合法
- [ ] 手机端：`/manifest.webmanifest`、`/sw.js`、`/static/icons/*` 可访问；`--lan` 启动后 `/api/system/info` 返回局域网地址
- [ ] 导出的 Excel 可被 openpyxl / WPS / Excel 打开
- [ ] `pytest` 全部通过，`start.bat` 可复现启动

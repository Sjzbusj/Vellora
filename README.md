<p align="center"><img src="docs/assets/vellora-logo.png" alt="Vellora" width="440"></p>

# Vellora · 跨境电商选品工作台（本地 MVP）

Vellora 是面向**皮卡及北美重卡外部改装件**跨境电商的本地优先选品工作台：把“选品判断”变成可复算、可审计、可导出的流程——**先确定性计算（利润、硬性门槛、八维加权），后 AI 解释**。

- 技术栈：Python 3.11+ · FastAPI · SQLite · 原生 JS 单页前端（零前端构建、零外部 CDN）
- 数据全部保存在本机 `data/products.db`，金额一律使用 `Decimal` 计算
- 默认使用离线 **Mock 报告引擎**，不联网即可完整体验；在页面左侧 **「AI 设置」** 可直接填入 **OpenAI 兼容接口**（DeepSeek / Kimi / 通义 / OpenAI 等）或使用本机 **OpenCode CLI**，保存即生效，也支持环境变量
- **Windows 单文件 exe** + **应用内检查更新**（展示每个版本的更新说明，由你选择更新）；**手机端自适应 / PWA**，同一 Wi-Fi 下手机浏览器即可使用
- 112 个自动化测试（利润精度、加权评分、一票否决、导入校验、AI 报告、AI 本机设置、AI 模型列表与连通性探测、网络代理与失败回退、应用内更新、REST API）+ 浏览器端到端验证 + 打包 exe 自更新实测
- 仓库：<https://github.com/Sjzbusj/Vellora>

![总览](docs/screenshots/dashboard.png)

## 目录

- [功能清单](#功能清单)
- [快速开始](#快速开始)
- [界面预览](#界面预览)
- [核心业务规则](#核心业务规则)
- [示例数据](#示例数据)
- [使用流程](#使用流程)
- [接入真实 AI 模型](#接入真实-ai-模型)
- [软件更新、Windows 打包与手机访问](#软件更新windows-打包与手机访问)
- [环境变量](#环境变量)
- [Excel / CSV 导入导出](#excel--csv-导入导出)
- [测试](#测试)
- [项目结构](#项目结构)
- [设计边界与取舍](#设计边界与取舍)
- [文档索引](#文档索引)

## 功能清单

| 模块 | 能力 |
| --- | --- |
| 产品管理 | 新增、编辑、删除、列表、详情；SKU 唯一且自动转大写；保存即自动测算并生成评分快照 |
| 硬性门槛 | 8 项门槛逐项判定（需求、竞争、利润、供应链、物流、合规、售后、平台匹配），任一未通过即**一票否决**为淘汰，总分不参与最终决策 |
| 八维加权评分 | 需求 20% / 竞争 18% / 利润 18% / 供应链 12% / 物流 10% / 合规 10% / 售后 8% / 增长 4%；逐维加权保留 2 位小数后求和 |
| 利润测算 | 采购、头程、尾程、平台佣金、广告、仓储、退货摊销、质保售后、税费、汇损；输出单件毛利、净利率、保本 ACOS、可承受广告成本（全部 Decimal，金额到分） |
| 决策分级 | ≥80 重点开发 · 65–79 小批量测试 · 50–64 观察 · <50 淘汰；门槛不通过直接淘汰 |
| 评分历史 | 每次保存或“重新计算”追加一条快照，历史结果与当时规则版本不会被覆盖 |
| AI 选品报告 | Provider 抽象（Mock / OpenAI 兼容 / OpenCode CLI）；输出结构化 JSON + 9 章节 Markdown；AI 字段无法覆盖系统计算的结论、门槛、评分与利润；失败也留痕并可重试 |
| Excel / CSV 导入 | 中文表头 34 列模板（含下拉校验与“填写说明”）；先预览校验再确认写入；错误精确到 Excel 行号、字段与原因；文件内/库内 SKU 重复校验；CSV 支持 UTF-8 / GBK |
| Excel 导出 | 导入模板、汇总评分表（26 列 + 规则说明页）、单产品评分卡（评分卡 + 利润测算两页）；Markdown 报告下载 |
| 规则中心 | 页面直接查看权重、决策阈值、8 项门槛、利润口径与 AI 引擎配置状态；规则来自 `rules/selection_rules.json`，重启生效 |
| AI 设置（本机） | 页面直接配置默认引擎、OpenAI 兼容接口（OpenRouter / DeepSeek / OpenAI / 通义预设，地址 / 模型 / API Key / 超时）与 OpenCode CLI（可自动检测本机路径）；**获取模型列表**（关键词筛选、显示每百万 tokens 价格、点选填入、自动预填推荐模型）与**测试连接**（校验 /models + 用当前模型做一次极小对话，提前发现 401/402/403 地区限制/404/429 等问题）；**网络代理**（可选，自动检测本机 Clash/v2ray 端口一键填入，代理不可达自动回退直连）与网络/TLS 失败自动重试；保存到本机 `ai_settings.json`（已 gitignore、0600），密钥只显示掩码、不回显不入日志；留空保留原密钥、可清除密钥或删除本机设置；保存即重建引擎、无需重启 |
| 应用内更新 | 启动自动检查 + 侧边栏「检查更新」；弹窗对比当前版本与新版本，展示该版本更新说明（GitHub Release 正文），由用户选择「立即更新」「稍后提醒」或「暂不更新（跳过此版本）」；Windows 打包版带下载进度、校验后覆盖安装并自动重启（保留数据），源码模式给出「下载新版本」链接；失败/离线不影响其他功能 |
| 打包与发布 | `scripts/build_exe.py` 一键构建单文件 `Vellora.exe`（PyInstaller；数据落用户目录，支持 `--lan` / `--port` / `--no-browser`）；GitHub Actions：`release.yml`（推送 `v*` 标签自动测试 + 构建 exe + SHA256SUMS + 以 CHANGELOG 段落为正文发布 Release）、`ci.yml`、`mobile.yml` |
| 手机端（iPhone / Android） | 全站响应式 + PWA（`manifest.webmanifest`、`sw.js`、主屏幕图标、iOS 安全区）；`--lan` 局域网模式让同一 Wi-Fi 的手机直接访问并「添加到主屏幕」；`mobile/` 提供 Capacitor 壳工程与 Android / iOS 构建工作流 |

## 快速开始

### 方式一：Windows 一键启动

双击项目根目录的 `start.bat`。脚本会自动：创建 `.venv`（如不存在）→ 安装依赖 → 生成导入模板 → 数据库为空时导入 6 条示例数据 → 启动服务并打开浏览器。

### 方式二：命令行

```bash
# 1) 创建虚拟环境并安装依赖（Python 3.11+，已在 3.13 上验证）
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) 生成导入模板（data/templates/product_import_template.xlsx）
.venv\Scripts\python.exe scripts/build_assets.py

# 3) 写入 6 条示例产品（数据库已有产品时会跳过，不会覆盖你的数据）
.venv\Scripts\python.exe scripts/seed_demo.py

# 4) 启动服务（自动打开浏览器；加 --lan 可让手机/局域网访问）
.venv\Scripts\python.exe run.py
```

打开 <http://127.0.0.1:8000> 即可使用；接口文档在 <http://127.0.0.1:8000/docs>。

### 方式三：Windows 打包版（exe）

- 从 [GitHub Releases](https://github.com/Sjzbusj/Vellora/releases) 下载 `Vellora-vX.Y.Z-win-x64.exe` 双击运行（自动建库、打开浏览器；数据保存在 `%LOCALAPPDATA%\Vellora`）；
- 或本地构建：`.venv\Scripts\python.exe -m pip install -r requirements-build.txt` 后执行 `.venv\Scripts\python.exe scripts\build_exe.py`，产物在 `dist/`。

> 想从空白开始：删除 `data/products.db` 后重启（会重新执行迁移）；不运行第 3 步即可得到空库，页面会显示新手引导。

## 界面预览

| 产品库（搜索 / 筛选 / 分页） | 产品详情（门槛 · 八维 · 利润 · 报告） |
| --- | --- |
| ![产品库](docs/screenshots/products.png) | ![详情](docs/screenshots/detail.png) |

| AI 选品报告（9 章节 Markdown） | Excel 导入校验预览 |
| --- | --- |
| ![报告](docs/screenshots/report.png) | ![导入](docs/screenshots/import-preview.png) |

| 规则中心 | 移动端（390px） |
| --- | --- |
| ![规则](docs/screenshots/rules.png) | ![移动端](docs/screenshots/mobile-dashboard.png) |

![AI 设置（页面接入真实模型，密钥只显示掩码）](docs/screenshots/ai-settings.png)

## 核心业务规则

规则全部来自配置文件，修改后重启服务生效；历史评分快照保留当时的规则版本与结果。

### 1. 硬性门槛（一票否决）

| 编码 | 名称 | 通过条件 |
| --- | --- | --- |
| `stable_demand` | 真实稳定需求 | 需求已验证 = 是，且需求评分 ≥ 3 |
| `competition_enterable` | 竞争可进入 | 竞争机会评分 ≥ 3 |
| `profit_meets_minimum` | 利润达到底线 | 净利率 ≥ 15.00% |
| `supply_chain_stable` | 供应链稳定 | 供应链评分 ≥ 3 |
| `logistics_suitable` | 物流仓储适配 | 物流评分 ≥ 3 |
| `compliance_low_risk` | 合规风险低 | 合规安全评分 ≥ 3 |
| `after_sales_manageable` | 售后风险可控 | 售后可控评分 ≥ 3 |
| `platform_matched` | 平台和模式匹配 | 平台与模式匹配 = 是 |

### 2. 八维加权评分

除利润维度外：`维度得分 = 评分(1–5) × 20`。
利润维度：`利润得分 = min(100, 净利率 ÷ 目标净利率 × 100)`（目标 25%）。
`加权得分 = round(维度得分 × 权重, 2)`，总分 = 8 项加权得分之和。

| 维度 | 权重 | 维度 | 权重 |
| --- | ---: | --- | ---: |
| 需求强度 | 20% | 物流仓储 | 10% |
| 竞争机会 | 18% | 合规安全 | 10% |
| 利润质量 | 18% | 售后风险 | 8% |
| 供应链 | 12% | 增长潜力 | 4% |

### 3. 利润口径（`rules/profit_formulas.json`）

```text
单件毛利 = 预计售价 − 采购 − 头程 − 尾程 − 平台佣金 − 广告 − 仓储 − 退货摊销 − 质保售后 − 税费 − 汇损
退货摊销 = 退货率 ×（采购 + 头程 + 尾程 + 退货处理费）
净利率   = 单件毛利 ÷ 预计售价
保本 ACOS =（预计售价 − 非广告成本 − 目标利润）÷ 预计售价，目标利润 = 预计售价 × 目标净利率
```

金额 `ROUND_HALF_UP` 保留到分，比率保留 4 位小数（权重/百分比展示为 2 位）。示例：售价 100.00、非广告成本 71.70、目标净利率 25% → 目标利润 25.00、可承受广告 3.30、保本 ACOS 3.30%。

### 4. 决策阈值

| 综合得分 / 门槛 | 结论 | 编码 |
| --- | --- | --- |
| 任一硬性门槛未通过 | 淘汰（一票否决） | `reject` |
| ≥ 80 | 重点开发 | `key_development` |
| 65 – 79.99 | 小批量测试 | `small_batch_test` |
| 50 – 64.99 | 观察 | `watch` |
| < 50 | 淘汰 | `reject` |

## 示例数据

`scripts/seed_demo.py` 通过导入服务写入模板内置的 6 条示例（可重复验证“导入 → 校验 → 评分 → 决策”整条链路）：

| SKU | 产品 | 综合得分 | 结论 | 关键原因 |
| --- | --- | ---: | --- | --- |
| PT-FENDER-001 | Ram 1500 货箱侧踏板 | 82.32 | 重点开发 | 门槛全部通过，总分 ≥ 80 |
| PT-RACK-004 | Tacoma 货箱龙门架 | 75.79 | 小批量测试 | 门槛全部通过，65 ≤ 总分 < 80 |
| PT-MUD-006 | 通用皮卡挡泥板 4 件套 | 64.36 | 观察 | 门槛全部通过，50 ≤ 总分 < 65 |
| PT-BUMPER-002 | F-150 前保险杠护杠 | 60.70 | 淘汰 | 利润门槛、物流门槛未通过 |
| PT-MIRROR-003 | RAM 2500 拖车后视镜 | 68.14 | 淘汰 | 合规安全评分低于 3，一票否决 |
| PT-LIGHT-005 | Silverado 1500 LED 尾灯总成 | 83.48 | 淘汰 | 需求未验证，总分虽高仍被一票否决 |

后两条专门用来演示：**总分再高，只要硬性门槛不过就是淘汰**。

## 使用流程

1. **导入或录入**：在「Excel 导入」下载模板并填写，上传后先看校验预览（绿色可导入行 / 红色错误行），确认后只写入有效行；或在「产品库」点「新增产品」逐条录入。
2. **看评分与利润**：任意产品行进入详情页，依次查看决策横幅与理由、硬性门槛逐项判定、八维评分明细、利润测算明细与产品档案。
3. **生成 AI 报告**：详情页「AI 选品报告」选择引擎 → 点击「生成选品报告」（默认是离线 Mock；想用真实模型先在侧边栏「AI 设置」里配置，见[接入真实 AI 模型](#接入真实-ai-模型)），得到 9 章节 Markdown（最终结论、硬性门槛、八维评分表、利润测算、最大风险、差异化方向、关键词与 Listing 方向、下一步行动、缺失数据和待验证项），可复制或下载 `.md`。
4. **导出**：产品库右上角「导出评分表」得到汇总 Excel；详情页「导出评分卡」得到单产品两页 Excel（可直接用 WPS / Microsoft Excel 打开）。
5. **改规则或复核**：在「规则中心」确认当前权重/阈值/门槛；修改 `rules/selection_rules.json` 并重启后，对任意产品点「重新计算」即可按新规则生成新快照，历史快照保留。
6. **删除**：详情页「删除」会同时移除该产品的评分历史与 AI 报告，二次确认后执行。

## 接入真实 AI 模型

默认 `AI_PROVIDER=mock`：离线、确定性、不需要密钥。想用真实模型有两条路：

- **页面「AI 设置」（推荐）**：左侧导航点「AI 设置」，填好接口地址、模型与 API Key（或直接使用检测到的本机 OpenCode），点「保存并生效」即可，**无需改环境变量、无需重启**。
- **环境变量**：适合脚本化 / 批量部署，设置后重启服务生效。

两者可同时存在，规则是：**页面保存的值优先于环境变量；页面留空的项回落到环境变量，再回落到内置默认值**。侧边栏「AI 分析引擎」、规则中心与「AI 设置」页会实时显示每个引擎是否可用（只提示缺少哪些变量名，绝不显示密钥值）。

### 方式零：页面「AI 设置」（本机配置文件）

![AI 设置](docs/screenshots/ai-settings.png)

| 项 | 说明 |
| --- | --- |
| 保存位置 | 本机 `data/ai_settings.json`（可用 `AI_SETTINGS_PATH` 改路径；已加入 `.gitignore`，不会进仓库） |
| 写入方式 | 临时文件 + 原子替换，权限尽量设为仅当前用户可读（0600） |
| 密钥安全 | API Key 保存后页面与接口只返回掩码（如 `sk-…7890`）；页面源码、接口响应、日志均不回显完整密钥；输入框留空表示不修改已保存的 Key；勾选「清除已保存的 API Key」或点「清除本机设置」可删除 |
| 立即生效 | 保存后服务端重建引擎实例：默认引擎、可选列表与可用状态马上更新，无需重启 |
| 默认引擎 | 「默认 AI 引擎」决定新报告默认用哪个；在单个产品的报告区仍可临时选择其他已配置的引擎 |
| OpenAI 兼容接口 | 填接口地址（支持 OpenRouter `https://openrouter.ai/api/v1`、DeepSeek、OpenAI、通义等，可用快捷预设一键填入）、模型名、API Key 与超时；实际请求 `{地址}/chat/completions` 与 `{地址}/models`。OpenRouter 的模型 ID 需带厂商前缀（如 `deepseek/deepseek-chat`、`openai/gpt-4o-mini`），部分模型有地区限制，点「测试连接」可提前发现 |
| 获取模型列表 | 点「获取模型列表」向接口拉取可用模型（OpenRouter 约 460 个），可按关键词筛选、显示价格、点选填入；模型为空时会预填一个推荐模型，也可直接手动填写任意模型 ID |
| 测试连接 | 不保存配置即可测试：先用 `/models` 验证地址与 Key，再用当前模型发送一次极小对话（最多 16 个输出 token）确认真能调用，返回耗时与上游提供方；错误给出中文原因（Key 无效、余额不足、地区受限、模型不存在、限流、超时等） |
| 网络代理与重试 | 可选填写 HTTP 代理（如 `http://127.0.0.1:7897`，也支持环境变量 `AI_PROXY` / `VELLORA_AI_PROXY`）；页面自动探测本机常见代理端口并给出「使用 …」按钮；网络 / TLS / 超时类错误自动重试；填写的代理连不上时自动回退直连。OpenRouter 免费模型（`:free`）经常 429 限流：列表标注「免费（易限流）」，报错时建议换 `deepseek/deepseek-chat` 等低价付费模型 |
| OpenCode CLI | 页面会自动探测本机已安装的 OpenCode 路径（如 `…\ai.opencode.desktop\opencode-cli.exe`），点「使用这个路径」再保存即可；不需要填 Key，使用本机 OpenCode 的登录状态 |
| 校验 | 地址须为 http(s) 且含主机名、工作目录必须存在、Key 不能含空白字符、超时 5–900 秒；校验失败在表单顶部逐字段列出，且不会改动已有文件。默认引擎选为「OpenAI 兼容接口」但缺少地址 / 模型 / Key 时，页面会在保存前明确拦截（可先切回 Mock 保存其余字段）。打包版之前错误写入的 `_MEIxxxx` 临时工作目录会被自动识别并回落到用户数据目录，不再阻塞保存 |

> 选模型前建议先点一次「测试连接」；生成报告若仍失败（例如模型被地区限制、免费模型被限流、输出无法解析为 JSON），会先写入一条 `status=failed` 报告再弹出错误原因；改配置（换模型 / 填代理 / 调大超时）后点失败报告上的「重试生成」即可，成功与失败记录都会保留。

### 方式一：OpenAI 兼容接口（环境变量）

```bat
set AI_PROVIDER=openai_compatible
set AI_BASE_URL=https://api.example.com/v1
set AI_MODEL=your-model-name
set AI_API_KEY=sk-xxxx
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

实现位置：`backend/app/ai/openai_provider.py`（仅用标准库 `urllib` 调用 `POST {AI_BASE_URL}/chat/completions`，超时 `AI_TIMEOUT_SECONDS`）。任何兼容 OpenAI Chat Completions 的服务均可。

### 方式二：OpenCode CLI（环境变量）

```bat
set AI_PROVIDER=opencode
set OPENCODE_COMMAND=opencode
set OPENCODE_MODEL=your-provider/your-model
set OPENCODE_AGENT=build
set OPENCODE_WORKDIR=D:\path\to\project
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

实现位置：`backend/app/ai/opencode_provider.py`。实际执行 `opencode run [--model M] [--agent A] <prompt>`，从输出中提取 JSON 对象；命令路径含空格或带参数时可用 `OPENCODE_COMMAND='"C:\Program Files\...\opencode.exe"'`。需先在本机完成 OpenCode 安装与模型登录。

### 失败处理

上游超时、返回非 JSON、字段缺失等情况：服务先写入一条 `status=failed` 的报告（保留错误信息与原始响应片段），再返回 502；产品、评分与历史报告不受影响。修复配置后在详情页再点「生成选品报告」即可重试，成功与失败记录都保留在报告历史中。

## 软件更新、Windows 打包与手机访问

### 应用内检查更新（v1.0.0 起）

- 侧边栏底部显示 `Vellora v1.0.0 · 检查更新`。启动时自动检查一次 GitHub 最新 Release；发现新版本时按钮变为 `新版本 vX.Y.Z`（带绿点）并弹出一次提示（每个浏览器会话一次）。
- 点击版本号打开「软件更新」弹窗：展示**当前版本 → 新版本**、发布时间、安装包名称与体积，以及该版本的**更新说明**（来自 GitHub Release 正文 = `CHANGELOG.md` 对应版本段落），由你选择：
  - **立即更新**（Windows 打包版）：显示下载进度 → 下载完成后「重启并安装更新」→ 软件自动退出、用新 exe 覆盖原位置并重启（数据保留）→ 原页面检测到新版本号后自动刷新；
  - **稍后提醒**：本次不更新；**暂不更新（跳过此版本）**：记住该版本，之后不再提示（仍可手动「检查更新」重新查看）；
  - **源码运行 / 非 Windows 打包**：显示「下载新版本」链接与说明（手动下载替换），同样可查看更新说明与选择跳过。
- 检查失败只在弹窗里给出具体原因与「重试」「发布页面」入口，不影响其他功能；失败信息区分：**404**（仓库不存在 / 私有 / 还没有发布 Release）、**限流 403/429**（未登录 GitHub API 每小时 60 次）、**网络不可达**（附原因：域名解析失败 / 连接被拒绝 / 超时 / TLS 失败）。
- 本机访问 GitHub 受限时，可设置 `VELLORA_UPDATE_PROXY`（如 `http://127.0.0.1:7890`）走代理，或 `VELLORA_UPDATE_URL` 指向内网镜像；仓库为私有或想提高限流额度时设置 `VELLORA_GITHUB_TOKEN`（只读权限即可）。请求失败会自动重试一次。
- 更新源默认 `https://api.github.com/repos/Sjzbusj/Vellora/releases/latest`，可用 `VELLORA_UPDATE_URL` 指向内网镜像（同结构 JSON）。

![软件更新弹窗：当前版本 → 新版本、更新说明、选择更新/跳过](docs/screenshots/update-modal.png)

检查失败时会给出具体原因与解决办法（下图：仓库尚未发布 Release 时的 404 诊断与代理 / Token 提示）：

![更新检查失败诊断](docs/screenshots/update-error.png)

### 发版步骤（每个版本都要写「更新了啥」）

1. 修改 `backend/app/version.py` 的 `VERSION`（例如 `1.0.1`）；
2. 在 `CHANGELOG.md` 顶部写 `## [1.0.1] - 日期` 段落，说明新增 / 优化 / 修复（**这段就是用户在更新弹窗里看到的更新说明**）；
3. 提交后打标签推送：`git tag v1.0.1 && git push origin main --tags`；
4. GitHub Actions `Release (Windows exe)` 自动跑测试、构建 `Vellora-v1.0.1-win-x64.exe`、生成 `SHA256SUMS.txt`、创建 Release（正文取 CHANGELOG）；
5. 老用户下次打开软件即可在应用内看到 v1.0.1 的更新说明并选择更新。

完整说明（含本地构建、更新安装日志位置、排障、签名注意）见 [docs/release.md](docs/release.md)。

### 手机访问（iPhone / Android）

- **推荐先这样用**：电脑端以局域网模式启动 `start.bat --lan`（或 `Vellora.exe --lan` / `python run.py --lan`），手机与电脑连同一 Wi-Fi，手机浏览器打开 `http://<电脑局域网IP>:8000`；局域网地址可在 `GET /api/system/info` 的 `lan_urls` 或 `ipconfig` 查看。
  - iPhone（Safari）：分享 →「添加到主屏幕」，之后以全屏 App 方式打开（已配置 apple-touch-icon、全屏元数据、刘海安全区）；
  - Android（Chrome / Edge）：菜单 →「添加到主屏幕 / 安装应用」。
- 全站已按 390px 宽度适配（导航改顶栏、表格横向滚动、表单单列、弹窗自适应、安全区内边距）。
- **原生安装包**：`mobile/` 是 Capacitor 壳工程（WebView 加载你指定的 Vellora 服务地址），GitHub Actions 的 **Mobile builds (Android / iOS)** 工作流（手动填写 `server_url`）会产出未签名的 APK 与 iOS 模拟器包；正式上架需自备签名证书。原生构建依赖 CI 的 macOS / Android 环境，本机仅验证了 Web / PWA 体验（详见 [docs/release.md](docs/release.md) 第 4 节）。
- 同一 Wi-Fi 直接访问是 `http://`（非安全上下文），此时是浏览器 / 主屏幕快捷方式 + 全屏 Web App；部署为 https 后即成可安装 PWA（Service Worker 离线外壳已就绪）。

## 环境变量

参考 `.env.example`（项目不依赖 `.env` 自动加载，请通过系统环境变量或启动脚本设置）。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATABASE_PATH` | `data/products.db` | SQLite 数据库文件 |
| `RULES_PATH` | `rules/selection_rules.json` | 规则配置 |
| `EXPORT_DIR` / `TEMPLATE_DIR` | `data/exports` / `data/templates` | 导出与模板目录 |
| `AI_SETTINGS_PATH` | `data/ai_settings.json` | 页面「AI 设置」的本机配置文件（已 gitignore，可能含 API Key） |
| `AI_PROVIDER` | `mock` | 默认引擎：`mock` / `openai_compatible` / `opencode`（页面设置优先于此值） |
| `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` | 空 | OpenAI 兼容接口配置（也可在「AI 设置」页填写并保存到本机） |
| `AI_TIMEOUT_SECONDS` | `90` | OpenAI 兼容接口超时 |
| `AI_PROXY` / `VELLORA_AI_PROXY` | 空（沿用系统代理） | AI 接口使用的 HTTP(S) 代理（页面「AI 设置 → 网络代理」保存的值优先），如 `http://127.0.0.1:7897` |
| `OPENCODE_COMMAND` | `opencode` | OpenCode 可执行文件或命令 |
| `OPENCODE_MODEL` / `OPENCODE_AGENT` | 空 | 传给 `opencode run` 的可选参数 |
| `OPENCODE_WORKDIR` | 项目根目录 | OpenCode 运行工作目录 |
| `OPENCODE_TIMEOUT_SECONDS` | `120` | OpenCode 调用超时 |
| `VELLORA_HOST` / `VELLORA_PORT` | `127.0.0.1` / `8000` | 启动器（`run.py` / exe）监听地址与端口；`--lan` 等价于 `VELLORA_HOST=0.0.0.0` |
| `VELLORA_NO_BROWSER` | 空 | 设为 `1` 启动时不自动打开浏览器 |
| `VELLORA_DATA_DIR` | 源码 `data/`；打包版 `%LOCALAPPDATA%\Vellora` | 数据根目录（数据库、导出、AI 设置、更新缓存） |
| `VELLORA_UPDATE_URL` | GitHub `releases/latest` API | 检查更新的 Release JSON 地址（内网镜像 / 测试用） |
| `VELLORA_UPDATE_CHECK` | `1` | 设为 `0` 关闭应用内检查更新 |
| `VELLORA_UPDATE_DIR` | `<数据目录>/updates` | 更新包下载与安装脚本目录 |
| `VELLORA_UPDATE_PROXY` | 空（沿用系统代理） | 检查更新与下载安装包时使用的 HTTP(S) 代理，如 `http://127.0.0.1:7890` |
| `VELLORA_GITHUB_TOKEN` / `GITHUB_TOKEN` | 空 | 访问 GitHub API 的只读 Token（私有仓库或提高 60 次/小时限流）；不会写入日志或返回给前端 |

打包版（exe）首次运行时数据目录为 `%LOCALAPPDATA%\Vellora`（`products.db`、`templates/`、`exports/`、`ai_settings.json`、`updates/`）；想做成便携版可设置 `VELLORA_DATA_DIR` 指向 exe 同目录下的 `data`。

## Excel / CSV 导入导出

- **模板**：34 列中文表头，必填列以 `*` 标注；「导入数据」工作表内置下拉数据验证与 6 条示例，另附「填写说明」页。通过 `GET /api/import/template` 或「Excel 导入」页下载。
- **校验规则**：必填列缺失则整份文件拒绝；数据逐行校验必填、金额（允许 `$` / 千分位，不允许负数）、百分比（填 `15` 表示 15%，范围 0–100）、评分（1–5 整数）、是/否（是/否/yes/no/true/false/1/0）、平台（支持 Amazon、TikTok Shop、eBay、独立站、其他及常见别名）、SKU 规范化（大写、去重：文件内重复与库内重复都会报错）。
- **预览与确认**：`POST /api/import/preview` 只校验不写库；`POST /api/import/commit` 在单个事务内重新检查 SKU 冲突、写入产品与首条评分快照，并记录导入批次（文件名、总量、有效、导入、错误数与错误明细），最近 20 个批次可在导入页查看。
- **CSV**：`.csv` 支持 `UTF-8`（带 BOM 或不带）与 `GBK/GB18030`；`.xls` 会提示另存为 `.xlsx`；单文件 ≤ 8MB。
- **导出**：汇总评分表包含 8 个维度原始分、总分、门槛、决策、毛利、净利率、保本 ACOS 等 26 列，并附「规则与说明」页；评分卡含「选品评分卡」「利润测算」两页。

## 测试

```bash
.venv\Scripts\python.exe -m pytest
```

| 文件 | 覆盖重点 |
| --- | --- |
| `backend/tests/test_profit.py` | 利润模型手工核算、Decimal 到分、ROUND_HALF_UP、零退货率、负毛利、门槛标记、保本 ACOS |
| `backend/tests/test_scoring.py` | 八维权重求和、逐维四舍五入、利润分 0/100 截断、8 项门槛逐一否决、需求未验证高分仍淘汰、阈值与最低净利率由规则驱动、快照可序列化 |
| `backend/tests/test_import_export.py` | 模板结构、预览不落库、错误行号/字段/原因、缺列拒绝、可选列省略、文件内与库内 SKU 重复、部分导入批次、CSV UTF-8/GBK、导出文件可被 openpyxl 复读 |
| `backend/tests/test_ai_reports.py` | Mock 报告 9 章节、结构化字段、确定性字段覆盖 AI 篡改、上下文完整性、Provider 失败留痕与重试、密钥不泄露、JSON 提取、文本字段校验 |
| `backend/tests/test_ai_settings.py` | 默认视图与掩码、保存写入、留空保留密钥、清除密钥、重置删除文件、环境变量回落优先级、损坏/非法配置忽略、语义与 Pydantic 校验、OpenCode 路径探测、引擎刷新保留自定义 Provider |
| `backend/tests/test_ai_probe.py` | 模型列表归一化与价格换算、401/404/网络错误提示且不回显密钥、OpenRouter 请求头、OpenAI 兼容 Provider 正常 / 401 / 429 / 错误体 / 空响应、OpenCode 探测、`/api/ai/models` 与 `/api/ai/test`（含地区限制 403 拦截）、失效工作目录自动回落与仍拒绝手动无效路径、代理地址校验与规范化、代理不可达自动回退直连、免费模型 429 提示 |
| `backend/tests/test_update.py` | 版本号解析与比较、更新检查（本地模拟 Release：可用 / 最新 / 404 / 403 / 草稿 / 非法 tag / 禁用 / 缓存与强制刷新；测试版本跟随 `VERSION` 自动递增）、exe 资产挑选、下载进度与完整性、源码模式与打包模式安装校验、版本变化复位、默认 urllib 抓取路径、代理 / Token 信息不回显、`/api/update/*` 与 `/api/system/info` 接口 |
| `backend/tests/test_api.py` | 健康检查/元数据/规则/总览、产品全生命周期与快照累加、中文校验错误、409 冲突、筛选搜索分页、AI 报告接口、导入导出接口、PWA（manifest / sw / 图标）、OpenAPI |

另外用 Playwright + 系统 Chrome 做过真实浏览器端到端验证：主流程（总览、筛选、新增/编辑/删除、详情、重新计算、生成与下载报告、导出评分卡/评分表、导入预览、规则中心、移动端布局、控制台无报错）、分页与 Excel/CSV 导入提交、AI 设置全链路（保存配置 → 密钥掩码 → 用页面配置的接口经本地模拟模型真实生成 9 章报告 → 清除密钥 → 删除本机设置），以及**应用内更新全链路**（模拟 GitHub Release：自动检查 → 新版本提示 → 更新说明弹窗 → 跳过此版本 → 已是最新 / 检查失败 / 无安装包场景）。

**打包 exe 自更新实测**：构建 1.0.0 与用于模拟新版本的 1.0.1 两个 exe；启动 1.0.0 打包版 → 建产品 → 检查到 v1.0.1 → 下载（进度 100%、哈希一致）→ 一键安装 → 旧进程退出、exe 被替换为 1.0.1、新版本在同一端口重启 → 原产品数据仍在、更新缓存清理干净。测试在临时目录运行，不污染项目数据。

## 项目结构

```text
.
├── run.py                        # 启动入口（源码与打包版共用）：自动开浏览器、单实例、--lan/--port/--no-browser
├── start.bat                     # Windows 一键启动（建环境 → 装依赖 → 模板/示例 → run.py [--lan]）
├── CHANGELOG.md                  # 每个版本的更新说明（= GitHub Release 正文 = 软件内更新弹窗内容）
├── requirements-build.txt        # 仅打包 exe 需要（PyInstaller）
├── .github/workflows/            # ci.yml / release.yml（tag → exe + Release）/ mobile.yml（Android APK、iOS 模拟器包）
├── .env.example                  # 环境变量示例
├── opencode.jsonc                # OpenCode 配置示例（技能、说明文件）
├── AGENTS.md                     # OpenCode 项目级指令
├── brand/
│   └── vellora-logo-source.jpg   # 品牌 Logo 源图（Vellora）；生成物见 static/brand、favicon.png、icons/、docs/assets
├── mobile/                       # iPhone / Android 壳工程（Capacitor，加载 VELLORA_MOBILE_SERVER_URL）
├── .opencode/skills/product-selection/SKILL.md
├── rules/
│   ├── selection_rules.json      # 权重、阈值、8 项门槛、最低/目标净利率
│   └── profit_formulas.json      # 利润口径说明
├── backend/
│   ├── migrations/001_init.sql   # products / product_scores / ai_reports / import_batches
│   ├── app/
│   │   ├── main.py               # FastAPI 入口：异常格式、静态资源、/manifest.webmanifest、/sw.js
│   │   ├── version.py            # 应用名、版本号、GitHub 仓库与默认更新源（发版只改这里）
│   │   ├── config.py             # 环境变量 → Settings；兼容源码与打包（frozen / _MEIPASS / 用户数据目录）
│   │   ├── database.py           # 连接、事务 session、迁移
│   │   ├── container.py          # 依赖装配
│   │   ├── constants.py / errors.py / serialization.py / utils.py
│   │   ├── api/                  # 路由与依赖（meta / products / reports / import-export / update）
│   │   ├── services/             # rules / profit / scoring / product / ai_report / ai_settings / update / import / export
│   │   ├── repositories/         # SQLite 读写（产品、评分、报告、导入批次）
│   │   ├── models/entities.py    # GateResult / DimensionResult / ProfitResult / ScoreResult
│   │   ├── schemas/              # Pydantic v2 模型与校验（product / ai / update）
│   │   ├── ai/                   # base / prompting / parsing / renderer / probe / mock / openai / opencode
│   │   └── static/               # index.html / styles.css / app.js / favicon.png / brand/ / icons/ / manifest.webmanifest / sw.js
│   └── tests/                    # pytest 测试与夹具
├── scripts/
│   ├── build_assets.py           # 生成导入模板到 data/templates
│   ├── build_brand_assets.py     # 由 brand/ 源图生成 Vellora logo / favicon / PWA 图标 / 文档素材（需 Pillow）
│   ├── build_exe.py              # PyInstaller 单文件 exe 构建（dist/Vellora.exe + 带版本号副本）
│   ├── release_notes.py          # 校验 tag 与版本号一致并从 CHANGELOG 提取该版本更新说明
│   └── seed_demo.py              # 数据库为空时导入示例数据
├── data/                         # products.db、ai_settings.json（本机 AI 配置）、updates/、templates、exports（运行期生成）
├── dist/ build/                  # 打包产物（gitignore）：dist/Vellora.exe、dist/Vellora-vX.Y.Z-win-x64.exe
└── docs/                         # architecture.md / api.md / usage.md / release.md / assets / screenshots
```

## 设计边界与取舍

- **不抓取平台数据、不伪造市场数据**：MVP 不接 Amazon / TikTok / eBay 爬虫或 API；AI 只解释系统给出的结构化数据，所有未接入的真实市场信息（搜索量、销量趋势、认证与专利、真实退货率等）统一列在「缺失数据和待验证项」，Markdown 报告里以 `- [ ]` 待办呈现。
- **确定性计算在前**：结论、门槛、评分表、利润数字由 `ScoringService` / `ProfitService` 计算；即使模型返回被篡改的数字，`compose_structured` 也会用系统字段覆盖（有测试覆盖）。
- **规则与代码分离**：权重、阈值、门槛、最低/目标净利率都在 JSON 中；规则加载时严格校验（权重合计为 1、阈值递减、门槛顺序），坏配置启动即失败。
- **金额不用浮点**：计算层全程 `Decimal`，入库为十进制字符串，前端仅做展示格式化。
- **历史不可变**：评分与报告只追加不覆盖；更新产品会生成新快照，历史快照保留当时的 `rules_version` 与结果。
- **AI 配置与密钥**：原始约束是“密钥只从环境变量读取”；为便于在页面手动接入，现允许通过「AI 设置」保存到本机 `data/ai_settings.json`（已 gitignore、权限 0600、接口只返回掩码、不写日志）。密钥仍不得出现在代码、文档、仓库、数据库或日志中；多人或公网场景建议只用环境变量，并限制该文件访问权限。
- **品牌与命名**：软件名 **Vellora**（跨境选品工作台）。界面侧边栏使用深色底专用 logo（`backend/app/static/brand/vellora-logo-light.png`，由 `scripts/build_brand_assets.py` 把原图藏蓝替换为暖白、保留亮绿箭头），页签图标为 `backend/app/static/favicon.png`；Logo 源图为 `brand/vellora-logo-source.jpg`，替换品牌素材后重跑该脚本即可。
- **单机单用户**：无登录与权限模型（方案中的“多人权限/操作日志”属于后续阶段）；默认只监听 `127.0.0.1`，请勿直接暴露到公网。
- **应用内更新**：更新源默认 `https://api.github.com/repos/Sjzbusj/Vellora/releases/latest`（可用 `VELLORA_UPDATE_URL` 换镜像、`VELLORA_UPDATE_PROXY` 走代理、`VELLORA_GITHUB_TOKEN` 访问私有仓库或提高限额）；只下载最近一次检查结果里的安装包链接，且只允许 https / 本机回环地址；源码运行只能跳转下载，不自动替换文件。Windows 打包版更新前会校验 exe 魔数（`MZ`），安装脚本与诊断日志在数据目录 `updates/` 下。
- **移动端**：Web / PWA 适配（响应式 + manifest + Service Worker 外壳 + 主屏幕图标）为本机可验证的主路径；`mobile/` 的 Capacitor 壳与 `.github/workflows/mobile.yml` 为原生安装包脚手架，依赖 GitHub 的 macOS / Android 运行环境，本机未实际构建 APK / IPA；正式上架需自备签名证书。
- **AI 报告为辅助决策**：报告中明确声明数字来自规则引擎、市场数据未经核实；不构成投资或采购建议。

## 文档索引

- [docs/architecture.md](docs/architecture.md) — 分层架构、数据模型、关键流程与设计决策
- [docs/api.md](docs/api.md) — REST 接口清单、请求/响应示例与错误格式
- [docs/usage.md](docs/usage.md) — 详细使用说明、模板字段说明、常见问题排查
- [docs/release.md](docs/release.md) — 发版流程、Windows exe 打包、应用内更新原理与排障、手机访问与原生壳构建
- [AGENTS.md](AGENTS.md) — OpenCode 项目级开发规范
- [.opencode/skills/product-selection/SKILL.md](.opencode/skills/product-selection/SKILL.md) — 选品技能说明（口径与工作流）

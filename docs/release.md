# 发版与分发说明（打包 exe / 手机端 / 应用内更新）

仓库：<https://github.com/Sjzbusj/Vellora>

## 1. 版本规则

- 版本号唯一来源：`backend/app/version.py` 的 `VERSION`（如 `1.0.0`），`/api/health`、侧边栏、OpenAPI、exe 文件名都取它。
- 每个版本必须能在 `CHANGELOG.md` 找到 `## [版本号] - 日期` 段落——这段文字会成为 GitHub Release 正文，也就是用户软件内「检查更新」弹窗里看到的**更新说明**。
- tag 使用 `vX.Y.Z`，必须与 `VERSION` 完全一致（Release 工作流会校验，不一致直接失败）。
- 版本号建议：修复 → patch（1.0.1）；新增兼容功能 → minor（1.1.0）；不兼容变更 → major（2.0.0）。

## 2. 发布一个新版本（标准流程）

```bash
# 1) 改版本号 + 写更新说明
#    backend/app/version.py → VERSION = "1.0.1"
#    CHANGELOG.md 顶部新增 "## [1.0.1] - 2026-01-xx" 段落（写清楚新增/优化/修复了什么）

# 2) 本地自检
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\release_notes.py v1.0.1 --output release_notes.md   # 预览更新说明

# 3) 提交并打 tag 推送
git add -A && git commit -m "release: v1.0.1"
git tag v1.0.1
git push origin main --tags
```

推送 tag 后 GitHub Actions 会自动执行：

| 工作流 | 触发 | 产物 |
| --- | --- | --- |
| `.github/workflows/release.yml` | 推送 `v*` tag（或手动触发并填 tag） | 运行测试 → 构建 `Vellora-v1.0.1-win-x64.exe` → 生成 `SHA256SUMS.txt` → 创建 GitHub Release（正文取 CHANGELOG 该版本段落） |
| `.github/workflows/mobile.yml` | 同上（或手动触发并填服务地址 `server_url`） | Android 调试 APK（`Vellora-android-debug-apk`）、iOS 模拟器包（`Vellora-ios-simulator`），作为 Actions 构件下载 |
| `.github/workflows/ci.yml` | push 到 main / PR | pytest + 前端语法检查 |

发布完成后，已安装的旧版 Vellora 在启动时（或点侧边栏「检查更新」）会读取 `GET https://api.github.com/repos/Sjzbusj/Vellora/releases/latest`，看到新版本号、更新说明与安装包，由用户选择是否更新。

> 仓库里的 Release 必须发布为正式（非 draft、非 prerelease 才会被「检查更新」当作默认新版本；prerelease 只在页面标注「预发布版本」，仍是可选项）。第一个版本请先在 GitHub 创建一个 `v1.0.0` 的 Release，软件内的「检查更新」才能取到内容；没有 Release 时界面会提示「未找到发布信息（仓库还没有发布 Release）」，不影响其他功能。

## 3. 本地构建 Windows exe

```bash
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.venv\Scripts\python.exe scripts\build_exe.py
# 产物：dist/Vellora.exe 与 dist/Vellora-v{版本}-win-x64.exe
```

- 运行：双击 `Vellora.exe`（首次会创建数据目录与数据库，随后自动打开浏览器）。
- 数据目录：默认 `%LOCALAPPDATA%\Vellora`（`products.db`、`ai_settings.json`、`exports`、`updates` 等）；可用 `VELLORA_DATA_DIR` 指向别处（例如 exe 同目录下的 `data` 做成便携版）。
- 常用参数：`--port 8010`、`--lan`（监听 `0.0.0.0`，允许手机/局域网访问）、`--no-browser`、`--version`；也可以用环境变量 `VELLORA_PORT`、`VELLORA_NO_BROWSER`。
- 同一端口已有 Vellora 在运行时再次启动 exe，会直接打开已有实例的页面，不会重复起服务。
- 校验发布包：`Get-FileHash dist\Vellora-v1.0.0-win-x64.exe -Algorithm SHA256` 对照 `SHA256SUMS.txt`。

### 应用内更新是怎么装上的（Windows 打包版）

1. 点侧边栏「检查更新」→ `POST /api/update/check` 读取 Release；
2. 用户确认「立即更新」→ `POST /api/update/download` 下载安装包到 `updates` 目录（带进度条）；
3. 「重启并安装更新」→ `POST /api/update/apply`：服务在 `updates` 写出 PowerShell 更新脚本并启动它，随后旧进程退出；
4. 脚本等待旧进程释放 exe → 用新 exe 覆盖原路径 → 以原数据目录与参数自动重启新版本（不重复弹浏览器，原页面轮询 `/api/health` 拿到新版本号后自动刷新）；
5. 诊断日志：`%LOCALAPPDATA%\Vellora\updates\apply_update.log`（一两行，记录移动与启动结果）。

源码运行（`run.py` / `start.bat`）不支持一键覆盖，弹窗会显示「下载新版本」链接并说明原因；下载后手动替换即可。

更新源可用环境变量 `VELLORA_UPDATE_URL` 覆盖（同 GitHub `releases/latest` 结构的 JSON，用于内网镜像或测试）；`VELLORA_UPDATE_PROXY` 指定 HTTP(S) 代理；`VELLORA_GITHUB_TOKEN`（或 `GITHUB_TOKEN`，只读权限即可）用于私有仓库或提高 API 限额；设置 `VELLORA_UPDATE_CHECK=0` 可完全关闭检查。请求失败会自动重试一次。

## 4. 手机访问（iPhone / Android）

### 4.1 最简方式：同一 Wi-Fi 的浏览器 / 主屏幕（推荐先这样用）

1. 电脑端以局域网模式启动：双击 `start.bat --lan`，或 `Vellora.exe --lan`（源码：`.venv\Scripts\python.exe run.py --lan`）。Windows 防火墙弹窗请允许「专用网络」。
2. 电脑上查看本机局域网地址：`GET http://127.0.0.1:8000/api/system/info` 的 `lan_urls`（或 `ipconfig` 里的 IPv4，如 `192.168.1.20`）。
3. 手机浏览器打开 `http://192.168.1.20:8000`：
   - **iPhone（Safari）**：分享按钮 →「添加到主屏幕」→ 桌面出现 Vellora 图标，以全屏 App 方式打开（已配置 Apple Web App 元数据、状态栏、安全区与 180px 图标）。
   - **Android（Chrome / Edge）**：菜单 →「添加到主屏幕 / 安装应用」。通过 http 局域网地址访问时是桌面快捷方式；通过 https 访问时是可安装 PWA（具备 Service Worker 离线外壳）。
4. 说明：手机与电脑需在同一网络；电脑关机或服务停止后手机端无法访问；多人使用请后续把 Vellora 部署到服务器并启用 https（见下）。

### 4.2 原生壳包（APK / iOS）

`mobile/` 是 Capacitor 壳工程，加载你指定的 Vellora 服务地址（电脑局域网地址或部署后的 https 地址）。在 GitHub Actions 手动运行 **Mobile builds (Android / iOS)** 并填写 `server_url` 即可下载未签名测试包：

- `Vellora-android-debug-apk`：可直接装到 Android 手机（调试签名）。
- `Vellora-ios-simulator`：iOS 模拟器包（无签名，不能直接装真机）。

正式上架需要自备签名（Android keystore / iOS 开发者证书 + provisioning profile），在 `mobile/` 下用 Android Studio / Xcode 按 Capacitor 官方文档出包。该原生构建流程依赖 GitHub 的 macOS / Android 运行环境，**本机（Windows）只验证了 PWA 与 Web 移动端体验，未实际跑过 APK / IPA 构建**；若 CI 日志显示某个 Capacitor 插件版本不匹配，按提示调整 `mobile/package.json` 中 `@capacitor/*` 版本即可。

> 局域网 `http://` 地址在 iOS 真机上可能被 App Transport Security 拦截；原生壳连接局域网地址时建议在 Xcode 的 Info.plist 里临时允许 `NSAllowsLocalNetworking`，或直接给服务配置 https。

## 5. 移动端适配清单（已在代码中）

- `backend/app/static/manifest.webmanifest`（name / short_name / standalone / 主题色 / 192·512·maskable 图标）
- `backend/app/static/sw.js`（仅缓存页面与静态资源，`/api/*` 不缓存；网络优先，断网回退）
- 路由 `/manifest.webmanifest`、`/sw.js`（根作用域）、`/static/icons/*`
- `index.html`：`viewport-fit=cover`、apple-touch-icon、apple-mobile-web-app-*、manifest
- `styles.css`：≤1020px 顶栏与 390px 视图的安全区（刘海 / 手势条）内边距
- `run.py --lan` / `start.bat --lan` / `Vellora.exe --lan`；`GET /api/system/info` 返回 `lan_urls`
- `mobile/` Capacitor 工程 + `.github/workflows/mobile.yml`

## 6. 常见问题

| 现象 | 处理 |
| --- | --- |
| 「检查更新」提示未找到发布信息（HTTP 404） | 仓库 `Sjzbusj/Vellora` 不存在、为私有仓库，或还没有正式 Release（或为草稿）；按第 2 节发布一个正式 Release；私有库可设置 `VELLORA_GITHUB_TOKEN` |
| 「检查更新」提示限流 / 访问受限（403/429） | GitHub API 未登录时每小时 60 次（单机够用）；可稍后重试、设置 `VELLORA_GITHUB_TOKEN` 提高限额，或前往 Releases 页面手动下载 |
| 「检查更新」提示无法连接更新服务器 | 本机访问 GitHub 受限：设置 `VELLORA_UPDATE_PROXY`（如 `http://127.0.0.1:7890`）或 `VELLORA_UPDATE_URL` 指向内网镜像（同结构 JSON）后重启；弹窗会显示具体网络原因（解析失败/连接被拒绝/超时/TLS） |
| 打包版点「立即更新」后没重启成功 | 查看 `updates\apply_update.log`；常见原因是 exe 被安全软件拦截或没有写入权限（把 exe 放在可写目录，或手动运行新下载的安装包） |
| 下载的 exe 双击被杀毒软件拦截 | PyInstaller 单文件程序偶发误报；可将 `%LOCALAPPDATA%\Vellora\updates\` 加入信任，或校验 `SHA256SUMS.txt` |
| 手机打不开 `http://IP:8000` | 确认用 `--lan` 启动、电脑防火墙允许专用网络、手机与电脑同一 Wi-Fi、IP 用 `ipconfig` 核对 |
| 想清空更新记录/跳过标记 | 跳过版本存在浏览器 `localStorage` 的 `vellora_skip_version`，清除站点数据即可；服务端下载缓存位于数据目录 `updates/`，可整体删除 |

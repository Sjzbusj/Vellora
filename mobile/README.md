# Vellora Mobile（iPhone / Android 壳应用）

> 首选方式其实不需要装壳：手机与电脑在同一 Wi-Fi 时，用手机浏览器打开 `http://<电脑IP>:8000` →「添加到主屏幕」即可获得类似 App 的体验（PWA + 全屏 Web App，见根目录 `docs/release.md` 的「手机访问」）。本目录是给需要独立安装包（APK / iOS App）时使用的 Capacitor 壳工程。

## 原理

- 壳应用是一个 Capacitor WebView，启动后加载 `VELLORA_MOBILE_SERVER_URL` 指定的 Vellora 服务地址（电脑局域网地址或部署到服务器的 https 地址）。
- Vellora 的界面本身就是移动端自适应的单页应用，壳应用不复制业务逻辑，版本随服务端升级自动生效。
- 局域网地址示例：`http://192.168.1.20:8000`（电脑端执行 `start.bat --lan` 或 `Vellora.exe --lan` 启动）。
- 公网使用请为服务配置 https（Capacitor 配置里 `cleartext` 只在 http 时开启）。

## 本地构建（需要 Node 20+、Android Studio / Xcode）

```bash
cd mobile
npm install
npm run sync:web
export VELLORA_MOBILE_SERVER_URL=http://192.168.1.20:8000   # Windows PowerShell: $env:VELLORA_MOBILE_SERVER_URL="..."
npx cap add android        # 首次
npx cap add ios            # 首次（仅 macOS）
npx cap sync
npx cap open android       # 或 npx cap open ios
```

也可以直接推送到 GitHub 后，在仓库 Actions 页面手动运行 **Mobile builds (Android / iOS)** 工作流，填写 `server_url`，下载构建产物：

- `Vellora-android-debug-apk`：调试签名 APK（可直接安装到 Android 手机）
- `Vellora-ios-simulator`：iOS 模拟器包（未签名）

> 正式上架 App Store / Google Play 需要开发者账号与签名证书（Android keystore、iOS distribution certificate + provisioning profile），本仓库的 CI 只产出未签名的测试包，签名请按 Capacitor 官方文档配置。

## 目录说明

```text
mobile/
├── package.json            # @capacitor/core|cli|android|ios ^7
├── capacitor.config.ts     # appId com.vellora.app、server.url 来自 VELLORA_MOBILE_SERVER_URL
├── scripts/sync-web.mjs    # 复制 backend/app/static → www
└── www/                    # 自动生成（已 gitignore）
```

import type { CapacitorConfig } from '@capacitor/cli';

// 手机壳应用加载的 Vellora 服务地址（构建 / 同步时通过环境变量 VELLORA_MOBILE_SERVER_URL 指定）：
//   - 电脑与手机在同一 Wi-Fi，电脑端以 `start.bat --lan`（或 Vellora.exe --lan）启动：http://192.168.x.x:8000
//   - 或部署到内网 / 公网服务器后的 https 地址（推荐 https）
// GitHub Actions 的 Mobile builds 工作流会通过 workflow_dispatch 的 server_url 输入传入。
const serverUrl = (process.env.VELLORA_MOBILE_SERVER_URL || 'http://localhost:8000').trim();

const config: CapacitorConfig = {
  appId: 'com.vellora.app',
  appName: 'Vellora',
  webDir: 'www',
  server: {
    url: serverUrl,
    // 局域网 http 地址需要允许明文流量（Android cleartext）；公网部署请使用 https。
    cleartext: serverUrl.startsWith('http://'),
  },
  android: {
    allowMixedContent: false,
  },
  ios: {
    contentInset: 'automatic',
  },
};

export default config;

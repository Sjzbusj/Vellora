// 把 Vellora 的网页资源（backend/app/static）复制到 mobile/www，供 Capacitor 工程使用。
// 壳应用运行时加载 capacitor.config.ts 里的 server.url（即你部署 / 局域网启动的 Vellora 服务），
// www 目录同时作为本地占位页与离线壳。
import { cpSync, rmSync, mkdirSync, writeFileSync, existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const mobileDir = resolve(here, '..');
const src = resolve(mobileDir, '..', 'backend', 'app', 'static');
const dest = resolve(mobileDir, 'www');

if (!existsSync(src)) {
  console.error('未找到网页资源目录：', src);
  process.exit(1);
}
rmSync(dest, { recursive: true, force: true });
mkdirSync(dest, { recursive: true });
cpSync(src, dest, { recursive: true });
writeFileSync(
  resolve(dest, 'README.txt'),
  'Vellora 网页资源副本，由 mobile/scripts/sync-web.mjs 自动生成，请勿手改。\n',
  'utf8'
);
console.log('已同步网页资源到', dest);

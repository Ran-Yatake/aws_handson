// デプロイしたサイトが、本当に動いているかを確かめる
// 使い方: node scripts/smoke-test.mjs <サイトの URL> <期待する版> <環境の名前>
const [siteUrl, expectedVersion, expectedEnvironment] = process.argv.slice(2);
if (!siteUrl || !expectedVersion || !expectedEnvironment) {
  console.error('使い方: node scripts/smoke-test.mjs <サイトの URL> <期待する版> <環境の名前>');
  process.exit(2);
}
const attempts = Number(process.env.SMOKE_ATTEMPTS ?? 10);
const waitMs = Number(process.env.SMOKE_WAIT_MS ?? 6000);

const checks = [
  ['トップページに、店の名前がある', '/', async (r) => (await r.text()).includes('くじら坂ジェラート')],
  ['サイトのファイルが、新しい版になっている', '/version.json', async (r) => (await r.json()).version === expectedVersion],
  [
    'API が、新しい版と正しい環境で動いている',
    '/api/health',
    async (r) => {
      const body = await r.json();
      return body.version === expectedVersion && body.environment === expectedEnvironment;
    },
  ],
  ['メニューが 1 品以上ある', '/api/flavors', async (r) => (await r.json()).flavors.length > 0],
];

async function runCheck([name, path, isOk]) {
  let reason = '';
  for (let i = 1; i <= attempts; i++) {
    try {
      const response = await fetch(new URL(path, siteUrl), { signal: AbortSignal.timeout(10_000) });
      if (response.status !== 200) reason = `HTTP ${response.status}`;
      else if (await isOk(response)) return console.log(`✓ ${name}`), true;
      else reason = '中身が期待と違います';
    } catch (error) {
      reason = error.message;
    }
    if (i < attempts) await new Promise((resolve) => setTimeout(resolve, waitMs));
  }
  console.error(`✗ ${name}: ${path} … ${reason}`);
  return false;
}

let ok = true;
for (const check of checks) ok = (await runCheck(check)) && ok;
if (!ok) {
  console.error('動作の確認に失敗しました。');
  process.exit(1);
}
console.log('動作の確認が終わりました。');

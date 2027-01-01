// くじら坂ジェラートの API（CloudFront の /api/* から呼ばれる）
import { readFileSync } from 'node:fs';

const FLAVORS = JSON.parse(readFileSync(new URL('./flavors.json', import.meta.url), 'utf8'));

/** 環境変数を読む。なければ、すぐに分かるようにエラーにする */
function requireEnv(name) {
  const value = process.env[name];
  if (!value) throw new Error(`環境変数 ${name} がありません`);
  return value;
}

/** 日本の日付で、日替わりの 1 品を選ぶ（同じ日なら、いつも同じ結果になる） */
export function todaysPick(now = new Date()) {
  const japanDay = Math.floor((now.getTime() + 9 * 60 * 60 * 1000) / (24 * 60 * 60 * 1000));
  return FLAVORS[japanDay % FLAVORS.length];
}

function json(statusCode, body) {
  return {
    statusCode,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
    body: JSON.stringify(body),
  };
}

export async function handler(event) {
  const environment = requireEnv('APP_ENV');
  const version = requireEnv('APP_VERSION');

  switch (event.rawPath) {
    case '/api/health':
      return json(200, { status: 'ok', environment, version });
    case '/api/flavors':
      return json(200, { environment, version, today: todaysPick(), flavors: FLAVORS });
    default:
      return json(404, { message: '見つかりません' });
  }
}

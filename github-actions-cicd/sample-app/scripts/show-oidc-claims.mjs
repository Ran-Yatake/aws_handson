// GitHub が発行する OIDC トークンの「中身」のうち、信頼ポリシーに関係する項目だけを表示する
// ★ トークンそのものは、絶対に表示しない（有効な間は、だれでもロールを引き受けられてしまう）
const requestUrl = process.env.ACTIONS_ID_TOKEN_REQUEST_URL;
const requestToken = process.env.ACTIONS_ID_TOKEN_REQUEST_TOKEN;
if (!requestUrl || !requestToken) {
  console.error('トークンをもらえません。ジョブに「permissions: id-token: write」がありますか？');
  process.exit(1);
}

const response = await fetch(`${requestUrl}&audience=sts.amazonaws.com`, {
  headers: { authorization: `Bearer ${requestToken}` },
});
if (!response.ok) {
  console.error(`トークンをもらえませんでした: HTTP ${response.status}`);
  process.exit(1);
}
const { value } = await response.json();

// JWT は「ヘッダー.中身.署名」。まん中だけを読む
const claims = JSON.parse(Buffer.from(value.split('.')[1], 'base64url').toString('utf8'));
const shown = ['iss', 'aud', 'sub', 'ref', 'environment', 'event_name', 'repository', 'repository_id', 'repository_owner_id'];
for (const name of shown) console.log(`${name.padEnd(20)} ${claims[name] ?? '（なし）'}`);
console.log(`${'有効な時間'.padEnd(15)} ${Math.round((claims.exp - claims.iat) / 60)} 分`);

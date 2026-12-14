// Cognito のマネージドログインと、OAuth 2.0 の認可コードフロー + PKCE を、ライブラリなしで実装する。
//
//  1. login(): ランダムな code_verifier を作り、そのハッシュ（code_challenge）を付けてログイン画面へ移動
//  2. Cognito のログイン画面で、ユーザーがメールアドレスとパスワード（と MFA）を入力
//  3. ?code=...&state=... 付きでこのサイトに戻ってくる
//  4. handleRedirect(): code と code_verifier を Cognito のトークンエンドポイントに送り、トークンを受け取る
//
// トークンは「このページの変数（メモリ）」にだけ置く。localStorage には保存しない（XSS で盗まれにくくする）。

let config = null;
let tokens = null; // { idToken, accessToken, refreshToken, expiresAt }

const SIGNED_IN_FLAG = 'board-app.signedIn'; // 「さっきまでログインしていた」印（トークンそのものではない）

export function init(appConfig) {
  config = appConfig;
}

// ---------- 小さな道具 ----------
function base64UrlEncode(bytes) {
  let binary = '';
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function randomString(byteLength) {
  return base64UrlEncode(crypto.getRandomValues(new Uint8Array(byteLength)));
}

async function sha256(text) {
  const data = new TextEncoder().encode(text);
  return new Uint8Array(await crypto.subtle.digest('SHA-256', data));
}

// JWT の真ん中（ペイロード）を読む。※ 署名の検証はしていない。表示のためだけに使う
export function decodeJwt(token) {
  const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
  const padded = payload + '='.repeat((4 - (payload.length % 4)) % 4);
  const json = new TextDecoder().decode(Uint8Array.from(atob(padded), (c) => c.charCodeAt(0)));
  return JSON.parse(json);
}

// ---------- 1. ログイン画面へ ----------
export async function login() {
  const verifier = randomString(32); // PKCE の秘密の文字列（43 文字）
  const challenge = base64UrlEncode(await sha256(verifier)); // そのハッシュ（S256）
  const state = randomString(16); // CSRF 対策。戻ってきたときに同じか確かめる

  // リダイレクトの間だけ覚えておく（タブを閉じると消える sessionStorage）
  sessionStorage.setItem('pkce.verifier', verifier);
  sessionStorage.setItem('pkce.state', state);

  const params = new URLSearchParams({
    response_type: 'code',
    client_id: config.clientId,
    redirect_uri: config.redirectUri,
    scope: 'openid email profile',
    state,
    code_challenge: challenge,
    code_challenge_method: 'S256',
    lang: 'ja', // マネージドログインを日本語で表示する
  });
  location.assign(`${config.cognitoDomain}/oauth2/authorize?${params}`);
}

// ---------- 4. 戻ってきたら、コードをトークンに交換する ----------
export async function handleRedirect() {
  const url = new URL(location.href);
  const code = url.searchParams.get('code');
  const error = url.searchParams.get('error');
  if (!code && !error) return false;

  // アドレスバーから code を消す（履歴やブックマークに残さない）
  history.replaceState(null, '', url.pathname + url.hash);

  if (error) throw new Error(`ログインに失敗しました: ${error}`);

  const state = url.searchParams.get('state');
  const savedState = sessionStorage.getItem('pkce.state');
  const verifier = sessionStorage.getItem('pkce.verifier');
  sessionStorage.removeItem('pkce.state');
  sessionStorage.removeItem('pkce.verifier');
  if (!state || state !== savedState || !verifier) {
    throw new Error('state が一致しません。もう一度ログインしてください。');
  }

  await requestTokens({
    grant_type: 'authorization_code',
    client_id: config.clientId,
    code,
    redirect_uri: config.redirectUri,
    code_verifier: verifier, // これを持っているのは、ログインを始めたこのページだけ
  });
  sessionStorage.setItem(SIGNED_IN_FLAG, '1');
  return true;
}

async function requestTokens(form) {
  const res = await fetch(`${config.cognitoDomain}/oauth2/token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams(form),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(`トークンを取得できませんでした: ${data.error || res.status}`);
  tokens = {
    idToken: data.id_token,
    accessToken: data.access_token,
    // ローテーションが有効なので、更新のたびに新しいリフレッシュトークンが返ってくる
    refreshToken: data.refresh_token || (tokens && tokens.refreshToken),
    expiresAt: Date.now() + data.expires_in * 1000,
  };
}

// ---------- アクセストークンを渡す（期限が近ければ更新する） ----------
export async function getAccessToken() {
  if (!tokens) return null;
  if (Date.now() > tokens.expiresAt - 60 * 1000) {
    if (!tokens.refreshToken) return null;
    await requestTokens({
      grant_type: 'refresh_token',
      client_id: config.clientId,
      refresh_token: tokens.refreshToken,
    });
  }
  return tokens.accessToken;
}

export function isSignedIn() {
  return tokens !== null;
}

// 再読み込みでメモリのトークンは消える。直前までログインしていたなら、ログイン画面のセッション（Cookie）で入り直す
export function wasSignedIn() {
  return sessionStorage.getItem(SIGNED_IN_FLAG) === '1';
}

export function claims() {
  if (!tokens) return null;
  return { id: decodeJwt(tokens.idToken), access: decodeJwt(tokens.accessToken), expiresAt: tokens.expiresAt };
}

// 学習用: 05 章でツールから API を呼ぶときに使う
export function rawAccessToken() {
  return tokens ? tokens.accessToken : null;
}

// ---------- ログアウト ----------
export async function logout() {
  sessionStorage.removeItem(SIGNED_IN_FLAG);
  if (tokens && tokens.refreshToken) {
    // リフレッシュトークンを無効にする（そこから発行されたアクセストークンも使えなくなる）
    try {
      await fetch(`${config.cognitoDomain}/oauth2/revoke`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ token: tokens.refreshToken, client_id: config.clientId }),
      });
    } catch (e) {
      console.warn('revoke failed', e);
    }
  }
  tokens = null;
  // ログイン画面のセッション（Cookie）も消すため、Cognito の /logout を通って戻ってくる
  const params = new URLSearchParams({ client_id: config.clientId, logout_uri: config.redirectUri });
  location.assign(`${config.cognitoDomain}/logout?${params}`);
}

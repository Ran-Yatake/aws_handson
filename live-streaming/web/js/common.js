// ほしぞらライブ（教材用）: 視聴ページとモデレーターのページで共通の処理
'use strict';

const CONFIG_KEY = 'hoshizora-config';
const VIEWER_KEY = 'hoshizora-viewer-id';

const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------
// 設定: web/config.json（tools/stack_outputs.py --web が作る）→ なければ localStorage
// ------------------------------------------------------------
async function loadConfig() {
  try {
    const res = await fetch('config.json', { cache: 'no-store' });
    if (res.ok) {
      const cfg = await res.json();
      if (cfg.apiUrl && cfg.playbackUrl) return { ...cfg, from: 'config.json' };
    }
  } catch (e) {
    // file:// で開いたときなど。localStorage を使う
  }
  const saved = localStorage.getItem(CONFIG_KEY);
  return saved ? { ...JSON.parse(saved), from: 'このブラウザに保存した値' } : null;
}

function saveConfig(cfg) {
  localStorage.setItem(CONFIG_KEY, JSON.stringify(cfg));
}

// ------------------------------------------------------------
// 視聴者 ID: ブラウザごとにランダムに作って覚えておく（学習用。ログインの代わりにはならない）
// ------------------------------------------------------------
function viewerId() {
  let id = localStorage.getItem(VIEWER_KEY);
  if (!id) {
    const bytes = new Uint8Array(8);
    crypto.getRandomValues(bytes);
    id = 'viewer-' + Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
    localStorage.setItem(VIEWER_KEY, id);
  }
  return id;
}

async function callApi(apiUrl, method, path, body) {
  const res = await fetch(apiUrl.replace(/\/+$/, '') + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.message || `${res.status}`);
  return data;
}

// 画面に文字を出すときは、必ず textContent を使う（チャットの文に HTML が入っていても実行されない）
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function timeText(date) {
  return date.toLocaleTimeString('ja-JP', { hour12: false });
}

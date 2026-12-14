// フォトひろば（教材用）: 投稿 → 署名付き URL → S3 に直接アップロード → 状態をポーリングで表示
'use strict';

const STATUS_LABELS = {
  WAITING_UPLOAD: 'アップロード待ち',
  PROCESSING: '処理中',
  PUBLISHED: '公開',
  PENDING_REVIEW: '確認待ち',
  REJECTED: '非公開',
  FAILED: '失敗',
};
const FINAL = ['PUBLISHED', 'REJECTED', 'FAILED'];
const ALLOWED_TYPES = ['image/jpeg', 'image/png'];
const MAX_BYTES = 5 * 1024 * 1024; // 画面のチェック用（本当の上限は API と S3 の POST ポリシーが決める）
const POLL_MS = 2000; // 処理中は 2 秒ごとに状態を見る
const REVIEW_POLL_MS = 5000; // 確認待ちは 5 秒ごと
const FEED_MS = 10000; // 新着は 10 秒ごと
const MINE_KEY = 'photo-hiroba-mine';
const API_KEY = 'photo-hiroba-api';

let apiUrl = '';
const timers = {};

const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------
// 設定: web/config.json（tools/stack_outputs.py --web が作る）→ なければ localStorage → なければ入力してもらう
// ------------------------------------------------------------
async function loadConfig() {
  try {
    const res = await fetch('config.json', { cache: 'no-store' });
    if (res.ok) {
      const cfg = await res.json();
      if (cfg.apiUrl) return { url: cfg.apiUrl, from: 'config.json' };
    }
  } catch (e) {
    // file:// で開いたときなど。localStorage を使う
  }
  const saved = localStorage.getItem(API_KEY);
  return saved ? { url: saved, from: 'このブラウザに保存した値' } : null;
}

function setApiUrl(url, from) {
  apiUrl = url.replace(/\/+$/, '');
  $('apiUrl').value = apiUrl;
  $('settings-status').textContent = `API: ${apiUrl}（${from}）`;
}

async function api(method, path, body) {
  if (!apiUrl) throw new Error('API の URL を設定してください');
  const res = await fetch(apiUrl + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(`${res.status} ${data.message || ''}`);
  return data;
}

// ------------------------------------------------------------
// 投稿: 1) API で署名付き URL をもらう 2) S3 に直接 POST する
// ------------------------------------------------------------
async function onUpload(ev) {
  ev.preventDefault();
  const form = ev.target;
  const file = form.file.files[0];
  const status = $('upload-status');
  if (!file) return;

  // 画面のチェックは「親切」のため。ここを飛ばしても、API と S3 が断る（04 章）
  if (!form.skipCheck.checked) {
    if (!ALLOWED_TYPES.includes(file.type)) {
      status.textContent = `JPEG か PNG を選んでください（選んだファイル: ${file.type || '不明'}）`;
      return;
    }
    if (file.size > MAX_BYTES) {
      status.textContent = `5 MB までです（選んだファイル: ${(file.size / 1024 / 1024).toFixed(1)} MB）`;
      return;
    }
  }

  const button = form.querySelector('button[type=submit]');
  button.disabled = true;
  try {
    status.textContent = '① 署名付き URL をもらっています…';
    const up = await api('POST', '/api/uploads', {
      title: form.title.value,
      owner: form.owner.value || 'guest',
      contentType: file.type,
      size: file.size,
      testMode: form.testMode.value,
    });
    addMine({ imageId: up.imageId, title: form.title.value, status: 'WAITING_UPLOAD' });

    status.textContent = '② S3 に直接アップロードしています…';
    const fd = new FormData();
    for (const [k, v] of Object.entries(up.upload.fields)) fd.append(k, v); // ポリシーと署名
    fd.append('file', file); // file は必ず最後
    const res = await fetch(up.upload.url, { method: 'POST', body: fd });
    if (!res.ok) {
      const text = await res.text();
      const code = (text.match(/<Code>(.*?)<\/Code>/) || [])[1] || res.status;
      throw new Error(`S3 がアップロードを断りました（${code}）`);
    }
    status.textContent = `③ アップロードしました（${up.imageId}）。処理の様子は「自分の投稿」で見られます。`;
    form.reset();
    poll(up.imageId);
  } catch (e) {
    status.textContent = `エラー: ${e.message}`;
  } finally {
    button.disabled = false;
  }
}

// ------------------------------------------------------------
// 自分の投稿（localStorage に ID だけを覚える）と、状態のポーリング
// ------------------------------------------------------------
function loadMine() {
  try { return JSON.parse(localStorage.getItem(MINE_KEY) || '[]'); } catch (e) { return []; }
}
function saveMine(list) { localStorage.setItem(MINE_KEY, JSON.stringify(list.slice(0, 20))); }
function addMine(item) { saveMine([item, ...loadMine().filter((x) => x.imageId !== item.imageId)]); renderMine(); }
function updateMine(info) {
  saveMine(loadMine().map((x) => (x.imageId === info.imageId ? { ...x, ...info } : x)));
  renderMine();
}

async function poll(imageId) {
  clearTimeout(timers[imageId]);
  try {
    const info = await api('GET', `/api/images/${encodeURIComponent(imageId)}`);
    updateMine(info);
    if (FINAL.includes(info.status)) return; // 終わったらポーリングをやめる
    timers[imageId] = setTimeout(() => poll(imageId), info.status === 'PENDING_REVIEW' ? REVIEW_POLL_MS : POLL_MS);
  } catch (e) {
    timers[imageId] = setTimeout(() => poll(imageId), REVIEW_POLL_MS);
  }
}

function stepsFor(status) {
  // アップロード待ち → 処理中 → 結果（4 つ目の色が結果）
  const order = ['WAITING_UPLOAD', 'PROCESSING'];
  const idx = order.indexOf(status);
  return [0, 1, 2].map((i) => {
    if (i < 2) return idx >= i || idx === -1 ? 'done' : '';
    return idx === -1 ? `end-${status}` : '';
  });
}

function el(tag, attrs = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v; else e.setAttribute(k, v);
  }
  for (const c of children) if (c !== null && c !== undefined) e.append(c); // 文字は textContent 扱い（XSS 対策）
  return e;
}

function renderMine() {
  const ul = $('mine');
  const list = loadMine();
  ul.replaceChildren();
  if (!list.length) { ul.append(el('li', { class: 'meta' }, 'まだありません')); return; }
  for (const it of list) {
    const status = it.status || 'WAITING_UPLOAD';
    const thumb = it.thumbnailUrl
      ? el('img', { class: 'thumb', src: it.thumbnailUrl, alt: it.title || '' })
      : el('div', { class: 'thumb' }, STATUS_LABELS[status] || status);
    const steps = el('div', { class: 'steps' }, ...stepsFor(status).map((c) => el('span', { class: c })));
    const tags = el('div', { class: 'tags' }, ...(it.labels || []).map((l) => el('span', { class: 'tag' }, l)));
    const notes = [];
    if (it.reason) notes.push(`理由: ${it.reason}`);
    if (it.errorName) notes.push(`エラー: ${it.errorName}`);
    if (it.testMode) notes.push(`テストモード: ${it.testMode}`);
    ul.append(el('li', {}, thumb, el('div', { class: 'info' },
      el('div', {}, el('span', { class: `badge ${status}` }, STATUS_LABELS[status] || status), el('span', { class: 'title' }, it.title || '')),
      steps,
      el('div', { class: 'meta' }, `ID: ${it.imageId}`),
      notes.length ? el('div', { class: 'meta' }, notes.join(' ／ ')) : null,
      tags,
    )));
  }
}

// ------------------------------------------------------------
// 新着ギャラリー
// ------------------------------------------------------------
async function refreshFeed() {
  const box = $('feed');
  try {
    const data = await api('GET', '/api/feed?limit=24');
    box.replaceChildren();
    if (!data.items.length) { box.append(el('p', { class: 'meta' }, 'まだありません')); return; }
    for (const it of data.items) {
      box.append(el('figure', {},
        el('img', { src: it.thumbnailUrl || '', alt: it.title || '', loading: 'lazy' }),
        el('figcaption', {}, el('div', { class: 'title' }, it.title || ''),
          el('div', { class: 'meta' }, `${it.owner || ''}・${(it.labels || []).slice(0, 3).join(', ')}`)),
      ));
    }
  } catch (e) {
    box.replaceChildren(el('p', { class: 'meta' }, `読み込めませんでした: ${e.message}`));
  }
}

// ------------------------------------------------------------
// 起動
// ------------------------------------------------------------
async function main() {
  $('settings').addEventListener('submit', (ev) => {
    ev.preventDefault();
    localStorage.setItem(API_KEY, $('apiUrl').value.trim());
    setApiUrl($('apiUrl').value.trim(), 'このブラウザに保存した値');
    refreshFeed();
  });
  $('upload').addEventListener('submit', onUpload);
  $('clear-mine').addEventListener('click', () => { saveMine([]); renderMine(); });

  const cfg = await loadConfig();
  if (cfg) setApiUrl(cfg.url, cfg.from);
  else $('settings-status').textContent = 'API の URL を貼り付けて「保存」を押してください。';

  renderMine();
  if (apiUrl) {
    for (const it of loadMine()) if (!FINAL.includes(it.status)) poll(it.imageId);
    refreshFeed();
  }
  setInterval(() => { if (apiUrl) refreshFeed(); }, FEED_MS);
}

main();

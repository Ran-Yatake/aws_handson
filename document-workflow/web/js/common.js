// 申請者の画面と確認者の画面で共通の部品
'use strict';

const STATUS_JA = {
  WAITING_UPLOAD: 'アップロード待ち', PROCESSING: '読み取り・検証中', PENDING_REVIEW: '確認待ち',
  DECIDING: '判断を反映中', APPROVED: '承認', RETURNED: '差し戻し', FAILED: '失敗',
};
const CATEGORY_JA = {
  transport: '外出の交通費', supplies: '消耗品費', books: '書籍・資料代', entertainment: '交際費', communication: '通信費',
};
const FIELD_JA = {
  doc_type: '書類の種類', vendor: '発行者', date: '日付', total: '合計（税込）', tax: '消費税',
  registration_number: '登録番号',
};

// 設定: web/config.json（tools/stack_outputs.py --web が作る）→ なければ localStorage → なければ入力してもらう
async function loadApiUrl() {
  try {
    const res = await fetch('config.json', { cache: 'no-store' });
    if (res.ok) {
      const cfg = await res.json();
      if (cfg.apiUrl) return { url: cfg.apiUrl.replace(/\/$/, ''), from: 'config.json', cfg };
    }
  } catch (e) { /* config.json がない */ }
  const saved = localStorage.getItem('docflow.apiUrl');
  return saved ? { url: saved, from: 'localStorage', cfg: {} } : null;
}

async function api(apiUrl, method, path, body, headers = {}) {
  const res = await fetch(apiUrl + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json', ...headers } : headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch (e) { /* 本文なし */ }
  if (!res.ok) throw new Error(`${res.status} ${data.message || ''}`);
  return data;
}

// HTML に入れる文字を安全にする（書類から読み取った文字も、ここを通してから表示する）
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function badge(status) {
  return `<span class="badge ${esc(status)}">${esc(STATUS_JA[status] || status)}</span>`;
}

// 信頼度の色: 90 以上 = 緑 / 70〜89 = 黄 / 70 未満 = 赤
function confClass(v) {
  if (v === undefined || v === null) return 'none';
  return v >= 90 ? 'hi' : v >= 70 ? 'mid' : 'low';
}

function issuesHtml(issues) {
  if (!issues || !issues.length) return '<p class="meta">規程に合わない点はありません。</p>';
  return '<ul class="issues">' + issues.map((i) =>
    `<li class="${esc(i.severity)}">[${esc(i.severity)}] ${esc(i.message)}</li>`).join('') + '</ul>';
}

function yen(v) {
  return typeof v === 'number' ? v.toLocaleString('ja-JP') + ' 円' : '-';
}

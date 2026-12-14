// 申請者の画面: 申請を作る → 署名付き URL で S3 に直接アップロード → 状態をポーリングで見る
'use strict';

let apiUrl = null;
const MINE_KEY = 'docflow.mine';
const FINAL = ['APPROVED', 'RETURNED', 'FAILED'];
const mine = () => JSON.parse(localStorage.getItem(MINE_KEY) || '[]');
const saveMine = (list) => localStorage.setItem(MINE_KEY, JSON.stringify(list.slice(0, 30)));
const cache = {}; // claimId → 最後に取った状態

function log(text) {
  const el = document.getElementById('progress');
  el.hidden = false;
  el.textContent += text + '\n';
}

async function init() {
  const found = await loadApiUrl();
  if (found) {
    apiUrl = found.url;
    document.getElementById('apiUrl').value = apiUrl;
    document.getElementById('settings-status').textContent = `API: ${apiUrl}（${found.from} から読み込み）`;
  } else {
    document.getElementById('settings-status').textContent = 'API の URL を入れてください（03 章の出力 ApiUrl）。';
  }
  const email = localStorage.getItem('docflow.email');
  if (email) document.querySelector('[name=email]').value = email;
  render();
  setInterval(poll, 3000);
}

document.getElementById('settings').addEventListener('submit', (e) => {
  e.preventDefault();
  apiUrl = document.getElementById('apiUrl').value.trim().replace(/\/$/, '');
  localStorage.setItem('docflow.apiUrl', apiUrl);
  document.getElementById('settings-status').textContent = `API: ${apiUrl}（保存しました）`;
});

document.getElementById('claim').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!apiUrl) return alert('先に API の URL を保存してください');
  const f = e.target;
  const file = f.file.files[0];
  const btn = document.getElementById('submit-btn');
  btn.disabled = true;
  document.getElementById('progress').textContent = '';
  try {
    localStorage.setItem('docflow.email', f.email.value);
    // 1. 申請を作り、署名付き URL（POST ポリシー）をもらう
    log(`[1] 申請を作る: ${file.name}（${file.size.toLocaleString()} バイト）`);
    const up = await api(apiUrl, 'POST', '/api/claims', {
      applicant: f.applicant.value, email: f.email.value, category: f.category.value, purpose: f.purpose.value,
      attendees: Number(f.attendees.value || 0), preApproved: f.preApproved.checked, hostIsManager: f.hostIsManager.checked,
      contentType: file.type, size: file.size, fileName: file.name,
    });
    log(`    claimId=${up.claimId}`);
    // 2. S3 に直接アップロード（フォームの値 + ファイル。file は最後に入れる決まり）
    log('[2] S3 に直接アップロードする');
    const fd = new FormData();
    Object.entries(up.upload.fields).forEach(([k, v]) => fd.append(k, v));
    fd.append('file', file);
    const res = await fetch(up.upload.url, { method: 'POST', body: fd });
    if (!res.ok) throw new Error(`S3 が ${res.status} を返しました（大きさ・種類を確認）`);
    log('    → 成功。読み取りと検証は後ろで進みます（右の一覧で状態を見られます）');
    saveMine([{ claimId: up.claimId, fileName: file.name, at: new Date().toISOString() }, ...mine()]);
    render();
    f.file.value = '';
  } catch (err) {
    log('エラー: ' + err.message);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('clear').addEventListener('click', () => {
  saveMine([]);
  render();
});

async function poll() {
  if (!apiUrl) return;
  for (const m of mine()) {
    const last = cache[m.claimId];
    if (last && FINAL.includes(last.status)) continue; // 終わったものは聞かない
    try {
      cache[m.claimId] = await api(apiUrl, 'GET', `/api/claims/${m.claimId}`);
    } catch (e) { /* まだない・一時的なエラー */ }
  }
  render();
}

function render() {
  const ul = document.getElementById('mine');
  ul.innerHTML = mine().map((m) => {
    const c = cache[m.claimId];
    if (!c) return `<li><b>${esc(m.fileName)}</b><div class="meta">${esc(m.claimId)}</div></li>`;
    const f = c.fields || {};
    let extra = '';
    if (c.status === 'RETURNED') extra = `<div class="meta">差し戻しの理由: ${esc(c.returnReason || c.decisionComment || '')}</div>`;
    if (c.status === 'APPROVED') extra = `<div class="meta">承認: ${esc(c.approvedBy || '')}</div>`;
    if (c.status === 'FAILED') extra = `<div class="meta">エラー: ${esc(c.errorName || '')}</div>`;
    const issues = (c.issues || []).filter((i) => i.severity !== 'INFO');
    return `<li>${badge(c.status)} <b>${esc(m.fileName)}</b>
      <div class="meta">${esc(CATEGORY_JA[c.category] || c.category)} ／ ${esc(f.vendor || '-')} ／ ${esc(f.date || '-')} ／ ${yen(f.total)}</div>
      ${extra}${issues.length ? issuesHtml(issues) : ''}
      <div class="meta">${esc(m.claimId)}</div></li>`;
  }).join('') || '<li class="meta">まだ申請がありません。</li>';
}

init();

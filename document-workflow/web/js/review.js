// 確認者の画面: 確認待ちの一覧 → 元の書類と読み取り結果を並べて見る → 直して承認 / 差し戻し
'use strict';

let apiUrl = null;
let current = null; // 表示中の申請の詳細
const KEY_FIELDS = ['doc_type', 'vendor', 'date', 'total', 'tax', 'registration_number'];
const DOC_TYPES = { receipt: '領収書', invoice: '請求書', claim_form: '経費精算書', other: 'その他' };

const reviewerKey = () => sessionStorage.getItem('docflow.reviewerKey') || '';
const reviewerName = () => document.getElementById('reviewerName').value.trim() || '確認者';
const rapi = (method, path, body) => api(apiUrl, method, path, body, { 'x-reviewer-key': reviewerKey() });

async function init() {
  const found = await loadApiUrl();
  if (found) {
    apiUrl = found.url;
    document.getElementById('apiUrl').value = apiUrl;
  }
  document.getElementById('reviewerKey').value = reviewerKey();
  document.getElementById('reviewerName').value = localStorage.getItem('docflow.reviewerName') || '経理部 豆田';
  if (apiUrl) await loadList();
  // メールのリンク（review.html#<claimId>）から開いたとき
  if (location.hash.length > 1) await openClaim(location.hash.slice(1));
}

document.getElementById('settings').addEventListener('submit', async (e) => {
  e.preventDefault();
  apiUrl = document.getElementById('apiUrl').value.trim().replace(/\/$/, '');
  localStorage.setItem('docflow.apiUrl', apiUrl);
  // 合言葉はタブを閉じると消える sessionStorage に入れる（学習用）
  sessionStorage.setItem('docflow.reviewerKey', document.getElementById('reviewerKey').value);
  localStorage.setItem('docflow.reviewerName', reviewerName());
  await loadList();
});
document.getElementById('reload').addEventListener('click', loadList);
document.getElementById('statusFilter').addEventListener('change', loadList);

async function loadList() {
  const status = document.getElementById('statusFilter').value;
  const ul = document.getElementById('claims');
  try {
    const data = await rapi('GET', `/api/review/claims?status=${status}`);
    document.getElementById('settings-status').textContent = `${data.items.length} 件（${STATUS_JA[status]}）`;
    ul.innerHTML = data.items.map((c) => `
      <li data-id="${esc(c.claimId)}" class="${current && current.claimId === c.claimId ? 'active' : ''}">
        ${badge(c.status)} <b>${esc(c.applicant)}</b> ${yen(c.total)}
        <div class="meta">${esc(CATEGORY_JA[c.category] || c.category)} ／ ${esc(c.vendor || '-')}</div>
        <div class="meta">理由 ${c.issueCount} 件 ／ ${esc((c.updatedAt || '').slice(0, 19).replace('T', ' '))}</div>
      </li>`).join('') || '<li class="meta">ありません。</li>';
    ul.querySelectorAll('li[data-id]').forEach((li) => li.addEventListener('click', () => openClaim(li.dataset.id)));
  } catch (err) {
    document.getElementById('settings-status').textContent = 'エラー: ' + err.message + '（API の URL と合言葉を確認）';
  }
}

async function openClaim(claimId) {
  const card = document.getElementById('detail-card');
  card.innerHTML = '<p class="meta">読み込み中…</p>';
  try {
    current = await rapi('GET', `/api/review/claims/${claimId}`);
  } catch (err) {
    card.innerHTML = `<p class="meta">エラー: ${esc(err.message)}</p>`;
    return;
  }
  location.hash = claimId;
  renderDetail();
}

// 書類の画像の上に、OCR の行の枠を信頼度の色で描く（PDF は枠なしで表示する）
function docViewHtml(c) {
  if (c.contentType === 'application/pdf') {
    return `<div class="doc-view"><iframe src="${esc(c.documentUrl)}" title="書類"></iframe></div>
      <p class="meta">PDF は枠を表示しません（画像の書類だけ、OCR の行に枠を描きます）。</p>`;
  }
  const boxes = (c.ocr.lines || []).map((l) => {
    const b = l.box || {};
    return `<div class="box ${confClass(l.confidence)}" title="${esc(l.text)}（${l.confidence}）"
      style="left:${b.left * 100}%;top:${b.top * 100}%;width:${b.width * 100}%;height:${b.height * 100}%"></div>`;
  }).join('');
  return `<div class="doc-view"><img src="${esc(c.documentUrl)}" alt="書類">${boxes}</div>
    <div class="legend meta"><span><i style="border-color:var(--hi)"></i>90 以上</span>
    <span><i style="border-color:var(--mid)"></i>70〜89</span><span><i style="border-color:var(--low)"></i>70 未満</span>
    （枠にマウスを乗せると、OCR が読んだ文字と信頼度が出ます）</div>`;
}

function fieldRow(key, c) {
  const v = (c.fields || {})[key];
  const conf = (c.confidence || {})[key];
  const src = (c.confidenceSources || {})[key] || '';
  const ocrVal = ((c.ocr && c.ocr.fields) || {})[key];
  let input;
  if (key === 'doc_type') {
    input = `<select data-field="doc_type">${Object.entries(DOC_TYPES).map(([k, ja]) =>
      `<option value="${k}" ${k === v ? 'selected' : ''}>${ja}</option>`).join('')}</select>`;
  } else {
    input = `<input data-field="${key}" value="${esc(v ?? '')}">`;
  }
  return `<tr><th>${FIELD_JA[key]}</th><td>${input}</td>
    <td><span class="conf ${confClass(conf)}">${conf ?? '-'}</span><div class="src">${esc(src)}</div></td>
    <td class="src">${esc(ocrVal ?? '-')}</td></tr>`;
}

function itemsHtml(items) {
  const rows = (items || []).map((it, i) => `<tr data-item="${i}">
    <td><input data-k="name" value="${esc(it.name)}"></td>
    <td><input data-k="quantity" value="${esc(it.quantity ?? '')}" size="3"></td>
    <td><input data-k="unit_price" value="${esc(it.unit_price ?? '')}" size="6"></td>
    <td><input data-k="amount" value="${esc(it.amount ?? '')}" size="7"></td></tr>`).join('');
  return `<table id="items"><tr><th>品名</th><th>数量</th><th>単価</th><th>金額</th></tr>${rows}</table>`;
}

function renderDetail() {
  const c = current;
  const waiting = c.status === 'PENDING_REVIEW' && c.hasToken;
  const llm = c.llm || {};
  const usage = llm.usage || {};
  document.getElementById('detail-card').innerHTML = `
    <h2>${badge(c.status)} ${esc(c.applicant)} さんの申請 <span class="meta">${esc(c.claimId)}</span></h2>
    <p class="meta">${esc(CATEGORY_JA[c.category] || c.category)} ／ 目的: ${esc(c.purpose)} ／ 参加人数: ${esc(c.attendees)}
      ／ 事前承認: ${c.preApproved ? 'あり' : 'なし'} ／ ファイル: ${esc(c.fileName || '-')}</p>
    <div class="detail">
      <div>${docViewHtml(c)}</div>
      <div>
        <h3>確認が必要な理由</h3>
        ${issuesHtml(c.issues)}
        <h3>読み取り結果（直せます）</h3>
        <table><tr><th>項目</th><th>値（B: Bedrock）</th><th>信頼度</th><th>参考（A: Textract + ルール）</th></tr>
          ${KEY_FIELDS.map((k) => fieldRow(k, c)).join('')}</table>
        <h3>明細</h3>
        ${itemsHtml((c.fields || {}).items)}
        <p class="meta">モデル: ${esc(llm.modelId || '-')}（${esc(llm.elapsedMs ?? '-')} ms・入力 ${esc(usage.inputTokens ?? '-')} / 出力 ${esc(usage.outputTokens ?? '-')} トークン）
          ／ OCR: 平均の信頼度 ${esc(c.ocr.avgConfidence ?? '-')}（${esc(c.ocr.elapsedMs ?? '-')} ms）
          ／ モデルが「自信がない」とした項目: ${esc((llm.uncertain || []).join(', ') || 'なし')}</p>
        <h3>判断</h3>
        <label>コメント（差し戻しの理由・規程に合わないまま承認する理由は必須）<textarea id="comment" maxlength="300"></textarea></label>
        <div class="row" style="margin-top:8px">
          <button class="secondary" id="btn-check" ${waiting ? '' : 'disabled'}>直した値でもう一度チェック</button>
          <button id="btn-approve" ${waiting ? '' : 'disabled'}>承認する</button>
          <button class="danger" id="btn-return" ${waiting ? '' : 'disabled'}>差し戻す</button>
        </div>
        <pre class="result" id="decide-result" hidden></pre>
        ${waiting ? '' : '<p class="meta">この申請は確認待ちではないので、操作できません。</p>'}
        <h3>監査ログ</h3>
        <div class="audit">${(c.audit || []).map((a) => `<div>${esc(a.at.slice(0, 19).replace('T', ' '))}
          <b>${esc(a.action)}</b> ${esc(a.actor)}<br><code>${esc(a.detail.slice(0, 300))}</code></div>`).join('')}</div>
      </div>
    </div>`;
  document.getElementById('btn-check').addEventListener('click', checkFields);
  document.getElementById('btn-approve').addEventListener('click', () => decide('approve'));
  document.getElementById('btn-return').addEventListener('click', () => decide('return'));
}

// 画面の入力から、fields の形を作る
function collectFields() {
  const fields = {};
  document.querySelectorAll('[data-field]').forEach((el) => {
    const v = el.value.trim();
    fields[el.dataset.field] = v === '' ? null : v;
  });
  fields.items = [...document.querySelectorAll('#items tr[data-item]')].map((tr) => {
    const it = {};
    tr.querySelectorAll('input').forEach((el) => { it[el.dataset.k] = el.value.trim() || null; });
    return it;
  });
  return fields;
}

function showResult(text) {
  const el = document.getElementById('decide-result');
  el.hidden = false;
  el.textContent = text;
}

async function checkFields() {
  try {
    const res = await rapi('POST', `/api/review/claims/${current.claimId}/check`, { fields: collectFields() });
    const lines = res.issues.map((i) => `[${i.severity}] ${i.message}`);
    showResult(`直した値でのチェック: ${res.decision}\n` + (lines.join('\n') || '規程に合わない点はありません。'));
  } catch (err) {
    showResult('エラー: ' + err.message);
  }
}

async function decide(decision) {
  const comment = document.getElementById('comment').value.trim();
  const label = decision === 'approve' ? '承認' : '差し戻し';
  if (!confirm(`この申請を${label}します。よろしいですか？`)) return;
  try {
    const res = await rapi('POST', `/api/review/claims/${current.claimId}/decision`, {
      decision, reviewer: reviewerName(), comment, fields: collectFields(),
    });
    showResult(`${label}しました。直した項目: ${res.changed.join(', ') || 'なし'}\nワークフローが再開し、申請者にメールが送られます。`);
    setTimeout(async () => { await loadList(); await openClaim(current.claimId); }, 2500);
  } catch (err) {
    showResult('エラー: ' + err.message);
  }
}

init();

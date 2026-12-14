// 画面の組み立て。データは必ず textContent で表示し、innerHTML には入れない（XSS 対策）。
import * as auth from './auth.js';
import { api, ApiError, init as initApi } from './api.js';

const $ = (id) => document.getElementById(id);
let me = null;
let showAll = false; // 実験: 権限のないボタンも表示する

// 要素を作る小さな道具。children の文字列は textContent として入る
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null && value !== false) node.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function showMessage(text, kind = 'error') {
  const box = $('message');
  box.textContent = text;
  box.className = `message ${kind}`;
  box.hidden = false;
  clearTimeout(showMessage.timer);
  showMessage.timer = setTimeout(() => (box.hidden = true), 6000);
}

function explain(err) {
  if (err instanceof ApiError) {
    const hints = {
      401: '401 Unauthorized: トークンがない・期限切れ・偽物のため、API Gateway が断りました。',
      403: '403 Forbidden: この操作は許可されていません（Lambda の認可チェック、または WAF のルールで断られました）。',
      404: '404 Not Found: 見つかりません。',
      409: '409 Conflict: ほかの人の更新とぶつかりました。読み込み直してから、もう一度試してください。',
      429: '429 Too Many Requests: リクエストが多すぎるため、WAF がブロックしました。1 分ほど待ってください。',
    };
    return `${hints[err.status] || `エラー ${err.status}`}（${err.message}）`;
  }
  return String(err.message || err);
}

async function guard(fn) {
  try {
    await fn();
  } catch (err) {
    console.error(err);
    showMessage(explain(err));
  }
}

const fmt = (iso) => (iso ? new Date(iso).toLocaleString('ja-JP') : '');

// ---------- サイドバー ----------
async function renderSidebar() {
  const { boards } = await api.myBoards();
  const list = $('board-list');
  list.replaceChildren(
    ...boards.map((b) =>
      el('li', {}, el('a', { href: `#/boards/${b.boardId}` }, b.name), el('span', { class: `role role-${b.role}` }, b.role)),
    ),
  );
  if (boards.length === 0) list.append(el('li', { class: 'hint' }, 'まだボードがありません。下で作るか、招待してもらいましょう。'));
}

// ---------- ボードの画面 ----------
async function renderBoard(boardId, tab) {
  const content = $('content');
  content.replaceChildren(el('p', { class: 'hint' }, '読み込み中…'));
  const { board, myRole, members } = await api.board(boardId);
  const isAdmin = myRole === 'admin';
  const tabs = [
    ['posts', '投稿'],
    ['tasks', 'タスク'],
    ['members', `メンバー（${members.length}）`],
  ];
  const body = el('div', { class: 'tab-body' });
  content.replaceChildren(
    el('h1', {}, board.name),
    board.description ? el('p', { class: 'hint' }, board.description) : null,
    el('p', { class: 'hint' }, `ボード ID: ${board.boardId} ／ あなたの役割: ${myRole || '（メンバーではありません）'}`),
    el('nav', { class: 'tabs' }, tabs.map(([key, label]) => el('a', { href: `#/boards/${boardId}/${key}`, class: key === tab ? 'active' : '' }, label))),
    body,
  );
  if (tab === 'tasks') await renderTasks(body, boardId, members, isAdmin);
  else if (tab === 'members') renderMembers(body, board, members, isAdmin);
  else await renderPosts(body, boardId);
}

async function renderPosts(body, boardId) {
  const { posts } = await api.posts(boardId);
  const form = el(
    'form',
    { class: 'card stack' },
    el('input', { name: 'title', maxlength: 100, placeholder: 'タイトル', required: true }),
    el('textarea', { name: 'body', maxlength: 2000, rows: 3, placeholder: '本文', required: true }),
    el('button', { class: 'primary', type: 'submit' }, '投稿する'),
  );
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    guard(async () => {
      await api.createPost(boardId, form.elements.title.value, form.elements.body.value);
      await route();
    });
  });
  body.replaceChildren(form, ...posts.map((p) => postCard(boardId, p)));
  if (posts.length === 0) body.append(el('p', { class: 'hint' }, 'まだ投稿がありません。'));
}

function postCard(boardId, post) {
  const mine = post.authorId === me.userId;
  // 画面では「自分の投稿だけ」編集・削除ボタンを出す。ただし、これは見た目だけ。本当のチェックは API（Lambda）が行う
  const canEdit = mine || showAll;
  const canDelete = mine || me.isModerator || showAll;
  const comments = el('div', { class: 'comments', hidden: true });
  const card = el(
    'article',
    { class: 'card' },
    el('h3', {}, post.title),
    el('p', { class: 'meta' }, `${post.authorName || '名無し'} ／ ${fmt(post.createdAt)}${post.updatedAt ? `（編集 ${fmt(post.updatedAt)}）` : ''}`),
    el('p', { class: 'post-body' }, post.body),
    el(
      'div',
      { class: 'row' },
      el('button', { class: 'ghost', type: 'button', onclick: () => toggleComments(boardId, post, comments) }, 'コメント'),
      canEdit ? el('button', { class: 'ghost', type: 'button', onclick: () => editPost(boardId, post) }, '編集') : null,
      canDelete ? el('button', { class: 'danger', type: 'button', onclick: () => deletePost(boardId, post) }, '削除') : null,
    ),
    comments,
  );
  return card;
}

function editPost(boardId, post) {
  const title = prompt('タイトル', post.title);
  if (title === null) return;
  const body = prompt('本文', post.body);
  if (body === null) return;
  guard(async () => {
    await api.updatePost(boardId, post.postId, title, body);
    showMessage('投稿を更新しました。', 'ok');
    await route();
  });
}

function deletePost(boardId, post) {
  if (!confirm(`「${post.title}」を削除しますか？`)) return;
  guard(async () => {
    await api.deletePost(boardId, post.postId);
    showMessage('投稿を削除しました。', 'ok');
    await route();
  });
}

async function toggleComments(boardId, post, box) {
  if (!box.hidden) {
    box.hidden = true;
    return;
  }
  await guard(async () => {
    const { comments } = await api.comments(boardId, post.postId);
    const form = el('form', { class: 'row' }, el('input', { name: 'body', maxlength: 1000, placeholder: 'コメントを書く', required: true }), el('button', { type: 'submit' }, '送信'));
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      guard(async () => {
        await api.createComment(boardId, post.postId, form.elements.body.value);
        box.hidden = true;
        await toggleComments(boardId, post, box);
      });
    });
    box.replaceChildren(
      ...comments.map((c) => el('p', { class: 'comment' }, el('strong', {}, c.authorName || '名無し'), ` ${c.body}`, el('span', { class: 'meta' }, ` ${fmt(c.createdAt)}`))),
      form,
    );
    box.hidden = false;
  });
}

async function renderTasks(body, boardId, members, isAdmin) {
  const { tasks } = await api.tasks(boardId);
  const memberOptions = () => [el('option', { value: '' }, '（担当なし）'), ...members.map((m) => el('option', { value: m.userId }, m.displayName || m.email))];
  const form = el(
    'form',
    { class: 'card row wrap' },
    el('input', { name: 'title', maxlength: 100, placeholder: 'タスク名', required: true }),
    el('select', { name: 'assigneeId' }, memberOptions()),
    el('input', { name: 'due', type: 'date' }),
    el('button', { class: 'primary', type: 'submit' }, 'タスクを追加'),
  );
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    guard(async () => {
      await api.createTask(boardId, { title: form.elements.title.value, assigneeId: form.elements.assigneeId.value, due: form.elements.due.value });
      await route();
    });
  });

  const rows = tasks.map((t) => {
    const allowed = t.createdBy === me.userId || t.assigneeId === me.userId || isAdmin || showAll;
    const status = el('select', { disabled: !allowed }, ['todo', 'doing', 'done'].map((s) => el('option', { value: s, selected: s === t.status }, s)));
    const assignee = el('select', { disabled: !allowed }, memberOptions());
    assignee.value = t.assigneeId || '';
    const save = () =>
      guard(async () => {
        // 読み込んだときの version を一緒に送る（楽観的ロック）
        await api.updateTask(boardId, t.taskId, { status: status.value, assigneeId: assignee.value, version: t.version });
        showMessage('タスクを更新しました。', 'ok');
        await route();
      });
    status.addEventListener('change', save);
    assignee.addEventListener('change', save);
    return el('tr', { class: `status-${t.status}` }, el('td', {}, t.title), el('td', {}, status), el('td', {}, assignee), el('td', {}, t.due || '―'), el('td', { class: 'meta' }, `v${t.version}`));
  });
  body.replaceChildren(
    form,
    el('table', { class: 'tasks' }, el('thead', {}, el('tr', {}, ['タスク', '状態', '担当', '期限', '版'].map((h) => el('th', {}, h)))), el('tbody', {}, rows)),
  );
  if (tasks.length === 0) body.append(el('p', { class: 'hint' }, 'まだタスクがありません。'));
}

function renderMembers(body, board, members, isAdmin) {
  const rows = members.map((m) => {
    const canRemove = (isAdmin || m.userId === me.userId || showAll) && m.userId !== board.ownerId;
    return el(
      'li',
      { class: 'member' },
      el('span', {}, m.displayName || m.email),
      el('span', { class: 'meta' }, m.email),
      el('span', { class: `role role-${m.role}` }, m.userId === board.ownerId ? 'owner' : m.role),
      canRemove
        ? el('button', { class: 'danger small', type: 'button', onclick: () => removeMember(board, m) }, m.userId === me.userId ? '抜ける' : '外す')
        : null,
    );
  });
  const children = [el('ul', { class: 'members' }, rows)];
  if (isAdmin || showAll) {
    const form = el(
      'form',
      { class: 'card row wrap' },
      el('input', { name: 'email', type: 'email', placeholder: '招待する人のメールアドレス', required: true }),
      el('select', { name: 'role' }, el('option', { value: 'member' }, 'member'), el('option', { value: 'admin' }, 'admin')),
      el('button', { class: 'primary', type: 'submit' }, '招待する'),
    );
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      guard(async () => {
        await api.invite(board.boardId, form.elements.email.value, form.elements.role.value);
        showMessage('メンバーを追加しました。', 'ok');
        await route();
      });
    });
    children.push(el('h3', {}, 'メンバーを招待する（ボードの admin だけ）'), form, el('p', { class: 'hint' }, '招待する人は、先にサインアップしておく必要があります。'));
  }
  body.replaceChildren(...children);
}

function removeMember(board, member) {
  if (!confirm(`${member.displayName || member.email} をボードから外しますか？`)) return;
  guard(async () => {
    await api.removeMember(board.boardId, member.userId);
    if (member.userId === me.userId) location.hash = '#/';
    await renderSidebar();
    await route();
  });
}

// ---------- 自分のタスク・運営者の画面 ----------
async function renderMyTasks() {
  const { tasks } = await api.myTasks();
  $('content').replaceChildren(
    el('h1', {}, '自分のタスク（期限の近い順）'),
    el('p', { class: 'hint' }, 'すべてのボードから、自分が担当のタスクを集めています（GSI1 を使った 1 回の Query）。'),
    el(
      'table',
      { class: 'tasks' },
      el('thead', {}, el('tr', {}, ['期限', 'タスク', '状態', 'ボード'].map((h) => el('th', {}, h)))),
      el('tbody', {}, tasks.map((t) => el('tr', { class: `status-${t.status}` }, el('td', {}, t.due || '―'), el('td', {}, t.title), el('td', {}, t.status), el('td', {}, el('a', { href: `#/boards/${t.boardId}/tasks` }, '開く'))))),
    ),
  );
}

async function renderAdmin() {
  const { boards } = await api.allBoards();
  $('content').replaceChildren(
    el('h1', {}, '全ボード（運営者 moderators だけ）'),
    el('ul', { class: 'board-list' }, boards.map((b) => el('li', {}, el('a', { href: `#/boards/${b.boardId}` }, b.name), el('span', { class: 'meta' }, fmt(b.createdAt))))),
  );
}

function renderHome() {
  $('content').replaceChildren(
    el('h1', {}, `ようこそ、${me.displayName || me.email} さん`),
    el('p', {}, '左のリストからボードを選ぶか、新しいボードを作りましょう。'),
    el('p', { class: 'hint' }, 'ほかの人のボード ID を知っていても、メンバーでなければ中身は見られません。アドレスバーで試してみましょう。'),
  );
}

// ---------- 画面の切り替え（#/boards/<id>/<tab> など） ----------
async function route() {
  const parts = location.hash.replace(/^#\/?/, '').split('/');
  await guard(async () => {
    if (parts[0] === 'boards' && parts[1]) await renderBoard(parts[1], parts[2] || 'posts');
    else if (parts[0] === 'my-tasks') await renderMyTasks();
    else if (parts[0] === 'admin') await renderAdmin();
    else renderHome();
  });
}

// ---------- トークンの表示 ----------
function fillClaims(table, claims) {
  table.replaceChildren(
    ...Object.entries(claims).map(([k, v]) => {
      let value = Array.isArray(v) ? v.join(', ') : String(v);
      if (['exp', 'iat', 'auth_time'].includes(k)) value += `（${new Date(v * 1000).toLocaleString('ja-JP')}）`;
      return el('tr', {}, el('th', {}, k), el('td', {}, value));
    }),
  );
}

function openTokenDialog() {
  const c = auth.claims();
  if (!c) return;
  fillClaims($('id-claims'), c.id);
  fillClaims($('access-claims'), c.access);
  $('token-expiry').textContent = `アクセストークンの期限: ${new Date(c.expiresAt).toLocaleString('ja-JP')}（期限の 1 分前になると、リフレッシュトークンで自動的に取り直します）`;
  $('token-dialog').showModal();
}

// ---------- 起動 ----------
async function main() {
  const config = await (await fetch('config.json', { cache: 'no-store' })).json();
  auth.init(config);
  initApi(config);

  $('btn-login').addEventListener('click', () => auth.login());
  $('btn-logout').addEventListener('click', () => auth.logout());
  $('btn-tokens').addEventListener('click', openTokenDialog);
  $('btn-close-dialog').addEventListener('click', () => $('token-dialog').close());
  $('btn-copy-token').addEventListener('click', async () => {
    await navigator.clipboard.writeText(auth.rawAccessToken() || '');
    showMessage('アクセストークンをコピーしました。使い終わったら、クリップボードを別の文字で上書きしましょう。', 'ok');
  });
  $('show-all-buttons').addEventListener('change', (e) => {
    showAll = e.target.checked;
    route();
  });
  $('form-board').addEventListener('submit', (e) => {
    e.preventDefault();
    guard(async () => {
      const board = await api.createBoard($('board-name').value, $('board-desc').value);
      $('form-board').reset();
      await renderSidebar();
      location.hash = `#/boards/${board.boardId}`;
    });
  });
  window.addEventListener('hashchange', route);

  try {
    await auth.handleRedirect();
  } catch (err) {
    showMessage(String(err.message || err));
  }

  if (!auth.isSignedIn()) {
    if (auth.wasSignedIn()) {
      // 再読み込みでトークン（メモリ）が消えた。ログイン画面のセッションが残っていれば、入力なしで戻ってくる
      await auth.login();
      return;
    }
    $('signed-out').hidden = false;
    return;
  }

  me = await api.me();
  $('user-email').textContent = me.email;
  $('user-groups').replaceChildren(...me.groups.map((g) => el('span', { class: 'badge' }, g)));
  $('menu-admin').hidden = !me.isModerator; // これも見た目だけ。API 側でもグループを確かめている
  $('user-area').hidden = false;
  $('signed-in').hidden = false;
  await guard(renderSidebar);
  await route();
}

main().catch((err) => {
  console.error(err);
  showMessage(`起動できませんでした: ${err.message || err}`);
});

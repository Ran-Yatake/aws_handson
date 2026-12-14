// ほしぞらライブ（教材用）: 視聴ページ
//   - IVS Player SDK（CDN）で再生し、遅延を表示する（04 章）
//   - Timed Metadata を受け取って、応援・投票を映像に重ねる（05 章）
//   - IVS Chat に WebSocket で参加する（06 章）
//   - 見逃し配信（MP4）の一覧を出す（07 章）
'use strict';

const STAMPS = { clap: '👏', star: '⭐', heart: '💖', fire: '🔥' };
const VOTED_KEY = 'hoshizora-voted';
const NICK_KEY = 'hoshizora-nickname';
const RETRY_MS = 10000; // 配信していないときは 10 秒ごとに読み直す

let config = null;
let player = null;
let chat = null;
const seenCheers = new Set();

// ------------------------------------------------------------
// 1. 設定
// ------------------------------------------------------------
async function setup() {
  config = await loadConfig();
  if (config) {
    fillSettings(config);
    start();
  } else {
    $('settings-status').textContent = '設定を入力して「保存」を押してください（または tools/stack_outputs.py --web）';
  }
  $('settings').addEventListener('submit', (e) => {
    e.preventDefault();
    const form = new FormData(e.target);
    config = {
      apiUrl: String(form.get('apiUrl')).trim(),
      playbackUrl: String(form.get('playbackUrl')).trim(),
      chatEndpoint: String(form.get('chatEndpoint')).trim(),
    };
    saveConfig(config);
    fillSettings({ ...config, from: 'このブラウザに保存した値' });
    start();
  });
  $('nickname').value = localStorage.getItem(NICK_KEY) || '';
  $('viewer-id').textContent = viewerId();
  setInterval(tickClock, 47); // 自分の PC の時計（ミリ秒まで）
}

function fillSettings(cfg) {
  $('apiUrl').value = cfg.apiUrl || '';
  $('playbackUrl').value = cfg.playbackUrl || '';
  $('chatEndpoint').value = cfg.chatEndpoint || '';
  $('settings-status').textContent = `設定：${cfg.from}`;
}

function start() {
  startPlayer();
  refreshWallet();
  loadArchives();
}

function tickClock() {
  const now = new Date();
  $('clock').textContent = `${timeText(now)}.${String(now.getMilliseconds()).padStart(3, '0')}`;
}

// ------------------------------------------------------------
// 2. プレイヤー（IVS Player SDK）
// ------------------------------------------------------------
function startPlayer() {
  if (!window.IVSPlayer || !IVSPlayer.isPlayerSupported) {
    $('live-status').textContent = 'このブラウザでは IVS Player を使えません';
    return;
  }
  const { PlayerState, PlayerEventType } = IVSPlayer;
  if (!player) {
    player = IVSPlayer.create();
    player.attachHTMLVideoElement($('video'));

    player.addEventListener(PlayerState.PLAYING, () => setLive(true));
    player.addEventListener(PlayerState.ENDED, () => {
      setLive(false);
      setTimeout(loadStream, RETRY_MS);
    });
    player.addEventListener(PlayerEventType.ERROR, (err) => {
      // 配信していないと、再生 URL は 404（ErrorNotAvailable）になる
      setLive(false, err.type === 'ErrorNotAvailable' ? '配信していません' : `再生エラー：${err.type}`);
      setTimeout(loadStream, RETRY_MS);
    });
    // ★ Timed Metadata: 映像の「その場面」が再生されたときに届く
    player.addEventListener(PlayerEventType.TEXT_METADATA_CUE, (cue) => onMetadata(cue.text));

    setInterval(showLatency, 1000);
  }
  loadStream();
}

function loadStream() {
  if (!config || !player) return;
  player.load(config.playbackUrl);
  player.play();
}

function setLive(live, message) {
  $('live-status').textContent = live ? '● 配信中' : `○ ${message || 'オフライン'}`;
  $('live-status').className = live ? 'status live' : 'status offline';
}

function showLatency() {
  if (!player || player.getState() !== IVSPlayer.PlayerState.PLAYING) {
    $('latency').textContent = '―';
    return;
  }
  // getLiveLatency(): 配信の「いま」から、どれだけ遅れて再生しているか（秒）
  $('latency').textContent = `${player.getLiveLatency().toFixed(1)} 秒`;
  const q = player.getQuality();
  $('quality').textContent = q ? `${q.width}x${q.height}・${Math.round(q.bitrate / 1000)} kbps` : '―';
}

// ------------------------------------------------------------
// 3. Timed Metadata を画面に重ねる
// ------------------------------------------------------------
function onMetadata(text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch (e) {
    data = { t: 'msg', text };
  }
  logMetadata(text, data);
  if (data.t === 'msg') showTicker(data.text);
  if (data.t === 'live') {
    renderPoll(data.poll);
    (data.cheers || []).forEach(showCheer);
    $('total').textContent = `${(data.total || 0).toLocaleString()} pt`;
  }
}

function logMetadata(text, data) {
  // 「埋め込んだ時刻（ts）」と「画面に届いた時刻」の差を見ると、映像と同じだけ遅れて届くことが分かる
  const now = Date.now();
  const delay = data.ts ? `（埋め込みから ${((now - data.ts * 1000) / 1000).toFixed(1)} 秒後）` : '';
  const li = el('li', '', `${timeText(new Date(now))} ${delay} ${text.length > 90 ? text.slice(0, 90) + '…' : text}`);
  $('metadata-log').prepend(li);
  while ($('metadata-log').children.length > 8) $('metadata-log').lastChild.remove();
}

function showTicker(text) {
  const ticker = $('ticker');
  ticker.textContent = `📢 ${text}`;
  ticker.hidden = false;
  clearTimeout(showTicker.timer);
  showTicker.timer = setTimeout(() => { ticker.hidden = true; }, 8000);
}

function showCheer(cheer) {
  if (!cheer || seenCheers.has(cheer.i)) return; // 同じ応援が 2 回届いても 1 回だけ出す
  seenCheers.add(cheer.i);
  const box = el('div', `cheer cheer-${cheer.p}`);
  box.append(el('span', 'cheer-stamp', STAMPS[cheer.s] || '👏'));
  box.append(el('span', 'cheer-text', `${cheer.n} さん　${cheer.p.toLocaleString()} pt`));
  box.style.top = `${15 + Math.random() * 45}%`;
  $('overlay').append(box);
  setTimeout(() => box.remove(), 6000);
}

function votedPolls() {
  return JSON.parse(localStorage.getItem(VOTED_KEY) || '{}');
}

function renderPoll(poll) {
  const card = $('poll');
  if (!poll || poll.s === 'HIDDEN') {
    card.hidden = true;
    return;
  }
  card.hidden = false;
  card.replaceChildren();
  const voted = votedPolls()[poll.id];
  const total = poll.c.reduce((a, b) => a + b, 0);
  card.append(el('div', 'poll-q', `${poll.s === 'OPEN' ? '📊 投票中' : '🏁 結果'}：${poll.q}`));
  poll.o.forEach((option, i) => {
    const row = el('div', 'poll-row');
    const pct = total ? Math.round((poll.c[i] / total) * 100) : 0;
    const bar = el('div', 'poll-bar');
    bar.style.width = `${pct}%`;
    row.append(bar);
    row.append(el('span', 'poll-label', `${option}　${poll.c[i]} 票（${pct}%）${voted === option ? ' ✔' : ''}`));
    if (poll.s === 'OPEN' && !voted) {
      const button = el('button', 'poll-button', '投票');
      button.addEventListener('click', () => vote(poll.id, option));
      row.append(button);
    }
    card.append(row);
  });
}

async function vote(pollId, option) {
  try {
    await callApi(config.apiUrl, 'POST', '/api/votes', { viewerId: viewerId(), pollId, option });
    const voted = votedPolls();
    voted[pollId] = option;
    localStorage.setItem(VOTED_KEY, JSON.stringify(voted));
    $('action-status').textContent = `「${option}」に投票しました（数は数秒後に映像と一緒に変わります）`;
  } catch (e) {
    $('action-status').textContent = `投票できませんでした：${e.message}`;
  }
}

// ------------------------------------------------------------
// 4. 応援（架空のポイント）
// ------------------------------------------------------------
async function refreshWallet() {
  try {
    const data = await callApi(config.apiUrl, 'GET', `/api/wallet?viewerId=${encodeURIComponent(viewerId())}`);
    $('balance').textContent = `${data.balance.toLocaleString()} pt`;
  } catch (e) {
    $('balance').textContent = '―';
  }
}

async function cheer(e) {
  e.preventDefault();
  const form = new FormData(e.target);
  const nickname = $('nickname').value.trim();
  if (!nickname) {
    $('action-status').textContent = '先にニックネームを入れてください';
    return;
  }
  localStorage.setItem(NICK_KEY, nickname);
  try {
    const data = await callApi(config.apiUrl, 'POST', '/api/cheers', {
      viewerId: viewerId(), nickname, points: Number(form.get('points')), stamp: form.get('stamp'),
    });
    $('balance').textContent = `${data.balance.toLocaleString()} pt`;
    $('action-status').textContent = `${data.points} pt で応援しました（映像に重なるまで数秒かかります）`;
  } catch (err) {
    $('action-status').textContent = `応援できませんでした：${err.message}`;
  }
}

// ------------------------------------------------------------
// 5. チャット（IVS Chat）
// ------------------------------------------------------------
async function joinChat() {
  const nickname = $('nickname').value.trim();
  if (!nickname) {
    $('chat-status').textContent = 'ニックネームを入れてください';
    return;
  }
  localStorage.setItem(NICK_KEY, nickname);
  $('chat-status').textContent = 'トークンをもらっています…';
  try {
    // ① API（Lambda）がチャットトークンを作る → ② そのトークンで WebSocket に接続する
    const data = await callApi(config.apiUrl, 'POST', '/api/chat/token', { viewerId: viewerId(), nickname });
    if (chat) chat.close(); // つなぎ直すときは、前の接続を閉じる
    chat = new ChatClient(config.chatEndpoint, {
      onOpen: () => { $('chat-status').textContent = `参加しました（${nickname}）`; },
      onClose: (e) => { $('chat-status').textContent = `切断されました（${e.reason || e.code}）。もう一度「参加」を押すとつなぎ直します`; },
      onMessage: (m) => addChatLine(chatLine(m)),
      onEvent: onChatEvent,
      onError: (err) => { $('chat-status').textContent = chatErrorText(err); },
    });
    chat.connect(data.token);
  } catch (e) {
    $('chat-status').textContent = `参加できませんでした：${e.message}`;
  }
}

function addChatLine(li) {
  $('chat-list').append(li);
  while ($('chat-list').children.length > 200) $('chat-list').firstChild.remove();
  $('chat-list').scrollTop = $('chat-list').scrollHeight;
}

function onChatEvent(ev) {
  if (ev.EventName === 'aws:DELETE_MESSAGE') {
    // モデレーターが消したメッセージを、自分の画面からも消す（消すのは各自のブラウザの仕事）
    const id = ev.Attributes.MessageId || ev.Attributes.MessageID;
    const line = document.querySelector(`[data-message-id="${CSS.escape(id)}"]`);
    if (line) line.replaceChildren(el('span', 'chat-deleted', '（このメッセージはモデレーターが削除しました）'));
  } else if (ev.EventName === 'announcement') {
    addChatLine(el('li', 'chat-line announcement', `📢 お知らせ：${ev.Attributes.text}`));
  }
}

function sendChat(e) {
  e.preventDefault();
  const input = $('chat-input');
  const text = input.value.trim();
  if (!text) return;
  try {
    chat.sendMessage(text);
    input.value = '';
  } catch (err) {
    $('chat-status').textContent = err.message;
  }
}

// ------------------------------------------------------------
// 6. 見逃し配信（アーカイブ）
// ------------------------------------------------------------
async function loadArchives() {
  try {
    const data = await callApi(config.apiUrl, 'GET', '/api/archives');
    const list = $('archives');
    list.replaceChildren();
    if (!data.archives.length) list.append(el('li', 'meta', 'まだありません（配信を終えると、数分で MP4 ができます）'));
    data.archives.forEach((a) => {
      const li = el('li', 'archive');
      if (a.thumbnailUrl) {
        const img = el('img', 'archive-thumb');
        img.src = a.thumbnailUrl;
        img.alt = 'サムネイル';
        li.append(img);
      }
      const info = el('div');
      info.append(el('div', '', `${new Date(a.startedAt).toLocaleString('ja-JP')}（${Math.round(a.durationSec / 60)} 分）`));
      info.append(el('div', 'meta', a.status));
      if (a.mp4Url) {
        const link = el('a', '', '▶ MP4 を見る');
        link.href = a.mp4Url;
        link.target = '_blank';
        link.rel = 'noopener';
        info.append(link);
      }
      li.append(info);
      list.append(li);
    });
  } catch (e) {
    $('archives').replaceChildren(el('li', 'meta', `読み込めませんでした：${e.message}`));
  }
}

document.addEventListener('DOMContentLoaded', () => {
  setup();
  $('cheer-form').addEventListener('submit', cheer);
  $('chat-join').addEventListener('click', joinChat);
  $('chat-form').addEventListener('submit', sendChat);
  $('archives-reload').addEventListener('click', loadArchives);
});

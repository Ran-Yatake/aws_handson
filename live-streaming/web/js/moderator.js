// ほしぞらライブ（教材用）: モデレーターのページ（06 章）
// トークンは tools/chat_admin.py token が作る（DELETE_MESSAGE と DISCONNECT_USER の権限つき）
'use strict';

let mod = null;

async function connectModerator(e) {
  e.preventDefault();
  const cfg = await loadConfig();
  const endpoint = (cfg && cfg.chatEndpoint) || 'wss://edge.ivschat.ap-northeast-1.amazonaws.com';
  const token = $('token').value.trim();
  if (mod) mod.close();
  mod = new ChatClient(endpoint, {
    onOpen: () => {
      $('mod-status').textContent = `接続しました（${endpoint}）`;
      $('token').value = ''; // 画面にトークンを残さない
    },
    onClose: (ev) => { $('mod-status').textContent = `切断されました（${ev.reason || ev.code}）。トークンは一度しか使えないので、作り直してください`; },
    onMessage: addModLine,
    onEvent: (ev) => {
      if (ev.EventName === 'aws:DELETE_MESSAGE') {
        const id = ev.Attributes.MessageId || ev.Attributes.MessageID;
        const line = document.querySelector(`[data-message-id="${CSS.escape(id)}"]`);
        if (line) line.classList.add('deleted');
      } else if (ev.EventName === 'announcement') {
        $('mod-list').append(el('li', 'chat-line announcement', `📢 お知らせ：${ev.Attributes.text}`));
      }
    },
    onError: (err) => { $('mod-status').textContent = chatErrorText(err); },
  });
  mod.connect(token);
}

function addModLine(message) {
  const li = chatLine(message);
  const userId = message.Sender.UserId;
  li.append(el('span', 'chat-user meta', userId));
  const del = el('button', 'small', '削除');
  del.addEventListener('click', () => mod.deleteMessage(message.Id));
  const kick = el('button', 'small danger', '切断');
  kick.addEventListener('click', () => {
    if (confirm(`${userId} をチャットから切断しますか？`)) mod.disconnectUser(userId);
  });
  li.append(del, kick);
  $('mod-list').append(li);
  $('mod-list').scrollTop = $('mod-list').scrollHeight;
}

function sendModMessage(e) {
  e.preventDefault();
  const text = $('mod-input').value.trim();
  if (!text || !mod) return;
  try {
    mod.sendMessage(text);
    $('mod-input').value = '';
  } catch (err) {
    $('mod-status').textContent = err.message;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  $('connect-form').addEventListener('submit', connectModerator);
  $('mod-form').addEventListener('submit', sendModMessage);
});

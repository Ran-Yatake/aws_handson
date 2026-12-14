// IVS Chat の Messaging API（WebSocket）を、SDK を使わずに直接扱う小さなクライアント（06 章）
//
//   接続: new WebSocket('wss://edge.ivschat.<リージョン>.amazonaws.com', トークン)
//         ★ トークンは 2 つ目の引数（Sec-WebSocket-Protocol ヘッダー）で渡す
//   送信: {"Action": "SEND_MESSAGE", "RequestId": "...", "Content": "...", "Attributes": {...}}
//   受信: {"Type": "MESSAGE" | "EVENT" | "ERROR", ...}
'use strict';

class ChatClient {
  constructor(endpoint, handlers) {
    this.endpoint = endpoint;
    this.handlers = handlers; // { onMessage, onEvent, onError, onOpen, onClose }
    this.socket = null;
  }

  connect(token) {
    this.close();
    this.socket = new WebSocket(this.endpoint, token);
    this.socket.onopen = () => this.handlers.onOpen && this.handlers.onOpen();
    this.socket.onclose = (e) => this.handlers.onClose && this.handlers.onClose(e);
    this.socket.onmessage = (e) => {
      const data = JSON.parse(e.data);
      if (data.Type === 'MESSAGE') this.handlers.onMessage && this.handlers.onMessage(data);
      else if (data.Type === 'EVENT') this.handlers.onEvent && this.handlers.onEvent(data);
      else if (data.Type === 'ERROR') this.handlers.onError && this.handlers.onError(data);
    };
  }

  get isOpen() {
    return this.socket && this.socket.readyState === WebSocket.OPEN;
  }

  send(action) {
    if (!this.isOpen) throw new Error('チャットに接続していません');
    const requestId = (crypto.randomUUID && crypto.randomUUID()) || String(Date.now());
    this.socket.send(JSON.stringify({ RequestId: requestId, ...action }));
    return requestId;
  }

  // ふつうの視聴者ができるのは、これだけ（トークンの capabilities が SEND_MESSAGE）
  sendMessage(content) {
    return this.send({ Action: 'SEND_MESSAGE', Content: content, Attributes: {} });
  }

  // ここから下は、トークンに DELETE_MESSAGE / DISCONNECT_USER があるときだけ成功する
  deleteMessage(messageId, reason) {
    return this.send({ Action: 'DELETE_MESSAGE', Id: messageId, Reason: reason || 'モデレーターが削除しました' });
  }

  disconnectUser(userId, reason) {
    return this.send({ Action: 'DISCONNECT_USER', UserId: userId, Reason: reason || 'モデレーターが切断しました' });
  }

  close() {
    if (this.socket) {
      this.socket.onclose = null;
      this.socket.close();
      this.socket = null;
    }
  }
}

// メッセージを 1 行の要素にする（視聴ページ・モデレーターのページで共通）
function chatLine(data) {
  const attrs = (data.Sender && data.Sender.Attributes) || {};
  const li = el('li', attrs.role === 'moderator' ? 'chat-line moderator' : 'chat-line');
  li.dataset.messageId = data.Id;
  li.append(el('span', 'chat-time', timeText(new Date(data.SendTime))));
  li.append(el('span', 'chat-name', attrs.displayName || '?'));
  li.append(el('span', 'chat-text', data.Content));
  if (data.Attributes && data.Attributes.moderated === 'true') {
    li.append(el('span', 'chat-badge', 'NG ワードを置き換えました'));
  }
  return li;
}

// ERROR の中身を、学生に分かる言葉にする
function chatErrorText(data) {
  const code = data.ErrorCode;
  if (code === 406) return `送れませんでした：${data.ErrorMessage}`; // レビューハンドラーが DENY（Reason が入る）
  if (code === 403) return 'この操作の権限がありません（トークンの capabilities を確認）';
  if (code === 429) return '送るのが速すぎます。少し待ってください';
  return `エラー ${code}：${data.ErrorMessage}`;
}

# 06 チャットとモデレーション（IVS Chat）

[← 05 視聴ページと Timed Metadata](05-player-metadata.md) ｜ [目次](../README.md) ｜ [次へ：07 録画とアーカイブ →](07-recording-archive.md)

## この章のゴール

- **チャットトークン** と **権限（capabilities）** のしくみを説明できる
- ブラウザから **WebSocket** で IVS Chat に直接つなぎ、メッセージを送受信できる
- **メッセージ審査ハンドラー** で、NG ワードの置き換え・拒否ができる
- モデレーターとして、**削除・切断・出入り禁止** ができ、**チャットのログ** を確かめられる

---

## 1. トークンをもらってから、WebSocket でつなぐ

![IVS Chat のしくみ](../images/chat-flow.svg)

IVS Chat のブラウザは、AWS の認証情報を持ちません。代わりに、サーバー側（この教材では API の Lambda）が **`CreateChatToken`** で **トークン** を作って渡します。トークンには、次のことが書き込まれます。

| 項目 | 視聴者（`/api/chat/token`） | モデレーター（`chat_admin.py token`） |
|---|---|---|
| ユーザー ID（`userId`） | 視聴者 ID（ブラウザが作った値） | `moderator-xxxxxx` |
| 権限（`capabilities`） | `SEND_MESSAGE` だけ | `SEND_MESSAGE`・`DELETE_MESSAGE`・`DISCONNECT_USER` |
| 属性（`attributes`） | ニックネーム・`role: viewer` | `モデレーター`・`role: moderator` |
| 接続できる時間 | 60 分 | 60 分 |

- トークンは **1 回だけ** 使えます。また、作ってから **短い時間のうちに** 接続しないと使えなくなります。
- 接続できる時間（セッション）が切れたら、新しいトークンを取り直して、つなぎ直します。
- 「何ができるか」を決めるのは **トークンを作ったサーバー** です。ブラウザが自分で「モデレーターです」と名乗っても、トークンに `DELETE_MESSAGE` がなければ削除はできません（403）。

API の Lambda（`lambda/api/app.py` の `create_chat_token`）は、トークンを作る前に、次を確かめています。

- ニックネームが 1〜20 文字で、NG ワードや URL を含まないこと
- その視聴者 ID が **出入り禁止（`BAN`）になっていない** こと（なっていたら 403）

> [!WARNING]
> **学習用の簡略化**：だれでも API を呼べるので、だれでも視聴者のトークンを取れます。ニックネームも自由に名乗れます（なりすましを防げない）。本番では、ログインしたユーザーにだけトークンを出し、ユーザー ID はログインの情報から取ってください（09 章、姉妹教材の [認証付きのサーバーレス・チームボード](../../serverless-auth-app/README.md)）。

## 2. 生の WebSocket でつなぐ

`web/js/chat.js` の `ChatClient` は、IVS Chat の **SDK を使わずに**、ブラウザの `WebSocket` だけでつないでいます。中身が見えるようにするためです。

```js
// トークンは「サブプロトコル」として渡す
this.socket = new WebSocket(this.endpoint, token);
```

| 送るもの（JSON） | 意味 | 必要な権限 |
|---|---|---|
| `{"Action":"SEND_MESSAGE","Content":"…","Attributes":{…}}` | メッセージを送る | `SEND_MESSAGE` |
| `{"Action":"DELETE_MESSAGE","Id":"…","Reason":"…"}` | メッセージを消す | `DELETE_MESSAGE` |
| `{"Action":"DISCONNECT_USER","UserId":"…","Reason":"…"}` | 人を切断する | `DISCONNECT_USER` |

| 届くもの（`Type`） | 意味 |
|---|---|
| `MESSAGE` | だれかのメッセージ（`Sender.Attributes` にニックネーム） |
| `EVENT` | イベント（削除された `aws:DELETE_MESSAGE`、お知らせ `announcement` など） |
| `ERROR` | 自分の操作のエラー（406：審査で拒否、403：権限なし、429：速すぎる） |

> [!TIP]
> ブラウザの **開発者ツール** → **ネットワーク** → **WS**（WebSocket）を開くと、送ったもの・届いたものを 1 つずつ見られます。

### やってみよう

1. 配信を始め、視聴ページ（`http://localhost:8000/`）を開きます。
2. ニックネーム（例：`aoi`）を入れて **参加** を押します。
3. メッセージを送ります。シークレットウィンドウでもう 1 人参加して、会話してみましょう。

## 3. メッセージ審査ハンドラー

![メッセージ審査ハンドラー](../images/message-review.svg)

部屋に **メッセージ審査ハンドラー**（`messageReviewHandler`）を設定すると、IVS Chat は、メッセージを **配る前に** Lambda を呼び、その答えで扱いを決めます。

`lambda/chat_review/app.py` は、次の順に調べます。

| 調べること | 結果 |
|---|---|
| 空・200 文字より長い | **DENY**（拒否） |
| URL（`http://`・`https://`・`www.`） | **DENY**：「URL は投稿できません」 |
| 電話番号のような数字 | **DENY**：個人情報のため |
| NG ワード（`ばか` など） | **ALLOW + 書き換え**：`＊＊` に置き換えて配る（`moderated` の印つき） |
| どれでもない | **ALLOW**（そのまま） |

Lambda が返す JSON は、次の形です。

```json
{"ReviewResult": "ALLOW", "Content": "おまえ ＊＊ だな", "Attributes": {"moderated": "true"}}
{"ReviewResult": "DENY", "Content": "…", "Attributes": {"Reason": "URL は投稿できません"}}
```

DENY のとき、メッセージは **だれにも配られず**、送った本人にだけ **406** のエラーと理由が返ります。

### やってみよう

次のメッセージを送って、どうなるか確かめましょう。

- `こんにちは！` → そのまま
- `おまえ ばか だな` → `＊＊` に置き換わり、「NG ワードを置き換えました」の印が付く
- `ＢＡＫＡ ばか` → 全角の文字も、半角に直してから調べている
- `https://example.com を見て` → 拒否される（自分の画面にだけエラー）
- `090-1234-5678 に電話して` → 拒否される

### 200 ミリ秒のルール

IVS Chat は、審査の Lambda の答えを **200 ミリ秒** しか待ちません（変えられません）。間に合わないとき・エラーのときは、部屋の **`fallbackResult`** の通りになります。この教材は **`ALLOW`**（チャットを止めない）にしています。

そのため、審査の Lambda は **軽く** 作っています。

- boto3 を使わない（読み込みに時間がかかる・ほかのサービスを呼ばない）
- NG ワードは **環境変数** から読む（DynamoDB に置くと、そのたびに読みに行くことになる）
- メモリを 512 MB にする（CPU も増える）

CloudWatch Logs の `/aws/lambda/live-streaming-chat-review` で、1 件ごとの処理時間（`elapsedMs`）を確かめましょう。最初の 1 件（**コールドスタート**）の `REPORT` 行の `Init Duration` も見てください。

> [!NOTE]
> コールドスタートで 200 ミリ秒を超えると、そのメッセージは **審査なしで通って** しまいます（`fallbackResult: ALLOW` のため）。審査を確実にしたいときの工夫は 09 章で扱います。

### NG ワードを変える

```bash
python chat_admin.py ngwords show
python chat_admin.py ngwords set ばか,あほ,へたくそ,ぽんこつ
```

Lambda の環境変数を書き換えるので、数秒で反映されます。

> [!WARNING]
> `ngwords set` は、CDK の外で設定を変えます。次に `cdk deploy` すると、`cdk.json` の `ngReplaceWords` の値に **戻ります**。ずっと使う NG ワードは `cdk.json` に書いてください。言葉の一覧で防げるのは、ごく一部です。本番では、通報の受付・人による見回り・AI による判定なども組み合わせます。

## 4. モデレーターの操作

まず、モデレーター用のトークンを作ります。

```bash
python chat_admin.py token
```

表示されたトークンを、`http://localhost:8000/moderator.html` の **トークン** に貼り付けて **接続** します。

| 操作 | moderator.html | chat_admin.py | 起きること |
|---|---|---|---|
| メッセージの削除 | **削除** ボタン | `delete <メッセージ ID>` | 全員に `aws:DELETE_MESSAGE` のイベントが届き、画面から消える |
| 切断 | **切断** ボタン | `kick <ユーザー ID>` | その人の WebSocket が切れる |
| 出入り禁止 | ― | `ban <ユーザー ID>` | 切断し、API が **1 日トークンを出さなくなる** |
| 出入り禁止を解く | ― | `unban <ユーザー ID>` | またトークンをもらえる |
| お知らせ | ― | `announce "あと 5 分で終わります"` | 全員に `announcement` のイベントが届く |

- 画面のボタンは **WebSocket**（モデレーターのトークンの権限）で、`chat_admin.py` は **サーバーの API**（`DeleteMessage`・`DisconnectUser`・`SendEvent`。自分の IAM の権限）で同じことをします。
- **切断（kick）だけでは、すぐ戻ってこられます**（新しいトークンを取ればよい）。戻ってこられないようにするには、**トークンを出す側（API）で止める** 必要があります。それが `ban` です。

### やってみよう

1. シークレットウィンドウの視聴者で、何かメッセージを送ります。
2. moderator.html で、そのメッセージの **削除** を押します → 視聴者の画面からも消えることを確かめます。
3. **切断** を押します → 視聴者の画面に「切断されました」と出ます。**参加** を押すと、また入れます。
4. ターミナルで出入り禁止にします（ユーザー ID は moderator.html の各行に表示されています）。

```bash
python chat_admin.py ban viewer-xxxxxxxxxxxxxxxx
```

視聴者が **参加** を押しても、「このチャットには参加できません」となることを確かめたら、解きます。

```bash
python chat_admin.py unban viewer-xxxxxxxxxxxxxxxx
```

## 5. チャットのログ

⑤ のログの設定で、部屋のメッセージとイベントは **CloudWatch Logs** の `/aws/vendedlogs/ivschat/live-streaming` に残ります（届くまで 10 秒ほどかかります）。

```bash
python chat_admin.py recent --minutes 10
```

```text
時刻                 種類     メッセージ ID     ユーザー ID              内容
2026-12-09T12:00:01  MESSAGE  AbCdEfGhIjKl     viewer-1a2b3c4d5e6f7a8b  こんにちは！
2026-12-09T12:00:30  EVENT                                              aws:DELETE_MESSAGE …
```

- ログに残るのは、**審査を通って配られた** メッセージ（書き換え後の内容）とイベントです。
- 通報があったときに **あとから確かめる**、出入り禁止にする人の **ユーザー ID を調べる** のに使います。

> [!CAUTION]
> チャットのログには、視聴者が書いた内容がそのまま残ります。個人情報が含まれることもあるので、**保存期間を決め**（この教材は 1 週間）、見られる人を IAM で絞りましょう。本番では、利用規約やプライバシーポリシーで、ログを残すことを知らせる必要があります。

---

## ✅ チェックリスト

- [ ] 視聴者とモデレーターのトークンの **権限のちがい** を説明できる
- [ ] 2 つのウィンドウでチャットができ、開発者ツールで WebSocket のやりとりを見た
- [ ] NG ワードの置き換えと、URL・電話番号の拒否を確かめた
- [ ] 審査の Lambda のログで `elapsedMs` と `Init Duration` を見た
- [ ] moderator.html で削除・切断をし、`chat_admin.py` で出入り禁止にして解いた
- [ ] `chat_admin.py recent` でチャットのログを見た

## 💡 考えてみよう

- 審査ハンドラーの `fallbackResult` を `DENY` にすると、どんな良いこと・困ることがあるでしょうか？
- 視聴者のトークンに `DELETE_MESSAGE` を付けてしまうと、何が起きるでしょうか？

<details>
<summary>解答例</summary>

- 良いこと：Lambda が遅れたりエラーになったりしても、**審査していないメッセージは配られない** ので、NG ワードが漏れません。困ること：Lambda に障害があると、**だれも何も話せなくなります**（チャット全体が止まる）。どちらを選ぶかは、「不適切な内容が少し漏れる」のと「チャットが止まる」のどちらが困るか、で決めます。子ども向けのサービスなら DENY、雑談中心なら ALLOW、などが考えられます。
- **すべての視聴者が、ほかの人のメッセージを消せる** ようになります（荒らしが、ほかの人の発言を次々に消す）。権限は、**必要な人に、必要なものだけ**（最小権限）付けるのが基本です。権限は、ブラウザではなく **トークンを作るサーバー側** で決めているので、ここを間違えないことが大切です。

</details>

[← 05 視聴ページと Timed Metadata](05-player-metadata.md) ｜ [目次](../README.md) ｜ [次へ：07 録画とアーカイブ →](07-recording-archive.md)

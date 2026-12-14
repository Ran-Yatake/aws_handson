# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 配信してみる →](04-first-stream.md)

## この章のゴール

- CDK のコード（`infra/lib/` の 2 つのファイル）の ①〜⑫ が、それぞれ何を作るのかを説明できる
- 設定値（`cdk.json`）を確かめて、`cdk deploy` でデプロイできる
- デプロイの出力を確かめ、`web/config.json` を作れる

---

## 1. 作るリソースの全体

![全体構成図](../images/architecture.svg)

この教材の CDK アプリには、スタックが 1 つ（`LiveStreamingStack`、東京）あります。コードは 2 つのファイルに分けています。

| ファイル | 中身 |
|---|---|
| `infra/lib/live-streaming-stack.ts` | S3・DynamoDB・IVS（チャンネル・録画・チャット）・Lambda・API・出力（①〜⑧・⑫） |
| `infra/lib/archive.ts` | 通知・MediaConvert・アーカイブ（⑨〜⑪） |

コードには、コメントで **①〜⑫** の番号を付けてあります。この章では、番号の順にコードを読んでいきます。エディタでファイルを開き、横に並べて読んでください。

| 番号 | 作るもの | ファイル | 使う章 |
|---|---|---|---|
| ① | S3 バケット（録画・MP4） | stack | 07 |
| ② | DynamoDB のテーブル（投票・応援・出入り禁止・アーカイブ） | stack | 05〜07 |
| ③ | IVS の録画の設定（S3 に自動で録画・サムネイル） | stack | 07 |
| ④ | IVS のチャンネルとストリームキー | stack | 04・05 |
| ⑤ | チャットのログの設定（CloudWatch Logs） | stack | 06 |
| ⑥ | メッセージ審査の Lambda と、チャットルーム | stack | 06 |
| ⑦ | API（HTTP API + Lambda） | stack | 05・06 |
| ⑧ | Timed Metadata の Lambda（DynamoDB Streams → PutMetadata） | stack | 05 |
| ⑨ | 配信開始の通知（EventBridge → SNS） | archive | 07 |
| ⑩ | MediaConvert のロールとジョブテンプレート | archive | 07 |
| ⑪ | アーカイブの Lambda と、EventBridge のルール | archive | 07 |
| ⑫ | 出力（次の章で使う値） | stack | 04〜 |

## 2. 設定値（cdk.json）

`infra/cdk.json` の `context` に、変えられる設定をまとめています。

| 名前 | 既定値 | 意味 |
|---|---|---|
| `region` | `ap-northeast-1` | デプロイするリージョン |
| `channelType` | `BASIC` | チャンネルの種類。`STANDARD` にすると複数の画質を作る（費用は上がる。09 章） |
| `latencyMode` | `LOW` | 低遅延（数秒）。`NORMAL` にすると遅延は大きくなるが安定しやすい |
| `notifyEmail` | `""`（空） | 配信開始・見逃し配信の完成を知らせるメールアドレス。空ならメールの購読は作らない |
| `ngReplaceWords` | `["ばか","あほ","へたくそ"]` | チャットで `＊` に置き換える言葉 |
| `initialPoints` | `3000` | 視聴者に最初に配る **架空の** ポイント |
| `metadataBatchSeconds` | `3` | 投票・応援をまとめる秒数（⑧） |
| `recordingReconnectWindowSeconds` | `30` | 配信が切れても、この秒数以内なら同じ録画につなぐ（③） |
| `maxArchiveMinutes` | `30` | これより長い録画は MP4 に変換しない（費用の上限。⑪） |

メールで通知を受け取りたい人は、`notifyEmail` に自分のメールアドレスを入れて保存してください（コマンドの `-c notifyEmail=you@example.com` でも指定できます）。

## 3. コードを読む（①〜④：保存先と、チャンネル）

`infra/lib/live-streaming-stack.ts` を開きます。

**① S3 バケット**：録画（`ivs/` の下）と、MediaConvert で作った MP4（`archives/` の下）を置きます。

- **公開しない**（`BLOCK_ALL`）。見逃し配信は、API が作る **署名付き URL** で見せます（07 章）。
- 録画の元（HLS の細かいファイル）は、**ライフサイクルルールで 7 日後に自動で削除** します。MP4 にしたものは残ります。
- `autoDeleteObjects: true` で、`cdk destroy` のときに中身ごと消せるようにしています（学習用）。

**② DynamoDB**：1 つのテーブルに、`pk`（種類）と `sk`（その中の並び）で、いろいろなデータを入れます。

| pk | sk | 中身 |
|---|---|---|
| `POLL` | `CURRENT` | いまの投票（質問・選択肢・数・状態） |
| `VOTE#<投票 ID>` | 視聴者 ID | だれが投票したか（1 人 1 票のため） |
| `WALLET` | 視聴者 ID | 架空のポイントの残り |
| `CHEER` | 時刻 + ID | 応援の 1 件 |
| `TOTAL` | `CHEERS` | 応援の合計 |
| `BAN` | 視聴者 ID | 出入り禁止 |
| `ARCHIVE` | 開始時刻 + セッション ID | 見逃し配信の状態 |

- `timeToLiveAttribute: 'expiresAt'`：投票・応援・財布は **1 日で自動で消える** ようにしています（アーカイブは 30 日）。
- `dynamoStream: NEW_IMAGE`：書き込みを **DynamoDB Streams** に流し、⑧ の Lambda が受け取ります。

**③ 録画の設定**（`CfnRecordingConfiguration`）：チャンネルに付けると、**配信が自動で S3 に録画** されます。録画そのものに IVS の料金はかからず、S3 の保存の費用だけです。

- `recordingReconnectWindowSeconds: 30`：OBS の回線が一瞬切れても、30 秒以内に戻れば **同じ録画** として続けます。その分、「録画が終わった」イベントは **配信を止めてから 30 秒ほど遅れて** 届きます（07 章）。
- `thumbnailConfiguration`：30 秒ごとに **サムネイル** を保存します（見逃し配信の一覧で使う）。

**④ チャンネルとストリームキー**

- `type: BASIC`・`latencyMode: LOW`：変換しない（いちばん安い）低遅延のチャンネルです。
- `authorized: false`：だれでも再生できます（学習用）。再生に署名を必須にする方法は 09 章で扱います。
- `insecureIngest: false`：暗号化した **RTMPS** だけを受け付けます。
- `containerFormat: 'TS'`：セグメントを **MPEG-TS** で作ります。MediaConvert が HLS を入力として読むために必要です（07 章）。
- `recordingConfigurationArn`：③ の録画の設定を付けます。
- `CfnStreamKey`：**ストリームキー**（配信用のパスワード）を作ります。チャンネルを作っただけではキーはできないので、別に作ります。

> [!IMPORTANT]
> ストリームキーの **値**（`attrValue`）は、CloudFormation の出力（Outputs）に **出していません**。出力は、コンソールで権限のある人ならだれでも見られ、ログや画面共有にも残りやすいからです。値は、04 章で `tools/stream_key.py` を使って、**必要なときだけ** 読みます。

## 4. コードを読む（⑤〜⑥：チャット）

**⑤ チャットのログ**：IVS Chat の **ログの設定**（`CfnLoggingConfiguration`）で、部屋のメッセージとイベントを **CloudWatch Logs** に残します。ロググループ名を `/aws/vendedlogs/` で始めているのは、AWS のサービスがログを書き込むときに使われる名前の形（vended logs）に合わせるためです。書き込みに必要な **リソースポリシー** は、ログの設定を作るときに自動で付きます（08 章で確認）。

**⑥ メッセージ審査（レビュー）の Lambda と、チャットルーム**

- `chat-review` の Lambda：部屋がメッセージを配る **前に** 呼ばれ、許可・書き換え・拒否を決めます（06 章）。IVS Chat は **200 ミリ秒** しか待たないので、メモリを 512 MB にして CPU を多めにしています。
- `CfnPermission`：**IVS Chat（`ivschat.amazonaws.com`）が、この Lambda を呼んでよい** という許可です。`sourceAccount` と `sourceArn` で、**自分のアカウントの部屋からだけ** に絞っています（混乱した代理問題 / confused deputy の対策）。
- `CfnRoom`：チャットルームです。
  - `maximumMessageLength: 200`：1 つのメッセージは 200 文字まで
  - `maximumMessageRatePerSecond: 10`：部屋全体で 1 秒に 10 メッセージまで（学習用に小さく）
  - `messageReviewHandler`：審査の Lambda と、**間に合わなかったときの扱い**（`fallbackResult: 'ALLOW'`）
- `room.addResourceDependency(reviewPermission)`：**許可ができてから部屋を作る** という順番の指定です。逆になると、部屋を作るときに「Lambda を呼べない」というエラーになることがあります。

## 5. コードを読む（⑦〜⑧：API と Timed Metadata）

**⑦ API**（HTTP API + Lambda `api`）

| メソッド | パス | すること | 章 |
|---|---|---|---|
| POST | `/api/chat/token` | チャットに入るためのトークンを作る | 06 |
| GET | `/api/wallet` | 架空のポイントの残りを見る | 05 |
| POST | `/api/cheers` | 応援する（ポイントを減らし、応援を記録） | 05 |
| POST | `/api/votes` | 投票する（1 人 1 票） | 05 |
| GET | `/api/archives` | 見逃し配信の一覧（署名付き URL つき） | 07 |
| GET | `/api/health` | 動作確認 | 03 |

- Lambda に付ける権限は、テーブルの読み書き・バケットの読み取り・**この部屋のトークンを作る権限（`ivschat:CreateChatToken`）だけ** です。
- `throttle: { rateLimit: 20, burstLimit: 40 }`：**認証なしの API** なので、ステージ全体で呼ばれすぎを抑えています。

> [!WARNING]
> **学習用の簡略化**：この API には **認証がありません**。視聴者 ID はブラウザが作るランダムな文字列で、だれでも名乗れます。そのため、ポイントの不正な増やし方を完全には防げません（ポイントが架空なのはそのためでもあります）。本番では、Cognito などでログインさせ、トークンの中のユーザー ID を使ってください（09 章、姉妹教材の [認証付きのサーバーレス・チームボード](../../serverless-auth-app/README.md)）。CORS も学習用に `*`（どこからでも）にしています。

**⑧ Timed Metadata の Lambda**（`metadata`）：

- DynamoDB Streams から、投票（`POLL`）と応援（`CHEER`）の書き込みだけを受け取ります（`filters`）。
- `maxBatchingWindow: 3 秒`：書き込みを **最大 3 秒ためてから、まとめて 1 回** 起動します。100 人が同時に応援しても、PutMetadata は 3 秒に 1 回ほどで済みます。
- `parallelizationFactor: 1`：同時に動くのは 1 つだけにして、順番を守り、呼びすぎを防ぎます。
- `maxRecordAge: 1 分`：古い応援を、あとからまとめて流しても意味がないので捨てます。
- 権限は、**このチャンネルへの `ivs:PutMetadata` だけ** です。

PutMetadata は、**1 チャンネルにつき 1 秒に 5 回まで**、**1 回 1 KB まで** という制限があります。くわしくは 05 章で扱います。

## 6. コードを読む（⑨〜⑪：通知とアーカイブ）

`infra/lib/archive.ts` を開きます。

**⑨ 配信開始の通知**：IVS は、配信が始まった・終わったなどを **EventBridge** に知らせます（`IVS Stream State Change`）。このルールは、`event_name` が `Stream Start` のものだけを拾い、**Lambda を使わずに** SNS へ送ります。メールの文面は、**入力トランスフォーマー**（`RuleTargetInput.fromText`）で、イベントの時刻などを埋め込んで作ります。

**⑩ MediaConvert**：

- **ロール**：MediaConvert のジョブが、S3 の `ivs/` を **読み**、`archives/` に **書く** ための IAM ロールです。
- **ジョブテンプレート**（`CfnJobTemplate`）：「HLS を、H.264 の映像 + AAC の音声の **MP4 1 本** にする」という出力の設定を、名前を付けて保存したものです。Lambda はテンプレートの名前を知っていればよく、細かい設定をコードに書かずに済みます。

**⑪ アーカイブの Lambda と、2 つのルール**

- `live-streaming-recording-end`：IVS の `IVS Recording State Change` のうち **`Recording End`**（録画が終わった）を拾い、`archive` の Lambda を起動します。
- `live-streaming-mediaconvert-job`：MediaConvert の `MediaConvert Job State Change` のうち、**COMPLETE / ERROR** で、ユーザーメタデータの `project` が `live-streaming` のもの（この教材のジョブ）だけを拾います。
- `iam:PassRole`：Lambda が MediaConvert に「⑩ のロールを使って」と渡すための権限です。渡す先を **MediaConvert だけ** に限っています（`iam:PassedToService` の条件）。

## 7. コードを読む（⑫：出力）

| 出力 | 使い道 |
|---|---|
| `ApiUrl` | 視聴ページから呼ぶ API の URL |
| `ChannelArn` / `StreamKeyArn` | ストリームキーを探す・作り直す（04 章） |
| `IngestServer` | OBS の「サーバー」に入れる `rtmps://…:443/app/` |
| `PlaybackUrl` | 再生 URL（`.m3u8`） |
| `RoomArn` / `ChatEndpoint` / `ChatLogGroup` | チャット（06 章） |
| `ReviewFunctionName` | NG ワードを変える（06 章） |
| `TableName` / `BucketName` / `TopicArn` / `JobTemplateName` | 投票・アーカイブ・通知（05・07 章） |

もう一度書きますが、**ストリームキーの値は出力にありません**。

> [!NOTE]
> Lambda のログは、CDK で **`/aws/lambda/live-streaming-xxx`** という名前のロググループを先に作り、**保存期間 1 週間**・`cdk destroy` で削除、にしています（コードの `logGroupFor`）。Lambda に任せて自動で作らせると、`cdk destroy` のあとにロググループが残ってしまうためです。

## 8. デプロイする

`infra` フォルダで、まず CloudFormation のテンプレートが作れることを確かめます。

```bash
npx cdk synth -q
```

エラーが出なければ、デプロイします。

```bash
npx cdk deploy
```

IAM の変更を確認する表示が出たら、内容を読んで `y` を押します。数分で終わります。最後に、次のような **出力（Outputs）** が表示されます（値は人によってちがいます）。

```text
Outputs:
LiveStreamingStack.ApiUrl = https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/
LiveStreamingStack.ChannelArn = arn:aws:ivs:ap-northeast-1:xxxxxxxxxxxx:channel/xxxxxxxxxxxx
LiveStreamingStack.IngestServer = rtmps://xxxxxxxxxxxx.global-contribute.live-video.net:443/app/
LiveStreamingStack.PlaybackUrl = https://xxxxxxxxxxxx.ap-northeast-1.playback.live-video.net/api/video/v1/ap-northeast-1.xxxxxxxxxxxx.channel.xxxxxxxxxxxx.m3u8
...
```

`notifyEmail` を入れた人には、**AWS Notifications** から購読の確認のメールが届きます。メールの **Confirm subscription** を押してください（押さないと通知は届きません。迷惑メールに入ることがあります）。

## 9. 出力を確かめ、視聴ページの設定を作る

`tools` フォルダで（venv を有効にして）、出力を確かめます。

```bash
cd ../tools
python stack_outputs.py
python stack_outputs.py --web
```

`--web` を付けると、視聴ページの設定ファイル `web/config.json`（API の URL・再生 URL・チャットの接続先）ができます。**ストリームキーは入りません**。このファイルは `.gitignore` に入れてあります。

API が動いているか確かめます（URL は自分の `ApiUrl` に置き換え）。

```bash
curl https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/api/health
```

`{"ok": true, ...}` のように返れば OK です。

## 10. コンソールで確かめる

AWS マネジメントコンソール（東京リージョン）で、次を開いてみましょう。

- **Amazon IVS** → **低レイテンシーストリーミング** → **チャンネル** → `live-streaming-channel`（取り込みサーバー・再生 URL・録画の設定）
- **Amazon IVS** → **チャット** → **ルーム** → `live-streaming-room`（メッセージレビューハンドラー・ログの設定）
- **MediaConvert** → **ジョブテンプレート** → `live-streaming-archive-mp4`
- **Amazon EventBridge** → **ルール** → `live-streaming-` で始まる 3 つのルール

> [!TIP]
> コンソールのメニュー名や画面は、時期によって変わることがあります。見つからないときは、上の検索欄でサービス名を検索してください。

> [!NOTE]
> チャンネルとチャットルームは、**作っておくだけなら費用はかかりません**。費用がかかるのは、配信している時間・視聴された時間・送られたメッセージの数などです（README の「費用について」）。

---

## ✅ チェックリスト

- [ ] ①〜⑫ のそれぞれが何を作るかを説明できる
- [ ] ストリームキーの値を出力に出していない理由を説明できる
- [ ] `npx cdk deploy` が成功し、出力が表示された
- [ ] `python stack_outputs.py --web` で `web/config.json` ができた
- [ ] `/api/health` が応答した
- [ ] コンソールで、チャンネル・チャットルーム・ジョブテンプレートを確認できた

## 💡 考えてみよう

- ⑥ の `CfnPermission` で `sourceArn` を付けないと、どんな心配があるでしょうか？
- ⑧ で `maxBatchingWindow` を 0 にすると、何が起きるでしょうか？

<details>
<summary>解答例</summary>

- `principal: ivschat.amazonaws.com` だけだと、「IVS Chat というサービスからの呼び出し」なら **ほかのアカウントの部屋** からでも、この Lambda を審査ハンドラーとして使えてしまう可能性があります（自分の Lambda が、知らない人の部屋のために動き、費用もこちらにかかる）。`sourceAccount` と `sourceArn` で「自分のアカウントの、自分の部屋から」に絞るのが基本です。これを **混乱した代理問題（confused deputy）** の対策と呼びます。
- 書き込みのたびにすぐ Lambda が起動するようになり、応援が多いと PutMetadata を **1 秒に何回も** 呼ぶことになります。1 チャンネル 1 秒 5 回の上限を超えると、`ThrottlingException` で失敗し、再試行が増えてさらに混みます。「ためてから、まとめて送る」ことで、上限を守りつつ、Lambda の起動回数（費用）も減らせます。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 配信してみる →](04-first-stream.md)

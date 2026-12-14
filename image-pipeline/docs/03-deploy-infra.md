# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 署名付き URL →](04-presigned-upload.md)

## この章のゴール

- CDK のコード（`infra/lib/` の 2 つのファイル）の ①〜⑪ が、それぞれ何を作るのかを説明できる
- 管理者のメールアドレスを設定して、`cdk deploy` でデプロイできる
- SNS のメールの購読を確認し、デプロイの出力を確かめられる

---

## 1. 作るリソースの全体

![全体構成図](../images/architecture.svg)

この教材の CDK アプリには、スタックが 1 つ（`ImagePipelineStack`、東京）あります。コードは 2 つのファイルに分けています。

| ファイル | 中身 |
|---|---|
| `infra/lib/image-pipeline-stack.ts` | S3・DynamoDB・Lambda・SNS / SQS・API・EventBridge（①〜⑤・⑩・⑪） |
| `infra/lib/workflow.ts` | Step Functions のワークフロー（⑥〜⑨） |

コードには、コメントで **①〜⑪** の番号を付けてあります。この章では、番号の順にコードを読んでいきます。エディタでファイルを開き、横に並べて読んでください。⑥〜⑨ のワークフローは、05〜07 章でくわしく読みます。

| 番号 | 作るもの | ファイル | 使う章 |
|---|---|---|---|
| ① | S3 バケット（EventBridge への通知・CORS） | stack | 04・05 |
| ② | DynamoDB のテーブル（状態・新着フィード・設定） | stack | 04〜07 |
| ③ | Pillow のレイヤーと、サムネイルの Lambda | stack | 05・07 |
| ④ | SNS トピック・SQS（+ DLQ）・新着フィードの Lambda・メールの購読 | stack | 06・07 |
| ⑤ | API（HTTP API + Lambda） | stack | 04 |
| ⑥ | ワークフロー：準備・二重起動の防止・ルールの読み込み | workflow | 05・07 |
| ⑦ | ワークフロー：並列の解析（サムネイル・Rekognition 2 種）と Retry | workflow | 05〜07 |
| ⑧ | ワークフロー：判定（Choice）と人の確認を待つ（コールバック） | workflow | 06 |
| ⑨ | ワークフロー：失敗したときの後始末（Catch と補償処理） | workflow | 07 |
| ⑩ | EventBridge のルール（+ 起動できなかったイベントの DLQ） | stack | 05 |
| ⑪ | 出力（次の章で使う値） | stack | 04〜 |

## 2. 設定値（cdk.json）

変えることのある値は、`infra/cdk.json` の `context` にまとめてあります。

| キー | 値 | 意味 |
|---|---|---|
| `region` | `ap-northeast-1` | スタックのリージョン |
| `adminEmail` | `""`（空） | **確認待ち・失敗のメールを受け取るアドレス**。空ならメールの通知を作らない |
| `maxUploadMB` | `5` | アップロードできるファイルの大きさの上限（MB）。Rekognition が S3 の画像を読める上限も 5 MB |
| `maxPixels` | `25000000` | サムネイルを作る画像の画素数（幅 × 高さ）の上限 |
| `reviewTimeoutMinutes` | `60` | 人の確認を待つ時間の上限（分）。06 章で短くする |
| `defaultReviewThreshold` / `defaultRejectThreshold` | `50` / `90` | 不適切なラベルの確信度が、これ以上なら確認待ち / 自動で非公開 |
| `defaultReviewLabels` | `["Text"]` | このラベル（写っているもの）が付いたら確認待ち |
| `pillowLayerDir` | `../layers/pillow` | 02 章で作った Pillow のレイヤーのフォルダ |

管理者のメールを受け取りたい場合は、`adminEmail` に自分のメールアドレスを入れます。

```json
"adminEmail": "<自分のメールアドレス>",
```

> [!NOTE]
> 判定のしきい値とラベルは、デプロイしたあと `tools/rules.py` で **DynamoDB の設定を書き換えて** 変えることもできます（06 章）。`cdk.json` の値は「DynamoDB に設定がないときの既定値」です。

## 3. コードを読む

### ① S3 バケット

元の画像（`uploads/`）と、サムネイル（`thumbnails/`）を 1 つのバケットに置きます。

| 設定 | 値 | 意味 |
|---|---|---|
| `blockPublicAccess` | `BLOCK_ALL` | **公開しない**。画像を見せるときは、API が短い時間だけ有効な **署名付き URL** を作る |
| `eventBridgeEnabled` | `true` | ★ バケットのイベント（オブジェクトの作成など）を **EventBridge に送る**（05 章） |
| `cors` | POST・GET、すべてのオリジン | ブラウザから **直接** アップロードするために必要（04 章） |
| `autoDeleteObjects` | `true` | `cdk destroy` のとき、中身ごと消す（学習用） |

> [!WARNING]
> CORS の `allowedOrigins` を `*`（どこからでも）にしているのは学習用です。署名付き URL がなければアップロードできないので、すぐに危険になるわけではありませんが、本番では **自分のサイトのドメインだけ** を指定します。

### ② DynamoDB のテーブル

`image-pipeline-images` に、次の 3 種類の項目を入れます（パーティションキー `pk`・ソートキー `sk`）。

| 項目 | `pk` | `sk` | 中身 |
|---|---|---|---|
| 画像 | `IMG#<画像 ID>` | `META` | タイトル・投稿者・**状態**・ラベル・判定の結果・タスクトークンなど |
| 新着フィード | `FEED` | `<公開日時>#<画像 ID>` | 新着ギャラリーに表示するもの（新しい順に読める） |
| 設定 | `CONFIG` | `moderation` / `feed` | 判定ルール・新着フィードの停止スイッチ（06・07 章） |

`timeToLiveAttribute: 'expiresAt'` で **TTL（有効期限）** を有効にしています。アップロードされなかった項目（1 日）と、古い新着フィード（7 日）を DynamoDB が自動で消します。

### ③ Pillow のレイヤーと、サムネイルの Lambda

- 02 章で作った `layers/pillow/` を、`lambda.LayerVersion` で **レイヤー** にします。フォルダがなければ、`cdk synth` が手順を示すエラーで止まります。
- サムネイルの Lambda（`image-pipeline-thumbnail`）は、**arm64**（Graviton）で動かします。レイヤーの Pillow も arm64 用です。
- 画像の展開はメモリを使うので、`memorySize: 1024`（MB）にしています。Lambda はメモリを増やすと CPU も増えます。
- 権限は、`uploads/*` を **読む** ことと、`thumbnails/*` に **書く** ことだけです。

### ④ SNS・SQS・新着フィードの Lambda

| リソース | 名前 | 役割 |
|---|---|---|
| SNS トピック | `image-pipeline-events` | ワークフローが「公開した」「確認待ち」「失敗」を流す |
| SQS キュー | `image-pipeline-feed` | 「公開した」だけを受け取る（**フィルターポリシー**） |
| SQS キュー（DLQ） | `image-pipeline-feed-dlq` | 3 回受け取っても処理できなかったメッセージの行き先 |
| Lambda | `image-pipeline-feed` | キューから受け取り、新着フィードの項目を書く |
| メールの購読 | （`adminEmail` があるとき） | 「確認待ち」「失敗」だけを受け取る |

SNS のメッセージには `type` という **メッセージ属性** を付けています。購読ごとの **フィルターポリシー** で、「SQS には `PUBLISHED` だけ」「メールには `REVIEW_REQUESTED` と `FAILED` だけ」と振り分けます（07 章）。

### ⑤ API

HTTP API（`image-pipeline-api`）と、その本体の Lambda（`image-pipeline-api`）です。

| ルート | 説明 |
|---|---|
| `POST /api/uploads` | 署名付き URL（POST ポリシー）を発行し、「アップロード待ち」の項目を作る |
| `GET /api/images/{imageId}` | 画像の状態を返す（画面が 2 秒ごとに呼ぶ） |
| `GET /api/feed` | 新着フィードを返す |
| `GET /api/health` | 動作確認 |

- `corsPreflight`：手元の画面（`http://localhost:8000`）から呼べるように、CORS を設定します。
- ステージに **スロットリング**（1 秒あたり 10 回・瞬間的に 20 回まで）を付けています。認証なしの API なので、呼ばれすぎを抑えるためです。
- API の Lambda には、`uploads/*` に **書く** 権限を付けています。署名付き URL は「**この Lambda の権限で** アップロードしてよい」という許可証なので、Lambda 自身に書く権限がないと、URL を作れても S3 が断ります。

### ⑥〜⑨ Step Functions のワークフロー（`lib/workflow.ts`）

画像 1 枚ごとの処理の流れです。くわしくは 05〜07 章で読みます。ここでは、ステートマシンの設定だけを確認します。

| 設定 | 値 | 意味 |
|---|---|---|
| `stateMachineType` | `STANDARD` | **標準ワークフロー**。人の確認を長く待てる（最大 1 年）。05 章で Express と比べる |
| `queryLanguage` | `JSONATA` | 状態の入出力を **JSONata** で書く（05 章で理由を説明） |
| `definitionBody` | `DefinitionBody.fromChainable(...)` | CDK の L2 で組み立てた状態のつながりを、定義（ASL）に変換する |
| `timeout` | 確認待ちの上限 + 30 分 | 実行全体の上限 |

### ⑩ EventBridge のルール

`image-pipeline-uploaded` というルールで、次の **イベントパターン** に合うイベントだけをワークフローに渡します（05 章）。

```json
{
  "source": ["aws.s3"],
  "detail-type": ["Object Created"],
  "detail": {
    "bucket": { "name": ["<このバケット>"] },
    "object": { "key": [{ "prefix": "uploads/" }] }
  }
}
```

`thumbnails/` にサムネイルを書いても、`uploads/` で始まらないので起動しません（**無限ループの防止**）。

ターゲット（ステートマシン）には、**再試行**（3 回まで・1 時間まで）と **DLQ**（`image-pipeline-events-dlq`）を設定しています。ワークフローを起動できなかったイベント（権限のミスなど）は、この DLQ に入ります。

### ⑪ 出力

デプロイが終わると、次の章で使う値が表示されます。`tools/` のスクリプトは、これらを CloudFormation から自動で読み込みます（`stack_outputs.py`）。

## 4. デプロイする

`infra` フォルダで、まずテンプレートを作れるか確認します。

```bash
cd infra
npx cdk synth -q
```

> [!TIP]
> `Pillow のレイヤーが見つかりません` と表示されたら、02 章の 6 節（`python build_layer.py`）を先に実行してください。

エラーが出なければ、デプロイします。

```bash
npx cdk deploy
```

IAM やセキュリティの変更の確認が表示されたら、内容を見て `y` を入力します。

> [!NOTE]
> デプロイには **3〜5 分ほど** かかります。待っている間に、04 章の「1. なぜ S3 に直接アップロードするのか」を読んでおきましょう。

成功すると、次のような出力が表示されます（値は人によって違います）。

```text
Outputs:
ImagePipelineStack.ApiUrl = https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/
ImagePipelineStack.BucketName = imagepipelinestack-imagebucketxxxxxxxx-xxxxxxxxxxxx
ImagePipelineStack.EventsDlqUrl = https://sqs.ap-northeast-1.amazonaws.com/xxxxxxxxxxxx/image-pipeline-events-dlq
ImagePipelineStack.FeedDlqUrl = https://sqs.ap-northeast-1.amazonaws.com/xxxxxxxxxxxx/image-pipeline-feed-dlq
ImagePipelineStack.FeedQueueUrl = https://sqs.ap-northeast-1.amazonaws.com/xxxxxxxxxxxx/image-pipeline-feed
ImagePipelineStack.StateMachineArn = arn:aws:states:ap-northeast-1:xxxxxxxxxxxx:stateMachine:image-pipeline-workflow
ImagePipelineStack.TableName = image-pipeline-images
ImagePipelineStack.TopicArn = arn:aws:sns:ap-northeast-1:xxxxxxxxxxxx:image-pipeline-events
```

`tools` フォルダからも確認できます（venv を有効にしてから）。

```bash
cd ../tools
python stack_outputs.py
```

## 5. メールの購読を確認する（adminEmail を入れた場合）

`adminEmail` を入れてデプロイすると、そのアドレスに **AWS Notification - Subscription Confirmation** という件名のメールが届きます。本文の **Confirm subscription** のリンクを開くと、購読が有効になります。

> [!IMPORTANT]
> 確認のリンクを開かないと、確認待ち・失敗のメールは **届きません**。メールが見つからないときは、迷惑メールのフォルダも確認してください。
> コンソールの **Amazon SNS** → **サブスクリプション** で、状態が **確認済み** になっていれば OK です（「確認保留中」のままなら、リンクを開いていません）。

## 6. 画面の設定ファイルを書き出す

画面（`web/`）が API の URL を知るための設定ファイルを作ります。

```bash
python stack_outputs.py --web
```

`web/config.json` に `apiUrl` が書き出されます。04 章で画面を開くときに使います。

## 7. コンソールで確認する

AWS マネジメントコンソールで、リージョンが **東京** になっていることを確認してから、次を見てみましょう。

- **S3** → バケット `imagepipelinestack-imagebucket...` → **プロパティ** タブ → **Amazon EventBridge** の欄が **オン**
- **Step Functions** → **ステートマシン** → `image-pipeline-workflow`（タイプが **標準**）
- **EventBridge** → **ルール** → `image-pipeline-uploaded`（イベントパターンとターゲット）
- **DynamoDB** → **テーブル** → `image-pipeline-images`（**追加の設定** タブで TTL が有効）
- **SNS** → **トピック** → `image-pipeline-events` → **サブスクリプション**（SQS と、メール）
- **SQS** → `image-pipeline-feed`（**デッドレターキュー** タブに `image-pipeline-feed-dlq`）
- **Lambda** → `image-pipeline-thumbnail` → **レイヤー** に `image-pipeline-pillow`

> [!TIP]
> コンソールのメニュー名や画面は、時期によって変わることがあります。見つからないときは、上の検索欄でサービス名を検索してください。

---

## ✅ チェックリスト

- [ ] ①〜⑪ のそれぞれが何を作るかを説明できる
- [ ] `npx cdk deploy` が成功し、出力が表示された
- [ ] （メールを使う場合）SNS のメールの購読が **確認済み** になった
- [ ] `python stack_outputs.py --web` で `web/config.json` ができた
- [ ] コンソールで、バケットの EventBridge・ステートマシン・ルール・キューを確認できた

## 💡 考えてみよう

- EventBridge のルールで `uploads/` の **prefix** を指定しないと、どんなことが起きるでしょうか？
- API の Lambda に `uploads/*` への書き込みの権限を付けないと、署名付き URL はどうなるでしょうか？

<details>
<summary>解答例</summary>

- サムネイルの Lambda が `thumbnails/` に書いたときにも「オブジェクトができた」イベントが出るので、ワークフローがまた起動します。この教材では、`thumbnails/xxx.jpg` から取り出した画像 ID の項目がないので最初の状態で止まりますが、設計によっては「サムネイルのサムネイル」を作り続ける **無限ループ** になり、費用がふくらみます。S3 に書く処理を S3 のイベントで起動するときは、**読む場所と書く場所を分ける** のが基本です。
- URL（署名）自体は作れますが、署名は「この Lambda の権限で、このキーに書いてよい」という意味なので、実際にアップロードしたときに S3 が権限を確かめて **403（AccessDenied）** で断ります。署名付き URL は、**作った人の権限を超えることはできません**。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 署名付き URL →](04-presigned-upload.md)

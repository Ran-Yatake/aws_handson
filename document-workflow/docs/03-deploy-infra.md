# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 読み取りと信頼度 →](04-read-documents.md)

## この章のゴール

- `infra/` の CDK のコードを、番号（①〜⑫）ごとに読んで説明できる
- 設定（送信元のメールアドレス・確認者の合言葉など）を決めて、スタックをデプロイできる
- SES の確認のメールでアドレスを検証できる
- 画面（`web/`）を開き、1 件申請して「承認」まで流れることを確かめる

---

## 1. ファイルの構成

| ファイル | 中身 |
|---|---|
| `infra/bin/app.ts` | `cdk.json` の設定を読み、スタックを組み立てる |
| `infra/lib/document-workflow-stack.ts` | S3・DynamoDB・Lambda・SES・API・EventBridge（①〜⑤・⑩〜⑫） |
| `infra/lib/workflow.ts` | Step Functions のワークフロー（⑥〜⑨、JSONata で記述） |
| `infra/cdk.json` | 設定値（`context`） |
| `lambda/` | Lambda のコード（Python 3.12。`common/` は共通のレイヤー） |

## 2. 設定を決める

`infra/cdk.json` の `context` を開きます。

```json
"context": {
  "region": "ap-northeast-1",
  "modelId": "jp.anthropic.claude-haiku-5-5",
  "modelAdditionalFields": { "thinking": { "type": "disabled" } },
  "senderEmail": "",
  "reviewerEmail": "",
  "createEmailIdentities": true,
  "reviewerKey": "",
  "maxUploadMB": 3,
  "reviewTimeoutMinutes": 120,
  "retentionDays": 30,
  "reviewPageUrl": "http://localhost:8000/review.html"
}
```

| 設定 | 意味 | この教材でのおすすめ |
|---|---|---|
| `senderEmail` | 通知メールの送信元（SES で検証する）。空ならメールを送らない | 自分のメールアドレス |
| `reviewerEmail` | 確認者のメールアドレス。空なら `senderEmail` と同じ | 空のまま |
| `createEmailIdentities` | SES のメールアドレスの ID を CDK で作るか | `true`（すでに SES で検証済みのアドレスなら `false`） |
| `reviewerKey` | 確認者の API の **合言葉** | 推測されにくい文字列（下を参照） |
| `maxUploadMB` | アップロードできる大きさの上限（MB） | 3 |
| `reviewTimeoutMinutes` | 人の確認を待つ時間の上限（分）。過ぎると自動で差し戻し | 120 |
| `retentionDays` | S3 の書類と読み取り結果を残す日数 | 30 |
| `modelId` / `modelAdditionalFields` | 方式 B のモデルと、追加の設定（思考モードをオフ） | そのまま |

合言葉は、次のコマンドで作ると簡単です。

```bash
python -c "import secrets; print(secrets.token_urlsafe(16))"
```

出てきた文字列を `reviewerKey` に、自分のメールアドレスを `senderEmail` に書いて保存します。

> [!CAUTION]
> `cdk.json` に書いた合言葉は、**ファイルを共有すると一緒に漏れます**。GitHub などに `cdk.json` を公開しないでください。授業で画面を映すときも注意してください。合言葉は Lambda の環境変数にも入るので、AWS のコンソールを見られる人には読めます（学習用の簡略化。01 章の WARNING）。

> [!TIP]
> ファイルを書き換えずに、`npx cdk deploy -c senderEmail=you@example.com -c reviewerKey=...` のように、コマンドで渡すこともできます。ただし `tools/` のスクリプトは `cdk.json` の値（または環境変数 `REVIEWER_KEY`）を読むので、この教材ではファイルに書く方法を使います。

## 3. コードを読む（①〜⑫）

`infra/lib/document-workflow-stack.ts` と `infra/lib/workflow.ts` を開き、コメントの番号と見比べながら読みましょう。

### ① S3 バケット

書類の原本（`uploads/`）と、読み取り結果の JSON（`extracted/`）を入れます。

- `blockPublicAccess: BLOCK_ALL`：公開しません。確認画面で書類を見せるときは、**数分だけ使える署名付き URL** を発行します。
- `enforceSSL`・`encryption: S3_MANAGED`：通信と保存の両方を暗号化します（07 章）。
- `eventBridgeEnabled: true`：オブジェクトができたら、**EventBridge にイベントを送ります**（⑪ で使う）。
- `lifecycleRules`：`uploads/` と `extracted/` を `retentionDays` 日後に自動で消します。**本番の経費の書類は、法令や規程で決められた期間（年単位）残す** 必要があります（07 章）。
- `removalPolicy: DESTROY` + `autoDeleteObjects: true`：学習用に、`cdk destroy` で中身ごと消します。

### ② DynamoDB のテーブル

申請・明細・監査ログ・二重提出のキーを、**1 つのテーブル** に入れます（キーの設計は 07 章）。

- `pk`（パーティションキー）と `sk`（ソートキー）の 2 つのキーを持ちます。
- `timeToLiveAttribute: 'expiresAt'`：アップロードされなかった申請を自動で消します。
- 索引（GSI）`byStatus`：確認者の画面で「確認待ちの一覧」を出すために、`status` と `updatedAt` で引けるようにします。

![DynamoDB の項目](../images/data-model.svg)

### ③ 共通のレイヤーと、読み取りの Lambda 2 つ

- **共通のレイヤー**（`lambda/common/python/`）：規程のルール（`expense_rules.py`）と、OCR の結果から項目を取り出す部品（`doc_fields.py`）。validate・api の Lambda と、手元の `tools/try_rules.py` が **同じコード** を使います。
- **方式 A：`ocr` の Lambda**：Textract の `AnalyzeDocument`（TABLES・LAYOUT）を呼びます。Textract は **呼び出した Lambda の権限で** S3 の書類を読むので、Lambda に `uploads/*` の読み取りの権限を付けています。
- **方式 B：`extract` の Lambda**：Bedrock の `InvokeModel` で Claude に書類を渡します。IAM の権限は **推論プロファイル** と、振り分け先の各リージョンの **元のモデル**（`foundation-model/...`）の **両方** に必要です。生成 AI の応答には数秒〜数十秒かかることがあるので、タイムアウトを 90 秒にしています。

すべての Lambda は **arm64・Python 3.12** で、**保存期間 1 週間のロググループ**（`/aws/lambda/document-workflow-*`）を明示的に作っています（`cdk destroy` で一緒に消えます）。

### ④ 検証の Lambda（validate）

2 つの方式の結果をまとめ、**項目の信頼度** を決め（04 章）、**規程のルール** と **二重提出** をチェックして、行き先（`decision`）を返します（05 章）。

### ⑤ SES のメールアドレスの ID

`senderEmail` があり、`createEmailIdentities` が `true` のときだけ、`ses.EmailIdentity` を作ります。**デプロイすると、そのアドレスに確認のメールが届きます**。`reviewerEmail` が別のアドレスなら、それも作ります。

### ⑥〜⑨ Step Functions のワークフロー

`lib/workflow.ts` で、`ClaimWorkflow` というまとまり（コンストラクト）にしています。

![ワークフローの全体](../images/workflow.svg)

| 番号 | 状態 | 何をするか | 詳しく |
|---|---|---|---|
| ⑥ | `Prepare`・`ClaimDocument` | イベントから値を取り出し、**条件付き書き込み** で `WAITING_UPLOAD` → `PROCESSING` にする（2 回目の起動は `AlreadyHandled` で終わる） | この章 |
| ⑦ | `ReadDocument`（Parallel）・`Validate` | 2 つの方式で **同時に** 読み、検証する | 04・05 章 |
| ⑧ | `RequestReview` 〜 `WaitForReview` | 人の確認を **タスクトークン** で待つ | 06 章 |
| ⑨ | `Approve`・`ReturnClaim`・`Mail…`・`MarkFailed` | 状態を書き、メールで知らせ、監査ログを残す。失敗したら後始末 | 07 章 |

ワークフローは **標準ワークフロー**（人の確認を最大で数時間待つため）で、**JSONata** で書いています。JSONata・変数（`assign`）・SDK 統合の基本は、姉妹教材の [画像投稿アプリの非同期処理パイプライン](../../image-pipeline/docs/05-eventbridge-stepfunctions.md) の 05 章で詳しく説明しています。

### ⑩ API（申請者と確認者）

`api` の Lambda 1 つで、次の API を受け持ちます（HTTP API。1 秒 10 回・瞬間 20 回のスロットリング付き）。

| メソッドとパス | だれが使う | 何をするか |
|---|---|---|
| `POST /api/claims` | 申請者 | 申請を作り、S3 にアップロードするための **署名付き URL（POST ポリシー）** を返す |
| `GET /api/claims/{claimId}` | 申請者 | 状態・読み取った値・理由を返す（タスクトークンは返さない） |
| `GET /api/review/claims` | 確認者 | 状態ごとの一覧（GSI を使う） |
| `GET /api/review/claims/{claimId}` | 確認者 | 書類の署名付き URL・OCR の行・監査ログを含む詳細 |
| `POST /api/review/claims/{claimId}/check` | 確認者 | 直した値で、ルールをもう一度チェックする（保存しない） |
| `POST /api/review/claims/{claimId}/decision` | 確認者 | 承認 / 差し戻しを記録し、`SendTaskSuccess` でワークフローを再開する |
| `GET /api/health` | だれでも | 動作確認 |

`/api/review/` で始まる API は、ヘッダー `x-reviewer-key` が合言葉と一致しないと `401` を返します。`stateMachine.grantTaskResponse(apiFn)` で、この Lambda に **`SendTaskSuccess` などを呼ぶ権限** を付けています。

### ⑪ EventBridge のルール

S3 の **Object Created** イベントのうち、**このバケットの `uploads/` で始まるもの** だけでワークフローを起動します。`extracted/` に読み取り結果を書いてもワークフローが起動しないのは、この条件のおかげです（無限ループの防止）。ワークフローを起動できなかったイベントは、**DLQ（SQS）** に入ります。

### ⑫ 出力

次の章で使う値（API の URL・バケット名・テーブル名など）を出力します。`tools/stack_outputs.py` が、この値を CloudFormation から読みます。

## 4. デプロイする

`infra` フォルダで、まず **合成（synth）** して、エラーがないことを確かめます。

```bash
cd infra
npx cdk synth -q
```

`reviewerKey` が空だと、次の警告が出ます。合言葉を設定してから進みましょう。

```text
WARNING reviewerKey が空です。確認者の API（承認 / 差し戻し）を、URL を知っている人ならだれでも呼べます。03 章の手順で合言葉を設定してください。 (Construct Annotations)
   DocumentWorkflowStack
```

問題がなければデプロイします。IAM の変更の確認で `Do you wish to deploy these changes (y/n)?` と聞かれたら `y` を入力します。数分かかります。

```bash
npx cdk deploy
```

終わると、出力が表示されます。

```text
Outputs:
DocumentWorkflowStack.ApiUrl = https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/
DocumentWorkflowStack.BucketName = documentworkflowstack-documentbucket...
DocumentWorkflowStack.ModelId = jp.anthropic.claude-haiku-5-5
DocumentWorkflowStack.ReviewerKeyRequired = yes
DocumentWorkflowStack.SenderEmail = you@example.com
DocumentWorkflowStack.StateMachineArn = arn:aws:states:ap-northeast-1:xxxxxxxxxxxx:stateMachine:document-workflow-workflow
DocumentWorkflowStack.TableName = document-workflow-claims
...
```

## 5. SES のアドレスを検証する

`senderEmail` を設定した場合は、**「Amazon Web Services – Email Address Verification Request」** という件名のメールが届きます（迷惑メールのフォルダも確認してください）。本文のリンクを開くと、検証済みになります。

コンソールの **Amazon SES** → **ID（Identities）** で、アドレスの状態が **検証済み（Verified）** になっていることを確かめます。`python check_services.py` の ③ でも確認できます。

> [!WARNING]
> **検証するまで、メールは送れません**（`MessageRejected` になる）。ただし、この教材のワークフローはメールの失敗で止まらず、監査ログに `NOTIFY_FAILED` を残して先へ進みます（07 章）。
> すでに SES で検証済みのアドレスを使うと、`cdk deploy` が「すでにある」というエラーで失敗することがあります。その場合は `createEmailIdentities` を `false` にしてデプロイし直してください（09 章）。

## 6. 画面を開く

`tools` フォルダ（venv を有効化）で、画面用の設定ファイル `web/config.json` を書き出します。

```bash
cd ../tools
python stack_outputs.py --web
```

別のターミナルで `web` フォルダに移動し、簡易的な Web サーバーを起動します。

```bash
cd web
python -m http.server 8000
```

ブラウザで `http://localhost:8000/` を開きます（「まめ経費 ― 経費精算の申請」の画面）。

> [!NOTE]
> `web/` は CloudFront には置かず、自分の PC から開きます。API と S3 の CORS は、学習用に「どこからでも（`*`）」にしています。本番では、自分のサイトのドメインだけにします。

## 7. 1 件申請してみる

画面で、次のように入力して **申請する** を押します。

| 項目 | 入力 |
|---|---|
| 申請者 | 星野 まめ子（そのまま） |
| 結果を受け取るメール | 5 節で検証したアドレス |
| 費用の種類 | 書籍・資料代 |
| 目的 | チームで読む入門書 |
| 書類 | `tools/samples/00_practice_receipt.png` |

右の「自分の申請」に、状態が **読み取り・検証中** → **承認** と変わっていけば成功です（数十秒かかります）。メールも届きます。

> [!TIP]
> スクリプトでも同じことができます。`python submit.py samples/00_practice_receipt.png --category books --purpose "チームで読む入門書"` を実行すると、状態の移り変わりを表示しながら待ちます。

> [!NOTE]
> **同じファイルを 2 回申請すると、2 回目は「二重提出」で自動で差し戻されます**（05 章でわざと試します）。画面とスクリプトの両方で試すときは、2 回目が差し戻しになるのが正しい動きです。

---

## ✅ チェックリスト

- [ ] `cdk.json` に `senderEmail` と `reviewerKey` を設定した（メールを使わない場合は `reviewerKey` だけ）
- [ ] ①〜⑫ が、それぞれ何を作っているかを説明できる
- [ ] `npx cdk deploy` が成功し、出力が表示された
- [ ] SES のアドレスが検証済みになった（メールを使う場合）
- [ ] `web/config.json` を書き出し、`http://localhost:8000/` で画面が開いた
- [ ] `00_practice_receipt.png` を申請して「承認」になった

## 💡 考えてみよう

- ⑪ の EventBridge のルールから `uploads/` の条件を外すと、何が起きるでしょうか？
- ③ の Bedrock の権限で、推論プロファイルだけでなく元のモデル（`foundation-model/...`）にも権限が必要なのはなぜでしょうか？

<details>
<summary>解答例</summary>

- Lambda が `extracted/` に読み取り結果の JSON を書くたびに Object Created のイベントが出て、ワークフローが起動してしまいます。そのワークフローは、`extracted/...` から申請 ID を取り出せずに失敗するか、条件付き書き込みで `AlreadyHandled` になるだけですが、無駄な実行と費用が増えます。書いたものが、また処理のきっかけになる「無限ループ」は、イベント駆動のシステムでよくある失敗です。
- 推論プロファイルは、リクエストを実際に処理するリージョン（`jp.` なら東京か大阪）を選んで、そのリージョンの元のモデルを呼び出します。IAM は「プロファイルを使ってよいか」と「振り分け先のモデルを呼んでよいか」の両方を確認するので、両方に権限が必要です。リージョンは前もって決まらないので、元のモデルの ARN のリージョンの部分は `*` にしています。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 読み取りと信頼度 →](04-read-documents.md)

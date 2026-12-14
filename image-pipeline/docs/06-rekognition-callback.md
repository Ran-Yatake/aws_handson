# 06 Rekognition で判定し、人の確認を待とう

[← 05 EventBridge と Step Functions](05-eventbridge-stepfunctions.md) ｜ [目次](../README.md) ｜ [次へ：07 失敗に強くする →](07-resilience.md)

## この章のゴール

- Rekognition の **DetectModerationLabels** と **DetectLabels** の違いを説明できる
- Lambda を書かずに AWS の API を呼ぶ **SDK 統合** の書き方を読める
- **Choice** の分かれ道と、判定ルール（しきい値・要確認ラベル）を説明できる
- **コールバック（`.waitForTaskToken`）** で人の確認を待ち、承認 / 却下・**タイムアウト** を体験する

---

## 1. Rekognition の 2 つの API

**Amazon Rekognition** は、画像や動画を分析する AI のサービスです。この教材では、画像 1 枚ずつを分析する 2 つの API を使います。

| API | 何が分かるか | 返ってくるもの（例） |
|---|---|---|
| **DetectModerationLabels** | **不適切なコンテンツ**（暴力・露出・薬物など）が写っていないか | `ModerationLabels: [{Name, ParentName, Confidence, TaxonomyLevel}]`。何もなければ空 |
| **DetectLabels** | 写っている **もの・場面** の名前（自動タグ付け） | `Labels: [{Name: "Mountain", Confidence: 98.1, ...}, {Name: "Sky", ...}]` |

- **Confidence（確信度）** は 0〜100 の数で、「どれくらい自信があるか」を表します。**確率や正解率ではありません**。
- `MinConfidence` で、それより低いラベルを返さないようにできます（この教材では判定は 40、ラベルは 70）。
- 画像は S3 のオブジェクトを直接指定できます（`Image.S3Object`）。**S3 の画像は 5 MB まで**、形式は **JPEG と PNG** です。04 章の上限を 5 MB にしたのはこのためです。

> [!NOTE]
> 2026 年 4 月 30 日から、Rekognition の **Streaming Video** と **Bulk Image Analysis**（S3 の画像を一括で判定する機能）は、**新しいお客様には提供されなくなりました**。この教材で使う **DetectModerationLabels と DetectLabels（画像 1 枚ずつの API）は対象外** で、引き続き使えます。たくさんの画像をまとめて判定したいときは、この教材のように **1 枚ずつの API をワークフローから呼ぶ** 方法が、AWS の案内でも代わりの方法として紹介されています。

> [!IMPORTANT]
> AI の判定は **完全ではありません**。問題のない画像を「疑わしい」としたり（誤検知）、問題のある画像を見逃したりします。だからこそ、**自動で決めきれないものは人が確認する**（Human-in-the-loop）しくみが大切です。

## 2. SDK 統合：Lambda を書かずに API を呼ぶ

05 章の ⑦ の 2 本目と 3 本目の枝は、Lambda を使わず、Step Functions から **Rekognition の API を直接** 呼んでいます。`infra/lib/workflow.ts` の `DetectModerationLabels` を見てみましょう。

```typescript
const detectModeration = tasks.CallAwsService.jsonata(this, 'DetectModerationLabels', {
  service: 'rekognition',
  action: 'detectModerationLabels',
  parameters: { Image: { S3Object: { Bucket: '{% $bucket %}', Name: '{% $key %}' } }, MinConfidence: 40 },
  iamResources: ['*'],
  additionalIamStatements: [readUploads],   // s3:GetObject（uploads/*）
  outputs: `{% {
    'labels': [$states.result.ModerationLabels.{ 'name': Name, 'parent': ParentName, 'confidence': $round(Confidence, 1) }],
    'max': $round($max([0, $states.result.ModerationLabels.Confidence]), 1)
  } %}`,
});
```

- `CallAwsService` は **AWS SDK 統合** です。ASL では `"Resource": "arn:aws:states:::aws-sdk:rekognition:detectModerationLabels"` になり、200 以上のサービスの API を呼べます。
- `parameters` は、**API の引数をそのまま**（先頭が大文字の名前で）書きます。
- Rekognition は、**呼び出した側（ステートマシン）の権限で** S3 の画像を読みます。そのため、ステートマシンのロールに `s3:GetObject` を足しています（`additionalIamStatements`）。
- `outputs` で、結果を **使いやすい形に整えて** 返しています。`max` は「いちばん高い確信度」で、ラベルがなければ `0` です（`[0, ...]` の中の最大）。

### Lambda を書く場合と比べる

| | SDK 統合（この教材の Rekognition・DynamoDB・S3・SNS） | Lambda（この教材のサムネイル） |
|---|---|---|
| 書くもの | ASL（CDK）の数行 | 関数のコード・ロール・ロググループ |
| 費用 | 状態遷移の数だけ（Lambda の費用なし） | Lambda の実行時間 + 状態遷移 |
| コールドスタート | なし | あり |
| できること | API を 1 回呼んで、結果を JSONata で整える | 何でも書ける（画像の加工など） |

> [!TIP]
> 「API を 1 回呼ぶだけ」の Lambda は、SDK 統合に置き換えられることが多いです。Pillow で画像を加工するような **計算が必要な処理だけ** を Lambda にすると、コードも費用も小さくなります。

## 3. 判定：Choice の 3 つの分かれ道

![判定の分かれ道](../images/moderation-decision.svg)

Parallel のあと、`Evaluate`（Pass）で **要確認ラベルに当てはまるもの** を数え、`Decide`（Choice）で 3 つに分かれます。

```typescript
const evaluate = sfn.Pass.jsonata(this, 'Evaluate', {
  assign: { reviewHits: '{% [$labels[$ in $rules.reviewLabels]] %}' },  // 例: ["Text"]
});

const decide = sfn.Choice.jsonata(this, 'Decide')
  .when(sfn.Condition.jsonata('{% $moderation.max >= $rules.rejectThreshold %}'), autoReject)
  .when(sfn.Condition.jsonata('{% $moderation.max >= $rules.reviewThreshold or $count($reviewHits) > 0 %}'), requestReview)
  .otherwise(publish);
```

| 順番 | 条件（既定値） | 行き先 | 結果 |
|---|---|---|---|
| 1 | 不適切なラベルの確信度が **90 以上** | `AutoReject` → `Reject` | **非公開**（自動） |
| 2 | 確信度が **50 以上**、または **要確認ラベル**（`Text`）がある | `RequestReview` → … → `WaitForReview` | **確認待ち** |
| 3 | それ以外 | `Publish` | **公開** |

Choice は **上から順に** 条件を調べ、最初に合ったものに進みます。順番を入れ替えると結果が変わることに注意しましょう。

### 「文字が写っている画像」を確認待ちにする理由

図形で描いたサンプル画像には、不適切なラベルはまず付きません。そこでこの教材では、DetectLabels の **`Text`（文字）** を「要確認ラベル」にしています。実際のサービスでも、**写真に写り込んだ電話番号・住所・名札** など、個人の情報が含まれるかもしれない画像を人が確認することがあります。

### 判定ルールは DynamoDB から読む

`LoadRules`（⑥）は、実行のたびに DynamoDB の `CONFIG / moderation` を読みます。項目がなければ `cdk.json` の既定値を使います。**デプロイし直さずに** ルールを変えられます。

```bash
python rules.py show
```

```text
CONFIG / moderation はありません → cdk.json の既定値で判定します。
```

## 4. 確認待ちにしてみる

`tools` フォルダで、大きな文字の看板の画像を投稿します。

```bash
python scenarios.py review
```

```text
=== review ===
[1] 署名付き URL をもらう: sign_text.png（21,338 バイト, image/png, testMode=none）
    imageId=1765266000000-aa11bb22  key=uploads/1765266000000-aa11bb22.png  有効期限=300 秒
[2] S3 に直接アップロードする（POST ポリシー）
    → 204（成功）
[3] 状態が変わるのを待つ（ポーリング）
    0.2 秒  WAITING_UPLOAD
    1.5 秒  PROCESSING
    5.8 秒  PENDING_REVIEW  labels=Text,... reason=moderation max=0, hits=Text
  → 人の確認待ちです。python review.py list で確認できます。
```

画面の「自分の投稿」でも、**確認待ち**（オレンジ）になります。確認待ちの画像は、サムネイルを **画面に出しません**（公開前なので）。

> [!NOTE]
> Rekognition の結果は、モデルの更新などで変わることがあります。`PUBLISHED`（公開）になってしまった場合は、表示された `labels` を見て、その中の 1 つを要確認ラベルにしてから、もう一度試してください。
> `python rules.py set --review-labels Text,<表示されたラベル>`

`adminEmail` を設定した人には、**「[image-pipeline] 確認待ちの画像があります」** というメールが届きます。

Step Functions のコンソールで実行を開くと、`WaitForReview` が **青（実行中）** のまま止まっています。

## 5. コールバック：タスクトークンで「待つ」

![コールバック（.waitForTaskToken）](../images/callback-token.svg)

`WaitForReview` は、次のように書かれています。

```typescript
const waitForReview = tasks.CallAwsService.jsonata(this, 'WaitForReview', {
  service: 'dynamodb',
  action: 'updateItem',
  integrationPattern: sfn.IntegrationPattern.WAIT_FOR_TASK_TOKEN,   // ★ .waitForTaskToken
  parameters: {
    ...
    UpdateExpression: 'SET reviewToken = :token, reviewRequestedAt = :now',
    ExpressionAttributeValues: { ':token': { S: '{% $states.context.Task.Token %}' }, ... },
  },
  taskTimeout: sfn.Timeout.duration(Duration.minutes(props.reviewTimeoutMinutes)),
  assign: { decision: '{% $states.result.decision %}', ... },
});
```

1. Step Functions は、この状態に入るときに **タスクトークン**（この「待ち」を表す長い文字列）を作り、`$states.context.Task.Token` に入れます。
2. DynamoDB の `updateItem` で、トークンを画像の項目（`reviewToken`）に **保存** します。API の呼び出し自体はすぐ終わりますが、`.waitForTaskToken` なので、ワークフローは **ここで止まって待ちます**。
3. 管理者が承認 / 却下すると、`review.py` が DynamoDB からトークンを読み、**`SendTaskSuccess`** にトークンと結果（`{"decision": "approve"}` など）を渡します。
4. Step Functions は、そのトークンの「待ち」を終わらせ、結果を `$states.result` として次に進みます。

> [!NOTE]
> 待っている間、標準ワークフローは **費用がかかりません**（状態遷移の数で課金されるため）。Lambda を動かし続けて待つのとは大きく違います。

> [!WARNING]
> **タスクトークンを持っている人は、だれでもワークフローを先に進められます**。この教材では、トークンを DynamoDB にだけ置き、API（`GET /api/images/...`）では **絶対に返さない** ようにしています（`lambda/api/app.py`）。メールにもトークンは入れていません。メールにボタンを付けて承認させる場合は、トークンを直接書かず、認証付きの画面を経由させるのが安全です。

### 承認してみる

```bash
python review.py list
```

```text
- 1765266000000-aa11bb22  「お店の看板」 by aoi  [待機中（承認できます）]
    理由: moderation max=0, hits=Text
    ラベル: Text, ...
    サムネイル（10 分有効）: https://...
```

サムネイルの URL を開いて画像を確かめてから、承認します。

```bash
python review.py approve 1765266000000-aa11bb22 --comment "文字は店名だけ"
```

画面の「自分の投稿」が **確認待ち → 公開** に変わり、新着ギャラリーにも出てきます。Step Functions の実行を開くと、`WaitForReview` → `ReviewDecision` → `Publish` → `NotifyPublished` と進んでいます。

### 却下してみる

もう一度 `python scenarios.py review` で投稿し、今度は却下します。

```bash
python review.py list
python review.py reject <画像 ID> --comment "電話番号が写っている"
```

画面では **非公開**（紫）になり、理由に `rejected by admin: 電話番号が写っている` が表示されます。

## 6. タイムアウト：だれも確認しなかったら

管理者が忙しくて確認しないこともあります。`taskTimeout`（既定 60 分）を過ぎると、`WaitForReview` は **`States.Timeout`** というエラーになります。この教材では、これを Catch して **非公開にする**（安全側に倒す）ようにしています。

```typescript
waitForReview.addCatch(reviewTimedOut, { errors: ['States.Timeout'] });   // → Reject（非公開）
```

60 分待つのは長いので、**3 分** にして試しましょう。`infra` フォルダで、次を実行します。

```bash
cd ../infra
npx cdk deploy -c reviewTimeoutMinutes=3
```

ステートマシンの定義だけが変わります（1 分ほど）。終わったら `tools` に戻って投稿し、**何もせずに 3 分待ちます**。

```bash
cd ../tools
python scenarios.py review
```

3 分後、画面が **確認待ち → 非公開** に変わり、理由が `review timeout (3 min)` になります。実行履歴には `TaskTimedOut` のイベントが記録されています。

> [!IMPORTANT]
> 試し終わったら、**元に戻して** デプロイしておきましょう（`-c` を付けずに `npx cdk deploy`）。`-c` で渡した値は、そのデプロイのときだけ使われます。
> なお、時間切れのあとで `review.py approve` を実行すると、`TaskTimedOut` で断られます（トークンはもう使えません）。

> [!TIP]
> 「時間切れなら公開する」ようにすることもできます。どちらに倒すかは、**間違えたときにどちらが困るか** で決めます。不適切な画像が公開されるほうが困るサービスなら、この教材のように非公開に倒します。

## 7. ルールを変えて試す（しきい値の実験）

`rules.py` で、判定のルールを変えてみましょう。**デプロイは不要** です。

```bash
python rules.py set --review-threshold 0
python upload.py samples/landscape.jpg --title "しきい値 0 の風景"
```

不適切なラベルがなくても `max` は `0` なので、`0 >= 0` で **すべての画像が確認待ち** になります。試したら、確認待ちの画像を承認 / 却下してから、ルールを元に戻します。

```bash
python rules.py reset
```

> [!NOTE]
> 実際の判定のしきい値は、**誤検知（問題ないのに確認待ち）** と **見逃し（問題があるのに公開）** のバランスで決めます。しきい値を下げると見逃しは減りますが、管理者の確認の仕事が増えます。

---

## ✅ チェックリスト

- [ ] DetectModerationLabels と DetectLabels の違いを説明できる
- [ ] SDK 統合と Lambda を比べて、使い分けを説明できる
- [ ] `scenarios.py review` で確認待ちにし、`review.py` で承認・却下した
- [ ] タスクトークンを API で返さない理由を説明できる
- [ ] `reviewTimeoutMinutes=3` でタイムアウトを体験し、元に戻した
- [ ] `rules.py` でルールを変えて試し、`reset` で戻した

## 💡 考えてみよう

- Choice の 1 番目（自動で非公開）と 2 番目（確認待ち）の順番を入れ替えると、どんな困ったことが起きるでしょうか？
- `WaitForReview` で、トークンを DynamoDB に保存する代わりに、**SQS にトークンを送る**（`sqs:sendMessage.waitForTaskToken`）方法もあります。どんな場面で向いているでしょうか？

<details>
<summary>解答例</summary>

- 確信度が 95 のような **明らかに不適切な画像** も、2 番目の条件（50 以上）に先に当てはまって、確認待ちになってしまいます。管理者の仕事が増え、不適切な画像を見る負担も増えます。Choice は上から順に調べるので、**より厳しい条件を先に** 書きます。
- 確認の作業を、**別のシステムやワーカーが順番に取り出して処理する** 場面に向いています（例：管理者用の別のアプリがキューから 1 件ずつ取り出す、外部の審査の会社に渡す）。キューなら、確認する側が増えても取り合いにならず、1 件ずつ確実に渡せます。この教材は「画面やスクリプトから画像 ID で探して承認する」ので、画像の項目と一緒に DynamoDB に保存する方法にしました。

</details>

[← 05 EventBridge と Step Functions](05-eventbridge-stepfunctions.md) ｜ [目次](../README.md) ｜ [次へ：07 失敗に強くする →](07-resilience.md)

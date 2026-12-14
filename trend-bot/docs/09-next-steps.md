# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

## 発展課題

難しさの目安：★ かんたん ／ ★★ ふつう ／ ★★★ チャレンジ

### ★ データソースを追加する（RSS）

collector は、Hacker News のほかに **RSS / Atom フィード** にも対応しています。`infra/sources.json` に追加して、もう一度デプロイしてみましょう。

```json
[
  { "type": "hackernews", "name": "hackernews", "lang": "en", "limit": 30 },
  { "type": "rss", "name": "my-news", "lang": "ja", "url": "https://example.com/feed.xml", "limit": 20 }
]
```

```bash
cd infra
npx cdk deploy
```

> [!IMPORTANT]
> フィードを追加する前に、そのサイトの **利用規約** で、プログラムによる取得が許可されているかを確認してください。収集の間隔を短くしすぎないことも大切なマナーです。

トレンドページで選べるように、`dashboard/index.html` の `<select name="source">` に `<option value="my-news">…</option>` を追加するのも忘れずに。

### ★ 収集の時間帯を変える

`cdk.json` の `collectEveryMinutes` を変えるだけでなく、`trend-bot-stack.ts` の `ScheduleExpression.rate(...)` を `ScheduleExpression.cron({ ..., timeZone: TimeZone.ASIA_TOKYO })` に変えて、「平日の 9 時〜18 時だけ収集する」ようにしてみましょう（04 章の 💡 を参考に）。

### ★★ ネガティブな投稿が急増したら通知する

「直近 15 分間のネガティブな投稿が 10 件を超えたら、メールで知らせる」しくみを作ってみましょう。

- ヒント 1：**Amazon SNS** のトピックを作り、自分のメールアドレスをサブスクライブする
- ヒント 2：analyzer の中で、保存した件数のうち `NEGATIVE` の件数を数え、**CloudWatch のカスタムメトリクス** として送る
- ヒント 3：そのメトリクスに **CloudWatch アラーム** を設定し、通知先を SNS にする

### ★★ 言語を自動で判定する

今は `sources.json` の `lang` で言語を決めています。Comprehend の **DetectDominantLanguage**（バッチ版は `BatchDetectDominantLanguage`）を使って、投稿ごとに言語を判定してから分析するように analyzer を改造してみましょう。

### ★★ エンティティ（人名・組織名など）を抽出する

Comprehend の **BatchDetectEntities** を追加で呼び、`entities` という項目に保存してみましょう。インデックスのマッピングに `entities`（keyword）を追加し、「よく話題になる会社名ランキング」を作れます。

> [!NOTE]
> Comprehend は呼び出す API の数だけ料金がかかります。機能を増やすときは、料金も確認しましょう。

### ★★★ OpenSearch へのアクセスを IAM ロールで行う

今は、Lambda も `admin` のパスワードで OpenSearch にログインしています。本番では、**最小権限** の考え方から、次のようにします。

1. Lambda の **IAM ロール** を、OpenSearch の **ロールマッピング** に登録する
2. Lambda からは、パスワードではなく **SigV4 署名** でアクセスする
3. analyzer には「書き込みだけ」、api には「読み取りだけ」の権限を与える

### ★★★ 構成を発展させる

| アイデア | 使うサービス |
|---|---|
| Lambda の代わりに、マネージドなパイプラインで OpenSearch に取り込む | **Amazon OpenSearch Ingestion** |
| サーバーの台数を気にせずに使う | **Amazon OpenSearch Serverless** |
| 生データを長期間、安く保存して SQL で分析する | **Amazon Data Firehose** → **S3** → **Athena** |
| トレンドページを Web に公開して、ログインした人だけが見られるようにする | **S3** + **CloudFront** + **Cognito** |

---

## トラブルシューティング

> [!TIP]
> 困ったときは、**データの流れの上流から順番に** 確認しましょう。
> Scheduler → collector → Kinesis → analyzer → OpenSearch → api → トレンドページ

### デプロイ・ログイン

| 症状 | 原因と対処 |
|---|---|
| `cdk deploy` が 20 分以上止まっているように見える | OpenSearch のドメインの作成には時間がかかります。CloudFormation の **イベント** タブで、`CREATE_IN_PROGRESS` のまま進んでいれば正常です。最大 30 分ほど待ちましょう |
| `cdk deploy` が OpenSearch のところで失敗する | イベントタブのエラーメッセージを確認します。アカウントで初めて OpenSearch を使う場合、サービスにリンクされたロールの作成で失敗することがあります。その場合は、少し待ってからもう一度デプロイします |
| Dashboards にログインできない | ユーザー名は `admin` です。パスワードは、`get-secret-value` の結果の `"password"` の値 **だけ** を（`"` を含めずに）入力します |
| Dashboards の URL を開くとエラーになる | URL の最後が `/_dashboards` になっているか確認します |

### データが表示されない

| 確認する場所 | 確認方法 | よくある原因 |
|---|---|---|
| ① Scheduler | EventBridge → スケジュール → `trend-bot-collect` が **有効** か | 無効になっている |
| ② collector | `aws logs tail /aws/lambda/trend-bot-collector` | データソースへの接続エラー（タイムアウト） |
| ③ Kinesis | データビューアーでレコードが見えるか（04 章） | collector か `post_samples.py` が失敗している |
| ④ analyzer | `aws logs tail /aws/lambda/trend-bot-analyzer` | 下の表を参照 |
| ⑤ OpenSearch | Dev Tools で `GET posts/_count` | 件数が 0 なら ④ を確認 |
| ⑥ トレンドページ | 期間・データソースの選択 | 期間が「直近 3 時間」で、古いデータが含まれていない |

### analyzer のエラー

| ログのメッセージ | 原因と対処 |
|---|---|
| `401` / `Unauthorized` | OpenSearch のパスワードが一致していません。シークレットを手で変更していないか確認します |
| `403` / `Forbidden` | OpenSearch の権限が足りません。FGAC の設定を変更していないか確認します |
| `AccessDeniedException`（comprehend） | Lambda のロールに Comprehend の権限がありません。`trend-bot-stack.ts` の ⑤ を確認して再デプロイします |
| `xx は分析対象外のため、分析せずに保存します` | `sources.json` の `lang` が、Comprehend が対応していない言語（またはつづり間違い）です。投稿は保存されますが、感情やキーフレーズは付きません。`lang` を確認します（対応言語は `en`、`ja`、`es`、`fr`、`de`、`ko`、`zh` など。analyzer の `SUPPORTED_LANGUAGES` を参照） |
| `TextSizeLimitExceededException` | 文章が長すぎます。analyzer は 4,500 バイトで切り詰めていますが、コードを変更した場合は確認します |
| `Task timed out` | 処理に時間がかかりすぎています。Lambda のタイムアウトを延ばすか、`batchSize` を小さくします |

> [!NOTE]
> analyzer がエラーになると、Kinesis のイベントソースは同じデータで **最大 3 回再試行** します。原因を直して再デプロイすれば、まだ Kinesis に残っているデータ（24 時間以内）から処理が再開されます。

### トレンドページ

| 症状 | 原因と対処 |
|---|---|
| `Failed to fetch` と表示される | `ApiUrl` が間違っているか、スタックが削除されています。URL の最後が `/trends` になっているか確認します |
| グラフが空のまま | API の URL をブラウザで直接開き、`"total"` が 0 でないか確認します。0 なら「データが表示されない」の表を上から確認します |
| `500` エラーになる | `aws logs tail /aws/lambda/trend-bot-api` でエラーを確認します |

---

## おつかれさまでした 🎉

この教材では、**データを集める → 流す → AI で分析する → 検索・集計する → 可視化する** という、データ分析基盤の一連の流れを体験しました。この流れは、SNS の分析だけでなく、問い合わせの分析、アプリのレビュー分析、ログの分析など、さまざまな場面で使われています。

> [!CAUTION]
> まだの場合は、必ず [08 後片付け](08-cleanup.md) を実施してください。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

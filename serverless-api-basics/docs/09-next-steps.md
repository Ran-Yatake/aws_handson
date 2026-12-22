# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

## この章のゴール

- そらいろクラブの掲示板 API を、本番に近づけるための発展の方向を知る
- うまく動かないときに、どこを見ればよいかがわかる

---

## 1. 発展課題

> [!NOTE]
> 発展課題で紹介するサービスや機能は、名前・画面・料金が変わることがあります（執筆時点の情報）。試す前に AWS の公式ドキュメントで確認し、**試したら必ず後片付け** をしましょう。

### 課題 1：認証を付ける（いちばん大事）

いまの API は、だれでも投稿・削除できます。**Amazon Cognito** のユーザープールで「先生だけがサインインして投稿・削除でき、保護者は一覧だけ見られる」ようにしてみましょう。HTTP API には、Cognito が発行した **JWT**（トークン）を確かめる **JWT オーソライザー** があり、ルートごとに「認証が必要か」を決められます。

応用編「[認証付きのチームボード](../../serverless-auth-app/README.md)」で、Cognito × API Gateway（JWT）× DynamoDB の構成を、サインアップ・MFA・権限の分け方まで含めて作ります。**この教材の次に、いちばんおすすめ** です。

### 課題 2：1 件だけ読む・書き換えるルートを足す

- `GET /notices/{noticeId}`：`get_item` で 1 件を読む（実行ロールの `GetItem` を使う）。なければ 404。
- `PUT /notices/{noticeId}`：`update_item` で書き換える（実行ロールに `dynamodb:UpdateItem` を **足す** 必要があります）。

ルートを足したら、`ROUTES` の辞書に関数を足し、CDK の ⑦ にもルートを足してみましょう。権限を足し忘れると、04 章と同じ `AccessDeniedException` になるはずです。

### 課題 3：Scan をやめて Query にする（GSI）

一覧を「新しい順に 20 件」「`category` ごとに新しい順」で読めるように、**グローバルセカンダリインデックス（GSI）** を作ってみましょう。

- 例：GSI `byCategory`（パーティションキー `category`・ソートキー `createdAt`）を作り、`query(IndexName="byCategory", KeyConditionExpression=Key("category").eq("持ち物"), ScanIndexForward=False, Limit=20)` で読む
- 実行ロールには `dynamodb:Query` と、**インデックスの ARN**（`…/table/sorairo-notices/index/*`）への許可が必要です
- `Limit` と `LastEvaluatedKey` で **ページ送り** にしてみましょう

### 課題 4：古いお知らせを自動で消す（TTL）

DynamoDB の **TTL（Time to Live）** を使うと、決めた時刻を過ぎた項目を **自動で削除** できます（削除の書き込みの料金はかかりません）。投稿のときに `expiresAt`（30 日後の UNIX 時刻の **数値**）を入れ、テーブルの TTL の属性に `expiresAt` を指定してみましょう。

### 課題 5：画面を S3（と CloudFront）で公開する

いまの画面は、自分の PC の `localhost:8000` で開いています。`web/index.html` を **S3** に置いて **CloudFront** で配信すれば、スマートフォンからも開けます（入門編「[S3 と CloudFront で静的サイトを世界に配信しよう](../../s3-cloudfront-site/README.md)」）。そのとき、CORS の **Access-Control-Allow-Origin** に、CloudFront の URL（`https://dxxxxxxxx.cloudfront.net`）を足す必要があります。CloudFront の `/notices` を API Gateway に転送すれば、**同じオリジン** になり、CORS 自体が要らなくなることも考えてみましょう（応用編「[認証付きのチームボード](../../serverless-auth-app/README.md)」の構成）。

### 課題 6：アクセスログとアラーム

- HTTP API のステージで **アクセスログ** をオンにし、CloudWatch Logs に「だれが・いつ・どのルートを・何のステータスで」呼んだかを残してみましょう。
- **CloudWatch アラーム** で、Lambda の **Errors** や **Throttles**、API Gateway の **5xx** が増えたら通知（SNS のメール）が届くようにしてみましょう（入門編「[CloudWatch で監視とアラートを始めよう](../../cloudwatch-monitoring/README.md)」）。
- **AWS X-Ray**（または CloudWatch Application Signals）で、API Gateway → Lambda → DynamoDB の **どこで時間がかかっているか** を見てみましょう。

### 課題 7：重い処理は非同期にする

「投稿されたら、保護者全員にメールを送る」ような **時間のかかる処理** を API の中で行うと、API Gateway の 30 秒を超えるおそれがあります。API の関数は **SQS にメッセージを入れてすぐ 201 を返し**、別の Lambda 関数が SQS から取り出して処理する形にしてみましょう（入門編「[SQS と SNS でシステムを疎結合にしよう](../../sqs-sns-decoupling/README.md)」）。**DynamoDB Streams** で「テーブルに書かれたら別の関数を動かす」方法もあります。

### 課題 8：Arm（Graviton）とメモリの調整

関数の **アーキテクチャ** を **arm64**（Graviton）に変えて、同じように動くか・Duration がどう変わるかを比べてみましょう（同じメモリなら、arm64 のほうが 1 ミリ秒あたりの料金が安いです。執筆時点）。**AWS Lambda Power Tuning** で、メモリと費用のちょうどよいところを探すのもおすすめです。

### 課題 9：SAM で書いてみる

**AWS SAM**（Serverless Application Model）は、サーバーレスの構成を短い YAML で書ける、CloudFormation の拡張です。`sam local invoke` で、**自分の PC で** 関数を動かすこともできます。07 章の CDK と同じ構成を SAM で書き、書きやすさを比べてみましょう。

### 課題 10：Lambda Web Functions を調べる

2026 年 10 月に登場した **Lambda Web Functions** は、Express や Hono などの **Node.js の Web サーバーを、そのまま** Lambda で動かせる新しい種類です（執筆時点）。1 つの実行環境で **複数のリクエストを同時に** 処理し、**HTTPS のエンドポイント** も Lambda が用意します。この教材のイベント関数 ＋ API Gateway の構成と比べて、**向いている場面・料金のしくみ・できること** の違いを表にしてみましょう。

### 課題 11：サーバーレス構成の選び方を考える

次の場面で、どの構成を選ぶか考えてみましょう。

| 場面 | 候補 |
|---|---|
| 1 日に数百回しか呼ばれない社内の API | API Gateway ＋ Lambda ＋ DynamoDB／Lambda 関数 URL |
| 1 日中、1 秒に数千回呼ばれ続ける API | ECS（Fargate）や EC2 ＋ ALB のほうが安いことも |
| 1 回に 2 時間かかる集計 | AWS Batch・ECS（Fargate）・Step Functions で分割 |
| 複雑な検索・集計・結合が多いデータ | Aurora（Serverless v2）や RDS（入門編「[EC2 と RDS で 2 層構成の Web アプリを作ろう](../../rds-two-tier/README.md)」） |

## 2. トラブルシューティング

| 症状 | よくある原因 | 確かめること・対処 |
|---|---|---|
| コードを直したのに動きが変わらない | **Deploy** を押していない | コードエディタの **Deploy** を押す。「未デプロイの変更」の表示がないか |
| テストで `Runtime.HandlerNotFound` | ハンドラの名前とファイル名・関数名が合っていない | ランタイム設定のハンドラが `lambda_function.lambda_handler`、ファイル名が `lambda_function.py` か |
| テストで `Task timed out after 3.00 seconds` | タイムアウトが短い／DynamoDB の返事を待っている | **一般設定** のタイムアウト（この教材では 10 秒）。04 章ならテーブル名・リージョンも確認 |
| `statusCode: 500` で `AccessDeniedException` | 実行ロールに権限がない／ARN の書き間違い | 04 章 6 節。`Resource` の ARN のアカウント ID・テーブル名・リージョン |
| `statusCode: 500` で `ResourceNotFoundException` | テーブル名の間違い・リージョンの違い | 環境変数 `TABLE_NAME`、テーブルが東京リージョンにあるか |
| API が `{"message":"Internal Server Error"}`（500） | 関数が例外で終わった（`KeyError` など）・タイムアウト | **CloudWatch Logs** のトレースバック。環境変数 `TABLE_NAME` があるか |
| API が `{"message":"Not Found"}`（404） | ルートがない・パスの書き間違い・ステージ名 | `/notices` のスペル、メソッド、`$default` 以外のステージなら URL に `/ステージ名` が必要 |
| API が `{"message":"Too Many Requests"}`（429） | ステージのスロットリング | 06 章で小さくした値を戻したか（レート 10・バースト 5） |
| 画面で「通信できませんでした（Failed to fetch）」 | **CORS**／URL の間違い | F12 のコンソール。画面のオリジン（`localhost` と `127.0.0.1` の違いも）が CORS の設定にあるか。URL が `https://` か |
| 画面を `file://` で開くと CORS エラー | オリジンが `null` になる | 06 章のとおり `python -m http.server 8000 --directory web` で開く |
| PowerShell で日本語が文字化けする | 本文の文字コード | 05 章のとおり `[Text.Encoding]::UTF8.GetBytes(...)` で送る |
| PowerShell の `curl` が思った動きをしない | Windows PowerShell 5.1 の別名 | `curl.exe` と打つ。または Invoke-RestMethod を使う |
| 予約済み同時実行数を保存できない | 新しいアカウントで同時実行数の上限が小さい | 06 章の CAUTION。読むだけにする |
| `cdk deploy` で `SSM parameter /cdk-bootstrap/... not found` | ブートストラップしていない | `npx cdk bootstrap` |
| `cdk deploy` で、名前がすでにある（AlreadyExists） | 前回の `serverless-api-basics-*` が残っている | 08 章の手順と `leftovers.py`。ロググループが残っていることが多い |
| 作ったはずの関数・テーブルが見えない | リージョンが違う | 右上のリージョンが **東京** か |
| 予算アラートが届いた | API を呼ばれ続けている／消し忘れ | 08 章の手順と `leftovers.py`。API Gateway のメトリクスでリクエスト数を見る |

---

## ✅ チェックリスト

- [ ] 発展課題から、次に挑戦したいものを 1 つ選んだ（おすすめは課題 1）
- [ ] 500 が返ったときに、まず見る場所（CloudWatch Logs）を言える
- [ ] 「API が 404」「画面で Failed to fetch」のときに確かめる順番を言える

## 💡 考えてみよう

- そらいろクラブの掲示板が好評で、あおば町の **50 の学童クラブ** で使うことになりました。この教材の構成のどこを変える必要があるでしょうか。

<details>
<summary>解答例</summary>

- 例：
  - **認証**：クラブごと・先生と保護者ごとに、見られるもの・できることを分ける（Cognito のグループ、JWT オーソライザー）
  - **データの設計**：パーティションキーを `clubId`、ソートキーを `createdAt#noticeId` のようにして、**クラブごとに新しい順** を **Query** で読む（Scan をやめる）
  - **入口の制限**：利用者ごとの制限が必要なら REST API の **使用量プラン**、悪いリクエストを止めるなら CloudFront ＋ **WAF**
  - **画面**：S3 ＋ CloudFront で配信し、独自ドメインと HTTPS（ACM）
  - **運用**：アクセスログ・アラーム・X-Ray、IaC（CDK）で開発用と本番用の環境を分ける
  - Lambda・API Gateway・DynamoDB は **自動でスケール** するので、サーバーの台数を考える必要はありません（ただし、同時実行数などの **上限** は確認し、必要なら引き上げを申請します）。

</details>

## 📝 SAA 試験のポイント

- サーバーレスの API の認証：**Cognito ユーザープール ＋ JWT オーソライザー**（HTTP API）／**Cognito オーソライザー**（REST API）、独自のロジックなら **Lambda オーソライザー**、AWS 内部からの呼び出しなら **IAM 認証**。
- **長い処理・重い処理は非同期**：API はすぐ返し、**SQS**・**SNS**・**EventBridge**・**Step Functions** でつなぐ（疎結合）。Lambda の **非同期呼び出し** は自動で再試行し、失敗したものは **DLQ / 失敗時の送信先** に送れる。
- DynamoDB：**GSI** で別の読み方、**TTL** で自動削除、**Streams** で変更をきっかけに処理、**DAX** でキャッシュ、**グローバルテーブル** で複数リージョン。
- 可視化：**CloudWatch Logs / メトリクス / アラーム**、**X-Ray** で分散トレース。
- 構成の選び方：**不定期・短い処理はサーバーレス**、**常に高負荷・長時間・OS の細かい設定が必要ならコンテナや EC2**。「運用の負担を最小に」はマネージド／サーバーレス。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

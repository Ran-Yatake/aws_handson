# 04 ヒント集

[← 03 設計する](03-design.md) ｜ [目次](../README.md) ｜ [次へ：05 作って確かめる →](05-build-and-verify.md)

## この章のゴール

- 必要な分野の、必要な段階だけを開いて、設計を前に進めた
- 開いたヒントを、設計書の「使ったヒント」に書いた

---

> [!IMPORTANT]
> **全部を順番に読む章ではありません**。困った分野だけを開いてください。まず 15 分考え、ヒント 1 から順に開きます。ヒント 2 と 3 は、開くごとに 1 点引きます（全部で 10 点まで）。「入門編の章」のリンクは、いつ見ても減点しません。

## 1. Web 画面の配信

<details>
<summary>ヒント 1：方向</summary>

HTML と JavaScript のファイルは、だれが見ても同じ中身です。**毎回プログラムで作る必要があるか** を考えてください。発売直後に同じファイルを何千回も配るとき、API と同じ場所から配ると何が困るでしょうか。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

**Amazon S3** に置き、**Amazon CloudFront** で配る形が定番です。EC2 やコンテナから配ることもできますが、画面を配る仕事が API の処理能力を奪います。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- S3 バケットは非公開のまま、CloudFront の **OAC** からだけ読ませる
- `http://` は `https://` にリダイレクトする
- `/api/*` のビヘイビアを API に向けると、画面と API が同じドメインになり、**CORS の設定がいらない**
- API のビヘイビアは **キャッシュしない**（古い空席を見せない）。`POST`・`DELETE` も通す設定にする
- オリジンが API Gateway のときは、`Host` ヘッダーをそのまま送らない（オリジンリクエストポリシー **AllViewerExceptHostHeader**）

</details>

入門編の章：[CloudFront + OAC](../../s3-cloudfront-site/docs/04-cloudfront-oac.md) ・ [キャッシュ](../../s3-cloudfront-site/docs/05-cache.md) ・ [CORS](../../serverless-api-basics/docs/06-cors-throttling.md)

## 2. API を動かす場所

<details>
<summary>ヒント 1：方向</summary>

N1 をもう一度読んでください。忙しいのは、月に数回、5 分ずつです。**忙しくない時間に、何が動いていて、いくらかかるか** を、案ごとに書いてみましょう。発売日時は、前もって分かっています。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

大きく 2 つの方向があります。**API Gateway + AWS Lambda**（使った分だけ）と、**ALB + Amazon ECS（Fargate）** または **EC2 Auto Scaling**（置いた時間だけ）です。どちらでも要件を満たせます。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- Lambda：同時実行数 ＝ 毎秒のリクエスト数 × 1 回の秒数。毎秒 100 で 0.1 秒なら 10。**アカウントの上限**（新しいアカウントは小さいことがある）を Service Quotas で確かめる
- Fargate・EC2：増えるまでに **数分** かかる。負荷を見て増やすだけでは、発売直後の 5 分に間に合わない。**スケジュールに基づくスケーリング** で、10 時より前に増やしておく
- どちらでも、2 つ以上の AZ で動くようにする（Lambda は、VPC に入れなければ自動で複数の AZ を使う）

</details>

入門編の章：[API Gateway](../../serverless-api-basics/docs/05-api-gateway.md) ・ [サービスと ALB](../../ecs-fargate-basics/docs/05-service-alb.md) ・ [スケーリング](../../alb-autoscaling/docs/06-scaling.md)

## 3. 二重予約を防ぐ記録

<details>
<summary>ヒント 1：方向</summary>

「調べる」と「書く」の隙間を、アプリの工夫でなくすのは難しいことです。**アプリが何台で動いていても、記録する場所は 1 つ** です。その場所に、判断まで任せられないでしょうか。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

**Amazon DynamoDB** なら **条件付き書き込み** と **トランザクション**、**Amazon RDS** なら **一意制約** と **トランザクション** が使えます。SQS の FIFO キューで 1 件ずつ処理する方法もありますが、「取れたかどうか」をすぐに画面へ返しにくくなります。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- DynamoDB：`TransactWriteItems` に席の数だけ更新を入れ、それぞれに「まだだれの予約も付いていない」という `ConditionExpression` を付ける。`BatchWriteItem` には条件を付けられない
- DynamoDB：キャンセルの理由（`CancellationReasons`）が **条件に合わない** のか、**ほかのトランザクションとの衝突** なのかを見分ける。衝突なら、少し待ってやり直す（SDK は自動でやり直さない）
- RDS：予約した席の表に `(公演 ID, 席番号)` の主キーか一意制約を付け、`INSERT` が重複エラーになったら 409 を返す。席と予約を 1 つのトランザクションにまとめる
- キャンセルは「**自分の予約が付いている席だけ** を空ける」という条件を付ける
- 席の一覧を読むときは、DynamoDB なら **強い整合性**、RDS なら **プライマリ** から読むと、予約の直後でも新しい状態が見える

</details>

入門編の章：[条件付き書き込みとトランザクション](../../dynamodb-basics/docs/05-write-and-capacity.md) ・ [整合性](../../dynamodb-basics/docs/04-query-and-index.md) ・ [RDS](../../rds-two-tier/docs/04-create-rds.md)

## 4. 発売直後の集中と、呼ばれすぎ

<details>
<summary>ヒント 1：方向</summary>

毎秒 100 の中身を分けてみましょう。一覧や席を **見る** リクエストと、**予約する** リクエストは、どちらが多いでしょうか。また、だれかがプログラムで何万回も送ってきたら、費用はどうなるでしょうか。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

API Gateway の **スロットリング**、**AWS WAF** のレートベースのルール、CloudFront の **キャッシュ** が候補です。データベースの前では、接続の数にも気をつけます（**RDS Proxy**）。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- 練習の環境では、スロットリングを小さく（例：毎秒 20）しておく。本番で必要な値（毎秒 100 以上）は、設計書に書く
- 公演の一覧は、ほとんど変わらないので、数十秒キャッシュできる。席の一覧をキャッシュするなら、**5 秒以内に反映** の約束を守る
- WAF を使うなら、Web ACL とルールごとの月額も見積もりに入れる
- 429 や 503 を返したとき、画面が「少し待ってください」と案内できるか確かめる（`app/` は対応済み）

</details>

入門編の章：[スロットリング](../../serverless-api-basics/docs/06-cors-throttling.md) ・ [キャッシュ](../../s3-cloudfront-site/docs/05-cache.md)

## 5. スタッフ用の一覧と、最小権限

<details>
<summary>ヒント 1：方向</summary>

お客さんの入口とスタッフの入口は、同じでなければならないでしょうか。スタッフは数人です。**「だれか」を確かめるしくみ** を、自分で作らずに済む方法を考えましょう。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

いちばん簡単なのは、**IAM の権限を持つ人だけが動かせるスクリプト** です。API として作るなら、API Gateway の **IAM 認可** か、**Amazon Cognito** のオーソライザーを付けます。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- 予約 API のロールには、必要な操作だけを、対象のテーブル（やシークレット）にだけ許可する。`*` を使わない
- DynamoDB：一覧用のインデックス（GSI）を作り、**予約 API のロールには、インデックスの読み取りを許可しない**
- スタッフのポリシーは、一覧の **読み取りだけ** にする
- ログに名前を書いていないか、CloudWatch Logs で自分の目で確かめる
- 保存の暗号化は、DynamoDB・S3・SQS では既定で有効。RDS は **作るときに** 決める（後から変えにくい）

</details>

入門編の章：[最小権限のポリシー](../../iam-basics/docs/04-groups-policies.md) ・ [実行ロール](../../serverless-api-basics/docs/04-dynamodb.md) ・ [シークレット](../../kms-secrets-basics/docs/06-secrets.md)

## 6. 受付票の係への連絡

<details>
<summary>ヒント 1：方向</summary>

館長は「あちらが止まっても、予約は受け付けてほしい」と言いました。予約の処理の途中で、係のシステムを **直接呼ぶ** と、どうなるでしょうか。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

**Amazon SQS** を間に置き、係は自分のペースで受け取ります。何度やっても失敗するものは、**デッドレターキュー（DLQ）** によけます。係が増えそうなら、**Amazon SNS** や **EventBridge** も候補です。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- メッセージには **予約番号だけ** を入れ、名前は入れない
- 標準キューは、同じメッセージが 2 回届くことがある。係の処理は、**2 回動いても同じ結果** になるようにする
- 可視性タイムアウトは、係の処理時間より長くする（Lambda なら、関数のタイムアウトの 6 倍以上が目安）
- DLQ にメッセージが入ったら、アラームで知らせる
- 「予約は書けたが、キューに送る前に止まった」ときに、どうなるかを設計書に書く

</details>

入門編の章：[DLQ](../../sqs-sns-decoupling/docs/04-dlq-fifo.md) ・ [Lambda で処理する](../../sqs-sns-decoupling/docs/05-lambda-consumer.md)

## 7. 監視と通知

<details>
<summary>ヒント 1：方向</summary>

「お客さんに言われる前に知りたい」。では、**何の数字が変わったら** おかしいと言えるでしょうか。サーバーの CPU だけを見ていて、予約が失敗していることに気づけるでしょうか。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

**CloudWatch** のメトリクスとアラームから、**Amazon SNS** のメールへつなぎます。ログは **CloudWatch Logs** に集め、**Logs Insights** で調べます。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- 最初に見るのは、**お客さんから見える数字**：API の 5xx の数と、応答時間
- 次に、詰まりの数字：DLQ のメッセージ数、Lambda のスロットル、ALB の正常なターゲットの数、RDS の接続数
- 「データがないとき」の扱いを、**問題なし** にする（夜中にアクセスがないだけで鳴らない）
- 409（席が取られた）は、正常な動き。エラーとして数えない
- ログの保持期間を決める（既定は無期限）

</details>

入門編の章：[アラーム](../../cloudwatch-monitoring/docs/06-alarms.md) ・ [Logs Insights](../../cloudwatch-monitoring/docs/05-logs-insights.md)

## 8. 可用性とネットワーク

<details>
<summary>ヒント 1：方向</summary>

AZ が 1 つ止まったときに、**自動で続く部分** と、**何かをしないと続かない部分** を分けてください。VPC がいる設計と、いらない設計があります。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

サーバーレスのサービス（Lambda・DynamoDB・SQS・S3）は、はじめから複数の AZ を使います。VPC を使う設計では、**ALB を 2 つの AZ に**、**RDS をマルチ AZ に** します。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- データベースはプライベートサブネットに置き、セキュリティグループは「アプリの SG からだけ」にする
- コンテナや EC2 がインターネットへ出る道を決める。NAT ゲートウェイは高いので、パブリックサブネット＋厳しい SG か、VPC エンドポイントと、料金を比べる
- CloudFront の **VPC オリジン** を使うと、ALB を公開せずに済む
- 誤って消したときの備え：DynamoDB は **PITR**、RDS は **自動バックアップ**

</details>

入門編の章：[NAT とエンドポイント](../../vpc-network-basics/docs/05-endpoints-nat.md) ・ [バックアップと復元](../../rds-two-tier/docs/06-backup-restore.md) ・ [PITR と TTL](../../dynamodb-basics/docs/06-ttl-streams-pitr.md)

## 9. 費用

<details>
<summary>ヒント 1：方向</summary>

見積もりの表を、**使わなくてもかかるもの** と、**使った分だけかかるもの** の 2 つに分けてみましょう。公演のない月には、どちらが残るでしょうか。

</details>

<details>
<summary>ヒント 2：サービス名（1 点）</summary>

**AWS Pricing Calculator** で見積もり、**AWS Budgets** で見張ります。時間課金の代表は、ALB・NAT ゲートウェイ・RDS・Fargate・EC2・パブリック IPv4 アドレスです。

</details>

<details>
<summary>ヒント 3：設定の要点（さらに 1 点）</summary>

- 1 か月は 730 時間で計算する
- マルチ AZ、2 個目の AZ の分、パブリック IPv4 の数を忘れない
- 見積もりが予算の 9 割を超えたら、何を削れるかも書く
- 練習では、**使う時間だけ作る**。1 か月分の見積もりと、練習で実際にかかる額は別に書く

</details>

入門編の章：[見積もり](../../cost-optimization-basics/docs/04-pricing-options.md) ・ [設計で減らす](../../cost-optimization-basics/docs/06-redesign.md)

---

## ✅ チェックリスト

- [ ] 開いたヒントを、設計書に書いた
- [ ] ヒントを読んだ後、**自分の言葉で** 設計書を直した（写しただけになっていない）

[← 03 設計する](03-design.md) ｜ [目次](../README.md) ｜ [次へ：05 作って確かめる →](05-build-and-verify.md)

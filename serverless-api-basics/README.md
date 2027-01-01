# Lambda と API Gateway ではじめるサーバーレス API 〜サーバーを持たない Web API と DynamoDB〜

![Lambda と API Gateway ではじめるサーバーレス API](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の町「あおば町」にある学童クラブ「**そらいろクラブ**」では、先生から保護者へのお知らせ（持ち物・行事・おやつ・休みの日）を、紙のプリントで配っています。「スマートフォンでも見られるように、お知らせの **掲示板** を作りたい。でも、サーバーの面倒を見る人はいないし、夜中や休みの日はほとんど見られないから、お金もかけたくない」と相談されました。

そこで、**サーバーを 1 台も持たない**「**サーバーレス**」の形で、お知らせを **一覧・投稿・削除** できる **Web API** を作ります。

- **AWS Lambda** に Python の関数を作り、**テストイベント** で動かし、**CloudWatch Logs** でログを見る
- **タイムアウト・メモリ・環境変数・実行ロール** を変えて、関数の動きのちがいを確かめる
- **Amazon DynamoDB** にテーブルを作り、Lambda から **boto3** で読み書きする（**パーティションキー**・**オンデマンド**）
- **Amazon API Gateway（HTTP API）** で、関数を **URL で呼べる Web API** にする（**ルート・統合・ステージ**）
- **curl** と **PowerShell の Invoke-RestMethod** で API を呼び、**ステータスコード** を確かめる
- 簡単な **HTML の画面** から呼び、**CORS** を設定する
- **スロットリング** と **コールドスタート** を、自分の目で観察する

最後に、同じ構成を **AWS CDK（TypeScript）** で作り、コンソールで作ったものと見比べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | お知らせを処理するプログラム（関数）を、サーバーなしで動かす | **AWS Lambda**（Python 3.13） |
| 2 | 関数のログ・実行時間・メモリの使用量を見る | **Amazon CloudWatch Logs** |
| 3 | 関数に「テーブルを読み書きしてよい」権限を渡す | **AWS IAM**（実行ロール・インラインポリシー） |
| 4 | お知らせを保存する | **Amazon DynamoDB**（オンデマンド） |
| 5 | 関数を `https://…/notices` で呼べるようにする | **Amazon API Gateway**（HTTP API・ルート・統合・ステージ） |
| 6 | ブラウザの画面から呼べるようにする・呼ばれすぎを防ぐ | **CORS**・**スロットリング** |
| 7 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **サーバーレス** とは何か、**EC2 との違い**（だれが何を管理するか・**課金のしかた**）
- Lambda の **ハンドラ・イベント・コンテキスト**、**テストイベント**、**CloudWatch Logs の REPORT 行** の読み方
- **タイムアウト**・**メモリ**（CPU も比例する）・**環境変数** の使い方と、Lambda の **上限**
- **コールドスタート** と **ウォームスタート**、**同時実行数**、**予約済み同時実行数**
- **実行ロール**（Lambda が何をしてよいか）と **リソースベースのポリシー**（だれが Lambda を呼んでよいか）の違い、**最小権限**
- DynamoDB の **パーティションキー**、**Scan と Query**、**オンデマンドとプロビジョンド**
- API Gateway の **HTTP API と REST API** の違い、**ルート・統合・ステージ**、**ペイロード形式 2.0**
- **CORS** が「ブラウザの決まり」であること、**スロットリング** で API と請求額を守ること
- **ステータスコード**（200・201・400・404・429・500）と、**だれが返したか** で調べる場所が変わること
- コンソールで作ったものを **コード（CDK）** で書くと、どこが同じでどこが違うか

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | 実行ロールと最小権限、リソースベースのポリシー、アクセスキーを使わない、認証のない API のリスク、CORS は防御ではない | 02・04・06 |
| 弾力性に優れたアーキテクチャの設計 | サーバーレスの自動スケーリング、DynamoDB（複数の AZ に自動で保存）、同時実行数・スロットリング、疎結合 | 01・04・06 |
| 高性能なアーキテクチャの設計 | メモリと CPU の関係、コールドスタート、HTTP API と REST API、DynamoDB のキー設計（Scan と Query） | 03・04・05・06 |
| コストを最適化したアーキテクチャの設計 | リクエスト課金とサーバーの時間課金、オンデマンドとプロビジョンド、ログの保存期間、予算アラート | 01・02・04・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、サーバーレスとは、EC2 との比較、課金のしかた、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーと MFA、作業用のユーザー、予算アラート、リージョン、curl と CLI（確認用）、Python の仮想環境 | 30 分 |
| [03 はじめての Lambda 関数](docs/03-first-lambda.md) | 関数の作成、テストイベント、CloudWatch Logs、環境変数、タイムアウトとメモリ、コールドスタート | 45 分 |
| [04 DynamoDB に保存しよう（実行ロール）](docs/04-dynamodb.md) | テーブル（パーティションキー・オンデマンド）、お知らせ API の関数、権限エラーと実行ロール、boto3 | 45 分 |
| [05 API Gateway で Web API にしよう](docs/05-api-gateway.md) | HTTP API、ルートと統合、ステージ、curl と Invoke-RestMethod、ステータスコード、REST API との違い | 45 分 |
| [06 ブラウザから使う：CORS・スロットリング・コールドスタート](docs/06-cors-throttling.md) | HTML の画面、CORS、ステージのスロットリング、同時実行数、コールドスタートの観察 | 45 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | CDK のコード ①〜⑨、デプロイ、対応表 | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンソールで作ったものを消す順番、`cdk destroy`、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 認証（応用編へ）、Query と GSI、S3 で画面を公開、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
serverless-api-basics/
├── README.md                        ← この教材の入り口
├── docs/                            ← 各章の手順書と確認テスト（quiz.md）
├── images/                          ← 図・イラスト
├── lambda/
│   ├── hello/lambda_function.py     ← 03 章の練習用の関数（sorairo-hello）
│   └── notices/lambda_function.py   ← お知らせ API の関数（04〜07 章。コンソールでも CDK でも同じファイル）
├── samples/
│   ├── events/*.json                ← コンソールのテストイベント（03・04 章）
│   └── policies/sorairo-notices-dynamodb.json ← 実行ロールに付けるインラインポリシー（04 章）
├── web/
│   └── index.html                   ← お知らせ掲示板の画面（06 章。ローカルで開く）
├── infra/                           ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts                   ← 設定を読み、スタックを組み立てる
│   ├── lib/serverless-api-basics-stack.ts ← DynamoDB・IAM・Lambda・HTTP API（①〜⑨）
│   └── cdk.json                     ← 設定値（CORS のオリジン・スロットリング・メモリなど）
└── tools/                           ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt             ← boto3
    ├── seed.py                      ← サンプルのお知らせをまとめて投稿する（標準ライブラリだけ）
    ├── burst.py                     ← 同時にリクエストを送り、ステータスコードと実行環境を数える（標準ライブラリだけ）
    └── leftovers.py                 ← この教材のリソースの消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材で作るもの（Lambda・API Gateway・DynamoDB のオンデマンド）は、**呼ばれた回数・使った量だけ** 課金されるので、EC2 のように「起動しているだけで 1 時間ごとに課金」されるものはありません。しかし、**この API には認証がありません**。URL を知っている人は **だれでも** 呼べるので、URL が漏れて大量に呼ばれると、そのぶん課金されます。URL を SNS などに載せないこと、**スロットリング** を設定すること（06 章）、実習が終わったら **その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施することを守ってください。

課金のしくみ（**執筆時点**・東京リージョン）：

| もの | 何に課金されるか | この教材での目安 |
|---|---|---|
| AWS Lambda | **リクエスト数** ＋ **実行時間 × メモリ**（GB 秒） | 実習で呼ぶのは数百〜数千回。**無料利用枠**（毎月 100 万リクエストと 40 万 GB 秒）に収まることが多い |
| Amazon API Gateway（HTTP API） | **リクエスト数**（100 万回あたり数ドル未満） | 数千回なら **1 円未満〜数円** |
| Amazon DynamoDB（オンデマンド） | **読み書きの回数** ＋ **保存している容量** | お知らせ数十件なら **ほぼ 0 円**（25 GB までの保存は無料利用枠） |
| Amazon CloudWatch Logs | ログの **取り込み量** ＋ **保存している容量** | 数 MB なら **ほぼ 0 円**。ただし **保存期間が「無期限」だと残り続ける**（08 章で削除） |

- 実習の全体（03〜07 章を 1 日で行う）では、**数円〜数十円程度** が目安です（無料利用枠の範囲に収まることも多いです）。
- **無料利用枠** の仕組みは **執筆時点** で、2025 年 7 月 15 日以降に作ったアカウントは「無料プラン」とクレジット、それより前のアカウントは従来の無料利用枠です。Lambda・DynamoDB には期限のない無料枠もあります。仕組みは変わることがあるので、[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。
- 正確な金額は [AWS Lambda の料金](https://aws.amazon.com/lambda/pricing/)、[Amazon API Gateway の料金](https://aws.amazon.com/api-gateway/pricing/)、[Amazon DynamoDB の料金](https://aws.amazon.com/dynamodb/pricing/)、[Amazon CloudWatch の料金](https://aws.amazon.com/cloudwatch/pricing/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソールで作るものの名前（`sorairo-hello`・`sorairo-notices`・`sorairo-notices-api`・`sorairo-notices-http-api`）と、CDK のリソース名（`serverless-api-basics-*`）は固定です。**1 つのアカウント・1 つのリージョンに 1 人 1 セット** で実習させてください。コンソール編と CDK 版は名前が違うので、同じアカウントに両方あっても衝突しません。
- **Lambda の名前の変更（2026 年 10 月）**：Lambda に **Web Functions**（Node.js の HTTP サーバーをそのまま動かす新しい種類）と **MicroVMs** が加わり、これまでの Lambda 関数は **Event Functions（イベント関数）** と呼ばれるようになりました（執筆時点の公式ドキュメント）。**名前が変わっただけ** で、API・CLI・CloudFormation の `AWS::Lambda::Function`・料金のしくみは変わりません。コンソールの関数の作成の画面で種類を聞かれたら **イベント関数（Event function）** を選ばせてください（03 章の NOTE）。この教材は Python なので、Node.js だけの Web Functions は 09 章で紹介するだけにしています。
- **タイムアウトの上限は 30 分（2026 年 11 月から）**：オンデマンドの Lambda 関数のタイムアウトの上限は、**2026 年 11 月 19 日に 15 分から 30 分に引き上げられました**（執筆時点）。SAA の問題集や古い資料では「最大 15 分」と書かれていることが多いので、「長い処理は Lambda ではなく別のサービス」という **考え方** を中心に教えてください（03 章の SAA のポイント）。**API Gateway（HTTP API）の統合タイムアウトは 30 秒** なので、API の裏の関数は、どちらにしても数秒で返す設計にします。
- **新しいアカウントの同時実行数**：公式ドキュメントによると、**新しいアカウントは Lambda の同時実行数・メモリの上限が小さく** 設定され、使っているうちに自動で引き上げられます（執筆時点）。そのため 06 章の **予約済み同時実行数** の設定は「エラーになることもある任意の実験」にしています。CDK でも予約済み同時実行数は設定していません。スロットリングの実験は、**API Gateway のステージのスロットリング**（必ずできる）を中心にしてください。
- **CORS と画面の開き方**：06 章では `web/index.html` を **`python -m http.server 8000`** で開き、オリジンを `http://localhost:8000` にそろえています（`file://` で開くとオリジンが `null` になり、説明がややこしくなるため）。CDK の `cdk.json` の `allowedOrigins` も同じ値です。
- **認証のない API**：学習用に、だれでも投稿・削除できる API にしています。**ステージのスロットリング**（コンソール編は 06 章、CDK 版は既定で rate 10 / burst 5）で呼ばれすぎを防いでいます。実習の日のうちに必ず削除させてください。認証は応用編「[認証付きのチームボード](../serverless-auth-app/README.md)」で扱います。
- **ロググループの保存期間**：コンソールで作った関数のロググループは、**既定では保存期間が「失効しない（無期限）」** になります。03 章で 1 週間に変えさせ、08 章で削除させています。CDK 版は 1 週間で、`cdk destroy` で一緒に消えます。
- **CDK 版**：07 章は、学生の PC に Node.js（22 以上）と AWS CLI の認証情報が必要です。`cdk synth` は AWS の認証情報なしでも動きます。DynamoDB は `TableV2` を使っているので、テンプレートでは `AWS::DynamoDB::GlobalTable`（レプリカは東京だけ）になります。Lambda のコードは `lambda/notices/` を CDK がそのまま zip にします（Docker は不要）。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認し、Lambda のコードは boto3 をまねた偽物で動作を確かめていますが、**AWS へのデプロイはしていません**。コンソールの画面の名前・ボタンの位置も、変わっていることがあります。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - Lambda の関数の作成の画面（「イベント関数」の選択、ランタイムの一覧に Python 3.13 があるか、既定の実行ロールの名前）
  - HTTP API の作成の画面の流れ（統合 → ルート → ステージ）と、CORS・スロットリングの画面の場所（**保護** → **スロットリング**）
  - Lambda が **スロットル** されたときに、HTTP API がクライアントに返すステータスコード（06 章では「実機で確かめよう」としています）
  - コンソールで作った関数のロググループの、既定の保存期間
- 2026 年 12 月時点で、この教材で使うサービス（Lambda・API Gateway・DynamoDB・CloudWatch Logs・IAM）に提供終了の予定は見つかりませんでした。Lambda の **Python 3.13 ランタイムの非推奨化は 2029 年 6 月 30 日の予定**、Python 3.12 は 2028 年 10 月 31 日の予定です（執筆時点の公式ドキュメント）。**Python 3.11 以前は Amazon Linux 2 ベース** で、Amazon Linux 2 は 2026 年 6 月 30 日にサポートが終了しているので、古い資料を見て選ばないよう注意させてください。

## 姉妹教材

**入門編**（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3・CloudFront・OAC・キャッシュ |
| [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | IAM ユーザー・ロール・ポリシー・最小権限 |
| [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード |
| Lambda と API Gateway ではじめるサーバーレス API（この教材） | Lambda・API Gateway（HTTP API）・DynamoDB・CORS・スロットリング |
| [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | キュー・通知・ファンアウト・デッドレターキュー |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | ブロック・ファイル・オブジェクトストレージの使い分け |
| [DynamoDB のテーブル設計を学ぼう](../dynamodb-basics/README.md) | パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| [ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) | ECR・タスク定義・サービス・ALB・自動復旧 |
| [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | キーポリシー・エンベロープ暗号化・ローテーション |
| [S3 を使いこなそう](../s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | DNS・証明書・ルーティングポリシー・ヘルスチェック |
| [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | スケジュール・分岐・リトライ・承認待ち |
| [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | Budgets・Cost Explorer・購入オプション・無駄探し |
| [VPC 同士をつなごう](../vpc-connectivity/README.md) | ピアリング・Transit Gateway・PrivateLink |
| [CDK 入門：AWS の構成をコードで育てよう](../cdk-basics/README.md) | Construct・cdk diff・テスト・環境分け・ロールバック |

**応用編**

| 教材 | 主なテーマ |
|---|---|
| [デスク環境モニター](../iot-desk-monitor/README.md) | AWS IoT 入門 |
| [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service 入門 |
| [SNS トレンド分析ボット](../trend-bot/README.md) | ストリーム処理 × AI × 検索エンジン |
| [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | ストリーム処理 × データウェアハウス |
| [リアルタイム株価風ダッシュボード](../market-dashboard/README.md) | Kinesis × Managed Service for Apache Flink × AppSync Events |
| [工場ラインの異常検知シミュレーション](../factory-digital-twin/README.md) | IoT × デジタルツイン × 機械学習 |
| [Web アクセスログの分析基盤](../web-log-dwh/README.md) | データレイク vs DWH |
| [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) | Amazon Bedrock で RAG 入門 |
| [オンライン対戦のマッチングとリーダーボード](../game-matchmaking/README.md) | GameLift Servers × ElastiCache for Valkey |
| [認証付きのチームボード](../serverless-auth-app/README.md) | Cognito × API Gateway（JWT）× DynamoDB（**この教材の続きにおすすめ**） |
| [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) | S3 署名付き URL × EventBridge × Step Functions × Rekognition |
| [コンテナで動く Web アプリと CI/CD](../container-cicd/README.md) | ECS on Fargate × CodePipeline × ブルー/グリーンデプロイ |
| [ライブ配信とリアルタイムチャット](../live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert |
| [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) | Textract × Bedrock × Step Functions |
| [AI コールセンター](../ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens |
| [わざと壊して学ぶ障害訓練](../chaos-drill/README.md) | Application Signals × AWS FIS |
| [セキュリティ監視と自動対処](../security-auto-remediation/README.md) | GuardDuty・Config × EventBridge × 自動修復 |
| [バックアップと災害復旧（DR）訓練](../backup-dr-drill/README.md) | AWS Backup × クロスリージョン × Route 53 フェイルオーバー |
| [複数アカウントを安全に管理しよう](../multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |

# CDK 入門：AWS の構成をコードで育てよう 〜差分・テスト・環境分け〜

![CDK 入門：AWS の構成をコードで育てよう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編** です。ほかの入門編と違い、コンソールではなく **コード（AWS CDK・TypeScript）** が中心です。プログラミングの経験が少なくても進められるように、読むために必要な書き方だけを 02 章で説明します。コンソールで S3 や Lambda を少し触ったことがあると、理解しやすくなります。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の本屋さん「**みかづき書店**」では、前の担当者が、おすすめの本を紹介する仕組みを、コンソールの画面で作りました。ところが、本番用にもう 1 つ同じものを作ろうとしたら、**どこをどう設定したのか、だれも覚えていません**。あなたは新しいシステム担当として、同じ仕組みを **コード** で作り直し、少しずつ育てていきます。

この教材集のほとんどの教材には、「答え合わせ」として CDK のコードが付いています。それを **自分で読んで、変えられるようになる** ことが目標です。

- S3 のバケット 1 つから始めて、**表・Lambda・HTTP API** を足し、1 つの構成を章ごとに育てる
- `cdk diff` を読んで、**変える前に、何が起きるか** を言えるようになる
- 名前を直しただけで **データが消える** 落とし穴を、練習用の小さな表で体験する
- 自作の部品（Construct）にまとめ、**テスト** で決まりを見張る
- 同じ設計図から、**開発用と本番用** の環境を作る
- わざと失敗させて **ロールバック** を見たり、手作業の変更（**ドリフト**）を見つけたりする

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使うもの |
|---|---|---|
| 1 | 構成をコードで書く | **AWS CDK**（TypeScript）：App・Stage・Stack・Construct |
| 2 | コードからテンプレートを作り、確かめる | `cdk synth`・`cdk diff`・**Jest** と assertions によるテスト |
| 3 | テンプレートから、本物を作る・変える・消す | **AWS CloudFormation**（スタック 4 つ） |
| 4 | 利用者に、おすすめの本のページを返す | **API Gateway**（HTTP API）・**AWS Lambda**（Python 3.13） |
| 5 | 本のデータと、表紙の画像を置く | **Amazon DynamoDB**・**Amazon S3**（非公開・署名付き URL） |
| 6 | 環境ごとに、守りの強さを変える | RemovalPolicy・終了保護・削除保護・ポイントインタイムリカバリ |

## この教材で学べること

- **App・Stack・Construct** の関係と、**L1・L2・L3** の違い
- `cdk synth` が作る **CloudFormation のテンプレート** の読み方と、**bootstrap** の役割
- `cdk diff` の読み方と、更新の種類（**中断なし・一時的な中断・置き換え**）
- **論理 ID** が変わるとデータが消える理由と、4 つの守り方
- **RemovalPolicy**、`grants` による **最小権限**、**トークン** と `CfnOutput`、**アセット**
- 自作の **Construct** と、2 種類の **テスト**（細かい検査・スナップショット）
- **Stage・context・props** による環境分けと、**スタックをまたぐ参照**（強い参照・弱い参照）
- 失敗と **ロールバック** の読み方、**ドリフト** の検出、`cdk watch` と hotswap（開発用だけ）
- はじめて見る CDK のコードを読む順番と、**ベストプラクティス**

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | 実行ロールの最小権限、非公開のバケットと署名付き URL、HTTPS だけを許すバケットポリシー、アカウントの分離 | 02・03・04・07 |
| 弾力性に優れたアーキテクチャの設計 | 同じ構成をくり返し作る、ロールバック、DeletionPolicy、終了保護、ポイントインタイムリカバリ | 01・05・07・08 |
| 高性能なアーキテクチャの設計 | サーバーレスの構成、API のスロットリング | 04 |
| コストを最適化したアーキテクチャの設計 | 使った分だけの課金（オンデマンド）、ログの保存期間、予算アラート、消し残りの確認 | 02・04・10 |

> [!NOTE]
> SAA の試験で、CDK の書き方が細かく問われることは、ほとんどありません。この教材は、**CloudFormation の考え方** を手で覚えるのに役立ちます。試験ガイドは改訂されることがあるので、受験の前に公式ページで確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、IaC、CloudFormation と CDK、App・Stack・Construct、論理 ID | 20 分 |
| [02 事前準備](docs/02-setup.md) | MFA・予算アラート・CLI、Node.js と Python、TypeScript の読み方 | 40 分 |
| [03 最初のスタック](docs/03-first-stack.md) | synth・L1/L2/L3・bootstrap・deploy・トークン・diff | 45 分 |
| [04 API を育てる](docs/04-api.md) | DynamoDB・アセット・Lambda・grants・HTTP API | 45 分 |
| [05 安全な更新](docs/05-safe-updates.md) | 更新の種類、データが消える体験、4 つの守り方 | 40 分 |
| [06 部品とテスト](docs/06-constructs-tests.md) | 自作の Construct、assertions、スナップショット | 40 分 |
| [07 環境分け](docs/07-environments.md) | Stage・設定・スタックの分け方・スタックをまたぐ参照 | 45 分 |
| [08 運用](docs/08-operations.md) | 失敗とロールバック、ドリフト、watch と hotswap | 40 分 |
| [09 ほかの教材の CDK を読もう](docs/09-read-cdk.md) | 読む順番、演習 6 問、ベストプラクティスのチェック表 | 30 分 |
| [10 後片付け（必ず実施）](docs/10-cleanup.md) | 消す順番、守りの外し方、残るもの | 20 分 |
| [11 発展課題とトラブルシューティング](docs/11-next-steps.md) | 困ったときの表、次の課題 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

全部で **5〜6 時間ほど** です。05 章か 06 章で区切って、2 日に分けてもかまいません。時間課金のものはないので、次の日まで置いておいても、料金はほとんど変わりません。

## フォルダ構成

```text
cdk-basics/
├── README.md              ← この教材の入り口
├── package.json           ← 道具の一覧。ここで npm install を 1 回だけ（下のフォルダ全部で使う）
├── docs/                  ← 各章の手順書と確認テスト（quiz.md）
├── images/                ← 図
├── work/                  ← ★ あなたが書く場所（最初は、ほとんど空のスタック）
│   ├── cdk.json・bin/・lib/
│   ├── lambda/book_api/app.py   ← API の本体（Python）
│   └── assets/covers/           ← 表紙の画像（架空の本）
├── steps/                 ← 章が終わったときの見本
│   ├── 03-first-stack/
│   ├── 04-api/
│   └── 06-constructs/     ← テスト付き
├── infra/                 ← 完成形（07 章の終わりの形）。テスト付き
│   ├── bin/app.ts         ← 開発用と本番用の 2 つの環境を作る
│   ├── lib/               ← env-config・books-stage・data-stack・api-stack・book-api
│   └── test/
├── labs/                  ← 失敗してもよい、練習専用のスタック
│   ├── replace/           ← 05 章：作り直しとデータの消失
│   └── rollback/          ← 08 章：失敗と巻き戻し
├── samples/ts-basics.ts   ← TypeScript の読み方（AWS なしで動く）
└── tools/                 ← 自分の PC で動かす Python スクリプト
    ├── books.py           ← 本のデータを入れる・見る
    └── leftovers.py       ← 消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材で作るものは、全部 **使った回数と、置いた量で課金** されるサービスです。EC2 や NAT ゲートウェイのような **時間課金のものは作りません**。ただし、**認証のない API** がインターネットに公開されます。受け付ける数の制限は付けていますが、実習が終わったら、その日のうちに [10 後片付け](docs/10-cleanup.md) を実施してください。

東京リージョンの目安（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 料金の決まり方 | この教材での目安 |
|---|---|---|
| API Gateway（HTTP API） | 100 万リクエストあたり約 1.29 USD | 数百回：**ほぼ 0 円** |
| Lambda | 回数と、実行時間 × メモリ。毎月 100 万回までなどの無料枠 | **ほぼ 0 円** |
| DynamoDB（オンデマンド） | 書き込み 100 万回あたり約 0.715 USD、読み込み 100 万回あたり約 0.1425 USD。保存は毎月 25 GB まで無料 | **ほぼ 0 円** |
| DynamoDB のポイントインタイムリカバリ（本番用だけ） | 1 GB・1 か月あたり約 0.228 USD | 数 KB：**ほぼ 0 円** |
| S3（表紙・CDK の準備用バケット） | 置いた量と、読み書きの回数 | **数円以下** |
| CloudWatch Logs | ログの取り込みと保存の量 | **数円以下** |
| CloudFormation・CDK・SSM パラメータ（標準） | この教材の使い方では無料 | **0 円** |

- 実習の全体で、**数円〜十数円程度** が目安です。1 日置いたままでも、ほとんど増えません。
- 料金と無料枠は変わることがあります。[API Gateway](https://aws.amazon.com/api-gateway/pricing/)・[DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/)・[Lambda](https://aws.amazon.com/lambda/pricing/) の公式ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：スタックの名前（`MikazukiBooks`・`MikazukiDev-Data` など）は固定です。同じアカウント・同じリージョンで 2 人が同時に行うと、ぶつかります。
- **学生の PC**：Node.js 22 以上（執筆時点のおすすめは 24）・Python 3.11 以上・AWS CLI v2 が必要です。Docker は使いません。授業の前に `npm install` を済ませておくと、当日の回線の混雑を避けられます。
- **権限**：AdministratorAccess を前提にしています。CDK の bootstrap のロールの既定も AdministratorAccess です。本番での絞り方は、02 章と 03 章に書いています。
- **わざとデータを消す実習**：05 章は、必ず `labs/replace/` で行わせてください。学生が追いつけなくなったときは、`steps/` の見本からデプロイすれば、途中から合流できます（スタックの名前と論理 ID をそろえてあります）。
- **参照の強さ**：`cdk.json` で `defaultCrossStackReferences` を `strong` にしています。執筆時点で CDK がすすめる値は `weak` ですが、「守られる動き」と「外すときの手順」を教えるために、わざと変えています。
- **プレビューのコマンド**：執筆時点で、`cdk refactor` と `cdk diagnose` は `--unstable` が必要です。教材では紹介だけで、必須の手順には使っていません。授業の時期には、状態が変わっているかもしれません。
- **版**：aws-cdk-lib 2.280.1・CDK CLI 2.1153.0・TypeScript 5.9 で、型の検査・synth・テストを確かめました（`package-lock.json` で固定）。`cdk init` の新しい雛形は、`ts-node` ではなく `tsx` を使います。この教材は、ほかの教材とそろえて `ts-node` を使っています。
- **実機で未確認の部分**：この教材は、認証情報なしの `cdk synth`・手元のテンプレートとの `cdk diff`・Jest・Lambda とスクリプトの模擬環境（moto）での実行まで確かめていますが、**AWS へのデプロイはしていません**。授業の前に、講師のアカウントで 03〜10 章を一度通してください。とくに、次の点を確かめてください。
  - 08 章で、SSM パラメータの `allowedPattern` に合わない値が、期待どおり更新の途中で失敗し、`Greeting` が元に戻ること（CloudFormation の事前の検査で、もっと早く止まる可能性があります）
  - `cdk drift` の表示の形と、`cdk deploy --revert-drift` で Lambda のメモリが戻ること
  - `cdk watch` で `app.py` の変更が数秒で反映されること
  - `cdk diff` の表示（教材の例は、`--template` で手元のテンプレートと比べたものです。本物では、変更セットの作成の案内などが増えます）
  - 10 章で、`RETAIN` の表とバケットの削除、残るロググループの名前、コンソールの画面の表記

## 姉妹教材

進める順番は [学習ロードマップ](../ROADMAP.md) を見てください。

**総合演習・模擬試験**

| 教材 | 主なテーマ |
|---|---|
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 要件書だけから設計・構築・採点まで行う卒業課題 |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 自作の 65 問・130 分。採点と、弱点の復習まで |

**入門編**（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3・CloudFront・OAC・キャッシュ |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | EBS・EFS・S3 の違い・マウントターゲット・スナップショット |
| [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | Lambda・API Gateway（HTTP API）・DynamoDB |
| [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | ユーザー・グループ・ロール・ポリシーと最小権限 |
| [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | キュー・DLQ・FIFO・ファンアウト・再試行 |
| [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード |
| [DynamoDB のテーブル設計を学ぼう](../dynamodb-basics/README.md) | パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| [ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) | ECR・タスク定義・サービス・ALB・自動復旧 |
| [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | キーポリシー・エンベロープ暗号化・ローテーション |
| [S3 を使いこなそう](../s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | DNS・証明書・ルーティングポリシー・ヘルスチェック |
| [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | スケジュール・分岐・リトライ・承認待ち |
| [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | Budgets・Cost Explorer・購入オプション・無駄探し |
| [VPC 同士をつなごう](../vpc-connectivity/README.md) | ピアリング・Transit Gateway・PrivateLink |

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
| [認証付きのチームボード](../serverless-auth-app/README.md) | Cognito × API Gateway（JWT）× DynamoDB |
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

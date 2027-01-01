# Terraform 入門：同じ構成を CDK と比べながら作ろう 〜state・plan・モジュール〜

![Terraform 入門：同じ構成を CDK と比べながら作ろう](images/cover.svg)

> [!IMPORTANT]
> この教材は **応用編** です。S3・Lambda・DynamoDB をコンソールか CDK で少し触ったことがある人に向いています。CDK がはじめての人は、先に「[CDK 入門](../cdk-basics/README.md)」を行うと、09 章の比較がわかりやすくなります。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の「**ひなた台市民センター**」では、催しや工事のお知らせを、玄関の掲示板に紙で貼っています。「家からも見られるようにしたい」という声にこたえて、あなたは小さな Web の **お知らせ掲示板** を作ることになりました。

センターのシステムを引き継ぐ会社は、**Terraform**（テラフォーム）を使っています。そこで、同じ構成を Terraform で作り、CDK で作ったものと見比べます。

- S3 のバケット 1 つから始めて、**表・Lambda・HTTP API** を足していく
- `terraform plan` を読んで、**変える前に、何が起きるか** を言えるようになる
- 一覧から 1 つ外しただけで、**関係のないものまで作り直される** 落とし穴を、予定（plan）で見る
- **state**（ステート）というファイルの中身を見て、**なぜ大切で、なぜ危ないのか** を知る
- 部品（モジュール）にまとめ、**練習用と本番用** の環境を分ける
- 手作業の変更（**ドリフト**）を見つけて直し、`terraform test` で決まりを見張る
- 最後に、**CDK 版のコード** と並べて、どちらを選ぶかを自分の言葉で説明する

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使うもの |
|---|---|---|
| 1 | 構成を書く | **HCL**（`.tf` ファイル）・モジュール |
| 2 | 予定を見て、本物を作る・変える・消す | **Terraform** と AWS の provider |
| 3 | 「いま何があるか」の記録を置く | **Amazon S3**（state のバケット・ロック） |
| 4 | 利用者からのアクセスを受ける | **Amazon API Gateway**（HTTP API） |
| 5 | お知らせのページと JSON を返す | **AWS Lambda**（Python 3.13） |
| 6 | お知らせのデータを置く | **Amazon DynamoDB**（オンデマンド） |
| 7 | チラシの画像を置く | **Amazon S3**（非公開・署名付き URL） |

## この教材で学べること

- **Terraform と OpenTofu** の関係と、ライセンスの要点
- **provider** と **版の固定**（`required_version`・`required_providers`・ロックファイル）
- `init`・`fmt`・`validate`・`plan`・`apply`・`destroy` の役割
- **HCL** の文法（変数・出力・`locals`・`for_each`・`count`・条件・関数）
- **state** の役割、**秘密の値が入る理由**、S3 に置く方法と **ロック**
- `moved`・`import`・`removed` ブロックで、**本物を壊さずに** コードを整理する方法
- **モジュール** と、フォルダによる **環境の分け方**
- **ドリフト** の検出と直し方、`terraform test` と **まねの provider**（モック）
- **CDK（CloudFormation）との違い** と、選び方

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | 実行ロールの最小権限、非公開のバケット、一時的な認証情報、state の守り方 | 02・04・06 |
| 弾力性に優れたアーキテクチャの設計 | 同じ構成をくり返し作る、削除保護、ポイントインタイムリカバリ、バージョニング | 05・06・07 |
| 高性能なアーキテクチャの設計 | サーバーレスの構成、API のスロットリング | 04 |
| コストを最適化したアーキテクチャの設計 | オンデマンドの課金、ログの保存期間、消し残りの確認 | 04・10 |

> [!NOTE]
> SAA の試験で、Terraform の書き方が問われることは、ほとんどありません。試験で出るのは **CloudFormation** です。この教材では、Terraform で手を動かしながら、各章の最後で CloudFormation の考え方に置きかえて復習します。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | IaC、Terraform と OpenTofu、3 つのもの（設定・state・本物） | 20 分 |
| [02 事前準備](docs/02-setup.md) | サインイン、インストール、HCL の読み方 | 45 分 |
| [03 最初の apply](docs/03-first-apply.md) | provider・版の固定・init・plan・apply・for_each | 45 分 |
| [04 掲示板を作る](docs/04-notice-board.md) | DynamoDB・IAM・Lambda・HTTP API・変数と出力 | 50 分 |
| [05 安全な変更](docs/05-safe-changes.md) | plan の読み方、count の落とし穴、moved・import・removed | 50 分 |
| [06 state](docs/06-state.md) | state の中身と秘密、S3 に置く、ロック | 45 分 |
| [07 モジュールと環境分け](docs/07-modules.md) | モジュール、練習用と本番用、ワークスペースとの違い | 50 分 |
| [08 ドリフトとテスト](docs/08-drift-test.md) | 手作業の変更を見つける、失敗したとき、terraform test | 40 分 |
| [09 CDK と見比べよう](docs/09-cdk.md) | 同じ構成の CDK 版、比較表、選び方 | 35 分 |
| [10 後片付け（必ず実施）](docs/10-cleanup.md) | 消す順番、守りの外し方、state のバケット | 25 分 |
| [11 発展課題とトラブルシューティング](docs/11-next-steps.md) | 困ったときの表、次の課題 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

全部で **6〜7 時間ほど** です。05 章か 06 章で区切って、2 日に分けてもかまいません。時間課金のものはないので、次の日まで置いておいても、料金はほとんど変わりません。

## フォルダ構成

```text
terraform-basics/
├── README.md              ← この教材の入り口
├── docs/                  ← 各章の手順書と確認テスト（quiz.md）
├── images/                ← 図
├── work/                  ← ★ あなたが書く場所（最初は、ほとんど空）
├── app/                   ← 掲示板の中身（Terraform 版と CDK 版で、同じものを使う）
│   ├── lambda/notice_api/app.py   ← API の本体（Python）
│   └── flyers/                    ← チラシの画像（架空の催し）
├── steps/                 ← 章が終わったときの見本（動かすときは、work/ にコピーする）
│   ├── 03-first-apply/
│   ├── 04-api/
│   └── 07-module/
├── terraform/             ← 完成形
│   ├── bootstrap/         ← 06 章：state を置くバケット
│   ├── modules/notice_board/      ← 掲示板のモジュール。tests/ にテスト付き
│   └── envs/dev・envs/prod        ← 07 章：環境ごとの設定
├── labs/                  ← 失敗してもよい、練習専用のフォルダ
│   ├── refactor/          ← 05 章：count・moved・import・removed
│   └── secret/            ← 06 章：state に残る秘密（AWS を使わない）
├── samples/hcl-basics/    ← 02 章：HCL の読み方（AWS を使わない）
├── infra/                 ← 09 章：同じ構成の CDK 版（TypeScript）
├── tools/                 ← 自分の PC で動かす Python スクリプト
│   ├── notices.py         ← お知らせのデータを入れる・見る
│   └── leftovers.py       ← 消し残りを調べる（読むだけ）
└── state.s3.tfbackend.example     ← 06 章：state のバケットの名前を書くファイルの見本
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材で作るものは、全部 **使った回数と、置いた量で課金** されるサービスです。EC2 や NAT ゲートウェイのような **時間課金のものは作りません**（1 時間あたり・1 日放置の料金は、ほぼ 0 円です）。ただし、**認証のない API** がインターネットに公開されます。受け付ける数の制限は付けていますが、実習が終わったら、その日のうちに [10 後片付け](docs/10-cleanup.md) を実施してください。

東京リージョンの目安（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 料金の決まり方 | この教材での目安 |
|---|---|---|
| Terraform の CLI | 無料で使える | **0 円** |
| API Gateway（HTTP API） | 100 万リクエストあたり約 1.29 USD | 数百回：**ほぼ 0 円** |
| Lambda | 回数と、実行時間 × メモリ。毎月 100 万回までなどの無料枠 | **ほぼ 0 円** |
| DynamoDB（オンデマンド） | 書き込み 100 万回あたり約 0.715 USD、読み込み 100 万回あたり約 0.1425 USD | **ほぼ 0 円** |
| DynamoDB のポイントインタイムリカバリ（本番用だけ） | 1 GB・1 か月あたり約 0.228 USD | 数 KB：**ほぼ 0 円** |
| S3（チラシ・state） | 置いた量と、読み書きの回数 | **数円以下** |
| CloudWatch Logs | ログの取り込みと保存の量 | **数円以下** |
| SSM パラメータ（標準） | 追加料金なし | **0 円** |

- 実習の全体で、**数円〜十数円程度** が目安です。1 日置いたままでも、ほとんど増えません。
- 料金と無料枠は変わることがあります。[API Gateway](https://aws.amazon.com/api-gateway/pricing/)・[DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/)・[Lambda](https://aws.amazon.com/lambda/pricing/)・[S3](https://aws.amazon.com/s3/pricing/) の公式ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：表やロールの名前（`hinata-practice-…`・`hinata-prod-…`）は固定です。同じアカウント・同じリージョンで 2 人が同時に行うと、ぶつかります。
- **学生の PC**：Terraform 1.15 以上（執筆時点の最新は 1.17.3）・AWS CLI 2.32.0 以上・Python 3.11 以上。09 章だけ Node.js 22 以上が必要です。AWS の provider は大きく、`init` をするフォルダごとに入ります。空き容量と回線に余裕を持たせ、できれば授業の前に 03 章の `init` を済ませてください。
- **なぜ 1.15 以上か**：S3 に置いた state を `aws login` の認証情報で読めるのが、Terraform 1.15 からだからです（公式の変更履歴で確認）。IAM Identity Center だけを使う教室なら、`required_version` をゆるめても動く見込みですが、確かめていません。
- **OpenTofu**：教材は Terraform で書いています。OpenTofu は版の番号が別（執筆時点で 1.13 系）なので、そのままでは `required_version` で止まります。使いたい場合は、`required_version` を OpenTofu の版に合わせて直し、講師が先に通してください。
- **権限**：AdministratorAccess を前提にしています。本番での絞り方は 06 章と 08 章で触れています。
- **途中から合流する学生**：`steps/` の中身を `work/` にコピーして `init` と `apply` を行えば、その章の終わりから始められます。コピーの前に、`work/` の `.tf` ファイルを全部消してください（前の章の `.tf` が残っていると、同じものが二重に定義されます。`terraform.tfstate` は消しません）。07 章の見本は、04 章の状態からでも、何もない状態からでも `apply` できるように書いています（S3 の state を使うので、06 章の準備は必要です）。
- **確かめたこと**：Terraform 1.17.3 と AWS provider 6.75.0 で、全部のフォルダの `fmt` と `validate`、08 章の `terraform test`（5 つとも合格）を実行しました。さらに、PC の中だけで動く AWS のまね（moto）を相手に、03〜08 章と 10 章の `plan`・`apply`・`destroy` を通しで実行しました。本文の予定の数（03・04 章の 2・3・12、05 章の `2 to add, 3 to destroy` と `1 to import`、07 章の 17 など）、state の引っ越し、ロックのエラーは、本文のとおりでした。CDK 版は、型の検査と synth まで確かめています。
- **実機で未確認の部分**：**本物の AWS では、一度も動かしていません**。授業の前に、講師のアカウントで 03〜10 章を一度通してください。とくに、次の点を確かめてください。
  - 掲示板のページが開き、お知らせと画像が出ること
  - 04 章の終わりと、06 章の state の引っ越しの後に、`No changes` になること（まねの AWS は、Lambda のログの設定などを覚えないため、ここは確かめきれていません）
  - 07 章の引っ越しの予定が、追加・変更・削除とも 0 になること（まねの AWS では、追加と削除は 0、変更は上と同じ理由で 1 でした）
  - 10 章の最後に、古い版が残った state のバケットが消えること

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
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |

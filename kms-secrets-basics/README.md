# KMS と Secrets Manager で暗号化とシークレット管理を学ぼう 〜鍵・エンベロープ暗号化・ローテーション〜

![KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の歯科医院「**あおば歯科**」の予約システムには、困りごとが 2 つあります。**予約データの中身を、見せる人を選びたい** こと。そして、外部サービスの **API キーが、プログラムに直接書いてある** ことです。あなたはシステム担当として、鍵とシークレットの管理を整えます。

- **AWS KMS** のキーを作り、**キーポリシー** と **IAM ポリシー** の関係を確かめる
- **エンベロープ暗号化** を Python で動かし、データキーの役割を体験する
- S3 の **SSE-S3・SSE-KMS・DSSE-KMS・SSE-C** を比べ、「**S3 の権限はあるのに読めない**」を起こして、直す
- キーの **ローテーション・無効化・削除待機** を試し、**CloudTrail** で使用履歴を見る
- **Secrets Manager** と **Parameter Store** を使い分け、Lambda で API キーを **取り出し、自動で入れ替える**

> [!CAUTION]
> 患者データも API キーも、**すべてダミー** です。**本物の個人情報・パスワード・API キーを、実習で使わない** でください。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 鍵を作り、使える人を決める | **AWS KMS**（カスタマーマネージドキー・キーポリシー） |
| 2 | ファイルを、データキーで暗号化する | **KMS** の `GenerateDataKey`、Python |
| 3 | 予約データを暗号化して保存する | **Amazon S3**（SSE-KMS・バケットキー・HTTPS の強制） |
| 4 | 受付の人には、中身を見せない | **IAM ロール** とキーの権限 |
| 5 | だれが鍵を使ったかを見る | **AWS CloudTrail**（イベント履歴） |
| 6 | API キーと設定値を預ける | **AWS Secrets Manager**・**Parameter Store** |
| 7 | API キーを取り出す・入れ替える | **AWS Lambda**（Python 3.12） |
| 8 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **保管時** と **転送時** の暗号化の違い
- **AWS 所有キー・AWS マネージドキー・カスタマーマネージドキー** の違いと、**CloudHSM** を選ぶとき（CloudHSM は説明だけ）
- **キーポリシー** と **IAM ポリシー** の関係、**暗号化コンテキスト**
- **エンベロープ暗号化** のしくみ
- S3 の **4 つの暗号化** の選び方と、**バケットキー**
- キーの **自動ローテーション**、**無効化** と **削除待機期間（7〜30 日）**
- **Secrets Manager と Parameter Store** の選び方、**ローテーションの 4 つの手順**
- コンソールで作ったものを **コード（CDK）** で書くと、どこが同じでどこが違うか

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | KMS キーの種類とポリシー、保管時・転送時の暗号化、シークレットの管理とローテーション、最小権限、CloudTrail | 01〜07 |
| 弾力性に優れたアーキテクチャの設計 | 止めずにシークレットを入れ替える、キーの削除とデータの復旧 | 05・06・08 |
| 高性能なアーキテクチャの設計 | エンベロープ暗号化、バケットキー、シークレットのキャッシュ | 03・04・06 |
| コストを最適化したアーキテクチャの設計 | キーとシークレットの月額、バケットキー、Parameter Store との使い分け | 04・06・08 |

> [!NOTE]
> 試験ガイドは改訂されることがあります。受験する前に、AWS 認定の公式ページで確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、保管時と転送時、3 種類のキー、CloudHSM との違い | 20 分 |
| [02 事前準備](docs/02-setup.md) | MFA、作業用のユーザー、予算アラート、CLI と Python | 25 分 |
| [03 KMS の基本：キーとエンベロープ暗号化](docs/03-kms-basics.md) | キーの作成、キーポリシー、`GenerateDataKey`、暗号化コンテキスト | 40 分 |
| [04 S3 の暗号化と「読めない」実験](docs/04-s3-encryption.md) | 4 つの暗号化、KMS の権限の実験、バケットキー、HTTPS の強制 | 50 分 |
| [05 キーの運用](docs/05-key-operations.md) | ローテーション、無効化、削除待機、CloudTrail の使用履歴 | 35 分 |
| [06 シークレットの管理：取り出す・入れ替える](docs/06-secrets.md) | Secrets Manager と Parameter Store、Lambda、ローテーション | 60 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | CDK のコード ①〜⑨、デプロイと動作確認、対応表 | 35 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 消す順番、キーの削除待機とシークレットの復旧期間 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 次に試すこと、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
kms-secrets-basics/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト（quiz.md）
├── images/                       ← 図
├── policies/                     ← 04・06 章で貼り付けるポリシーの JSON
├── lambda/
│   ├── send_reminder/app.py      ← シークレットを取り出して使う（06・07 章）
│   └── rotate_api_key/app.py     ← ダミーの API キーを入れ替える（06・07 章）
├── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts
│   ├── lib/kms-secrets-basics-stack.ts   ← 本体（①〜⑨）
│   └── cdk.json                  ← 設定値（削除待機の日数・ローテーションの間隔）
└── tools/                        ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt          ← boto3・cryptography
    ├── sample_data/              ← ダミーの予約データ
    ├── envelope_encrypt.py       ← エンベロープ暗号化の体験
    ├── s3_encryption_demo.py     ← 暗号化の種類と権限の実験
    ├── key_history.py            ← キーの使用履歴（読むだけ）
    ├── make_dummy_key.py         ← ダミーの API キーを作る（AWS に接続しない）
    └── leftovers.py              ← 消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> **KMS のカスタマーマネージドキー** と **Secrets Manager のシークレット** は、使わなくても、**置いてあるだけで月額がかかります**。KMS キーは **「無効」にしただけでは止まりません**。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

東京リージョンの目安（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 料金の決まり方 | 1 日 | 1 か月放置すると |
|---|---|---|---|
| KMS キー 1 個 | 月 1 USD ほど（時間で割って計算） | 約 5 円 | 約 150 円 |
| 同じキーを 1 回ローテーションしたあと | 1 回目・2 回目で、それぞれ月 1 USD ほど増える | 約 10 円 | 約 300 円 |
| シークレット 1 個 | 月 0.40 USD ほど | 約 2 円 | 約 60 円 |
| **削除待機中の KMS キー・削除予定のシークレット** | 月額はかからない | **0 円** | ― |
| KMS のリクエスト | 1 万回につき 0.03 USD ほど。毎月 2 万回まで無料 | ほぼ 0 円 | ― |
| S3・Lambda・ログ・標準のパラメータ | 使った分 | ほぼ 0 円 | ほぼ 0 円 |

- 実習の全体を 1 日で終え、後片付けまで行えば、**数十円以内** が目安です。
- **AWS CloudHSM は作りません**。1 台で 1 時間 2 USD 弱（1 か月で 20 万円近く）かかります。
- 正確な金額は、[AWS KMS の料金](https://aws.amazon.com/kms/pricing/)・[AWS Secrets Manager の料金](https://aws.amazon.com/secrets-manager/pricing/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：名前は固定です（バケット名だけ学生ごとに変えます）。**1 アカウント・1 リージョンに 1 セット** です。コンソール編と CDK 版は、同時に置けます。
- **やり直しに注意**：削除待機中のキーにはエイリアスが、復旧期間中はシークレットの名前が残ります。同じ日に、同じ名前で作り直すとエラーになります（対処は 08 章）。
- **ほかの授業のキーに注意**：共用のアカウントでは、学生が別のキーの削除を予約しないよう、特に気を付けてください。
- **`aws/s3` の実験**：04 章では、S3 の権限だけのロールでも `aws/s3` のファイルは **読めます**。まちがいではなく、カスタマーマネージドキーとの違いを見せるためのものです。
- **SSE-C**：2026 年 4 月から、新しいバケットでは既定で無効です。04 章で拒否されるのが、想定どおりの結果です。SSE-C のファイルがすでにあるアカウントでも、新しいバケットには新しい既定が適用されます。
- **SecureString** は CloudFormation で作れないので、CDK 版にはありません。
- **待ち時間**：CloudTrail の反映に、数分〜15 分ほどかかります。05 章は、04 章の実験から続けて行うとちょうどよくなります。
- **CDK 版**：`cdk synth` は AWS の認証情報なしで動きます。
- **実機で未確認の部分**：`cdk synth` と、AWS につながない形でのプログラムの動作は確認していますが、**AWS へのデプロイや、コンソールでの操作はしていません**。授業の前に、02〜08 章を通して試してください。特に、次の点を確かめてください。
  - KMS の画面で、キー管理者・キーユーザーを選ばずに作れること、あとからキーユーザーを追加できること
  - 04・05 章の `AccessDenied`・`KMS.DisabledException` などのエラーの表示
  - 06 章の、Lambda のリソースベースのポリシーの画面に **Secrets Manager** があること
  - CDK 版のデプロイ直後に、最初のローテーションが成功すること
  - `cdk destroy` のあと、シークレットが復旧期間なしで消えるかどうか（公式の説明を見つけられていません。`leftovers.py` で確かめられます）

## 姉妹教材

進める順番は [学習ロードマップ](../ROADMAP.md) を見てください。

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
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |

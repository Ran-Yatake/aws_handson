# デスク環境モニターを作ろう 〜AWS IoT 入門ハンズオン〜

![デスク環境モニターを作ろう](images/cover.svg)

机の上の **温度・湿度・CO2 濃度** を 10 秒ごとにクラウドへ送り、

- グラフで見られる **ダッシュボード**
- CO2 が高くなったら届く **「換気しよう！」メール**
- クラウドからデバイスの設定を変えられる **Device Shadow**

を備えた「デスク環境モニター」を、AWS 上に一から作ります。

実機（Raspberry Pi とセンサー）がなくても、付属の **Python シミュレーター** で最後まで進められます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | センサーが MQTT でデータを送る | **AWS IoT Core**（メッセージブローカー） |
| 2 | ルールがデータを Kinesis に流す | **AWS IoT Core**（ルールエンジン） |
| 3 | Lambda がデータをまとめて受け取る | **Amazon Kinesis Data Streams** / **AWS Lambda** |
| 4 | データを時系列で保存する | **Amazon DynamoDB** |
| 5 | CO2 が高いとメールが届く | **Amazon SNS** |
| 6 | ブラウザでグラフを見る | **Amazon API Gateway** / **AWS Lambda** |
| 7 | 送信間隔をクラウドから変える | **AWS IoT Core**（Device Shadow） |

インフラはすべて **AWS CDK (TypeScript)** でコード化されているので、コマンド 1 つで作成・削除できます。

## この教材で学べること

- IoT の基本：**MQTT**、トピック、**X.509 証明書** による認証、ポリシー
- ストリーミングの基本：**Kinesis Data Streams** のシャード、パーティションキー、保持期間
- サーバーレスの基本：**Lambda** のイベントソース、**DynamoDB** のキー設計と TTL
- イベント駆動の通知：**SNS**、しきい値の **ヒステリシス**
- デバイス管理：**Device Shadow**（desired / reported / delta）
- **Infrastructure as Code**：CDK でのリソース定義と後片付け

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 各サービスの役割とデータの流れ | 20 分 |
| [02 事前準備](docs/02-setup.md) | ツールのインストール、AWS の認証、予算アラート | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コードを読んでデプロイ | 30 分 |
| [04 デバイスを接続しよう](docs/04-device.md) | 証明書の発行、シミュレーターから送信 | 30 分 |
| [05 データの流れを確認しよう](docs/05-pipeline.md) | Kinesis → Lambda → DynamoDB を追いかける | 30 分 |
| [06 アラートとダッシュボード](docs/06-alert-dashboard.md) | CO2 メール通知とグラフ表示 | 30 分 |
| [07 Device Shadow で遠隔設定](docs/07-device-shadow.md) | クラウドから送信間隔を変える | 20 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 課金を止めるための削除手順 | 10 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 実機化、機能追加、困ったときの対処 | ― |

## フォルダ構成

```text
iot-desk-monitor/
├── README.md              ← この教材の入り口
├── docs/                  ← 各章の手順書
├── images/                ← 図・イラスト
├── infra/                 ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   └── lib/desk-monitor-stack.ts
├── lambda/
│   ├── processor/index.py ← Kinesis → DynamoDB 保存・CO2 判定
│   └── api/index.py       ← ダッシュボード用 API
├── device/
│   ├── register_device.py   ← 証明書の作成と登録
│   ├── simulator.py         ← センサーのシミュレーター
│   ├── unregister_device.py ← 証明書の削除
│   └── shadow/              ← Device Shadow 用の JSON
└── dashboard/index.html   ← ブラウザで開くダッシュボード
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材では、**使っていなくても時間単位で課金されるリソース**（Kinesis Data Streams のシャード）を作成します。
> 実習が終わったら、必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中（数時間）の費用は、ほとんどの場合 **数十円程度** です。
- Kinesis の 1 シャードを **1 か月放置すると、それだけで 10〜15 USD 程度** かかります。
- IoT Core、Lambda、DynamoDB、SNS、API Gateway は、この教材の規模なら従量課金でごくわずかです。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- 想定リージョンは **東京 (ap-northeast-1)** です。CDK はプロファイルのリージョンを使うので、他のリージョンでも動きます。
- 学生ごとに AWS アカウント（または、少なくともリソース名が衝突しない環境）を用意してください。リソース名（`desk-monitor-stream`、`DeskMonitorReadings` など）は固定なので、同じアカウント・同じリージョンでは 1 人 1 セットしか作れません。
- ダッシュボード用 API は **学習用に認証なし** で作っています。URL を外部に公開しないよう指導してください（発展課題で認証を追加できます）。
- 学校のネットワークで **ポート 8883 が塞がれている** 場合は、シミュレーターを `--port 443` で起動してください。

## 姉妹教材

| 教材 | 主なテーマ |
|---|---|
| [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service で位置を地図に表示する |
| [SNS トレンド分析ボット](../trend-bot/README.md) | Comprehend × OpenSearch で投稿を分析・検索する |
| [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | Kinesis × Flink × Redshift でプレイログを集めて分析する |
| [疑似マーケットのリアルタイムダッシュボード](../market-dashboard/README.md) | Flink × AppSync Events で刻々と変わるデータを配信する |
| [工場ライン異常検知](../factory-digital-twin/README.md) | IoT SiteWise × SageMaker で設備の異常を見つける |
| [Web アクセスログの DWH](../web-log-dwh/README.md) | Firehose × Athena × Redshift でデータレイクと DWH を比べる |
| [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) | Bedrock Knowledge Bases × Guardrails で RAG を作る |
| [オンライン対戦ゲームのマッチングとリーダーボード](../game-matchmaking/README.md) | GameLift Servers × FlexMatch × Valkey で対戦基盤を作る |
| [認証付きのサーバーレス・チームボード](../serverless-auth-app/README.md) | Cognito × API Gateway × WAF でログインと認可を作る |
| [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) | Step Functions × Rekognition × SQS で失敗に強い非同期処理を作る |
| [コンテナで動く Web アプリと CI/CD](../container-cicd/README.md) | ECS on Fargate × CodePipeline でブルー/グリーンデプロイを作る |
| [ライブ配信とリアルタイムチャット](../live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert で配信・チャット・アーカイブを作る |
| [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) | Textract × Bedrock × Step Functions で読み取りと人の確認を作る |
| [AI コールセンター](../ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens で予約窓口を自動化する |
| [わざと壊して学ぶ障害訓練](../chaos-drill/README.md) | Application Signals × AWS FIS で監視・障害注入・復旧を体験する |
| [セキュリティ監視と自動対処](../security-auto-remediation/README.md) | GuardDuty・Config・EventBridge で検知し、Lambda と承認フローで自動修復する |
| [バックアップと災害復旧（DR）訓練](../backup-dr-drill/README.md) | AWS Backup × クロスリージョン × Route 53 フェイルオーバーで東京から大阪へ戻す |
| [複数アカウントを安全に管理しよう](../multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | 【入門】EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | 【入門】サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | 【入門】マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | 【入門】プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | 【入門】S3・CloudFront・OAC・キャッシュ |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | 【入門】EBS・EFS・S3 の違い・マウントターゲット・スナップショット |
| [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | 【入門】Lambda・API Gateway（HTTP API）・DynamoDB |
| [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | 【入門】ユーザー・グループ・ロール・ポリシーと最小権限 |
| [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | 【入門】キュー・DLQ・FIFO・ファンアウト・再試行 |
| [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | 【入門】メトリクス・ログ・アラーム・ダッシュボード |
| [DynamoDB のテーブル設計を学ぼう](../dynamodb-basics/README.md) | 【入門】パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| [ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) | 【入門】ECR・タスク定義・サービス・ALB・自動復旧 |
| [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | 【入門】キーポリシー・エンベロープ暗号化・ローテーション |
| [S3 を使いこなそう](../s3-storage-management/README.md) | 【入門】ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | 【入門】DNS・証明書・ルーティングポリシー・ヘルスチェック |
| [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | 【入門】スケジュール・分岐・リトライ・承認待ち |
| [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | 【入門】Budgets・Cost Explorer・購入オプション・無駄探し |
| [VPC 同士をつなごう](../vpc-connectivity/README.md) | 【入門】ピアリング・Transit Gateway・PrivateLink |
| [CDK 入門：AWS の構成をコードで育てよう](../cdk-basics/README.md) | 【入門】Construct・cdk diff・テスト・環境分け・ロールバック |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |

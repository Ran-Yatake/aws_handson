# 位置情報トラッキングを作ろう 〜Amazon Location Service 入門ハンズオン〜

![位置情報トラッキングを作ろう](images/cover.svg)

配送バイク（または散歩中のあなた）の **位置情報** を 5 秒ごとにクラウドへ送り、

- 走った軌跡が分かる **地図ダッシュボード**
- お客様の場所に **到着・出発したらメールで通知**
- 到着・出発の **記録（ログ）**

を備えた「配送トラッキングシステム」を、AWS 上に一から作ります。

実機（GPS 付きの端末）がなくても、東京駅周辺のルートを走る **Python シミュレーター** で最後まで進められます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | デバイスが MQTT で位置を送る | **AWS IoT Core** |
| 2 | ルールが位置をトラッカーに書き込む | **AWS IoT Core**（ルールエンジン）→ **Amazon Location Service**（トラッカー） |
| 3 | 「柵」の中か外かを自動で判定する | **Amazon Location Service**（ジオフェンス） |
| 4 | 柵に出入りしたイベントが届く | **Amazon EventBridge** |
| 5 | イベントを記録し、メールで知らせる | **AWS Lambda** / **Amazon DynamoDB** / **Amazon SNS** |
| 6 | ブラウザで軌跡と記録を見る | **Amazon API Gateway** / **AWS Lambda** |
| 7 | 地図を表示する | **Amazon Location Service**（Maps と API キー） |

インフラはすべて **AWS CDK (TypeScript)** でコード化されているので、コマンド 1 つで作成・削除できます。

## この教材で学べること

- 位置情報の基本：**緯度・経度**、GeoJSON の座標の順番、距離の計算
- **Amazon Location Service**：トラッカー、ジオフェンス、地図 (Maps)、API キー
- IoT の基本：**MQTT**、**X.509 証明書**、ルールの **代入テンプレート**
- イベント駆動：**EventBridge** のイベントパターンとルール
- サーバーレス：**Lambda**、**DynamoDB**、**SNS**、**API Gateway**
- **Web 地図**：MapLibre GL JS で地図・図形・軌跡を描く

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 各サービスの役割、緯度・経度の基礎 | 25 分 |
| [02 事前準備](docs/02-setup.md) | ツールのインストール、AWS の認証、予算アラート | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コードを読んでデプロイ | 30 分 |
| [04 ジオフェンスを作ろう](docs/04-geofences.md) | 地図上に「仮想の柵」を登録 | 20 分 |
| [05 デバイスから位置を送ろう](docs/05-device.md) | 証明書の発行、シミュレーターから送信、トラッカーで確認 | 30 分 |
| [06 到着・出発を通知しよう](docs/06-geofence-events.md) | EventBridge → Lambda → メール | 30 分 |
| [07 地図ダッシュボード](docs/07-map-dashboard.md) | API キーで地図を表示し、軌跡を描く | 30 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 課金を止めるための削除手順 | 10 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | スマホ・実機化、機能追加、困ったときの対処 | ― |

## フォルダ構成

```text
location-tracker/
├── README.md                ← この教材の入り口
├── docs/                    ← 各章の手順書
├── images/                  ← 図・イラスト
├── infra/                   ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   └── lib/location-tracker-stack.ts
├── lambda/
│   ├── geofence_handler/index.py ← 到着・出発イベントの記録と通知
│   └── api/index.py              ← ダッシュボード用 API
├── device/
│   ├── register_device.py   ← 証明書の作成と登録
│   ├── geofences.json       ← ジオフェンスの定義
│   ├── geofences.py         ← ジオフェンスの登録・一覧・削除
│   ├── simulator.py         ← GPS シミュレーター
│   └── unregister_device.py ← 証明書の削除
└── dashboard/index.html     ← ブラウザで開く地図ダッシュボード
```

## 費用について（必ず読んでください）

> [!WARNING]
> Amazon Location Service は **使った回数に応じて課金** されます（位置の更新、ジオフェンスの判定、地図タイルの取得など）。
> シミュレーターや地図ダッシュボードを **動かしっぱなしにしない** でください。実習が終わったら、必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- シミュレーターは 5 秒に 1 回（1 時間で 720 回）位置を送ります。実習中（数時間）の費用は、ほとんどの場合 **数十円程度** です。
- この教材には、時間単位で課金されるリソースはありません。それでも、**使わなくなったら削除する** 習慣をつけましょう。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- 想定リージョンは **東京 (ap-northeast-1)** です。Amazon Location Service が使えるリージョンであれば、他のリージョンでも動きます。
- リソース名（`DeliveryTracker`、`DeliveryGeofences`、`TrackerGeofenceEvents` など）は固定なので、同じアカウント・同じリージョンでは 1 人 1 セットしか作れません。
- ダッシュボード用 API は **学習用に認証なし** です。地図の API キーも HTML に入れて使います。URL やキーを外部に公開しないよう指導してください。
- 学校のネットワークで **ポート 8883 が塞がれている** 場合は、シミュレーターを `--port 443` で起動してください。
- シミュレーターのルートは実在の地名を使っていますが、**道路に沿わず直線で移動** します（皇居の中も通ります）。

## 姉妹教材

| 教材 | 主なテーマ |
|---|---|
| [デスク環境モニター](../iot-desk-monitor/README.md) | IoT Core × Kinesis でセンサーのデータを集める |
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

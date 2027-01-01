# AWS ハンズオン教材集

AWS のサービスを組み合わせて、実際に動くシステムを作りながら学ぶ日本語のハンズオン教材です。
入門編はマネジメントコンソールで手を動かし、最後に同じ構成を CDK（TypeScript）で作って答え合わせをします（CDK 入門だけは、はじめからコードで進めます）。応用編は主に CDK でインフラを構築し、Lambda やツールは Python で書かれています。章ごとの手順書（Markdown）と構成図（SVG）が付いています。

> [!CAUTION]
> 教材の手順を実行すると AWS の料金が発生します。必ず自分の学習用アカウントで行い、各教材の「後片付け」の章に従ってリソースを削除してください。

> [!TIP]
> どれから始めるか迷ったら、[学習ロードマップ](ROADMAP.md) を見てください。進める順番と、目的別の選び方をまとめています。

## 教材一覧

### 入門編（SAA レベル・マネジメントコンソール中心）

はじめて AWS を触る人向けです。進める順番は [学習ロードマップ](ROADMAP.md) を見てください。

| 教材 | テーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](vpc-network-basics/README.md) | サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](alb-autoscaling/README.md) | マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](rds-two-tier/README.md) | プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](s3-cloudfront-site/README.md) | S3・CloudFront・OAC・キャッシュ |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](efs-shared-storage/README.md) | EBS・EFS・S3 の違い・マウントターゲット・スナップショット |
| [Lambda と API Gateway ではじめるサーバーレス API](serverless-api-basics/README.md) | Lambda・API Gateway（HTTP API）・DynamoDB |
| [IAM で安全な権限設計を学ぼう](iam-basics/README.md) | ユーザー・グループ・ロール・ポリシーと最小権限 |
| [SQS と SNS でシステムを疎結合にしよう](sqs-sns-decoupling/README.md) | キュー・DLQ・FIFO・ファンアウト・再試行 |
| [CloudWatch で監視とアラートを始めよう](cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード |
| [DynamoDB のテーブル設計を学ぼう](dynamodb-basics/README.md) | パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| [ECS と Fargate ではじめるコンテナ](ecs-fargate-basics/README.md) | ECR・タスク定義・サービス・ALB・自動復旧 |
| [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](kms-secrets-basics/README.md) | キーポリシー・エンベロープ暗号化・ローテーション |
| [S3 を使いこなそう](s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| [Route 53 と ACM で独自ドメインと HTTPS を使おう](route53-acm-https/README.md) | DNS・証明書・ルーティングポリシー・ヘルスチェック |
| [EventBridge と Step Functions で業務を自動化しよう](eventbridge-stepfunctions-basics/README.md) | スケジュール・分岐・リトライ・承認待ち |
| [AWS のコストを見える化して減らそう](cost-optimization-basics/README.md) | Budgets・Cost Explorer・購入オプション・無駄探し |
| [VPC 同士をつなごう](vpc-connectivity/README.md) | ピアリング・Transit Gateway・PrivateLink |
| [CDK 入門：AWS の構成をコードで育てよう](cdk-basics/README.md) | Construct・cdk diff・テスト・環境分け・ロールバック |

### 応用編（CDK で構築）

| 教材 | テーマ |
|---|---|
| [デスク環境モニター](iot-desk-monitor/README.md) | AWS IoT 入門 |
| [位置情報トラッキング](location-tracker/README.md) | Amazon Location Service 入門 |
| [SNS トレンド分析ボット](trend-bot/README.md) | ストリーム処理 × AI × 検索エンジン |
| [ゲームのプレイログ分析基盤](game-log-analytics/README.md) | ストリーム処理 × データウェアハウス |
| [リアルタイム株価風ダッシュボード](market-dashboard/README.md) | Kinesis × Managed Service for Apache Flink × AppSync Events |
| [工場ラインの異常検知シミュレーション](factory-digital-twin/README.md) | IoT × デジタルツイン × 機械学習 |
| [Web アクセスログの分析基盤](web-log-dwh/README.md) | データレイク vs DWH |
| [社内手順書 Q&A アシスタント](manual-qa-assistant/README.md) | Amazon Bedrock で RAG 入門 |
| [オンライン対戦のマッチングとリーダーボード](game-matchmaking/README.md) | GameLift Servers × ElastiCache for Valkey |
| [認証付きのチームボード](serverless-auth-app/README.md) | Cognito × API Gateway（JWT）× DynamoDB |
| [画像投稿アプリの非同期処理パイプライン](image-pipeline/README.md) | S3 署名付き URL × EventBridge × Step Functions × Rekognition |
| [コンテナで動く Web アプリと CI/CD](container-cicd/README.md) | ECS on Fargate × CodePipeline × ブルー/グリーンデプロイ |
| [ライブ配信とリアルタイムチャット](live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert |
| [書類の自動読み取りと承認ワークフロー](document-workflow/README.md) | Textract × Bedrock × Step Functions |
| [AI コールセンター](ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens |
| [わざと壊して学ぶ障害訓練](chaos-drill/README.md) | Application Signals × AWS FIS |
| [セキュリティ監視と自動対処](security-auto-remediation/README.md) | GuardDuty・Config × EventBridge × 自動修復 |
| [バックアップと災害復旧（DR）訓練](backup-dr-drill/README.md) | AWS Backup × クロスリージョン × Route 53 フェイルオーバー |
| [複数アカウントを安全に管理しよう](multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| [GitHub Actions で自動デプロイしよう](github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| [古いサーバーを AWS へ引っ越そう](onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |

### 総合演習と模擬試験

入門編を終えた人の腕試しです。手順を写すのではなく、自分で考えて進めます。

| 教材 | テーマ |
|---|---|
| [トラブルシューティング演習：壊れた AWS を直そう](troubleshooting-drill/README.md) | わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [総合演習：要件から設計して作ろう](capstone-challenge/README.md) | 要件書だけから設計・構築・採点まで行う卒業課題 |
| [SAA 模擬試験：65 問で実力を測ろう](saa-mock-exam/README.md) | 自作の 65 問・130 分。採点と、弱点の復習まで |

## 使い方

1. 興味のある教材のフォルダを開き、`README.md` から読み始めてください。
2. `docs/` の章を 01 から順に進めます。
3. 最後に必ず「後片付け」の章でリソースを削除してください。

登場する会社名・人物・データはすべて架空のものです。

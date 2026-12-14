# AWS ハンズオン教材集

AWS のサービスを組み合わせて、実際に動くシステムを作りながら学ぶ日本語のハンズオン教材です。
各教材は CDK（TypeScript）でインフラを構築し、Lambda やツールは Python で書かれています。章ごとの手順書（Markdown）と構成図（SVG）が付いています。

> [!CAUTION]
> 教材の手順を実行すると AWS の料金が発生します。必ず自分の学習用アカウントで行い、各教材の「後片付け」の章に従ってリソースを削除してください。

## 教材一覧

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

## 使い方

1. 興味のある教材のフォルダを開き、`README.md` から読み始めてください。
2. `docs/` の章を 01 から順に進めます。
3. 最後に必ず「後片付け」の章でリソースを削除してください。

登場する会社名・人物・データはすべて架空のものです。

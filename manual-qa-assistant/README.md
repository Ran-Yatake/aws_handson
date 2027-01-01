# 社内手順書 Q&A アシスタントを作ろう 〜Amazon Bedrock ではじめる RAG 入門ハンズオン〜

![社内手順書 Q&A アシスタントを作ろう](images/cover.svg)

社内の **業務手順書**（経費精算・出張・休暇・PC の貸し出し・情報セキュリティなど）に、

- **検索（Amazon Bedrock Knowledge Bases + Amazon S3 Vectors）** で、質問に関係する部分を探し
- **生成 AI（Claude）** が、その部分だけを根拠に答え
- 回答には **出典（[1] [2]）** を付けて、根拠を人が確かめられるようにし
- **ガードレール（Amazon Bedrock Guardrails）** で、答えてはいけない質問や個人情報、根拠のない回答を止める

「社内手順書 Q&A アシスタント」を、AWS 上に一から作ります。生成 AI に社内の資料を調べさせてから答えさせるしくみを **RAG（検索拡張生成）** と呼びます。

データは、架空の会社「**株式会社ほしまめ工房**」の業務手順書 10 本を使います。RAG が間違えやすい「数値・条件分岐・複数の文書・紛らわしい言葉・書かれていないこと・改定された値」をわざと入れてあり、**どこで間違えるか** を評価しながら学べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | 手順書（Markdown）とメタデータをアップロードする | **Amazon S3** |
| 2 | 取り込みジョブが手順書をチャンクに分ける | **Amazon Bedrock Knowledge Bases** |
| 3 | チャンクをベクトルに変える（埋め込み） | **Amazon Titan Text Embeddings V2** |
| 4 | ベクトルを保存する | **Amazon S3 Vectors** |
| 5 | チャット画面から質問を送る | **Amazon API Gateway**（HTTP API）+ **AWS Lambda** |
| 6 | 質問に近いチャンクを検索する | **Bedrock Knowledge Bases**（Retrieve API） |
| 7 | チャンクと質問から回答を作り、チェックする | **Claude Haiku 5.5**（Converse API・`jp.` 推論プロファイル）+ **Amazon Bedrock Guardrails** |

## この教材で学べること

- **RAG** のしくみ（チャンク分割・埋め込み・ベクトル検索・回答生成）
- **ベクトルストア** の選び方（S3 Vectors と OpenSearch Serverless、マネージド型ナレッジベースの比較）
- **Knowledge Bases** の取り込み（同期）と、メタデータによる絞り込み
- **Retrieve**・**RetrieveAndGenerate**・**Converse** の使い分けと、プロンプトの書き方
- **クロスリージョン推論プロファイル**（`jp.`）でのモデルの呼び出しと、モデルの利用開始の手順
- **Guardrails** による禁止トピック・個人情報のマスキング・グラウンディングチェック
- 質問セットと採点ワークシートによる **RAG の評価**
- **AWS CDK (TypeScript)** の L1 コンストラクトでのインフラ構築

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | RAG とは、各サービスの役割、ベクトルストアの比較 | 25 分 |
| [02 事前準備](docs/02-setup.md) | ツール、AWS の認証、予算アラート、**モデルの利用開始** | 35 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑨ を読んでデプロイ | 40 分 |
| [04 手順書をナレッジベースに取り込もう](docs/04-knowledge-base.md) | メタデータ、チャンク分割、埋め込み、同期と再同期 | 45 分 |
| [05 検索と回答生成のしくみ](docs/05-retrieve-generate.md) | 3 つの API の比較、プロンプトの書き換え | 45 分 |
| [06 チャット画面で出典を表示しよう](docs/06-chat-ui.md) | ブラウザの画面、出典の表示、XSS 対策 | 25 分 |
| [07 ガードレールで守り、評価で測ろう](docs/07-guardrails-evaluation.md) | ガードレールの動作確認、採点ワークシートで評価 | 60 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 削除と確認、費用のかかり方 | 15 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | マネージド型ナレッジベース、モデルの変更、困ったときの対処 | ― |

## フォルダ構成

```text
manual-qa-assistant/
├── README.md                 ← この教材の入り口
├── docs/                     ← 各章の手順書
├── images/                   ← 図・イラスト
├── infra/                    ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   ├── lib/manual-qa-stack.ts
│   └── cdk.json              ← 設定値（モデル ID・チャンクの大きさなど）
├── lambda/qa/
│   ├── app.py                ← API の入り口（POST /ask）
│   ├── rag.py                ← 検索・回答生成・ガードレール
│   └── prompt.py             ← AI への指示文（プロンプト）
├── manuals/                  ← 架空の会社の業務手順書 10 本 + メタデータ
├── evaluation/questions.json ← 評価用の質問 27 問（期待する答え付き）
├── tools/
│   ├── check_models.py       ← モデルの利用開始の確認
│   ├── sync_manuals.py       ← 手順書のアップロードと同期
│   ├── ask.py                ← API に質問する
│   ├── evaluate.py           ← 評価用の質問をまとめて実行し、採点用の CSV を作る
│   └── stack_outputs.py      ← スタックの出力を読み込むヘルパー
└── chat/index.html           ← ブラウザで開くチャット画面
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材では、**使っていなくても時間単位で課金されるリソースは作りません**（ベクトルストアには、時間課金のある OpenSearch Serverless ではなく S3 Vectors を使います）。
> ただし、**API に認証がない** ため、URL を知っている人に使われると、そのたびに生成 AI の費用がかかります。
> 実習が終わったら、**その日のうちに** 必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中の費用は、ほとんどの場合 **数十円〜数百円程度** です。主なものは Claude（回答生成）のトークン料金です。
- 埋め込み（Titan）、ガードレール、S3 Vectors、Lambda、API Gateway は、この教材の量ならごくわずかです。
- `evaluate.py` を何度も実行すると、そのぶん生成 AI の費用が増えます。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- 想定リージョンは **東京 (ap-northeast-1)** です。回答生成には **`jp.anthropic.claude-haiku-5-5`**（日本国内のリージョンだけで処理する推論プロファイル）を使います。`jp.` のプロファイルは東京・大阪からしか呼べないため、リージョンは `cdk.json` の `region` で固定しています。
- **モデルの利用開始**：モデルは初回の呼び出しで自動的に利用開始されますが、初回の呼び出しには AWS Marketplace の権限が必要で、Lambda のロールには付けていません。**デプロイの前に 02 章の `check_models.py` を必ず実行** させてください（Claude Haiku 5.5 ではユースケースのフォームは不要。古い世代の Claude に変える場合は必要）。
- **ガードレールの日本語対応**：日本語の禁止トピック・コンテンツフィルタには Standard 階層が必要で、Standard 階層はクロスリージョン推論（`apac.guardrail.v1:0`）が前提です。**ガードレールの処理は東京以外のアジア太平洋のリージョンでも行われる** ことを、必要に応じて受講者に説明してください。
- **グラウンディングチェックの階層**：2026 年 12 月時点の CloudFormation では、コンテキストグラウンディングの階層を指定できないため、07 章で **コンソールから Standard に切り替える** 手順にしています。アプリはガードレールの `DRAFT` を使うので、切り替えはすぐに反映されます（本番では番号付きのバージョンを使う旨を WARNING で説明）。
- **思考モード**：Claude の新しい世代は思考モード（adaptive thinking）が既定で有効なため、`cdk.json` の `generationAdditionalFields` でオフにしています。モデルを変更して `ValidationException` になる場合は `{}` にしてください。
- リソース名（`manual-qa-assistant-*`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません。
- 本番の RAG では、AWS は **マネージド型ナレッジベース** を第一の選択肢としています。この教材は、しくみ（チャンク分割・埋め込み・ベクトルストア）を理解するために、あえて自分で管理するタイプのナレッジベース + S3 Vectors を使っています（01 章・09 章で説明）。
- 2026 年 12 月時点で、この教材で使うモデル・サービスに提供終了の予定はありません。モデルには提供終了日（EOL）があるので、実施前に Bedrock のモデルのライフサイクルのページを確認してください。
- 生成 AI の回答は毎回少しずつ変わります。章の中の出力例は一例です。

## 姉妹教材

| 教材 | 主なテーマ |
|---|---|
| [デスク環境モニター](../iot-desk-monitor/README.md) | IoT Core × Kinesis でセンサーのデータを集める |
| [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service で位置を地図に表示する |
| [SNS トレンド分析ボット](../trend-bot/README.md) | Comprehend × OpenSearch で投稿を分析・検索する |
| [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | Kinesis × Flink × Redshift でプレイログを集めて分析する |
| [疑似マーケットのリアルタイムダッシュボード](../market-dashboard/README.md) | Flink × AppSync Events で刻々と変わるデータを配信する |
| [工場ライン異常検知](../factory-digital-twin/README.md) | IoT SiteWise × SageMaker で設備の異常を見つける |
| [Web アクセスログの DWH](../web-log-dwh/README.md) | Firehose × Athena × Redshift でデータレイクと DWH を比べる |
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

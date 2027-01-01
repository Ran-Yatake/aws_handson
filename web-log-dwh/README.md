# Web アクセスログの分析基盤を作ろう 〜データレイク vs DWH 比較ハンズオン〜

![Web アクセスログの分析基盤を作ろう](images/cover.svg)

架空の EC サイト **「ほしぞら雑貨店」** のアクセスログを、

- **Amazon Data Firehose** で集めて、**S3** に **Parquet（列指向の形式）** で保存する（**データレイク**）
- **AWS Glue** の Crawler で「どんなデータか」を自動で調べて、**データカタログ** に登録する
- **Amazon Athena** で、S3 のファイルに **そのまま SQL** を投げて分析する（PV・UU・人気ページ・エラー率・ファネル）
- 同じデータを **Amazon Redshift Serverless**（**データウェアハウス = DWH**）にも入れて、**速さ・料金・使い勝手を比べる**

という、Web サービスの「ログ分析基盤」を AWS 上に一から作ります。

アクセスログは、学生の PC の Python スクリプトで **約 45 万行（7 日分）** を生成して送ります。昼と夜にアクセスが多い、週末は多い、購入まで進むほど人が減る、ある日の夜に障害が起きている…といった **本物らしい特徴** を持たせてあるので、SQL で「発見」する楽しさを味わえます。API Gateway + Lambda で作った **小さな本物のサイト** もあり、自分のアクセスがログになって分析できるところまで体験できます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | アクセスログを生成して送る（約 45 万行）／ブラウザで自作サイトにアクセスする | 学生の PC（Python）／**Amazon API Gateway** + **AWS Lambda** |
| 2 | ログを受け取ってためる | **Amazon Data Firehose**（Parquet 用・JSON 用の 2 本） |
| 3 | 日付ごとのフォルダ (`dt=YYYY-MM-DD/`) に分けて保存する | **Amazon S3**（データレイク） |
| 4 | ファイルを調べて、テーブルとパーティションを登録する | **AWS Glue** Crawler / Data Catalog |
| 5 | S3 のファイルに直接 SQL で分析する | **Amazon Athena** |
| 6 | DWH に取り込んで（COPY）分析する／S3 を直接読む（Spectrum） | **Amazon Redshift Serverless** |

インフラはすべて **AWS CDK (TypeScript)** でコード化されているので、コマンド 1 つで作成・削除できます。

## この教材で学べること

- **データレイクと DWH の違い**：「S3 にためてそのまま分析」と「DWH に取り込んで分析」の長所・短所
- **ストリーミングの取り込み**：Firehose のバッファ、**JSON → Parquet の形式変換**、**動的パーティショニング**
- **列指向フォーマット**：Parquet にすると、なぜ **スキャン量が減り、速く、安くなる** のか（実測して比べる）
- **データカタログ**：Glue Crawler によるスキーマの推定とパーティションの登録
- **ログ分析の SQL**：PV / UU、人気ページ、エラー率、時間帯別、**ファネル分析**、流入元分析
- **DWH の基本**：Redshift Serverless の RPU、COPY、**Redshift Spectrum**、ソートキーと分散スタイル
- **料金のしくみ**：スキャン量課金（Athena）、RPU 時間課金（Redshift Serverless）、DPU 時間課金（Glue）、データ量課金（Firehose・S3）

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | データレイクと DWH、行指向と列指向、各サービスの役割 | 30 分 |
| [02 事前準備](docs/02-setup.md) | ツールのインストール、AWS の認証、予算アラート、Python の準備 | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コードを読んでデプロイ（**約 10〜15 分**） | 40 分 |
| [04 アクセスログを集めよう (Firehose)](docs/04-ingest.md) | ログの設計、生成スクリプトで約 45 万行を送信、自作サイトにアクセス | 40 分 |
| [05 Glue と Athena で分析しよう](docs/05-athena.md) | Crawler でテーブルを作り、PV・エラー率・ファネルを SQL で分析 | 60 分 |
| [06 JSON と Parquet を比べよう](docs/06-format-compare.md) | 同じデータでスキャン量・速度・料金を実測して比べる | 40 分 |
| [07 Redshift Serverless と比べよう](docs/07-redshift.md) | COPY・Spectrum・ソートキー、比較ワークシートの記入 | 60 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 課金を止めるための削除手順 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | パーティション射影、Iceberg、可視化、困ったときの対処 | ― |

## フォルダ構成

```text
web-log-dwh/
├── README.md                ← この教材の入り口
├── docs/                    ← 各章の手順書
├── images/                  ← 図・イラスト
├── infra/                   ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   └── lib/web-log-dwh-stack.ts
├── lambda/site/app.py       ← 自作サイト「ほしぞら雑貨店」（ページを返して、ログを Firehose に送る）
├── tools/
│   ├── generate_logs.py     ← アクセスログを生成して Firehose に送る
│   ├── compare_formats.py   ← JSON と Parquet のサイズ・スキャン量を比べる
│   └── requirements.txt
└── sql/
    ├── athena/              ← Athena の分析 SQL（「保存済みクエリ」として自動で登録される）
    └── redshift/            ← Redshift 用の SQL（テーブル作成・COPY・Spectrum・比較クエリ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材のサービスは、ほとんどが **使った量に応じて課金（従量課金）** されます。「置いておくだけで 1 時間ごとに課金」されるものは基本的にありませんが、次の点に注意してください。
> - **Amazon Redshift Serverless**：クエリを実行している間、**RPU 時間** で課金されます。**1 回のクエリでも最低 60 秒ぶん** の料金がかかり、負荷に応じて RPU が自動で増えることもあります。07 章で **使用量の上限 (Max RPU-hours)** を必ず設定してください。
> - **Amazon Athena**：**スキャンしたデータ量** で課金されます（1 クエリ最低 10 MB）。JSON のテーブルに何度も `SELECT *` をすると、Parquet の何倍もの料金になります。
> - **AWS Glue Crawler**：実行した時間（**DPU 時間**）で課金されます。**1 回の実行ごとに最低 10 分ぶん** の料金がかかるので、何度も実行しないようにしましょう。
> - **Amazon Data Firehose**：受け取ったデータ量で課金されます（**1 レコードごとに 5 KB 単位で切り上げ**）。形式変換・動的パーティショニングにも、それぞれ料金がかかります。
> - **S3・Redshift のストレージ・Secrets Manager**：置いてあるだけで、少しずつ（月単位で）課金されます。
>
> 実習が終わったら、**その日のうちに** 必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中（数時間、教材どおりの量）の費用は、ほとんどの場合 **数十円〜数百円程度** です。
- 放置しても大きくは増えにくい構成ですが、**ストレージの料金は毎月かかり続けます**。また、生成スクリプトを何度も実行したり、`--sessions-per-day` を大きくしたりすると、Firehose・Athena の料金が増えます。
- Redshift Serverless は、初めて使うアカウントで **無料トライアルのクレジット** が使える場合があります。条件は公式ページで確認してください。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- 想定リージョンは **東京 (ap-northeast-1)** です。東京では Redshift Serverless の **最小ベース容量 4 RPU** が使えます（2025 年に追加。それ以前は 8 RPU）。他のリージョンで使う場合は、4 RPU に対応しているかを確認してください。
- リソース名（`weblog-dwh-parquet`、`weblog_db`、`weblog-dwh-data-<アカウントID>` など）は固定です。**1 アカウント・1 リージョンにつき 1 セット** しか作れません。S3 バケット名にはアカウント ID が入ります。
- **デプロイは約 10〜15 分**（Redshift Serverless の作成に時間がかかる）、**削除は約 10〜15 分** です。授業の最初にデプロイを始めて、その間に 01 章の解説をするのがおすすめです。
- サービス名の変更：**Amazon Kinesis Data Firehose → Amazon Data Firehose**（2024 年）。CDK のモジュール名は `aws-kinesisfirehose` のままです。BI ツールの **Amazon QuickSight は Amazon Quick Suite の一部（Amazon Quick Sight）** になりました（2025 年）。この教材の主要サービスに、提供終了・新規受付停止の予定は見つかっていません（2026 年 12 月時点で確認）。
- Athena には、S3 バケットを用意せずに結果を保存できる **マネージドクエリ結果** という機能もあります。この教材では「結果も S3 に置かれる」ことを体験するため、あえて **自分の S3 バケット** を結果の保存先にしています。
- 自作サイトの API は **学習用に認証なし** です。URL を外部に公開しないよう指導してください。サイトのログでは IP アドレスの末尾を 0 にしています（個人情報への配慮の例として 04 章で説明）。
- Firehose の **動的パーティショニングと Parquet 変換の組み合わせ**、Glue Crawler のテーブル名（`access_logs_parquet` / `access_logs_json`）は、初回の授業の前に講師のアカウントで一度通しで確認してください（09 章のトラブルシューティングも参照）。
- Lake Formation で Data Catalog の権限を管理しているアカウントでは、Crawler・Athena・Redshift Spectrum に Lake Formation の権限付与が別途必要になることがあります。

## 姉妹教材

| 教材 | 主なテーマ |
|---|---|
| [デスク環境モニター](../iot-desk-monitor/README.md) | IoT Core × Kinesis でセンサーのデータを集める |
| [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service で位置を地図に表示する |
| [SNS トレンド分析ボット](../trend-bot/README.md) | Comprehend × OpenSearch で投稿を分析・検索する |
| [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | ゲームのプレイログを集めて分析する |
| [疑似マーケットのリアルタイムダッシュボード](../market-dashboard/README.md) | 刻々と変わるデータをリアルタイムに可視化する |
| [工場ライン異常検知](../factory-digital-twin/README.md) | 工場ラインのデータから異常を見つける |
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

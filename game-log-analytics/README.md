# ゲームのプレイログ分析基盤を作ろう 〜ストリーム処理 × データウェアハウス入門ハンズオン〜

![ゲームのプレイログ分析基盤を作ろう](images/cover.svg)

架空のゲーム「**ほしくずアイランド**」のプレイヤーが、移動・敵の撃破・死亡・ログイン / ログアウト・課金…と、次々に **プレイログ** を送ってきます。このログを使って、

- **いま、どのエリアでプレイヤーが倒されまくっているか**（直近 1 分の死亡多発エリア）を **リアルタイム** に集計する
- 生ログを **データレイク（S3）** に貯めて、**データウェアハウス（Redshift Serverless）** で **SQL** 分析する
- 「始めた人の何 % が 7 日後も遊んでいるか（**リテンション率**）」「どこでやめてしまったか（**離脱ポイント**）」を突き止めて、グラフにする

という、ゲーム会社の運営チームが使うような **プレイログ分析基盤** を AWS 上に一から作ります。

ゲームは Python で書いた **シミュレーター** が再現するので、本物のゲームやスマートフォンは必要ありません。マップ・モンスター・アイテムはすべて架空のもので、実在のゲームとは関係ありません。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | ゲームのシミュレーターがプレイログを送る | **Amazon Kinesis Data Streams** |
| 2 | 直近 1 分の死亡数をエリアごとに集計する（タンブリング / スライディングウィンドウ） | **Amazon Managed Service for Apache Flink**（PyFlink・Flink SQL） |
| 3 | 集計結果を受け取って保存する | **Kinesis Data Streams** → **AWS Lambda** → **Amazon DynamoDB** |
| 4 | 死亡多発エリアをマップで表示する | 学生の PC のスクリプト（`watch_hot_areas.py`） |
| 5 | 生ログを日付ごとのフォルダに保存する | **Amazon Data Firehose** → **Amazon S3** |
| 6 | 過去 14 日分のプレイログを置く | **Amazon S3**（学生の PC から直接アップロード） |
| 7 | 取り込んでスタースキーマを作り、SQL で分析する | **Amazon Redshift Serverless**（COPY・Redshift Spectrum）/ **AWS Glue データカタログ** |
| 8 | 分析結果をグラフにする | **Redshift クエリエディタ v2**（任意で **Amazon Quick Sight**） |

インフラはすべて **AWS CDK (TypeScript)** でコード化されているので、コマンド 1 つで作成・削除できます。

## この教材で学べること

- **ストリーム処理の基本**：Kinesis Data Streams で、1 つのデータを複数の読み手（Flink と Firehose）が使う
- **ウィンドウ集計**：Flink SQL の **タンブリング** と **スライディング（ホッピング）** ウィンドウ、**イベント時刻** と **ウォーターマーク**
- **ホットパスとコールドパス**：「いま」を見る仕組みと「後からじっくり」分析する仕組みの使い分け
- **データレイク**：Firehose で S3 に **Hive 形式のパーティション**（`dt=2026-12-08/`）で保存する
- **データウェアハウス**：Redshift Serverless の **COPY** と **Spectrum（外部テーブル）** のちがい
- **データモデリング**：**スタースキーマ**（ファクトとディメンション）
- **ゲーム分析の定番指標**：DAU、**コホート別リテンション率**、**離脱ポイント**、課金の分析
- **コストを意識した運用**：時間課金のサービスを「使うときだけ動かす」

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 各サービスの役割、ホットパスとコールドパス | 20 分 |
| [02 事前準備](docs/02-setup.md) | ツールのインストール、AWS の認証、予算アラート、Flink のコネクタの準備 | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コードを読んでデプロイ（**Redshift Serverless の作成に 5〜15 分**） | 40 分 |
| [04 プレイログを流そう](docs/04-stream-logs.md) | シミュレーター、Kinesis、Firehose → S3、過去データのアップロード | 30 分 |
| [05 Flink でリアルタイム集計しよう](docs/05-flink-window.md) | ウィンドウ集計、ウォーターマーク、死亡多発エリアのマップ表示 | 50 分 |
| [06 Redshift Serverless に取り込もう](docs/06-redshift.md) | COPY、Spectrum、スタースキーマ | 50 分 |
| [07 SQL で分析して可視化しよう](docs/07-analyze-visualize.md) | リテンション率・離脱ポイント、クエリエディタ v2 のグラフ、Quick Sight（任意） | 50 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 課金を止めるための削除手順 | 30 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | Parquet 化、アラート、困ったときの対処 | ― |

## フォルダ構成

```text
game-log-analytics/
├── README.md                ← この教材の入り口
├── docs/                    ← 各章の手順書
├── images/                  ← 図・イラスト
├── infra/                   ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   ├── lib/game-log-analytics-stack.ts
│   └── cdk.json             ← AZ・Redshift の容量の設定
├── flink/
│   ├── main.py              ← Flink アプリ（PyFlink + Flink SQL）
│   └── lib/                 ← Kinesis コネクタの JAR を置く（02 章でダウンロード）
├── lambda/hot_areas/
│   └── writer.py            ← Flink の集計結果を DynamoDB に保存
├── sql/                     ← Redshift で実行する SQL（06・07 章）
│   ├── 01_create_tables.sql
│   ├── 02_copy.sql
│   ├── 03_spectrum.sql
│   ├── 04_build_star.sql
│   └── 05_analysis.sql
└── tools/                   ← 学生の PC で動かすスクリプト
    ├── game_world.py        ← 架空のゲームの世界（マップ・プレイヤーの動き）
    ├── game_simulator.py    ← プレイログをリアルタイムに Kinesis へ送る
    ├── backfill_history.py  ← 過去 14 日分のプレイログを S3 に置く
    ├── watch_hot_areas.py   ← 死亡多発エリアをマップで表示する
    ├── add_partitions.py    ← S3 の日付フォルダを外部テーブルに登録する
    ├── fetch_flink_connector.py ← Flink の Kinesis コネクタをダウンロードする
    └── requirements.txt
```

## 費用について（必ず読んでください）

![お金がかかるしくみ](images/cost-meter.svg)

> [!CAUTION]
> この教材は、シリーズの中でも **料金が高くなりやすい** 構成です。次のリソースは **使っていなくても時間単位で課金** されます。
> - **Managed Service for Apache Flink のアプリケーション**（**実行中** の間ずっと。1 KPU ＋ 管理用 1 KPU など）
> - **Kinesis Data Streams のシャード**（2 本。存在するだけで課金）
>
> さらに、**Redshift Serverless** はクエリを実行した時間だけ RPU（処理能力の単位）で課金され、**Amazon Quick Sight** はサインアップするとユーザー料金などが発生します（試用期間が終わると自動で課金が始まります）。
>
> - Flink アプリは **使うときだけ起動し、05 章が終わったらすぐ停止** してください。
> - 実習が終わったら、**その日のうちに** 必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中（数時間）の費用は、Flink を必要なときだけ動かせば、ほとんどの場合 **数百円程度** です。
- **Flink を動かしたまま 1 日放置すると数百円〜千円程度、1 か月放置すると数万円** になることがあります。Kinesis のシャードだけでも、1 か月で数千円かかります。
- Redshift Serverless は、この教材では **ベース容量を最小の 4 RPU**、最大容量を 8 RPU にしています。クエリを流していない間は RPU の料金はかかりませんが、1 回のクエリにも **最低課金時間** があります。
- Quick Sight は **任意** です。授業でアカウントを用意できない場合は、追加料金のかからない **Redshift クエリエディタ v2 のグラフ機能** を使います（07 章）。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- 想定リージョンは **東京 (ap-northeast-1)** です。Managed Service for Apache Flink・Redshift Serverless（4 RPU）・Data Firehose・Quick Sight は東京で使えます。他のリージョンで使う場合は、`infra/cdk.json` の `availabilityZones`（Redshift Serverless 用に **3 つの AZ** が必要）と、そのリージョンで 4 RPU が使えるかを確認してください。
- リソース名（`game-log-events`、`game-log-flink`、`game-log-wg` など）は固定なので、**1 アカウント・1 リージョンに 1 セット** しか作れません。複数の学生が同じアカウントを使う場合は、アカウントを分けてください。
- **Flink は Studio ノートブックではなく、PyFlink のアプリ（`flink/main.py`、中身は Flink SQL）** にしています。Studio ノートブックの実行環境は Apache Flink 1.15 のままで、通常のアプリは 1.20・2.x が選べるため、学生がファイルとして読めて、CDK でまとめて作成・削除できるアプリ形式を選びました。Flink のバージョンは、AWS 公式の PyFlink サンプルと同じ **1.20** です（2.x は破壊的変更があるため、09 章の発展課題にしています）。
- Flink アプリは **Kinesis コネクタの JAR**（Apache Flink 公式、Maven Central で配布）を同梱する必要があります。02 章で `tools/fetch_flink_connector.py` を実行してダウンロードします（約数十 MB）。学校のネットワークで Maven Central に接続できない場合は、講師が事前にダウンロードして配布してください。
- Flink アプリは **デプロイしただけでは起動しません**（課金を抑えるため）。05 章で起動し、05 章の終わりで停止します。
- 旧名称に注意：Kinesis Data Analytics → **Amazon Managed Service for Apache Flink**、Kinesis Data Firehose → **Amazon Data Firehose**、Amazon QuickSight → **Amazon Quick Sight**（**Amazon Quick** の BI 機能）。古い記事やスクリーンショットとは名前が異なります。
- **Quick Sight は任意** です。2026 年 12 月時点では、Amazon Quick の Professional / Enterprise プランはユーザー料金に加えて **アカウントごとの基本料金** がかかるプランがあり、30 日間の無料試用の後は自動で課金されます。授業で使う場合は、講師のアカウントで 1 回デモするか、試用期間内に **必ず解約** するよう指導してください（07・08 章）。
- Redshift のテーブルは、学生が **クエリエディタ v2 にフェデレーションユーザー（IAM）で接続** して作ります。管理者 `admin` のパスワードは Redshift が自動生成し、Secrets Manager に保存します（Quick Sight の接続でだけ使います）。
- 学習用の簡略化：Lambda や Redshift の IAM ロールは S3 バケット・Glue テーブル単位に絞っていますが、Quick Sight の VPC 接続用ロールの ENI 操作などは `*` です。本番では条件キーなどでさらに絞ります。
- `cdk destroy` で消えないもの：Quick Sight のサブスクリプション・VPC 接続・データセット（手動で作ったもの）、CDK のブートストラップ用リソース、S3 の自動削除用 Lambda のロググループ。08 章に手順があります。

## 姉妹教材

同じシリーズの教材です。組み合わせて学ぶと、AWS のデータ処理の全体像がつかめます。

- [デスク環境モニター（IoT Core × Kinesis）](../iot-desk-monitor/README.md)
- [位置情報トラッキング（Amazon Location Service）](../location-tracker/README.md)
- [SNS トレンド分析ボット（Kinesis × Comprehend × OpenSearch）](../trend-bot/README.md)
- [疑似マーケットのリアルタイムダッシュボード](../market-dashboard/README.md)
- [工場ライン異常検知（デジタルツイン）](../factory-digital-twin/README.md)
- [Web アクセスログの DWH](../web-log-dwh/README.md)
- [社内手順書 Q&A アシスタント（Bedrock × RAG）](../manual-qa-assistant/README.md)
- [オンライン対戦ゲームのマッチングとリーダーボード（GameLift × FlexMatch）](../game-matchmaking/README.md)
- [認証付きのサーバーレス・チームボード（Cognito × WAF）](../serverless-auth-app/README.md)
- [画像投稿アプリの非同期処理パイプライン（Step Functions × Rekognition）](../image-pipeline/README.md)
- [コンテナで動く Web アプリと CI/CD（ECS on Fargate × CodePipeline）](../container-cicd/README.md)
- [ライブ配信とリアルタイムチャット（Amazon IVS × MediaConvert）](../live-streaming/README.md)
- [書類の自動読み取りと承認ワークフロー（Textract × Bedrock × Step Functions）](../document-workflow/README.md)
- [AI コールセンター（Amazon Connect × Lex）](../ai-contact-center/README.md)
- [わざと壊して学ぶ障害訓練（Application Signals × AWS FIS）](../chaos-drill/README.md)
- [セキュリティ監視と自動対処（GuardDuty・Config × 自動修復）](../security-auto-remediation/README.md)
- [バックアップと災害復旧（DR）訓練（AWS Backup × クロスリージョン）](../backup-dr-drill/README.md)
- [複数アカウントを安全に管理しよう（Organizations × SCP × IAM Identity Center × ログの集約）](../multi-account-governance/README.md)
- [GitHub Actions で自動デプロイしよう（OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック）](../github-actions-cicd/README.md)
- [古いサーバーを AWS へ引っ越そう（移行計画 × AWS DMS × RDS × 切り替えリハーサル）](../onprem-migration/README.md)
- [社内の頼みごとを引き受ける AI エージェントを作ろう（Bedrock × AgentCore × 人の承認 × 評価）](../ai-agent-assistant/README.md)
- [Terraform 入門：同じ構成を CDK と比べながら作ろう（state・plan・モジュール × CDK との比較）](../terraform-basics/README.md)
- [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう（EKS Auto Mode × Pod・Service × 自動復旧）](../eks-basics/README.md)
- [はじめての EC2 で Web サイトを公開しよう（【入門】EC2・セキュリティグループ・user data・AMI）](../ec2-web-hosting/README.md)
- [VPC とネットワークの基本を作って学ぼう（【入門】サブネット・ルートテーブル・NAT・エンドポイント）](../vpc-network-basics/README.md)
- [ALB と Auto Scaling で落ちない Web サイトにしよう（【入門】マルチ AZ・負荷分散・自動復旧・自動拡張）](../alb-autoscaling/README.md)
- [EC2 と RDS で 2 層構成の Web アプリを作ろう（【入門】プライベートサブネットの DB・Secrets Manager・バックアップ）](../rds-two-tier/README.md)
- [S3 と CloudFront で静的サイトを世界に配信しよう（【入門】S3・CloudFront・OAC・キャッシュ）](../s3-cloudfront-site/README.md)
- [EBS・EFS・S3 を比べて共有ストレージを作ろう（【入門】EBS・EFS・S3 の違い・マウントターゲット・スナップショット）](../efs-shared-storage/README.md)
- [Lambda と API Gateway ではじめるサーバーレス API（【入門】Lambda・API Gateway（HTTP API）・DynamoDB）](../serverless-api-basics/README.md)
- [IAM で安全な権限設計を学ぼう（【入門】ユーザー・グループ・ロール・ポリシーと最小権限）](../iam-basics/README.md)
- [SQS と SNS でシステムを疎結合にしよう（【入門】キュー・DLQ・FIFO・ファンアウト・再試行）](../sqs-sns-decoupling/README.md)
- [CloudWatch で監視とアラートを始めよう（【入門】メトリクス・ログ・アラーム・ダッシュボード）](../cloudwatch-monitoring/README.md)
- [DynamoDB のテーブル設計を学ぼう（【入門】パーティションキー・GSI・Query と Scan・TTL・ストリーム）](../dynamodb-basics/README.md)
- [ECS と Fargate ではじめるコンテナ（【入門】ECR・タスク定義・サービス・ALB・自動復旧）](../ecs-fargate-basics/README.md)
- [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう（【入門】キーポリシー・エンベロープ暗号化・ローテーション）](../kms-secrets-basics/README.md)
- [S3 を使いこなそう（【入門】ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL）](../s3-storage-management/README.md)
- [Route 53 と ACM で独自ドメインと HTTPS を使おう（【入門】DNS・証明書・ルーティングポリシー・ヘルスチェック）](../route53-acm-https/README.md)
- [EventBridge と Step Functions で業務を自動化しよう（【入門】スケジュール・分岐・リトライ・承認待ち）](../eventbridge-stepfunctions-basics/README.md)
- [AWS のコストを見える化して減らそう（【入門】Budgets・Cost Explorer・購入オプション・無駄探し）](../cost-optimization-basics/README.md)
- [VPC 同士をつなごう（【入門】ピアリング・Transit Gateway・PrivateLink）](../vpc-connectivity/README.md)
- [CDK 入門：AWS の構成をコードで育てよう（【入門】Construct・cdk diff・テスト・環境分け・ロールバック）](../cdk-basics/README.md)
- [総合演習：要件から設計して作ろう（【総合演習】要件書だけから設計・構築・採点まで行う卒業課題）](../capstone-challenge/README.md)
- [トラブルシューティング演習：壊れた AWS を直そう（【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す）](../troubleshooting-drill/README.md)
- [SAA 模擬試験：65 問で実力を測ろう（【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで）](../saa-mock-exam/README.md)

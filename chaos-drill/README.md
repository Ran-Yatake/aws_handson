# わざと壊して学ぶ 障害訓練 〜可観測性とカオスエンジニアリング入門〜

![わざと壊して学ぶ 障害訓練](images/cover.svg)

## 概要

架空のネットショップ「**ほしぞら雑貨店**」を題材に、

- 3 つの小さなサービス（**storefront → orders → inventory**）でできたお店を **ECS on Fargate** で動かし
- **CloudWatch Application Signals**・**X-Ray**・**Logs Insights** で、お店の中を **観察できる** ようにし（可観測性）
- **AWS FIS**（Fault Injection Service）で、CPU 負荷・DynamoDB への遅延・タスクの停止・**AZ 障害** を **わざと・安全に** 起こし
- アラームと **SLO（エラーバジェット）** で障害に **気づき**、メトリクス → トレース → ログの順に **原因を突き止め**
- 複数の AZ・オートスケーリング・**タイムアウト・リトライ・サーキットブレーカー・フォールバック** で **直して強くし**、同じ実験で **改善の前と後を比べる**

ところまでを、AWS 上で体験します。

> [!CAUTION]
> この教材は、**本物の障害を起こす操作**（タスクを止める・CPU を使い切る・ネットワークを切る）をします。**必ず自分専用の学習用の AWS アカウントで実習してください**。**本番の環境・会社や学校の共用のアカウント・他人と共有しているアカウントでは、絶対に実行しないでください**。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | お客さん役のスクリプトが、ALB を通してお店にアクセスし続ける。storefront が orders・inventory を **名前で呼び**、在庫と注文を DynamoDB に保存する | **Elastic Load Balancing（ALB）** + **Amazon ECS on AWS Fargate** + **AWS Cloud Map** + **Amazon DynamoDB** |
| 2 | アプリに組み込んだ **ADOT**（AWS Distro for OpenTelemetry）が、リクエストと呼び出しを自動で計測し、サイドカーの CloudWatch エージェントが送る | **CloudWatch Application Signals** + **AWS X-Ray** |
| 3 | 1 リクエスト 1 行の JSON のログを集め、クエリで調べる | **Amazon CloudWatch Logs** + **Logs Insights** |
| 4 | エラー率・応答時間を見張り、SLO とエラーバジェットを計算し、メールで知らせる | **CloudWatch**（アラーム・ダッシュボード・SLO）+ **Amazon SNS** |
| 5 | 実験テンプレートで障害を起こす。停止条件のアラームで自動で止まる | **AWS FIS** + **AWS Systems Manager**（SSM エージェントのサイドカー） |
| 6 | 「わざと壊すスイッチ」と「改善モード」を、デプロイなしで切り替える | **AWS Systems Manager Parameter Store** |
| 7 | 決まった復旧の手順（タスクの入れ替え）を自動で実行する | **Systems Manager Automation**（ランブック） |
| 8 | アプリのイメージを AWS の中でビルドする（学生の PC に Docker 不要） | **AWS CodeBuild** + **Amazon ECR** + **AWS CDK** |

## この教材で学べること

- **カオスエンジニアリング** の進め方（定常状態 → 仮説 → 障害の注入 → 観察 → 改善）と、**ブラスト半径・停止条件** の考え方
- 可観測性の **3 本柱**（メトリクス・トレース・ログ）の役割と、**トレース ID でつなぐ** 調べ方
- **SLI・SLO・エラーバジェット** の意味と計算、Application Signals での SLO の作り方
- AWS FIS の **実験テンプレート**（ターゲット・アクション・停止条件）と、ECS on Fargate への障害の注入のしくみ（SSM エージェントのサイドカー・`enableFaultInjection`）
- 障害対応の流れ（**検知 → 通知 → 調査 → 復旧 → 振り返り**）と、**ブレームレスなポストモーテム**
- **Logs Insights** のクエリ、**CloudWatch investigations**（AI による調査）との比べ方
- 壊れにくくする工夫（**複数の AZ・オートスケーリング・ヘルスチェック・タイムアウト・リトライ・サーキットブレーカー・フォールバック・冪等性**）と、その **副作用**
- **SSM Automation** のランブックで、復旧の手順を自動化する方法

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | なぜわざと壊すのか、可観測性の 3 本柱、SLI・SLO・エラーバジェット、完成する構成 | 30 分 |
| [02 事前準備](docs/02-setup.md) | ツール、AWS の認証（学習用アカウント）、予算アラート、venv、ブートストラップ | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑮ を読んでデプロイ、3 つのコンテナのタスク、お店を開く | 60 分 |
| [04 平常時を観察しよう](docs/04-observe.md) | アクセスを流す、ダッシュボード、サービスマップ、トレース、Logs Insights、SLO を作る | 50 分 |
| [05 障害を注入しよう（AWS FIS）](docs/05-inject-faults.md) | 実験テンプレート、ブラスト半径と停止条件、CPU 負荷・DynamoDB への遅延・タスクの停止 | 70 分 |
| [06 原因を突き止めよう](docs/06-investigate.md) | 障害対応の流れ、4 つのなぞの障害、Logs Insights、CloudWatch investigations、ポストモーテム | 90 分 |
| [07 直して強くしよう](docs/07-improve.md) | 複数の AZ・オートスケーリング・リトライなど、同じ実験のやり直し、AZ 障害、ランブック | 90 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | SLO の削除、スタックの削除、SSM の登録の消し残り、費用の確認 | 30 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | Service Connect、AppConfig、ゾーンシフト、新しい実験、Saga、困ったときの対処 | ― |

## フォルダ構成

```text
chaos-drill/
├── README.md                   ← この教材の入り口
├── docs/                       ← 各章の手順書
├── images/                     ← 図・イラスト
├── templates/
│   ├── experiment-plan.md      ← 実験計画書（仮説・ブラスト半径・結果）
│   └── postmortem.md           ← ポストモーテム（振り返り）
├── infra/                      ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts              ← 設定を読み、スタックを組み立てる
│   ├── lib/chaos-drill-stack.ts ← VPC・ALB・ECS・アラーム・ダッシュボード・ランブックなど（①〜⑮）
│   ├── lib/image-build.ts      ← CodeBuild でアプリのイメージを作る（④）
│   ├── lib/experiments.ts      ← AWS FIS の実験テンプレート 4 つ（⑬）
│   └── cdk.json                ← 設定値（タスクの数・オートスケーリング・通知先のメール）
├── app/                        ← お店のアプリ（Python 3.12・FastAPI・ADOT）
│   ├── Dockerfile / buildspec.yml / requirements.txt
│   └── app/
│       ├── main.py             ← 起動・アクセスログ・ヘルスチェック
│       ├── common.py           ← 設定の読み直し・JSON のログ・わざと壊す処理
│       ├── resilience.py       ← タイムアウト・リトライ・サーキットブレーカー
│       ├── storefront.py / orders.py / inventory.py ← 3 つのサービス
│       └── static/index.html   ← お店の画面
├── lambda/
│   └── image_build/app.py      ← CodeBuild のビルドを始めて、終わるまで待つ（④）
└── tools/                      ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt        ← boto3
    ├── load.py                 ← お客さんのアクセスを流し、様子を表示する
    ├── status.py               ← タスク・アラーム・スイッチ・実験の様子
    ├── slo.py                  ← SLO を作る・見る・消す
    ├── experiment.py           ← FIS の実験を始める・見る・止める
    ├── switch.py               ← わざと壊すスイッチ・改善モードを切り替える
    ├── logs_query.py           ← よく使う Logs Insights のクエリ
    ├── cleanup_ssm.py          ← FIS 用の SSM の登録の消し残りを片付ける
    └── stack_outputs.py        ← スタックの出力を読む共通の部品
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材は、**動かしていなくても時間ごとに費用がかかるリソース** を作ります。**Fargate のタスク**（改善前 3 つ・改善後 6〜8 つ）、**ALB**、タスクと ALB の **パブリック IPv4 アドレス** です。さらに、**AWS FIS の実験は、アクションを動かした時間（分）ごとに** 費用がかかります。放置すると、**1 日あたり数百円〜千円程度** の費用がかかり続けます。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習の全体（03〜07 章を 1〜2 日で行う）で、費用は **数百円〜千数百円程度** が目安です。
- 費用の中心は、**Fargate のタスクの時間**（改善後はタスクが 2 倍）、**ALB とパブリック IPv4 アドレスの時間**、**FIS の実験の分数**（5 分の実験 1 回で数十円〜百円程度）です。
- **NAT ゲートウェイは作りません**（時間課金で高いため）。Container Insights も、既定では無効にしています。
- CloudWatch（Application Signals・トレース・ログ・Logs Insights・アラーム・ダッシュボード）、DynamoDB（オンデマンド）、CodeBuild、Lambda は、実習の量なら **数十円程度** です。Logs Insights は、調べたログの量で費用がかかるので、時間の範囲を必要な分だけにしましょう。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **必ず 1 人 1 つの学習用アカウントで**：FIS は本物の障害を起こします。実験テンプレートは、この教材のクラスター・サービス・VPC のサブネットに絞っていますが、共用のアカウントでは、ほかの人の実習（同じ名前のリソース）とぶつかります。リソース名（`chaos-drill-*`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。アプリのロジック（わざと壊すスイッチ・リトライ・サーキットブレーカー・冪等性）は、AWS なしのテスト（DynamoDB をまねた部品）で確かめています。授業の前に、講師のアカウントで一度、03〜08 章を通して試してください。特に、FIS の ECS タスクのアクション（SSM エージェントのサイドカー）と、Application Signals の SLO の作成（`slo.py`）は、実機で動きを確かめてください。
- **ADOT をイメージに入れた理由**：ECS で Application Signals を使う公式の手順は、**初期化コンテナ** で ADOT の Python のライブラリをボリュームにコピーする方法です。この教材では、構成を簡単にするため、`aws-opentelemetry-distro`（2026 年 11 月時点で 0.24.0）を **アプリのイメージに pip で入れ**、`opentelemetry-instrument` で起動しています。環境変数（`OTEL_*`）は公式の手順と同じです。uvicorn は **ワーカー 1 つ** で動かしています（複数のワーカーを fork する起動方法は、ADOT に注意点があるため）。
- **x86_64 にした理由**：SSM エージェント・CloudWatch エージェントのサイドカーのイメージと、FIS の ECS タスクのアクションの組み合わせで、確実に動く x86_64 にしました。Graviton（ARM64）にすると Fargate の費用は下がります（09 章の発展として検討できます）。
- **SSM エージェントのサイドカー**：FIS の ECS タスクのアクション（CPU 負荷・ネットワーク）は、タスクを **SSM のハイブリッドアクティベーション** でマネージドインスタンスとして登録して動きます。起動のときに `dnf` でパッケージを入れるので、**タスクの起動から登録まで 1〜2 分** かかります（起動直後に実験を始めると「not registered」で失敗します）。スクリプトは AWS FIS のユーザーガイドのものと同じで、root で動くイメージ（`public.ecr.aws/amazon-ssm-agent/amazon-ssm-agent:latest`）を使うため、**ECS Exec は使えません**（有効にしていません）。AZ 障害の実験のあとは、登録の消し残り（`ConnectionLost`）が出やすいので、08 章の `cleanup_ssm.py` で片付けます。
- **AZ 障害の実験の学びどころ**：`aws:network:disrupt-connectivity`（`scope: all`）は、サブネットのネットワーク ACL を複製して、通信をすべて止めます。ALB は edge サブネットにあるので止まりません。1a の storefront は ALB のヘルスチェックで外れて入れ替えられますが、1a の orders・inventory は **コンテナのヘルスチェック（localhost）が成功し続ける** ため、Cloud Map に残り、呼び出しの一部がタイムアウトします。これは **わざと残した学びどころ** です（07 章の IMPORTANT、09 章の課題 1：Service Connect の外れ値の検出）。
- **SLO をスクリプトで作る理由**：ECS（カスタムの設定）の Application Signals では、サービスのキー属性（特に `Environment` の値）が、実際にデータが届くまで確定しにくいため、CDK ではなく `slo.py` で、**見つかったサービスと操作を調べてから** 作るようにしました。`cdk destroy` では消えないので、08 章の `slo.py delete` を忘れないよう指導してください。Application Signals の有効化は、CDK の `CfnDiscovery`（⑫）で行っています。
- **CloudWatch investigations と AWS Ops Agent（2026 年 12 月時点で確認）**：CloudWatch investigations は引き続き使えますが、ドキュメントには、新しい **AWS Ops Agent**（旧称 AWS DevOps Agent。2026 年 3 月 31 日に一般提供、2026 年 12 月に改名）を勧める注記があります。AWS Ops Agent は有料で、東京リージョンでも使えます。06 章では、追加の準備がほとんどいらない CloudWatch investigations を比較に使い、AWS Ops Agent は 09 章で紹介しています。画面の名前やメニューの場所が変わっている可能性があるので、授業の前に確かめてください。
- **X-Ray SDK**：X-Ray の SDK とデーモンは **メンテナンスモード** で、AWS は OpenTelemetry（ADOT）への移行を勧めています。この教材は、最初から ADOT を使っています。
- **Parameter Store を使った理由**：本番で設定をデプロイなしで切り替えるなら **AWS AppConfig**（段階的な配布・自動のロールバック・検査）が適していますが、しくみを見えやすくするため、アプリが 10 秒ごとに Parameter Store を読む形にしました（03 章の NOTE、09 章の課題 2）。
- **学習用の簡略化**：タスクをパブリックサブネットに置き、パブリック IP で外に出ています（本番はプライベートサブネット + VPC エンドポイント / NAT）。お店は HTTP で公開しています（本番は HTTPS）。サイドカーのイメージは `latest` を使っています（本番はバージョンを固定）。それぞれ本文に WARNING を付けています。
- **06 章の進め方**：2 人 1 組で、1 人が `switch.py scenario` で出題し、もう 1 人が調べる形がおすすめです。1 人のときは `switch.py mystery`（ランダム）を使います。解答例は 06 章の `<details>` にあります。改善モード after でシナリオ flaky-orders を試すと、リトライの効果がよくわかります（07 章の TIP）。
- **改善がかえって悪くなる例**：07 章の DynamoDB への遅延の実験（800 ミリ秒 ± 100）では、改善後のタイムアウト（1 秒）とぶつかり、リトライでかえって遅くなることがあります。「改善も実験で確かめる」ことの良い題材なので、結果を議論させてください。
- **CDK が作る補助の Lambda**：ECR の `emptyOnDelete` などは CDK のカスタムリソース（Lambda）で実現されていて、そのロググループが `cdk destroy` のあとに残ることがあります（08 章）。教材で作ったロググループは、保存期間 1 週間・`RemovalPolicy.DESTROY` で明示的に作っています（`logRetention` は使っていません）。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使わず、AZ は `cdk.json` で名前を指定）。
- 2026 年 12 月時点で、この教材で使うサービス（ECS on Fargate・ALB・Cloud Map・DynamoDB・CloudWatch Application Signals・X-Ray・CloudWatch Logs・AWS FIS・Systems Manager・CodeBuild・ECR・Lambda の Python 3.12）に、提供終了の予定は見つかりませんでした（X-Ray SDK のメンテナンスモード、DevOps Agent の改名は上記のとおり）。Lambda のランタイムには提供終了日があるので、実施前に Lambda のランタイムのページを確認してください。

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
| [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) | Bedrock Knowledge Bases × S3 Vectors で RAG を作る |
| [オンライン対戦ゲームのマッチングとリーダーボード](../game-matchmaking/README.md) | GameLift Servers × FlexMatch × Valkey で対戦基盤を作る |
| [認証付きのサーバーレス・チームボード](../serverless-auth-app/README.md) | Cognito × API Gateway × WAF でログインと認可を作る |
| [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) | Step Functions × Rekognition × SQS で失敗に強い非同期処理を作る |
| [コンテナで動く Web アプリと CI/CD](../container-cicd/README.md) | ECS on Fargate × CodePipeline でブルー/グリーンデプロイを作る |
| [ライブ配信とリアルタイムチャット](../live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert で配信・チャット・アーカイブを作る |
| [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) | Textract × Bedrock × Step Functions で読み取りと人の確認を作る |
| [AI コールセンター](../ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens で予約窓口を自動化する |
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
| わざと壊して学ぶ 障害訓練（この教材） | ECS × Application Signals × AWS FIS で、障害に気づき・突き止め・強くする |

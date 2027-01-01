# EventBridge と Step Functions で業務を自動化しよう 〜スケジュール・分岐・リトライ・承認待ち〜

![EventBridge と Step Functions で業務を自動化しよう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の「**こもれび清掃サービス**」では、作業の依頼が来るたびに、事務の担当者が手作業で、台帳への記録・作業票の作成・班の割り当て・責任者への確認をしています。あなたは **システム担当** として、この流れを自動化します。

- **EventBridge** の **イベントバス** と **ルール** で、「依頼が来た」という知らせを配る
- **EventBridge Scheduler** で、平日の朝 9 時に定期清掃の依頼を出す
- **Step Functions** の **Workflow Studio** で、分岐・並列・くり返しのある手順を組み立てる
- わざと失敗させて、**Retry** と **Catch**、**リドライブ** の働きを確かめる
- **タスクトークン** を使い、責任者の **承認・却下・期限切れ** を扱う

最後に、同じ構成を **AWS CDK（TypeScript）** で作り、コンソールで作ったものと見比べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 依頼の知らせを受け取り、条件で配る | **Amazon EventBridge**（カスタムイベントバス・ルール・イベントパターン） |
| 2 | 決まった時刻に依頼を出す | **EventBridge Scheduler**（cron・タイムゾーン・一回限り） |
| 3 | 手順を順番に進める | **AWS Step Functions**（Standard・Workflow Studio） |
| 4 | 班を決める | **AWS Lambda**（Python 3.12） |
| 5 | 台帳に記録する（Lambda なし） | **Amazon DynamoDB**（Step Functions から直接書き込む） |
| 6 | 責任者に承認を頼む | **Amazon SNS**（メール）と、手元のツール `approve.py` |
| 7 | 流れたイベントを見る | **Amazon CloudWatch Logs** |
| 8 | 同じ構成をコードで作る | **AWS CDK**（TypeScript） |

## この教材で学べること

- **イベント駆動** と **オーケストレーション** の違いと、組み合わせ方
- **SQS・SNS・EventBridge・Step Functions** の使い分け
- **イベントパターン** の書き方と、合わないイベントが捨てられること
- **cron 式** と **タイムゾーン**、一回限りの予定の自動削除
- **Task・Choice・Wait・Parallel・Map** の使い方と、**AWS SDK 統合**
- **Retry・Catch・リドライブ** と、途中で失敗したときの後始末の考え方
- **タスクトークン** による人の承認待ちと、公開の承認 URL を作ってはいけない理由
- **Standard と Express** の違い、**実行履歴** の見方、**冪等性**

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | ステートマシンの最小権限のロール、承認できる人を IAM で絞る | 02・04・06 |
| 弾力性に優れたアーキテクチャの設計 | 疎結合、Retry と Catch、冪等性、DLQ の考え方 | 01・03・05・06 |
| 高性能なアーキテクチャの設計 | Parallel と Map、Standard と Express の選び方 | 04・05 |
| コストを最適化したアーキテクチャの設計 | Lambda を減らす、待ち時間に料金がかからない、スケジュールの消し忘れ対策 | 03・04・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、2 つの考え方、4 つのサービスの使い分け | 20 分 |
| [02 事前準備](docs/02-setup.md) | MFA、作業用のユーザー、予算アラート、CLI と Python | 30 分 |
| [03 EventBridge](docs/03-eventbridge.md) | イベントバス、ルール、イベントパターン、Scheduler | 45 分 |
| [04 Step Functions](docs/04-stepfunctions.md) | Workflow Studio、分岐と待ち、Map と Parallel、実行履歴 | 60 分 |
| [05 失敗に備える](docs/05-retry-catch.md) | わざと失敗させる実験、リドライブ、Retry と Catch、Express | 45 分 |
| [06 人の承認を待ち、全部をつなぐ](docs/06-approval.md) | タスクトークン、承認・却下・期限切れ、二重処理を防ぐ | 45 分 |
| [07 答え合わせ（CDK）](docs/07-cdk.md) | コードの ①〜⑩、デプロイ、動作確認 | 30 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | スケジュールを最初に消す、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 本番に近づける課題、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

SQS と SNS をまだ使ったことがない人は、先に [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) を行うと、理解しやすくなります。この教材を終えたら、応用編の [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) と [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) に進めます。

## フォルダ構成

```text
eventbridge-stepfunctions-basics/
├── README.md               ← この教材の入り口
├── docs/                   ← 各章の手順書と確認テスト（quiz.md）
├── images/                 ← 図・イラスト
├── events/                 ← 実行の入力・イベントパターン（貼り付けて使う）
├── policies/               ← ステートマシンのロールの信頼ポリシーと権限
├── statemachine/           ← ステートマシンの定義（ASL）。01 → 04 と育てる
│   ├── 01-first.asl.json          ← 記録・分岐・待ち（04 章）
│   ├── 02-parallel-map.asl.json   ← Map と Parallel を追加（04 章）
│   ├── 03-retry-catch.asl.json    ← Retry と Catch を追加（05 章）
│   ├── 04-approval.asl.json       ← 承認待ちを追加した完成形（06・07 章）
│   └── 05-express.asl.json        ← Express の体験用（05 章）
├── lambda/assign_staff/app.py     ← 班を決める Lambda（04・07 章）
├── infra/                  ← AWS CDK (TypeScript)：07 章の答え合わせ
└── tools/                  ← 自分の PC で動かす Python スクリプト
    ├── send_requests.py    ← 架空の依頼をイベントバスに発行する
    ├── flow_status.py      ← 実行の一覧と流れを見る（読むだけ）
    ├── run_express.py      ← Express を同期で実行する
    ├── approve.py          ← 承認・却下の返事を送る
    ├── flow_common.py      ← 上のスクリプトで共通に使う部品
    └── leftovers.py        ← 消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材のサービスは、**使った回数** で料金が決まります。時間課金のサーバーは作りません。ただし、**くり返しのスケジュールは、消すまで動き続けます**。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施し、スケジュールの一覧が空になったことを必ず確かめてください。

料金の目安（**執筆時点**・1 ドル＝150 円で計算・税別。EventBridge と Step Functions は米国東部リージョンの公表値で、東京は少し違うことがあります）：

| もの | 料金の決まり方 | この教材での目安 |
|---|---|---|
| Step Functions（Standard） | ステートの移動 1,000 回で約 0.025 USD。毎月 4,000 回まで無料 | 1 回の実行で約 10〜15 回の移動。**ほぼ 0 円** |
| Step Functions（Express） | 実行 100 万回で約 1 USD ＋ 時間とメモリ | **ほぼ 0 円** |
| EventBridge（カスタムイベント） | 100 万件で約 1 USD | **ほぼ 0 円** |
| EventBridge Scheduler | 毎月 1,400 万回まで無料。その後は 100 万回で約 1 USD | **0 円** |
| Lambda・DynamoDB・SNS・CloudWatch Logs | 呼び出し・読み書き・配信・ログの量 | 合わせて数円程度 |

- 実習の全体では、**0〜数十円程度** が目安です。
- 正確な金額は、[Step Functions の料金](https://aws.amazon.com/step-functions/pricing/) と [EventBridge の料金](https://aws.amazon.com/eventbridge/pricing/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 アカウントで**：リソースの名前は固定です（コンソール編 `komorebi-*`、CDK 版 `eventbridge-stepfunctions-basics-*`）。同じアカウントとリージョンに 2 人分は作れません。
- **イベントバスは Classic を使います**：2026 年 9 月に新しい「カスタムイベントバス」（サブスクライバー方式）が出て、ルールを使う従来のバスは「Custom event bus - classic」という名前になりました。コンソールは新しいほうを勧める表示になっています。SAA の学習範囲と応用編がルール方式なので、この教材では Classic を選びました。執筆時点で、Classic の提供終了の予定は見つかっていません。
- **スケジュール**：`komorebi-daily-cleaning` は、作った直後に **無効** にさせます。08 章では、講師も一覧を一緒に確かめてください。
- **メールアドレス**：06 章で、受講者自身のアドレスを SNS に登録します。**確認メールのリンクを押さないと届きません**。会社や学校のメールでは迷惑メールに入ることがあります。
- **承認**：公開の承認 URL は作りません。`approve.py` か CLI で API を呼びます。`approve.py` は、実行履歴の中のメッセージからトークンを探し、見つからないときは `--paste` で貼り付けられます。
- **わざと失敗させるしかけ**：依頼の `simulate` が `busy` なら 2 回失敗したあと成功、`down` なら Lambda の環境変数 `REPAIRED` が `true` になるまで失敗します。`area` が `island` なら、行ける班がありません。
- **時間がかかるところ**：04 章の Workflow Studio の操作で差が出ます。遅れた人は `statemachine/` のファイルを貼り付けて追いつけます。
- **ランタイム**：Lambda は Python 3.12 です。執筆時点の非推奨の予定は 2028 年 10 月です。
- **確認できていること**：CDK は型チェックと、認証情報なしの `cdk synth` まで確認しています。ステートマシンは、構文の検査と、AWS のサービスをまねた手元のシミュレーションで、各章の結果どおりに進むことを確かめています。
- **実機で未確認の部分**：**AWS へのデプロイと、コンソールでの操作はしていません**。授業の前に、一度 02〜08 章を通して試してください。特に次の点を確かめてください。
  - コンソールの日本語のボタン名と項目名（特に、バスのタイプ、ルールの Advanced Builder、Scheduler の画面）
  - Scheduler の PutEvents のターゲットで、`<aws.scheduler.scheduled-time>` が予定の時刻に置きかわること
  - ルールのターゲットをロググループにしたとき、リソースポリシーが自動で付くこと
  - `approve.py` が、実行履歴からトークンを取り出せること
  - 05 章のリドライブで、Lambda の環境変数の変更が反映されて成功すること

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
| [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | キーポリシー・エンベロープ暗号化・ローテーション |
| [S3 を使いこなそう](../s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | DNS・証明書・ルーティングポリシー・ヘルスチェック |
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

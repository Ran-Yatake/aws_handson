# 古いサーバーを AWS へ引っ越そう 〜移行の計画・DMS・切り替え当日〜

![表紙](images/cover.svg)

架空の家具の会社「あさぎり木工」には、注文台帳を動かす古いサーバーが 1 台あります。Web アプリ・データベース・添付ファイルが、全部この 1 台に入っています。これを、**計画 → データの移行 → 確認 → 切り替え → 片付け** の順で AWS へ引っ越す、応用編の教材です。データを運ぶだけでなく、**リハーサル・止まる時間の測定・戻す計画** まで、当日の仕事をひととおり体験します。

> [!WARNING]
> **この教材は、時間ごとに料金がかかるものを多く使います。** 全部動いていると 1 時間に約 22 円、1 日放置すると約 530 円です（東京リージョン、執筆時点の概算、1 USD＝150 円）。**03 章から 10 章（後片付け）までを、同じ日に終わらせてください。** 途中でやめるときは、[10 章の 1 節](docs/10-cleanup.md#1-途中でやめるとき) へ進んでください。

## 完成する構成

![構成図](images/architecture.svg)

| 役割 | 使うもの | ひとこと |
|---|---|---|
| 社内のまね | Amazon VPC・Amazon EC2 | 古いサーバーと、社内 PC |
| 社内と AWS をつなぐ線 | VPC ピアリング | 本番なら Site-to-Site VPN か Direct Connect |
| データベース | Amazon RDS for MariaDB 11.4 | 10.5 から、サポート中の版へ |
| データを運ぶ | AWS DMS | フルロードと CDC。通信は TLS で暗号化 |
| 添付ファイル | Amazon S3 | サーバーのディスクから移す |
| 接続先の設定 | Parameter Store・Secrets Manager | アプリのコードは変えない |
| 名前 | Amazon Route 53（プライベートホストゾーン） | `orders.asagiri.internal` の行き先を変えて切り替える |
| サーバーに入る | Session Manager | 22 番を開けない。鍵も持たない |

## 学べること

- 移行が難しい理由と、**7 つの R** での方針の決め方
- **フルロードと CDC** のしくみ、DMS が運ばないもの
- 移行サービスの、いまの状態（終了したもの・名前が変わったもの）
- メモにない **隠れたつながり** を見つける、棚卸しのしかた
- 「移せた」を数字で言うための、**件数・中身・ファイルの照合**
- 止める時間・合格の基準・戻す条件を入れた計画書と、当日の手順書の書き方
- **リハーサルと切り替え** を行い、止まる時間を測る方法
- 切り替えのあとに入った注文を、**戻すときにどう扱うか**

**前提**：VPC・EC2・RDS の基本を知っていること。はじめての人は、[vpc-network-basics](../vpc-network-basics/README.md) と [rds-two-tier](../rds-two-tier/README.md) を先に読むと楽です。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像](docs/01-overview.md) | 引っ越しの難しさ、フルロードと CDC | 30 分 |
| [02 事前準備](docs/02-setup.md) | 道具、認証情報、手元でのテスト | 60 分 |
| [03 移行元と棚卸し](docs/03-inventory.md) **← 課金開始** | 古いサーバーを動かす、メモにないものを探す | 60 分 |
| [04 7 つの R と計画書](docs/04-plan.md) | 方針、サービスの現状、計画書 | 50 分 |
| [05 移行先を作る](docs/05-target.md) | CDK の解説、RDS・S3・新しいサーバー | 50 分 |
| [06 DMS でデータを運ぶ](docs/06-dms.md) | フルロード、外部キー、CDC | 90 分 |
| [07 データとファイルの検証](docs/07-validation.md) | 4 段の照合、わざと壊す | 50 分 |
| [08 リハーサルと切り替え当日](docs/08-cutover.md) | 手順書、止まる時間の測定、切り替え | 100 分 |
| [09 戻す計画と旧環境の片付け](docs/09-rollback.md) | 戻す基準、切り替え後の注文、控え | 50 分 |
| [10 中断と後片付け（必ず実施）](docs/10-cleanup.md) **← 課金終了** | 途中でやめる方法、消す順番、残りの確認 | 30 分 |
| [11 発展課題とトラブルシューティング](docs/11-next-steps.md) | 困ったとき、本番との違い、発展課題 | ― |
| [確認問題](docs/quiz.md) | SAA 形式の 4 択 10 問 | 20 分 |

### 1 日で終える時間割

![1 日の時間割](images/day-schedule.svg)

01・02 章は、前の日までに終わらせます（料金はかかりません）。03 章からは、続けて 8 時間ほどです。

| 時刻の例 | 章 | 待ち時間の使い方 |
|---|---|---|
| 9:30〜10:30 | 03 章 | デプロイと準備の 15 分で、コードを読む |
| 10:30〜12:10 | 04・05 章 | 05 章の 6 節のデプロイを先に始めて、待つ間に 04 章を進めてもよい |
| 昼休み | | |
| 13:10〜14:40 | 06 章 | DMS を作る 15 分で、05 章の 4 節を読み直す |
| 14:40〜15:30 | 07 章 | |
| 15:30〜17:10 | 08 章 | リハーサルと当日のあいだに、休みを入れる |
| 17:10〜18:00 | 09 章 | |
| 18:00〜18:30 | 10 章 | **ここまでが、同じ日** |

2 日に分けるなら、**05 章が終わったところ** が切れ目です。DMS をまだ作っていないので、`python tools/pause.py stop` だけで休めます。

## フォルダ構成

```text
onprem-migration/
├── README.md
├── docs/            … 教材の本文（01〜11 章と確認問題）
├── images/          … 図
├── templates/       … 計画書と、当日の手順書のひな形
├── app/
│   ├── asagiri/     … 注文台帳（Python・Flask）と、切り替えスイッチ
│   ├── setup/       … サーバーを作るスクリプト（古いほう・新しいほう）
│   ├── migration/   … 引っ越しの道具（移行元と移行先の準備、照合、切り替え後の変更の一覧）
│   ├── office/      … 社内 PC の道具（停止時間の測定、注文を入れ続ける）
│   └── tests/       … アプリとサーバーの道具のテスト（SQLite で動く）
├── infra/           … AWS の構成（CDK。スタックは 5 つ）
└── tools/           … 手元で使う道具（Python）とテスト
```

## 費用

> [!WARNING]
> 時間割どおりに 1 日で終えて片付けると、合計で **150〜300 円くらい** の見込みです。全部を動かすと、**1 時間に約 0.15 USD（約 22 円）**、**1 日放置すると約 3.5 USD（約 530 円）** かかります（東京リージョン、執筆時点の単価からの概算、1 USD＝150 円）。使っていなくてもかかります。

| もの | 1 時間あたり（USD） |
|---|---|
| DMS（dms.t3.small とストレージ） | 約 0.060 |
| RDS（db.t4g.micro とストレージ） | 約 0.029 |
| EC2 3 台（t4g.small・micro・nano） | 約 0.038 |
| パブリック IPv4 アドレス 3 個 | 0.015 |
| EBS・シークレットなど | 約 0.006 |

- DMS のレプリケーションインスタンスは **停止できません**。休むときは、スタックを消します。
- RDS は停止できますが、**7 日たつと自動で動き出します**。停止中もストレージの料金はかかります。
- このほか、Route 53 のホストゾーンの月額と、VPC ピアリングの通信量の料金が少しかかります。

### 途中でやめるとき・全部消すとき

手順は [10 中断と後片付け](docs/10-cleanup.md) にあります。デプロイした人は、**必ず** 行ってください。

## 講師向けメモ

- **この教材は、本物の AWS の上では、まだ一度も通しで動かしていません。授業の前に必ず 1 回、自分のアカウントで 03〜10 章を通してください。** 確かめたのは、CDK の型の検査と `cdk synth`、アプリと道具のテスト（SQLite と、AWS のまねをする moto など）だけです。
- サーバー側のスクリプトの名前を変えるときは、`infra/lib` が次の名前を前提にしていることに注意してください：`app/setup/setup-old.sh`・`app/setup/setup-new.sh`（どちらも引数はバケット名）、`app/office/`。`tools/dms.py` は、古いサーバーが CA 証明書を Parameter Store の `/onprem-migration/source/ca-cert` に置くことを前提にしています。
- DMS の公式の対応表では、MariaDB は移行元も移行先も 10.5・11.4 に対応しています（執筆時点）。
- サーバー側のスクリプトは、bash の構文の検査、命令をまねに置きかえた試運転、部品ごとのテストまでです。Amazon Linux 2023・MariaDB・RDS・Mountpoint for Amazon S3 の上での動きは未確認です。
- 授業の前に確かめること：DMS 3.6.1 での実際の動き、DMS に RDS の CA 証明書の束を取り込めるか、`dms-vpc-role` がアカウントにすでにあるか（あれば `-c createDmsRoles=false`）、料金、移行サービスの提供状況、無料プランのアカウントで DMS と RDS が使えるか。
- とくに見てほしい場面：(1) 03・05 章の `… SERVER READY` までの時間、(2) 06 章で、フルロードのあとにタスクが自動で止まり、`keys-on` のあとで再開できるか、(3) 06 章の 6-3 で、`order_items` の削除が 0 のまま、照合が一致するか、(4) 07 章の外部キー 4 個が、DMS 用のユーザーから見えるか、(5) 08 章の止まる時間、(6) 06 章のフルロード中に画面を開いた人の `access_log` が、2 重に入っていないか（主キーのない表なので、公式にも起こりうると書いてある）。本文の出力例と時間は、コードから組み立てた **例** です。
- 1 つのアカウントに、1 組しか作れません（`onprem-migration-…` と `dms-vpc-role` の名前が重なるため）。1 人 1 アカウントにしてください。
- `app/` の中（`tests` と `office` を除く）を変えると、古いサーバーも置きかわります。授業の途中で直したいときは、`OnpremMigrationOldServer` をデプロイし直さないように伝えてください。
- 時間が足りないときは、07 章の 4 節の「わざと壊す」と、09 章の 6-4 を飛ばせます。**08 章のリハーサル、06 章の 6-4 の照合、10 章は飛ばせません。**

## SAA の出題範囲との対応

| 分野 | この教材で扱うこと |
|---|---|
| セキュアなアーキテクチャ | TLS、Secrets Manager、非公開のデータベース、Session Manager |
| 弾力性に優れたアーキテクチャ | 戻す計画、1 台構成からの分離 |
| 高パフォーマンスなアーキテクチャ | DMS・DataSync など、データの運び方の選び方 |
| コストを最適化したアーキテクチャ | 7 つの R、使わないものの廃止、時間課金の管理 |

## 姉妹教材

進める順番は [学習ロードマップ](../ROADMAP.md) を見てください。

**総合演習・模擬試験**

| 教材 | 主なテーマ |
|---|---|
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 要件書だけから設計・構築・採点まで行う卒業課題 |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 自作の 65 問・130 分。採点と、弱点の復習まで |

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
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |

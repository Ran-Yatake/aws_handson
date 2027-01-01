# AWS のコストを見える化して減らそう 〜Budgets・Cost Explorer・購入オプション・無駄探し〜

![AWS のコストを見える化して減らそう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の運送会社「**はやぶさ運送**」は、AWS に毎月 **約 3,000 USD** を払っています。ところが、**何に使っているのかを、だれも説明できません**。あなたは **システム担当** として、請求の中身を調べ、無駄を見つけ、減らす案を経理に提出することになりました。

- 同梱の **架空の請求データ（CSV）** を分析し、費用が増えた原因を突き止める（**新しいアカウントでも練習できます**）
- **AWS Budgets** と **コスト異常検出** で、使いすぎと「いつもと違う増え方」に気づけるようにする
- **AWS Pricing Calculator** で見積もり、**オンデマンド・Savings Plans・リザーブド・スポット・Dedicated Hosts** を計算で比べる
- **わざと小さな無駄を作り**、コンソールとツールで見つけて、すぐに消す
- **EventBridge Scheduler** と **Lambda** で、**タグの付いた EC2 を夜間に自動で停止** する
- **gp3・Graviton・S3 のストレージクラス・VPC エンドポイント** で、設計から費用を減らす

> [!CAUTION]
> **Savings Plans・リザーブドインスタンス・Dedicated Hosts は、この教材では購入しません**。1 年・3 年の支払いの約束になり、原則として取り消せません。画面を見るだけにしてください。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | どこに、いくら使っているかを調べる | **Cost Explorer**・**請求書**・**コスト配分タグ**（練習は CSV） |
| 2 | 使いすぎと異常に気づく | **AWS Budgets**・**AWS Cost Anomaly Detection** |
| 3 | 作る前に見積もり、買い方を比べる | **AWS Pricing Calculator**・**Savings Plans** など（計算だけ） |
| 4 | 無駄を見つける | EC2・CloudWatch Logs の一覧、`find_waste.py`（読むだけ）、**Compute Optimizer**・**Cost Optimization Hub**・**Trusted Advisor**（紹介） |
| 5 | 使わない時間に止める | **EventBridge Scheduler**・**AWS Lambda**（Python 3.12） |
| 6 | 安い種類を選ぶ | **EBS gp3**・**Graviton**・**S3 のストレージクラス**・**ゲートウェイエンドポイント** |
| 7 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- AWS の料金を決める 3 つの要素（**計算・保存・データ転送**）
- **Cost Explorer** の読み方（グループ化とフィルターで、大きい方から小さい方へ絞る）
- **コスト配分タグ** の有効化と、反映までの時間
- **Budgets**（自分で決めた金額）と **コスト異常検出**（いつもとの違い）の使い分け
- 購入オプションの比較と、**使用率・カバー率・損益分岐点** の計算
- 「**先に減らしてから、残りを約束する**」という順番の理由
- 未アタッチの EBS・未使用の Elastic IP・古いスナップショット・期限のないログの見つけ方と防ぎ方
- 停止スケジュールの作り方と、**タグと IAM の条件** で本番を守る方法

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | 請求情報へのアクセスの許可、タグを条件にした IAM ポリシー（最小権限） | 02・06 |
| 弾力性に優れたアーキテクチャの設計 | スポットの中断への備え、キャパシティの予約、AZ 間通信とコストのバランス | 01・04 |
| 高性能なアーキテクチャの設計 | gp2 と gp3 の性能の違い、Graviton、適切なサイズの選択 | 05・06 |
| **コストを最適化したアーキテクチャの設計** | コスト管理のサービス、購入オプション、ストレージクラス、NAT とエンドポイント、停止スケジュール | **全章** |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、料金の 3 つの要素、減らす順番、情報の遅れ | 20 分 |
| [02 事前準備](docs/02-setup.md) | MFA、請求の閲覧の許可、予算アラートとメールの確認、Cost Explorer の有効化、Python | 30 分（**前日までに**） |
| [03 コストを見える化して、変化に気づく](docs/03-visualize.md) | 請求の画面、CSV の分析、コスト配分タグ、予算、コスト異常検出 | 50 分 |
| [04 見積もりと購入オプション](docs/04-pricing-options.md) | Pricing Calculator、5 つの購入オプション、コミットメントの計算演習 | 45 分 |
| [05 無駄を探す：わざと作って、見つけて、消す](docs/05-find-waste.md) | 4 つの無駄を作る・見つける・消す、Compute Optimizer などの紹介 | 40 分 |
| [06 設計で減らす：止める・選び直す・近道を作る](docs/06-redesign.md) | 停止スケジュール、gp2 → gp3、Graviton、S3、NAT、提案書づくり | 60 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | CDK のコード ①〜⑨、synth、デプロイ、対応表 | 35 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 消す順番、`cdk destroy`、消し残りの確認、翌日の確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | Data Exports、予算アクション、祝日対応など、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
cost-optimization-basics/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト（quiz.md）
├── images/                       ← 図・イラスト
├── data/                         ← 架空の「はやぶさ運送」のデータ
│   ├── hayabusa_cost_daily.csv   ← 3 か月分の請求データ（03 章）
│   ├── hayabusa_ec2_profile.csv  ← 時間帯ごとの EC2 の台数（04 章）
│   ├── hayabusa_resources.csv    ← リソースの台帳（05 章）
│   └── price_sheet.csv           ← 練習用の単価と割引率
├── lambda/
│   └── ec2_scheduler/            ← EC2 を停止・開始する Lambda（app.py）と IAM ポリシー（policy.json）
├── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts
│   ├── lib/cost-optimization-basics-stack.ts ← ①〜⑨
│   └── cdk.json                  ← 設定値（通知先・予算額・時刻・実験用の EC2 を作るか）
└── tools/                        ← 学生の PC で動かす Python スクリプト（どれも削除はしない）
    ├── analyze_cost.py           ← 請求 CSV の集計（AWS に接続しない）
    ├── plan_compare.py           ← Savings Plans の計算練習（AWS に接続しない）
    ├── compare_cost.py           ← gp2/gp3・Graviton・S3・NAT・停止の比較（AWS に接続しない）
    ├── find_waste.py             ← 無駄の候補の一覧（読むだけ）
    ├── leftovers.py              ← 消し残りの確認（読むだけ）
    ├── make_sample.py            ← 請求 CSV の作り直し（講師向け）
    ├── common.py                 ← 共通の関数
    └── requirements.txt          ← boto3
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材では、**EC2 インスタンス・EBS・Elastic IP・スナップショット** を作ります。どれも **置いている間ずっと課金** されます。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

東京リージョンの目安（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 1 時間あたり | 1 日放置すると | 1 か月放置すると |
|---|---|---|---|
| EC2 t3.micro 1 台（06 章） | 約 0.014 USD（約 2 円） | 約 0.33 USD（約 50 円） | 約 10 USD（約 1,500 円） |
| EC2 t4g.micro 1 台（06 章。07 章の CDK でも 1 台） | 約 0.011 USD（約 2 円） | 約 0.26 USD（約 40 円） | 約 8 USD（約 1,200 円） |
| 使っていない Elastic IP 1 個（05 章） | 約 0.005 USD（約 0.75 円） | 約 0.12 USD（約 18 円） | 約 3.65 USD（約 550 円） |
| EBS 合計 17 GiB（05・06 章） | ― | 約 0.06 USD（約 9 円） | 約 1.8 USD（約 270 円） |
| Lambda・EventBridge Scheduler・Budgets の通知・コスト異常検出 | ― | **ほぼ 0 円** | **ほぼ 0 円** |

- 実習の全体を 1 日で終え、その日のうちに消せば、**数十円程度** が目安です。
- **Cost Explorer の画面** は無料ですが、**Cost Explorer の API は 1 リクエストごとに 0.01 USD**（執筆時点）です。この教材のツールは、この API を **使いません**。
- **NAT ゲートウェイは作りません**（1 つで 1 日 約 1.5 USD。計算で比べるだけです）。
- 無料利用枠・クレジットの内容は、アカウントの作成日やプランで変わります。[AWS 無料利用枠](https://aws.amazon.com/free/) で確認してください。
- 料金は変わることがあります。正確な金額は [EC2](https://aws.amazon.com/ec2/pricing/on-demand/)・[EBS](https://aws.amazon.com/ebs/pricing/)・[VPC](https://aws.amazon.com/vpc/pricing/)・[Cost Explorer](https://aws.amazon.com/aws-cost-management/aws-cost-explorer/pricing/)・[Budgets](https://aws.amazon.com/aws-cost-management/aws-budgets/pricing/) の公式ページで確認してください。

> [!NOTE]
> `data/price_sheet.csv` の単価は、計算しやすいように丸めた **練習用の値** です。特に **割引率**（Savings Plans・リザーブド・スポット）は、実際の値ではありません。この教材は AWS の料金プランのしくみを学ぶためのもので、特定の契約をすすめるものではありません。

## 講師向けメモ

- **前日までの準備**：Cost Explorer の有効化（データが見えるまで約 24 時間）、請求の画面の **IAM アクセスの有効化**（ルートユーザーが必要）、予算の **メールアドレスの確認**（リンクは 12 時間で期限切れ）は、前日までに済ませてください。間に合わなくても、03〜06 章の分析と計算は CSV でできます。
- **購入させない**：学生の権限が AdministratorAccess だと、Savings Plans や RI を **購入できてしまいます**。心配なら、`savingsplans:CreateSavingsPlan`・`ec2:PurchaseReservedInstancesOffering` などを拒否するポリシーを付けてください。無料プランのアカウントでは、Savings Plans と RI は使えません。
- **1 人 1 つの学習用アカウントで**：コンソール編の名前（`hayabusa-*`）と CDK 版の名前（`cost-optimization-basics-*`）は固定です。**1 アカウント・1 リージョンに 1 人 1 セット** で実習させてください。コンソール編と CDK 版は、名前もタグの値も違うので、同時に置けます。
- **停止スケジュールの範囲**：Lambda は `AutoStop=true` の **すべての** インスタンスを対象にします。共有のアカウントで使うと、ほかの人のものも止まります。
- **組織（AWS Organizations）のアカウント**：コスト配分タグの有効化は **管理アカウント** だけです。メンバーアカウントでは、03 章の宿題は画面の紹介にしてください。
- **サンプルデータ**：`python tools/make_sample.py` で同じ CSV を作り直せます（乱数なし）。「10 月の NAT の急増」「11 月からのデバッグログ」「タグなしの費用」「24 時間動く開発環境」「たまり続ける S3 とスナップショット」を仕込んであります。金額や日付を変えると、本文の出力例も変わります。
- **2026 年 12 月時点の変更点**（本文に反映済み）
  - サポートプランの **Developer・Business・Enterprise On-Ramp は 2027 年 1 月 1 日に終了** の予定です。Trusted Advisor の全項目には **Business Support+ 以上** が必要です。
  - AWS Budgets の新しいメールの通知先は、**確認（検証）が必要** になりました。
  - **Database Savings Plans** と、使った量で課金される EBS **gp3a** が加わっています。
- **実機で未確認の部分**：CDK は AWS の認証情報なしで `cdk synth` まで、ツールと Lambda はサンプルデータと模擬の応答で確かめています。**AWS へのデプロイ・コンソールでの操作はしていません**。授業の前に、講師のアカウントで一度通してください。特に次の点は、実機で確かめてください。
  - 請求とコスト管理・Pricing Calculator・EventBridge Scheduler の画面の日本語の表記と、項目の位置
  - 02 章の、予算のメールアドレスの確認の流れ
  - 06 章で、1 つの `hayabusa-scheduler-role` を 3 つのスケジュールで使い回せること（だめなら、スケジュールごとに新しいロールを作成）
  - 07 章の CDK で、東京リージョンのスタックから予算（`AWS::Budgets::Budget`）を作れること
  - t4g.micro・t3.micro が、学生のアカウントのプランで起動できること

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
| [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | スケジュール・分岐・リトライ・承認待ち |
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

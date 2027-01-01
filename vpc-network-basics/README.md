# VPC とネットワークの基本を作って学ぼう 〜パブリック／プライベートサブネット、NAT、エンドポイント〜

![VPC とネットワークの基本を作って学ぼう](images/cover.svg)

> [!NOTE]
> この教材は **入門編**（AWS 認定ソリューションアーキテクト – アソシエイト（SAA）の学習中の人向け）です。AWS のマネジメントコンソールを使い、**クリックする場所と入力する値を 1 つずつ** 説明します。AWS を触るのが初めてでも進められます。

## 概要

架空の市立図書館「**みどり野図書館**」は、紙のカードで管理していた蔵書を、インターネットから検索できるようにすることになりました。あなたは、図書館から仕事を頼まれた **インフラ担当** です。

図書館からの注文は、次の 3 つです。

- **蔵書検索のページ** は、だれでもインターネットから見られるようにしたい
- **職員用のページ**（返却期限切れの一覧など）は、**外から絶対に見えない場所** に置きたい
- サーバーの管理は安全に。**SSH のポートは開けたくない**

この教材では、AWS の中に自分専用のネットワーク（**VPC**）を **部品を 1 つずつ手で組み立てて** 作り、注文をかなえます。さらに、わざと通信を止めて「**なぜ届かないのか**」をログで観察し、最後に同じ構成を **AWS CDK のコード** で作って答え合わせをします。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 自分専用のネットワーク（10.0.0.0/16）を作り、2 つの AZ にパブリック／プライベートのサブネットを 2 つずつ作る | **Amazon VPC**（サブネット・ルートテーブル） |
| 2 | パブリックサブネットをインターネットとつなぐ | **インターネットゲートウェイ** |
| 3 | 蔵書検索のページ（パブリック）と、職員用のページ（プライベート）を動かす | **Amazon EC2**（t3.micro・Amazon Linux 2023・user data） |
| 4 | 通信の許可をサーバーごとに決める。サブネットの「門」でも止めてみる | **セキュリティグループ**・**ネットワーク ACL** |
| 5 | SSH を使わず、ブラウザからサーバーに入る | **Session Manager** ＋ **インターフェイス型の VPC エンドポイント** |
| 6 | プライベートのサーバーから、インターネットを通らずに S3 へ行く | **ゲートウェイ型の VPC エンドポイント**（S3） |
| 7 | プライベートのサーバーから、インターネットへ「出るだけ」の出口を作る（短時間だけ） | **NAT ゲートウェイ** ＋ Elastic IP |
| 8 | 許可・拒否された通信を記録して読む。届かない理由を自動で調べる | **VPC フローログ**・**Reachability Analyzer** |
| 9 | 同じ構成をコードで作り、1 回で消す（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **CIDR** の読み方（/16 と /24）と、サブネットの IP の数の計算、**AWS が予約する 5 つの IP**
- VPC を「VPC のみ」で作り、**サブネット・インターネットゲートウェイ・ルートテーブル** を 1 つずつ足して、**パブリックサブネット** と **プライベートサブネット** の違いを体で理解する
- **セキュリティグループ**（ステートフル）と **ネットワーク ACL**（ステートレス）の違い。**戻りの通信（エフェメラルポート）** を閉じると通信できない体験
- SSH を使わない接続（**Session Manager**）と、そのために必要な **インターフェイス型の VPC エンドポイント**（ssm・ssmmessages・ec2messages）
- **ゲートウェイ型（S3・無料）とインターフェイス型（時間課金）** のエンドポイントの違い
- **NAT ゲートウェイ** の役割と費用、**NAT インスタンス** との違い
- **VPC フローログ** で ACCEPT / REJECT を読む方法と、**Reachability Analyzer** で届かない原因を探す方法
- コンソールで作ったものと **CDK のコード** の対応

## この教材で扱う SAA の出題範囲

| 分野（SAA の出題分野） | この教材で扱う内容 | 章 |
|---|---|---|
| セキュアなアーキテクチャの設計 | SG と NACL の違い・使い分け、プライベートサブネットに置く理由、SSH を開けない管理（Session Manager）、IMDSv2 | 04・06 |
| セキュアなアーキテクチャの設計 | VPC エンドポイント（ゲートウェイ型 / インターフェイス型）、エンドポイントポリシー | 04・05 |
| 弾力性に優れたアーキテクチャの設計 | 複数の AZ にサブネットを分ける理由、NAT ゲートウェイの AZ と冗長化 | 03・05 |
| 高性能なアーキテクチャの設計 | CIDR の設計、サブネットの大きさ、VPC ピアリングと Transit Gateway（紹介） | 03・09 |
| コストを最適化したアーキテクチャの設計 | NAT ゲートウェイ vs NAT インスタンス vs ゲートウェイエンドポイント、パブリック IPv4 の課金、データ転送の料金 | 05・08 |
| （運用・トラブルシューティング） | VPC フローログ、Reachability Analyzer | 06 |

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | みどり野図書館の注文、VPC・サブネット・AZ とは、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | 予算アラート、ルートユーザーを使わない・MFA、作業用ユーザー、コンソールと CLI の準備 | 40 分 |
| [03 CIDR を計算して VPC を作ろう](docs/03-build-vpc.md) | CIDR とサブネットの計算、「VPC のみ」→ サブネット ×4 → IGW → ルートテーブル | 50 分 |
| [04 EC2 を置いて Session Manager で入ろう](docs/04-ec2-session-manager.md) | SG ×3、IAM ロール、インターフェイスエンドポイント ×3、Web 用 EC2・社内用 EC2 | 60 分 |
| [05 プライベートから外へ出よう](docs/05-endpoints-nat.md) | S3 ゲートウェイエンドポイントで dnf、NAT ゲートウェイを短時間だけ作ってすぐ消す | 40 分 |
| [06 通信を止めて観察しよう](docs/06-sg-nacl-flowlogs.md) | フローログ、SG の実験、NACL とエフェメラルポートの実験、Reachability Analyzer | 60 分 |
| [07 答え合わせ：同じ構成をコードで作る](docs/07-cdk.md) | CDK のコード ①〜⑪ の解説、コンソールとの対応表、deploy と destroy | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンソールで作ったものを消す順番、CDK の destroy、費用の確認 | 30 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | VPC ピアリングと Transit Gateway、IPv6、EC2 Instance Connect エンドポイント、困ったとき | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問 | 20 分 |

## フォルダ構成

```text
vpc-network-basics/
├── README.md                    ← この教材の入り口
├── docs/                        ← 各章の手順書と確認テスト
├── images/                      ← 図
├── userdata/
│   ├── web.sh                   ← 蔵書検索ページ（Web 用 EC2 の user data）
│   └── staff.sh                 ← 職員用ページ（社内用 EC2 の user data）
├── policies/
│   ├── flow-logs-trust-policy.json  ← フローログ用 IAM ロールの信頼ポリシー（06 章）
│   └── flow-logs-permissions.json   ← フローログ用 IAM ロールの権限（06 章）
├── infra/                       ← AWS CDK (TypeScript)：答え合わせ用（07 章）
│   ├── bin/app.ts               ← 設定（cdk.json）を読み、スタックを組み立てる
│   ├── lib/vpc-network-basics-stack.ts ← VPC・EC2・エンドポイント・フローログ（①〜⑪）
│   └── cdk.json                 ← 設定値（AZ・CIDR・enableNat）
└── tools/                       ← 学生の PC で動かす Python スクリプト（使わなくても進められる）
    ├── requirements.txt         ← boto3
    ├── subnet_calc.py           ← CIDR とサブネットの計算（AWS に接続しない）
    └── leftovers.py             ← 費用がかかるものの残りを調べる（読み取りだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材では、**動かしている時間で料金がかかるもの** を作ります。特に **NAT ゲートウェイ** は、何も通信しなくても 1 時間ごとに料金がかかり、**放置すると 1 か月で数千円** になります。05 章では **作って試したら、すぐに削除** します。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

時間課金のもの（東京リージョン・**執筆時点の概算**・1 ドル = 150 円で計算）：

| もの | いつ作るか | 1 時間あたり | 1 日放置した場合 |
|---|---|---|---|
| EC2 t3.micro × 2 台 | 04 章 | 約 4 円 | 約 100 円 |
| パブリック IPv4 アドレス（Web 用 EC2・NAT の Elastic IP） | 04・05 章 | 1 つ約 0.8 円 | 1 つ約 20 円 |
| インターフェイス型エンドポイント × 3（1 つの AZ） | 04 章 | 約 6 円 | 約 150 円 |
| **NAT ゲートウェイ**（＋ 通信量の処理料金） | 05 章（短時間だけ） | **約 9 円** | **約 220 円** |
| EBS（8 GB × 2）・フローログ・CloudWatch Logs | 04・06 章 | わずか | 数円〜十数円 |
| Reachability Analyzer | 06 章 | 1 回の分析ごとに約 15 円 | ― |

- 03〜08 章を **1 日で通して行えば、数十円〜数百円程度** が目安です（無料利用枠・クレジットの状況で変わります）。
- 費用を抑えるため、インターフェイス型エンドポイントは **1 つの AZ だけ** に置き、NAT ゲートウェイは **05 章の数十分だけ** 作ります。CDK の答え合わせでも、NAT は **既定で作りません**。
- AWS の新規アカウント向けの無料利用枠・クレジットのしくみは変わることがあります（執筆時点では、新規アカウントは「無料プラン」と「有料プラン」を選び、クレジットを受け取るしくみです）。**最新の情報は AWS の公式ページで確認してください**。
- 料金は変わることがあるので、正確な金額は [Amazon VPC の料金](https://aws.amazon.com/jp/vpc/pricing/)・[EC2 の料金](https://aws.amazon.com/jp/ec2/pricing/) などの公式ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 アカウント・1 リージョン・1 人 1 セット**：コンソールで作るものは `midorino-*`、CDK で作るものは `vpc-network-basics-*` の固定の名前です。共用のアカウントでは名前がぶつかったり、ほかの人のものを消したりするので、**1 人 1 つの学習用アカウント** を推奨します。VPC の上限（1 リージョン 5 個が既定）にも注意してください（コンソール版と CDK 版で 2 個使います）。
- **NAT ゲートウェイの消し忘れが最大のリスク** です。05 章の最後と 08 章の最初で、**NAT ゲートウェイと Elastic IP が残っていないこと** を必ず確認させてください（`tools/leftovers.py` でも確認できます）。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの手順も、執筆時点の画面の名前をもとに書いています。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点を確かめてください。
  - **S3 ゲートウェイエンドポイントだけで dnf が動くか**（05 章）：Amazon Linux 2023 のリポジトリは S3（`al2023-repos-<リージョン>-…` のバケット）にあるため、AWS の公式の案内では、NAT がなくても S3 ゲートウェイエンドポイントがあれば `dnf` が使えます。リポジトリの場所が変わると動かなくなるので、実際に確かめてください。
  - **フローログが CloudWatch Logs に届くまでの時間**（06 章）：集約間隔 1 分でも、数分〜10 分ほどかかることがあります。待ち時間に本文を読ませてください。
  - **Session Manager の ec2messages エンドポイント**：SSM エージェント 3.3.40.0 以降は、ec2messages の代わりに ssmmessages を使うようになりました（執筆時点の公式ドキュメント）。この教材では、古いエージェントでも動くように **3 つとも作ります**。費用を減らしたいときは、ec2messages を省いて動くかを講師のアカウントで確かめてください。
  - **06 章の NACL の実験中は、Web 用 EC2 への Session Manager も切れます**（Web 用 EC2 → エンドポイント（private-a）の通信も NACL を通るため）。実験の後で既定の NACL に戻すと、また接続できます。
  - **コンソールの画面の名前**：VPC の作成画面の「VPC のみ」「VPC など」、EC2 の起動画面の「メタデータのバージョン」など、名前や場所が変わることがあります。
- **NAT ゲートウェイの「リージョン単位」のモード**：2025 年 11 月に、AZ ごとに作る従来の NAT ゲートウェイに加えて、**リージョン単位（regional）で動く NAT ゲートウェイ** が登場しました（パブリックサブネットが不要で、AZ をまたいで自動で広がる）。SAA の試験や多くの資料は、まだ **AZ 単位の NAT ゲートウェイ（パブリックサブネットに置く）** を前提にしているため、この教材の本編も AZ 単位の NAT ゲートウェイを作ります。リージョン単位のモードは 05 章の NOTE と 09 章で紹介だけしています。
- **SSH は使いません**：セキュリティグループで 22 番を開けず、キーペアも作りません。接続はすべて **Session Manager** です。EC2 は **IMDSv2 必須** で作ります。
- **CDK の答え合わせ（07 章）は任意のデプロイ**：コードを読むだけでも学べるようにしています。デプロイする場合は、インターフェイスエンドポイントとパブリック IPv4 の時間課金があるので、**確認したらすぐに `cdk destroy`** させてください。`-c enableNat=true` を付けたときだけ NAT ゲートウェイを作ります。
- **CDK とコンソールのサブネットの CIDR** は同じにしています（`ec2.Vpc` は書いた順に 10.0.0.0/24 → 10.0.1.0/24 → 10.0.2.0/24 → 10.0.3.0/24 を割り当てるため、コンソールの設計もこの順番にしています）。同じ CIDR の VPC が 2 つあっても、つながない限り問題ありません（09 章の「ピアリングでは CIDR の重なりは NG」の話につなげられます）。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使わず、AZ は `cdk.json` で名前を指定。AMI は SSM パラメータをデプロイ時に解決）。CDK のフローログ用のロググループは、保存期間 1 週間・`RemovalPolicy.DESTROY` で明示的に作っています。
- 2026 年 12 月時点で、この教材で使うサービス（VPC・EC2・VPC エンドポイント・NAT ゲートウェイ・Systems Manager Session Manager・VPC フローログ・Reachability Analyzer・CloudWatch Logs）に、提供終了の予定は見つかりませんでした。

## 姉妹教材

| 区分 | 教材 | 主なテーマ |
|---|---|---|
| 入門編 | [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data で Web サイトを公開する |
| 入門編 | VPC とネットワークの基本を作って学ぼう（この教材） | VPC・サブネット・NAT・VPC エンドポイント・SG と NACL |
| 入門編 | [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | ALB・Auto Scaling で負荷分散と自動復旧 |
| 入門編 | [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | EC2 と RDS（マルチ AZ）で Web とデータベースを分ける |
| 入門編 | [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3・CloudFront（OAC）で静的サイトを配信する |
| 入門編 | [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | EBS・EFS・S3 の違い・マウントターゲット・スナップショット |
| 入門編 | [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | Lambda・API Gateway（HTTP API）・DynamoDB |
| 入門編 | [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | ユーザー・グループ・ロール・ポリシーと最小権限 |
| 入門編 | [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | キュー・DLQ・FIFO・ファンアウト・再試行 |
| 入門編 | [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード |
| 入門編 | [DynamoDB のテーブル設計を学ぼう](../dynamodb-basics/README.md) | パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| 入門編 | [ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) | ECR・タスク定義・サービス・ALB・自動復旧 |
| 入門編 | [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | キーポリシー・エンベロープ暗号化・ローテーション |
| 入門編 | [S3 を使いこなそう](../s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| 入門編 | [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | DNS・証明書・ルーティングポリシー・ヘルスチェック |
| 入門編 | [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | スケジュール・分岐・リトライ・承認待ち |
| 入門編 | [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | Budgets・Cost Explorer・購入オプション・無駄探し |
| 入門編 | [VPC 同士をつなごう](../vpc-connectivity/README.md) | ピアリング・Transit Gateway・PrivateLink |
| 入門編 | [CDK 入門：AWS の構成をコードで育てよう](../cdk-basics/README.md) | Construct・cdk diff・テスト・環境分け・ロールバック |
| 応用編 | [デスク環境モニター](../iot-desk-monitor/README.md) | AWS IoT 入門 |
| 応用編 | [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service 入門 |
| 応用編 | [SNS トレンド分析ボット](../trend-bot/README.md) | ストリーム処理 × AI × 検索エンジン |
| 応用編 | [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | ストリーム処理 × データウェアハウス |
| 応用編 | [リアルタイム株価風ダッシュボード](../market-dashboard/README.md) | Kinesis × Managed Service for Apache Flink × AppSync Events |
| 応用編 | [工場ラインの異常検知シミュレーション](../factory-digital-twin/README.md) | IoT × デジタルツイン × 機械学習 |
| 応用編 | [Web アクセスログの分析基盤](../web-log-dwh/README.md) | データレイク vs DWH |
| 応用編 | [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) | Amazon Bedrock で RAG 入門 |
| 応用編 | [オンライン対戦のマッチングとリーダーボード](../game-matchmaking/README.md) | GameLift Servers × ElastiCache for Valkey |
| 応用編 | [認証付きのチームボード](../serverless-auth-app/README.md) | Cognito × API Gateway（JWT）× DynamoDB |
| 応用編 | [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) | S3 署名付き URL × EventBridge × Step Functions × Rekognition |
| 応用編 | [コンテナで動く Web アプリと CI/CD](../container-cicd/README.md) | ECS on Fargate × CodePipeline × ブルー/グリーンデプロイ |
| 応用編 | [ライブ配信とリアルタイムチャット](../live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert |
| 応用編 | [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) | Textract × Bedrock × Step Functions |
| 応用編 | [AI コールセンター](../ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens |
| 応用編 | [わざと壊して学ぶ障害訓練](../chaos-drill/README.md) | Application Signals × AWS FIS |
| 応用編 | [セキュリティ監視と自動対処](../security-auto-remediation/README.md) | GuardDuty・Config × EventBridge × 自動修復 |
| 応用編 | [バックアップと災害復旧（DR）訓練](../backup-dr-drill/README.md) | AWS Backup × クロスリージョン × Route 53 フェイルオーバー |
| 応用編 | [複数アカウントを安全に管理しよう](../multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| 応用編 | [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| 応用編 | [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| 応用編 | [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| 応用編 | [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| 応用編 | [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| 総合演習 | [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 要件書だけから設計・構築・採点まで行う卒業課題 |
| 総合演習 | [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| 総合演習 | [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 自作の 65 問・130 分。採点と、弱点の復習まで |

登場する図書館・人物・蔵書はすべて架空のものです。

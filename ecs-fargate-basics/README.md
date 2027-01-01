# ECS と Fargate ではじめるコンテナ 〜イメージ・タスク定義・サービス・ALB〜

![ECS と Fargate ではじめるコンテナ](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**自分の PC に Docker を入れる必要はありません**。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の「**まめぞう和菓子店**」の Web サイトは、1 台のサーバーで動いています。お品書きを変えるたびにサーバーに入って直し、「練習用の PC では動いたのに、サーバーでは動かない」という事故も起きました。あなたは **システム担当** として、このサイトを **コンテナ** に作り変え、サーバーの世話が要らない **AWS Fargate** で動かすことになりました。

- **Dockerfile** を読み、AWS の **CloudShell** の中でイメージをビルドして、**Amazon ECR** に置く
- **タスク定義** を書いて、Fargate で **タスク** を動かし、ログを **CloudWatch Logs** で見る
- **タスク実行ロール** と **タスクロール** の違いを、「権限がないとどうなるか」の実験で確かめる
- **ECS サービス** と **ALB** で 2 つの AZ に分散し、タスクを止めて **自動復旧** を見る
- **ローリング更新** でサイトを止めずに入れ替え、わざと失敗させて **サーキットブレーカー** の動きを見る
- 負荷をかけて、**Auto Scaling** でタスクが増える様子を見る

最後に、同じ構成を **AWS CDK（TypeScript）** で作り、コンソールで作ったものと見比べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | イメージをビルドして、置いておく | **AWS CloudShell**（Docker 入り）・**Amazon ECR** |
| 2 | コンテナの設計図を書いて動かす | **Amazon ECS**（クラスター・タスク定義・タスク）・**AWS Fargate** |
| 3 | 権限を分けて渡す | **IAM**（タスク実行ロール・タスクロール） |
| 4 | 「本日のおすすめ」をイメージの外に置く | **AWS Systems Manager** パラメータストア |
| 5 | アクセスを振り分ける | **Application Load Balancer**（ターゲットタイプ ip） |
| 6 | 数を保ち、止めずに更新し、失敗したら戻す | **ECS サービス**（ローリング更新・デプロイサーキットブレーカー） |
| 7 | 混んだら増やす | **ECS Service Auto Scaling**（ターゲット追跡） |
| 8 | ログとメトリクスを見る | **Amazon CloudWatch** |
| 9 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript）・**AWS CodeBuild** |

ネットワークは、**NAT ゲートウェイを使わず**、パブリックサブネットだけの VPC です。タスクへの入口は、セキュリティグループで ALB だけにしぼります。

## この教材で学べること

- **コンテナと仮想マシン** の違い、イメージ・レイヤー・タグ・ダイジェスト
- ECS の **クラスター・タスク定義・タスク・サービス** の関係
- **タスク実行ロールとタスクロール** の違い（SAA でよく問われるところ）
- Fargate のネットワーク（`awsvpc`・タスクごとの IP・ターゲットタイプ **ip**）
- **自動復旧**・**ローリング更新**・**デプロイサーキットブレーカー**・**Auto Scaling**
- **EC2 起動タイプ・Fargate・Fargate Spot・EKS・Lambda**（と、App Runner・ECS Express Mode の現状）の使い分け
- コンソールで作ったものを **コード（CDK）** で書くと、どこが同じでどこが違うか

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | タスクロールの最小権限、SG の参照、秘密の値をイメージに入れない、イメージのタグの上書き禁止 | 03・04・05・09 |
| 弾力性に優れたアーキテクチャの設計 | マルチ AZ、サービスの自動復旧、ローリング更新とロールバック、ステートレス | 01・05・06 |
| 高性能なアーキテクチャの設計 | コンピューティングの選び方、ターゲット追跡スケーリング、ALB の負荷分散 | 01・05・06 |
| コストを最適化したアーキテクチャの設計 | Fargate の料金のしくみ、Fargate Spot、NAT ゲートウェイを使わない構成、後片付け | 01・08・09 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | コンテナと仮想マシン、ECS の 4 つの言葉、動かす場所の選び方 | 25 分 |
| [02 事前準備](docs/02-setup.md) | MFA・予算アラート・リージョン、CloudShell と Docker の確認、教材のアップロード | 25 分 |
| [03 イメージを作って ECR に置こう](docs/03-image-ecr.md) | Dockerfile、ビルド、お試しの実行、ECR への push | 35 分 |
| [04 タスク定義を作って、タスクを動かそう](docs/04-task.md) | VPC、2 つのロール、クラスター、タスク定義、ログ | 55 分 |
| [05 サービスと ALB で、止まらないサイトにしよう](docs/05-service-alb.md) | ターゲットタイプ ip、ALB、サービス、自動復旧 | 45 分 |
| [06 新しい版への更新と、Auto Scaling](docs/06-update-scaling.md) | ローリング更新、サーキットブレーカー、ターゲット追跡 | 55 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | コード ①〜⑩、PC に Docker がなくてもビルドするしくみ | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 消す順番、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | HTTPS・シークレット・Fargate Spot など、困ったときの対処、応用編への案内 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
ecs-fargate-basics/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト（quiz.md）
├── images/                       ← 図・イラスト
├── app/                          ← お店のサイト（コンテナの材料）
│   ├── Dockerfile                ← イメージの作り方（①〜⑧）
│   ├── server.py                 ← Web サーバー（Python の標準ライブラリ）
│   ├── menu.json                 ← 春と夏のお品書き
│   └── requirements.txt          ← boto3
├── tools/                        ← CloudShell で動かす Python スクリプト
│   ├── watch.py                  ← どのタスク・どの版が答えたかを表示する
│   ├── status.py                 ← サービスの様子を表示する（読むだけ）
│   ├── load.py                   ← 自分の ALB に負荷をかける（06 章）
│   └── leftovers.py              ← 消し残りを調べる（読むだけ）
├── lambda/image_build/app.py     ← CDK 版で、CodeBuild を始めて待つ Lambda
└── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
    ├── bin/app.ts                ← 設定を読み、スタックを組み立てる
    ├── lib/ecs-fargate-basics-stack.ts ← VPC・ECR・ロール・ECS・ALB（①〜⑩）
    ├── lib/image-build.ts        ← ④ CodeBuild でのイメージのビルド
    └── cdk.json                  ← 設定値（季節・タスクの最小と最大・CPU の目標）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材では、**時間課金** のものを作ります。**ALB・Fargate のタスク・パブリック IPv4 アドレス** は、だれもアクセスしなくても、消すまで料金がかかります。コンソール編だけで **1 時間に約 11 円、1 日放置すると約 270 円、1 か月で約 8,000 円** です。07 章の CDK 版も同時に動かすと **2 倍** になります。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

東京リージョンの目安（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 料金の決まり方 | 1 時間 | 1 日放置 |
|---|---|---|---|
| Fargate のタスク 2 個（0.25 vCPU・0.5 GB・Linux/x86） | 1 vCPU 時間 0.05056 USD＋1 GB 時間 0.00553 USD。秒単位・最低 1 分 | 約 4.6 円 | 約 111 円 |
| ALB 1 つ | 1 時間 0.0243 USD＋使った量（LCU） | 約 3.6 円〜 | 約 87 円〜 |
| パブリック IPv4 アドレス 4 つ（ALB に 2・タスクに 2） | 1 つ 1 時間 0.005 USD | 約 3 円 | 約 72 円 |
| ECR・CloudWatch Logs・CodeBuild（CDK 版） | 保存量・取り込み量・ビルドの時間 | ほぼ 0 円 | 数円程度 |
| CloudShell・ECS のクラスター・サービス・タスク定義・Parameter Store（標準） | そのものは無料 | 0 円 | 0 円 |
| **合計** | | **約 11 円** | **約 270 円** |

- 実習の全体（03〜08 章を 1 日で行う）では、**50〜150 円程度** が目安です。Auto Scaling の実験で、タスクが一時的に 4 個まで増えます。
- **NAT ゲートウェイは使いません**（時間課金がかかるため）。VPC を作る画面で、必ず「なし」にしてください。
- 料金は変わることがあります。正確な金額は [AWS Fargate の料金](https://aws.amazon.com/fargate/pricing/)、[Elastic Load Balancing の料金](https://aws.amazon.com/elasticloadbalancing/pricing/)、[Amazon VPC の料金](https://aws.amazon.com/vpc/pricing/)（パブリック IPv4）、[Amazon ECR の料金](https://aws.amazon.com/ecr/pricing/)で確認してください。無料利用枠は [AWS 無料利用枠](https://aws.amazon.com/free/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソール編（`mamezo-*`）と CDK 版（`ecs-fargate-basics-*`）の名前は固定です。1 つのアカウント・1 つのリージョンに 1 人 1 セットで実習させてください。
- **学生の PC に Docker は不要** です。コンソール編は CloudShell、CDK 版は CodeBuild でビルドします。07 章だけ、PC に Node.js（22 以上）と AWS CLI の認証情報が必要です。
- **時間が足りないとき**：07 章を講師のデモにするか、06 章の Auto Scaling を説明だけにすると、3 時間ほどに収まります。**04 章の終わり** が、時間課金を残さずに中断しやすい区切りです。
- **待ち時間**：ALB の作成（2〜3 分）、ローリング更新（3〜5 分）、サーキットブレーカー（5〜10 分）、Auto Scaling（3〜5 分、縮小は 15 分ほど）。どれも目安です。
- **CloudShell**：20〜30 分操作しないと切れ、ビルドしたイメージは消えます。ECR に push してあれば問題ありません。
- **最新の情報**（2026 年 12 月に公式ドキュメントで確認）：**App Runner** は 2026 年 4 月 30 日から新規の受付を終了し、**ECS Express Mode** が案内されています。CloudShell には Docker がはじめから入っています。
- **CI/CD は扱いません**。続きは応用編「[コンテナで動く Web アプリと CI/CD](../container-cicd/README.md)」に案内しています。
- **実機で未確認の部分**：CDK は AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの手順は公式ドキュメントをもとに書いています。授業の前に、講師のアカウントで 02〜08 章を一度通してください。特に次の点を確かめてください。
  - 東京リージョンの CloudShell での `docker build`・`docker run -p`・`docker push`
  - ECS の画面の項目名（日本語と英語が混ざることがあります）と、サービス作成で既存の ALB・リスナー・ターゲットグループを選ぶ流れ
  - 存在しないタグ（`v9`）への更新で、サーキットブレーカーが元に戻すまでの時間と、表示されるエラー
  - `load.py` の既定の強さで、タスクが増えるまでの時間
  - サービスを消したあとに残る CloudFormation のスタックや、Auto Scaling のアラーム
  - CDK 版のデプロイ（CodeBuild でのビルドを含む）と `cdk destroy` にかかる時間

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
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |

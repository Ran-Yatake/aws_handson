# EKS 入門：ECS で作ったアプリを Kubernetes で動かそう 〜Pod・Service・自動復旧〜

![EKS 入門](images/cover.svg)

架空の「まめぞう和菓子店」の Web サイトを題材に、**Kubernetes**（クバネティス）と **Amazon EKS** を、1 日で体験する教材です。

[ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) と同じ種類の小さなアプリを使います。「ECS のサービスは、Kubernetes では何に当たるか」を対応表で結びながら進むので、ECS を知っている人は、知識をそのまま生かせます。ECS の教材を終えていなくても、進められるように書いてあります。

作るだけではなく、**わざと壊して、自分で直す** 章があります。Kubernetes でいちばん役に立つのは、困ったときに調べる力だからです。

> [!WARNING]
> **EKS のクラスターは、何も動かしていなくても時間で課金されます。**
>
> | | 目安（東京・執筆時点・1 USD＝150 円） |
> |---|---|
> | 1 時間あたり（全部そろったとき） | **およそ 46 円**（ノードが 2 台なら およそ 63 円） |
> | 1 日放置すると | **およそ 1,100 円**（ノードが 2 台なら およそ 1,500 円） |
> | 1 か月放置すると | **およそ 33,000 円** |
>
> - **03 章から 08 章（後片付け）までを、同じ日に終わらせてください。** 続けて 6〜7 時間です
> - **途中でやめるとき** は、どの章からでも [08 章の「途中でやめるとき」](docs/08-cleanup.md#1-途中でやめるとき) へ進んでください
> - Kubernetes が作る **ALB と EBS は、`cdk destroy` だけでは残ることがあります**。必ず 08 章の順番で消してください

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使うもの |
|---|---|---|
| 1 | CloudShell でイメージを作り、置き場へ送る | **Amazon ECR** |
| 2 | クラスターが「あるべき姿」と「いまの姿」を見くらべ続ける | **Amazon EKS**（Auto Mode・Kubernetes 1.37） |
| 3 | Pod が必要になると、ノード（EC2）が自動で用意される | **EKS Auto Mode** |
| 4 | Ingress を書くと、ALB ができて公開される | **Application Load Balancer** |
| 5 | Pod が、鍵を持たずに「本日のおすすめ」を読む | **EKS Pod Identity**・**Parameter Store** |
| 6 | Pod が消えても、メモ帳のデータは残る | **Amazon EBS**（PersistentVolumeClaim） |
| 7 | 混むと、Pod の数が増える | **HorizontalPodAutoscaler** |

ネットワークとクラスターは AWS CDK で作り、**Kubernetes の中のものは、全部自分の手で `kubectl`** で作ります。

## この教材で学べること

- **ECS と Kubernetes の言葉の対応**（タスク ≒ Pod、サービス ≒ Deployment など）と、どちらを選ぶかの考え方
- **Pod・Deployment・Service・Ingress・ConfigMap・Secret・Namespace** の役目と、マニフェストの書き方
- 「あるべき姿」を保つしくみと、**自動復旧**（Pod を消しても戻ってくる）
- **Secret の base64 は暗号化ではない** こと
- **アクセスエントリ** と **Pod Identity** による、人とアプリの最小権限
- **ローリング更新と巻き戻し**、3 種類の **プローブ**、**requests と limits**、**HPA**
- `kubectl` の `get`・`describe`・`logs`・Events を使った **調べ方** と、よくある 7 つの故障
- EKS の料金のしくみ（標準サポートと延長サポート）と、**消し忘れない片付け方**

## 前提

- AWS アカウントと、管理者の権限（学習用のアカウントをおすすめします。ルートユーザーは使いません）
- Windows・Mac・Linux のどれかの PC。**Docker はいりません**
- AWS CLI 2.32.0 以上、Node.js 22 以上、Python 3.10 以上、`kubectl` 1.36〜1.38（入れ方は 02 章）
- ターミナルで `cd` やコマンドの実行ができること。CDK は初めてでもかまいません

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 時間の目安 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 料金、1 日の時間割、ECS との言葉の対応、Auto Mode、選び方 | 40 分 |
| [02 事前準備とイメージ作り](docs/02-setup.md) | 道具、サインイン、予算、ECR、CloudShell で v1・v2 を作る | 80 分 |
| [03 クラスターを作って入ろう](docs/03-cluster.md) **← 課金開始** | CDK、アクセスエントリ、`kubectl` の基本 | 60 分 |
| [04 Pod・Deployment・Service を動かそう](docs/04-workloads.md) | Namespace、ConfigMap、Secret、自動復旧、Service | 90 分 |
| [05 公開と権限（ALB・Pod Identity・EBS）](docs/05-expose-identity.md) | Ingress、最小権限、消えないディスク | 70 分 |
| [06 更新・プローブ・オートスケール](docs/06-update-scale.md) | ローリング更新、巻き戻し、requests と limits、HPA | 70 分 |
| [07 わざと壊して直そう](docs/07-troubleshoot.md) | 7 つの故障、調べる順番、ログ | 60 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) **← 課金終了** | 正しい順番、残りの確認、途中でやめる手順 | 50 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 困ったとき、本番とのちがい、ECS と EKS の比較、発展課題 | ― |
| [確認クイズ](docs/quiz.md) | SAA 形式の 4 択 10 問 | 30 分 |

01・02 章は前の日までに、03〜08 章は 1 日で行います。くわしい時間割は [01 章](docs/01-overview.md#1-日の時間割) にあります。

## フォルダ構成

```text
eks-basics/
├── README.md                    ← この教材の入り口
├── docs/                        ← 各章の手順書と確認クイズ
├── images/                      ← 図・イラスト
├── app/                         ← お店の Web アプリ（Python・Dockerfile）
├── infra/                       ← AWS CDK (TypeScript)
│   ├── bin/app.ts               ← 2 つのスタックを組み立てる
│   ├── lib/image-stack.ts       ← ECR（時間課金なし・02 章）
│   └── lib/cluster-stack.ts     ← VPC・EKS・ロール（★ 時間課金・03 章）
├── manifests/                   ← Kubernetes のマニフェスト
│   ├── 00-namespace.yaml 〜 60-hpa.yaml   ← 04〜06 章で、番号の順に使う
│   ├── addons/                  ← ログのアドオンの設定（07 章・選択）
│   └── broken/                  ← わざと壊したもの 7 つ（07 章）
└── tools/                       ← 学生の PC で動かす Python の道具
    ├── my_arn.py                ← アクセスエントリに書く、自分の ARN を調べる
    ├── set_image.py             ← マニフェストのアカウント ID を、自分のものにする
    ├── watch.py                 ← どの Pod が答えたかを 1 秒ごとに見る
    ├── staff.py                 ← 合言葉つきのページを開く（Secret の確認）
    ├── load.py                  ← 自分のサイトに負荷をかける（HPA の実験）
    ├── leftovers.py             ← 消し残りを調べる（読むだけ）
    ├── aws_common.py・net_common.py   ← 上の道具が使う部品
    └── requirements.txt
```

## 費用

> [!WARNING]
> 時間割どおりに 1 日で終えて片付けると、合計で **300〜500 円くらい** の見込みです（東京・執筆時点・1 USD＝150 円）。消し忘れると、**1 日 およそ 1,100 円** がかかり続けます。

| 課金されるもの | 1 時間あたり（USD） | いつから |
|---|---|---|
| EKS クラスター（標準サポートの版） | 0.10（延長サポートの版だと 0.60） | 03 章 |
| NAT ゲートウェイ 1 つ | 0.062 | 03 章 |
| ノード（EC2）1 台の例：c6a.large ＋ Auto Mode の管理料 | 0.0963 ＋ 0.0116 | 04 章 |
| ALB 1 つ | 0.0243 | 05 章 |
| パブリック IPv4 アドレス 3 個 | 0.015 | 03・05 章 |
| **合計** | **およそ 0.31** | |

このほかに、ALB の処理量（LCU）・NAT を通るデータ・ノードのディスク・EBS・ログ・ECR の保管で、少しずつかかります。ノードの種類と台数は EKS が選ぶので、変わることがあります。最新の料金は、[EKS](https://aws.amazon.com/jp/eks/pricing/)・[EC2](https://aws.amazon.com/jp/ec2/pricing/on-demand/)・[VPC](https://aws.amazon.com/jp/vpc/pricing/)・[ELB](https://aws.amazon.com/jp/elasticloadbalancing/pricing/) のページで確かめてください。

## 講師・メンター向けメモ

- **この教材は、実際の AWS 環境ではまだ通しで確認していません。** 確認したのは、CDK の型検査と synth、マニフェストの構文と Kubernetes 1.37 の API 定義との照合、アプリと道具の手元での動作です。**授業の前に、必ず 1 回、自分のアカウントで 03〜08 章を通してください**
- 授業の前に確かめる点
  - Kubernetes 1.37 が、まだ **標準サポート中** か（予定では 2027 年 12 月 1 日まで）。過ぎていたら `infra/lib/cluster-stack.ts` の版を変える
  - Auto Mode の組み込みノードプールが、どの EC2 を選ぶか。学生のアカウントで起動できるか（vCPU のクォータ、無料プランの制限）
  - `metrics-server` が最初から入っているか（06 章の 3 節）
  - ALB ができるまでの時間と、更新のときに `watch.py` に `NG` が出るか
  - CloudWatch Observability アドオンが、`cloudwatch-logs-only.json` の設定でログだけになるか（07 章の選択課題）
  - 08 章の手順のあと、`leftovers.py` が 0 件になるか
  - 新しい無料プランで EKS が使えるか
- 1 つのアカウントを何人かで使うと、クラスター名やロール名（`eks-basics-…`）が重なって失敗します。**1 人 1 アカウント** にしてください
- 03 章のデプロイは 10〜15 分、08 章の削除は 10〜20 分かかります。03 章は「デプロイを始めてから、コードを読む」順番にすると、待ち時間を使えます
- 時間が足りないときは、05 章の 3 節（EBS）、06 章の 1-5（最後の「`:v2` を適用して正しい姿に戻す」だけは行う）、07 章の 5-3（CloudWatch Logs）を飛ばせます。**08 章は飛ばせません**
- 広い権限を使っている所は、学生の管理者権限と、自分に付ける `AmazonEKSClusterAdminPolicy` です。本番での絞り方は 03 章にあります

## AWS 認定 SAA の出題範囲との対応

| SAA の分野 | この教材で触れること | 章 |
|---|---|---|
| セキュアなアーキテクチャの設計 | アクセスエントリ、Pod Identity、最小権限、Secret の扱い、プライベートサブネット | 03・04・05 |
| 弾力性に優れたアーキテクチャの設計 | 自動復旧、複数の Pod、ヘルスチェック、ローリング更新、ALB | 04・05・06 |
| 高性能なアーキテクチャの設計 | HPA、ノードの自動拡張、requests と limits、EBS の使いどころ | 05・06 |
| コストを最適化したアーキテクチャの設計 | クラスターと延長サポートの料金、ECS との比較、消し忘れの防止 | 01・08・09 |

---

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
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |

# VPC 同士をつなごう 〜ピアリング・Transit Gateway・PrivateLink〜

![VPC 同士をつなごう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。
>
> VPC・サブネット・ルートテーブルがはじめての人は、先に「[VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md)」をやってください。この教材は、その続きです。

## 概要

架空の食品会社「**あかつき物産**」では、部署ごとに別々に VPC を作ってきました。**本社**・**店舗**・**共有サービス**（在庫照会などの社内システム）の 3 つです。ところが、VPC どうしは **つながっていない** ので、店舗から在庫を調べられません。あなたは、あかつき物産の **ネットワーク担当** として、3 つの VPC をつなぐことになりました。

VPC のつなぎ方は 1 つではありません。この教材では、**同じ 3 つの VPC** を **3 つの方法** でつなぎ直して、違いを体で覚えます。

- **CIDR が重なる** と、VPC はつなげないことを、失敗させて確かめる
- **VPC ピアリング** でつなぎ、**ルートテーブル** と **セキュリティグループ** の両方が必要なことを確かめる
- ピアリングは **推移的に通信できない**（間の VPC を通り抜けられない）ことを、実験で確かめる
- **Transit Gateway** に **止めずに引っ越し**、ルートテーブルを分けて **店舗どうしを通信させない** ようにする
- **PrivateLink** で、VPC どうしをつながずに **1 つのサービスだけ** を公開する
- **Site-to-Site VPN** と **Direct Connect** は、作らずに違いを学ぶ

最後に、どんなときにどれを選ぶかを **判断表** にまとめ、同じ構成を **AWS CDK（TypeScript）** で作ります。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 重ならない CIDR で、3 つの拠点を作る | **Amazon VPC**（パブリックサブネット・インターネットゲートウェイ） |
| 2 | 各拠点に、確認用のサーバーを置いて入る | **Amazon EC2**（t3.micro・Amazon Linux 2023）・**Session Manager** |
| 3 | VPC を 1 対 1 でつなぐ | **VPC ピアリング** |
| 4 | たくさんの VPC を 1 か所でつなぎ、行き先を分ける | **AWS Transit Gateway**（アタッチメント・ルートテーブル） |
| 5 | 1 つのサービスだけを、別の VPC に公開する | **AWS PrivateLink**（**Network Load Balancer**・エンドポイントサービス・インターフェイスエンドポイント） |
| 6 | 届かない原因を調べる（任意） | **Reachability Analyzer** |
| 7 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **CIDR の計画** がなぜ大事か、重なってしまったときにどうするか
- **VPC ピアリング** の 3 つの条件（行きのルート・帰りのルート・SG の許可）と、**推移的なルーティングができない** こと
- **Transit Gateway** の **関連付け** と **伝播** の違い、ルートテーブルを分けた **ネットワークの分離**
- **ロンゲストプレフィックスマッチ** を使った、止めない移行のしかた
- **PrivateLink** の作り方と、**一方通行・1 つのポートだけ・CIDR の重なりに強い** という特徴
- **ゲートウェイエンドポイント** と **インターフェイスエンドポイント** の違い
- **Site-to-Site VPN** と **Direct Connect** の違い
- つなぎ方の **費用の違い** と、選び方

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | SG で相手の VPC を許可する、ルートテーブルでの分離、PrivateLink で 1 つのサービスだけを公開、Session Manager | 03・04・05・06 |
| 弾力性に優れたアーキテクチャの設計 | 拠点が増えても広げやすいハブ構成、Direct Connect の予備に VPN、複数の AZ にアタッチする理由 | 05・06 |
| 高性能なアーキテクチャの設計 | ピアリング・Transit Gateway・PrivateLink・VPN・Direct Connect の使い分け、CIDR の設計 | 03〜06 |
| コストを最適化したアーキテクチャの設計 | 接続だけなら無料のピアリング、アタッチメントの時間課金、無料のゲートウェイエンドポイント、NAT を使わない接続経路 | 03〜06・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、つなぎ方の種類、完成する構成、アドレス計画 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーと MFA、予算アラート、VPC と vCPU の上限、CLI と Python（確認用） | 20 分 |
| [03 重ならない CIDR で 3 つの VPC を作ろう](docs/03-three-vpcs.md) | CIDR の重なりの実験、3 つの VPC、EC2 と Session Manager、「つながらない」ことの確認 | 50 分 |
| [04 VPC ピアリングでつなごう](docs/04-peering.md) | 接続・ルート・SG を 1 つずつ、推移的に通信できない実験、SG の参照、Reachability Analyzer（任意） | 50 分 |
| [05 Transit Gateway に引っ越そう](docs/05-transit-gateway.md) | 2 号店、アタッチメント、ルートテーブル、止めない移行、店舗どうしの分離、**章の最後に削除** | 70 分 |
| [06 PrivateLink で 1 つだけ公開しよう、そして選び方](docs/06-privatelink.md) | NLB、エンドポイントサービス、承諾、**削除**、エンドポイントの種類、VPN と Direct Connect、判断表 | 60 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | `mode` で 3 つのつなぎ方を切り替える CDK、synth、デプロイ、対応表 | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 消す順番、日をまたぐときに消すもの、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | CIDR が重なる VPC の実験、別アカウント、DNS、困ったとき | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
vpc-connectivity/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト（quiz.md）
├── images/                       ← 図・イラスト
├── userdata/
│   └── site.sh                   ← 確認用サーバーの user data（全拠点で同じ。03 章で貼り付け、CDK でも使う）
├── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts                ← 設定を読み、スタックを組み立てる
│   ├── lib/vpc-connectivity-stack.ts ← 3 つのつなぎ方（①〜⑨）
│   ├── lib/site.ts               ← 1 つの拠点（VPC + サブネット + EC2）
│   └── cdk.json                  ← 設定値（mode = peering / tgw / privatelink など）
└── tools/                        ← 学生の PC で動かす Python スクリプト（どれも読むだけ・計算だけ）
    ├── requirements.txt          ← boto3
    ├── cidr_check.py             ← CIDR の重なりを調べる（AWS に接続しない）
    ├── cost_estimate.py          ← つなぎ方ごとの費用の概算（AWS に接続しない）
    └── leftovers.py              ← この教材のリソースの消し残りを調べる
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材には、**置いておくだけで時間ごとに課金されるもの** がいくつもあります。いちばん高いのは **Transit Gateway のアタッチメント**（4 つで 1 日 約 1,000 円）です。**05 章と 06 章は、始めたらその日のうちに、章の最後の「削除」まで** 進めてください。全部終わったら [08 後片付け](docs/08-cleanup.md) を必ず実施してください。

東京リージョンの目安（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 1 つの単価（1 時間） | この教材で使う数 | 1 時間 | 1 日放置すると |
|---|---|---|---|---|
| EC2 t3.micro + パブリック IPv4 + EBS | 約 0.0136 + 0.005 USD + EBS | 3 台（03〜06 章） | 約 9 円 | 約 210 円 |
| VPC ピアリング接続 | **0**（別の AZ への通信は 1 GB あたり片道 約 0.01 USD） | 2〜3 本（04 章） | 0 円 | 0 円 |
| **Transit Gateway アタッチメント** | 約 0.07 USD + 1 GB あたり 約 0.02 USD | 4 つ（05 章だけ） | **約 42 円** | **約 1,000 円** |
| **NLB** | 約 0.0243 USD + 使用量（NLCU） | 1 つ（06 章だけ） | 約 4 円 | 約 90 円 |
| **インターフェイスエンドポイント** | 約 0.014 USD（AZ ごと）+ 1 GB あたり 約 0.01 USD | 1 つ（06 章だけ） | 約 2 円 | 約 50 円 |
| Reachability Analyzer（任意） | 分析 **1 回** あたり 約 0.10 USD | 1〜2 回 | 1 回 約 15 円 | ― |
| VPC・サブネット・ルートテーブル・SG・IGW | 0 | ― | 0 円 | 0 円 |

- 実習の全体（コンソール編を 1 日で行う）では、**200〜400 円程度** が目安です。07 章の CDK で `tgw` もデプロイすると、さらに 100 円ほどかかります。
- Transit Gateway のアタッチメントとエンドポイントは、**1 時間に満たなくても 1 時間分** として数えられます。作ったり消したりをくり返すと、その分だけ増えます。
- `python tools/cost_estimate.py` で、構成ごとの概算を計算できます。
- 無料利用枠・クレジットの仕組みは、アカウントを作った時期で違い、変わることもあります。[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。
- 正確な料金は、[Amazon VPC の料金](https://aws.amazon.com/vpc/pricing/)、[AWS Transit Gateway の料金](https://aws.amazon.com/transit-gateway/pricing/)、[AWS PrivateLink の料金](https://aws.amazon.com/privatelink/pricing/)、[Elastic Load Balancing の料金](https://aws.amazon.com/elasticloadbalancing/pricing/) で確認してください。

### 1 日で終わらないときは

**章の区切り** で中断するのが原則です。中断するときは、次のようにしてください。

| もの | 中断するとき | 理由 |
|---|---|---|
| Transit Gateway のアタッチメントと本体 | **必ず削除** | 1 日 約 1,000 円。「一時停止」はできない |
| インターフェイスエンドポイント・NLB | **必ず削除** | どちらも停止できない |
| EC2 | **停止** でよい | 停止中は EBS だけ（3 台で 1 日 約 11 円）。固定したプライベート IP はそのまま残る |
| VPC・サブネット・SG・ルートテーブル・ピアリング接続 | **残してよい** | 置いておくだけなら無料 |
| CDK のスタック | **`npx cdk destroy`** | もう一度デプロイすれば同じものができる |

**再開するとき** は、EC2 を **開始** し、数分待ってから Session Manager で入ります（パブリック IP は変わりますが、この教材では使わないので問題ありません）。くわしくは [08 章](docs/08-cleanup.md#1-日をまたぐときに消すもの) にあります。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソールの名前（`akatsuki-*`）と CDK の名前（`vpc-connectivity-*`）は固定です。**1 アカウント・1 リージョンに 1 人 1 セット** で実習させてください。
- **VPC の上限（1 リージョン 5 つ・既定）**：デフォルト VPC と 3 つの VPC で 4 つ、05 章の 2 号店で **ちょうど 5 つ** になります。03 章の「お試し VPC」は、その場で削除させてください。ほかの教材の VPC が残っていると足りなくなります。同じ理由で、**コンソール編と CDK 版は同時に置けません**（07 章の前にコンソール編を片付けます）。
- **vCPU の上限**：t3.micro は 1 台 2 vCPU で、05 章では 4 台 = **8 vCPU** 使います。新しいアカウントでは、オンデマンドの上限が低いことがあります。02 章で Service Quotas を確認させ、足りないときは引き上げを申請するか、05 章で本社の EC2 を停止して進めてください。
- **EC2 をパブリックサブネットに置いている理由**：Session Manager を使うための経路として、いちばん安いからです（03 章で、エンドポイント・NAT と比べています）。SG の受信は、インターネットに対して 1 つも開けていません。本番ではプライベートサブネットに置くのが基本です。
- **1 つの AZ だけ** を使っています（費用と手数のため）。本番では、Transit Gateway のアタッチメント・NLB・エンドポイントは **2 つ以上の AZ** に置くことを、口頭で補ってください。
- **CIDR の重なりと Transit Gateway の新機能**：2026 年 10 月に、Transit Gateway で **1:1 NAT**（アタッチメントごとにアドレスを変換する機能・有料）が使えるようになりました。これを使うと、CIDR が重なるネットワークもつなげます。教材と確認テストは、**1:1 NAT を使わない基本の動き** で説明し、NOTE で新機能に触れています。試験の問題が新機能を前提にしているとは限りません。
- **PrivateLink の新しい種類**：2024 年末の **リソースエンドポイント**（NLB なしで RDS などを共有）、2026 年 9 月の **トンネルエンドポイント**（CIDR の範囲を共有）が増えています。教材では、基本の **NLB + エンドポイントサービス** を扱います。
- **待ち時間の目安**：Transit Gateway とアタッチメントの作成・削除はそれぞれ数分、NLB のターゲットが正常になるまで数分です。待ち時間に「SAA 試験のポイント」を読ませてください。
- **実機で未確認の部分**：この教材は、CDK の `cdk synth`（すべての設定の組み合わせ）とスクリプトの動作（偽の応答を使ったもの）まで確認していますが、**AWS へのデプロイとコンソールの操作は試していません**。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - 03 章：CIDR が重なるピアリングを作ろうとしたときの、画面の表示（エラーになるか、「失敗」の状態で一覧に出るか）
  - 04 章：相手の VPC の CIDR ではない宛先を、ピアリング接続に向けるルートとして追加できること（推移性の実験）
  - 05 章：ルートを切り替える間も `reach` が通り続けること、2 枚のルートテーブルの画面の項目名
  - 06 章：同じアカウントからのエンドポイントの作成と承諾、在庫照会のログに出る送信元が NLB の IP になること
- 2026 年 12 月時点で、この教材で使うサービスに提供終了の予定は見つかりませんでした。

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
| [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | Budgets・Cost Explorer・購入オプション・無駄探し |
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

# はじめての EC2 で Web サイトを公開しよう 〜インスタンス起動から独自の Web ページ公開まで〜

![はじめての EC2 で Web サイトを公開しよう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の町「みどり町」にある小さなパン屋「**こむぎ堂**」が、お店紹介の Web サイトを作ることになりました。あなたは、店長から頼まれた **Web 担当** です。

「サーバーを 1 台借りて、そこに Web ページを置く」という、いちばん基本の形を、**Amazon EC2**（仮想サーバー）で 1 つずつ体験します。

- **リージョンと AZ** を選び、**デフォルト VPC** に **EC2 インスタンス**（Amazon Linux 2023・t3.micro）を起動する
- **AMI・インスタンスタイプ・EBS** が何を決めているのかを知る
- **セキュリティグループ** で **HTTP（80 番）だけ** を公開する（SSH の 22 番は開けない）
- **IAM ロール** を付けて、鍵を使わない **Session Manager** でサーバーにつなぐ
- **Apache（httpd）** を手で入れてページを公開し、次に **user data** で起動時に自動で入るようにする
- **Elastic IP** で住所（IP アドレス）を固定し、**CloudWatch** で CPU の使用率を見る
- **停止と終了** の違いを確かめ、**EBS スナップショット** と **AMI** で同じサイトを **複製** する

最後に、同じ構成を **AWS CDK（TypeScript）** で作り、コンソールで作ったものと見比べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 東京リージョンのデフォルト VPC の、パブリックサブネットにサーバーを置く | **Amazon VPC**（デフォルト VPC・インターネットゲートウェイ） |
| 2 | Amazon Linux 2023 の仮想サーバーを起動する | **Amazon EC2**（t3.micro）・**AMI**・**Amazon EBS**（gp3 8 GiB） |
| 3 | HTTP（80 番）だけを通す | **セキュリティグループ** |
| 4 | 鍵なしでサーバーにつなぐ | **AWS IAM**（IAM ロール）・**AWS Systems Manager**（Session Manager） |
| 5 | Web サーバーを入れて、お店のページを公開する | **Apache（httpd）**・**user data**（cloud-init） |
| 6 | 止めても変わらない IP アドレスを付ける | **Elastic IP** |
| 7 | CPU の使用率を見る・しきい値を超えたら知る | **Amazon CloudWatch**（メトリクス・アラーム） |
| 8 | ディスクを写し、同じサーバーを複製する | **EBS スナップショット**・**AMI** |
| 9 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **リージョン・アベイラビリティーゾーン（AZ）** の意味と、サーバーを置く場所の選び方
- EC2 を作る部品（**AMI・インスタンスタイプ・EBS・セキュリティグループ・IAM ロール**）の役割
- **セキュリティグループはステートフル** であることと、ネットワーク ACL との違い
- **IAM ロール** と **アクセスキー** の違い、**Session Manager** で鍵も 22 番も使わずにつなぐ方法、**IMDSv2**
- **user data は初回の起動のときだけ** 動くこと、うまく動かないときのログの見方
- **パブリック IP と Elastic IP** の違いと、**パブリック IPv4 アドレスの課金**
- **停止と終了** の違い、**EBS とインスタンスストア** の違い
- **スナップショットと AMI** で、サーバーを複製・別の AZ に移す方法
- **CloudWatch** の基本モニタリングと、**バースト可能なインスタンス（t3）** の CPU クレジット
- コンソールで作ったものを **コード（CDK）** で書くと、どこが同じでどこが違うか

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | セキュリティグループ（ステートフル）、IAM ロールとアクセスキー、Session Manager、IMDSv2、ルートユーザーと MFA | 02・03・04 |
| 弾力性に優れたアーキテクチャの設計 | リージョンと AZ、単一の AZ の弱点、AMI による複製・別の AZ への起動、スナップショット | 01・06 |
| 高性能なアーキテクチャの設計 | インスタンスタイプの選び方、バースト可能なインスタンス（t3）、EBS（gp3）とインスタンスストア | 01・05・06 |
| コストを最適化したアーキテクチャの設計 | 停止と終了の課金の違い、パブリック IPv4 アドレス・Elastic IP の課金、スナップショットと AMI の保存の費用、予算アラート | 02・05・06・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、EC2 とは、リージョンと AZ、EC2 を作る部品、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーを使わない・MFA、作業用のユーザー、予算アラート、リージョン、CLI（確認用） | 30 分 |
| [03 EC2 を起動して Session Manager でつなごう](docs/03-launch-ec2.md) | IAM ロール、セキュリティグループ、インスタンスの起動（AMI・タイプ・EBS・IMDSv2）、Session Manager | 40 分 |
| [04 Apache を手で入れて Web ページを公開しよう](docs/04-apache-manual.md) | dnf と systemctl、ページの作成、ブラウザで確認、SG のルールを外して試す（ステートフル） | 30 分 |
| [05 user data で自動化し、住所を固定して見守ろう](docs/05-user-data.md) | user data で 2 台目を起動、cloud-init のログ、Elastic IP、CloudWatch で CPU を見る | 50 分 |
| [06 止める・消す・複製する](docs/06-stop-snapshot-ami.md) | 停止と終了、インスタンスストア、スナップショット、AMI から複製、（任意）nginx に入れ替え | 50 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | デフォルト VPC と最小の VPC の違い、CDK のコード ①〜⑨、デプロイ、対応表 | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンソールで作ったものを消す順番、`cdk destroy`、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | HTTPS・独自ドメイン・Auto Scaling への道、アラームの通知、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
ec2-web-hosting/
├── README.md                    ← この教材の入り口
├── docs/                        ← 各章の手順書と確認テスト（quiz.md）
├── images/                      ← 図・イラスト
├── web/
│   └── user-data.sh             ← こむぎ堂のページを作る user data（05 章・07 章で使う）
├── infra/                       ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts               ← 設定を読み、スタックを組み立てる
│   ├── lib/ec2-web-hosting-stack.ts ← VPC・SG・IAM ロール・EC2・Elastic IP・アラーム（①〜⑨）
│   └── cdk.json                 ← 設定値（インスタンスタイプ・Elastic IP を付けるか など）
└── tools/                       ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt         ← boto3
    ├── check_site.py            ← サイトにくり返しアクセスして様子を見る（標準ライブラリだけ）
    └── leftovers.py             ← 課金が続くものの消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> EC2 は **動かしている時間** に、**パブリック IPv4 アドレス** は **付けている時間** に、**EBS・スナップショット・AMI** は **保存している容量と期間** に費用がかかります。特に **Elastic IP は、インスタンスに付けていなくても、止まったインスタンスに付けたままでも課金されます**。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

東京リージョンの概算（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 1 時間あたり | 1 日放置した場合 |
|---|---|---|
| EC2 t3.micro（Linux）1 台 | 約 0.014 USD（約 2 円） | 約 0.33 USD（約 50 円） |
| パブリック IPv4 アドレス 1 個（自動で付くもの・Elastic IP とも） | 約 0.005 USD（約 0.75 円） | 約 0.12 USD（約 18 円） |
| EBS gp3 8 GiB 1 つ（止めていても） | ― | 約 0.03 USD（約 4 円） |
| スナップショット・AMI（8 GiB 分） | ― | 数円程度（実際は使っている分だけ） |

- この教材では最大で **3 台** を同時に動かします。3 台をパブリック IP 付きで **1 日放置すると 200 円前後、1 か月なら 6,000 円前後** になります。
- 実習の全体（03〜07 章を 1 日で行う）では、**数十円〜百数十円程度** が目安です。
- **無料利用枠** の対象になることがあります（**執筆時点**：2025 年 7 月 15 日以降に作ったアカウントは「無料プラン」とクレジット、それより前のアカウントは作ってから 12 か月の無料利用枠）。仕組みは変わることがあるので、[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。
- 料金は変わることがあるため、正確な金額は [Amazon EC2 の料金](https://aws.amazon.com/ec2/pricing/on-demand/)、[Amazon VPC の料金（パブリック IPv4 アドレス）](https://aws.amazon.com/vpc/pricing/)、[Amazon EBS の料金](https://aws.amazon.com/ebs/pricing/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソールで作るものの名前（`komugido-web-sg`・`komugido-ec2-ssm-role` など）と、CDK のリソース名（`ec2-web-hosting-*`）は固定です。**1 つのアカウント・1 つのリージョンに 1 人 1 セット** で実習させてください。
- **デフォルト VPC が必要です**：コンソール編はデフォルト VPC（各 AZ にデフォルトサブネットがある状態）を前提にしています。削除されているアカウントでは、**VPC** → **アクション** → **デフォルト VPC を作成** で作り直せます（03 章の NOTE）。CDK 版は自分で VPC を作るので、デフォルト VPC は不要です。
- **SSH・キーペアは使いません**：接続は Session Manager だけです。AL2023 には SSM Agent が最初から入っていて、デフォルト VPC のパブリックサブネットからインターネット経由で Systems Manager につながります。**インスタンスにロールを付けてから Session Manager で「接続」できるようになるまで、数分かかることがあります**（03 章の TIP）。組織の SCP などで Systems Manager が制限されていると接続できません。
- **IMDSv2 必須**：起動の画面の **高度な詳細** → **メタデータのバージョン** を **V2 のみ（トークンは必須）** にさせています。AL2023 の AMI では既定でそうなっていることが多いですが、必ず確認させてください。user data のスクリプトも IMDSv2（トークン付き）でメタデータを読んでいます。
- **t3 の CPU クレジット**：コンソールで t3 を起動すると、クレジットの指定は既定で **unlimited（無制限）** です。05 章の負荷テストは 10 分で止まるようにしており、費用はごくわずかですが、`yes` を止め忘れて何日も 100% のまま放置すると、**追加の CPU クレジットの料金** がかかることがあります。
- **user data のページは「作ったときのまま」**：ページの下の「このページを返したサーバー」は、**user data が動いたときのインスタンス ID** です。06 章で AMI から複製したサーバーは、元のサーバー（web-2）の ID を表示します。これはわざとで、「AMI はディスクの写し」を体感させるためです。
- **パブリック IPv4 の課金**：2024 年 2 月から、パブリック IPv4 アドレスは使用中のものも 1 個ごとに時間課金です（執筆時点）。03〜06 章で最大 3 台・3 個になります。**06 章の終わりで web-1 を終了** させ、**08 章で Elastic IP を解放** させるところを、授業の最後に必ず確認してください。
- **CDK 版**：07 章は、学生の PC に Node.js（22 以上）と AWS CLI の認証情報が必要です。`cdk.json` の `useElasticIp` は既定で `false`（Elastic IP なし）です。CDK は **デフォルト VPC を `fromLookup` で探さず**、教材用の最小の VPC（パブリックサブネット 1 つ・NAT ゲートウェイなし）を作ります。`cdk synth` は AWS の認証情報なしでも動きます（AMI は SSM パラメータをデプロイ時に解決、AZ は `cdk.json` で名前を指定）。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの画面の名前・ボタンの位置も、変わっていることがあります。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - 起動の画面の項目の名前（「キーペアなしで続行」「IAM インスタンスプロフィール」「メタデータのバージョン」など）と、日本語の表記
  - Session Manager で「接続」ボタンが押せるようになるまでの時間
  - AMI の作成の画面の「再起動」の選択肢と、AMI の登録解除の画面で **関連付けられたスナップショットも削除** できるか
  - `web/user-data.sh` が、最新の AL2023 の AMI で問題なく動くか（`/var/log/cloud-init-output.log`）
- 2026 年 12 月時点で、この教材で使うサービス（EC2・EBS・VPC・IAM・Systems Manager・CloudWatch）に提供終了の予定は見つかりませんでした。**Amazon Linux 2023 のサポート終了は 2029 年 6 月 30 日**（執筆時点の公式ドキュメント）です。**Amazon Linux 2 は 2026 年 6 月 30 日にサポートが終了** しているので、古い資料を見て AL2 を選ばないよう注意させてください。

## 姉妹教材

**入門編**（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| はじめての EC2 で Web サイトを公開しよう（この教材） | EC2 × セキュリティグループ × Session Manager × AMI で、サーバー 1 台の Web サイトを公開する |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | VPC・サブネット・ルートテーブル・NAT ゲートウェイを自分で作る |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | ALB × Auto Scaling × 複数の AZ で、止まらない Web サイトにする |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | EC2 × RDS で、Web とデータベースを分ける |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3 × CloudFront（OAC）で、サーバーなしの静的サイトを配信する |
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
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |

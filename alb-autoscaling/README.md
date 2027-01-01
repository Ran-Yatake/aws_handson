# ALB と Auto Scaling で落ちない Web サイトにしよう 〜マルチ AZ・負荷分散・自動復旧・自動拡張〜

![ALB と Auto Scaling で落ちない Web サイトにしよう](images/cover.svg)

> [!NOTE]
> この教材は **入門編**（AWS 認定ソリューションアーキテクト – アソシエイト（SAA）の学習中の人向け）です。本編は **マネジメントコンソール** で 1 つずつ作り、最後に **AWS CDK** で同じ構成をコードで作って答え合わせをします。

## 概要

架空の地域イベント「**ひかり台フェス 2027**」の実行委員会では、チケットの案内サイトを **EC2 1 台** で動かしています。去年は、チケット発売日の 10:00 にアクセスが集中してサーバーが固まり、「サイトが見られない！」という問い合わせが殺到しました。

あなたは実行委員会の **Web 担当のボランティア** です。今年は、

- サーバーを **2 つのアベイラビリティーゾーン（AZ）** に分けて置き（**マルチ AZ**）
- **Application Load Balancer（ALB）** で、アクセスを複数のサーバーに **振り分け**（**負荷分散**）
- サーバーが壊れたら、**EC2 Auto Scaling** が新しいサーバーと **自動で入れ替え**（**自動復旧**）
- 混んできたら、CPU 使用率を見て **自動でサーバーを増やし**、空いたら減らす（**自動拡張**）

しくみを作って、「**落ちない Web サイト**」にします。ページには「**どの AZ の・どのインスタンスが返したか**」を表示するので、負荷分散や自動復旧の様子を **目で見て** 確かめられます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 2 つの AZ に パブリックサブネット を 1 つずつ作る（NAT ゲートウェイなし） | **Amazon VPC** |
| 2 | Web サーバーの「設計図」を作る（AMI・タイプ・SG・IAM ロール・IMDSv2・ユーザーデータ） | **EC2 起動テンプレート** |
| 3 | アクセスを振り分け、元気なサーバーにだけ送る | **Application Load Balancer**・**ターゲットグループ**・**ヘルスチェック** |
| 4 | Web サーバーは ALB からの通信だけを受け付ける（SSH は開けない） | **セキュリティグループ**（SG 参照）・**Session Manager** |
| 5 | サーバーの台数を、最小 2・最大 4 の範囲で保ち、壊れたら入れ替える | **EC2 Auto Scaling**（ELB ヘルスチェック） |
| 6 | 平均 CPU 使用率 50% を保つように、台数を増減する | **ターゲット追跡スケーリング** + **Amazon CloudWatch** |
| 7 | （任意）`/info/` だけを別のサイトに送る・アクセスログを残す | **パスベースルーティング**・**ALB のアクセスログ**（S3） |
| 8 | 同じ構成をコードで作り、消す | **AWS CDK**（TypeScript） |

## この教材で学べること

- **単一障害点（SPOF）** とは何か、**マルチ AZ** でどう避けるか
- **起動テンプレート** と **ユーザーデータ** で、同じ設定のサーバーを何台でも作る方法
- **ALB・リスナー・ルール・ターゲットグループ・ヘルスチェック** の関係
- **セキュリティグループの参照**（ALB の SG からだけ許可する）と、SSH を開けずに **Session Manager** で入る方法
- **Auto Scaling グループ** の 最小・希望・最大、**EC2 と ELB のヘルスチェック**、**ヘルスチェックの猶予期間**
- **ターゲット追跡スケーリング** の動き（増やすのは速く、減らすのはゆっくり）と、**ほかのスケーリングの種類**（ステップ・スケジュール・予測）
- **登録解除の遅延（Connection Draining）・スティッキーセッション・クロスゾーン負荷分散**
- **ALB・NLB・GWLB** の使い分け
- コンソールで作ったものを **CDK のコード** に読みかえる方法

## この教材で扱う SAA の出題範囲

| 分野（SAA の試験ガイドの分野） | この教材で扱う内容 | 章 |
|---|---|---|
| 分野 2：弾力性に優れたアーキテクチャの設計 | マルチ AZ、SPOF の排除、ALB による負荷分散、ヘルスチェック、Auto Scaling による自動復旧 | 01・04・05 |
| 分野 2：弾力性に優れたアーキテクチャの設計 | 疎結合とステートレス（セッションを外に置く）、スティッキーセッション、登録解除の遅延 | 04・06 |
| 分野 3：高性能なアーキテクチャの設計 | スケーリングポリシー（ターゲット追跡・ステップ・スケジュール・予測）、ウォームアップ、ELB の種類の選び方 | 06・09 |
| 分野 1：セキュアなアーキテクチャの設計 | SG の参照、SSH を開けない（Session Manager）、IMDSv2、最小権限の IAM ロール | 03・04 |
| 分野 4：コストを最適化したアーキテクチャの設計 | 必要なときだけ増やす、NAT ゲートウェイを使わない構成、パブリック IPv4 の課金、後片付け | 06・08 |

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | SPOF とマルチ AZ、ALB と Auto Scaling の役割、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | 学習用アカウント、ルートユーザーの MFA、IAM Identity Center、予算アラート、CLI | 30 分 |
| [03 まずは 1 台で公開しよう（起動テンプレート）](docs/03-single-ec2.md) | VPC・SG・IAM ロール・起動テンプレート（ユーザーデータ）、1 台で公開して SPOF を体験 | 50 分 |
| [04 ALB で振り分けよう](docs/04-alb.md) | ターゲットグループとヘルスチェック、ALB、SG 参照、ヘルスチェックの失敗を体験 | 45 分 |
| [05 Auto Scaling で自動復旧させよう](docs/05-auto-scaling.md) | Auto Scaling グループ（2/2/4）、インスタンスを終了して自動復旧、ELB ヘルスチェック | 45 分 |
| [06 混んだら増やそう（自動拡張）](docs/06-scaling.md) | ターゲット追跡（CPU 50%）、負荷をかける、スケールアウト・イン、CloudWatch、（任意）パスベースルーティング・アクセスログ | 70 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | CDK のコード ①〜⑫ とコンソールの対応、デプロイして動きを確かめる | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンソールで作ったものを消す順番、`cdk destroy`、消し忘れの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | プライベートサブネット化、HTTPS、スケジュール・予測スケーリング、インスタンスの更新、困ったとき | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問 | 20 分 |

## フォルダ構成

```text
alb-autoscaling/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト
├── images/                       ← 図・イラスト
├── userdata/
│   └── web.sh                    ← EC2 のユーザーデータ（コンソールでも CDK でも同じものを使う）
├── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts                ← 設定を読み、スタックを組み立てる
│   ├── lib/alb-autoscaling-stack.ts ← VPC・SG・起動テンプレート・ASG・ALB など（①〜⑫）
│   └── cdk.json                  ← 設定値（AZ・台数・CPU の目標・任意の機能のオン/オフ）
└── tools/                        ← 学生の PC で動かす Python スクリプト（任意）
    ├── requirements.txt          ← boto3
    ├── watch_site.py             ← ALB に一定間隔でアクセスし、どのサーバーが返したかを表示（標準ライブラリだけ）
    └── asg_status.py             ← Auto Scaling グループの台数・ヘルスチェック・活動を表示（読み取りだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材で作る **ALB と EC2 は、動いている間ずっと時間で課金** されます。さらに、**パブリック IPv4 アドレス**（EC2 に 1 つずつ・ALB に AZ ごとに 1 つずつ）にも **1 時間あたりの料金** がかかります。**実習が終わったら、その日のうちに [08 後片付け](docs/08-cleanup.md) を実施してください**。放置すると、使っていなくても毎日料金がかかり続けます。

東京リージョンの **執筆時点（2026 年 12 月）の概算** です。

| リソース | 数 | 1 時間あたり（概算） | 1 日放置した場合（概算） |
|---|---|---|---|
| ALB（時間料金 + わずかな LCU） | 1 | 約 0.03 USD | 約 0.7 USD |
| ALB のパブリック IPv4 | 2（AZ ごと） | 約 0.01 USD | 約 0.24 USD |
| EC2 t3.micro | 2〜4 | 1 台 約 0.014 USD | 2 台で 約 0.65 USD |
| EC2 のパブリック IPv4 | 2〜4 | 1 つ 約 0.005 USD | 2 つで 約 0.24 USD |
| EBS gp3 8 GB・詳細モニタリング | 2〜4 台分 | ごくわずか | 2 台で 約 0.2 USD |
| **合計（2 台のとき）** | | **約 0.08 USD（十数円）** | **約 2 USD（300 円前後）** |

- 実習の全体（03〜07 章を 1 日で行う）で、費用は **数十円〜数百円程度** が目安です。
- **NAT ゲートウェイは使いません**（1 つで 1 日 数 USD かかるため）。そのかわり EC2 を **パブリックサブネット** に置いています（理由と、本番でのやり方は 01 章と 09 章で説明します）。
- **新規アカウント向けの無料利用枠・クレジット** の内容は、時期によって変わっています（2025 年 7 月から、新しいアカウントはクレジット型の無料プランになりました。執筆時点）。自分のアカウントの状態は、**請求とコスト管理** のコンソールと **公式の無料利用枠のページ** で確認してください。
- 06 章の負荷のテストでは、t3 の **CPU クレジット（unlimited モード）** を少し使うことがあります。10 分程度なら、追加の料金はごくわずかです（06 章の NOTE）。
- 料金は変わることがあるため、正確な金額は **EC2・Elastic Load Balancing・VPC（パブリック IPv4）の公式料金ページ** で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 つのアカウント・1 つのリージョンに 1 人 1 セット**：コンソール版は `hikari-*`、CDK 版は `alb-autoscaling-*` の固定名を使います。ALB・ターゲットグループ・起動テンプレート・Auto Scaling グループの名前はリージョン内で一意なので、共用のアカウントでは名前がぶつかります。コンソール版と CDK 版は名前が違うので、同時にあっても衝突しません（ただし費用は 2 倍）。
- **AZ について**：`ap-northeast-1b` は、多くのアカウントで使えません。教材は **`ap-northeast-1a` と `ap-northeast-1c`** を使います（`cdk.json` の `availabilityZones` で変更可）。VPC のウィザードの「AZ のカスタマイズ」で 1a・1c を選ぶよう指示してください。
- **パブリックサブネットに置く理由（学習用の簡略化）**：EC2 が dnf でパッケージを入れたり、Session Manager（SSM）につないだりするには、外への通信が必要です。プライベートサブネットに置くと **NAT ゲートウェイ（時間課金・高め）または VPC エンドポイント（これも時間課金）** が必要になるため、費用を優先してパブリックサブネットにしています。そのかわり、**Web サーバーの SG は ALB の SG からの 80 番だけ** を許可し、インターネットから直接は届かないようにしています。本番ではプライベートサブネットに置く（09 章の課題 1）ことを、必ず授業で一言添えてください。
- **負荷のかけ方**：06 章では、Systems Manager の **Run Command**（`AWS-RunShellScript`）で、ASG のタグ（`aws:autoscaling:groupName`）を指定して、**シェルの無限ループで CPU を使い切る** コマンドを 10 分間実行します。追加のパッケージは不要です。`stress-ng` は AL2023 の標準のリポジトリにあるとは限らないため、補足の扱いにしています（`dnf search stress-ng` で確かめてから）。
- **t3 の CPU クレジット**：t3 は既定で **unlimited モード** です。standard モードにすると、起動直後のクレジットが少ないため **負荷をかけても CPU がベースライン（約 10%）に抑えられ、スケールアウトしない** ことがあります。起動テンプレートでクレジットの設定は変えないでください（既定のまま）。
- **詳細モニタリング**：起動テンプレートで **詳細モニタリング（1 分間隔）** を有効にしています。ターゲット追跡のアラームの反応が速くなります（わずかに費用がかかります）。
- **スケールインは遅い**：ターゲット追跡のスケールインのアラームは、**15 分間** 目標を下回り続けてから動きます（執筆時点）。06 章は、負荷を止めたあと 20 分ほど待つ時間ができます。その間に CloudWatch の章の内容を進める構成にしています。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの画面・ボタンの名前も変わることがあります。授業の前に、講師のアカウントで一度、03〜08 章を通して試してください。特に次の点を確かめてください。
  - ユーザーデータ（`userdata/web.sh`）が AL2023 の最新の AMI で最後まで動くか（`/var/log/cloud-init-output.log`）
  - VPC のウィザードで作ったパブリックサブネットの「パブリック IPv4 アドレスの自動割り当て」の既定値（03 章で手で有効にしています）
  - Run Command の負荷で、平均 CPU が 50% を超え、4 台まで増えるか・何分かかるか
  - 06 章（任意）のアクセスログのバケットポリシー（東京リージョンの書き方）
- **起動設定（Launch Configuration）は使わない**：起動設定は新機能が追加されず、**2024 年 10 月 1 日以降に作られたアカウントでは新しく作れません**（執筆時点）。教材は起動テンプレートだけを使います。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使わず、AZ は `cdk.json` で名前を指定。AMI は SSM パラメータをデプロイ時に解決）。
- 2026 年 12 月時点で、この教材で使うサービス（EC2・EC2 Auto Scaling・Elastic Load Balancing・VPC・Systems Manager・CloudWatch）に、提供終了の予定は見つかりませんでした（上記の起動設定を除く）。

## 姉妹教材

### 入門編（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・Session Manager で 1 台の Web サーバーを公開する |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・IGW・NAT・SG と NACL の違い |
| ALB と Auto Scaling で落ちない Web サイトにしよう（この教材） | マルチ AZ・ALB・Auto Scaling で、負荷分散・自動復旧・自動拡張を作る |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | Web 層と DB 層を分け、RDS のマルチ AZ・バックアップを学ぶ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3 の静的ホスティング・CloudFront（OAC）・キャッシュ |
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

### 応用編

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

登場するイベント名・団体名・データはすべて架空のものです。

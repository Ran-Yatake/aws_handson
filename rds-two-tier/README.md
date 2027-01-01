# EC2 と RDS で 2 層構成の Web アプリを作ろう 〜プライベートサブネットの DB とバックアップ〜

![EC2 と RDS で 2 層構成の Web アプリを作ろう](images/cover.svg)

> [!NOTE]
> この教材は **入門編（AWS 認定ソリューションアーキテクト – アソシエイト（SAA）の学習中の人向け）** です。本編は **マネジメントコンソールでの操作** で進め、最後に **同じ構成を AWS CDK のコードで作る「答え合わせ」** をします。

## 概要

架空のカフェ「**ほしぞら珈琲**」は、夜空の見える小さな喫茶店です。これまで電話で受けていた席の予約を、Web で受け付けることになりました。あなたは、この店の Web 担当です。

予約のデータは、お店にとって大事な財産です。そこで、

- アプリを動かす **Web 層**（Amazon EC2）は **パブリックサブネット** に置き、
- 予約のデータを入れる **DB 層**（Amazon RDS for MySQL）は、インターネットから届かない **プライベートサブネット** に置き、
- DB には **Web 層のセキュリティグループからだけ** 入れるようにし、
- DB のパスワードは **RDS と AWS Secrets Manager に管理してもらい**、EC2 は **IAM ロール** の権限で取りに行く（パスワードを教材にもコードにも書かない）

**2 層構成** の Web アプリを作ります。さらに、「アルバイトさんが予約を全部消してしまった！」という事故を起こし、**手動スナップショット** と **ポイントインタイムリカバリ（PITR）** で **データを取り戻す** 練習をします。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | お客さまがブラウザで予約ページを開く（HTTP 80 番） | **Amazon VPC**（インターネットゲートウェイ・パブリックサブネット） |
| 2 | Web サーバーで予約アプリ（Python の Flask）が動く | **Amazon EC2**（t4g.micro・Amazon Linux 2023・user data） |
| 3 | アプリが DB のユーザー名とパスワードを取りに行く | **AWS Secrets Manager**（RDS が管理するシークレット）+ **IAM ロール** |
| 4 | Web 層の SG からだけ、DB に TLS で接続する | **Amazon RDS for MySQL 8.4**（db.t4g.micro・シングル AZ）+ セキュリティグループの参照 |
| 5 | DB は 2 つの AZ のプライベートサブネットに置ける | **DB サブネットグループ** |
| 6 | 毎日の自動バックアップ・手動スナップショット・PITR で戻せる | **RDS のバックアップ機能** |
| 7 | DB の負荷や接続数を見る | **Amazon CloudWatch**（メトリクス・**Database Insights**） |
| 8 | SSH なしで Web サーバーに入る | **AWS Systems Manager Session Manager** |
| 9 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **2 層構成** の考え方（Web 層と DB 層を分ける理由）と、**パブリックサブネット／プライベートサブネット** の違い（決めるのはルートテーブル）
- **セキュリティグループの参照**（「Web の SG からだけ 3306 番を許可」）と、ネットワーク ACL との違い
- **DB サブネットグループ** と、シングル AZ でも 2 つの AZ が必要な理由
- **RDS の作成**：エンジンとバージョンの選び方、インスタンスクラス、ストレージ、**暗号化（作成時にしか選べない）**、**パラメータグループ**
- **Secrets Manager による RDS のパスワード管理**（自動生成・自動ローテーション）と、**IAM ロール** で EC2 から安全に取り出す方法
- **user data** でアプリを自動で入れる方法と、**NAT ゲートウェイなし** で部品（dnf・pip）を入れるための考え方
- **自動バックアップと手動スナップショット** の違い、**スナップショットからの復元**、**ポイントインタイムリカバリ**、復元したあとの **接続先の切り替え**
- **マルチ AZ（可用性）** と **リードレプリカ（読み取り性能）** の違い、**RDS と Aurora** の違い、**RDS Proxy**
- **CloudWatch のメトリクス** と **Database Insights**（旧 Performance Insights）で DB の様子を見る方法
- 削除するときの **最終スナップショット** と **自動バックアップの保持** の扱い

## この教材で扱う SAA の出題範囲

| 分野（SAA の出題分野） | この教材で扱うこと | 章 |
|---|---|---|
| セキュアなアーキテクチャの設計 | プライベートサブネット、SG の参照、SG と NACL の違い、IAM ロール、Secrets Manager、暗号化（保管時・転送時）、IMDSv2、Session Manager | 03・04・05 |
| 弾力性に優れたアーキテクチャの設計 | マルチ AZ とリードレプリカ、DB サブネットグループ、自動バックアップと PITR、スナップショットの復元、RPO と RTO | 04・06 |
| 高性能なアーキテクチャの設計 | インスタンスクラス（バースト可能）、ストレージ（gp3）、リードレプリカ、RDS Proxy、Database Insights | 04・05・06 |
| コストを最適化したアーキテクチャの設計 | NAT ゲートウェイを使わない構成、S3 ゲートウェイエンドポイント（無料）、パブリック IPv4 の課金、スナップショットの保存料金、マルチ AZ の費用 | 01・03・06・08 |

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 2 層構成とは、RDS に任せられること、MySQL を選んだ理由、使うサービスと名前の一覧 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーを使わない、MFA、IAM Identity Center、予算アラート、リージョン、費用の目安 | 30 分 |
| [03 ネットワークを作ろう](docs/03-network.md) | VPC と 4 つのサブネット、ルートテーブル、S3 ゲートウェイエンドポイント、SG の参照、DB サブネットグループ | 40 分 |
| [04 RDS を作ろう](docs/04-create-rds.md) | パラメータグループ、RDS for MySQL の作成、Secrets Manager の管理パスワード、暗号化、バックアップの設定 | 40 分（待ち時間を含む） |
| [05 EC2 でアプリを動かそう](docs/05-deploy-app.md) | IAM ロール、user data、Session Manager、予約アプリの動作確認、TLS の確認、監視（CloudWatch・Database Insights） | 60 分 |
| [06 バックアップから戻そう](docs/06-backup-restore.md) | 手動スナップショット、事故（全件削除）、スナップショットの復元と PITR、接続先の切り替え、マルチ AZ とリードレプリカ | 70 分（待ち時間を含む） |
| [07 答え合わせ：同じ構成をコードで作る](docs/07-cdk.md) | CDK のコード ①〜⑪ を読む、コンソールとの対応表、`cdk synth`（デプロイは任意） | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 消す順番、最終スナップショット・自動バックアップの扱い、`cdk destroy`、費用の確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | ALB と Auto Scaling、RDS Proxy、名前の入れ替えによる切り替え、アラーム、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問 | 20 分 |

## フォルダ構成

```text
rds-two-tier/
├── README.md                   ← この教材の入り口
├── docs/                       ← 各章の手順書と確認テスト
├── images/                     ← 図
├── app/                        ← EC2 で動かす予約アプリ
│   ├── user-data.sh            ← EC2 の user data（05 章でコンソールに貼る・07 章の CDK も読む）
│   ├── app.py                  ← 予約アプリ本体（Flask）。user-data.sh の中にも同じものが入っている
│   ├── dbshell.py              ← EC2 の上で SQL を打つツール（hoshizora-db コマンド）
│   ├── hoshizora.service       ← アプリを常に動かすための systemd の設定
│   └── requirements.txt        ← アプリが使う Python のパッケージ
└── infra/                      ← 答え合わせ用の AWS CDK (TypeScript)
    ├── bin/app.ts              ← 設定を読み、スタックを組み立てる
    ├── lib/rds-two-tier-stack.ts ← VPC・SG・RDS・EC2 など（①〜⑪）
    └── cdk.json                ← 設定値（AZ・Web を開く相手の IP・削除時のスナップショット）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材で作る **RDS（DB インスタンス）** と **EC2** は、**動かしている時間** に応じて費用がかかります。さらに、**パブリック IPv4 アドレス** にも時間課金があり、**RDS のストレージ（20 GB）** と **手動スナップショット** は、置いておくだけで費用がかかります。06 章で **復元した DB は「別の DB インスタンス」** なので、その台数分の費用が増えます。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

東京リージョンでの **概算（執筆時点・オンデマンド・税別）** は次のとおりです。

| もの | 1 時間あたり | 1 日放置した場合 |
|---|---|---|
| RDS for MySQL db.t4g.micro（シングル AZ）1 台 | 約 0.025 USD | 約 0.6 USD |
| RDS のストレージ gp3 20 GB | ― | 約 0.1 USD（月に約 3 USD） |
| EC2 t4g.micro 1 台 | 約 0.011 USD | 約 0.26 USD |
| パブリック IPv4 アドレス 1 個 | 0.005 USD | 0.12 USD |
| Secrets Manager のシークレット 1 個 | ― | 約 0.013 USD（月に 0.40 USD を日割り） |
| （06 章）復元した RDS 1 台あたり | 約 0.025 USD | 約 0.6 USD ＋ストレージ |
| （06 章・任意）マルチ AZ にした場合 | RDS の費用がおよそ 2 倍 | ― |

- 03〜07 章を 1 日で通して行い、すぐに後片付けをすれば、費用は **数十円〜数百円程度** が目安です。**全部を 1 日放置すると 1〜2 USD 程度**（150〜300 円程度）、**1 か月放置すると数千円** になります。
- **NAT ゲートウェイは使いません**（作ると、それだけで 1 日 1.5 USD 程度かかります）。プライベートサブネットからは S3 ゲートウェイエンドポイント（無料）だけを使います。
- **無料利用枠** や **新規アカウント向けのクレジット** の仕組みは変わることがあります（執筆時点では、新しいアカウントはクレジット方式です）。自分のアカウントの状態は、公式ページと Billing コンソールで確認してください。
- 料金は変わることがあるため、正確な金額は [Amazon RDS for MySQL の料金](https://aws.amazon.com/jp/rds/mysql/pricing/) や [Amazon EC2 の料金](https://aws.amazon.com/jp/ec2/pricing/on-demand/) などの公式ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 アカウント 1 リージョン 1 セット**：コンソール版の名前は `hoshizora-*`、CDK 版の名前は `rds-two-tier-*` の固定名です。同じアカウント・同じリージョンで 2 人が実習すると、名前がぶつかります。コンソール版と CDK 版は名前と VPC の CIDR（10.0.0.0/16 と 10.1.0.0/16）が違うので、同時にあっても衝突しません（費用は 2 倍になります）。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。アプリ（`app/`）も、構文と入力チェックの部分だけを手元で確かめています。授業の前に、講師のアカウントで 02〜08 章を一度通してください。特に次の点は実機で確かめてください。
  - `user-data.sh` の `dnf install python3.12 python3.12-pip` が、その時点の Amazon Linux 2023 の AMI で成功するか（失敗する場合は 09 章の対処）
  - MySQL 8.4 のマスターユーザー（`caching_sha2_password`）に、PyMySQL が **TLS で** ログインできるか（パラメータグループで `require_secure_transport=1` にしています）
  - 06 章の **復元した DB のパスワード**：執筆時点の公式ドキュメントでは、スナップショット・PITR からの復元時に Secrets Manager の管理を指定できるのは **RDS for Oracle だけ** です。MySQL の復元先は「その時点のパスワード」を持つので、**元のシークレットの値（ローテーション前なら同じ）** で接続できる、という前提で手順を書いています。復元したインスタンスの「設定」タブに **マスター認証情報 ARN** が出るかどうかを確かめてください（出る場合は、そのシークレットを使えば確実です）。
  - コンソールの **データベースの作成** 画面の項目名（「標準作成」「フル設定」「無料利用枠」テンプレート、Database Insights の選択肢）は変わりやすいので、授業の前に画面を確認してください。
- **user data のサイズ**：`app/user-data.sh` には `app.py`・`dbshell.py`・`hoshizora.service` と同じ内容が埋め込まれています（user data の上限 16 KB に対して約 15 KB）。`app/` のファイルを直したときは、`user-data.sh` の中も同じように直してください。大きくしすぎると上限を超えます。
- **リードレプリカは作れない**：執筆時点では、**Secrets Manager でマスターパスワードを管理している RDS for MySQL からは、リードレプリカを作れません**（公式ドキュメントの制限事項）。06 章ではリードレプリカを「説明だけ」にし、マルチ AZ を任意の実習にしています。
- **Performance Insights → Database Insights（執筆時点）**：Performance Insights のコンソール画面は **CloudWatch Database Insights** に統合されつつあり、公式ドキュメントの中でも日付や既定のモードの書き方が揺れています。この教材では **スタンダード（7 日・追加料金なし）** を明示して選ばせています。アドバンストは有料なので選ばせないでください。
- **MySQL 8.0 は延長サポート（有料）**：RDS for MySQL 8.0 は 2026 年 7 月 31 日に標準サポートが終わり、それ以降は **RDS 延長サポート**（追加料金）の対象です。この教材は **MySQL 8.4（LTS）** を使います。学生が 8.0 を選ばないように注意してください。
- **SSH なし**：Web サーバーは 22 番を開けず、キーペアも作りません。接続は Session Manager だけです。パブリックサブネットにあるので、SSM のエンドポイント（インターフェイス型）は不要です。
- **Web を開く相手**：コンソール版は SG の HTTP のソースを **マイ IP** にさせています。学校のネットワークで外向きの IP が変わる場合は、教室の IP の範囲を指定するか、一時的に 0.0.0.0/0 にしてください（入力するのは架空の名前だけにさせてください）。CDK 版は `cdk.json` の `allowedCidr`（既定 0.0.0.0/0）で変えられます。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使わず、AZ は `cdk.json` で名前を指定。AMI は SSM パラメータをデプロイ時に解決）。
- 2026 年 12 月時点で、この教材で使うサービス（VPC・EC2・RDS for MySQL・Secrets Manager・Systems Manager・CloudWatch）に提供終了の予定は見つかりませんでした（Performance Insights の画面の統合、MySQL 8.0 の標準サポート終了は上記のとおり）。

## 姉妹教材

### 入門編

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2 × user data × Session Manager で、最初の Web サーバーを作る |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・IGW・NAT・SG と NACL を自分の手で組む |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | ALB × Auto Scaling × マルチ AZ で、増えて・減って・治る Web 層を作る |
| EC2 と RDS で 2 層構成の Web アプリを作ろう（この教材） | EC2 × RDS × Secrets Manager で、プライベートの DB とバックアップ・復元を学ぶ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3 × CloudFront（OAC）で、サーバーなしの Web サイトを配信する |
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

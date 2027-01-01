# DynamoDB のテーブル設計を学ぼう 〜キー・インデックス・TTL・ストリーム〜

![DynamoDB のテーブル設計を学ぼう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** と小さな Python スクリプトが中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の「**ことり文具店**」では、オンライン注文が増えて、表計算ソフトでの管理が限界になりました。店長の希望は「あのお客さんの注文をすぐ見たい」「まだ発送していない注文だけ見たい」「在庫の数え間違いをなくしたい」。あなたは **システム担当** として、注文データを **Amazon DynamoDB** に置くことになりました。

DynamoDB は、サーバーの管理がいらない **NoSQL** データベースです。RDB（リレーショナルデータベース）と同じ感覚で表を作ると、遅くて高いテーブルになってしまいます。この教材では、**「どう読むか」から先に考える** 設計のしかたを、3,000 件の注文データで **消費キャパシティーを測りながら** 学びます。

- 知りたいこと（**アクセスパターン**）を書き出し、**パーティションキー** と **ソートキー** を決める
- **Query** と **Scan** で同じ答えを取り出し、消費の差を **数字で** 確かめる
- **GSI** と **LSI** で「別の並べ方」を用意する
- **条件付き書き込み** と **トランザクション** で、在庫と注文の食い違いを防ぐ
- **RCU / WCU** を計算し、小さなテーブルでわざと **スロットリング** を起こす
- **TTL・ストリーム → Lambda・ポイントインタイムリカバリ（PITR）** を動かす

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 注文と商品を保存する | **Amazon DynamoDB**（オンデマンド・パーティションキー・ソートキー） |
| 2 | 金額の順・状態ごとに読む | **LSI**・**GSI** |
| 3 | 在庫と注文を一緒に正しく書く | **条件付き書き込み**・**トランザクション** |
| 4 | 1 秒あたりの上限を体験する | **プロビジョンドキャパシティー**（実験用の小さなテーブル） |
| 5 | 期限切れの取り置きを自動で消す | **TTL** |
| 6 | 注文の変化を受け取る | **DynamoDB Streams**・**AWS Lambda**（Python 3.12）・**CloudWatch Logs** |
| 7 | うっかり消した注文を取り戻す | **ポイントインタイムリカバリ（PITR）** |
| 8 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **RDB と DynamoDB の違い** と、アクセスパターンから設計する考え方
- **パーティションキー・ソートキー** の役割と、よいキー・悪いキー
- **Query と Scan** の違い（課金されるのは「返った量」ではなく「読んだ量」）
- **GSI と LSI** の使い分け、**結果整合性と強い整合性**
- **オンデマンドとプロビジョンド** の選び方と、**RCU / WCU の計算**
- **ホットパーティション** の原因と対策
- **TTL・Streams・PITR** の動きと注意点、**DAX・グローバルテーブル** の使いどころ（説明だけ）

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | Lambda の実行ロール（最小権限）、保存時の暗号化、PITR、ルートユーザーと MFA | 02・03・06・07 |
| 弾力性に優れたアーキテクチャの設計 | 複数 AZ への自動保存、トランザクション、ストリームによる疎結合、PITR、グローバルテーブル | 01・05・06 |
| 高性能なアーキテクチャの設計 | キー設計、GSI / LSI、Query と Scan、ホットパーティション、DAX | 01・03・04・05・06 |
| コストを最適化したアーキテクチャの設計 | オンデマンドとプロビジョンド、RCU / WCU、結果整合性の読み込み、TTL | 04・05・06 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | RDB との違い、アクセスパターン、キーの決め方、完成する構成 | 25 分 |
| [02 事前準備](docs/02-setup.md) | MFA、作業用のユーザー、予算アラート、CLI と Python | 30 分 |
| [03 テーブルを作って項目を操作しよう](docs/03-table-and-keys.md) | 2 つのテーブル、LSI、項目の作成・編集・削除、3,000 件の投入、コンソールで Query | 40 分 |
| [04 読み方を比べよう：Query・Scan・インデックス](docs/04-query-and-index.md) | 消費キャパシティーの実測、GSI、LSI、整合性 | 45 分 |
| [05 正しく書く・容量を見積もる](docs/05-write-and-capacity.md) | 条件付き書き込み、トランザクション、RCU / WCU の計算、スロットリング、ホットパーティション | 55 分 |
| [06 TTL・ストリーム・PITR](docs/06-ttl-streams-pitr.md) | 自動削除、Lambda で変化を受け取る、復元、DAX とグローバルテーブル（説明だけ） | 60 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | CDK のコード ①〜⑨、synth、デプロイ、対応表 | 35 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 消す順番、`cdk destroy`、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 発展課題、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
dynamodb-basics/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト（quiz.md）
├── images/                       ← 図・イラスト
├── lambda/
│   └── order_stream/app.py       ← ストリームを受け取る Lambda（06 章で貼り付け、07 章の CDK でも使う）
├── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts                ← 設定を読み、スタックを組み立てる
│   ├── lib/dynamodb-basics-stack.ts ← テーブル・LSI・GSI・TTL・ストリーム・PITR・Lambda（①〜⑨）
│   └── cdk.json                  ← 設定値（リージョン・PITR の日数）
└── tools/                        ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt          ← boto3
    ├── shopdata.py               ← 架空のデータを作る部品（ほかのスクリプトが使う）
    ├── load_orders.py            ← 注文 3,000 件と商品 10 件を入れる
    ├── compare_query_scan.py     ← Query・Scan・GSI・LSI の消費を比べる（読むだけ）
    ├── consistency_test.py       ← 結果整合性と強い整合性を比べる
    ├── place_order.py            ← トランザクションで注文を入れる
    ├── capacity_calc.py          ← RCU / WCU の計算の答え合わせ（AWS につながない）
    ├── throttle_test.py          ← 実験用テーブルでスロットリングを起こす
    ├── holds.py                  ← TTL の実験用の「取り置き」を作る・見る
    └── leftovers.py              ← この教材のリソースの消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材の中心は **オンデマンド** のテーブルなので、読み書きした分だけの課金です。ただし、05 章で作る **プロビジョンドの実験用テーブル `kotori-lab-provisioned` は、使わなくても時間で課金** されます。05 章の終わりに必ず削除してください。また、保存しているデータと PITR は、**消すまで** 容量に応じた課金の対象です。実習が終わったら **その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

東京リージョンの目安（**執筆時点＝2026 年 12 月**・Standard テーブルクラス・税別）：

| もの | 料金の決まり方 | この教材での目安 |
|---|---|---|
| オンデマンドの書き込み | 100 万ユニットあたり約 0.715 USD | 数万ユニット：**数円以下** |
| オンデマンドの読み込み | 100 万ユニットあたり約 0.1425 USD | 数千ユニット：**1 円未満** |
| 保存 | 25 GB までは無料枠、超えた分は 1 GB・1 か月あたり約 0.285 USD | 数 MB：**0 円** |
| プロビジョンド（1 RCU ＋ 1 WCU） | 1 時間あたり合計 約 0.0009 USD（毎月 25 RCU・25 WCU 分の無料枠あり） | **1 日放置しても数円**。ただし数字を大きくすると、その分だけ増える |
| PITR ／ 復元 | 1 GB・1 か月あたり約 0.228 USD ／ 復元 1 GB あたり約 0.171 USD | 数 MB：**1 円未満** |
| ストリーム・Lambda・Logs | Lambda のトリガーがストリームを読む分は無料。Lambda は呼び出しと実行時間 | 無料枠の範囲：**ほぼ 0 円** |

- 実習の全体では、**数円〜数十円程度** が目安です。
- 金額と無料枠は変わることがあります。[Amazon DynamoDB の料金](https://aws.amazon.com/dynamodb/pricing/)、[AWS Lambda の料金](https://aws.amazon.com/lambda/pricing/)、[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。
- **DAX とグローバルテーブルは作りません**（DAX はノードの時間課金、グローバルテーブルはリージョンの数だけ書き込みと保存の課金があります）。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソール編の名前（`kotori-*`）と CDK 版の名前（`dynamodb-basics-*`）は固定です。**1 つのアカウント・1 つのリージョンに 1 人 1 セット** にしてください。コンソール編と CDK 版は名前が違うので、同時に置けます。
- **データはだれが実行しても同じ**：`load_orders.py` は乱数の種を固定しています。C-001 さんの注文は 65 件、未発送は 101 件です。教材の中の消費キャパシティーは、公式の計算方法から出した **計算上の目安** で、実測ではありません。
- **LSI はテーブルの作成時にしか作れません**：03 章で LSI を忘れた学生は、テーブルを作り直すことになります（データを入れる前に確認させてください）。
- **待ち時間**：GSI の作成（04 章）は数分以上、TTL の有効化は最大で 1 時間ほど、**TTL の実際の削除は「期限から数日以内」** です。授業の中で TTL の削除が見られるとは限りません。PITR の復元（06 章）にかかる時間も保証がないので、早めに始めて、待つ間に DAX とグローバルテーブルの節を読ませてください。
- **最近の変更**（執筆時点の公式ドキュメント）：
  - GSI のキーに、属性を **パーティションキー・ソートキーそれぞれ最大 4 個** まで使えるようになりました（マルチ属性キー）。
  - TTL の削除の目安は「数日以内」です（古い資料では 48 時間以内）。
  - PITR の期間は 1〜35 日で選べます。短くしても料金は同じです。
  - グローバルテーブルに、マルチリージョンの強い整合性（MRSC）が加わりました。
- **Lambda のランタイム**：Python 3.12 を使います。公式ドキュメントの非推奨化の予定は 2028 年 10 月 31 日です。新しい版（3.13 以降）でもコードはそのまま使えます。
- **CDK 版**：Node.js（22 以上）が必要です。`TableV2` を使っているので、テンプレートでは `AWS::DynamoDB::GlobalTable`（レプリカは東京だけ）になります。
- **実機で未確認の部分**：CDK は認証情報なしの `cdk synth` まで、Python はモック（moto）での動作まで確認しています。**AWS へのデプロイと、コンソールの操作はしていません**。授業の前に、講師のアカウントで一度、02〜08 章を通してください。特に次の点を確かめてください。
  - テーブル作成画面での LSI の作り方と、GSI の作成画面の項目名
  - `compare_query_scan.py` の実測値が、教材の目安とどのくらい違うか
  - `throttle_test.py` が何件目で断られるか（バースト容量の残りで変わります）
  - Lambda の DynamoDB トリガーの画面の項目名と日本語の表記
  - PITR の復元にかかる時間
- 2026 年 12 月時点の公式ドキュメントでは、この教材で使う機能に提供終了の予定は見つかりませんでした。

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

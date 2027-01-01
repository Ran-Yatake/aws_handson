# SAA 模擬試験：65 問で実力を測ろう 〜採点と弱点の復習まで〜

![SAA 模擬試験：65 問で実力を測ろう](images/cover.svg)

> [!IMPORTANT]
> 65 問は、すべて **この教材のために作ったオリジナル** です。実際の試験問題ではありません。正答率を、**本番の点数や合否に換算することもできません**。弱い分野を見つけるために使ってください。
>
> [06](docs/06-answers-part1.md)〜[08 章](docs/08-answers-part3.md) と `print/answers.html` には答えが書いてあります。解き終わるまで開かないでください。

## 概要

AWS 認定ソリューションアーキテクト – アソシエイト（**SAA-C03**）と同じ、65 問・130 分の模擬試験です。分野の割合も、公式の試験ガイドに合わせています。

解いて終わりにはしません。**なぜほかの選択肢では違うのか** を全部の選択肢について読み、間違いの種類を分け、戻って手を動かす教材を決めるところまで進めます。

この教材で身につくことは、次のとおりです。

- 長い問題文から、**要件** と **選ぶ基準** を見つける
- 130 分を 3 周に分けて使い、最後の問題まで答える
- 似たサービスの違いを、1 文で説明する
- 自分の弱い分野と、間違い方のくせを知る

## 進め方

![模擬試験の進め方](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 試験の形式と受け方](docs/01-exam-format.md) | 問題数、採点の決まり、アプリの使い方 | 20 分 |
| [02 時間の使い方と設問の読み方](docs/02-how-to-read.md) | 3 周に分ける方法、例題 3 問 | 40 分 |
| [03 問題 第 1 部](docs/03-part1.md) | 問 1〜22 | 44 分 |
| [04 問題 第 2 部](docs/04-part2.md) | 問 23〜44 | 44 分 |
| [05 問題 第 3 部](docs/05-part3.md) | 問 45〜65 | 42 分 |
| [06 解答と解説 第 1 部](docs/06-answers-part1.md) | ⚠️ **解いてから** 読む | 40〜60 分 |
| [07 解答と解説 第 2 部](docs/07-answers-part2.md) | ⚠️ **解いてから** 読む | 40〜60 分 |
| [08 解答と解説 第 3 部](docs/08-answers-part3.md) | ⚠️ **解いてから** 読む | 40〜60 分 |
| [09 結果の見かたと復習計画](docs/09-results.md) | 分野と間違いの種類、タスクごとの復習先 | 40 分 |
| [10 間違いノート](docs/10-mistake-notes.md) | 書き方、記入例、ひな形 | 30 分〜 |
| [11 印刷して使う](docs/11-print.md) | 問題冊子と解答用紙 | 10 分 |
| [12 講師向けメモ](docs/12-instructor.md) | 授業での使い方、問題の直し方 | – |

試験と答え合わせで **5〜6 時間** ほどです。そのあとの復習は、弱い分野によって変わります。

## 対象と前提

- [学習ロードマップ](../ROADMAP.md) の **入門編をひととおり終えた人**。終えていない教材があっても、どこから学ぶかを決めるために受けられます。
- 本番の申し込みを考えている人、または申し込んだ人。
- 問題は日本語だけです。

## 費用について

**AWS の料金はかかりません。** AWS アカウントも要りません。復習で姉妹教材を動かすときは、それぞれの教材の「費用について」を読んでください。

## 使い方の早見

**画面で解く（おすすめ）**：フォルダごとダウンロードし、[app/index.html](app/index.html) をダブルクリックして、ブラウザーで開きます。インストールもネット接続も要りません。

- **本番モード**：130 分の時計、見直しの印、途中保存、自動の採点、分野ごとの結果
- **練習モード**：1 問ずつ答え合わせ。分野や「前に間違えた問題」だけを選べる

答えの記録は、そのブラウザーの中だけに残り、どこにも送られません。

**紙で解く**：[print/exam.html](print/exam.html) と [print/answer-sheet.html](print/answer-sheet.html) を印刷します。くわしくは [11 章](docs/11-print.md) にあります。

**エディターや GitHub で解く**：[問題 第 1 部](docs/03-part1.md) から読み、[解答用紙](templates/answer-sheet.md) を `my-notes/` にコピーして書きます。

## 試験の内訳

| 分野 | 本番の割合 | この教材 |
|---|---|---|
| セキュアなアーキテクチャの設計 | 30 % | 19 問 |
| 弾力性に優れたアーキテクチャの設計 | 26 % | 17 問 |
| 高パフォーマンスなアーキテクチャの設計 | 24 % | 16 問 |
| コストを最適化したアーキテクチャの設計 | 20 % | 13 問 |

- 1 つ選ぶ問題が 56 問、2 つ選ぶ問題が 9 問です。
- 難易度は、基礎 19 問、標準 36 問、応用 10 問です（作者の目安）。
- タスクごとの問題番号は [09 章](docs/09-results.md#3-分野とタスクごとの問題番号) にあります。扱っていない話題も、[同じ章](docs/09-results.md#6-この-65-問で扱っていない話題) にまとめました。

## フォルダ構成

```text
saa-mock-exam/
├── README.md               ← この教材の入り口
├── docs/                   ← 各章（⚠️ 06〜08 は解いた後に読む）
├── app/                    ← 模擬試験アプリ。index.html を開くだけで動く
│   ├── index.html
│   ├── style.css
│   ├── core.js             ← 採点と時間の計算
│   ├── app.js              ← 画面の動き
│   └── data.js             ← ⚠️ 問題と答え（道具が作る）
├── print/                  ← 印刷用のページ
│   ├── exam.html           ← 問題冊子
│   ├── answer-sheet.html   ← 解答用紙
│   └── answers.html        ← ⚠️ 解答と解説
├── templates/              ← 解答用紙・間違いノート・復習計画のひな形
├── my-notes/               ← 自分で作るメモの置き場所（git には入らない）
├── exam/
│   └── questions.json      ← ⚠️ 問題の正本。直すときはここだけを直す
├── tools/
│   ├── build.py            ← 正本から、docs・app・print を作る
│   └── test_core.js        ← 採点と時間の計算のテスト
└── images/                 ← 図
```

## 講師向けメモ

> [!NOTE]
> この節には、答えは書いていません。くわしい内容は [12 章](docs/12-instructor.md) にあります。

- **時間の形**：半日で本番と同じ形、90 分 × 3 回、毎日 5 問、1 問を深く話し合う形の 4 つを、12 章で紹介しています。
- **答えの扱い**：フォルダを渡すと、答えも渡ります（`docs/06`〜`08`、`print/answers.html`、`app/data.js`、`exam/questions.json`）。成績を付ける試験には使わないでください。答えを見せずに配りたいときは、問題冊子と解答用紙だけを印刷します。
- **問題の直し方**：`exam/questions.json` を直し、`python tools/build.py` を実行します。手で直した `docs/03`〜`08` は、次に作り直すと消えます。
- **確かめていないこと**：問題の仕様は、2026 年 12 月 31 日に AWS の公式ページで確かめましたが（14 問は 2027 年 1 月 1 日に見直し）、**実際の AWS で構成を作って動かしてはいません**。アプリは Windows の Microsoft Edge だけで動作を確かめました。授業の前に、使う端末で一度開き、試験の形式が変わっていないかを [公式ページ](https://aws.amazon.com/certification/certified-solutions-architect-associate/) で確かめてください。

## 姉妹教材

進める順番は [学習ロードマップ](../ROADMAP.md) を見てください。

**総合演習・模擬試験**

| 教材 | 主なテーマ |
|---|---|
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 要件書だけから設計・構築・採点まで行う卒業課題 |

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
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |

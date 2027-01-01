# 社内の頼みごとを引き受ける AI エージェントを作ろう 〜道具・権限・評価〜

![表紙](images/cover.svg)

## 概要

「明日の 14 時から、会議室を取って」「プロジェクター、金曜まで借りたい」。こんな社内の頼みごとを引き受ける **AI エージェント** を作る教材です。題材は、架空の会社「ことり台企画」の、会議室の予約と、備品の持ち出しです。

動かすだけなら、いまは難しくありません。この教材の中心は、その先です。

- **まちがえても、だまされても、大事なことは守られる** ように作る
- 変更の前に、**人が確かめる**
- 「ちゃんと動いている」を、**点数で** 言えるようにする

前半は、AWS を使わずに、自分のパソコンだけで進められます。付属の「まねのモデル」を使うので、料金もかかりません。後半で、Amazon Bedrock AgentCore に載せます。

- **レベル**：応用編
- **所要時間**：約 7 時間（2 日に分けるのがおすすめ）
- **リージョン**：東京（`ap-northeast-1`）

## 完成する構成

![全体構成図](images/architecture.svg)

| 役割 | 使うもの |
|---|---|
| 考える | Amazon Bedrock のモデル（既定は Claude Haiku 5.5。Amazon Nova 2 Lite・Claude Sonnet 5.6 に変えられる） |
| エージェントを動かす | Amazon Bedrock AgentCore Runtime |
| 悪い指示を見つける | Amazon Bedrock Guardrails |
| だれの頼みかを決める | Amazon Cognito |
| 承認を受けて、実行する | Amazon API Gateway（HTTP API）・AWS Lambda |
| データ・承認待ち・使った量 | Amazon DynamoDB |
| 記録 | Amazon CloudWatch Logs |

エージェントのロールは、予約のデータを **読むことしかできません**。書けるのは、承認の Lambda だけです。

## 学べること

- 道具を使うくり返しを、枠組みを使わずに、Converse API で書く方法
- モデルがまちがえにくい道具の、名前・説明・入力の形・エラーの作り方
- **権限を、モデルではなくコードと IAM で守る** 設計
- 承認待ち・有効期限・二重実行の防止（DynamoDB のトランザクション）
- プロンプトインジェクションのしくみと、Guardrails を含む、守りの重ね方
- 正解つきの質問 38 問での自動の採点と、モデル・プロンプトの比べ方
- 回数・時間・トークンの上限と、個人情報を残さない記録

**前提**

- Python の基本（関数・辞書・クラス）が読める
- 次の教材の内容を、だいたい知っている（同じ内容を知っていれば、やっていなくてもかまいません）
  - [IAM の基本](../iam-basics/README.md)
  - [サーバーレス API の基本](../serverless-api-basics/README.md)
  - [DynamoDB の基本](../dynamodb-basics/README.md)

生成 AI で社内の文書を探すしくみ（RAG）は、[社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) で学べます。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像](docs/01-overview.md) | エージェントとは、4 つの心配、構成、モデルの候補 | 30 分 |
| [02 事前準備](docs/02-setup.md) | Python、まねのモデル、サインイン、予算アラート | 45 分 |
| [03 道具を使うくり返しを書く](docs/03-converse-loop.md) | Converse API、`toolUse` と `toolResult`、本物のモデル | 60 分 |
| [04 道具・権限・承認の設計](docs/04-tools-approval.md) | 道具の作り方、利用者の決め方、承認、べき等性 | 60 分 |
| [05 AgentCore で動かす](docs/05-deploy-agentcore.md) | CDK を読む、デプロイ、IAM で確かめる | 75 分 |
| [06 悪い指示から守る](docs/06-injection-guardrails.md) | 攻撃の体験、守りの重ね方、Guardrails | 45 分 |
| [07 評価・上限・記録](docs/07-evaluation-limits-logs.md) | 自動の採点、モデルの比較、上限、ログ | 75 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 削除と、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | Harness・Gateway・Memory など、困ったとき | ― |
| [確認クイズ](docs/quiz.md) | SAA 形式の 10 問 | 20 分 |

2 日に分けるなら、1 日目は 01〜04 章（ほとんど手元だけ）、2 日目は 05〜08 章（デプロイから片付けまで）がきりのよい区切りです。

## フォルダ構成

```text
ai-agent-assistant/
├── README.md
├── docs/                       … 01〜09 章と、確認クイズ
├── images/                     … 図
├── agent/                      … エージェントの本体（手元でも AWS でも同じコード）
│   ├── main.py                 … AgentCore Runtime の中で動く入口
│   └── facility/               … くり返し・道具・承認・係・まねのモデル
├── lambda/approvals/           … 承認の API
├── eval/
│   ├── cases.json              … 正解つきの質問 38 問
│   └── run_eval.py             … 採点と比較
├── tools/                      … 会話・データの準備・消し残りの確認
├── tests/                      … テスト（モデルも AWS も使わない）
└── infra/                      … AWS の構成（CDK / TypeScript）
```

## 費用について（必ず読んでください）

> [!WARNING]
> モデルは、**呼んだ分だけ** 料金がかかります。特に、07 章の採点は、1 回で 100 回以上モデルを呼びます。始める前に出る見積もりを読んでから、`yes` と答えてください。終わったら、その日のうちに [08 後片付け](docs/08-cleanup.md) を行います。

置いておくだけで時間ごとに料金がかかるものは、作りません。下は、東京リージョン・執筆時点（2027 年 1 月）・1 USD = 150 円の目安です。

| 項目 | 料金のかかり方 | 目安 |
|---|---|---|
| モデル（Claude Haiku 5.5） | 100 万トークンで、入力 0.11・出力 0.55 USD | 頼みごと 1 回 約 0.2 円、採点 1 回 約 8 円 |
| モデル（Amazon Nova 2 Lite） | 同じく 0.396・3.311 USD | 1 回 約 0.9 円、採点 1 回 約 33 円 |
| モデル（Claude Sonnet 5.6） | 同じく 2.00・10.00 USD | 1 回 約 4 円、採点 1 回 約 137 円 |
| Guardrails | 1,000 文字ごとに 0.00015 USD | 頼みごと 1 回 0.2 円以下 |
| AgentCore Runtime | 会話が続く間の CPU（1 vCPU 時間 0.1276 USD）とメモリ（1 GB 時間 0.0169 USD）。プラットフォームバージョン V2 の料金 | 会話 1 回 1 円未満 |
| DynamoDB・Lambda・API Gateway・Cognito・Logs | 使った分 | 合わせて数円以下 |

**全体の目安は、Haiku だけなら 100 円以下、Nova との比較を入れて 200 円以下、Sonnet も採点すると 400 円ほど** です。料金は変わるので、[Bedrock](https://aws.amazon.com/bedrock/pricing/) と [AgentCore](https://aws.amazon.com/bedrock/agentcore/pricing/) の料金のページで確かめてください。

## 講師向けメモ

- **1 つのアカウント・1 つのリージョンに 1 セット** です。表・ロール・Runtime の名前を固定しているので、同じアカウントで 2 人がデプロイすると、失敗します。
- **モデルの最初の呼び出し** は、Marketplace の契約を始める操作です。組織で Marketplace やモデルを制限しているときは、事前に許可し、講師が 1 回呼んでおくと安心です。最大で 15 分ほど待つことがあります。
- **待ち時間**：`cdk deploy` に 5〜10 分、`cdk destroy` に数分〜10 分を見込んでいます。デプロイを待つ間に、05 章 2 節を読ませると、時間が余りません。
- **データの処理場所**：既定のモデル（`jp.`）は東京と大阪ですが、Guardrails の Standard ティア（日本語に必要）は、アジア太平洋のほかのリージョンも使います。Sonnet は `global.` です。組織の決まりに合うか、先に確かめてください。
- **Amazon Bedrock Agents（いまの名前は Agents Classic）** は、2026 年 7 月 30 日から新しい利用者を受け付けていません。この教材では使いません。
- **AWS を使わない授業** もできます。01〜04 章と、06 章の 2〜4 節、07 章の 3-1・5 節は、手元だけで進みます。
- 使っている版：Python 3.13（Runtime・Lambda）、Node.js 22 以上、boto3 1.42.21 以上、CDK の版は `infra/package.json`。

**実機で確かめていないこと**

この教材は、執筆のときに、AWS へのデプロイと、本物のモデルの呼び出しを **行っていません**。手元のテスト、DynamoDB などのまね（moto）、`cdk synth` で確かめています。授業の前に、1 回通してください。特に、次の点を見てください。

- Runtime の作成と、CDK で作った Runtime の MMDSv2 の状態（05 章の確認のコマンド）
- 本物のモデルの、07 章の点数。**合格になるとは限りません**。点数が低いときは、× の理由を読む教材として使えます
- Guardrails が、日本語の見本の文を、期待どおりに見分けるか（06 章）
- Runtime のロググループの名前と、行の形（07 章）
- コンソールの画面の言葉

## この教材で扱う SAA の出題範囲

| 分野 | 扱う内容 | 章 |
|---|---|---|
| セキュアなアーキテクチャの設計 | IAM ロールの分離と最小権限、Cognito と JWT、一時的な認証情報、データの処理場所 | 04・05・06 |
| 弾力性に優れたアーキテクチャの設計 | べき等性、条件付きの書き込みとトランザクション、失敗したときに閉じる設計、やり直しの上限 | 03・04・06 |
| 高性能なアーキテクチャの設計 | DynamoDB のキーと GSI、サーバーレスの実行環境の選び方 | 05 |
| コストを最適化したアーキテクチャの設計 | 使った分だけの料金、利用者ごとの上限、モデルの選び方、ログの保存期間 | 07・08 |

生成 AI のサービスそのものの問題は、SAA では多くありません。ただし、ここで使う IAM・DynamoDB・Lambda・Cognito の考え方は、中心の範囲です。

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
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |

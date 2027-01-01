# GitHub Actions で自動デプロイしよう 〜鍵を置かない OIDC 連携・テスト・承認〜

![表紙](images/cover.svg)

架空のジェラート店「くじら坂ジェラート」のサイトを題材に、**プルリクエストでテスト → 検証環境 → 承認 → 本番環境** までを自動にします。GitHub に AWS の鍵は置きません。**OIDC** で、その場限りの認証情報をもらいます。

CI/CD のしくみは、便利な分だけ、**本番への入口** にもなります。この教材では、動かすだけでなく、広すぎる信頼ポリシーで何が起きるか、外から来たプルリクエストの何が危ないか、本番に出した失敗をどう戻すかまで、手を動かして学びます。

## 完成する構成

![構成図](images/architecture.svg)

| 役割 | 使うもの | ひとこと |
|---|---|---|
| 自動化 | GitHub Actions | テスト・組み立て・デプロイ。公開リポジトリなら無料 |
| 承認 | GitHub の environment | 本番の前で止めて、人が確かめる |
| 本人の確認 | IAM の OIDC プロバイダー | GitHub が発行した証明書（トークン）を受け付ける |
| 入口の権限 | IAM ロール 3 つ | 差分を読むだけ・検証環境用・本番環境用 |
| 構成の管理 | AWS CDK・CloudFormation | 検証環境と本番環境を、同じコードから作る |
| サイト | Amazon S3・Amazon CloudFront | HTML などを置いて、配る |
| API | AWS Lambda | メニューと「本日のおすすめ」を返す |

## 学べること

- CI・継続的デリバリー・継続的デプロイの違い
- ワークフローの書き方（イベント・ジョブ・`permissions`・キャッシュ・成果物・同時実行の制御）
- **OIDC の信頼ポリシー** を、リポジトリ・environment・ブランチでしぼる方法と、広すぎる例の見分け方
- **最小権限**：GitHub には「CDK のロールを引き受けること」だけを許す。その先の権限もしぼる
- **1 回だけ作って、同じ成果物** を、検証環境と本番環境の両方に出す
- アクションの版の固定（SHA）、Dependabot、フォークと `pull_request_target`、スクリプトの埋め込みの危険
- 失敗の調べ方と、3 つのロールバックの使い分け
- AWS CodePipeline との比べ方

**前提**：AWS の基本（S3・Lambda・IAM ロール）と、Git の基本（commit・push・ブランチ）を知っていること。はじめての人は、[Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) と [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) を先に読むと楽です。CDK は、中身を書けなくても進められます。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像](docs/01-overview.md) | 手作業のデプロイの困りごと、CI/CD、作るもの | 30 分 |
| [02 事前準備](docs/02-setup.md) | 道具、テストを手元で動かす、公開リポジトリを作る | 60 分 |
| [03 最初のワークフロー](docs/03-first-workflow.md) | プルリクエスト、わざと失敗するテスト、`main` を守る | 75 分 |
| [04 OIDC で AWS とつなぐ](docs/04-oidc.md) | environment、土台のデプロイ、信頼ポリシーの実験室 | 90 分 |
| [05 検証・承認・本番](docs/05-deploy-pipeline.md) | 最初のデプロイ、承認、差分の読み方、同時実行の制御 | 90 分 |
| [06 CI/CD を守る](docs/06-security.md) | 版の固定、Dependabot、フォーク、埋め込みの危険 | 75 分 |
| [07 失敗の調べ方とロールバック](docs/07-troubleshoot-rollback.md) | 3 つの訓練 | 90 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 順番に消す、入口を閉じる | 40 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | CodePipeline との比較、発展課題、困ったときの表 | 30 分 |
| [確認問題](docs/quiz.md) | SAA 形式の 4 択 10 問 | 20 分 |

全体で 10 時間ほどです。**01〜04 章** と **05〜08 章** の 2 日に分けるのがおすすめです。

## フォルダ構成

```text
github-actions-cicd/
├── README.md
├── docs/                  … 教材の本文（01〜09 章と確認問題）
├── images/                … 図
├── infra/                 … 土台（CDK）。自分のパソコンから 1 回だけデプロイする
│   ├── cdk.json           … 自分のリポジトリの名前と番号を書く
│   └── lib/github-foundation-stack.ts
├── sample-app/            … お店のコード。自分の新しいリポジトリにコピーして使う
│   ├── .github/workflows/ … pr.yml・deploy.yml・release.yml・show-claims.yml
│   ├── .github/dependabot.yml
│   ├── bin/・lib/         … お店の AWS の構成（CDK）
│   ├── lambda/menu/       … API
│   ├── site/              … サイト
│   ├── scripts/           … ワークフローから呼ぶスクリプト
│   └── test/              … テスト
├── trust-examples/        … 信頼ポリシーの、よい例と悪い例
├── workflow-examples/     … ワークフローの、悪い例と直した例（動かない場所に置いてある）
└── tools/                 … 手元で使う道具（Python）
    ├── github_ids.py      … リポジトリの番号を調べる
    ├── trust_lab.py       … 信頼ポリシーを、AWS なしで判定する
    ├── check_workflows.py … ワークフローの危ない書き方を探す
    └── leftovers.py       … 消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> 置いてあるだけで時間ごとに料金がかかるものは、ありません。それでも、実習が終わったら、必ず [08 後片付け](docs/08-cleanup.md) を行ってください。**GitHub から AWS に入る入口** を残さないためです。

東京リージョンの目安です（**執筆時点**・1 ドル＝150 円で計算・税別）。

| もの | 料金の決まり方 | この実習での目安 |
|---|---|---|
| GitHub Actions（公開リポジトリ） | 標準のランナーは無料 | 0 円 |
| CloudFront | 転送量とリクエストの数。毎月の無料の枠がある | ほぼ 0 円 |
| Lambda | 呼び出しの数と時間。毎月の無料の枠がある | ほぼ 0 円 |
| S3 | 保存の量とリクエスト。デプロイ用のファイルが、環境ごとに数十 MB | 数円以内 |
| CloudWatch Logs | 取り込んだ量 | ほぼ 0 円 |
| IAM・OIDC プロバイダー・CloudFormation | 無料 | 0 円 |

- 実習の全体で **数円〜数十円** が目安です。1 か月放置しても、大きくは増えません。
- **非公開** リポジトリでは、GitHub Actions に無料の枠があり、超えた分は有料です。また、無料プランでは承認の機能が使えません。
- 正確な金額は、[CloudFront](https://aws.amazon.com/jp/cloudfront/pricing/)・[Lambda](https://aws.amazon.com/jp/lambda/pricing/)・[S3](https://aws.amazon.com/jp/s3/pricing/) の料金のページで確かめてください。

## 講師向けメモ

- **1 人 1 つの AWS アカウントで**：スタック・ロール・関数の名前は固定です。GitHub の OIDC プロバイダーも、1 アカウントに 1 つしか作れません。共用のアカウントで複数の学生が行うことは、できません。
- **GitHub アカウント**：学生が個人のアカウントを持っている必要があります。2 要素認証の設定も含めて、前の日までに済ませておくと、当日が楽です。公開リポジトリに、本名や学校名を書かないように伝えてください。
- **公開リポジトリが使えない場合**：承認は、GitHub Enterprise Cloud の非公開リポジトリなら使えます。どちらも使えないときは、`deploy.yml` の `deploy-production` を、`workflow_dispatch` で手で動かす別のワークフローに分けると、近い体験ができます（承認の記録は残りません）。
- **ペアでの実習**：相手をリポジトリの Collaborators に招待し、`production` の承認者を相手にして、Prevent self-review を付けると、本物の現場に近づきます。
- **ルールセットの前に**：03 章 5 節でルールセットを作ると、`main` に直接 push できなくなります。やり直しが必要な学生には、ルールセットを一時的に Disabled にしてもらってください。
- **待ち時間**：最初のデプロイは、検証環境と本番環境で、それぞれ 5〜10 分ほどかかります。その間に、05 章の 1・2・6 節を読むと、むだがありません。
- **安全の例について**：悪い例の信頼ポリシーとワークフローは、`trust-examples/`・`workflow-examples/` に置き、手元の道具で判定するだけです。AWS や GitHub に、わざと弱い設定を作る手順はありません。
- **版について**：アクションの版と SHA は、2026 年 12 月に、公式のリリースのページで確かめたものです。授業の前に、新しい版が出ていないか見てください。ランナーは `ubuntu-26.04` を指定しています。
- **実機で未確認の部分**：`tsc`・`cdk synth`・お店のテスト・スクリプトと道具の動作は、手元で（AWS と GitHub につながずに）確かめています。**AWS へのデプロイと、GitHub の上でワークフローを動かすことは、していません**。授業の前に、02〜08 章を通して試してください。特に、次の点を確かめてください。
  - 土台の `cfn-exec` のポリシー（しぼった権限）だけで、お店のスタックの作成・更新・削除が最後まで成功すること。足りない場合の逃げ道は、09 章 3 節にあります
  - 04 章 5 節で調べた番号と、実際のトークンの `sub` が同じ形になること
  - 承認待ちの実行が重なったときの、`concurrency` の動き
  - 07 章で、少し前の実行の成果物を受け取って、本番に出せること
  - GitHub と AWS の画面の、ボタンや項目の名前

## この教材で扱う SAA の出題範囲

| 分野 | 扱う内容 | 章 |
|---|---|---|
| セキュアなアーキテクチャの設計 | IAM ロール・信頼ポリシー・フェデレーション（OIDC）・最小権限・アカウントの分離・OAC | 04・05・06 |
| 弾力性に優れたアーキテクチャの設計 | 環境の分離、変更の自動化、ロールバック | 05・07 |
| 高パフォーマンスなアーキテクチャの設計 | CloudFront のキャッシュと、オリジンの振り分け | 05 |
| コストを最適化したアーキテクチャの設計 | 使った分だけのサーバーレスの構成 | 01・08 |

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
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |

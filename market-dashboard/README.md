# リアルタイム株価風ダッシュボードを作ろう 〜Kinesis × Managed Service for Apache Flink × AppSync Events 低遅延ストリーム処理入門ハンズオン〜

![リアルタイム株価風ダッシュボードを作ろう](images/cover.svg)

**架空の銘柄の株価（ティック）** を学生の PC から次々に流し、

- **Amazon Managed Service for Apache Flink** で、**移動平均** を計算し、**急騰・急落** を検知する
- 結果を **Amazon DynamoDB** に保存する
- **AWS AppSync Events**（WebSocket）で、ブラウザに **リアルタイムに配信** する
- 「ティックが生まれてから画面に表示されるまで」の **遅延を区間ごとに測る**

「株価風のリアルタイムダッシュボード」を、AWS 上に一から作ります。

データは、学生の PC で動かす Python のスクリプトが作る **疑似マーケット** のデータです。「もちもち製菓」「ねこのて運輸」など、**銘柄・会社名・価格はすべて架空** のもので、実在の企業や株価とは関係ありません。証券会社の API や有料のデータは必要ありません。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | 架空の 6 銘柄のティックを 0.5 秒ごとに作って送る | 学生の PC（`tools/ticker.py`） |
| 2 | ティックを順番に流す | **Amazon Kinesis Data Streams**（`market-dashboard-ticks`） |
| 3 | 移動平均の計算と、急騰・急落の検知 | **Amazon Managed Service for Apache Flink**（PyFlink） / **Amazon S3**（アプリの置き場所） |
| 4 | 処理の結果を流す | **Amazon Kinesis Data Streams**（`market-dashboard-signals`） |
| 5 | 結果を受け取り、配信と保存をする | **AWS Lambda**（writer） |
| 6 | ブラウザにリアルタイムに配信する | **AWS AppSync Events** |
| 7 | 銘柄ごとの最新値と、アラートの履歴を保存する | **Amazon DynamoDB** |
| 8 | 画面を開いたときの初期データを返す | **AWS Lambda**（snapshot）の関数 URL |

インフラはすべて **AWS CDK (TypeScript)** でコード化されているので、コマンド 1 つで作成・削除できます。

## この教材で学べること

- **ストリーム処理の基本**：イベント時刻、ウォーターマーク、ウィンドウ（スライディング / タンブリング）
- **Apache Flink**：Flink SQL と DataStream API（Python）の組み合わせ、**キー付き状態** とチェックポイント
- **マネージドな Flink の運用**：アプリを S3 に置いてデプロイする方法、起動・停止、ログの見方
- **リアルタイム配信**：AppSync Events の Pub/Sub と WebSocket のしくみ、GraphQL サブスクリプションとの違い
- **認証の分け方**：発行は IAM（Lambda だけ）、購読は API キー（ブラウザ）
- **DynamoDB の設計**：最新値を上書きするテーブルと、履歴を追加するテーブル（TTL つき）
- **低遅延の設計**：パイプラインの遅延を区間ごとに測り、効いている設定を見つける
- **コストを意識した運用**：時間課金のリソースを「使うときだけ動かす」

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 各サービスの役割と、1 件のティックの流れ | 20 分 |
| [02 事前準備](docs/02-setup.md) | ツールのインストール、AWS の認証、予算アラート、Flink のコネクタの取得 | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コードを読んでデプロイ | 30 分 |
| [04 疑似マーケットのデータを流そう](docs/04-ticker.md) | ランダムウォークと急変イベント、Kinesis への送信 | 30 分 |
| [05 Flink でストリーム処理しよう](docs/05-flink.md) | PyFlink のコード、キー付き状態、スライディングウィンドウ、起動と停止 | 50 分 |
| [06 DynamoDB と AppSync Events で配信しよう](docs/06-store-and-deliver.md) | writer Lambda、テーブルの設計、AppSync Events と GraphQL の違い | 40 分 |
| [07 ダッシュボードで遅延を測ろう](docs/07-dashboard.md) | リアルタイム画面、WebSocket のしくみ、遅延の計測とチューニング | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 課金を止めるための削除手順 | 15 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | ローソク足、出来高急増の検知、困ったときの対処 | ― |

## フォルダ構成

```text
market-dashboard/
├── README.md                  ← この教材の入り口
├── docs/                      ← 各章の手順書
├── images/                    ← 図・イラスト
├── infra/                     ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   ├── lib/market-dashboard-stack.ts
│   └── cdk.json               ← しきい値・ウィンドウの幅などの設定
├── flink/                     ← Managed Service for Apache Flink のアプリ（zip にして S3 へ）
│   ├── main.py                ← PyFlink：移動平均と急騰・急落の検知
│   └── lib/                   ← Kinesis コネクタの JAR を置く（02 章でダウンロード）
├── lambda/market/
│   ├── writer.py              ← Flink の結果を配信して DynamoDB に保存
│   ├── events_client.py       ← AppSync Events に発行する（IAM 署名）
│   └── snapshot.py            ← 画面を開いたときの初期データを返す
├── tools/
│   ├── ticker.py              ← 疑似マーケットのティックを Kinesis に送る
│   ├── download_connector.py  ← Flink の Kinesis コネクタを取得する
│   └── requirements.txt
└── dashboard/index.html       ← ブラウザで開くダッシュボード
```

## 費用について（必ず読んでください）

> [!CAUTION]
> この教材では、**使っていなくても時間単位で課金されるリソース** を作成します。とくに **Flink のアプリは、この教材でいちばん高いリソース** です。
> - **Managed Service for Apache Flink のアプリ**：**実行中 (RUNNING)** の間、KPU（処理の単位）の時間で課金されます。この教材は 1 KPU ですが、アプリの管理用に **さらに 1 KPU 分** が加わります。**データが流れていなくても** 課金されます。
> - **Kinesis Data Streams のシャード**：2 本のストリーム（各 1 シャード）が、**存在するだけで** 時間課金されます。Flink を止めていても課金は続きます。
>
> - Flink のアプリは、**使うときだけ起動** し、休憩中や授業の終わりには **停止** してください（05 章）。
> - 実習が終わったら、**その日のうちに** 必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中（3〜4 時間）の費用は、ほとんどの場合 **数百円程度** です。
- **Flink を動かしたまま 1 日放置すると千円前後、1 か月放置すると数万円** になることがあります。Flink を止めていても、Kinesis のシャードだけで **1 か月で数千円** かかります。
- DynamoDB（オンデマンド）、Lambda、AppSync Events は使った分だけの課金で、この教材の使い方ではごくわずかです。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページ（[Managed Service for Apache Flink](https://aws.amazon.com/managed-service-apache-flink/pricing/)、[Kinesis Data Streams](https://aws.amazon.com/kinesis/data-streams/pricing/)、[AppSync](https://aws.amazon.com/appsync/pricing/)）で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- 想定リージョンは **東京 (ap-northeast-1)** です。Managed Service for Apache Flink・AppSync Events が使えるリージョンであれば、他のリージョンでも動きます。
- リソース名（`market-dashboard-ticks`、`market-dashboard-flink` など）は固定なので、**1 アカウント・1 リージョンにつき 1 人 1 セット** しか作れません。
- **Flink のランタイムは 1.20**（`FLINK-1_20`）を使っています。2026 年 12 月時点で Managed Service for Apache Flink は Flink 2.2 / 2.3 にも対応していますが、2.x は破壊的変更を含み、コネクタも新しい版（6.x）に切り替える必要があるため、教材としては Apache Flink コミュニティの LTS である 1.20 を選んでいます（2.x への移行は 09 章の発展課題）。
- **Managed Service for Apache Flink Studio（ノートブック）は使いません。** Studio のランタイムは Flink 1.15 のままで、Flink 2.2 以降では Studio アプリケーションに対応していないためです。代わりに、本番と同じ「S3 に置いたアプリを実行する」形にしています。
- **旧 Kinesis Data Analytics for SQL アプリケーションは提供終了** しています（2025 年 10 月 15 日に新規作成の受付を終了、2026 年 1 月 27 日からアプリを削除）。古い資料にある「Kinesis Analytics の SQL」は使えないので注意してください。サービス名の「Kinesis Data Analytics」は「Managed Service for Apache Flink」に変わりましたが、CLI・API の名前は今も `kinesisanalyticsv2` です。
- Flink の Kinesis コネクタ（約 11 MB の JAR）は、学生が `tools/download_connector.py` で **Maven Central** から取得します（SHA-1 を確認します）。学内ネットワークで Maven Central に接続できない場合は、講師が事前に配布してください。
- `cdk deploy` の後、**Flink のアプリは停止状態 (READY)** で作られます。05 章で学生が自分で起動します。起動には数分かかります。
- **AppSync Events の API キー** は、学習用に CDK の出力（`DashboardConfig`）に含めて、HTML に貼り付けて使います。API キーの有効期限は **7 日** です（`cdk deploy` し直すと延長されます）。発行 (publish) は IAM に限定しているので、API キーが漏れても偽のデータは配信できませんが、URL やキーを外部に公開しないよう指導してください。
- 初期表示用の **Lambda 関数 URL は学習用に認証なし** です。
- 遅延の計測は、学生の PC の時計と AWS の時計を比べる区間があります。PC の時計がずれていると値がおかしくなるので、OS の時刻同期を有効にしておくよう伝えてください（07 章）。

## 姉妹教材

- [デスク環境モニター（IoT Core × Kinesis）](../iot-desk-monitor/README.md)
- [位置情報トラッキング（Amazon Location Service）](../location-tracker/README.md)
- [SNS トレンド分析ボット（Comprehend × OpenSearch）](../trend-bot/README.md)
- [ゲームのプレイログ分析基盤](../game-log-analytics/README.md)
- [工場ライン異常検知（デジタルツイン）](../factory-digital-twin/README.md)
- [Web アクセスログの DWH](../web-log-dwh/README.md)
- [社内手順書 Q&A アシスタント（Bedrock × RAG）](../manual-qa-assistant/README.md)
- [オンライン対戦ゲームのマッチングとリーダーボード（GameLift × FlexMatch）](../game-matchmaking/README.md)
- [認証付きのサーバーレス・チームボード（Cognito × WAF）](../serverless-auth-app/README.md)
- [画像投稿アプリの非同期処理パイプライン（Step Functions × Rekognition）](../image-pipeline/README.md)
- [コンテナで動く Web アプリと CI/CD（ECS on Fargate × CodePipeline）](../container-cicd/README.md)
- [ライブ配信とリアルタイムチャット（Amazon IVS × MediaConvert）](../live-streaming/README.md)
- [書類の自動読み取りと承認ワークフロー（Textract × Bedrock × Step Functions）](../document-workflow/README.md)
- [AI コールセンター（Amazon Connect × Lex）](../ai-contact-center/README.md)
- [わざと壊して学ぶ障害訓練（Application Signals × AWS FIS）](../chaos-drill/README.md)
- [セキュリティ監視と自動対処（GuardDuty・Config × 自動修復）](../security-auto-remediation/README.md)
- [バックアップと災害復旧（DR）訓練（AWS Backup × クロスリージョン）](../backup-dr-drill/README.md)
- [複数アカウントを安全に管理しよう（Organizations × SCP × IAM Identity Center × ログの集約）](../multi-account-governance/README.md)
- [GitHub Actions で自動デプロイしよう（OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック）](../github-actions-cicd/README.md)
- [古いサーバーを AWS へ引っ越そう（移行計画 × AWS DMS × RDS × 切り替えリハーサル）](../onprem-migration/README.md)
- [社内の頼みごとを引き受ける AI エージェントを作ろう（Bedrock × AgentCore × 人の承認 × 評価）](../ai-agent-assistant/README.md)
- [Terraform 入門：同じ構成を CDK と比べながら作ろう（state・plan・モジュール × CDK との比較）](../terraform-basics/README.md)
- [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう（EKS Auto Mode × Pod・Service × 自動復旧）](../eks-basics/README.md)
- [はじめての EC2 で Web サイトを公開しよう（【入門】EC2・セキュリティグループ・user data・AMI）](../ec2-web-hosting/README.md)
- [VPC とネットワークの基本を作って学ぼう（【入門】サブネット・ルートテーブル・NAT・エンドポイント）](../vpc-network-basics/README.md)
- [ALB と Auto Scaling で落ちない Web サイトにしよう（【入門】マルチ AZ・負荷分散・自動復旧・自動拡張）](../alb-autoscaling/README.md)
- [EC2 と RDS で 2 層構成の Web アプリを作ろう（【入門】プライベートサブネットの DB・Secrets Manager・バックアップ）](../rds-two-tier/README.md)
- [S3 と CloudFront で静的サイトを世界に配信しよう（【入門】S3・CloudFront・OAC・キャッシュ）](../s3-cloudfront-site/README.md)
- [EBS・EFS・S3 を比べて共有ストレージを作ろう（【入門】EBS・EFS・S3 の違い・マウントターゲット・スナップショット）](../efs-shared-storage/README.md)
- [Lambda と API Gateway ではじめるサーバーレス API（【入門】Lambda・API Gateway（HTTP API）・DynamoDB）](../serverless-api-basics/README.md)
- [IAM で安全な権限設計を学ぼう（【入門】ユーザー・グループ・ロール・ポリシーと最小権限）](../iam-basics/README.md)
- [SQS と SNS でシステムを疎結合にしよう（【入門】キュー・DLQ・FIFO・ファンアウト・再試行）](../sqs-sns-decoupling/README.md)
- [CloudWatch で監視とアラートを始めよう（【入門】メトリクス・ログ・アラーム・ダッシュボード）](../cloudwatch-monitoring/README.md)
- [DynamoDB のテーブル設計を学ぼう（【入門】パーティションキー・GSI・Query と Scan・TTL・ストリーム）](../dynamodb-basics/README.md)
- [ECS と Fargate ではじめるコンテナ（【入門】ECR・タスク定義・サービス・ALB・自動復旧）](../ecs-fargate-basics/README.md)
- [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう（【入門】キーポリシー・エンベロープ暗号化・ローテーション）](../kms-secrets-basics/README.md)
- [S3 を使いこなそう（【入門】ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL）](../s3-storage-management/README.md)
- [Route 53 と ACM で独自ドメインと HTTPS を使おう（【入門】DNS・証明書・ルーティングポリシー・ヘルスチェック）](../route53-acm-https/README.md)
- [EventBridge と Step Functions で業務を自動化しよう（【入門】スケジュール・分岐・リトライ・承認待ち）](../eventbridge-stepfunctions-basics/README.md)
- [AWS のコストを見える化して減らそう（【入門】Budgets・Cost Explorer・購入オプション・無駄探し）](../cost-optimization-basics/README.md)
- [VPC 同士をつなごう（【入門】ピアリング・Transit Gateway・PrivateLink）](../vpc-connectivity/README.md)
- [CDK 入門：AWS の構成をコードで育てよう（【入門】Construct・cdk diff・テスト・環境分け・ロールバック）](../cdk-basics/README.md)
- [総合演習：要件から設計して作ろう（【総合演習】要件書だけから設計・構築・採点まで行う卒業課題）](../capstone-challenge/README.md)
- [トラブルシューティング演習：壊れた AWS を直そう（【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す）](../troubleshooting-drill/README.md)
- [SAA 模擬試験：65 問で実力を測ろう（【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで）](../saa-mock-exam/README.md)

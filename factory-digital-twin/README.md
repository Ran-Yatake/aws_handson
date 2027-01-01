# 工場ラインの異常検知シミュレーションを作ろう 〜IoT × デジタルツイン × 機械学習ハンズオン〜

![工場ラインの異常検知シミュレーション](images/cover.svg)

架空の工場のライン（コンベア・プレス機・モーター）から、**温度・振動・電流** のセンサー値が 5 秒ごとに届きます。

- **AWS IoT Core** で、ラインのゲートウェイから MQTT でデータを受け取る
- **AWS IoT SiteWise** で、「ライン → 設備」という **工場の構造（アセットモデル）** をそのままクラウドに作り、データを整理・集計する
- **Amazon SageMaker AI** で、**異常検知モデル（Random Cut Forest）** を学習させ、届いたデータの「いつもと違う度合い」を点数にする
- 異常が見つかったら、**3D のデジタルツイン** の設備が赤く点滅し、**メールで通知** される

という「工場ライン異常検知シミュレーション」を、AWS 上に一から作ります。

センサーは学生の PC で動く Python の **シミュレーター** です。ボタン 1 つ（コマンド 1 行）で、「じわじわ振動が上がる」「一瞬だけ跳ね上がる」といった **異常を注入** できます。実物のセンサーや工場は必要ありません。

> [!NOTE]
> この教材は **やや上級者向け** です。IoT・データの整理・機械学習・可視化と、扱うサービスが多めです。姉妹教材の [デスク環境モニター](../iot-desk-monitor/README.md) を先に終えておくと、IoT Core の部分がスムーズに進められます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | ラインのゲートウェイ（シミュレーター）が、3 台分のセンサー値を送る | **AWS IoT Core**（MQTT・X.509 証明書） |
| 2 | ルールが、センサー値を「ライン → 設備」の形に整理して保存する | **AWS IoT SiteWise**（アセットモデル・測定値・変換・メトリクス） |
| 3〜5 | 同じデータから、異常スコアを計算して SiteWise に書き戻す | **AWS Lambda** + **Amazon SageMaker AI**（サーバーレス推論） |
| 6 | スコアがしきい値を超えたら、メールで知らせる | **Amazon CloudWatch** アラーム + **Amazon SNS** |
| 7 | 設備の状態を 3D で表示する | **Amazon API Gateway** + Lambda + 自作の 3D ビュー（Three.js） |
| A | 異常検知モデルを学習させる（最初に 1 回） | **Amazon S3** + **SageMaker AI**（学習ジョブ・Random Cut Forest） |

インフラは **AWS CDK (TypeScript)** でコード化されています。機械学習のモデル作りだけは、仕組みを一歩ずつ確かめられるように、学生が **Python スクリプト（boto3）** で実行します。

## この教材で学べること

- **IoT デバイスの接続**：X.509 証明書による認証、MQTT のトピック設計、IoT ルールでのデータの振り分け
- **産業データのモデル化**：SiteWise のアセットモデル・アセット・階層、4 種類のプロパティ（属性・測定値・変換・メトリクス）
- **デジタルツインの考え方**：現実の設備の構造と状態を、クラウドと画面の中に「双子」として映す
- **機械学習による異常検知**：教師なし学習（Random Cut Forest）、特徴量の標準化、学習 → モデル → 推論エンドポイントの流れ
- **コストを意識した推論**：呼ばれた分だけ課金される **サーバーレス推論**
- **しきい値の決め方**：スコアの分布から「誤報」と「見逃し」のバランスを考える
- **通知の設計**：アラームの「状態」を使って、同じ通知を何度も送らないようにする
- **3D 可視化**：Three.js（WebGL）で設備を描き、データで色や動きを変える

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 各サービスの役割、データの流れ、サービスの選び方 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ツールのインストール、AWS の認証、予算アラート、Python の仮想環境 | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コードを読んでデプロイ | 40 分 |
| [04 センサーをつなごう](docs/04-device.md) | 証明書の作成、MQTT、シミュレーターの起動、異常の注入 | 40 分 |
| [05 SiteWise で工場をモデル化しよう](docs/05-sitewise.md) | アセットモデル・アセット、測定値・変換・メトリクス | 40 分 |
| [06 SageMaker で異常検知モデルを作ろう](docs/06-sagemaker.md) | 学習データ、学習ジョブ、サーバーレス推論、しきい値 | 60 分 |
| [07 異常を見つけよう（3D ビューと通知）](docs/07-detect.md) | 異常を注入して、3D ビュー・SiteWise・メールで確かめる | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 課金を止めるための削除手順 | 30 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 設備の追加、モデルの改良、困ったときの対処 | ― |

## フォルダ構成

```text
factory-digital-twin/
├── README.md               ← この教材の入り口
├── docs/                   ← 各章の手順書
├── images/                 ← 図・イラスト
├── infra/                  ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   ├── lib/factory-twin-stack.ts
│   ├── factory.json        ← 工場・ライン・設備の定義（シミュレーターや学習でも使う）
│   └── cdk.json            ← しきい値 (anomalyThreshold)・通知先メール (notifyEmail)
├── lambda/twin/
│   ├── scorer.py           ← SageMaker で異常スコアを計算して書き込む
│   └── api.py              ← 3D ビュー用に SiteWise の値を返す API
├── device/                 ← 学生の PC で動かす「ゲートウェイ」
│   ├── register_device.py  ← 証明書を作って登録する
│   ├── unregister_device.py← 証明書を削除する（08 章）
│   ├── simulator.py        ← センサー値を送る（異常の注入もできる）
│   ├── factory_model.py    ← 設備のセンサー値の「ものまね」モデル
│   └── requirements.txt
├── tools/                  ← 学生の PC で動かす機械学習のスクリプト
│   ├── make_training_data.py ← 学習データを作って S3 に置く
│   ├── train_model.py        ← 学習ジョブを起動する
│   ├── deploy_endpoint.py    ← サーバーレス推論のエンドポイントを作る
│   ├── evaluate_endpoint.py  ← スコアの分布を調べて、しきい値を決める
│   ├── set_threshold.py      ← SiteWise のしきい値（属性）を書き換える
│   ├── delete_ml_resources.py← SageMaker のリソースを削除する（08 章）
│   └── requirements.txt
└── dashboard/index.html    ← ブラウザで開く 3D ビュー
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材のリソースは、**データが流れている間ずっと課金されます**。特に次の 3 つに注意してください。
> - **シミュレーターの動かしっぱなし**：5 秒ごとに 3 台分のデータが届くたびに、IoT Core・SiteWise・Lambda・SageMaker の推論の料金がかかります。
> - **SageMaker のエンドポイント**：スクリプトで作るので、`cdk destroy` では **消えません**。08 章のスクリプトで必ず削除します。
> - **SiteWise に貯めたデータ**：保存している量に応じて料金がかかります。
>
> 実習が終わったら、**その日のうちに** 必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中（数時間）の費用は、ほとんどの場合 **数十円〜数百円程度** です。
- **シミュレーターを 1 日動かし続けると数百円、1 か月放置すると数千円以上** になることがあります。
- SageMaker の学習ジョブは、**学習している数分間だけ** 課金され、終わると自動で止まります。
- この教材では、待機中のインスタンス料金がかからない **サーバーレス推論** を使っています。09 章の発展課題で「インスタンス型のエンドポイント」を試す場合は、**1 時間ごとに課金** されるので、使い終わったらすぐに削除してください。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- 想定リージョンは **東京 (ap-northeast-1)** です。IoT Core・IoT SiteWise・SageMaker AI（Random Cut Forest・サーバーレス推論）は東京で使えます。他のリージョンで使う場合は、`tools/train_model.py` の `--image-uri` で RCF のコンテナイメージを指定してください。
- リソース名（`factory-twin-*`、IoT ポリシー `FactoryTwinGatewayPolicy`、エンドポイント `factory-twin-rcf` など）は固定なので、**1 アカウント・1 リージョンにつき 1 セット** しか作れません。複数の学生が同じアカウントを使う場合は、リージョンを分けるか、アカウントを分けてください。
- **当初案からの変更（2026 年 12 月時点の公式情報にもとづく）**
  - **3D 表示**：AWS IoT TwinMaker は提供中ですが、3D シーンにライブの値を表示するには Grafana（Amazon Managed Grafana など。IAM Identity Center とユーザーごとのライセンスが必要）が必要で、3D モデル (glTF) の準備も重いため、授業時間内に全員が完走するのは難しいと判断しました。代わりに **Three.js で自作した 3D ビュー** で SiteWise の値を表示しています。TwinMaker は 09 章の発展課題で紹介しています。
  - **ダッシュボード**：AWS IoT SiteWise Monitor は **2025 年 11 月 7 日から新規のお客様の受付を停止**（メンテナンス）しているため使っていません。
  - **アラーム**：SiteWise のアラーム機能が使う **AWS IoT Events は 2026 年 5 月 20 日にサポート終了** したため、AWS の移行ガイドと同じく **CloudWatch アラーム + SNS** を使っています。
  - **異常検知の専用サービス**：**Amazon Lookout for Equipment は 2026 年 10 月 7 日にサポート終了** したため、**SageMaker AI の組み込みアルゴリズム Random Cut Forest** を使っています。
  - 授業の前に、[AWS のサービスのライフサイクル（メンテナンス・サンセット）のページ](https://docs.aws.amazon.com/general/latest/gr/service-lifecycle.html) で、状況が変わっていないか確認してください。
- **SageMaker のクォータ**：新しいアカウントでは、学習ジョブ用の `ml.m5.large` の上限が 0 の場合があります。授業の前に **Service Quotas → Amazon SageMaker** で「ml.m5.large for training job usage」と、サーバーレスエンドポイントの同時実行数の上限を確認し、必要なら引き上げを申請してください（反映に数日かかることがあります）。
- **サーバーレス推論のコールドスタート**：しばらく呼ばれないと、次の 1 回目の応答に数十秒かかることがあります。最初の数件のスコアが遅れたり、IoT ルールのエラーログに記録されたりしても、続けて動かせば落ち着きます。
- 3D ビュー用の API は **学習用に認証なし** です。URL を外部に公開しないよう指導してください。
- デバイスの **証明書と秘密鍵** は `device/certs/` に保存され、`.gitignore` で Git から除外しています。学生が GitHub などに公開しないよう指導してください。
- SiteWise のメトリクスは **5 分ごと** に計算されます。07 章で異常を注入してから「5 分の異常回数」が増えるまで、少し待つ必要があります。
- **初回は、講師が一度、通しで動作を確認してから授業で使ってください**（特に 06 章の学習ジョブとサーバーレス推論、05 章の子アセットを集計するメトリクス）。

## 姉妹教材

| 教材 | テーマ |
|---|---|
| [デスク環境モニター](../iot-desk-monitor/README.md) | IoT Core × Kinesis × DynamoDB（IoT の基本） |
| [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service |
| [SNS トレンド分析ボット](../trend-bot/README.md) | Kinesis × Comprehend × OpenSearch |
| [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | ゲームのログの収集と分析 |
| [疑似マーケットのリアルタイムダッシュボード](../market-dashboard/README.md) | リアルタイムのデータ配信と可視化 |
| [Web アクセスログの DWH](../web-log-dwh/README.md) | データウェアハウス |
| [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) | Bedrock Knowledge Bases × Guardrails で RAG を作る |
| [オンライン対戦ゲームのマッチングとリーダーボード](../game-matchmaking/README.md) | GameLift Servers × FlexMatch × Valkey で対戦基盤を作る |
| [認証付きのサーバーレス・チームボード](../serverless-auth-app/README.md) | Cognito × API Gateway × WAF でログインと認可を作る |
| [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) | Step Functions × Rekognition × SQS で失敗に強い非同期処理を作る |
| [コンテナで動く Web アプリと CI/CD](../container-cicd/README.md) | ECS on Fargate × CodePipeline でブルー/グリーンデプロイを作る |
| [ライブ配信とリアルタイムチャット](../live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert で配信・チャット・アーカイブを作る |
| [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) | Textract × Bedrock × Step Functions で読み取りと人の確認を作る |
| [AI コールセンター](../ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens で予約窓口を自動化する |
| [わざと壊して学ぶ障害訓練](../chaos-drill/README.md) | Application Signals × AWS FIS で監視・障害注入・復旧を体験する |
| [セキュリティ監視と自動対処](../security-auto-remediation/README.md) | GuardDuty・Config・EventBridge で検知し、Lambda と承認フローで自動修復する |
| [バックアップと災害復旧（DR）訓練](../backup-dr-drill/README.md) | AWS Backup × クロスリージョン × Route 53 フェイルオーバーで東京から大阪へ戻す |
| [複数アカウントを安全に管理しよう](../multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | 【入門】EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | 【入門】サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | 【入門】マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | 【入門】プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | 【入門】S3・CloudFront・OAC・キャッシュ |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | 【入門】EBS・EFS・S3 の違い・マウントターゲット・スナップショット |
| [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | 【入門】Lambda・API Gateway（HTTP API）・DynamoDB |
| [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | 【入門】ユーザー・グループ・ロール・ポリシーと最小権限 |
| [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | 【入門】キュー・DLQ・FIFO・ファンアウト・再試行 |
| [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | 【入門】メトリクス・ログ・アラーム・ダッシュボード |
| [DynamoDB のテーブル設計を学ぼう](../dynamodb-basics/README.md) | 【入門】パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| [ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) | 【入門】ECR・タスク定義・サービス・ALB・自動復旧 |
| [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | 【入門】キーポリシー・エンベロープ暗号化・ローテーション |
| [S3 を使いこなそう](../s3-storage-management/README.md) | 【入門】ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | 【入門】DNS・証明書・ルーティングポリシー・ヘルスチェック |
| [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | 【入門】スケジュール・分岐・リトライ・承認待ち |
| [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | 【入門】Budgets・Cost Explorer・購入オプション・無駄探し |
| [VPC 同士をつなごう](../vpc-connectivity/README.md) | 【入門】ピアリング・Transit Gateway・PrivateLink |
| [CDK 入門：AWS の構成をコードで育てよう](../cdk-basics/README.md) | 【入門】Construct・cdk diff・テスト・環境分け・ロールバック |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |

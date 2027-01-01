# 画像投稿アプリの非同期処理パイプラインを作ろう 〜S3 署名付き URL × EventBridge × Step Functions × Rekognition ではじめる「非同期処理」入門〜

![画像投稿アプリの非同期処理パイプラインを作ろう](images/cover.svg)

ペットや風景の写真を投稿する架空のギャラリー「**フォトひろば**」を題材に、

- **S3 の署名付き URL（POST ポリシー）** で、ブラウザから S3 に **直接** 画像をアップロードし
- **Amazon EventBridge** で「画像が置かれた」というイベントを受け取り
- **AWS Step Functions** で、サムネイルの作成・**Amazon Rekognition** による不適切な画像の判定・自動タグ付けを **並列** に行い
- 判定に迷う画像は **人の確認を待つ**（コールバック）
- 失敗に強くするための **Retry・Catch（補償処理）・冪等性**、**SNS → SQS のファンアウトと DLQ**

しくみを、AWS 上に一から作ります。

投稿した画像が「アップロード待ち → 処理中 → 公開 / 確認待ち / 非公開 / 失敗」と **後ろで少しずつ進んでいく** 様子を、画面で見ながら学びます。ユーザーを待たせずに重い処理を後ろで進める **非同期処理** は、画像・動画・ファイルを扱うアプリの多くで使われている考え方です。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | 画面が API に「投稿したい」と伝え、**署名付き URL（POST ポリシー）** を受け取る | **Amazon API Gateway**（HTTP API）+ **AWS Lambda** + **Amazon DynamoDB** |
| 2 | ブラウザから S3 に **直接** 画像をアップロードする（大きさと種類は S3 が確かめる） | **Amazon S3** |
| 3 | S3 が「オブジェクトができた」イベントを送り、ルールがワークフローを起動する | **Amazon EventBridge** |
| 4 | サムネイルの作成・不適切な画像の判定・自動タグ付けを **並列** に行う | **AWS Step Functions** + **Lambda**（Pillow）+ **Amazon Rekognition** |
| 5 | 判定の結果で、公開 / 人の確認を待つ / 非公開 に分ける。状態は DynamoDB に書く | **Step Functions**（Choice・コールバック）+ **DynamoDB** |
| 6 | 「公開した」を SNS に流し、SQS を通して新着フィードを作る。失敗したら DLQ へ | **Amazon SNS** + **Amazon SQS**（DLQ）+ **Lambda** |
| 7 | 「確認待ち」「失敗」を管理者にメールで知らせる | **Amazon SNS**（メール） |

## この教材で学べること

- **同期処理と非同期処理** の違いと、「待たせない」設計の考え方
- **オーケストレーション**（Step Functions が指揮する）と **コレオグラフィー**（イベントでつながる）の違いと使い分け
- **S3 の署名付き URL**（PUT と POST ポリシーの違い）、**大きさ・種類の制限のかけ方と、その限界**
- **S3 → EventBridge** のイベントと、S3 のイベント通知（直接 Lambda）との違い
- **Step Functions の標準ワークフロー** を CDK の L2 で書く方法（**JSONata**・変数・Parallel・Choice）
- **SDK 統合**（Lambda を書かずに Rekognition や DynamoDB を直接呼ぶ）
- **コールバック（`.waitForTaskToken`）** による **Human-in-the-loop**（人の確認を待つ）と、タイムアウトの扱い
- **Retry（指数バックオフ）**・**Catch と補償処理**・**冪等性** で、失敗に強くする方法
- **SNS → SQS のファンアウト**、**DLQ** と **redrive**（再処理）
- **Workflow Studio** と **実行履歴のイベント** を使ったデバッグ

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 同期と非同期、オーケストレーションとコレオグラフィー、画像の状態 | 30 分 |
| [02 事前準備](docs/02-setup.md) | ツール、AWS の認証、予算アラート、Pillow のレイヤー（Docker なし）、サンプル画像 | 40 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑪ を読んでデプロイ、メールの購読の確認 | 40 分 |
| [04 署名付き URL でアップロードしよう](docs/04-presigned-upload.md) | PUT と POST ポリシー、大きさ・種類の制限と限界、画面から投稿 | 50 分 |
| [05 EventBridge と Step Functions の基本](docs/05-eventbridge-stepfunctions.md) | S3 のイベント、標準ワークフロー、JSONata、Workflow Studio、実行履歴 | 60 分 |
| [06 Rekognition で判定し、人の確認を待とう](docs/06-rekognition-callback.md) | SDK 統合、Choice、判定ルール、コールバックとタイムアウト | 60 分 |
| [07 失敗に強くする（Retry・Catch・DLQ・冪等性）と通知](docs/07-resilience.md) | わざと失敗させる、補償処理、二重起動、ファンアウトと redrive | 70 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | スタックの削除と確認、費用のかかり方 | 15 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 認証の追加、Distributed Map、通知の改善、困ったときの対処 | ― |

## フォルダ構成

```text
image-pipeline/
├── README.md                   ← この教材の入り口
├── docs/                       ← 各章の手順書
├── images/                     ← 図・イラスト
├── infra/                      ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts              ← スタックを組み立てる
│   ├── lib/image-pipeline-stack.ts   ← S3・DynamoDB・Lambda・SNS/SQS・API・EventBridge（①〜⑤・⑩・⑪）
│   ├── lib/workflow.ts         ← Step Functions のワークフロー（⑥〜⑨、JSONata）
│   └── cdk.json                ← 設定値（管理者のメール・上限・確認待ちのタイムアウトなど）
├── layers/pillow/              ← サムネイル用の Pillow（02 章で tools/build_layer.py が作る）
├── lambda/                     ← Lambda のコード（Python 3.12）
│   ├── api/app.py              ← 署名付き URL の発行・状態・新着フィードの API
│   ├── thumbnail/app.py        ← サムネイルを作る（Step Functions から呼ばれる）
│   └── feed/app.py             ← 新着フィードを作る（SQS から呼ばれる）
├── web/                        ← 画面（ビルド不要の HTML + JS）
│   ├── index.html
│   ├── css/style.css
│   └── js/app.js
└── tools/                      ← 学生の PC で動かす Python スクリプト
    ├── build_layer.py          ← Pillow のレイヤーを作る（Docker 不要）
    ├── make_samples.py         ← 図形を描いたサンプル画像を作る
    ├── upload.py / status.py   ← 投稿する・状態を見る
    ├── scenarios.py            ← わざと失敗させるシナリオ
    ├── review.py               ← 管理者として承認 / 却下する（コールバック）
    ├── rules.py                ← 判定ルール（しきい値・要確認ラベル）を変える
    ├── feed_switch.py / redrive.py   ← 新着フィードを止める・DLQ を戻す
    ├── replay.py               ← 同じイベントでもう一度起動する（冪等性）
    └── api_client.py / stack_outputs.py / requirements.txt
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材は、**使った分だけ費用がかかるサービス（従量課金）だけ** で作っています。時間単位で課金されるサーバー・データベース・NAT ゲートウェイなどは **作りません**。
> それでも、**S3 に置いた画像や DynamoDB のデータ、ログは、消すまで保存の費用がわずかにかかります**。実習が終わったら、必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中の費用は、ほとんどの場合 **数十円〜数百円程度**（無料利用枠の範囲に収まることも多い）です。
- 費用の中心は、**Step Functions の状態遷移の数**（標準ワークフロー）、**Rekognition の画像の枚数**（DetectModerationLabels と DetectLabels で 1 枚につき 2 回）、Lambda・API Gateway・S3・DynamoDB・SNS・SQS のリクエスト数です。
- **スクリプトで大量に投稿しない** でください。Rekognition は 1 枚ごとに費用がかかります（この教材では 1 人あたり数十枚で十分です）。
- 確認待ちで止まっているワークフローは、待っている間の費用はかかりません（標準ワークフローは状態遷移の数で課金されます）。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **認証について（学習用の簡略化）**：この教材の API は **認証なし** です（だれでも投稿・閲覧できる）。非同期処理のパイプラインに集中するため、Cognito は作り込みませんでした。**管理者の操作（承認 / 却下・ルールの変更・redrive）は API にせず、学生自身の AWS の認証情報（IAM）で動く `tools/` のスクリプトにしています**。認証を付けるときは、同じシリーズの [認証付きのサーバーレス・チームボード](../serverless-auth-app/README.md) の構成（Cognito + JWT オーソライザー）を参照してください（09 章の課題 1）。
- **Pillow と Docker**：CDK の `PythonFunction`（alpha モジュール）や、`Code.fromAsset` の `bundling` で依存パッケージを入れる方法は **Docker が必要** です。この教材では、`tools/build_layer.py` が `pip install --platform manylinux_2_28_aarch64 --python-version 3.12 --only-binary=:all:` で **Lambda（arm64・Python 3.12）用のビルド済みの wheel** をダウンロードして `layers/pillow/python/` に置き、CDK はそのフォルダをそのままレイヤーにします。**学生の PC に Docker は不要** です。第三者が公開している Pillow のレイヤー（ARN）は、提供が続く保証がなく中身も確かめにくいので使っていません。レイヤーがない状態で `cdk synth` すると、手順を示すエラーで止まります。
- **JSONata を選んだ理由**：Step Functions は 2024 年 11 月から JSONata に対応し、AWS は新しいワークフローには JSONata を勧めています。CDK の L2 にも `sfn.Pass.jsonata()`・`tasks.LambdaInvoke.jsonata()` などのメソッドがあり、ステートマシン全体を `queryLanguage: JSONATA` にしています。JSONPath（`InputPath`・`Parameters`・`ResultSelector`・`ResultPath`・`OutputPath`）よりもフィールドが少なく、**変数（`Assign`）** で Parallel の結果を後の状態から読めるので、初学者が「データがどう流れるか」を追いやすいと判断しました（05 章）。ネットの古い記事は JSONPath で書かれていることが多い点は 05 章で触れています。
- **Rekognition の提供状況**：2026 年 4 月 30 日から、Rekognition の **Streaming Video** と **Bulk Image Analysis**（一括の画像の判定）は **新しいお客様には提供されなくなりました**。この教材で使う **DetectModerationLabels と DetectLabels（画像 1 枚ずつの同期 API）は対象外** で、引き続き使えます。教材内の NOTE（06 章）にも書いています。
- **わざと判定に迷わせる方法**：図形で描いたサンプル画像では、不適切なコンテンツのラベルはまず付きません。そこで、DetectLabels の **`Text`（文字が写っている）** を「要確認ラベル」にして（既定値）、大きな文字の看板の画像（`sign_text.png`）を確認待ちにしています。`rules.py` でしきい値を `0` にすると、すべての画像が確認待ちになります。Rekognition の結果は、モデルの更新で変わることがあります。**`sign_text.png` に `Text` が付かなかった場合は**、`rules.py set --review-labels` で、その画像に実際に付いたラベル（画面に表示される）を指定してください。
- **確認待ちのタイムアウト**：既定は 60 分（`cdk.json` の `reviewTimeoutMinutes`）。06 章で `-c reviewTimeoutMinutes=3` で再デプロイして時間切れを体験します。ステートマシンの定義が変わるだけで、ほかのリソースは作り直しません。
- **メールの通知**：`cdk.json` の `adminEmail` を入れたときだけ、SNS のメールの購読を作ります。**購読の確認（Confirm subscription）をしないと届きません**（03 章）。迷惑メールに入ることがあります。空のままでも、確認待ちは `review.py list` で分かるので実習はできます。
- **S3 → EventBridge のイベント**：「少なくとも 1 回」届く決まりで、まれに重複します。ワークフローの最初で DynamoDB の条件付き書き込み（`WAITING_UPLOAD` → `PROCESSING`）をして、二重起動でも 1 回だけ処理するようにしています（07 章の `replay.py`）。
- **Parallel の失敗のエラー名**：壊れた画像では、サムネイルの Lambda（`InvalidImage`）と Rekognition（`Rekognition.InvalidImageFormatException` など）の **先に失敗した方** のエラー名が記録されます。どちらになっても正しい動きです（07 章で説明）。
- **画面の開き方**：`web/` は CloudFront に置かず、学生の PC で `python -m http.server 8000` を動かして `http://localhost:8000/` で開きます（04 章）。API と S3 の CORS は学習用に `*`（どこからでも）にしています。
- **CDK が作る補助の Lambda**：`eventBridgeEnabled`（バケットの通知の設定）と `autoDeleteObjects` は、CDK のカスタムリソース（Lambda）で実現されています。そのロググループが `cdk destroy` のあとに残ることがあります（08 章）。
- リソース名（`image-pipeline-*`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません。S3 のバケット名だけは CDK が自動で付けます。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使っていない）。ただし、Pillow のレイヤー（`layers/pillow/python/`）は先に作っておく必要があります。
- 2026 年 12 月時点で、この教材で使うサービス（S3・EventBridge・Step Functions・Rekognition の画像 API・Lambda の Python 3.12・API Gateway HTTP API・DynamoDB・SNS・SQS）に、提供終了の予定は見つかりませんでした（Rekognition の一部の機能の新規受付の停止は上記のとおり）。Lambda のランタイムには廃止日があるので、実施前に Lambda のランタイムのページを確認してください。

## 姉妹教材

| 教材 | 主なテーマ |
|---|---|
| [デスク環境モニター](../iot-desk-monitor/README.md) | IoT Core × Kinesis でセンサーのデータを集める |
| [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service で位置を地図に表示する |
| [SNS トレンド分析ボット](../trend-bot/README.md) | Comprehend × OpenSearch で投稿を分析・検索する |
| [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | Kinesis × Flink × Redshift でプレイログを集めて分析する |
| [疑似マーケットのリアルタイムダッシュボード](../market-dashboard/README.md) | Flink × AppSync Events で刻々と変わるデータを配信する |
| [工場ライン異常検知](../factory-digital-twin/README.md) | IoT SiteWise × SageMaker で設備の異常を見つける |
| [Web アクセスログの DWH](../web-log-dwh/README.md) | Firehose × Athena × Redshift でデータレイクと DWH を比べる |
| [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) | Bedrock Knowledge Bases × S3 Vectors で RAG を作る |
| [オンライン対戦ゲームのマッチングとリーダーボード](../game-matchmaking/README.md) | GameLift Servers × FlexMatch × Valkey で対戦基盤を作る |
| [認証付きのサーバーレス・チームボード](../serverless-auth-app/README.md) | Cognito × API Gateway × WAF でログインと認可を作る |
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

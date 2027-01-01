# オンライン対戦のマッチングとリーダーボードを作ろう 〜Amazon GameLift Servers × ElastiCache for Valkey ではじめるゲームバックエンド入門〜

![オンライン対戦のマッチングとリーダーボードを作ろう](images/cover.svg)

オンライン対戦ゲームの裏側にある、

- **プレイヤーのサインイン（Amazon Cognito）** で、だれが遊んでいるかを確かめ
- **マッチメイキング（Amazon GameLift Servers の FlexMatch）** で、実力（レーティング）の近い相手を探し、待ち時間が長くなったら条件をゆるめ
- **ゲームサーバー（GameLift Servers の Anywhere フリート）** で、見つかった 2 人の試合を進め
- **試合結果とレーティング（Amazon DynamoDB）** を、ゲームサーバーの報告だけを信じて記録し
- **リーダーボード（Amazon ElastiCache Serverless for Valkey の Sorted Set）** で、通算・日次・週次のランキングを一瞬で返す

しくみを、AWS 上に一から作ります。

題材は、この教材のために作った架空の 2 人対戦ゲーム「**スターピック（Star Pick）**」です。並んだ星のカードの「はし」を交互に取り合い、合計点を競う、1 試合 1 分ほどで終わるターン制のゲームです。ゲームサーバーは **自分の PC** で動かすので、EC2 のサーバー代はかかりません。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | プレイヤーがサインインする | **Amazon Cognito**（ユーザープール） |
| 2 | マッチングを申し込む（`POST /match`） | **Amazon API Gateway**（HTTP API・JWT 認可）+ **AWS Lambda** |
| 3 | ルールに合う相手を探し、試合を開くサーバーを選ぶ | **Amazon GameLift Servers**（FlexMatch・キュー） |
| 4 | 自分の PC のゲームサーバーで試合が始まる | **GameLift Servers**（Anywhere フリート・Server SDK for Go） |
| 5 | マッチングの通知を受け取り、接続先を記録する | **Amazon SNS** + **Lambda** + **Amazon DynamoDB** |
| 6 | クライアントがゲームサーバーにつないで対戦する | 学生の PC（TCP） |
| 7 | ゲームサーバーが結果を報告し、レーティングとランキングを更新する | **Lambda**（VPC 内）+ **DynamoDB** + **Amazon ElastiCache Serverless for Valkey** |
| 8 | ランキングを表示する（`GET /leaderboard`） | **API Gateway** + **Lambda** + **ElastiCache** |

## この教材で学べること

- オンライン対戦の **マッチメイキング** の考え方（レーティング・待ち時間による条件の緩和・タイムアウト）
- **FlexMatch のルールセット**（distance ルールと expansion）を書き、ボットを使って効き方を観察する方法
- **GameLift Servers Anywhere** で、自分の PC をゲームサーバーとして登録し、**Server SDK（Go）** でつなぐ方法
- マッチングの **非同期の通知（SNS）** を受けて状態を管理する設計（ポーリングしない・通知の順番の入れ替わりに強くする）
- **サーバー権威（server authoritative）** の考え方と、試合結果の **冪等な記録**・**Elo レーティング**
- **Valkey の Sorted Set**（ZADD / ZINCRBY / ZREVRANGE / ZREVRANK）と、キーの分割・TTL による日次・週次ランキング
- **NAT ゲートウェイを作らない VPC** と、Lambda の置き場所の分け方
- **AWS CDK (TypeScript)** の L1 コンストラクトでの GameLift・ElastiCache の構築

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | マッチングとランキングのしくみ、各サービスの役割、ホスティングとキャッシュの選び方 | 30 分 |
| [02 事前準備](docs/02-setup.md) | ツール（Go を含む）、AWS の認証、予算アラート、ゲームサーバーのビルド | 40 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑨ を読んでデプロイ | 40 分 |
| [04 ゲームサーバーを GameLift につなごう](docs/04-gamelift-anywhere.md) | ゲームのルールと通信、Anywhere への登録、ゲームセッションの流れ | 60 分 |
| [05 FlexMatch でマッチングしよう](docs/05-flexmatch.md) | ルールセット、通知の処理、ボットで観察、ルールの調整 | 60 分 |
| [06 対戦して結果を記録しよう](docs/06-results-rating.md) | サーバー権威、冪等な記録、Elo レーティング、DynamoDB の設計 | 45 分 |
| [07 リーダーボードを作ろう](docs/07-leaderboard.md) | Sorted Set、日次・週次のキーと TTL、VPC の設計、ランキング画面 | 45 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンピュートの登録解除、削除と確認、費用のかかり方 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | マネージドフリートへの移行、ルールの拡張、困ったときの対処 | ― |

## フォルダ構成

```text
game-matchmaking/
├── README.md                   ← この教材の入り口
├── docs/                       ← 各章の手順書
├── images/                     ← 図・イラスト
├── infra/                      ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   ├── lib/game-matchmaking-stack.ts
│   ├── rulesets/starpick-rules.json   ← FlexMatch のルールセット
│   └── cdk.json                ← 設定値（AZ・ルールセットの版・キャッシュの上限など）
├── lambda/game/                ← Lambda のコード（Python 3.12）
│   ├── matchmaking.py          ← POST /match・GET /match/{id}・DELETE /match/{id}
│   ├── match_events.py         ← FlexMatch の通知（SNS）を受け取る
│   ├── report_result.py        ← 試合結果の記録・Elo・ランキング更新
│   ├── leaderboard.py          ← GET /leaderboard・GET /me
│   ├── presignup.py            ← Cognito の簡易サインアップ
│   ├── valkey_lite.py          ← 標準ライブラリだけの小さな Valkey クライアント
│   └── elo.py / ranking.py / common.py
├── server/                     ← ゲームサーバー（Go + GameLift Servers の Server SDK）
│   ├── main.go                 ← GameLift とつなぐ部分
│   ├── match.go                ← 接続の受け付けと試合の進行
│   └── game.go                 ← スターピックのルール
├── tools/                      ← 学生の PC で動かす Python スクリプト
│   ├── play.py                 ← ターミナルで遊ぶクライアント
│   ├── bots.py                 ← ボットをまとめてマッチングさせる
│   ├── register_compute.py     ← PC を Anywhere フリートに登録・解除する
│   ├── run_servers.py          ← ゲームサーバーを起動し、結果を報告する
│   ├── seed_matches.py         ← 架空の試合結果でランキングを動かす
│   └── game_api.py / starpick_client.py / stack_outputs.py
└── leaderboard/index.html      ← ブラウザで開くランキング画面（ビルド不要）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材には、**使っていなくても時間で費用がかかるもの** があります。
> - **ElastiCache Serverless for Valkey**：データが少なくても、最低の保存量の分が **時間単位** でかかり続けます。
> - **ゲームサーバーのプロセス**：`run_servers.py` が動いている間は、Anywhere の **接続時間** の分がかかります（止めればかかりません）。
>
> 実習が終わったら、**その日のうちに** 必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中の費用は、ほとんどの場合 **数十円〜数百円程度** です。**放置すると、1 か月で数百円〜千円以上** になることがあります（主に ElastiCache）。
- **NAT ゲートウェイ** や **インターフェース型の VPC エンドポイント** は時間課金なので、この教材では作りません（07 章で説明）。
- **マネージド EC2 フリート**（09 章の発展課題）は、インスタンスが動いている間ずっと課金されます。試す場合は、必ず同じ日に削除してください。
- FlexMatch・Anywhere のゲームセッション・Lambda・API Gateway・DynamoDB（オンデマンド）・SNS・Cognito は、この教材の量なら費用はごくわずかです。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **サービス名**：Amazon GameLift は 2025 年に、ゲームサーバーのホスティングを **Amazon GameLift Servers**、ゲームのストリーミングを **Amazon GameLift Streams** という名前に分けました。**FlexMatch は GameLift Servers の機能**（単体でも使える）です。教材の本文はこの名前に合わせていますが、CLI（`aws gamelift`）・boto3（`gamelift`）・IAM（`gamelift:`）・CloudFormation（`AWS::GameLift::*`）の名前は変わっていません。コンソールのメニュー名は時期によって違うことがあります。
- **東京リージョン**：2026 年 12 月時点で、東京 (ap-northeast-1) は Anywhere フリート・キュー・FlexMatch のすべてに対応しています。提供終了や新規受付停止の予定は見つかりませんでした。
- **Anywhere と Go を選んだ理由**：Anywhere なら EC2 の時間課金がなく、ゲームサーバーのログや起動のしかたが手元で見えます。Server SDK 5.x は C++・C#・Go（と Unreal / Unity のプラグイン）で提供されており、2025 年から GitHub で公開されています。このうち **Go** は、Go 本体を入れるだけで `go mod tidy` → `go build` で SDK ごとビルドでき（CMake や OpenSSL の準備がいらない）、Windows / Mac / Linux で同じ手順になるため選びました。**Go 1.26 以上** が必要です（Server SDK for Go v5.6.1 の要件）。Go を初めて書く学生でも読めるよう、ゲームのルールは `game.go` に分けています。
- **Python 版の Server SDK はありません**。クライアント・ボット・ツールは Python、ゲームサーバーだけ Go、という分担です。
- **認証トークン**：Anywhere のゲームサーバーは、`GetComputeAuthToken` で取る **短時間で失効するトークン** で GameLift に接続します。`run_servers.py` が期限の 5 分前に取り直します。トークンは Server SDK の接続時に使うので、1 試合ごとにプロセスを起動し直す設計にしています。
- **IP アドレス 127.0.0.1 での登録**：既定では `register_compute.py` が `127.0.0.1` でコンピュートを登録します（クライアントとサーバーが同じ PC）。教室の PC 同士で対戦させる場合は `--ip` に PC の IP を指定し、OS のファイアウォールで TCP 7001〜 を開けてください。**初回は 127.0.0.1 での登録が受け付けられるかを確認** し、だめな場合は PC の LAN の IP を使ってください。
- **FlexMatch と Anywhere の料金**：FlexMatch を GameLift Servers のマネージドフリート以外（Anywhere を含む）と組み合わせる場合の課金のされ方は、公式の料金ページで確認してください。Anywhere は「配置したゲームセッションの数」と「サーバープロセスの接続時間」に応じた料金で、無料利用枠があります。
- **ElastiCache Serverless for Valkey**：TLS が必須で、公式には「クラスターモードに対応したクライアント」を使うよう書かれています。教材の `valkey_lite.py` は単一キーのコマンドだけを使い、`MOVED` の案内にも従うようにしてあります。初回は `seed_matches.py` でランキングが更新されることを確認してください（07 章）。`cacheUsageLimits` で保存量 1 GB・1,000 ECPU/秒を上限にしています。
- **VPC 内の Lambda の削除**：VPC に置いた Lambda のネットワークインターフェースは、`cdk destroy` のときに消えるまで時間がかかることがあります（10〜20 分程度）。08 章で説明しています。
- **プレイヤーの登録**：Cognito のサインアップ前トリガーで **確認コードなしで登録を完了** させる、学習用の簡易登録です。パスワードは `tools/.players/` にランダムに作って保存します（.gitignore 済み）。本番ではメールの確認や、ゲームのプラットフォームの ID との連携を使います。
- **ランキングの API は認証なし**（読み取りだけ）です。マッチングと自分の成績の API は Cognito の JWT で守っています。試合結果の記録（`report-result`）は API にせず、ゲームサーバー側の AWS 認証情報（IAM）でしか呼べないようにしています。
- リソース名（`game-matchmaking-*`、カスタムロケーション `custom-game-matchmaking-pc`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません。同じアカウントを複数人で使う場合は、`cdk.json` の値と `lib/game-matchmaking-stack.ts` の `project` を人ごとに変えてください。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使わず、AZ は `cdk.json` の固定値）。新しいアカウントでは `ap-northeast-1b` が使えないことがあるため、`1a` と `1c` にしています。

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

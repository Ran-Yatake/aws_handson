# SQS と SNS でシステムを疎結合にしよう 〜キュー・ファンアウト・再試行〜

![SQS と SNS でシステムを疎結合にしよう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空のオンライン古本屋「**しおり堂**」では、注文が入ると、**在庫引当・メール通知・ポイント付与** の 3 つの処理を、注文受付のプログラムが **順番に直接呼んで** います。ところが先日、メール通知のサーバーが止まっただけで、**注文そのものがエラー** になってしまいました。あなたは、しおり堂の **システム担当** として、この仕組みを作り変えることになりました。

この教材では、サーバー（EC2）を 1 台も使わずに、**メッセージング** のサービスで「処理と処理の間を切り離す（**疎結合** にする）」方法を、1 つずつ体験します。

- **Amazon SQS** の **標準キュー** をコンソールで作り、メッセージの **送信・受信・削除** を手で体験する
- **可視性タイムアウト** と **ロングポーリング** の意味を、実験で確かめる
- わざと失敗する注文で、**デッドレターキュー（DLQ）** に移る様子を見て、**再処理（redrive）** で元に戻す
- **FIFO キュー** を作り、標準キューとの **順序** と **重複排除** の違いを実験する
- **AWS Lambda** をキューの **コンシューマー**（受け取る側）にし、**バッチサイズ** と **部分バッチ応答** を学ぶ
- **Amazon SNS** のトピックで **メール通知** を送り、**SNS → 複数の SQS** への **ファンアウト** と **メッセージフィルタリング** を作る

最後に、同じ構成を **AWS CDK（TypeScript）** で作り、コンソールで作ったものと見比べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 注文を「受付箱」にためて、在庫引当の係に渡す | **Amazon SQS**（標準キュー・可視性タイムアウト・ロングポーリング） |
| 2 | 何度やっても失敗する注文をよけておき、直したら戻す | **SQS のデッドレターキュー（DLQ）**・**DLQ の再処理（redrive）** |
| 3 | 順番と「1 回だけ」を守るキューを比べる | **SQS の FIFO キュー**（メッセージグループ ID・重複排除 ID） |
| 4 | キューの注文を自動で、まとめて処理する | **AWS Lambda**（Python 3.12）・**イベントソースマッピング**（バッチ・部分バッチ応答） |
| 5 | 1 つの注文を、3 つの係とメールに配る | **Amazon SNS**（トピック・メールの購読・SQS の購読・ファンアウト） |
| 6 | 条件に合う注文だけを届ける | **SNS のメッセージフィルタリング**（フィルターポリシー） |
| 7 | 処理の記録を見る | **Amazon CloudWatch**（Logs・メトリクス） |
| 8 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **密結合** と **疎結合**、**同期** と **非同期** の違いと、キューを間に入れると何がうれしいか
- **SQS・SNS・EventBridge・Kinesis** の使い分け（プルとプッシュ、1 対 1 と 1 対多）
- SQS の基本：**送信・受信・削除**、**可視性タイムアウト**、**ロングポーリング**、**メッセージ保持期間（最大 14 日）**
- **デッドレターキュー** の役割、**最大受信数**、DLQ の保持期間の決め方、**redrive**
- **標準キューと FIFO キュー** の違い（少なくとも 1 回の配信・ベストエフォートの順序 ⇔ 1 回だけ・順序どおり）と **冪等性**
- **Lambda と SQS** の組み合わせ方：**バッチサイズ**・**部分バッチ応答**・可視性タイムアウトは関数のタイムアウトの 6 倍・**最大同時実行数**
- **SNS → SQS のファンアウト**、**raw メッセージ配信**、**キューのアクセスポリシー**、**フィルターポリシー**
- コンソールで作ったものを **コード（CDK）** で書くと、どこが同じでどこが違うか

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | Lambda の実行ロール（最小権限）、キューのアクセスポリシー（SNS からの送信の許可）、SSE-SQS の暗号化、ルートユーザーと MFA | 02・05・06 |
| 弾力性に優れたアーキテクチャの設計 | **疎結合**（SQS をバッファに）、DLQ と再処理、可視性タイムアウトによる自動の再試行、**ファンアウト**、標準 vs FIFO、冪等性 | 01・03・04・06 |
| 高性能なアーキテクチャの設計 | ロングポーリング、Lambda のバッチサイズと同時実行数、FIFO のスループットの上限、メッセージグループ | 03・04・05 |
| コストを最適化したアーキテクチャの設計 | リクエストの数で決まる料金、ロングポーリングとバッチ送信でリクエストを減らす、フィルタリングで余計な配信を減らす、予算アラート | 02・03・06・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、密結合の問題、同期と非同期、メッセージングのサービスの比較、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーを使わない・MFA、作業用のユーザー、予算アラート、リージョン、CLI と Python（確認用・スクリプト用） | 30 分 |
| [03 SQS の基本：送る・受ける・消す](docs/03-sqs-basics.md) | 標準キューの作成、コンソールで送受信と削除、可視性タイムアウト、ロングポーリング、保持期間 | 40 分 |
| [04 失敗に備える：DLQ と FIFO キュー](docs/04-dlq-fifo.md) | DLQ の作成と最大受信数、わざと失敗させて DLQ へ、redrive、FIFO キューで順序と重複排除の実験 | 45 分 |
| [05 Lambda でキューを自動で処理しよう](docs/05-lambda-consumer.md) | 実行ロール、トリガー（バッチサイズ・最大同時実行数）、例外と部分バッチ応答の比較、障害を直して redrive、大量の注文 | 50 分 |
| [06 SNS で通知とファンアウト](docs/06-sns-fanout.md) | トピックとメールの購読、SNS → 3 つの SQS、raw メッセージ配信、フィルターポリシー、係が止まっても平気か試す | 50 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | CDK のコード ①〜⑨、synth で見るテンプレート、デプロイと動作確認、対応表 | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンソールで作ったものを消す順番、`cdk destroy`、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | EventBridge・Step Functions・冪等性の作り込み・DLQ のアラームなど、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
sqs-sns-decoupling/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト（quiz.md）
├── images/                       ← 図・イラスト
├── lambda/
│   └── stock_worker/app.py       ← 在庫引当の Lambda（05 章で貼り付け、07 章の CDK でも使う）
├── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts                ← 設定を読み、スタックを組み立てる
│   ├── lib/sqs-sns-decoupling-stack.ts ← キュー・DLQ・Lambda・トリガー・SNS・購読（①〜⑨）
│   └── cdk.json                  ← 設定値（通知先のメール・高額の金額・FIFO を作るか）
└── tools/                        ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt          ← boto3
    ├── send_orders.py            ← 架空の注文をキュー／トピックに送る（大量投入もできる）
    ├── receive_orders.py         ← キューから注文を受け取って表示する（メール通知係・ポイント係の代わり）
    ├── queue_status.py           ← キューのメッセージの数を一覧で見る（読むだけ）
    └── leftovers.py              ← この教材のリソースの消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材で使う SQS・SNS・Lambda は、**動かしている時間ではなく、使った回数（リクエスト・呼び出し）で課金** されるサービスです。EC2 や NAT ゲートウェイのような **時間課金のものは作りません**。ただし、**Lambda のトリガー（SQS のイベントソースマッピング）は、キューが空でも裏で受信（ポーリング）をくり返し**、そのリクエストも SQS の料金の対象です。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

東京リージョンの目安（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 料金の決まり方 | この教材での目安 |
|---|---|---|
| SQS（標準キュー） | リクエスト 100 万回あたり約 0.40 USD（FIFO は少し高い）。毎月 100 万リクエストまでは無料枠 | 実習で数千〜数万リクエスト：**ほぼ 0 円** |
| SQS（Lambda のトリガーを付けたまま放置） | 空でもポーリングが続く | **1 つのトリガーで 1 か月に数十万リクエスト程度**。無料枠を超えると、1 か月で数十円程度 |
| SNS | 発行 100 万回あたり約 0.50 USD。SQS への配信は無料、メールの配信は 1,000 通までは無料枠 | **ほぼ 0 円** |
| Lambda | 呼び出しの回数と、実行時間 × メモリ。毎月 100 万回までなどの無料枠 | **ほぼ 0 円** |
| CloudWatch Logs | ログの取り込みと保存の量 | 数円程度 |

- 実習の全体（03〜07 章を 1 日で行う）では、**数円〜数十円程度** が目安です。
- 上の **無料枠** は、SQS・SNS・Lambda の **ずっと無料の範囲**（執筆時点）です。アカウントの **無料プラン・クレジット** の仕組みは 2025 年 7 月に変わっています。どちらも変わることがあるので、[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。
- 料金は変わることがあるため、正確な金額は [Amazon SQS の料金](https://aws.amazon.com/sqs/pricing/)、[Amazon SNS の料金](https://aws.amazon.com/sns/pricing/)、[AWS Lambda の料金](https://aws.amazon.com/lambda/pricing/) で確認してください。
- **`send_orders.py` で大量に送りすぎない** でください（1 回 1,000 件まで）。1 万件を送っても数円ですが、ループで何度も送ると、思わぬ回数になります。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソールで作るものの名前（`shioridou-stock-queue`・`shioridou-order-events` など）と、CDK のリソース名（`sqs-sns-decoupling-*`）は固定です。**1 つのアカウント・1 つのリージョンに 1 人 1 セット** で実習させてください。コンソール編と CDK 版は名前が違うので、同時に置けます。
- **メールアドレス**：06 章で、SNS のメールの購読に **学生自身のメールアドレス** を使います（教材の中は `you@example.com` と書いています）。**確認メールのリンクを押さないと届きません**。学校のメールで迷惑メールに入ることがあるので、受信フォルダの確認を促してください。確認しないままの購読は、しばらくすると自動で削除されます（その場合は購読を作り直します）。
- **EC2 は使いません**：VPC もデフォルトのままで構いません。`tools/` のスクリプトは学生の PC か **CloudShell** で動きます（CloudShell なら、フォルダをアップロードするか、ファイルを貼り付けて使います）。
- **SQS のメッセージの最大サイズ**：2025 年 8 月に **256 KiB から 1 MiB** に引き上げられました。古い資料や問題集には 256 KiB と書かれていることがあります。SNS も 2026 年 9 月に、**トピックの設定で** 1 MiB まで送れるようになりました（既定は 256 KiB のまま）。教材では「執筆時点」として扱っています。
- **Lambda のランタイム**：Python 3.12 を使います。執筆時点の公式ドキュメントでは、python3.12 の非推奨（deprecation）の予定は **2028 年 10 月** です。授業の時期によっては、Python 3.13 以降を選ばせてください（コードはそのまま動きます）。
- **待ち時間の目安**：DLQ に移る実験（05 章）は、可視性タイムアウト 60 秒 × 最大受信数 3 回で、**2〜4 分ほど** 待ちます。待ち時間に本文や「SAA 試験のポイント」を読ませてください。SQS の「おおよその数」（`ApproximateNumberOf…`）は、**数十秒〜1 分ほど遅れて** 変わることがあります。
- **わざと失敗する本**：`BK-999` の注文は、Lambda の環境変数 `FAIL_BOOK_IDS` で「在庫システムの障害」として失敗させています。`NONE` に変えると「障害が直った」ことになります（05 章）。
- **CDK 版**：07 章は、学生の PC に Node.js（22 以上）と AWS CLI の認証情報が必要です。`cdk.json` の `notifyEmail` は既定で空（メールの購読を作らない）、`createFifoQueue` は `false` です。`cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使っていません）。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの画面の名前・ボタンの位置も、変わっていることがあります。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - SQS の「メッセージを送受信」の画面の項目名、DLQ の「DLQ 再処理を開始」の画面と日本語の表記
  - Lambda の「トリガーを追加」の画面の項目名（「バッチアイテムの失敗をレポート」「最大同時実行数」など）
  - SQS の画面の「Amazon SNS トピックにサブスクライブ」で、キューのアクセスポリシーが自動で付くこと
  - 05 章の、例外を投げたときに同じバッチの注文が DLQ に移るまでの時間
- 2026 年 12 月時点で、この教材で使うサービス（SQS・SNS・Lambda・CloudWatch・IAM）に提供終了の予定は見つかりませんでした。

## 姉妹教材

**入門編**（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3・CloudFront・OAC・キャッシュ |
| [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | ユーザー・グループ・ロール・ポリシーと最小権限 |
| [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード |
| [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | Lambda・API Gateway でサーバーなしの API |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | ブロック・ファイル・オブジェクトストレージの違いと共有 |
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
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |

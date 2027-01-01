# S3 と CloudFront で静的サイトを世界に配信しよう 〜サーバーなしの Web サイトとキャッシュ〜

![S3 と CloudFront で静的サイトを世界に配信しよう](images/cover.svg)

> [!NOTE]
> この教材は **入門編**（AWS 認定ソリューションアーキテクト – アソシエイト（SAA）の学習中レベル）です。本編は **マネジメントコンソール** で手を動かし、最後に **CDK（コード）で同じ構成を作って答え合わせ** をします。

## 概要

架空の高校の写真部「**ひだまり写真部**」の **作品ギャラリーサイト** を題材に、あなたは写真部の **Web 係** になります。部の予算はほとんどありません。サーバーを借りて OS の更新をする余裕もありません。そこで、

- **Amazon S3** に HTML・CSS・画像を置くだけで Web サイトにし（**サーバーなし**）
- まずは S3 の **静的ウェブサイトホスティング** で公開してみて、**HTTP しか使えない**・**バケットを公開しないといけない** という弱点を体験し（確認したら **すぐに非公開へ戻す**）
- 本命の **Amazon CloudFront + オリジンアクセスコントロール（OAC）** で、**バケットは非公開のまま HTTPS で世界中に速く配信** し
- **キャッシュ** のしくみ（`x-cache`・`age`・TTL・キャッシュポリシー）を確かめ、**更新が反映されない** 体験から、**無効化（invalidation）** と **ファイル名のバージョニング** を比べ
- **S3 のバージョニング** でまちがえた上書きから戻し、**ライフサイクルルール** で古いデータを自動で片付け
- **CloudFront Functions** でリダイレクト、**レスポンスヘッダーポリシー** でセキュリティヘッダーを付ける

ところまでを作ります。最後に **AWS CDK（TypeScript）** で同じ構成を 1 コマンドで作り、コンソールで作ったものと見比べます。

登場する学校・部活・人物・作品はすべて架空のものです。サイトの「写真」は、すべて SVG で描いたイラスト（ダミー）です。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス・機能 |
|---|---|---|
| 1 | HTML・CSS・画像（オブジェクト）を、東京リージョンの **非公開** のバケットに置く | **Amazon S3**（ブロックパブリックアクセス・SSE-S3） |
| 2 | 世界中のエッジロケーションから、**HTTPS** で配信する。近くのエッジにキャッシュする | **Amazon CloudFront**（ディストリビューション・キャッシュポリシー） |
| 3 | CloudFront **だけ** がバケットを読めるようにする | **オリジンアクセスコントロール（OAC）** + バケットポリシー |
| 4 | `/` で `index.html` を返し、無いページは **カスタムの 404 ページ** を返す | デフォルトルートオブジェクト・カスタムエラーレスポンス |
| 5 | 更新をすぐ反映させる／させなくてよい作りにする | **無効化（invalidation）**・ファイル名のバージョニング・`Cache-Control` |
| 6 | まちがえた上書きから戻す・古いデータを自動で片付ける | **S3 バージョニング**・**ライフサイクルルール** |
| 7 | 古い URL のリダイレクト・`/gallery/` に `index.html` を補う・セキュリティヘッダー | **CloudFront Functions**・**レスポンスヘッダーポリシー** |
| 8 | （任意）独自ドメインで HTTPS | **AWS Certificate Manager（ACM）**（us-east-1）・DNS |
| 9 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript）・`BucketDeployment` |

## この教材で学べること

- S3 の基本（**バケット・オブジェクト・キー・リージョン・ストレージクラス**）と、**ブロックパブリックアクセス** の意味
- S3 の **静的ウェブサイトホスティング** のしくみと限界（**HTTP のみ**、バケットの公開が必要）
- **CloudFront + OAC** で、**バケットを公開せずに** HTTPS で配信する方法（OAC と旧方式の OAI の違い）
- **デフォルトルートオブジェクト** と **カスタムエラーページ**、OAC で「無いファイル」が **403** になる理由
- **キャッシュ** の読み方（`x-cache`・`age`）、**TTL** と **キャッシュポリシー**、`Cache-Control` の役割
- 更新を反映させる **無効化** と **ファイル名のバージョニング** の使い分け（無効化の無料枠と費用）
- **S3 バージョニング** で前の版に戻す方法と、**ライフサイクルルール** で費用を抑える方法
- **CloudFront Functions** と **Lambda@Edge** の違い、**レスポンスヘッダーポリシー**
- 独自ドメインの証明書は **us-east-1 の ACM** で作る理由、CloudFront の **料金プラン**（従量課金と定額プラン）
- コンソールで作ったものを **CDK** で書くとどうなるか

## この教材で扱う SAA の出題範囲

| SAA の分野 | この教材で扱う内容 | 章 |
|---|---|---|
| セキュアなアーキテクチャの設計 | ブロックパブリックアクセス、バケットポリシー、OAC と OAI、HTTPS の強制、セキュリティヘッダー、署名付き URL と署名付き Cookie | 03・04・06・09 |
| 弾力性に優れたアーキテクチャの設計 | S3 の耐久性、バージョニングによる誤操作からの復旧、静的サイトをサーバーなしで運用する | 03・06 |
| 高性能なアーキテクチャの設計 | CloudFront のエッジキャッシュ、TTL とキャッシュキー、S3 Transfer Acceleration との違い | 04・05・09 |
| コストを最適化したアーキテクチャの設計 | ストレージクラスの選び方、ライフサイクルルール、価格クラス、無効化の費用、料金プラン | 03・05・06・07 |

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 静的サイトとは、S3 と CloudFront の役割、ウェブサイトホスティングとの違い、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーを使わない・MFA・IAM Identity Center、予算アラート、AWS CLI、教材のファイル | 30 分 |
| [03 S3 の基本と静的ウェブサイトホスティング](docs/03-s3-website.md) | バケット・オブジェクト・ストレージクラス、ウェブサイトホスティングで公開 → **すぐ非公開に戻す** | 40 分 |
| [04 CloudFront + OAC で非公開のまま配信しよう](docs/04-cloudfront-oac.md) | ディストリビューション、OAC、デフォルトルートオブジェクト、カスタムエラーページ（404） | 40 分 |
| [05 キャッシュを体験しよう](docs/05-cache.md) | `x-cache` と `age`、TTL、更新が反映されない → 無効化とファイル名のバージョニング、`Cache-Control` | 40 分 |
| [06 運用の工夫：バージョニング・ライフサイクル・エッジの処理](docs/06-operations.md) | まちがえた上書きから戻す、ライフサイクルルール、CloudFront Functions、セキュリティヘッダー、料金プラン | 50 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | CDK のコード ①〜⑫ を読み、デプロイして、コンソール版と比べる | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | CloudFront の無効化と削除、S3 の全版の削除、`cdk destroy`、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | （任意）独自ドメイン + ACM、署名付き URL、Transfer Acceleration、WAF、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問 | 20 分 |

## フォルダ構成

```text
s3-cloudfront-site/
├── README.md                    ← この教材の入り口
├── docs/                        ← 各章の手順書と確認テスト
├── images/                      ← 図・イラスト
├── site/                        ← ひだまり写真部のサイト（最初の版）。03 章でアップロードする
│   ├── index.html               ← トップページ
│   ├── about.html               ← 部の紹介
│   ├── 404.html                 ← カスタムエラーページ
│   ├── gallery/index.html       ← 作品一覧（サブフォルダの index.html）
│   ├── archive/2025-exhibition.html ← 過去の作品展（ライフサイクルの練習用）
│   └── assets/                  ← CSS と「写真」（SVG のイラスト）
├── updates/                     ← 05・06 章で上書きする練習用のファイル
│   ├── step1/index.html         ← お知らせを変えた版（無効化の練習）
│   ├── step2/                   ← CSS のファイル名にバージョンを入れた版
│   └── oops/index.html          ← まちがえてアップロードしてしまう版（バージョニングの練習）
├── edge/
│   └── viewer-request.js        ← CloudFront Functions のコード（06 章で貼り付ける・CDK も使う）
├── tools/                       ← 学生の PC で動かす確認用の Python スクリプト
│   ├── requirements.txt
│   ├── check_headers.py         ← x-cache・age・セキュリティヘッダーを表示する（標準ライブラリのみ）
│   └── s3_versions.py           ← オブジェクトの版の一覧・前の版に戻す（boto3）
└── infra/                       ← AWS CDK (TypeScript)：07 章の答え合わせ
    ├── bin/app.ts               ← 設定を読み、スタックを組み立てる
    ├── lib/s3-cloudfront-site-stack.ts ← 本体（①〜⑫）
    └── cdk.json                 ← 設定値（価格クラス・HTML の TTL・独自ドメイン）
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材で作るもの（S3・CloudFront・CloudFront Functions）には、**EC2 や NAT ゲートウェイのような「動かしている時間」にかかる料金はありません**。保存した量・リクエストの数・転送した量にかかる **従量課金** です。ただし、次のものは **作るだけで毎月の料金** がかかるので注意してください。
>
> - **AWS WAF**：CloudFront を作るときに「セキュリティ保護を有効にする」を選ぶと、Web ACL とルールに **月額の料金** がかかります（従量課金のとき）。**この教材では有効にしません**（04 章）。
> - **CloudFront の有料の料金プラン**（定額の Pro など）：この教材では **従量課金（Pay as you go）** を使います（04 章・06 章）。
> - **（任意）独自ドメイン**：ドメインの登録料（年額・**返金されません**）、Route 53 のホストゾーン（月額）。09 章は **講師の指示があるときだけ** 行います。
>
> 実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。**公開したままのバケットや、だれでも見られるサイトを放置しない** ことも大切です。

- 実習の全体（03〜07 章）で、費用は **0 円〜数十円程度** が目安です（執筆時点）。
  - **CloudFront**：従量課金には **毎月の無料枠**（データ転送 1 TB・リクエスト 1,000 万件・CloudFront Functions の実行 200 万回）があります（執筆時点）。この教材のアクセス量なら、ほぼ無料枠に収まります。
  - **無効化**：毎月 **1,000 パスまで無料**、それを超えるとパスごとに料金がかかります（`/*` は 1 パスとして数えます。執筆時点）。
  - **S3**：数 MB のファイルの保存とリクエストなので、**数円以下** です。ただし **バージョニングで残る古い版** も保存料金の対象です。
  - **CDK（07 章）**：`BucketDeployment` が裏で動かす **Lambda** と、CDK のアセット用の S3 バケットの料金がかかりますが、実習の量なら **数円以下** です。
- **新しい AWS アカウントの無料利用枠・クレジットのしくみ** は、2025 年 7 月から変わっています（無料プランと有料プラン、最大 200 USD 分のクレジットなど。執筆時点）。自分のアカウントがどちらのプランか、[AWS 無料利用枠](https://aws.amazon.com/free/) のページとコンソールの **請求とコスト管理** で確認してください。
- 料金は変わることがあるため、正確な金額は [Amazon S3 の料金](https://aws.amazon.com/s3/pricing/) と [Amazon CloudFront の料金](https://aws.amazon.com/cloudfront/pricing/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソールで作るバケット名は学生ごとに変えさせます（世界で 1 つの名前）。CDK 版は名前を `s3-cloudfront-site-cdk-<アカウント ID>` にしていて、CloudFront Functions・キャッシュポリシー・レスポンスヘッダーポリシーの名前も `s3-cloudfront-site-*` の固定名です。**1 つのアカウントに 1 セット** です。共用のアカウントでは 2 人目の `cdk deploy` が名前の重複で失敗します。
- **03 章の公開の手順**：S3 の静的ウェブサイトホスティングを見るために、**バケットのブロックパブリックアクセス（BPA）を一時的に外します**。外すのは **教材のバケットだけ** で、**アカウントの BPA は変更させないでください**。アカウントの BPA が ON（組織の SCP や管理者が設定している場合を含む）だと公開できませんが、その場合は **公開の確認を読み物として飛ばして** かまいません（03 章に書いてあります）。確認が終わったら **すぐに BPA を戻す** 手順を必ず守らせてください。
- **CloudFront の作成画面（執筆時点）**：2025 年から、ディストリビューションの作成は「ディストリビューション名 → オリジンの種類 → 推奨設定 → セキュリティ保護（WAF） → 確認」のウィザード形式になり、**料金プラン（定額の Free / Pro … か、従量課金か）** を選ぶ画面が出ることがあります。この教材は **従量課金** と **WAF なし** で進めます。**料金プランを付けたディストリビューションは、プランを解約するまで削除できない**（無料の Free プランはすぐ解約できる）、**プランには WAF の Web ACL の関連付けが必須** という決まりがあるためです。画面の名前や順番は変わりやすいので、授業の前に一度作ってみてください。
- **S3 の汎用バケットの名前空間（執筆時点）**：2026 年 3 月から、名前の末尾にアカウント ID とリージョンが付く **アカウントのリージョン名前空間** を選べるようになりました。この教材では従来どおりの **グローバル名前空間** を使います。
- **ライフサイクル（執筆時点）**：2026 年 7 月から、標準-IA・1 ゾーン-IA への移行の **「作成から 30 日以上」の制限がなくなりました**（0 日でも設定できる）。教材・CDK では分かりやすさのため 30 日にしています。最小保存期間の課金などは料金ページで確かめてください。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの手順も、公式ドキュメントをもとに書いています。授業の前に、講師のアカウントで一度 03〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - CloudFront の作成ウィザードで「推奨の設定」を選んだとき、OAC とバケットポリシーが自動で作られるか（04 章）
  - CloudFront Functions（`cloudfront-js-2.0`）の `edge/viewer-request.js` がテスト・発行・関連付けで問題なく動くか（06 章）
  - `BucketDeployment` の 2 つ（HTML と assets）が、`Cache-Control` を付けてアップロードし、無効化まで終わるか（07 章）
- **CDK の補助の Lambda**：`BucketDeployment`（Python・AWS CLI 入りのレイヤー）と `autoDeleteObjects`（Node.js）は、CDK が作る Lambda です。**Docker は不要** です。`BucketDeployment` のロググループは `/aws/lambda/s3-cloudfront-site-deploy`（保存期間 1 週間・`RemovalPolicy.DESTROY`）を明示的に作っています（`logRetention` は使っていません）。`autoDeleteObjects` のロググループは `cdk destroy` のあとに残ることがあるので、08 章で削除させます。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使っていません）。
- 2026 年 12 月時点で、この教材で使うサービス・機能（S3・静的ウェブサイトホスティング・CloudFront・OAC・CloudFront Functions・ACM・Lambda）に、提供終了の予定は見つかりませんでした。**OAI（オリジンアクセスアイデンティティ）は旧方式** で、AWS は OAC を推奨しています（04 章）。S3 Transfer Acceleration も、執筆時点で提供が続いています（09 章で紹介）。

## 姉妹教材

| 区分 | 教材 | 主なテーマ |
|---|---|---|
| 入門編 | [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・Session Manager で Web サーバーを動かす |
| 入門編 | [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | VPC・サブネット・ルートテーブル・NAT を自分で組み立てる |
| 入門編 | [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | ALB・Auto Scaling グループで負荷分散と自動復旧 |
| 入門編 | [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | EC2 と RDS でアプリとデータベースを分ける |
| 入門編 | [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | EBS・EFS・S3 の違い・マウントターゲット・スナップショット |
| 入門編 | [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | Lambda・API Gateway（HTTP API）・DynamoDB |
| 入門編 | [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | ユーザー・グループ・ロール・ポリシーと最小権限 |
| 入門編 | [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | キュー・DLQ・FIFO・ファンアウト・再試行 |
| 入門編 | [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード |
| 入門編 | [DynamoDB のテーブル設計を学ぼう](../dynamodb-basics/README.md) | パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| 入門編 | [ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) | ECR・タスク定義・サービス・ALB・自動復旧 |
| 入門編 | [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | キーポリシー・エンベロープ暗号化・ローテーション |
| 入門編 | [S3 を使いこなそう](../s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| 入門編 | [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | DNS・証明書・ルーティングポリシー・ヘルスチェック |
| 入門編 | [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | スケジュール・分岐・リトライ・承認待ち |
| 入門編 | [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | Budgets・Cost Explorer・購入オプション・無駄探し |
| 入門編 | [VPC 同士をつなごう](../vpc-connectivity/README.md) | ピアリング・Transit Gateway・PrivateLink |
| 入門編 | [CDK 入門：AWS の構成をコードで育てよう](../cdk-basics/README.md) | Construct・cdk diff・テスト・環境分け・ロールバック |
| 入門編 | S3 と CloudFront で静的サイトを世界に配信しよう（この教材） | S3・CloudFront・OAC でサーバーなしの Web サイトとキャッシュ |
| 応用編 | [デスク環境モニター](../iot-desk-monitor/README.md) | AWS IoT 入門 |
| 応用編 | [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service 入門 |
| 応用編 | [SNS トレンド分析ボット](../trend-bot/README.md) | ストリーム処理 × AI × 検索エンジン |
| 応用編 | [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | ストリーム処理 × データウェアハウス |
| 応用編 | [リアルタイム株価風ダッシュボード](../market-dashboard/README.md) | Kinesis × Managed Service for Apache Flink × AppSync Events |
| 応用編 | [工場ラインの異常検知シミュレーション](../factory-digital-twin/README.md) | IoT × デジタルツイン × 機械学習 |
| 応用編 | [Web アクセスログの分析基盤](../web-log-dwh/README.md) | データレイク vs DWH |
| 応用編 | [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) | Amazon Bedrock で RAG 入門 |
| 応用編 | [オンライン対戦のマッチングとリーダーボード](../game-matchmaking/README.md) | GameLift Servers × ElastiCache for Valkey |
| 応用編 | [認証付きのチームボード](../serverless-auth-app/README.md) | Cognito × API Gateway（JWT）× DynamoDB |
| 応用編 | [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) | S3 署名付き URL × EventBridge × Step Functions × Rekognition |
| 応用編 | [コンテナで動く Web アプリと CI/CD](../container-cicd/README.md) | ECS on Fargate × CodePipeline × ブルー/グリーンデプロイ |
| 応用編 | [ライブ配信とリアルタイムチャット](../live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert |
| 応用編 | [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) | Textract × Bedrock × Step Functions |
| 応用編 | [AI コールセンター](../ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens |
| 応用編 | [わざと壊して学ぶ障害訓練](../chaos-drill/README.md) | Application Signals × AWS FIS |
| 応用編 | [セキュリティ監視と自動対処](../security-auto-remediation/README.md) | GuardDuty・Config × EventBridge × 自動修復 |
| 応用編 | [バックアップと災害復旧（DR）訓練](../backup-dr-drill/README.md) | AWS Backup × クロスリージョン × Route 53 フェイルオーバー |
| 応用編 | [複数アカウントを安全に管理しよう](../multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| 応用編 | [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| 応用編 | [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| 応用編 | [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| 応用編 | [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| 応用編 | [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| 総合演習 | [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 要件書だけから設計・構築・採点まで行う卒業課題 |
| 総合演習 | [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| 総合演習 | [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 自作の 65 問・130 分。採点と、弱点の復習まで |

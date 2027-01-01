# IAM で安全な権限設計を学ぼう 〜ユーザー・グループ・ロール・ポリシーと最小権限〜

![IAM で安全な権限設計を学ぼう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。IAM の設定はアカウント全体に効くので、**会社や学校の本番のアカウントでは絶対に試さないでください**。

## 概要

架空の小さな制作会社「**つばめデザイン**」は、社員 3 人（デザイナー・開発者・経理）で AWS を使い始めました。ところが今は、全員が **同じ管理者のパスワード** を使い回しています。あなたは、社長から「**だれが何をできるのか、きちんと整理してほしい**」と頼まれた **情報システム担当** です。

この教材では、**AWS IAM**（Identity and Access Management）で、アカウントを安全に使うための **権限の設計** を、1 つずつ手を動かして学びます。

- **ルートユーザー** を守り（MFA・アクセスキーを作らない）、ふだんのサインインの方法（**IAM Identity Center** と **IAM ユーザー**）の違いを知る
- 職種ごとの **IAM グループ** を作り、**AWS 管理ポリシー** を付ける
- **カスタマー管理ポリシー** を JSON で書き、S3 の **決まったフォルダ（プレフィックス）だけ** 読み書きできるようにする（**タグ** と **リージョン** の条件も）
- **明示的な Deny が必ず勝つ** ことを実験し、**IAM ポリシーシミュレーター** で確かめる
- **バケットポリシー**（リソースベースのポリシー）と **パーミッションバウンダリ** で、権限に「上限」を付ける
- **IAM ロール** と **信頼ポリシー** を作り、**スイッチロール**（一時的に別の権限に切り替える）と **EC2 のロール** を体験する
- **IAM Access Analyzer・認証情報レポート・CloudTrail** で、「だれが・何を・できるのか／したのか」を見える化する

最後に、同じグループ・ポリシー・ロール・バケットを **AWS CDK（TypeScript）** で作り、コンソールで作ったものと見比べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | ルートユーザーを守り、作業用のサインインを用意する | **ルートユーザーの MFA**・**IAM Identity Center**（紹介）・**IAM ユーザー** |
| 2 | 社員のファイル置き場を用意する（中身はダミー） | **Amazon S3**（バケット 1 つ・`design/`・`dev/`・`accounting/`・`shared/`） |
| 3 | 職種ごとにまとめて権限を付ける | **IAM グループ**・**AWS 管理ポリシー**（ReadOnlyAccess・Billing） |
| 4 | 自分の職種のフォルダだけ読み書きできるようにする | **カスタマー管理ポリシー**（JSON・`Condition`・リージョン制限・ABAC） |
| 5 | 経理のフォルダを開発者から守る・権限に上限を付ける | **明示的な Deny**・**ポリシーシミュレーター**・**バケットポリシー**・**パーミッションバウンダリ** |
| 6 | 必要なときだけ強い権限に切り替える・サーバーに鍵を置かない | **IAM ロール**・**信頼ポリシー**・**AWS STS**（AssumeRole）・**スイッチロール**・**インスタンスプロファイル** |
| 7 | 外部に開いている権限・使っていない認証情報・操作の記録を見る | **IAM Access Analyzer**・**認証情報レポート**・**AWS CloudTrail**（イベント履歴） |
| 8 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **認証**（あなたはだれ？）と **認可**（何をしてよい？）の違い、**プリンシパル**・**ポリシー**・**ARN** の読み方
- **ルートユーザー** を日常で使わない理由と、**MFA**・**アクセスキーを作らない** ことの大切さ
- **IAM Identity Center** と **IAM ユーザー** の違い（一時的な認証情報 vs 長期の認証情報）
- **IAM グループ** で権限をまとめる方法と、**AWS 管理ポリシー**・**カスタマー管理ポリシー**・**インラインポリシー** の使い分け
- ポリシーの JSON（`Effect`・`Action`・`Resource`・`Condition`）を自分で書く方法と、**最小権限の原則**
- **ポリシーの評価ロジック**（明示的な拒否 ＞ 許可 ＞ 暗黙の拒否）と、**ポリシーシミュレーター**
- **ID ベースのポリシー** と **リソースベースのポリシー**（バケットポリシー）の違い、**パーミッションバウンダリ** と **SCP** の役割
- **IAM ロール**・**信頼ポリシー**・**AWS STS** のしくみと、**ロール vs アクセスキー**
- **IAM Access Analyzer**・**認証情報レポート**・**CloudTrail** で、権限と操作を見える化する方法
- コンソールで作ったものを **コード（CDK）** で書くと、どこが同じでどこが違うか

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | ルートユーザーと MFA、Identity Center、グループとポリシー、最小権限、評価ロジック、リソースベースのポリシー、パーミッションバウンダリ、SCP、ロールと STS、クロスアカウント、Access Analyzer、CloudTrail | 02〜06 |
| 弾力性に優れたアーキテクチャの設計 | IaC（CDK）で権限の設定を再現できるようにする | 07 |
| 高性能なアーキテクチャの設計 | （この教材では扱いません。ほかの入門編を見てください） | ― |
| コストを最適化したアーキテクチャの設計 | 予算アラート、IAM が無料であること、Access Analyzer の有料の分析、CloudTrail のデータイベントの料金 | 02・06・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、IAM とは、認証と認可、ユーザー・グループ・ロール・ポリシー、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | 予算アラート、作業用の管理者、リージョン、CLI（確認用）、ファイル置き場の S3 バケット | 30 分 |
| [03 ルートユーザーを守り、サインインを整えよう](docs/03-root-and-users.md) | ルートユーザーの確認、Identity Center と IAM ユーザーの違い、パスワードポリシー、3 人の IAM ユーザー | 40 分 |
| [04 グループとポリシーで最小権限にしよう](docs/04-groups-policies.md) | AWS 管理ポリシー、ポリシーの JSON、フォルダごとの権限、リージョン制限、（任意）タグで ABAC | 50 分 |
| [05 評価ロジックを実験しよう](docs/05-evaluation-logic.md) | 明示的な Deny、ポリシーシミュレーター、バケットポリシー、パーミッションバウンダリ、SCP（紹介） | 45 分 |
| [06 ロールで切り替え、だれが何をしたかを見よう](docs/06-roles-and-audit.md) | 信頼ポリシー、スイッチロール、STS、EC2 のロール、Access Analyzer、認証情報レポート、CloudTrail | 60 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | policies/ の JSON をそのまま使う CDK、パスワードを CDK で作らない理由、対応表 | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンソールで作ったものを消す順番、`cdk destroy`、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | Organizations と SCP、Identity Center の許可セット、MFA 必須、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
iam-basics/
├── README.md                    ← この教材の入り口
├── docs/                        ← 各章の手順書と確認テスト（quiz.md）
├── images/                      ← 図・イラスト
├── policies/                    ← コンソールにそのまま貼れるポリシーの JSON（<ACCOUNT_ID> を置き換える）
│   ├── tsubame-*.json           ← ID ベースのポリシー（グループ・ロール・バウンダリに付ける）
│   ├── trust-*.json             ← ロールの信頼ポリシー
│   ├── bucket-policy-*.json     ← バケットポリシー（リソースベースのポリシー）
│   └── external-test-trust.json ← Access Analyzer の実験用（06 章・すぐ消す）
├── sample-files/                ← S3 に置くダミーのファイル（design/・dev/・accounting/・shared/）
├── infra/                       ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts               ← 設定を読み、スタックを組み立てる
│   ├── lib/iam-basics-stack.ts  ← バケット・ポリシー・グループ・ユーザー・ロール（①〜⑩）
│   └── cdk.json                 ← 設定値（スイッチロールで MFA を必須にするか など）
└── tools/                       ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt         ← boto3
    ├── render_policies.py       ← policies/ の <ACCOUNT_ID> を置き換えたコピーを作る
    ├── access_matrix.py         ← ポリシーシミュレーターで「だれが・どのフォルダに」を表にする（読むだけ）
    ├── credential_report.py     ← 認証情報レポートを作り、気をつけたい点を表示する（読むだけ）
    └── leftovers.py             ← 消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> **IAM そのもの（ユーザー・グループ・ロール・ポリシー）は無料** です。この教材で費用がかかる可能性があるのは、**S3 の保存とリクエスト**（数 KB のダミーなので、ほぼ 0 円）、06 章の **（任意）EC2 の動作確認**、そして **うっかり有効にした有料の機能** です。特に次の 2 つに注意してください。
>
> - **IAM Access Analyzer の「未使用アクセスの分析」「内部アクセスの分析」は有料** です（**外部アクセスの分析は無料**）。06 章では **外部アクセスのアナライザーだけ** を作ります。
> - **CloudTrail の「証跡」でデータイベントを記録すると有料** です。06 章では、無料の **イベント履歴**（過去 90 日の管理イベント）だけを使います。

東京リージョンの概算（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 1 時間あたり | 1 日放置した場合 |
|---|---|---|
| IAM のユーザー・グループ・ロール・ポリシー | 無料 | 無料 |
| S3 バケット（ダミーのファイル数 KB） | ― | 1 円未満 |
| IAM Access Analyzer（外部アクセスのアナライザー） | 無料 | 無料 |
| （任意・06 章）EC2 t3.micro 1 台 + パブリック IPv4 アドレス 1 個 | 約 0.019 USD（約 3 円） | 約 0.45 USD（約 70 円） |
| （作らないこと）未使用アクセスのアナライザー | ― | 分析するユーザー・ロールの数に応じて月額で課金 |

- 実習の全体（02〜07 章を 1 日で行い、06 章の EC2 を 30 分で終了する）では、**数円〜数十円程度** が目安です。
- **無料利用枠** の対象になることがあります（**執筆時点**：2025 年 7 月 15 日以降に作ったアカウントは「無料プラン」とクレジット、それより前のアカウントは作ってから 12 か月の無料利用枠）。仕組みは変わることがあるので、[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。
- 料金は変わることがあるため、正確な金額は [IAM Access Analyzer の料金](https://aws.amazon.com/iam/access-analyzer/pricing/)、[AWS CloudTrail の料金](https://aws.amazon.com/cloudtrail/pricing/)、[Amazon S3 の料金](https://aws.amazon.com/s3/pricing/)、[Amazon EC2 の料金](https://aws.amazon.com/ec2/pricing/on-demand/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

> [!CAUTION]
> お金よりも怖いのは **セキュリティの事故** です。この教材で作る IAM ユーザー（`tsubame-hana` など）は **パスワードでサインインできる本物のユーザー** です。簡単なパスワードのまま放置せず、**実習が終わったら、その日のうちに** [08 後片付け](docs/08-cleanup.md) で削除してください。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：IAM は **アカウント全体（グローバル）** の設定です。コンソールで作るものの名前（`tsubame-*`）と、CDK のリソース名（`iam-basics-*`）は固定なので、**1 つのアカウントに 1 人 1 セット** で実習させてください。AWS Organizations の配下のアカウントでは、**SCP** によって IAM ユーザーの作成やリージョンが制限されていることがあります（そのときは 03 章の手順が失敗します）。
- **アクセスキーは作らせません**：この教材の IAM ユーザーは **コンソールのパスワードだけ** です。CLI は、02 章で用意した **作業用の管理者**（Identity Center か `aws login`）か **CloudShell** で使います。`tools/` のスクリプトも管理者の権限で動かします（`access_matrix.py` はポリシーシミュレーターの API を使うので、3 人のアクセスキーは不要です）。
- **プライベートウィンドウを使わせる**：03〜06 章では、管理者のタブとは別に、**ブラウザのプライベートウィンドウ（シークレットウィンドウ）** で 3 人のユーザーにサインインさせます。同じウィンドウでサインインし直すと、管理者の作業が中断して混乱しやすいです。（ブラウザによっては、コンソールの **マルチセッション** の機能で、同じウィンドウに複数のユーザーで同時にサインインすることもできます。）
- **ポリシーシミュレーターの場所**：執筆時点で、IAM ポリシーシミュレーターは **IAM コンソールの左のメニューの「ポリシーシミュレーター」** に移りました（2026 年 7 月の発表。以前の `policysim.aws.amazon.com` の単独のサイトは更新されていません）。古い資料の画面と違うことがあります。コンソールのカスタムモードでは **バケットポリシー（リソースベースのポリシー）を一緒に評価できない** ので、05 章では「ID ベースのポリシーの評価」に絞って使います。
- **バケットポリシーで管理者も拒否されます**：05 章で付けるバケットポリシーは、**`shared/` への書き込み（PutObject）を、メンテナンス用ロール以外すべて拒否** します。AdministratorAccess の管理者も拒否されるのがポイントです。06 章でスイッチロールしてアップロードさせます。08 章では先にバケットポリシーを消してから、バケットを空にさせてください（PutObject だけの拒否なので、削除は管理者でもできますが、念のため）。
- **CloudTrail の見る場所**：IAM の操作（CreateUser など）や、コンソールへのサインイン・スイッチロールの記録は、**バージニア北部（us-east-1）のイベント履歴** に出ることが多いです（グローバルサービスのイベント）。東京で見つからないときは、リージョンを切り替えさせてください。**記録が出るまで数分〜15 分程度** かかることがあります。
- **Access Analyzer**：06 章では **外部アクセスのアナライザー（無料）** を東京リージョンに 1 つ作り、`external-test-trust.json`（例示用のアカウント ID `123456789012` を信頼するロール）で検出結果を出してから、すぐに消させます。このロールには **権限のポリシーを付けません**。**未使用アクセスのアナライザー（有料）は作らせない** よう、画面で一緒に確認してください。
- **（任意）EC2**：06 章の EC2 のロールの確認は **任意** です。起動の手順は [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) の 03 章と同じ（Session Manager・IMDSv2 必須・キーペアなし）なので、そちらを終えた学生向けです。確認したら **すぐに終了** させてください。
- **CDK 版**：07 章は、学生の PC に Node.js（22 以上）と、管理者の認証情報が必要です。CDK は **IAM ユーザーを作りますが、パスワードは作りません**（理由は 07 章）。デプロイ後に、コンソールで **コンソールアクセスを有効化** してパスワードを設定させます。`policies/` の JSON を CDK がそのまま読み込むので、コンソール版とポリシーの中身が一致します。`cdk synth` は AWS の認証情報なしでも動きます。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの画面の名前・ボタンの位置も、変わっていることがあります。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - S3 のコンソールで、`tsubame-hana` が **バケットの一覧と `design/`・`shared/` の中身を見られるか**（`s3:prefix` の条件。コンソールが内部で呼ぶ API が変わると、一覧の表示でエラーが出ることがあります）
  - `tsubame-region-guard` を付けた開発者が、東京とバージニア北部の画面を問題なく使えるか（`NotAction` に入れていないグローバルなサービスの画面で、エラーが出ることがあります）
  - ポリシーシミュレーター（IAM コンソールの中）の項目の名前と、日本語の表記
  - スイッチロールの画面（**ロールの切り替え**）の項目の名前と、CloudTrail で `SwitchRole`・`AssumeRole` の記録が出るリージョン
- 2026 年 12 月時点で、この教材で使うサービス（IAM・IAM Identity Center・STS・S3・IAM Access Analyzer・CloudTrail・EC2）に提供終了の予定は見つかりませんでした。**IAM ポリシーシミュレーターは IAM コンソールの中に移った**（上記）ので、古い資料の URL に注意してください。

## 姉妹教材

**入門編**（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3・CloudFront・OAC・キャッシュ |
| [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード |
| [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | Lambda・API Gateway・DynamoDB でサーバーなしの API |
| [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | キュー・通知・ファンアウト・デッドレターキュー |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | ブロック・ファイル・オブジェクトストレージの使い分け |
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

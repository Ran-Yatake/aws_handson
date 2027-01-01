# 認証付きのチームボードを作ろう 〜Cognito × API Gateway（JWT）× DynamoDB ではじめる「認証と認可」入門〜

![認証付きのチームボードを作ろう](images/cover.svg)

サークルや部活、小さなチームで使う「掲示板 + タスク管理」のアプリを題材に、

- **サインアップ・ログイン・MFA（Amazon Cognito のマネージドログイン）** で「だれか」を確かめ（**認証**）
- **API Gateway の JWT オーソライザー** で、トークンが本物かを API の入口で確かめ
- **Lambda のコード** で「その人がそれをしてよいか」を毎回確かめ（**認可**）
- **DynamoDB のシングルテーブル設計** と **条件付き書き込み** で、ルールをデータベースでも守り
- **CloudFront + AWS WAF** で、アプリ全体を攻撃や大量のアクセスから守る

しくみを、AWS 上に一から作ります。

これまでのシリーズの教材では、手順を短くするために **「学習用に認証なし」** としてきた API がありました。この教材は、その部分を正面から扱う **シリーズの土台** になる教材です。

題材は、この教材のために作った架空のアプリ「**チームボード**」です。ボード（チーム）ごとに投稿・コメント・タスク（担当者・期限・状態）があり、**メンバーは自分が所属するボードだけ** を見られます。投稿の編集は **書いた本人だけ**、メンバーの招待は **ボードの admin だけ** です。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | ブラウザが画面（HTML・JS）と設定（`config.json`）を読み込む | **Amazon CloudFront** + **Amazon S3**（OAC） |
| 2 | サインアップ・メールの確認・ログイン・MFA | **Amazon Cognito**（ユーザープール・マネージドログイン） |
| 3 | 認可コード + PKCE で、トークン（ID・アクセス・リフレッシュ）を受け取る | **Cognito**（OAuth 2.0 / OpenID Connect） |
| 4 | API を呼ぶ（`/api/*`）。WAF が攻撃や大量のアクセスを止める | **CloudFront** + **AWS WAF**（us-east-1） |
| 5 | アクセストークンの署名・発行者・期限を確かめる | **Amazon API Gateway**（HTTP API・JWT オーソライザー） |
| 6 | トークンのクレームから本人を特定し、認可のルールを確かめる | **AWS Lambda**（Python 3.12） |
| 7 | ボード・メンバー・投稿・タスクを 1 つのテーブルで管理する | **Amazon DynamoDB**（シングルテーブル設計・GSI・条件付き書き込み） |
| 8 | サインアップの確認が終わったら、プロフィールを保存する | **Cognito** の Lambda トリガー（確認後） |

## この教材で学べること

- **認証（Authentication）と認可（Authorization）** の違いと、それぞれを「どこで」行うか
- **OAuth 2.0 / OpenID Connect** の考え方と、**認可コードフロー + PKCE** を、ライブラリを使わずに自分の JS で実装する方法
- **ID トークン・アクセストークン・リフレッシュトークン** の違い、ローテーションと無効化（revoke）、ブラウザでの **保存場所と XSS 対策**（CSP）
- **API Gateway の JWT オーソライザー** と、Lambda の中での **認可のチェック**（401 と 403 の違い、「画面でボタンを隠すだけでは足りない」理由）
- **DynamoDB のシングルテーブル設計**（アクセスパターンからキーを決める・GSI の使い回し・スパースインデックス）
- **条件付き書き込み**（作成者だけが更新できる）と **楽観的ロック**（version による上書き事故の防止）
- **CloudFront + AWS WAF**（マネージドルール・レート制限）と、リージョンの制約（us-east-1）
- **MFA（TOTP）** と **ユーザープールのグループ**（サイト全体の役割）
- **AWS CDK (TypeScript)** で、2 つのリージョンにまたがるスタックを作る方法

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 認証と認可の違い、アプリのルール、各サービスの役割 | 30 分 |
| [02 事前準備](docs/02-setup.md) | ツール、AWS の認証、予算アラート、2 つのリージョンのブートストラップ | 40 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑩ を読んでデプロイ | 40 分 |
| [04 Cognito でサインアップ・ログインしよう](docs/04-cognito-login.md) | OAuth 2.0 / OIDC、認可コード + PKCE、3 つのトークンと保存場所 | 60 分 |
| [05 API を守ろう（JWT 認可）](docs/05-protect-api.md) | JWT オーソライザー、クレーム、401 と 403、ボタンを隠すだけでは守れない | 45 分 |
| [06 データ設計と認可のルール](docs/06-dynamodb-authz.md) | シングルテーブル設計、GSI、条件付き書き込み、楽観的ロック、やってはいけない例 | 60 分 |
| [07 CloudFront と WAF で守る（+ MFA・グループ）](docs/07-waf-mfa-groups.md) | WAF のマネージドルールとレート制限、MFA の必須化、moderators グループ | 60 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 2 つのリージョンのスタックの削除と確認、費用のかかり方 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | パスキー、ソーシャルログイン、Verified Permissions、困ったときの対処 | ― |

## フォルダ構成

```text
serverless-auth-app/
├── README.md                   ← この教材の入り口
├── docs/                       ← 各章の手順書
├── images/                     ← 図・イラスト
├── infra/                      ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts              ← 2 つのスタック（東京・us-east-1）を組み立てる
│   ├── lib/serverless-auth-app-stack.ts   ← 本体（東京）①〜⑧・⑩
│   ├── lib/waf-stack.ts        ← WAF（us-east-1）⑨
│   └── cdk.json                ← 設定値（Cognito のドメイン・MFA・レート制限など）
├── lambda/
│   ├── api/                    ← API の本体（Python 3.12）
│   │   ├── app.py              ← ルーティングと各 API
│   │   ├── auth.py             ← トークンのクレームから「だれか」を取り出す
│   │   ├── policy.py           ← 認可のルール（だれが何をしてよいか）
│   │   ├── repo.py             ← DynamoDB の読み書き（シングルテーブル設計）
│   │   └── util.py             ← レスポンス・ID・入力チェック
│   └── triggers/post_confirmation.py   ← Cognito の確認後トリガー
├── web/                        ← 画面（ビルド不要の HTML + JS）
│   ├── index.html
│   ├── css/style.css
│   └── js/
│       ├── auth.js             ← 認可コード + PKCE・トークンの管理（ライブラリなし）
│       ├── api.js              ← API の呼び出し
│       └── app.js              ← 画面の組み立て
└── tools/                      ← 学生の PC で動かす Python スクリプト
    ├── call_api.py             ← API を直接呼んで 401 / 403 を確かめる
    ├── decode_jwt.py           ← トークンの中身を表示する
    ├── authz_demo.py           ← 認可のルールを手元で確かめる（AWS 不要）
    ├── rate_test.py            ← WAF のレート制限を体験する
    └── stack_outputs.py / requirements.txt
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材には、**使っていなくても費用がかかるもの** があります。
> - **AWS WAF**：ウェブ ACL 1 つと、その中のルール（マネージドルールグループも 1 つと数える）ごとに **月額の固定料金** があり、**存在している時間の分（時間割り）** だけかかります。リクエストがなくてもかかります。
>
> 実習が終わったら、**その日のうちに** 必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中の費用は、ほとんどの場合 **数十円〜数百円程度** です。**放置すると、1 か月で千円前後** になることがあります（主に WAF）。
- WAF の費用を先に避けたい場合は、`infra/cdk.json` の `enableWaf` を `false` にしてデプロイできます（07 章の WAF の実習はできなくなります）。
- CloudFront・S3・Lambda・API Gateway・DynamoDB（オンデマンド）・Cognito は、この教材の量なら費用はごくわずかです（無料利用枠の範囲のことも多い）。
- Cognito は **Essentials** プラン（新しいユーザープールの既定）を使います。月間のアクティブユーザー数に応じた料金で、無料利用枠があります。**Plus** プラン（脅威保護）は使いません。
- MFA は **認証アプリ（TOTP）** だけを使います。**SMS は使いません**（SMS は送るたびに費用がかかるため）。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **シリーズとの関係**：ほかの教材の「学習用に認証なし」とした API を本番向けにするときは、この教材の構成（Cognito のユーザープール + マネージドログイン → API Gateway の JWT オーソライザー → Lambda での認可チェック → CloudFront + WAF）をそのまま参考にできます。
- **Cognito の機能プラン**：新しいユーザープールの既定は **Essentials** です（2026 年 12 月時点）。**マネージドログイン**（新しいログイン画面）と **リフレッシュトークンのローテーション** は Essentials 以上の機能なので、CDK で `featurePlan: ESSENTIALS` を明示しています。Lite では古いホストされた UI（classic hosted UI）しか使えません。提供終了や新規受付停止の予定は見つかりませんでした。
- **マネージドログインのスタイル**：CLI や CloudFormation でマネージドログイン（バージョン 2）のドメインを作った場合、アプリクライアントごとに **ブランディングのスタイル** がないとログイン画面が表示されません。CDK で `CfnManagedLoginBranding`（Cognito の既定のスタイル）を作っています。
- **メール送信の上限**：Cognito の既定のメール送信（`COGNITO_DEFAULT`）は、**AWS アカウントごとに 1 日 50 通** までです（09:00 UTC = 日本時間 18:00 にリセット）。1 人 1 アカウントで、サインアップ 2〜3 人分の確認メールを送るだけなら十分です。**1 つのアカウントを複数の学生で共有する場合は足りなくなる** ことがあるので、Amazon SES の設定（送信元の確認とサンドボックスの解除）を検討してください。確認メールの送信元は `no-reply@verificationemail.com` で、迷惑メールに入ることがあります。
- **テスト用のユーザー**：学生は 04 章で自分でサインアップします（メールアドレスが 2 つ必要。`+` を使った別名が使えるメールなら 1 つで足ります）。教材の中にパスワードの実例は書いていません。
- **MFA**：初期は **任意（OPTIONAL）** で、07 章で `cdk.json` の `mfa` を `REQUIRED` にして再デプロイし、マネージドログインの TOTP の登録を体験します。任意のときはマネージドログインが登録を案内しないこと（アプリ側に登録画面が必要）は、公式ドキュメントのとおりです。**初回は、OPTIONAL → REQUIRED の更新がスタックの更新で成功するか、事前に確認してください。** スマートフォンを持っていない学生がいる場合は、PC の TOTP 対応アプリやパスワードマネージャーでも登録できます。
- **WAF の置き場所**：WAF は API Gateway の **REST API** には直接付けられますが、**HTTP API には付けられません**。この教材は HTTP API を使うので、**CloudFront に WAF を付け、API も CloudFront の `/api/*` 経由** にしています（画面と同じドメインになるので CORS も不要）。CloudFront 用のウェブ ACL は **us-east-1 にしか作れない** ため、WAF だけ別のスタック（`ServerlessAuthWafStack`）にし、ARN は CDK の `crossRegionReferences`（SSM パラメータ経由）で渡しています。そのため **ブートストラップは東京と us-east-1 の 2 つ** が必要です（02 章）。
- **WAF の名前**：WAF のコンソールでは、ウェブ ACL が「保護パック（protection pack）」と表示される新しい画面があります。API や CloudFormation の名前（`AWS::WAFv2::WebACL`）は変わっていません。
- **CloudFront の定額プラン**：2025 年 11 月から、CloudFront に WAF などを含む **定額の料金プラン（flat-rate pricing plans）** が登場しています。この教材は、料金のしくみを分けて学べるよう **従量課金（WAF は別料金）** の前提で書いています。
- **API Gateway の URL を直接呼べる問題**：`execute-api` の URL は公開されているので、CloudFront と WAF を通らずに呼べます（07 章で体験）。JWT 認可と Lambda の認可は効きますが、レート制限は API Gateway のステージのスロットリング（`cdk.json` の `apiThrottleRate`・`apiThrottleBurst`）だけになります。本番では、CloudFront が付けるカスタムヘッダーを確かめる、API にカスタムドメインを付けて既定のエンドポイントを無効にする、などの対策をします（09 章）。
- **レート制限の実験**：WAF のレート制限は約 10 秒ごとに評価され、上限ちょうどでは止まりません。429 に変わるまで数十秒かかることがあります。**教室で同じグローバル IP を共有していても、ウェブ ACL は学生ごと（アカウントごと）なので、ほかの学生のアプリには影響しません。**
- **トークンの保存場所**：この教材の画面は、トークンを **JS の変数（メモリ）だけ** に置き、再読み込みのときはマネージドログインのセッション（Cookie、1 時間）で入力なしに取り直します。**Amplify のライブラリは使っていません**（ビルド不要の方針と、PKCE のしくみを自分のコードで読めるようにするため。04 章で理由を説明）。
- **Cognito のドメインのプレフィックス** はリージョン内で世界に 1 つなので、学生ごとに `cdk.json` の `cognitoDomainPrefix` を変えてもらいます（03 章）。`aws`・`amazon`・`cognito` を含む名前は使えません。
- リソース名（`serverless-auth-app-*`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使っていない）。
- 2026 年 12 月時点で、この教材で使うサービス（Cognito・API Gateway HTTP API・Lambda の Python 3.12・DynamoDB・CloudFront・WAF）に提供終了の予定は見つかりませんでした。Lambda のランタイムには廃止日があるので、実施前に Lambda のランタイムのページを確認してください。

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

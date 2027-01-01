# 書類の自動読み取りと承認ワークフローを作ろう 〜Textract × Bedrock × Step Functions ではじめる Human-in-the-loop〜

![書類の自動読み取りと承認ワークフローを作ろう](images/cover.svg)

架空の会社「**株式会社ほしまめ工房**」の経費精算システム「**まめ経費**」を題材に、

- 社員が撮影した **領収書・請求書** を、ブラウザから **S3 に直接** アップロードし
- **Amazon Textract**（OCR）と **Amazon Bedrock の Claude**（画像を読める生成 AI）の **2 つの方式で同時に** 読み取り
- 生成 AI の答えを OCR の **信頼度** で裏付け、**経費精算の規程**（期限・上限・事前承認・合計の再計算・二重提出）でチェックし
- 問題のないものは **自動で承認**、明らかに精算できないものは **自動で差し戻し**、**迷うものだけ人が確認する**（Step Functions のコールバック）
- 結果を **Amazon SES** でメールし、だれが・いつ・何をしたかを **監査ログ** に残す

しくみを、AWS 上に一から作ります。

規程は、姉妹教材 [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) の [経費精算手順書（M-01 第 3.0 版）](../manual-qa-assistant/manuals/01-expense-reimbursement.md) と同じです。前の教材が規程を「**答える**」AI だったのに対して、この教材は規程で「**チェックする**」しくみです。AI に全部を任せず、**機械が得意なことは機械に、判断が必要なことは人に** 渡す **Human-in-the-loop** の設計を、手を動かしながら学びます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | 画面が API に「申請したい」と伝え、**署名付き URL（POST ポリシー）** を受け取る | **Amazon API Gateway**（HTTP API）+ **AWS Lambda** + **Amazon DynamoDB** |
| 2 | ブラウザから S3 に **直接** 書類（PNG・JPEG・PDF）をアップロードする | **Amazon S3** |
| 3 | 「書類が置かれた」イベントで、ワークフローを起動する | **Amazon EventBridge** + **AWS Step Functions** |
| 4 | **Textract**（文字・表・信頼度）と **Bedrock の Claude**（項目を JSON で）で **同時に** 読み取る | **Amazon Textract** + **Amazon Bedrock** + Lambda |
| 5 | 信頼度を裏付け、規程のルールと二重提出をチェックして、行き先を決める | Lambda（共通のレイヤー）+ DynamoDB（条件付き書き込み） |
| 6 | 迷うものだけ、確認者の画面で人が判断するのを待つ（**`.waitForTaskToken`**） | **Step Functions**（コールバック）+ API + DynamoDB |
| 7 | 承認 / 差し戻しをメールで知らせ、監査ログを残す | **Amazon SES**（SDK 統合）+ DynamoDB |

## この教材で学べること

- **OCR と IDP（インテリジェント文書処理）** の違いと、書類を「データ」にする方法の選び方
- **Textract の日本語対応と東京リージョンの機能の違い**（使える機能・使えない機能を公式ドキュメントで確かめる習慣）
- **Bedrock の Claude** に画像・PDF を渡し、**ツールの定義で決めた形の JSON** で答えてもらう方法と、**プロンプトインジェクション** への備え
- 生成 AI の答えを OCR で **裏付けて信頼度を決める** 方法と、その限界
- 社内の **規程をルール（コード）にする** 方法と、AWS を使わずに **手元でテストする** 方法
- **二重提出** を DynamoDB の **条件付き書き込み** で見つける方法
- **Human-in-the-loop**：Step Functions の **コールバック（`.waitForTaskToken`）**・タイムアウト・二重に押されても 1 回だけ再開する API
- **SES** でメールを送る方法（SDK 統合・**サンドボックス** と本番アクセス）と、通知の失敗で業務を止めない設計
- **監査ログ** と、書類という **個人情報** の守り方（暗号化・最小の権限・保存期間）
- 2 つの方式を **正しさ・時間・費用** で比べる方法

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 経費精算の手間、OCR と IDP、3 つの方法の比較、Human-in-the-loop と申請の状態 | 30 分 |
| [02 事前準備](docs/02-setup.md) | ツール、AWS の認証、予算アラート、venv、サンプルの書類、Bedrock のモデル、SES のサンドボックス | 45 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | 設定（合言葉・メール）、CDK コード ①〜⑫ を読んでデプロイ、SES の検証、画面から 1 件申請 | 45 分 |
| [04 書類を読み取り、信頼度を見よう](docs/04-read-documents.md) | Parallel・Retry・Catch、Textract のブロック、Claude のツール、信頼度の裏付け | 50 分 |
| [05 規程のルールで検証しよう](docs/05-validate-rules.md) | 規程をルールに、手元でテスト、二重提出の条件付き書き込み、12 件のシナリオ | 60 分 |
| [06 人の確認を組み込もう（コールバックと確認画面）](docs/06-human-review.md) | タスクトークン、二重に押しても 1 回、確認画面で直して判断、時間切れ | 60 分 |
| [07 通知・監査ログと、2 つの方式の比較](docs/07-notify-audit-compare.md) | SES の SDK 統合と失敗の扱い、監査ログ、個人情報の守り方、方式 A と B の比較 | 50 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 確認待ちを終わらせる、スタックの削除と確認、費用のかかり方 | 15 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 認証の追加、プロンプトインジェクション、費用の削減、困ったときの対処 | ― |

## フォルダ構成

```text
document-workflow/
├── README.md                   ← この教材の入り口
├── docs/                       ← 各章の手順書
├── images/                     ← 図・イラスト
├── infra/                      ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts              ← 設定を読み、スタックを組み立てる
│   ├── lib/document-workflow-stack.ts   ← S3・DynamoDB・Lambda・SES・API・EventBridge（①〜⑤・⑩〜⑫）
│   ├── lib/workflow.ts         ← Step Functions のワークフロー（⑥〜⑨、JSONata）
│   └── cdk.json                ← 設定値（送信元のメール・合言葉・確認の待ち時間など）
├── lambda/                     ← Lambda のコード（Python 3.12・標準ライブラリと boto3 だけ）
│   ├── common/python/          ← 共通のレイヤー
│   │   ├── expense_rules.py    ← 経費精算の規程のルール（M-01）
│   │   └── doc_fields.py       ← OCR から項目を取り出す・信頼度の裏付け
│   ├── api/app.py              ← 申請・署名付き URL・確認者の API（SendTaskSuccess）
│   ├── ocr/app.py              ← 方式 A：Textract（AnalyzeDocument）
│   ├── extract/app.py          ← 方式 B：Bedrock の Claude（ツールで JSON）
│   └── validate/app.py         ← 結果をまとめ、ルールと二重提出をチェック
├── web/                        ← 画面（ビルド不要の HTML + JS）
│   ├── index.html              ← 申請者の画面
│   ├── review.html             ← 確認者の画面（書類と読み取り結果を並べる）
│   ├── css/style.css
│   └── js/common.js・apply.js・review.js
└── tools/                      ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt        ← boto3・pillow
    ├── make_samples.py         ← 架空の領収書・請求書・経費精算書を作る（正解つき）
    ├── check_services.py       ← Bedrock・Textract・SES が使えるか確かめる
    ├── submit.py / scenarios.py   ← 1 件申請する・まとめて申請して期待と比べる
    ├── try_rules.py            ← 規程のルールを AWS なしで試す
    ├── show.py / audit.py      ← 読み取り結果・監査ログを見る
    ├── review.py               ← 確認者として承認 / 差し戻しする
    ├── compare.py              ← 方式 A と B を正解と比べる
    └── api_client.py / stack_outputs.py
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材は、**使った分だけ費用がかかるサービス（従量課金）だけ** で作っています。時間単位で課金されるサーバー・データベース・NAT ゲートウェイなどは **作りません**。
> それでも、**S3 に置いた書類や DynamoDB のデータ、ログは、消すまで保存の費用がわずかにかかります**。実習が終わったら、必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中の費用は、ほとんどの場合 **数十円〜数百円程度**（無料利用枠の範囲に収まるものもある）です。
- 費用の中心は、**Textract のページ数**、**Bedrock の入力・出力のトークン数**、**Step Functions の状態遷移の数** です。Lambda・API Gateway・S3・DynamoDB・SES・EventBridge は、実習の量ならごくわずかです。
- **スクリプトで大量に申請しない** でください。Textract と Bedrock は 1 件ごとに費用がかかります（この教材では 1 人あたり 20〜30 件で十分です）。
- 確認待ちで止まっているワークフローは、待っている間の費用はかかりません。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。`tools/compare.py` に単価を渡すと、1 件あたりの費用を見積もれます（07 章）。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **方式の選び方（2026 年 12 月時点で公式ドキュメントを確認）**：
  - **Textract** は 2026 年 11 月から東京リージョンで使えますが、東京で使えるのは `DetectDocumentText`・`AnalyzeDocument`（と非同期版）だけで、**`AnalyzeExpense`・`AnalyzeID`・クエリのカスタムアダプターは東京にありません**。日本語の書類で使えるのは **文字の検出と、表・レイアウト・署名** で、**フォームは英・仏・独・伊・葡・西、クエリと経費分析は英語だけ、手書きも英語だけ** です。そのため、Textract だけでは「合計」「店名」などの項目を取り出せず、**Bedrock の Claude と組み合わせる** 設計にしました。
  - **Bedrock Data Automation** は、書類の入力言語に日本語がなく（英・独・西・仏・伊・葡）、東京リージョンも対象外のため使っていません（01 章の NOTE）。
  - **Amazon Augmented AI（A2I）** は 2026 年 7 月 30 日から新しいお客様には提供されていない（メンテナンスモード）ため、人の確認は **Step Functions のコールバック + 自作の画面** で作っています。
- **Bedrock のモデル**：`jp.anthropic.claude-haiku-5-5`（**日本国内の推論プロファイル**）を `InvokeModel` で呼びます（[社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) と同じモデル）。モデルはサーバーレスのモデルの **初回の呼び出しで自動で使えるようになります** が、Anthropic のモデルはアカウントで初めて使うときに **利用目的の申告** が必要な場合があります。**授業の前に、講師のアカウントと学生のアカウントの両方で `tools/check_services.py` が通ることを確かめてください**。組織の SCP や IAM で Bedrock・Marketplace が制限されていると、`AccessDeniedException` になります。思考モードは `modelAdditionalFields` で **オフ** にしています（モデルが対応していない場合は `{}` にする）。
- **Textract の上限**：東京の同期 API（`AnalyzeDocument`・`DetectDocumentText`）は **既定で 1 秒 1 回（TPS）** です。教室の全員が同じアカウントで `scenarios.py` を実行すると、`Throttled` → Retry（最大 5 回・指数バックオフ）が多発し、時間がかかったり、まれに Textract の枝が失敗（その場合は Bedrock の結果だけで続ける）したりします。**1 人 1 アカウント** が望ましく、共有する場合は時間をずらすか、Service Quotas で引き上げを申請してください。
- **SES**：新しいアカウントは **サンドボックス**（検証したアドレスにだけ送れる・24 時間 200 通）です。自分のアドレスを送信元・申請者・確認者に使うので、**本番アクセスの申請は不要** です。CDK が `EmailIdentity` を作るので、デプロイ後に届く確認のメールのリンクを開くよう案内してください。**すでに SES で検証済みのアドレス** を使うと `cdk deploy` が失敗するので、`createEmailIdentities` を `false` にします。メールの失敗でワークフローは止まりません（監査ログに `NOTIFY_FAILED`）。`senderEmail` を空にすれば、メールなしで実習できます。代わりの方法として SNS のメールの購読を 02・07 章で紹介しています。
- **認証について（学習用の簡略化）**：申請の API は認証なし、確認者の API は **合言葉（`x-reviewer-key` ヘッダー）だけ** で守っています。合言葉は `cdk.json` と Lambda の環境変数に平文で入ります。授業で画面を映すときや、`cdk.json` を配布・提出するときに注意してください（08 章で空に戻すよう案内）。本番の認証は [認証付きのサーバーレス・チームボード](../serverless-auth-app/README.md)（Cognito + JWT オーソライザー）を参照するよう、01・06・09 章で案内しています。
- **読み取りの結果のばらつき**：生成 AI の読み取りは実行のたびに少し変わり、Textract の信頼度も書類の描画（フォント）で変わります。そのため、`scenarios.py` の **期待と違う行き先になる書類が 1〜2 件出ることがあります**（特に手書き・かすれの `03`、PDF の `08`・`09`）。05 章では「なぜそうなったかを `show.py` で説明できれば OK」としています。授業の前に、講師の環境で一度 `scenarios.py` を流しておくと、説明しやすくなります。
- **サンプルの日付**：`make_samples.py` は **実行した日** をもとに日付を決めます（期限内・期限切れ・3 か月超え）。**実習の当日に作り直す** よう案内してください。月の初めの数日は、「期限内」の書類の日付が月の 1 日になります。祝日は 2026〜2027 年分だけを持っています（`expense_rules.py`）。
- **二重提出**：同じファイル（SHA-256 が同じ）を 2 回申請すると、2 回目は自動で差し戻しです。そのため、03・04 章では **練習用のファイル（`00_`）** を使い、05 章の `scenarios.py`（`01`〜`11`）と重ならないようにしています。差し戻し・失敗で終わった申請のキーは解放されるので、出し直せます。
- **確認待ちのタイムアウト**：既定は 120 分（`reviewTimeoutMinutes`）。06 章で `-c reviewTimeoutMinutes=3` で再デプロイして時間切れを体験し、元に戻します。ステートマシンの定義だけが変わります。
- **JSONata と SDK 統合**：ワークフローは JSONata で書き、DynamoDB（状態・トークン・監査ログ）と SES（`sesv2:sendEmail`、IAM は `ses:SendEmail`）は Lambda を使わずに SDK 統合で呼んでいます。基本は [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) の 05・06 章で扱っているので、この教材では詳しく説明していません。
- **画面の開き方**：`web/` は CloudFront に置かず、学生の PC で `python -m http.server 8000` を動かして `http://localhost:8000/` で開きます。API と S3 の CORS は学習用に `*` です。確認画面の書類は、数分だけ使える署名付き URL で表示します。
- **CDK が作る補助の Lambda**：`eventBridgeEnabled` と `autoDeleteObjects` は、CDK のカスタムリソース（Lambda）で実現されています。そのロググループが `cdk destroy` のあとに残ることがあります（08 章）。教材の Lambda のロググループは、保存期間 1 週間・`RemovalPolicy.DESTROY` で明示的に作っています。
- リソース名（`document-workflow-*`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません。S3 のバケット名だけは CDK が自動で付けます。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使っていない）。
- 2026 年 12 月時点で、この教材で使うサービス（Textract の `AnalyzeDocument`・Bedrock の Claude Haiku 5.5・Step Functions・Lambda の Python 3.12・API Gateway HTTP API・DynamoDB・S3・EventBridge・SES・SQS）に、提供終了の予定は見つかりませんでした（A2I の新規受付の停止は上記のとおり）。Lambda のランタイムと Bedrock のモデルには提供終了日があるので、実施前に Lambda のランタイムのページと Bedrock のモデルのライフサイクルのページを確認してください。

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
| [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) | Step Functions × Rekognition × SQS で失敗に強い非同期処理を作る |
| [コンテナで動く Web アプリと CI/CD](../container-cicd/README.md) | ECS on Fargate × CodePipeline でブルー/グリーンデプロイを作る |
| [ライブ配信とリアルタイムチャット](../live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert で配信・チャット・アーカイブを作る |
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

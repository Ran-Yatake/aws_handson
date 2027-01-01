# AI コールセンターを作ろう 〜Amazon Connect × Lex × Contact Lens ではじめるコンタクトセンター入門〜

![AI コールセンターを作ろう](images/cover.svg)

架空の洋食屋「**洋食屋 ほしまめ亭**」の予約窓口を題材に、

- お客様が **ブラウザから電話（ウェブ通話）** または **チャット** で問い合わせると
- **Amazon Connect** の **問い合わせフロー** があいさつと「店からのお知らせ」を伝え
- **Amazon Lex** の **日本語の音声ボット** が「予約の確認」「予約の変更」「営業時間の案内」を **24 時間、自動で** 受け付け（予約は **Lambda** が **DynamoDB** で照会・更新）
- ボットで解決できないとき・お客様が望んだときだけ、**オペレーター** につなぎ、ボットで聞いた **用件と予約番号を「ささやき」で伝え**
- 会話を **Contact Lens** で **文字起こし・感情分析・カテゴリ分け** する

しくみを、AWS 上に一から作ります。

> [!IMPORTANT]
> この教材は **電話番号を使わずに** 実習できます。日本の電話番号（050・0120 など）を Amazon Connect で取得するには、**会社の登記書類などの提出と審査（数週間）** が必要で、学生が授業の中で取得するのは難しいためです。代わりに、管理画面の **「チャットをテスト」** と、ブラウザのマイクで話せる **ウェブ通話（コミュニケーションウィジェット）** を使います（01 章）。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | お客様が、お客様役のページの **ウィジェット** から、ウェブ通話・チャットで問い合わせる（電話番号は任意） | **Amazon Connect**（コミュニケーションウィジェット）+ **Amazon CloudFront** + **Amazon S3** |
| 2 | **問い合わせフロー** が、声と言語を決め、録音・分析を設定し、「店からのお知らせ」入りのあいさつをする | Connect（問い合わせフロー）+ **AWS Lambda** + **Amazon DynamoDB** + **Amazon Polly** |
| 3 | **音声ボット** が用件（インテント）と予約番号・日付・人数（スロット）を聞き、予約を照会・変更する | **Amazon Lex V2**（日本語）+ Lambda + DynamoDB |
| 4 | 必要なときだけ、受付時間を確かめて **オペレーターのキュー** に転送し、用件を **ささやき** で伝える | Connect（キュー・ルーティングプロファイル・**CCP**） |
| 5 | 通話・チャットを **文字起こし** し、**感情** と **カテゴリ（ルール）** を付ける | **Contact Lens**（会話の分析） |
| 6 | 録音・チャットの記録・分析結果・**問い合わせレコード（CTR）** を保存し、フローのログを残す | S3 + **Amazon Data Firehose** + **Amazon CloudWatch Logs** |

## この教材で学べること

- **コンタクトセンターのしくみ**（入口・IVR・ボット・キュー・オペレーター・記録）と、Amazon Connect の **リソースの関係**（インスタンス・フロー・キュー・営業時間・ルーティングプロファイル・ユーザー）
- **日本の電話番号の取得要件** と、電話番号なしで試す方法（チャットをテスト・ウェブ通話・テストとシミュレーション）
- Connect のインスタンス・Lex のボット・問い合わせフローまでを **AWS CDK（L1）で自動で作る** 方法と、**Flow language（フローの JSON）** の読み方
- **Lex V2** の **インテント・スロット・確認プロンプト・フォールバック** と、**Lambda のコードフック**（スロットの検証・DynamoDB の条件付き更新）
- **「ボットを先に、人をあとに」** の設計：24 時間のセルフサービスと、受付時間・キューによる **オペレーターへの引き継ぎ**（問い合わせ属性・ささやき）
- **Contact Lens** の会話の分析（文字起こし・感情・ルールによるカテゴリ）と、**日本語で使える機能・使えない機能**（機密情報のマスキング）
- **問い合わせレコード（CTR）**・録音・フローのログの置き場所と、**録音という個人情報** の守り方
- 生成 AI の **AI エージェント（エージェント型のセルフサービス）** など、Connect の最新の機能との比べ方（09 章）

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | コンタクトセンターのしくみ、IVR とボット、電話番号なしで試す方法、Connect の現状 | 30 分 |
| [02 事前準備](docs/02-setup.md) | ツール、AWS の認証、予算アラート、venv、サービスの確認、インスタンスのエイリアス | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑪ を読んでデプロイ、管理画面に入る、架空の予約データを入れる | 50 分 |
| [04 問い合わせフローを読む・試す](docs/04-contact-flow.md) | フローデザイナーと Flow language、チャットをテスト、お知らせ、受付時間 | 50 分 |
| [05 Lex で音声ボットを作ろう](docs/05-lex-bot.md) | インテントとスロット、コードフックを手元で試す、ウィジェットを作ってウェブ通話で話す | 60 分 |
| [06 オペレーターにつなごう](docs/06-agent.md) | オペレーターを作る、CCP、キューへの転送、問い合わせ属性とささやき、後処理 | 50 分 |
| [07 Contact Lens で会話を分析しよう](docs/07-contact-lens.md) | 文字起こし・感情・カテゴリのルール、CTR とログ、録音という個人情報 | 50 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 電話番号の解放、スタックの削除と確認、費用のかかり方 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 生成 AI のセルフサービス、電話番号、CTR の分析、困ったときの対処 | ― |

## フォルダ構成

```text
ai-contact-center/
├── README.md                   ← この教材の入り口
├── docs/                       ← 各章の手順書
├── images/                     ← 図・イラスト
├── infra/                      ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts              ← 設定を読み、スタックを組み立てる
│   ├── lib/ai-contact-center-stack.ts   ← S3・DynamoDB・Lambda・Connect・キュー・Firehose・CloudFront（①〜⑤・⑧〜⑪）
│   ├── lib/bot.ts              ← Lex V2 のボット・バージョン・エイリアス（⑥〜⑦）
│   ├── lib/flows.ts            ← 問い合わせフロー（Flow language の JSON）（⑨）
│   └── cdk.json                ← 設定値（インスタンスのエイリアス・声・オペレーターの受付時間など）
├── lambda/                     ← Lambda のコード（Python 3.12・標準ライブラリと boto3 だけ）
│   ├── bot_hook/app.py         ← Lex のコードフック（予約の確認・変更、営業時間、引き継ぎの準備）
│   └── notice/app.py           ← フローから呼ぶ（お知らせ入りのあいさつ）
├── web/
│   └── index.html              ← お客様役のページ（ウィジェットを置く。CloudFront で配信）
└── tools/                      ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt        ← boto3
    ├── check_setup.py          ← 使うサービスを呼べるか確かめる
    ├── seed_data.py            ← 架空の予約データ・お知らせを入れる
    ├── show_flow.py            ← デプロイしたフローをブロックの一覧で読む
    ├── try_bot_local.py        ← コードフックを AWS なしで試す
    ├── try_bot.py              ← Lex のボットと文字で話す
    ├── publish_widget.py       ← ウィジェットのコードをお客様役のページに置く
    ├── create_agent.py         ← オペレーター（Connect のユーザー）を作る
    ├── show_contacts.py        ← 問い合わせレコード（CTR）を一覧にする
    ├── show_analysis.py        ← Contact Lens の分析結果を読む
    └── stack_outputs.py        ← スタックの出力を読む共通の部品
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材のリソースは、ほとんどが **使った分だけ費用がかかる（従量課金）** ものです。Connect のインスタンス・Lex のボット・キューなどは、**置いておくだけでは費用はかかりません**。
> ただし、**電話番号は、使っていなくても 1 日ごとに費用がかかります**（09 章の発展課題で取得した場合）。**取得した電話番号は、実習が終わったらすぐに解放** してください。また、S3 に置いた **録音・チャットの記録** は、消すまで保存の費用がかかり、**個人情報** でもあります。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中の費用は、ほとんどの場合 **数十円〜数百円程度** です。
- 費用の中心は、**Connect の利用量**（ウェブ通話・音声の **分数**、チャットの **メッセージ数**）、**Lex のリクエスト数**（音声は文字より高い）です。Contact Lens の会話の分析は、**新しいアカウントの既定の料金プラン（Connect Customer の料金）ではチャネルの料金に含まれます**。古い料金プラン（Customer Basic）のアカウントでは、分析した **分数** ごとに別に費用がかかります（01 章）。
- Lambda・DynamoDB・S3・Firehose・CloudFront・CloudWatch Logs は、実習の量ならごくわずかです。Connect の問い合わせフローの読み上げ（Polly）は、Connect の音声の料金に含まれます。
- **ウェブ通話をつないだまま放置しない** でください（分数で費用がかかります）。終わったら必ず「通話を終了」を押します。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **電話番号を使わない理由（2026 年 12 月時点で AWS の公式ドキュメントを確認）**：日本の番号は、**050（全国）・03 / 06（東京・大阪の市外局番）・0120 / 0800（フリーダイヤル）** のどれも、**AWS サポートへの申請** と、**会社の登記書類（6 か月以内）・代表者の身分証明書・住所の証明書類** の提出が必要です（050 と 03 / 06 は番号の地域に会社の住所があること）。**個人では取得できず**、届くまで **2〜6 週間、長いと 60 日** かかることがあります。そのため、この教材の主ルートは **「チャットをテスト」（管理画面）** と **ウェブ通話（コミュニケーションウィジェット）** にし、電話番号は **任意・講師が用意する** 形にしました（01 章・09 章の課題 1）。講師が番号を用意する場合は、**授業のあとすぐに解放** してください（日額の費用）。
- **名前の変更**：Amazon Connect は、2026 年 4 月 28 日から **Amazon Connect Customer** という名前になりました（Amazon Connect のファミリーの 1 つ）。ドキュメントと管理画面は「Connect Customer」と表示しますが、**API・CloudFormation のリソース名（`AWS::Connect::*`）・CLI（`aws connect`）は変わっていません**。教材の本文では、わかりやすさのため「Amazon Connect」と書いています（01 章の NOTE）。同じころ、料金プランの名前も「Unlimited AI」→ **Connect Customer の料金**（既定）、「個別機能」→ **Customer Basic の料金** に変わりました。
- **AI 機能の名前**：Amazon Q in Connect は、管理画面とドキュメントで **AI エージェント（AI agents）・エージェントアシスト（agent assist）** と表示されるようになっています。**エージェント型のセルフサービス**（Nova Sonic を使う音声の AI エージェント）は 2025 年 11 月に始まり、2026 年 7 月に日本語に対応、**Amazon Connect agentic voice** は東京リージョンでも使えます。この教材では、**決まった手順の業務（予約の照会・変更）を Lex とコードで確実に動かす** ことを学ぶため、生成 AI のセルフサービスは 09 章の発展課題・比較として紹介しています。
- **インスタンスのエイリアス**：`instanceAlias` は **世界で 1 つだけ** の名前（管理画面の URL `https://<エイリアス>.my.connect.aws/`）です。学生ごとに重ならない名前（例：`hoshimame-<学籍番号>`）を決めさせてください（02 章）。すでに使われている名前だと `cdk deploy` が失敗します。また、**新しいアカウントでは、作れるインスタンスの数（Service Quotas）が小さい・作成と削除をくり返すと一時的に作れなくなる** ことがあります。授業の前に、講師のアカウントで一度 `cdk deploy` と `cdk destroy` を試してください。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。特に、手で書いた **問い合わせフローの JSON（`lib/flows.ts`）** は、デプロイのときに Connect が検査し、間違いがあると `InvalidContactFlowException`（問題のブロックの一覧つき）で失敗します。その場合はエラーのメッセージのブロック名を見て直すか、`npx cdk deploy --no-rollback` でインスタンスを残したまま、管理画面のフローデザイナーで同じブロックを置いたフローを作り、**フローを書き出す**（Export flow）で JSON を見比べてください（09 章のトラブルシューティング）。
- **Lex のビルドとバージョン**：`autoBuildBotLocales` でデプロイのときにボットをビルドするので、初回のデプロイは数分長くかかります。ボットの定義を変えると、定義のハッシュから **新しいバージョン** ができ、エイリアス `live` が切り替わります（05 章）。Connect とボットの関連付け（`CfnIntegrationAssociation`）をすると、Connect がボットのエイリアスにリソースポリシーを自動で付けます。
- **音声の実習**：ウェブ通話で、お客様役とオペレーター役を **同じ PC で** 行うと、スピーカーの音をマイクが拾ってハウリングや二重の認識が起きます。**ヘッドセット（イヤホンマイク）を使う** か、**2 人 1 組**（1 人がお客様役、もう 1 人がオペレーター役）にすると安定します。日本語の数字の聞き取り（「せんにさん」と「いちぜろぜろさん」など）は、ボットが聞き間違えることがあります。聞き取れないときは、チャットで同じ流れを確かめるよう案内してください（05 章）。
- **Contact Lens と日本語**：日本語は、通話のあとの分析・リアルタイムの分析・チャットの分析・感情・要約・ルールに対応していますが、**機密情報のマスキング（Redaction）は対象外** です。そのため、フローではマスキングをオフにし、**実習では実在の名前・電話番号・カード番号などを話さない・書かない** よう指導してください（07 章）。分析の対象は、この教材の設定では **オペレーターとの会話の部分**（録音した部分）です。
- **学習用の簡略化**：ウィジェットは **JWT による認証なし** で作り、お客様役のページは CloudFront で公開しています（URL を知っていればだれでもウェブ通話・チャットをかけられる）。授業が終わったら必ず削除してください（08 章）。本番では、ウィジェットの **セキュリティ（JWT）** を有効にし、ログインした人だけが問い合わせできるようにします（05 章の WARNING）。
- **CDK が作る補助の Lambda**：`autoDeleteObjects` と `BucketDeployment` は、CDK のカスタムリソース（Lambda）で実現されています。そのロググループが `cdk destroy` のあとに残ることがあります（08 章）。教材の Lambda・フロー・Lex のロググループは、保存期間 1 週間・`RemovalPolicy.DESTROY` で明示的に作っています。
- リソース名（`ai-contact-center-*`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません（インスタンスのエイリアスは、さらに世界で 1 つだけ）。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使っていない）。
- 2026 年 12 月時点で、この教材で使うサービス（Connect・Lex V2 の日本語・Contact Lens の日本語・Polly の日本語のニューラル音声 Kazuha・Lambda の Python 3.12・DynamoDB・S3・Firehose・CloudFront）に、提供終了の予定は見つかりませんでした（Connect の名前の変更は上記のとおり）。Lambda のランタイムには提供終了日があるので、実施前に Lambda のランタイムのページを確認してください。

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
| [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) | Textract × Bedrock × Step Functions で読み取りと人の確認を作る |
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

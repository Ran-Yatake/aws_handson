# セキュリティ監視と自動対処 〜検知 → 通知 → 自動修復を体験する〜

![セキュリティ監視と自動対処](images/cover.svg)

> [!CAUTION]
> この教材は、**アカウント全体のセキュリティサービス**（GuardDuty・AWS Config・Security Hub）を有効にしたり、**わざと設定ミスを作ったり** します。**必ず自分専用の学習用の AWS アカウントで実習してください**。**会社や学校の共用のアカウント・AWS Organizations の組織の配下のアカウント・本番の環境では、絶対に実行しないでください**。組織でセキュリティサービスを一括管理している場合、この教材のデプロイや後片付けが **組織の設定とぶつかり、ほかの人の監視を止めてしまう** おそれがあります。

## 概要

架空の小さな出版社「**株式会社ハコニワ書房**」を題材に、あなたはその **情報システム担当** になります。小さな会社なので、セキュリティの専任はいません。夜中にだれも見ていなくても、

- **AWS Config** で「だれでも SSH できるセキュリティグループ」「公開されかねない S3 バケット」などの **設定ミス** を見つけ
- **Amazon GuardDuty** で **脅威**（不審な通信・漏れた鍵の利用など）を見つけ、**CloudTrail** の記録から **危険な操作**（アクセスキーの作成・監視の停止・ルートユーザーのサインイン）を見つけ
- **Amazon EventBridge** で、種類と **深刻度** によって行き先を振り分け
- 直し方が決まっているものは **Lambda で自動修復**（安全装置・DRY_RUN・冪等性つき）し
- 影響が大きいもの（**EC2 の隔離**）は、**Step Functions** で **人の承認を待ってから** 実行し
- すべての結果を **監査ログ**（DynamoDB・CloudWatch Logs）に残し、**メール**（SNS）で知らせる

しくみを、AWS 上に作ります。**Security Hub** で検出結果を 1 か所に集める方法と、インシデント対応の **手順書（プレイブック）** と **事後報告** の書き方も学びます。

この教材は **防御（検知と対処）** の教材です。攻撃の方法は扱いません。「わざと設定ミスを作る」操作は、**教材のスタックが作った練習用のリソースの設定をゆるめるだけ** で、公開するデータは置きません。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | 練習用のリソース（SG・S3・IAM ユーザー・ダミー EC2）の設定の変更を記録し、ルールで評価する | **AWS Config**（レコーダー・マネージドルール 4 つ） |
| 2 | 脅威を検知する（サンプルと模擬の検出結果で練習） | **Amazon GuardDuty** |
| 3 | 危険な API の呼び出しを、CloudTrail のイベント履歴から受け取る（IAM などは us-east-1 から転送） | **AWS CloudTrail**（管理イベント）+ **Amazon EventBridge** |
| 4 | Config・GuardDuty の検出結果を 1 か所に集める | **AWS Security Hub CSPM** |
| 5 | イベントの種類と深刻度で、自動修復・通知・承認フローに振り分ける | **Amazon EventBridge**（ルール 6 つ + 転送ルール 2 つ） |
| 6 | 決まった直し方で自動修復する（教材のタグ付きだけ・DRY_RUN で止められる） | **AWS Lambda**（Python 3.12） |
| 7 | 人が承認ページで「承認」を押してから、EC2 を隔離用の SG に付け替える | **AWS Step Functions**（タスクトークン）+ **Lambda 関数 URL** |
| 8 | 結果を記録し、メールで知らせる | **Amazon DynamoDB** + **CloudWatch Logs** + **Amazon SNS** |
| 9 | 全部を 1 つのコマンドで作り、消す | **AWS CDK**（TypeScript） |

## この教材で学べること

- セキュリティの監視の **3 段**（**検知 → 通知 → 対処**）と、**責任共有モデル** の中での利用者の役割
- **AWS Config** のレコーダー・マネージドルール・評価の範囲（タグ）、記録する範囲を絞って **費用を抑える** 方法
- **GuardDuty** の検出結果の読み方（種類・深刻度・対象）と、**サンプルの検出結果** での練習のしかた
- **CloudTrail の管理イベント** を EventBridge で受け取る方法と、**グローバルなサービス（IAM）のイベントが us-east-1 に届く** こと
- **Security Hub CSPM** と、新しい **Security Hub** の違い（執筆時点）
- 自動修復の **安全装置**（対象を絞るタグ・IAM での二重の制限・**DRY_RUN**・**冪等性**・重複の排除）
- **自動化してよいもの・人が判断すべきもの** の見分け方と、**Step Functions のタスクトークン** による承認フロー
- **隔離**（止めない・消さない・通信だけ止める）の考え方と、**インシデント対応の手順書・事後報告** の書き方
- 既に有効なサービスと **ぶつからない** デプロイの考え方（preflight）

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 検知・通知・対処の 3 段、責任共有モデル、自動化してよいもの、使うサービス（Security Hub CSPM と新しい Security Hub） | 40 分 |
| [02 事前準備](docs/02-setup.md) | 学習用アカウント、予算アラート、venv、**preflight.py**（すでに有効なサービスの確認）、メールの設定 | 40 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑯ を読んでデプロイ、メールの購読の確認、ダミー EC2 を止める | 60 分 |
| [04 設定ミスを検知しよう（AWS Config）](docs/04-detect-config.md) | レコーダーとルール、break.py で設定ミスを作る、評価の結果を読む（まずは DRY_RUN） | 50 分 |
| [05 自動で直そう（Lambda）](docs/05-auto-remediation.md) | 安全装置・DRY_RUN・冪等性、自動修復を有効にする、監査ログを読む | 60 分 |
| [06 脅威と危険な操作を検知しよう](docs/06-detect-threats.md) | GuardDuty のサンプル、深刻度の振り分け、CloudTrail の危険な操作、us-east-1 からの転送、Security Hub | 60 分 |
| [07 人が承認して対処しよう（Step Functions）](docs/07-approval-flow.md) | 承認フロー、隔離、手順書（プレイブック）と事後報告を書く | 70 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 練習の残りの片付け、スタックの削除、GuardDuty・Config・Security Hub の扱い、費用の確認 | 30 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 自動化ルール、委任管理者、Slack への通知、Detective、IAM Access Analyzer、抑制ルール、困ったときの対処 | ― |

## フォルダ構成

```text
security-auto-remediation/
├── README.md                      ← この教材の入り口
├── docs/                          ← 各章の手順書
├── images/                        ← 図・イラスト
├── templates/
│   ├── playbook.md                ← インシデント対応手順書（プレイブック）のテンプレート
│   └── post-incident-report.md    ← 事後報告のテンプレート
├── infra/                         ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts                 ← 設定を読み、2 つのスタックを組み立てる
│   ├── lib/security-auto-remediation-stack.ts ← 本体（東京）：Config・GuardDuty・Lambda・Step Functions など（①〜⑮）
│   ├── lib/global-events-stack.ts ← us-east-1 から東京へイベントを転送する（⑯）
│   └── cdk.json                   ← 設定値（通知先のメール・有効にするサービス・DRY_RUN）
├── lambda/                        ← Lambda のコード（Python 3.12・1 つの zip にまとめる）
│   ├── shared/common.py           ← 監査ログ・通知・タグの確認・重複チェック
│   ├── notify/app.py              ← 危険な操作・脅威を深刻度で振り分けて通知する（⑩）
│   ├── remediate/app.py           ← Config の違反を自動で直す（⑪）
│   └── incident/                  ← 承認フローの部品（⑫）
│       ├── check_target.py        ← 対象が教材のダミー EC2 か確かめる
│       ├── request_approval.py    ← 承認のメールを送り、タスクトークンで待つ
│       ├── approval_page.py       ← 承認ページ（Lambda 関数 URL）
│       ├── isolate.py             ← 隔離用の SG に付け替える
│       └── record_outcome.py      ← 結果を記録して知らせる
└── tools/                         ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt           ← boto3
    ├── preflight.py               ← すでに有効なサービスを調べ、CDK の設定の推奨値を出す
    ├── break.py                   ← わざと設定ミスを作る（教材のリソースだけ）
    ├── sample_findings.py         ← GuardDuty のサンプル・模擬の検出結果を作る
    ├── status.py                  ← 検出と修復の様子を表で見る
    ├── audit.py                   ← 監査ログを見る
    ├── dummy_ec2.py               ← ダミー EC2 を止める・動かす
    ├── cleanup.py                 ← 練習の残り（鍵・SG・隔離）を片付ける
    └── stack_outputs.py           ← スタックの出力を読む共通の部品
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材は、**アカウント全体にかかわるセキュリティサービス** を有効にします。**GuardDuty** は分析したログの量に、**AWS Config** は記録した構成の変更とルールの評価の回数に、**Security Hub CSPM** はチェックと取り込んだ検出結果の数に応じて、**有効にしている間ずっと** 費用がかかります。初めて有効にするときは **30 日間の無料トライアル** の対象になることがありますが（執筆時点）、**トライアルが終わると自動で有料になります**。また、ダミーの **EC2（t4g.nano）は、動かしている時間** と、止めていても **EBS（8 GB）の容量** に費用がかかります。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習の全体（03〜07 章を 1〜2 日で行う）で、費用は **数十円〜数百円程度** が目安です（無料トライアルや無料利用枠の状況で変わります）。
- 費用を抑えるため、次のようにしています。
  - **Config** は、記録するリソースを **3 種類**（SG・S3 バケット・IAM ユーザー）に絞り、ルールの評価も **教材のタグ付きのリソース** に絞っています。
  - **GuardDuty** は、追加の **保護プラン**（S3・EKS・RDS・Lambda・ランタイムモニタリング・マルウェアの検査）を無効にし、基本の検知だけにしています。
  - **Security Hub CSPM** は、**セキュリティ標準（たくさんのチェック）を自動では有効にしません**。
  - **ダミー EC2** はパブリック IP・NAT ゲートウェイなしで、**デプロイしたらすぐに止めておけます**（07 章の隔離は止めたままでも試せます）。
- Lambda・Step Functions・EventBridge・DynamoDB（オンデマンド）・SNS・CloudWatch Logs は、実習の量なら **数円〜数十円程度** です。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **必ず 1 人 1 つの学習用アカウントで**：GuardDuty・Config のレコーダー・Security Hub は **アカウント（リージョン）に 1 つ** のものです。共用のアカウントでは、2 人目のデプロイが失敗するか、1 人目の監視を後片付けで止めてしまいます。リソース名（`security-auto-remediation-*`）も固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** です。**Organizations の配下のアカウント**（委任管理者が GuardDuty・Security Hub・Config を一括で有効にしている）では、CDK での有効化が失敗するか、組織の設定と食い違います。README 冒頭の CAUTION と 02 章の preflight を必ず守らせてください。
- **enable〜 の 3 つのフラグ**：`enableGuardDuty` / `enableConfigRecorder` / `enableSecurityHub` は既定で `true` です。**すでに有効なアカウントで true のままデプロイすると失敗** します（GuardDuty は 1 リージョンに 1 ディテクター、Config のレコーダーも 1 つ、Security Hub も 1 つ）。`tools/preflight.py` が推奨値を出すので、それを `cdk.json` に書かせてください。**false のときは、`cdk destroy` でもそのサービスは止まりません**（08 章で扱いを説明）。逆に、**true で作ったあとに false に変えて再デプロイすると、そのサービスが削除（無効化）されます**。preflight は、スタックの出力（`ManagedGuardDuty` など）を見て、教材が作ったものは true を勧めるようにしています。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。Lambda のロジック（安全装置・DRY_RUN・冪等性・承認ページ・隔離）は、boto3 をまねた部品で動きを確かめています。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - GuardDuty の `features`（保護プランを DISABLED にする指定）が、そのアカウントの状態で受け付けられるか
  - Config の `restricted-ssh` などのルールを **タグで範囲を限定** したとき、break.py の変更から NON_COMPLIANT のイベントが届くまでの時間（数分〜十数分のことがあります）
  - IAM（`CreateAccessKey`）とルートのサインインのイベントが、us-east-1 の転送ルール経由で東京に届くか（06 章）
  - Lambda 関数 URL（認証なし）が、アカウントの設定（組織の SCP など）で禁止されていないか
  - GuardDuty のサンプル検出結果（`create-sample-findings`）が EventBridge に届くか、届くまでの時間
- **Security Hub について（執筆時点の情報）**：2025 年に、これまでの Security Hub は **Security Hub CSPM** という名前になり、新しい **Security Hub**（検出結果を OCSF 形式でまとめ、露出（exposure）の分析などを行う）が登場しました。2 つは併用できます。この教材は、CloudFormation の `AWS::SecurityHub::Hub`（**CSPM 側**）を、標準なしで有効にしています。新しい Security Hub は 01 章で紹介し、09 章で発展として扱います。画面やメニューの名前は変わりやすいので、授業の前に公式ドキュメントで確かめてください。
- **Slack への通知**：AWS Chatbot は **Amazon Q Developer in chat applications** という名前に変わっています。この教材ではメール（SNS）だけを使い、Slack は 09 章で紹介だけしています。
- **承認ページの注意（学習用の簡略化）**：承認ページは **認証なしの Lambda 関数 URL** で、リンクには推測しにくい承認 ID だけを入れ、タスクトークンはメールに載せていません。さらに **GET では何も実行せず、確認ページで POST したときだけ承認** します（メールのセキュリティ製品がリンクを自動で開いて承認してしまう事故を防ぐため）。それでも、リンクを知っている人ならだれでも承認できるので、本番では **Cognito や IAM Identity Center の認証** を付けるか、**Slack などの認証済みのツール** から承認する形にします（07 章の WARNING）。
- **ダミー EC2**：t4g.nano（Graviton）・Amazon Linux 2023・パブリック IP なし・SSM なし・isolated サブネット（NAT・IGW なし）です。何もしないインスタンスなので、**03 章のデプロイ直後に `dummy_ec2.py stop` で止めさせてください**。隔離（SG の付け替え）は、止めたままでも実行できます。`createDummyInstance=false` にすると作りません（その場合、07 章は模擬の検出結果が「対象外」で終わる流れだけを体験します）。
- **模擬の検出結果**：`sample_findings.py mock-ec2` は、source を `hakoniwa.security-drill` にして EventBridge に送ります（`aws.` で始まる source は PutEvents で使えません）。detail-type と detail の形は GuardDuty の検出結果に合わせているので、ルールと Lambda は本物と同じ道を通ります。メールの件名には `[DRILL]`、本文には【訓練】が付きます。
- **SNS の件名**：SNS のメールの件名は **ASCII 文字だけ・100 文字未満** という決まりがあるため、件名は英語、本文を日本語にしています。
- **後片付けで通知が来ることがある**：`cdk destroy` は GuardDuty のディテクターや Config のレコーダーを削除するので、削除の途中で「監視の停止」の通知が届くことがあります（ルールが消える前に届いた場合）。08 章で説明しています。
- **IAM ユーザーが消せない**：break.py で作ったアクセスキー・インラインポリシーが残っていると、`cdk destroy` が `DELETE_FAILED` になります。08 章で、先に `cleanup.py --yes` を実行させてください。
- **CDK のブートストラップ**：`forwardGlobalEvents=true`（既定）のときは us-east-1 にもスタックを作るので、**東京と us-east-1 の両方** のブートストラップが必要です（02 章の `npx cdk bootstrap` は、cdk.json のアプリの環境をまとめてブートストラップします）。
- **CDK が作る補助の Lambda**：S3 の `autoDeleteObjects` は CDK のカスタムリソース（Lambda）で実現されていて、そのロググループが `cdk destroy` のあとに残ることがあります（08 章）。教材で作ったロググループは、保存期間 1 週間・`RemovalPolicy.DESTROY` で明示的に作っています（`logRetention` は使っていません）。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使わず、AZ は `cdk.json` で名前を指定。AMI は SSM パラメータをデプロイ時に解決）。
- 2026 年 12 月時点で、この教材で使うサービス（Config・GuardDuty・Security Hub CSPM・CloudTrail・EventBridge・Lambda・Step Functions・DynamoDB・SNS・EC2）に、提供終了の予定は見つかりませんでした（Security Hub の名前の変更、AWS Chatbot の名前の変更は上記のとおり）。Lambda のランタイムには提供終了日があるので、実施前に Lambda のランタイムのページを確認してください。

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
| [AI コールセンター](../ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens で予約窓口を自動化する |
| [わざと壊して学ぶ 障害訓練](../chaos-drill/README.md) | ECS × Application Signals × AWS FIS で、障害に気づき・突き止め・強くする |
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
| セキュリティ監視と自動対処（この教材） | Config × GuardDuty × EventBridge × Step Functions で、検知・通知・自動修復を作る |

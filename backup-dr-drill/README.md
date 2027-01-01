# バックアップと災害復旧（DR）訓練 〜AWS Backup × クロスリージョン × Route 53 フェイルオーバーで東京が止まっても戻せる仕組みを作る〜

![バックアップと災害復旧（DR）訓練](images/cover.svg)

> [!CAUTION]
> この教材は、**わざとデータを消す・壊す操作**（`tools/break.py`）と、**東京の API を止める操作**（`tools/failover.py`）をします。対象は教材のスタックが作ったリソースだけに絞っていますが、**必ず自分専用の学習用の AWS アカウントで実習してください**。**会社や学校の共用のアカウント・本番の環境では、絶対に実行しないでください**。

## 概要

架空の小さな予約サービスの会社「**株式会社ミナモ予約**」を題材に、あなたはその **インフラ担当** になります。お店（整体・美容室・料理教室）の予約を受け付ける API とサイトを、東京リージョンで動かしています。ある日、社長からこう聞かれました。

> 「もし予約のデータを全部消してしまったら、何分前の状態に戻せるの？　東京のデータセンターが止まったら、何分で再開できるの？」

この問いに **数字で答えられる** ようになるために、

- **RPO・RTO** を決め、**DR の 4 つの戦略**（バックアップ&リストア・パイロットライト・ウォームスタンバイ・マルチサイト）から選び
- **AWS Backup**（プラン・ボールト・**大阪へのクロスリージョンコピー**）と **DynamoDB の PITR**、**S3 のバージョニングとクロスリージョンレプリケーション** でデータを守り
- **誤削除・データ破損** の訓練をして、**別の名前のテーブルに戻し → 検証し → 書き戻す**
- **大阪（ap-northeast-3）** にコピーしたバックアップから、待機していた API を動かし
- **Route 53 のヘルスチェックとフェイルオーバールーティング** で、東京の擬似障害から大阪への切り替えを観察し、**RTO・RPO を計測** して **手順書（ランブック）と訓練記録** を書く

ところまでを体験します。「バックアップがある」ではなく、「**戻せることを確かめてある**」状態を目指します。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | お客さん役（ブラウザ・tools/）が予約 API を呼び、予約をテーブルに保存する | **Amazon API Gateway** + **AWS Lambda**（Python 3.12）+ **Amazon DynamoDB** |
| 2 | 予約サイト（1 枚の HTML）を S3 に置き、版（バージョン）を残し、大阪へ複製する | **Amazon S3**（バージョニング・クロスリージョンレプリケーション） |
| 3 | 予約のテーブルを、秒単位で過去に戻せるようにする | **DynamoDB のポイントインタイムリカバリ（PITR）** |
| 4 | 毎日・今すぐのバックアップを取り、**大阪のボールトへコピー** する | **AWS Backup**（バックアッププラン・ボールト・コピー） |
| 5 | 大阪で、コピーからテーブルを作り、待機していた API を動かす | **AWS Backup**（リストア）+ API Gateway + Lambda（大阪） |
| 6 | 東京の API の健康を見張り、不健全なら DNS の答えを大阪に切り替える | **Amazon Route 53**（ヘルスチェック・フェイルオーバールーティング・プライベートホストゾーン） |
| 7 | 擬似障害のスイッチを切り替える | **AWS Systems Manager Parameter Store** |
| 8 | 全部を 1 つのコマンドで作り、消す（東京・大阪の 2 リージョン） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **RPO（目標復旧時点）と RTO（目標復旧時間）** の意味と、業務の要求から決める考え方
- DR の **4 つの戦略** の違い（費用・複雑さ・RPO・RTO）と、選び方
- **レプリケーションとバックアップの違い**（レプリケーションは誤削除・破損もそのまま運ぶ）
- **AWS Backup** のバックアッププラン・ボールト・リカバリーポイント・ライフサイクル・**クロスリージョンコピー**、**Vault Lock** の考え方（と、なぜ教材では使わないか）
- **DynamoDB の PITR と AWS Backup** の比較、**グローバルテーブル** との違い
- **S3 のバージョニング**（削除マーカー・古いバージョン）と **クロスリージョンレプリケーション**（削除マーカーの扱い）
- 「**別名に戻して、検証してから、書き戻す**」という安全なリストアの手順と、**リストアテスト** の大切さ
- **Route 53 のヘルスチェックとフェイルオーバールーティング**、DNS の TTL、**独自ドメインなしで観察する方法**
- DR 訓練の進め方（**RTO の計測・フェイルバック・振り返り**）と、**手順書（ランブック）** の書き方

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | RPO・RTO、DR の 4 つの戦略、レプリケーションとバックアップ、完成する構成 | 40 分 |
| [02 事前準備](docs/02-setup.md) | 学習用アカウント、予算アラート、venv、preflight.py、**東京と大阪のブートストラップ** | 40 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑮ を読んで 2 つのスタックをデプロイ、データの投入、サイトを開く | 60 分 |
| [04 バックアップを取ろう](docs/04-backup.md) | AWS Backup のしくみ、今すぐのバックアップ、大阪へのコピー、PITR・S3 の確認、Vault Lock | 50 分 |
| [05 誤削除から戻そう](docs/05-restore.md) | 誤削除・破損の訓練、PITR と AWS Backup で別名に戻す、検証、書き戻し、S3 の削除・上書き | 70 分 |
| [06 大阪へ戻そう](docs/06-cross-region.md) | 大阪のコピーからリストア、待機中の API を動かす、グローバルテーブルとの比較 | 50 分 |
| [07 切り替え訓練をしよう](docs/07-failover-drill.md) | Route 53 のしくみ ⑯〜⑳ を追加、擬似障害、RTO の計測、フェイルバック、振り返り | 90 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | リカバリーポイントの削除、リストアしたテーブル、スタックの削除、2 つのリージョンの確認 | 40 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | Backup Audit Manager、論理エアギャップボールト、Elastic Disaster Recovery、Resilience Hub、組織のバックアップポリシー、困ったときの対処 | ― |

## フォルダ構成

```text
backup-dr-drill/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書
├── images/                       ← 図・イラスト
├── templates/
│   ├── runbook.md                ← DR 手順書（ランブック）のテンプレート
│   └── drill-record.md           ← DR 訓練の記録のテンプレート
├── infra/                        ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts                ← 設定を読み、スタックを組み立てる（大阪 → 東京 → 切り替えの順）
│   ├── lib/primary-stack.ts      ← 東京：テーブル・バケット・スイッチ・API・AWS Backup（①〜⑩）
│   ├── lib/dr-stack.ts           ← 大阪：ボールト・レプリカのバケット・待機中の API（⑪〜⑮）
│   ├── lib/dns-stack.ts          ← 切り替えのしくみ：ヘルスチェック・フェイルオーバー・DNS の確認役（⑯〜⑳）
│   ├── lib/reservation-api.ts    ← 予約 API の部品（東京・大阪で共通）
│   └── cdk.json                  ← 設定値（リージョン・保持日数・07 章のホスト名）
├── lambda/
│   ├── api/app.py                ← 予約 API（/health・/reservations）
│   └── dns_probe/app.py          ← DNS の確認役（VPC の中で名前を引く）
├── site/index.html               ← 予約サイト（1 枚の HTML。S3 に置く）
└── tools/                        ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt          ← boto3
    ├── preflight.py              ← デプロイ前の確認（大阪・AWS Backup の設定・ブートストラップ）
    ├── seed.py                   ← 架空の予約データとサイトを入れ、ベースラインを記録
    ├── site.py                   ← サイトを開く URL（署名付き URL）を作る
    ├── break.py                  ← 誤削除・データ破損を起こす（教材のリソースだけ）
    ├── backup_now.py             ← 今すぐバックアップ・大阪へコピー・一覧
    ├── restore.py                ← PITR・AWS Backup から別名に戻す・大阪に戻す・書き戻す・S3 を戻す
    ├── verify.py                 ← 件数・チェックサムでベースラインと比べる
    ├── failover.py               ← 東京の擬似障害・切り替えの様子
    ├── rto_timer.py              ← 訓練の時間を計り、RTO・RPO を記録する
    ├── cleanup.py                ← リカバリーポイント・リストアしたテーブルを片付ける
    └── common.py                 ← スタックの出力・安全装置・記録の共通部品
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材のリソースの多くは **使った分だけ** の費用ですが、**残しておくだけで費用がかかり続けるもの** があります。**AWS Backup のリカバリーポイント**（保存した容量・日数）、**大阪へのコピーのデータ転送**、**Route 53 のヘルスチェック**（月単位の料金）と **ホストゾーン**（月単位の料金）、**DynamoDB の PITR**（テーブルの大きさ）、**S3 の古いバージョン** です。さらに、**ヘルスチェックは 30 秒ごとに 3 か所から東京の API を呼び続ける** ので、置いたままにすると Lambda と API Gateway の呼び出しも増え続けます。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習の全体（03〜07 章を 1〜2 日で行う）で、費用は **数十円〜数百円程度** が目安です（無料利用枠の状況で変わります）。
- 費用を抑えるため、次のようにしています。
  - バックアップは **3 日**（今すぐのバックアップは **2 日**）で自動で消えるようにしています。データも数百件だけです。
  - **Route 53 のしくみ（ヘルスチェック・ホストゾーン）は 07 章でだけ作ります**。ヘルスチェックは見張る場所を **最小の 3 か所** にしています。
  - 大阪は **パイロットライト**（API とボールトだけ待機。テーブルは必要なときにリストア）で、待機中の費用はほとんどかかりません。
  - **NAT ゲートウェイは作りません**（07 章の VPC は、インターネットにつながらないサブネットだけ）。
  - **Aurora（RDS）は使いません**（理由は 01 章。09 章の発展課題で扱います）。
- **リージョン間のデータ転送**（S3 のレプリケーション・バックアップのコピー）は、転送した量で費用がかかります。教材のデータはごく小さいので、ごくわずかです。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 アカウント 1 セット**：リソース名（`backup-dr-drill-*`、IAM ロールはリージョン名付き）が固定なので、**1 つのアカウントに 1 人 1 セット**（東京と大阪の組）です。共用のアカウントでは、2 人目のデプロイが名前の重複で失敗します。
- **2 つのリージョン + 07 章で 3 つ目のスタック**：`BackupDrDrillDrStack`（大阪）→ `BackupDrDrillPrimaryStack`（東京）の順にデプロイします（`addStackDependency` で順番だけを決め、値の受け渡し＝クロスリージョン参照はしていません）。東京は大阪のボールト・レプリカのバケットを **決まった名前**（`backup-dr-drill-osaka-vault`、`backup-dr-drill-site-<アカウント>-ap-northeast-3`）で指しています。07 章の `BackupDrDrillDnsStack`（大阪）は、学生が `cdk.json` に **2 つの API のホスト名** を書いたときだけアプリに現れます（`fromLookup` は使っていません）。**ホスト名を消してから `cdk destroy --all` すると、DNS のスタックが残ります**（08 章で注意）。
- **ブートストラップは東京と大阪の両方**：02 章の `npx cdk bootstrap` は、アプリの環境をまとめてブートストラップします。認証情報があれば `CDK_DEFAULT_ACCOUNT` が入ります。
- **Route 53 の体験方法の判断（独自ドメインなし）**：フェイルオーバーのレコードは、**プライベートホストゾーン `minamo-drill.internal`**（`.internal` は ICANN が私的な利用のために予約した名前）に置き、**大阪の VPC の中の Lambda（DNS の確認役）** に名前を引かせて「いまどちらを指しているか」を観察します。ヘルスチェックは公開されている東京の API（execute-api）の `/prod/health` を見ます（プライベートホストゾーンのレコードにも、公開のエンドポイントのヘルスチェックは付けられます）。検討した他の案と、選ばなかった理由：
  - **パブリックホストゾーン + TestDNSAnswer API**：独自ドメインなしでも Route 53 の答えを確かめられますが、**自分が管理していないドメイン名でホストゾーンを作ることになる**（公式ドキュメントは管理権限のあるドメインで作るよう求めています）ため避けました。ドメインを持っている人向けの手順は 09 章に書きました。
  - **CloudFront のオリジンフェイルオーバー**：独自ドメインは不要ですが、**GET・HEAD・OPTIONS だけ** が切り替わり、POST（予約の作成）は切り替わりません。また、1 回ごとのリクエストで切り替える仕組みで「DR の宣言・切り替え・戻し」を練習しにくいため、09 章の発展課題（静的サイト向け）にしました。
- **DB の選択（DynamoDB + S3。Aurora は任意課題）**：Aurora Serverless v2 は、VPC・サブネット・最小容量の時間課金（執筆時点では 0 ACU までの自動一時停止にも対応）・スナップショットの容量があり、2 リージョンで 1〜2 日動かすと **費用と構築時間が大きく増えます**。また、PITR・AWS Backup・クロスリージョンコピーという学びの中心は DynamoDB でも同じ形で体験できるため、基本は DynamoDB + S3 にし、Aurora（クロスリージョンのスナップショットコピー・Aurora Global Database）は 09 章の発展課題にしました。
- **AWS Backup の「DynamoDB の高度な機能」**：DynamoDB のバックアップを大阪へコピーするには、AWS Backup の **DynamoDB の高度な機能（advanced features）** が有効である必要があります。2021 年 11 月以降に AWS Backup を使い始めたアカウントでは既定で有効ですが（執筆時点の公式ドキュメント）、古いアカウントでは無効のことがあります。`preflight.py` が確かめ、無効なら 02 章の手順で有効にします。**有効にする前に取ったバックアップはコピーできません**。
- **Vault Lock は使わない**：ボールトに Vault Lock（特に **コンプライアンスモード**）を設定すると、猶予期間のあとは **ルートユーザーでもロックを外せず、保持期間が終わるまでリカバリーポイントもボールトも消せません**。教材では一切設定せず、04 章で概念だけを説明しています。学生が自分で試さないよう指導してください。
- **cdk destroy が失敗する一番の原因**：ボールトに **リカバリーポイントが残っている** と、ボールトを削除できず `DELETE_FAILED` になります。08 章で、**先に `cleanup.py --yes`** を実行させてください（リカバリーポイントの削除は非同期で、数十秒〜数分かかります）。毎日 3:00 のバックアップがデプロイ中に新しく作られることもあります。`restore.py` で作ったテーブルも CloudFormation の外なので、`cleanup.py` で消します。
- **擬似障害について**：本物のリージョン障害は起こせません。東京の Lambda が SSM パラメータ `/backup-dr-drill/maintenance-mode` を 5 秒ごとに読み、`on` なら 503 を返すことで「止まった」ように見せています。本物の障害では、**東京のコンソールや API 自体が使いにくい** ことがある点を、07 章の振り返りで議論させてください。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。Lambda（予約 API・DNS の確認役）は、boto3 をまねた部品でロジックを確かめています。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - S3 のレプリケーションの設定（L2 の `replicationRules` で、名前で指した大阪のバケットへ）がデプロイで受け付けられ、オブジェクトが大阪に届くか
  - `restore.py` の AWS Backup からのリストア（`get_recovery_point_restore_metadata` で得たメタデータに `targetTableName` を足す方法）が、東京・大阪の両方で通るか。かかる時間
  - Route 53 のヘルスチェックが、API Gateway の `/prod/health` を HTTPS（SNI）で正しく判定するか。不健全になるまでの時間と、プライベートホストゾーンの答えが大阪に変わるまでの時間
  - DNS の確認役（VPC の中の Lambda）で、`gethostbyname_ex` が CNAME をたどった先（execute-api のホスト名）を返すか
  - `cdk destroy` で、VPC の中の Lambda のネットワークインターフェース（ENI）の解放に時間がかかり、DNS のスタックの削除が 20 分以上かかることがある点
- **学習用の簡略化**：予約 API は **認証なし**・CORS は `*`、サイトは **署名付き URL**（1 時間）で開きます（本番は Cognito などの認証と、CloudFront + OAC での配信）。テーブルの **削除保護は無効**（本番は有効）。それぞれ本文に WARNING を付けています。
- **CDK が作る補助の Lambda**：S3 の `autoDeleteObjects` は CDK のカスタムリソース（Lambda）で実現されていて、そのロググループが `cdk destroy` のあとに残ることがあります（08 章）。教材で作ったロググループは、保存期間 1 週間・`RemovalPolicy.DESTROY` で明示的に作っています（`logRetention` は使っていません）。API Gateway のアカウント全体の CloudWatch ロールは作りません（`cloudWatchRole: false`）。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使わず、07 章の AZ は `cdk.json` で名前を指定）。
- 2026 年 12 月時点で、この教材で使うサービス（AWS Backup・DynamoDB・S3・Route 53・API Gateway・Lambda の Python 3.12・Systems Manager Parameter Store・VPC）に、提供終了の予定は見つかりませんでした。Lambda のランタイムには提供終了日があるので、実施前に Lambda のランタイムのページを確認してください。09 章で紹介する発展のサービス（Backup Audit Manager・論理エアギャップボールト・Elastic Disaster Recovery・Resilience Hub・ARC など）は、名前や画面が変わりやすいので、授業の前に公式ドキュメントで確かめてください。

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
| [セキュリティ監視と自動対処](../security-auto-remediation/README.md) | Config × GuardDuty × EventBridge × Step Functions で、検知・通知・自動修復を作る |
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
| バックアップと災害復旧（DR）訓練（この教材） | AWS Backup × クロスリージョン × Route 53 で、東京が止まっても戻せる仕組みを作る |

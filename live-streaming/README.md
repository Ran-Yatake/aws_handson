# ライブ配信とリアルタイムチャットを作ろう 〜Amazon IVS × IVS Chat × Timed Metadata × MediaConvert ではじめる「ライブ配信」入門〜

![ライブ配信とリアルタイムチャット](images/cover.svg)

架空の部活「**ほしぞら放送部**」のライブ配信サイト「**ほしぞらライブ**」を題材に、

- **OBS**（または **ffmpeg**）から **Amazon IVS** に配信し、ブラウザの **IVS Player SDK** で数秒の遅れで再生し
- 配信している PC の時計と視聴ページの時計を並べて、**遅延（レイテンシー）を自分の目で測り**
- **IVS Chat** で、トークンと **権限**・**メッセージ審査ハンドラー**（NG ワードの置き換え・拒否）・**モデレーション**（削除・切断・出入り禁止）・**チャットのログ** を作り
- 投票と、**架空のポイント** による応援（投げ銭風）を **Timed Metadata** で **映像と同じタイミング** に画面へ重ね
- 配信の **自動録画** を、**EventBridge** と **AWS Elemental MediaConvert** で **見逃し配信の MP4** にして、メールで知らせる

しくみを、AWS 上に一から作ります。

配信に使う映像は、**時計の画面とテストパターン** です。カメラや特別な機材は要りません。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | OBS / ffmpeg が、**ストリームキー** で認証して、映像を **RTMPS** で送る | **Amazon IVS**（低遅延ストリーミングのチャンネル） |
| 2 | IVS が HLS にして CDN で配り、ブラウザが数秒の遅れで再生する | **IVS** + **IVS Player SDK**（Web） |
| 3 | 視聴ページが、チャットのトークン・応援・投票・見逃し配信の一覧を API で扱う | **Amazon API Gateway**（HTTP API）+ **AWS Lambda** + **Amazon DynamoDB** |
| 4 | 投票・応援の書き込みを数秒ためて、**1 回の PutMetadata** にまとめ、映像に埋め込む | **DynamoDB Streams** + **Lambda** + **IVS**（Timed Metadata） |
| 5 | トークンで WebSocket につなぎ、メッセージを審査してから配る。ログを残す | **Amazon IVS Chat** + **Lambda**（審査）+ **Amazon CloudWatch Logs** |
| 6 | 配信を自動で S3 に録画する | **IVS**（録画の設定）+ **Amazon S3** |
| 7 | 録画が終わったら MP4 に変換し、配信開始・完成をメールで知らせる | **Amazon EventBridge** + **AWS Elemental MediaConvert** + **Lambda** + **Amazon SNS** |

## この教材で学べること

- ライブ配信の **取り込み・変換（Transcode / Transmux）・配信（CDN）・再生** の流れと、**HLS** のしくみ
- **遅延** がどこで生まれるか、遅延と安定性の **トレードオフ**、キーフレーム間隔の意味
- **ストリームキー** を秘密として扱う方法（出力に出さない・漏れたら止めて作り直す）
- **IVS Player SDK** をビルドなしで使う方法と、遅延・画質の取り方
- **Timed Metadata** で「映像と同じ瞬間」にデータを届ける方法と、**PutMetadata の制限（1 秒 5 回・1 KB）** を守る **まとめて間引く** 設計
- DynamoDB の **トランザクション** と **アトミックな加算** で、1 人 1 票・残高のチェックを作る方法
- **IVS Chat** のトークン・**権限（capabilities）**・**生の WebSocket** でのやりとり
- **メッセージ審査ハンドラー**（200 ミリ秒のルールと `fallbackResult`）と、**モデレーション**（削除・切断・出入り禁止）の設計
- IVS の **自動録画** の形と、**EventBridge** のイベント（Stream State Change・Recording State Change）
- **MediaConvert** のジョブテンプレート・IAM の **PassRole**・**出力の分数で課金される** ことへの安全装置
- 配信の **著作権** と、チャットのログの **個人情報** への配慮

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | ライブ配信の 4 つの段階、HLS、遅延の内訳、チャットと Timed Metadata のちがい | 30 分 |
| [02 事前準備](docs/02-setup.md) | ツール（OBS / ffmpeg）、AWS の認証、予算アラート、venv、ブートストラップ | 40 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | CDK コード ①〜⑫ を読んでデプロイ、出力の確認 | 40 分 |
| [04 配信してみよう（OBS / ffmpeg と遅延の計測）](docs/04-first-stream.md) | ストリームキー、OBS の設定、ffmpeg のテストパターン、遅延の計測、キーの作り直し | 50 分 |
| [05 視聴ページと Timed Metadata（投票・応援）](docs/05-player-metadata.md) | IVS Player SDK、PutMetadata とその制限、まとめて間引く設計、投票・応援 | 60 分 |
| [06 チャットとモデレーション（IVS Chat）](docs/06-chat-moderation.md) | トークンと権限、WebSocket、審査ハンドラー、削除・切断・出入り禁止、ログ | 60 分 |
| [07 録画とアーカイブ（MediaConvert）・配信の通知](docs/07-recording-archive.md) | 自動録画、Recording End、MediaConvert で MP4、完了・配信開始の通知 | 50 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 配信の停止、スタックの削除と確認、残るもの | 15 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | コラボ配信（Stage）、複数の画質、非公開チャンネル、ログイン、困ったときの対処 | ― |

## フォルダ構成

```text
live-streaming/
├── README.md                   ← この教材の入り口
├── docs/                       ← 各章の手順書
├── images/                     ← 図・イラスト
├── infra/                      ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts              ← スタックを組み立てる
│   ├── lib/live-streaming-stack.ts   ← S3・DynamoDB・IVS・IVS Chat・Lambda・API・出力（①〜⑧・⑫）
│   ├── lib/archive.ts          ← 通知・MediaConvert・アーカイブ（⑨〜⑪）
│   └── cdk.json                ← 設定値（チャンネルの種類・通知のメール・NG ワード・上限など）
├── lambda/                     ← Lambda のコード（Python 3.12）
│   ├── api/app.py              ← チャットのトークン・応援・投票・見逃し配信の一覧の API
│   ├── metadata/app.py         ← DynamoDB Streams → まとめて PutMetadata
│   ├── chat_review/app.py      ← チャットのメッセージ審査ハンドラー
│   └── archive/app.py          ← 録画の終わり → MediaConvert → 完了の通知
├── web/                        ← 画面（ビルド不要の HTML + JS）
│   ├── index.html              ← 視聴ページ（プレイヤー・投票・応援・チャット・見逃し配信）
│   ├── moderator.html          ← モデレーターのページ（削除・切断）
│   ├── clock.html              ← OBS で映す時計の画面（遅延の計測用）
│   ├── css/style.css
│   └── js/common.js / chat.js / viewer.js / moderator.js
└── tools/                      ← 学生の PC で動かす Python スクリプト
    ├── stack_outputs.py        ← 出力の表示・web/config.json の作成
    ├── stream_key.py           ← ストリームキーの表示（伏せ字）・配信の停止・作り直し
    ├── test_stream.py          ← ffmpeg のテストパターンで配信する
    ├── metadata.py             ← Timed Metadata を手で送る・制限を確かめる
    ├── poll.py                 ← 投票を始める・締め切る
    ├── chat_admin.py           ← モデレーターのトークン・削除・切断・出入り禁止・ログ・NG ワード
    ├── status.py               ← 配信・セッション・アーカイブの状態
    └── requirements.txt
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材は、**使った分だけ費用がかかるサービス（従量課金）だけ** で作っています。時間単位で課金されるサーバーや NAT ゲートウェイなどは **作りません**。
> ただし、ライブ配信は **配信している時間** で費用がかかります。**OBS / ffmpeg を止め忘れると、止めるまで費用がかかり続けます**。実習の合間にはこまめに配信を止め、実習が終わったら、必ず [08 後片付け](docs/08-cleanup.md) を実施してください。

- 実習中の費用は、ほとんどの場合 **数十円〜数百円程度**（無料利用枠の範囲に収まることも多い）です。
- 費用の中心と、かかり方は次のとおりです。

| サービス | 費用がかかるとき |
|---|---|
| **IVS**（低遅延ストリーミング） | **映像を送っている時間**（入力。チャンネルの種類で単価がちがい、この教材の BASIC がいちばん安い）と、**視聴された時間**（出力。視聴者の人数 × 時間、画質で単価がちがう） |
| **IVS Chat** | **送られたメッセージ** と **届けたメッセージ** の数 |
| **MediaConvert** | **出力した動画の分数**（30 分を超える録画は変換しない安全装置あり） |
| S3・CloudWatch Logs・DynamoDB | 保存の量（録画の元は 7 日・ログは 1 週間で自動で消える） |
| Lambda・API Gateway・EventBridge・SNS | 呼び出しの回数（この教材ではごくわずか） |

- **チャンネルとチャットルームは、作っておくだけなら費用はかかりません**。録画そのものにも IVS の費用はかからず、S3 の保存の費用だけです。
- 1 人で数十分配信し、数人で見る程度なら少額ですが、**一晩配信しっぱなし** にすると、その分だけ入力の費用がかかります。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページ（Amazon IVS の料金・AWS Elemental MediaConvert の料金など）で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **応援（投げ銭風）について**：ポイントは **完全に架空** です（最初に 3000 pt、DynamoDB の TTL で 1 日で消える）。決済や換金の機能はありません。教材の中でも、本物の投げ銭には決済・法律（資金決済法など）・返金・不正対策の検討が必要だと明記しています（01・05 章）。
- **認証について（学習用の簡略化）**：API は **認証なし** で、視聴者 ID はブラウザの localStorage に保存したランダムな値です（なりすまし・ポイントの取り直しは防げない）。ステージのスロットリング（1 秒 20 回）だけかけています。**モデレーターの操作（トークン・削除・切断・出入り禁止・NG ワード）は、学生自身の IAM の権限で動く `tools/chat_admin.py` に寄せています**。ログインを付けるときは [認証付きのサーバーレス・チームボード](../serverless-auth-app/README.md) を参照してください（09 章の課題 4）。
- **ストリームキー**：`AWS::IVS::Channel` はキーを作らないので、`CfnStreamKey` で別に作っています。**値は CloudFormation の出力に出していません**（`tools/stream_key.py show` が `ListStreamKeys` → `GetStreamKey` で読み、既定では伏せ字）。`stream_key.py rotate` は CDK の外でキーを削除・作成するため、出力の `StreamKeyArn` と実物がずれます（ツールは一覧から探すので動作には影響なし）。rotate 後に `cdk deploy` し直すと、CloudFormation が古いキーを前提にして差分が出る可能性があります。**rotate したら、その回の実習では再デプロイしない** のが安全です（`cdk destroy` はチャンネルごと消えるので問題ありません）。
- **チャンネルの種類**：既定は **BASIC**（Transmux。入力の単価がいちばん安く、入力の画質のまま配る）にしました。BASIC は入力の解像度・ビットレートに上限があるので、OBS は **720p30・2500 kbps・キーフレーム 2 秒** を案内しています。`-c channelType=STANDARD` で複数の画質を体験できます（09 章）。
- **PutMetadata の集約**：視聴者の操作で直接 PutMetadata を呼ばず、**DynamoDB Streams → Lambda（`maxBatchingWindow` 3 秒・`parallelizationFactor` 1・フィルターで POLL / CHEER だけ）** で 1 回にまとめています。1 KB を超えないよう、Lambda が応援を古い順に削ります。手で送る `tools/metadata.py` と同時に使うと、1 秒 5 回の上限に当たることがあります（それも 05 章の学習材料）。
- **チャットのクライアント**：IVS Chat Messaging SDK を使わず、**ブラウザの WebSocket を直接** 使っています（トークンはサブプロトコルで渡す）。中身が見えることを優先しました。
- **審査ハンドラー**：IVS Chat が待つのは 200 ミリ秒（変更不可）です。Lambda は boto3 を読み込まず、NG ワードは環境変数（`chat_admin.py ngwords set` で書き換え。次の `cdk deploy` で `cdk.json` の値に戻る）。`fallbackResult` は `ALLOW` で、**コールドスタートで間に合わないと審査なしで通る** ことを 06 章で扱っています。
- **チャットのログ**：CloudWatch Logs（`/aws/vendedlogs/ivschat/live-streaming`、1 週間）に送っています。ログの設定を作ると、IVS Chat が書き込むための **CloudWatch Logs のリソースポリシーが自動で作られ**、`cdk destroy` 後も残ります（アカウントあたりの数に上限あり。08 章）。
- **録画と MediaConvert**：チャンネルの `containerFormat` を **TS** にしています（MediaConvert の HLS 入力は MPEG-TS のセグメントが必要）。Lambda はジョブテンプレートを `GetJobTemplate` で読み、入力と出力先を書き足した **完全な Settings** で `CreateJob` を呼びます（テンプレート名での上書きの細かい挙動に依存しないため）。MediaConvert のエンドポイントは、現在はリージョンの標準のエンドポイントをそのまま使えます（`DescribeEndpoints` は不要）。**30 分を超える録画は変換しない**（`maxArchiveMinutes`）安全装置を入れています。
- **録画の Recording End**：`recordingReconnectWindowSeconds` を 30 秒にしているので、配信を止めてから **30 秒ほど遅れて** 届きます。録画用のサービスにリンクされたロール `AWSServiceRoleForIVSRecordToS3` は自動で作られ、削除後も残ります（害はない）。
- **通知**：`cdk.json` の `notifyEmail` を入れたときだけ、SNS のメールの購読を作ります。**購読の確認（Confirm subscription）** をしないと届きません。空のままでも、`status.py` で状態を確かめられるので実習はできます。
- **配信の素材と著作権**：OBS では `web/clock.html`（ブラウザソース）、ffmpeg では `testsrc2` + 440 Hz のテスト音 + 時計を使います。**市販の音楽・映像・ゲームの画面は流さない** よう、01・02・04 章で注意しています。授業で配信するときは、ほかの学生が映り込まないことにも注意してください。
- **ffmpeg**：配布元によっては RTMPS（TLS）に対応していないことがあります。時計の焼き込み（`drawtext`）はフォントのファイルが必要なので、Windows / Mac / Linux のよくある場所を探し、なければ `--no-clock` を案内します。
- **画面の開き方**：`web/` は CloudFront に置かず、学生の PC で `python -m http.server 8000` を動かして `http://localhost:8000/` で開きます。API の CORS は学習用に `*` です。IVS Player SDK は CDN（`player.live-video.net` の版を固定）から読み込みます。
- **CDK が作る補助の Lambda**：`autoDeleteObjects` は CDK のカスタムリソース（Lambda）で実現されています。そのロググループが `cdk destroy` のあとに残ることがあります（08 章）。
- リソース名（`live-streaming-*`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません。S3 のバケット名だけは CDK が自動で付けます。
- `cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使っていない）。
- 2026 年 12 月時点で、この教材で使うサービス（IVS の低遅延ストリーミング・IVS Chat・MediaConvert・Lambda の Python 3.12・API Gateway HTTP API・DynamoDB・EventBridge・SNS）に、提供終了の予定は見つかりませんでした。Lambda のランタイムには廃止日があるので、実施前に Lambda のランタイムのページを確認してください。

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

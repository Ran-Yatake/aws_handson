# コンテナで動く Web アプリと CI/CD を作ろう 〜ECS on Fargate × CodePipeline × ブルー/グリーンデプロイ入門〜

![コンテナで動く Web アプリと CI/CD](images/cover.svg)

架空の学園祭「ひだまり祭」の模擬店で使う **注文・呼び出し番号システム**（「ひだまり祭 模擬店オーダー」）を題材に、

- Python（FastAPI）の Web アプリを **コンテナ** にして、**Amazon ECS on AWS Fargate** でサーバーを持たずに動かし
- **Application Load Balancer（ALB）** の後ろに置いて、2 つのアベイラビリティーゾーンで動かし
- 注文は **Amazon Aurora Serverless v2（PostgreSQL）**、呼び出し番号のカウンターとよく見られるページは **Amazon ElastiCache Serverless（Valkey）** に置き
- **git push** するだけで、**AWS CodePipeline** が **テスト → イメージのビルド（AWS CodeBuild）→ Amazon ECR へ push → デプロイ** まで自動で進め
- **ECS のブルー/グリーンデプロイ** で新しい版をそっと出し、**壊れた版は CloudWatch のアラームで自動でロールバック** する

しくみを、AWS 上に一から作ります。

画面の上の帯に「いま、どのバージョンが動いているか」が表示されるので、**デプロイで版が入れ替わる瞬間** や、**壊れた版が自動で元に戻る様子** を、目で見ながら学べます。**学生の PC に Docker は要りません**（イメージのビルドは CodeBuild が行います）。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | 学生が、アプリのコードを直して **git push** する | **AWS CodeCommit** |
| 2 | push をきっかけに、パイプラインが動き出す | **AWS CodePipeline**（V2） |
| 3 | テストを動かし、合格したら **コンテナイメージ** を作って保存する | **AWS CodeBuild** + **Amazon ECR**（スキャン・ライフサイクル） |
| 4 | 新しい版（グリーン）のタスクを起動し、**テスト用のリスナー** で確かめてから、本番のトラフィックを切り替える | **Amazon ECS on AWS Fargate**（ブルー/グリーン）+ **ALB** + **AWS Lambda**（フック） |
| 5 | 切り替えたあとの **ベイク時間** にエラーが増えたら、**自動でロールバック** する | **Amazon CloudWatch**（アラーム） |
| 6 | アプリは注文を DB に書き、呼び出し番号とボードをキャッシュで扱う。パスワードは起動時に注入する | **Aurora Serverless v2** + **ElastiCache Serverless（Valkey）** + **AWS Secrets Manager** |
| 7 | ログ・メトリクスを見て、混んできたらタスクの数を自動で増やす | **CloudWatch Logs** + **Application Auto Scaling** |

## この教材で学べること

- **コンテナ** とは何か、**仮想マシン（EC2）・Lambda** との違いと使い分け
- **Dockerfile** の読み方（マルチステージビルド、レイヤーのキャッシュ、root でないユーザー）
- ECS の用語（**クラスター・タスク定義・タスク・サービス**）と、**Fargate** で「サーバーを持たない」とはどういうことか
- **VPC の設計**（パブリック / 分離サブネット、2 AZ）、**NAT ゲートウェイの費用** と代わりの方法、**セキュリティグループの連鎖**
- **Secrets Manager** のパスワードを、コードに書かずに **タスクに注入** する方法
- コンテナを **ステートレス** に保つ理由と、**キャッシュ（Valkey）** の使いどころ
- **CI/CD**：buildspec の読み方、**テストに落ちたらデプロイされない** ことの体験、ECR の **イメージスキャン** と **ライフサイクルポリシー**
- **ECS ネイティブのブルー/グリーンデプロイ**：ローリングアップデートとの違い、**テスト用のリスナー**、**ライフサイクルフック**、**ベイク時間**、**サーキットブレーカー** と **アラームによる自動ロールバック**（CodeDeploy との違いも）
- 運用：**CloudWatch Logs Insights**、ALB のメトリクス、**Container Insights**（費用に注意）、**ターゲット追跡のオートスケーリング**

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | コンテナとは、VM・Lambda との違い、ECS の用語、全体の構成 | 40 分 |
| [02 事前準備](docs/02-setup.md) | ツール（git を含む。Docker は不要）、AWS の認証、予算アラート、venv、ブートストラップ | 30 分 |
| [03 インフラを構築しよう (CDK)](docs/03-deploy-infra.md) | VPC・ALB・ECS・DB・キャッシュ・パイプライン ①〜⑬、鶏と卵の問題、デプロイ（約 30 分待つ） | 70 分 |
| [04 アプリをコンテナにする](docs/04-containerize.md) | Dockerfile を読む、ステートレス、シークレットの注入、マイグレーション、（任意）ローカルで動かす | 50 分 |
| [05 CI/CD パイプライン](docs/05-cicd-pipeline.md) | clone と push、buildspec、テストで止める、ECR のスキャンとライフサイクル | 60 分 |
| [06 ブルー/グリーンデプロイと自動ロールバック](docs/06-blue-green.md) | ローリングとの違い、テスト用のリスナー、わざと壊して 2 種類のロールバックを体験 | 80 分 |
| [07 運用（ログ・メトリクス・オートスケーリング）](docs/07-operations.md) | Logs Insights、ALB のメトリクス、負荷をかけて自動で増やす、Aurora の一時停止 | 60 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | スタックの削除と確認、残るもの、費用のかかり方 | 30 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | GitHub との接続、HTTPS、カナリア、VPC エンドポイント、DSQL、困ったときの対処 | ― |

## フォルダ構成

```text
container-cicd/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書
├── images/                       ← 図・イラスト
├── app/                          ← アプリ（03 章で CodeCommit の最初のコミットになる）
│   ├── Dockerfile                ← イメージの作り方（04 章）
│   ├── buildspec.yml             ← CodeBuild の手順（05 章）
│   ├── requirements.txt / requirements-dev.txt
│   ├── app/main.py               ← FastAPI のアプリ（画面・API・/health）
│   ├── app/release.py            ← リリース名・色・「わざと壊す」スイッチ（05・06 章で書き換える）
│   ├── app/menu.py               ← メニュー
│   ├── app/store.py              ← Aurora への読み書き・テーブルの作成
│   ├── app/cache.py              ← Valkey（呼び出し番号・ボードのキャッシュ）
│   ├── app/templates/・static/   ← 画面
│   └── tests/                    ← pytest（CodeBuild がイメージを作る前に動かす）
├── infra/                        ← AWS CDK (TypeScript) のインフラ定義
│   ├── bin/app.ts
│   ├── lib/container-cicd-stack.ts   ← VPC・DB・キャッシュ・ECR・CodeBuild・ALB・ECS・パイプライン（①〜⑥・⑧〜⑬）
│   ├── lib/first-image.ts        ← 初回のイメージを作るカスタムリソース（⑦）
│   └── cdk.json                  ← 設定値（タスクの数・ベイク時間など）
├── lambda/                       ← Lambda のコード（Python 3.12）
│   ├── seed_build/app.py         ← 初回のビルドを動かして待つ（⑦）
│   └── test_traffic_hook/app.py  ← ブルー/グリーンのフック（テスト用のリスナーで確かめる）
└── tools/                        ← 学生の PC で動かす Python スクリプト
    ├── stack_outputs.py          ← スタックの出力を表示する
    ├── status.py                 ← パイプライン・デプロイ・タスク・アラーム・DB の様子
    ├── traffic.py                ← どの版が返事をしたかを見張る・負荷をかける
    ├── orders.py                 ← 注文のテーブルを Data API で読む
    └── requirements.txt
```

## 費用について（必ず読んでください）

> [!WARNING]
> この教材は、**時間単位で課金されるリソース** をたくさん作ります。**作ってあるだけで（アクセスがなくても）費用がかかり続けます**。
> - **Application Load Balancer**（1 時間ごと + 使った量）
> - **Fargate のタスク**（2 つ。動いている時間 × vCPU とメモリ）
> - **パブリック IPv4 アドレス**（ALB とタスクに付く。1 つあたり 1 時間ごと）
> - **ElastiCache Serverless**（保存しているデータの量の最低料金 + 処理の量）
> - **Aurora Serverless v2**（動いている間の ACU。使わないと自動で一時停止するが、ストレージの費用は続く）
> - **Secrets Manager のシークレット・CloudWatch のアラーム**（月額）
>
> 実習が終わったら、**その日のうちに** 必ず [08 後片付け](docs/08-cleanup.md) を実施してください。**「明日また使うから」と残しておくのはやめましょう**（作り直しは `cdk deploy` 1 回、30 分ほどです）。

- 実習中（1 日・数時間）の費用は、ほとんどの場合 **数十円〜数百円程度** です。
- **放置すると、1 か月で数千円〜1 万円以上** になることがあります。費用の中心は ALB・Fargate・パブリック IPv4・ElastiCache です。
- この教材では、費用を抑えるために **NAT ゲートウェイを作りません**（作ると、それだけで 1 か月に数千円かかります。理由は 03 章）。**Container Insights も既定で無効** です（07 章で試すときだけ有効にします）。
- 07 章の負荷テストや、パイプラインを何度も動かすと、CodeBuild の時間・Fargate のタスクの数・Aurora の ACU が増えます。**指示された回数・時間だけ** 動かしてください。
- 料金は変わることがあるため、正確な金額は各サービスの公式料金ページで確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **ソースの置き場所（CodeCommit を選んだ理由）**：AWS CodeCommit は 2024 年 7 月に新規のお客様の受け付けを止めていましたが、**2025 年 11 月に一般提供（GA）に戻り、新しいアカウントでもリポジトリを作れる** ようになりました（教材作成時の 2026 年 12 月に確認）。この教材では、①学生が GitHub のアカウントを持っていなくても進められる、②GitHub + **AWS CodeConnections** の「接続」は **コンソールでの承認（OAuth）が必須** で、CDK だけでは完成しない（`PENDING` のまま止まる）、③CDK が **最初のコードを入れた状態でリポジトリを作り**、`cdk destroy` で消せる、の 3 点から CodeCommit を使います。git の認証は、学生の AWS の認証情報（SSO・`aws login` も可）をそのまま使える **git-remote-codecommit** を使います（02 章）。GitHub + CodeConnections に切り替える手順は 09 章の課題 1 にあります。実施前に CodeCommit の提供状況をもう一度確認してください。
- **デプロイ戦略（ECS ネイティブのブルー/グリーンを選んだ理由）**：ECS は 2025 年 7 月に **ECS 自体のブルー/グリーンデプロイ**（`deploymentConfiguration.strategy = BLUE_GREEN`）を追加し、10 月にはリニア・カナリアも追加して、CodeDeploy と同じことができるようになりました。AWS は CodeDeploy からの移行ガイドも出しています。この教材では、①`appspec.yml` やタスク定義のテンプレートが要らず、**CodePipeline の標準の「Amazon ECS」アクション（`imagedefinitions.json`）のまま** ブルー/グリーンになる、②CDK の L2（`deploymentStrategy`・`bakeTime`・`AlternateTarget`・`lifecycleHooks`・`deploymentAlarms`）で書ける、③**ベイク時間** と **アラームによるロールバック** が ECS の機能として 1 か所で設定できる、の理由で ECS ネイティブを選びました。CodeDeploy のブルー/グリーン（`CODE_DEPLOY` コントローラー）も引き続き使えます（06 章で比べます）。2026 年には、ECS が `ContinueServiceDeployment` を待つ **一時停止（pause）フック** も追加されましたが、CDK 2.278 の L2 にはまだないので、**Lambda のフック** を使っています。
- **NAT ゲートウェイを作らない**：Fargate のタスクを **パブリックサブネット + パブリック IP** に置き、ECR・CloudWatch Logs・Secrets Manager にはインターネット経由で出ます（受け付けは ALB のセキュリティグループからだけ）。Aurora と ElastiCache は **分離サブネット**（インターネットへの出入り口なし）です。NAT ゲートウェイ（AZ ごとに時間課金 + データ処理料）や、VPC エンドポイント（インターフェイス型は AZ × エンドポイントの数だけ時間課金。ECR だけで 2 つ必要）との比較は 03 章、プライベートサブネットに移す課題は 09 章にあります。パブリック IPv4 アドレスにも時間課金がある点は README と 03 章に書いています。
- **DB（Aurora Serverless v2 を選んだ理由）**：Aurora PostgreSQL 17.7 の **最小 0 ACU（自動の一時停止）** を使い、10 分だれも接続しなければ ACU の課金が止まります（ストレージは続く）。アプリは **リクエストごとに接続して閉じる**（接続プールを使わない）ので、アクセスがないと一時停止できます。再開には 15 秒ほど（長く止まっていると 30 秒以上）かかるため、最初のアクセスが遅いことがあります（04・07 章）。**Aurora DSQL** は VPC もパスワードも要らず放置費用も小さい一方、IAM のトークンで接続するコードが必要で、セキュリティグループの連鎖や Secrets Manager の注入という、この教材の学習目標から外れるため、09 章の課題にしました。Aurora のエンジンのバージョン（`VER_17_7`）が東京で選べなくなっていた場合は、`infra/lib/container-cicd-stack.ts` の ③ を新しい 17.x に変えてください。
- **キャッシュ（ElastiCache Serverless を選んだ理由）**：ノード型の一番小さいノードより、サーバーレス（最小のデータ量の料金 + 処理の量）のほうが、教材の使い方では放置費用が小さく、作るのも速いです。サーバーレスは **TLS 必須** で、クラスターモードのクライアント（`valkey.ValkeyCluster`）で接続します。キャッシュに接続できなくても、アプリは DB だけで動き続けるように作っています（04 章）。
- **鶏と卵の問題（初回のイメージ）**：ECS のサービスを作るにはイメージが必要ですが、イメージを作るパイプラインのデプロイ先はサービスです。この教材では、`cdk deploy` の途中で **CDK のカスタムリソース（`lib/first-image.ts` + `lambda/seed_build`）が CodeBuild を 1 回動かし、終わるまで待って**、できたイメージのタグをタスク定義に渡します（03 章）。CodeBuild は Docker を使えるので、**学生の PC に Docker は不要** です。CDK の `ecr_assets`（ローカルで Docker が必要）は使っていません。パブリックな仮イメージで起動する方法は、`command` の上書きがパイプラインのデプロイ後も残る問題があるため採用しませんでした（03 章の考えてみよう）。
- **最初のパイプラインの実行**：CodePipeline は作られた直後に 1 回自動で動くので、`cdk deploy` が終わったあと、すぐにもう 1 回ブルー/グリーンデプロイが走ります（同じコミットでタグだけ違う版）。05 章の最初でこれを観察します。
- **CDK とパイプラインの「タスク定義の取り合い」**：パイプラインが新しいタスク定義のリビジョンを登録したあとで、`cdk deploy` でタスク定義やサービスの設定を変えると、サービスが **CDK の持つタスク定義（初回のイメージ）に戻る** ことがあります。07 章の Container Insights の切り替え（クラスターの設定だけ）は影響しませんが、タスク定義を変える場合は、変えたあとに CodePipeline の **変更をリリースする** で最新の版を出し直してください（09 章）。
- **ブルー/グリーンの時間**：テスト用のリスナーで確かめるフックが `testWindowSeconds`（既定 90 秒）待ち、切り替えたあと `bakeTimeMinutes`（既定 5 分）待つので、1 回のデプロイに **10〜15 分** かかります。授業の時間が足りないときは `npx cdk deploy -c bakeTimeMinutes=2 -c testWindowSeconds=30` のように短くできます（サービスのデプロイ設定だけが変わります）。
- **わざと壊す体験（06 章）**：`app/release.py` の `BREAK_HEALTH = True`（ヘルスチェックに落ちる → サーキットブレーカーで止まる）と、`ERROR_RATE = 0.5`（ヘルスチェックには受かるが 5xx が増える → ベイク時間中にアラームでロールバック）の 2 つを体験します。後者は `tools/traffic.py` でアクセスを流し続けないとアラームが鳴りません。アラームが `ALARM` のまま次のデプロイを始めると、すぐにロールバックされるので、`OK` に戻ってから次に進んでください。
- **アーキテクチャ**：Fargate のタスク・CodeBuild・Lambda はすべて **arm64（Graviton）** です。CodeBuild のイメージは `amazonlinux-aarch64-standard:3.0` です。
- **認証なし（学習用の簡略化）**：アプリの画面（厨房の操作を含む）は **だれでも使えます**。HTTP のみ（HTTPS なし）です。テスト用のリスナー（:8080）もインターネットから開いています。WARNING で明示し、09 章に HTTPS・認証・WAF の課題を置いています。
- **時間**：`cdk deploy` は **25〜35 分**（Aurora と初回のビルドが長い）、`cdk destroy` は **15〜25 分** かかります。03 章のデプロイ中に 04 章を読み進められるようにしています。
- リソース名（`container-cicd-*`）は固定なので、**1 つのアカウント・1 つのリージョンに 1 人 1 セット** しか作れません。`cdk synth` は AWS の認証情報なしでも動きます（`fromLookup` を使わず、AZ は `cdk.json` の `availabilityZones` で指定しています）。
- **App Runner について**：コンテナの Web アプリを手軽に動かす AWS App Runner は、**2026 年 4 月 30 日から新規のお客様の受け付けを終了** しています（AWS は **ECS Express Mode** への移行を案内）。この教材は ECS を直接使うので影響しません。01 章で触れています。
- 2026 年 12 月時点で、この教材で使うサービス（ECS on Fargate・ECR・ALB・CodePipeline V2・CodeBuild・CodeCommit・Aurora PostgreSQL・ElastiCache for Valkey・Secrets Manager・Lambda の Python 3.12）に、提供終了の予定は見つかりませんでした。Lambda のランタイム・Aurora のエンジンのバージョン・CodeBuild のイメージには期限があるので、実施前に確認してください。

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

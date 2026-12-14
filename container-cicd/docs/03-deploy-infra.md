# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 アプリをコンテナにする →](04-containerize.md)

## この章のゴール

- CDK のコード（`infra/lib/` の 2 つのファイル）の ①〜⑬ が、それぞれ何を作るのかを説明できる
- **NAT ゲートウェイを作らない** ネットワークの設計と、**セキュリティグループの連鎖** を説明できる
- Aurora Serverless v2 と ElastiCache Serverless を選んだ理由を、**放置したときの費用** から説明できる
- 「イメージがないとサービスを作れない」**鶏と卵の問題** と、この教材での解き方を説明できる
- `cdk deploy` でデプロイし、ブラウザでアプリを開ける

---

## 1. 作るリソースの全体

![全体構成図](../images/architecture.svg)

この教材の CDK アプリには、スタックが 1 つ（`ContainerCicdStack`、東京）あります。コードは 2 つのファイルに分けています。

| ファイル | 中身 |
|---|---|
| `infra/lib/container-cicd-stack.ts` | VPC・セキュリティグループ・DB・キャッシュ・ECR・CodeCommit・CodeBuild・ALB・ECS・オートスケーリング・パイプライン（①〜⑥・⑧〜⑬） |
| `infra/lib/first-image.ts` | 初回のイメージを作るカスタムリソース（⑦） |

コードには、コメントで **①〜⑬** の番号を付けてあります。この章では、番号の順にコードを読んでいきます。エディタでファイルを開き、横に並べて読んでください。

| 番号 | 作るもの | くわしく読む章 |
|---|---|---|
| ① | VPC（2 AZ・パブリック / 分離サブネット・**NAT なし**） | 03 |
| ② | セキュリティグループの連鎖（ALB → タスク → DB / キャッシュ） | 03 |
| ③ | Aurora Serverless v2（PostgreSQL・最小 0 ACU）と Secrets Manager のパスワード | 03・04・07 |
| ④ | ElastiCache Serverless（Valkey） | 03・04 |
| ⑤ | CodeCommit のリポジトリ（最初のコード入り）と ECR のリポジトリ | 05 |
| ⑥ | CodeBuild のプロジェクト | 05 |
| ⑦ | 初回のイメージ（カスタムリソースで CodeBuild を 1 回動かす） | 03 |
| ⑧ | ALB（本番 :80・テスト用 :8080・ブルー / グリーンのターゲットグループ） | 06 |
| ⑨ | ECS クラスターとタスク定義（シークレットの注入・awslogs） | 04 |
| ⑩ | ECS サービス（ブルー/グリーン・ベイク時間・アラーム・フック） | 06 |
| ⑪ | オートスケーリング（CPU のターゲット追跡） | 07 |
| ⑫ | CodePipeline（ソース → ビルド → デプロイ） | 05 |
| ⑬ | 出力（次の章で使う値） | 03〜 |

## 2. 設定値（cdk.json）

変えることのある値は、`infra/cdk.json` の `context` にまとめてあります。

| キー | 値 | 意味 |
|---|---|---|
| `region` | `ap-northeast-1` | スタックのリージョン |
| `availabilityZones` | `["ap-northeast-1a", "ap-northeast-1c"]` | 使う 2 つの AZ（名前で指定するので、`cdk synth` に AWS の認証情報が要らない） |
| `branch` | `main` | パイプラインが見るブランチ |
| `desiredCount` / `maxCount` | `2` / `4` | ふだんのタスクの数 / オートスケーリングの最大（07 章） |
| `cpuTargetPercent` | `50` | オートスケーリングの CPU 使用率の目標（07 章） |
| `bakeTimeMinutes` | `5` | ブルー/グリーンの **ベイク時間**（分。06 章） |
| `testWindowSeconds` | `90` | テスト用のリスナーで確かめる前に待つ時間（秒。06 章） |
| `dbMaxAcu` | `2` | Aurora の最大の容量（ACU） |
| `containerInsights` | `false` | Container Insights を有効にするか（費用がかかるので既定は無効。07 章） |

## 3. コードを読む

### ① VPC：NAT ゲートウェイを作らない

2 つの AZ に、2 種類のサブネットを作ります。

| サブネット | 置くもの | インターネットとの関係 |
|---|---|---|
| **パブリック**（`public`） | ALB、Fargate のタスク | インターネットゲートウェイへの経路がある。タスクには **パブリック IP** を付ける |
| **分離**（`data`、`PRIVATE_ISOLATED`） | Aurora、ElastiCache | インターネットへの **出入り口がない** |

`natGateways: 0` が大事なところです。ふつうの「本番らしい」構成では、タスクを **プライベートサブネット** に置き、ECR からイメージを取ってくるなどの外向きの通信を **NAT ゲートウェイ** 経由にします。しかし、NAT ゲートウェイは **AZ ごとに時間課金 + 通ったデータの量の料金** がかかり、2 AZ に置くと、**それだけで 1 か月に数千円** になります。学習用には大きすぎる費用です。

![ネットワークの 3 つの選択肢](../images/network-options.svg)

| 方法 | タスクの置き場所 | 外への出方 | 放置したときの費用 | この教材 |
|---|---|---|---|---|
| A. NAT ゲートウェイ | プライベート | NAT ゲートウェイ | **大**（AZ ごとの時間課金 + データ処理料） | 使わない |
| B. VPC エンドポイント | プライベート | ECR（api と dkr の 2 つ）・S3（ゲートウェイ型、無料）・Logs・Secrets Manager の **エンドポイント** | **中**（インターフェイス型は **エンドポイントの数 × AZ の数** の時間課金。4 つ × 2 AZ = 8 本分） | 使わない（09 章の課題） |
| C. **パブリック IP** | **パブリック** | インターネットゲートウェイ（無料） | **小**（パブリック IPv4 アドレス 1 つごとの時間課金） | **使う** |

> [!IMPORTANT]
> 「パブリックサブネットに置く = インターネットからだれでもアクセスできる」**ではありません**。タスクのセキュリティグループ（②）は **ALB のセキュリティグループからの 8000 番だけ** を許可しているので、タスクのパブリック IP に直接アクセスしても、つながりません。パブリック IP は「外へ出ていく（ECR からイメージを取る など）」ためのものです。

> [!NOTE]
> 2024 年 2 月から、**パブリック IPv4 アドレスには、使っているかどうかにかかわらず時間課金** があります。この教材では ALB（AZ ごとに 1 つ）とタスク（1 つごとに 1 つ）にパブリック IPv4 アドレスが付きます。それでも、NAT ゲートウェイを 2 つ置くよりずっと小さい費用です。

### ② セキュリティグループの連鎖

![セキュリティグループの連鎖](../images/security-groups.svg)

| セキュリティグループ | 受け付けるもの（インバウンド） |
|---|---|
| `container-cicd-alb` | インターネット（`0.0.0.0/0`）から **80**（本番）と **8080**（テスト用） |
| `container-cicd-app` | **`container-cicd-alb` から** 8000（アプリのポート）だけ |
| `container-cicd-db` | **`container-cicd-app` から** 5432（PostgreSQL）だけ |
| `container-cicd-cache` | **`container-cicd-app` から** 6379〜6380（Valkey）だけ |

IP アドレスではなく **「どのセキュリティグループから来たか」** で許可しているのがポイントです。タスクが増えたり、入れ替わって IP アドレスが変わったりしても、ルールを書き換える必要がありません。

> [!WARNING]
> テスト用のリスナー（8080）を **インターネットのどこからでも** 開けているのは学習用です（06 章で、自分のブラウザから新しい版を確かめるため）。本番では、社内のネットワークや CI のサーバーの IP アドレスだけに絞ります。

### ③ Aurora Serverless v2（PostgreSQL）

注文を保存する DB です。

| 設定 | 値 | 意味 |
|---|---|---|
| `engine` | Aurora PostgreSQL 17.7 | PostgreSQL と互換の Aurora |
| `writer` | `serverlessV2('writer')` | **Aurora Serverless v2** の DB インスタンス 1 つ（学習用に 1 つだけ） |
| `serverlessV2MinCapacity` | **`0`** | ★ 最小 **0 ACU** = **自動の一時停止** を有効にする |
| `serverlessV2MaxCapacity` | `2` | 忙しいときも 2 ACU まで（費用の上限の目安） |
| `serverlessV2AutoPauseDuration` | 10 分 | だれも接続しない時間がこれだけ続くと一時停止 |
| `credentials` | `fromGeneratedSecret('mogiten_app')` | ユーザー名は `mogiten_app`、**パスワードは Secrets Manager が自動で作る** |
| `enableDataApi` | `true` | **RDS Data API**。コンソールのクエリエディタや `tools/orders.py` から SQL を実行できる |
| `removalPolicy` | `DESTROY` | 学習用：`cdk destroy` で、スナップショットを残さずに消す |

**ACU**（Aurora Capacity Unit）は、DB の大きさ（CPU とメモリ）の単位です。Serverless v2 は、忙しさに合わせて ACU が自動で増減し、**使った ACU × 時間** で課金されます。最小を 0 にすると、使っていないときは **一時停止** して、ACU の課金が止まります（ストレージの費用は続きます）。

DB の候補として、**Aurora DSQL** とも比べました。

| | Aurora Serverless v2（この教材） | Aurora DSQL |
|---|---|---|
| 放置したときの費用 | 一時停止中は ACU が 0。ストレージ代は続く | 使った分だけ（ほぼ 0）。ストレージ代は続く |
| VPC | **必要**（セキュリティグループで守る） | 不要（インターネット上のエンドポイント + IAM） |
| 認証 | ユーザー名とパスワード（**Secrets Manager**） | **IAM のトークン**（アプリが SDK で作り、定期的に作り直す） |
| PostgreSQL の機能 | ほぼすべて | 一部（使えない機能・型がある） |
| 再開の待ち | 一時停止からの最初の接続に 15 秒ほど | なし |

この教材では、**セキュリティグループの連鎖** と **パスワードをタスクに注入する** ことを学ぶため、Aurora Serverless v2 を選びました。DSQL で作り直すのは、09 章の発展課題です。

### ④ ElastiCache Serverless（Valkey）

呼び出し番号のカウンターと、呼び出しボードのキャッシュに使います（使い方は 04 章）。**Valkey** は、Redis と互換のオープンソースのインメモリーのデータストアです。

| 設定 | 値 | 意味 |
|---|---|---|
| `engine` / `majorEngineVersion` | `valkey` / `8` | Valkey 8 |
| `subnetIds` | 分離サブネット 2 つ | インターネットから届かない場所に置く |
| `cacheUsageLimits` | データ 1 GB・1 秒あたり 5,000 ECPU | **使いすぎの上限**（費用がふくらみすぎない） |

ElastiCache には、**ノード型**（ノードの大きさと数を自分で決める）と **サーバーレス**（量に合わせて自動）があります。

| | ノード型（一番小さいノード） | **サーバーレス（この教材）** |
|---|---|---|
| 費用のかかり方 | ノードが動いている時間 | 保存しているデータの量（**最低の量がある**）+ 処理の量（ECPU） |
| 放置したときの費用 | ノード 1 台分ずっと | 最低のデータ量の分。教材の使い方ではノード型より小さい |
| 作るまでの時間 | 5〜10 分 | 数分 |
| 接続 | TLS は任意 | **TLS 必須**。クラスターモードのクライアントで接続する |

> [!NOTE]
> どちらも **時間課金** です。サーバーレスでも、作ってあるだけで最低の料金がかかります。08 章で必ず消してください。

### ⑤ CodeCommit と ECR

- **CodeCommit のリポジトリ**（`container-cicd-app`）：`codecommit.Code.fromAsset(...)` で、教材の `app/` フォルダの中身を **最初のコミット** として入れた状態で作ります。05 章で、これを自分の PC に clone して直します。
  - `app/` のファイルは、CDK が zip にして S3 にアップロードし、CloudFormation がリポジトリを作るときに展開します（**Docker は使いません**）。
  - 最初のコミットが入るのは **作るときだけ** です。教材の `app/` を直しても、すでにあるリポジトリには反映されません（05 章からは、clone した作業用のフォルダで直します）。
- **ECR のリポジトリ**（`container-cicd-app`）：イメージの保管場所。

| ECR の設定 | 値 | 意味 |
|---|---|---|
| `imageScanOnPush` | `true` | push したら **脆弱性のスキャン**（ベーシックスキャン）をする（05 章） |
| `imageTagMutability` | `IMMUTABLE` | 同じタグで **上書きさせない**（「`1a2b3c4-b5` の中身がいつの間にか変わった」を防ぐ） |
| `lifecycleRules` | タグなしは 1 日・全体で新しい 10 個 | 古いイメージを **自動で消す**（保存の費用と、古い脆弱なイメージを減らす） |
| `emptyOnDelete` | `true` | 学習用：`cdk destroy` のとき、中のイメージごとリポジトリを消す |

### ⑥ CodeBuild

テストとイメージのビルドを行うプロジェクト（`container-cicd-build`）です。手順そのものは、アプリのリポジトリの中の **`buildspec.yml`** に書きます（05 章で読みます）。

| 設定 | 値 | 意味 |
|---|---|---|
| `buildImage` | `AMAZON_LINUX_2023_STANDARD_3_0`（arm64） | Fargate のタスクと同じ **arm64（Graviton）** でビルドする |
| `privileged` | `true` | ビルド環境の中で `docker build` を動かすために必要 |
| `environmentVariables` | `REPOSITORY_URI`・`CONTAINER_NAME` | push 先の ECR と、コンテナの名前（`app`） |
| `cache` | ローカルの Docker レイヤーキャッシュ | 続けてビルドするとき、変わっていないレイヤーを使い回して速くする |

権限は、ECR への **push と pull**、CodeCommit からの **読み込み**（⑦の初回のビルドで使う）だけです。

### ⑦ 初回のイメージ：鶏と卵の問題

![鶏と卵の問題と、初回のイメージ](../images/first-image.svg)

ここで困ったことがあります。

- ECS のサービス（⑩）を作るには、タスク定義（⑨）に書く **イメージが ECR に必要**
- でも、イメージを作って ECR に入れるのは **パイプライン**（⑫）で、パイプラインの **デプロイ先はサービス**

「サービスがないとパイプラインが作れない、パイプラインが動かないとイメージがない、イメージがないとサービスが作れない」— これを **鶏と卵の問題** と呼びます。よくある解き方と、この教材の方法を比べます。

| 方法 | 学生の PC の Docker | 問題点 |
|---|---|---|
| CDK の `ecr_assets`（`ContainerImage.fromAsset`）で、`cdk deploy` のときにビルドする | **必要** | 学生の PC に Docker が要る。PC の CPU（x86 / arm）の違いにも気をつける必要がある |
| パブリックな仮のイメージ（nginx など）でサービスを作り、あとでパイプラインが置き換える | 不要 | 仮のイメージに合わせた設定（ポート・ヘルスチェックのパス・起動コマンドの上書き）が、置き換えたあとのタスク定義にも **残ってしまう**（考えてみよう） |
| **`cdk deploy` の途中で CodeBuild を 1 回動かし、できたイメージでサービスを作る**（この教材） | **不要** | カスタムリソースの分だけ、しくみが少し増える |

`lib/first-image.ts` は、CDK の **カスタムリソース**（CloudFormation が、作るときに Lambda を呼んでくれるしくみ）です。

1. **`lambda/seed_build/app.py` の `on_event`**：CodeBuild のプロジェクト（⑥）に **ビルドを始めさせる**。ふだんはパイプラインから材料をもらうプロジェクトですが、今回だけ「CodeCommit から直接読む」ように上書きします。
2. **`is_complete`**：CDK の **Provider** が 30 秒ごとに呼び、ビルドが **終わったか** を確かめる（最大 30 分）。
3. 成功したら、`buildspec.yml` が書き出した **イメージのタグ**（`exported-variables`）を CloudFormation に返す。
4. タスク定義（⑨）は、そのタグのイメージを使う。

> [!NOTE]
> この方法では、**最初の 1 回** だけ CDK がイメージを決めます。2 回目からは、パイプラインが新しいタスク定義の **リビジョン** を作って、サービスのイメージを差し替えます。

### ⑧ ALB

| リソース | 名前 | 役割 |
|---|---|---|
| ALB | `container-cicd-alb` | インターネットからのリクエストを受ける（パブリックサブネット） |
| ターゲットグループ（ブルー） | `container-cicd-blue` | 今の版のタスクを登録する |
| ターゲットグループ（グリーン） | `container-cicd-green` | 新しい版のタスクを登録する（デプロイ中だけ使う） |
| 本番のリスナー | :80 | ルール（`/*`）で、ブルー 100% / グリーン 0% に振り分ける |
| テスト用のリスナー | :8080 | 同じく。デプロイ中は **グリーンだけ** に向く（06 章） |

ターゲットグループの **ヘルスチェック** は `/health` を 10 秒ごとに呼び、2 回続けて 200 が返れば「元気」、2 回続けて失敗すれば「不調」と判断します。タスクを ALB から切り離すときに待つ時間（`deregistrationDelay`）は、学習用に 10 秒に短くしています（既定は 300 秒）。

ブルー/グリーンのくわしいしくみは 06 章で読みます。

### ⑨ ECS クラスターとタスク定義

- **クラスター** `container-cicd-cluster`：Container Insights は既定で **無効**（07 章）。
- **タスク定義** `container-cicd-app`：0.25 vCPU・512 MB・**arm64**。コンテナは `app` が 1 つ。

| コンテナの設定 | 中身 |
|---|---|
| `image` | ⑦ で作ったイメージ（ECR） |
| `portMappings` | 8000 |
| `environment` | `DB_HOST`・`DB_PORT`・`DB_NAME`・`CACHE_HOST`・`CACHE_PORT` など（秘密ではない値） |
| `secrets` | ★ `DB_USER`・`DB_PASSWORD` を **Secrets Manager から注入**（値はタスク定義に書かれない） |
| `logging` | **awslogs** で、標準出力を CloudWatch Logs の `/ecs/container-cicd-app` に送る（1 週間保存） |

`secrets` のしくみは 04 章でくわしく見ます。

### ⑩ ECS サービス

`container-cicd-service` は、タスクを **2 つ** 動かし続けます。ここでは、ネットワークの設定だけ確認し、デプロイの設定は 06 章で読みます。

| 設定 | 値 | 意味 |
|---|---|---|
| `vpcSubnets` | パブリックサブネット | ① の方法 C |
| `assignPublicIp` | `true` | 外へ出る（ECR・Logs・Secrets Manager）ためのパブリック IP |
| `securityGroups` | `container-cicd-app` | ALB からの 8000 番だけを受け付ける |
| `healthCheckGracePeriod` | 60 秒 | 起動直後は、ALB のヘルスチェックに落ちても数えない |
| `deploymentStrategy` など | `BLUE_GREEN`・ベイク時間・アラーム・フック | **06 章** |

### ⑪ オートスケーリング（07 章）

タスクの数を **2〜4** の間で、**CPU 使用率 50%** を目標に自動で増減させます（ターゲット追跡）。

### ⑫ CodePipeline（05 章）

`container-cicd-pipeline` は、**Source**（CodeCommit）→ **Build**（CodeBuild）→ **Deploy**（ECS）の 3 つのステージです。成果物（`imagedefinitions.json` など）を置く S3 バケットは、`cdk destroy` で中身ごと消えるようにしています。

### ⑬ 出力

デプロイが終わると、次の章で使う値が表示されます。`tools/` のスクリプトは、これらを CloudFormation から自動で読み込みます（`stack_outputs.py`）。

## 4. デプロイする

`infra` フォルダで、まずテンプレートを作れるか確認します。

```bash
cd infra
npx cdk synth -q
```

エラーが出なければ、デプロイします。

```bash
npx cdk deploy
```

IAM やセキュリティグループの変更の確認が表示されたら、内容を見て `y` を入力します。

> [!IMPORTANT]
> デプロイには **25〜35 分ほど** かかります。**ターミナルを閉じない** でください。長くかかるのは、次の 3 つです。
> - **Aurora** の DB クラスターと DB インスタンスの作成（10〜15 分）
> - **初回のイメージ**（⑦）：CodeBuild が起動し、テストとビルドをして ECR に push する（5〜8 分）
> - **ECS のサービス**：タスクが起動し、ALB のヘルスチェックに合格するまで待つ（数分）
>
> 待っている間に、[04 アプリをコンテナにする](04-containerize.md) の 1〜5 節を読んでおきましょう。

> [!TIP]
> 待っている間に、コンソールの **CloudFormation** → `ContainerCicdStack` → **イベント** タブを開くと、どのリソースを作っているかが分かります。`FirstImage` の作成中に **CodeBuild** → **ビルド履歴** を開くと、初回のビルドのログ（テスト → ビルド → push）を見られます。

成功すると、次のような出力が表示されます（値は人によって違います）。

```text
Outputs:
ContainerCicdStack.AlarmName = container-cicd-target-5xx
ContainerCicdStack.AppLogGroup = /ecs/container-cicd-app
ContainerCicdStack.AppUrl = http://container-cicd-alb-xxxxxxxxxx.ap-northeast-1.elb.amazonaws.com
ContainerCicdStack.BuildProjectName = container-cicd-build
ContainerCicdStack.CacheEndpoint = container-cicd-cache-xxxxxx.serverless.apne1.cache.amazonaws.com
ContainerCicdStack.ClusterName = container-cicd-cluster
ContainerCicdStack.DbClusterArn = arn:aws:rds:ap-northeast-1:xxxxxxxxxxxx:cluster:container-cicd-db
ContainerCicdStack.DbSecretArn = arn:aws:secretsmanager:ap-northeast-1:xxxxxxxxxxxx:secret:DbSecretxxxxxxxx-xxxxxxxxxxxx-xxxxxx
ContainerCicdStack.FirstImageUri = xxxxxxxxxxxx.dkr.ecr.ap-northeast-1.amazonaws.com/container-cicd-app:1a2b3c4-b1
ContainerCicdStack.GitCloneUrl = codecommit::ap-northeast-1://container-cicd-app
ContainerCicdStack.ImageRepositoryUri = xxxxxxxxxxxx.dkr.ecr.ap-northeast-1.amazonaws.com/container-cicd-app
ContainerCicdStack.PipelineName = container-cicd-pipeline
ContainerCicdStack.ServiceName = container-cicd-service
ContainerCicdStack.TestUrl = http://container-cicd-alb-xxxxxxxxxx.ap-northeast-1.elb.amazonaws.com:8080
```

`tools` フォルダからも確認できます（venv を有効にしてから）。

```bash
cd ../tools
python stack_outputs.py
```

## 5. アプリを開く

ブラウザで `AppUrl` を開きます。

1. 上の帯に **「v1 はじめての開店」**（青）と、`version: 1a2b3c4-b1` のようなイメージのタグ、タスクの ID、AZ が表示されます。
2. メニューから **ひだまり焼きそば** を選んで **注文する** を押します。

> [!NOTE]
> **最初の注文は、15〜30 秒ほどかかることがあります**。Aurora が一時停止から再開しているためです（04 章）。2 回目からは速くなります。

3. **呼び出し番号**（`1`）が表示されます。「番号の決め方: キャッシュ（Valkey の INCR）」と出ていれば、キャッシュにもつながっています。
4. **呼び出しボード** を開くと、「調理中」に `1` が出ます。**厨房** で **できあがり** を押すと、ボードの「できあがり」に移ります。
5. ブラウザで何度か再読み込みすると、帯の **task** の ID（と AZ）が変わることがあります。ALB が 2 つのタスクに **振り分けている** からです。

> [!TIP]
> `cdk deploy` が終わった直後に、**パイプラインの最初の実行** が自動で始まっています。数分〜十数分後に、帯の `version` が `1a2b3c4-b2` のように **ビルド番号だけ違う版** に入れ替わります。これは 05 章の最初で観察します。

## 6. コンソールで確認する

AWS マネジメントコンソールで、リージョンが **東京** になっていることを確認してから、次を見てみましょう。

- **VPC** → **サブネット**：`container-cicd-vpc/public...` と `.../data...` が 2 つずつ。**NAT ゲートウェイ** は 0 個
- **EC2** → **セキュリティグループ**：`container-cicd-app` のインバウンドルールのソースが `container-cicd-alb` のセキュリティグループ ID になっている
- **Elastic Container Service** → **クラスター** → `container-cicd-cluster` → **サービス** → `container-cicd-service`（**タスク** タブに 2 つのタスク）
- **EC2** → **ロードバランサー** → `container-cicd-alb` → **リスナーとルール**（:80 と :8080 のルールに、ブルーとグリーンの重み）
- **Aurora and RDS** → **データベース** → `container-cicd-db`（容量の範囲が **0〜2 ACU**）
- **ElastiCache** → **Valkey キャッシュ** → `container-cicd-cache`
- **Secrets Manager** → `DbSecret...` で始まるシークレット（**シークレットの値を取得する** で、ユーザー名とパスワードが見える。むやみに表示しない）
- **Elastic Container Registry** → `container-cicd-app`（イメージが 1〜2 個）
- **CodeCommit** → **リポジトリ** → `container-cicd-app`（`app/` の中身が入っている）
- **CodePipeline** → `container-cicd-pipeline`

> [!TIP]
> コンソールのメニュー名や画面は、時期によって変わることがあります。見つからないときは、上の検索欄でサービス名を検索してください。

---

## ✅ チェックリスト

- [ ] ①〜⑬ のそれぞれが何を作るかを説明できる
- [ ] NAT ゲートウェイを作らない理由と、それでもタスクが安全な理由を説明できる
- [ ] セキュリティグループの連鎖（ALB → タスク → DB / キャッシュ）を図で説明できる
- [ ] 鶏と卵の問題と、この教材での解き方を説明できる
- [ ] `npx cdk deploy` が成功し、ブラウザで注文して呼び出し番号が出た

## 💡 考えてみよう

- パブリックな仮のイメージ（例：`python:3.12-slim` に、ECS の `command` で「何にでも 200 を返す小さなサーバー」を起動させる）でサービスを作り、パイプラインで本物のイメージに置き換える方法だと、どんな問題が起きるでしょうか？ CodePipeline の ECS のデプロイアクションは、**今のタスク定義をコピーして、イメージだけを差し替える** ことに注意して考えてみましょう。
- タスクをプライベートサブネットに置き、NAT ゲートウェイも VPC エンドポイントも作らなかったら、タスクの起動はどうなるでしょうか？

<details>
<summary>解答例</summary>

- 置き換えたあとのタスク定義にも、仮のイメージのために書いた **`command` の上書きが残ります**。すると、本物のイメージの中で、仮の「何にでも 200 を返すサーバー」が動き続けてしまい、アプリが起動しません。ヘルスチェックも 200 を返すので、だれも気づかないかもしれません。ポートやヘルスチェックのパスも、仮のイメージに合わせて決めると、本物のアプリに合わなくなります。「最初からアプリ本物のイメージでサービスを作る」ほうが、あとの混乱がありません。
- タスクを起動するとき、Fargate は **ECR からイメージを取ってくる**・**Secrets Manager からパスワードを取ってくる**・**CloudWatch Logs にログを送る** 必要がありますが、どこにも出ていけません。タスクは `CannotPullContainerError`（イメージを取れない）や `ResourceInitializationError`（シークレットを取れない）で起動に失敗し続けます。プライベートサブネットに置くなら、NAT ゲートウェイか、必要なサービスの VPC エンドポイント（ECR の api と dkr・S3・Logs・Secrets Manager）が必要です（09 章の課題）。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 アプリをコンテナにする →](04-containerize.md)

# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

## この章のゴール

- 教材の構成を、**本番に近づける** ための発展課題に取り組む
- うまくいかないときに、**どこを見ればよいか** が分かる

---

> [!IMPORTANT]
> 発展課題は、`cdk deploy` で構成を作ってから取り組みます。終わったら、必ず [08 後片付け](08-cleanup.md) を実施してください。課題によっては、**費用が増える** ものがあります（各課題に書いてあります）。

## 1. 発展課題

### 課題 1：ソースを GitHub にする（CodeConnections）

この教材は、ソースに **CodeCommit** を使いました。実際の開発では GitHub などを使うことが多いです。

1. GitHub に自分のリポジトリ（Private 推奨）を作り、`work/app` の中身を push する（`git remote add github ...`）
2. コンソールの **デベロッパー用ツール** → **設定** → **接続** で、GitHub への **接続**（CodeConnections）を作る。**作っただけでは「保留中（PENDING）」** なので、コンソールで **保留中の接続を更新** を押し、GitHub の画面で許可する（**この操作はコンソールでしかできません**）
3. CDK の ⑫ の Source を、`CodeStarConnectionsSourceAction`（接続の ARN・GitHub のユーザー名・リポジトリ名・ブランチ）に変える。⑤ の CodeCommit のリポジトリと、⑦ の初回のビルドのソースも合わせて変える

> [!TIP]
> ⑦ の初回のビルドを GitHub から動かすには、CodeBuild のプロジェクトにも接続を使う権限（`codeconnections:UseConnection`）が要ります。この権限は、接続できる **すべてのリポジトリ** に使えてしまうので、条件キー（`codeconnections:FullRepositoryId`）で 1 つのリポジトリに絞りましょう。

### 課題 2：HTTPS と WAF・ログイン

- 自分のドメイン（Route 53）と **ACM の証明書** で、ALB に **HTTPS（443）** のリスナーを作る。80 番は 443 へ **リダイレクト** する
- **AWS WAF** の Web ACL（AWS のマネージドルール + レートベースのルール）を ALB に付ける（**費用が増えます**）
- 厨房の画面（`/kitchen`）だけ、ALB の **Cognito 認証** でログインを必要にする（姉妹教材「サーバーレス Web アプリと認証」も参考に）
- テスト用のリスナー（8080）を、自分の IP アドレスからだけに絞る

### 課題 3：カナリア・リニアと、人による承認

- ⑩ の `deploymentStrategy` を **カナリア**（例：まず 10%、5 分後に残り）や **リニア**（例：20% ずつ）に変えて、06 章の体験 3 をもう一度やってみる。`traffic.py` で、新旧の版が **混ざる割合** を観察する
- フックに **一時停止（pause）** を使い、人がテスト用のリスナーで確かめて OK を出すまで、本番の切り替えを止める。CodePipeline に **手動承認** のアクションを足す方法とも比べる

> [!NOTE]
> 2026 年 12 月の時点で、カナリア・リニアや一時停止のフックの設定が、CDK の L2（`FargateService`）でそのまま使えない場合は、`node.defaultChild` で L1（`CfnService`）のプロパティを上書きします（**エスケープハッチ**）。

### 課題 4：イメージの脆弱性で止める

- buildspec の push の **前** に、イメージの脆弱性をチェックし、**CRITICAL があったら Build を失敗させる** ようにする（例：push してスキャン結果を待つ → `aws ecr describe-image-scan-findings` → CRITICAL の数を数える）
- ECR の **拡張スキャン**（Amazon Inspector）を有効にして、Python のライブラリの脆弱性も見てみる（**費用が増えます**）

### 課題 5：スケジュールで増やす

- 学園祭の開場の 30 分前に、最小のタスクの数を 4 にし、閉場後に 2 に戻す **スケジュールに基づくスケーリング**（`scaleOnSchedule`）を足す
- 同じ時間に、Aurora の最小の ACU を 0.5 にして、一時停止しないようにする方法も考える（07 章の考えてみよう）

### 課題 6：マイグレーションをワンオフのタスクにする

- テーブルを作るだけのスクリプト `app/migrate.py` を作り、04 章のコマンドの例のように `aws ecs run-task` で 1 回だけ動かす
- それを CodePipeline の Deploy の **前** の **ステージ**（CodeBuild のアクションから `run-task` を呼ぶ、など）にし、マイグレーションが失敗したらデプロイしないようにする
- アプリの起動時のマイグレーション（`_ensure_schema`）を消して、比べる

### 課題 7：タスクをプライベートサブネットに

- ① の VPC に **プライベートサブネット**（`PRIVATE_ISOLATED`）を足し、タスクをそこに移し、`assignPublicIp` を `false` にする
- 必要な **VPC エンドポイント**（ECR の api と dkr・S3 のゲートウェイ型・CloudWatch Logs・Secrets Manager）を作る。フックの Lambda は ALB を呼ぶので、置き場所を考える
- NAT ゲートウェイを使う方法とも、**費用**（03 章の表）を比べる（**どちらも費用が増えます**）

### 課題 8：Aurora DSQL で作り直す

- ③ を **Aurora DSQL** のクラスターに変え、アプリは **IAM の認証トークン**（boto3 の `generate_db_connect_admin_auth_token` など）で接続する
- DSQL では使えない PostgreSQL の機能（`BIGSERIAL` やアドバイザリーロックなど）を確かめ、`store.py` を直す
- VPC・DB のセキュリティグループ・Secrets Manager が要らなくなる点と、IAM の権限の付け方を比べる

### 課題 9：ECS Exec でコンテナの中に入る

- ⑩ のサービスに `enableExecuteCommand: true` を足し、Session Manager プラグインを入れて、`aws ecs execute-command --interactive --command "/bin/sh"` で動いているコンテナに入る
- コンテナの中で `env`（環境変数）を見て、**`DB_PASSWORD` がそのまま見える** ことを確かめる。だれに ECS Exec の権限を与えるべきかを考える

### 課題 10：ECS Express Mode と比べる

- AWS App Runner は、2026 年 4 月 30 日から **新規の受付を終了** しました。代わりとして案内されている **ECS Express Mode** で、同じイメージを動かしてみる
- Express Mode が自動で作るもの（ALB・オートスケーリング・HTTPS など）と、この教材で自分で作ったものを比べ、**何を自分で決めたいか** で使い分けを考える

### 課題 11：CDK とパイプラインの「イメージの取り合い」を解く

この教材の構成では、パイプラインがデプロイしたあとで、**タスク定義やサービスを変える `cdk deploy`**（例：環境変数を足す）をすると、CDK が持っている **最初のイメージ**（`FirstImageUri`）でタスク定義を作り直し、**古い版に戻ってしまう** ことがあります。

- 実際に、⑨ の `environment` に 1 つ足して `cdk deploy` し、画面の `version` がどうなるかを確かめる
- 対策を考えて実装する。例：①タスク定義の更新もパイプライン（`taskdef.json` を buildspec で作る）に任せる、②SSM パラメータに「今のイメージのタグ」を書き、CDK はそれを読む、③インフラの変更もパイプラインで行う（**CDK Pipelines**）

## 2. トラブルシューティング

### デプロイ（cdk deploy）

| 症状 | 主な原因 | 対処 |
|---|---|---|
| `This stack uses assets, so the toolkit stack must be deployed` | `cdk bootstrap` をしていない | 02 章の `npx cdk bootstrap` を実行する |
| `FirstImage` の作成で失敗（`初回のビルドが FAILED で終わりました`） | 初回のビルドでテストに落ちた・ECR へのログインや push に失敗した | **CodeBuild** → **ビルド履歴** で、失敗したビルドのログを見る。直してから `npx cdk deploy` をやり直す（失敗したスタックは自動でロールバックされる） |
| ECS のサービスの作成が 30 分以上終わらない | タスクが起動しない・ヘルスチェックに落ちる | **ECS** → サービス → **イベント** と、停止したタスクの **停止理由** を見る（下の「タスク」の表） |
| `Resource handler returned message: "... is not authorized to perform ..."` | 使っている IAM ユーザーやロールの権限が足りない | 講師に、権限の範囲を確認する |
| Aurora の作成で `The engine version ... is not available` | Aurora PostgreSQL の版が、そのリージョンで選べなくなった | `infra/lib/container-cicd-stack.ts` の ③ の `AuroraPostgresEngineVersion` を、コンソールで選べる新しい版に変える |

### タスク（ECS）

**ECS** → `container-cicd-service` → **タスク** → **停止済み** のタスクを開き、**停止理由** を見ます。

| 停止理由に出る言葉 | 主な原因 | 対処 |
|---|---|---|
| `CannotPullContainerError` | イメージを取れない（タスクが外に出られない・イメージがない） | `assignPublicIp` が `true` か、パブリックサブネットに置いているか。ECR にそのタグのイメージがあるか |
| `ResourceInitializationError: unable to pull secrets` | シークレットを取れない | タスク実行ロールの権限、外に出られるか |
| `exec format error` | CPU の種類が違う（x86 のイメージを arm64 で動かした） | イメージは CodeBuild（arm64）で作る。自分の PC で作ったイメージを push しない |
| `Essential container in task exited` | アプリが起動時に落ちた | **CloudWatch Logs** の `/ecs/container-cicd-app` で、Python のエラーを見る |
| `Task failed ELB health checks` | `/health` が 200 を返さない・起動が遅い | ログを見る。`BREAK_HEALTH` が `True` のままになっていないか（06 章） |

### パイプライン

| 症状 | 主な原因 | 対処 |
|---|---|---|
| push してもパイプラインが動かない | 違うブランチに push した | `git branch` で `main` か確かめる。`git push origin main` |
| `git: 'remote-codecommit' is not a git command` | venv が有効でない・git-remote-codecommit が入っていない | 02 章の手順で venv を有効にする |
| `fatal: unable to access ... 403` | 認証情報がない・期限切れ | `aws sts get-caller-identity` で確かめ、ログインし直す |
| Build が `docker build --target test` で失敗 | テストに落ちた | ビルドログで `FAILED` の行を探す（05 章） |
| Build が `toomanyrequests` で失敗 | Docker Hub の取得の回数制限 | Dockerfile の `FROM` を `public.ecr.aws/...` にしているか確かめる |
| Build が `tag invalid: The image tag ... already exists` | 同じタグで push しようとした（`IMMUTABLE`） | buildspec のタグにビルド番号が入っているか確かめる |
| Deploy が `Failed`（ロールバック） | 06 章のとおり、サーキットブレーカーかアラーム | `python status.py deploy` で理由を見る。アラームが `ALARM` のままなら、OK に戻ってから push し直す |
| Deploy が何度やっても、すぐにロールバックする | アラームが `ALARM` のまま | `traffic.py` を止め、5 分ほど待ってアラームが OK になってから push する |

### アプリ

| 症状 | 主な原因 | 対処 |
|---|---|---|
| 注文に 15〜30 秒かかる | Aurora が一時停止から再開している | 想定どおり（07 章）。2 回目からは速い |
| 注文すると `サーバーでエラーが起きました`（500） | Aurora の再開に時間がかかり、やり直しても接続できなかった | 少し待って、もう一度注文する。続く場合はログで `unhandled` の行を見る |
| 呼び出しボードの `キャッシュ: OFF` | Valkey に接続できない | ログで `cache` のエラーを見る。セキュリティグループ（6379〜6380）、`CACHE_HOST` |
| 画面が 503（ALB の画面） | 元気なタスクが 1 つもない | **ECS** のサービスのイベントと、ターゲットグループの **ターゲット** の状態を見る |
| テスト用の URL（:8080）でも、今の版しか見えない | デプロイ中でない | 想定どおり。テスト用のリスナーが新しい版に向くのは、デプロイ中の `TEST_TRAFFIC_SHIFT` から本番の切り替えまでの間だけ（06 章） |

### 後片付け

| 症状 | 主な原因 | 対処 |
|---|---|---|
| `cdk destroy` が `DELETE_FAILED` | 08 章 3 節の表 | 08 章 3 節の対処 |
| 削除したのに費用が増えている | 別のリージョンに作った・ほかのスタックが残っている | Cost Explorer で **リージョン** と **サービス** ごとに見る。**Billing** → **請求書** で、どのリソースか確かめる |

> [!TIP]
> ECS のデプロイが失敗した理由がよく分からないときは、ECS の **Action Logs**（サービスのデプロイやタスクの配置で ECS が何を判断したかの記録）を有効にすると、サーキットブレーカーが作動した理由や、タスクを置けなかった理由が詳しく分かります。

---

## ✅ チェックリスト

- [ ] 発展課題を 1 つ以上やってみた
- [ ] 困ったときに、**ECS のイベント**・**停止理由**・**CloudWatch Logs**・**CodeBuild のログ** のどれを見ればよいか分かる
- [ ] 終わったら、08 章の後片付けをした

## 💡 考えてみよう

- この教材で作った構成を、実際の学園祭で 2 日間使うとします。教材のままでは足りないもの、やりすぎなものを、それぞれ 3 つずつ挙げてみましょう。

<details>
<summary>解答例</summary>

- **足りないもの**：①HTTPS（スマホのブラウザで「保護されていない通信」と出る）、②厨房の画面のログイン（だれでも「受け渡し済み」にできてしまう）、③開場前のスケジュールでの増加と Aurora の最小の ACU（最初のお客さんが待たされる）。ほかに、テスト用のリスナーの絞り込み、WAF、アラームの通知先（SNS → メール）、DB のスナップショットなど。
- **やりすぎなもの**：①ブルー/グリーン（2 日間の本番中に新しい版を出すことはほとんどない。出すとしても、学園祭ならローリングで十分かもしれない）、②ElastiCache（注文が 1 分に数件なら、DB だけでも足りる。番号は DB のシーケンスでもよい）、③Aurora の 2 AZ に対応した VPC（2 日間ならシングル AZ でもよいかも）。ただし、「やりすぎ」は **学ぶため** には大切です。実際のシステムでは、**規模と費用と、止まったときの影響** を比べて、どこまでやるかを決めます。

</details>

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

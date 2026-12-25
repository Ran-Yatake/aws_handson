# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

## この章のゴール

- この教材の構成を、本番に近づけるための **次の一歩** を知る
- うまく動かないときに、**どこを見ればよいか** がわかる

---

## 1. 次の一歩：CI/CD とブルー/グリーン

この教材では、ビルド・push・リビジョンの作成・サービスの更新を **手で** 行いました。更新の回数が増えると、手作業はまちがいのもとになります。

応用編「**[コンテナで動く Web アプリと CI/CD を作ろう](../../container-cicd/README.md)**」では、コードを送るだけで、ビルドからデプロイまでが自動で進むパイプラインと、新旧の環境を丸ごと切り替える **ブルー/グリーンデプロイ** を学びます。この教材で出てきた言葉（タスク定義・サービス・ターゲットグループ）が、そのまま出てきます。

## 2. 発展課題

> [!WARNING]
> どの課題も、ALB や Fargate などの費用がかかります。試したら、その日のうちに片付けてください。

| # | 課題 | ヒント | 難しさ |
|---|---|---|---|
| 1 | **HTTPS にする** | ACM の証明書を ALB の 443 番のリスナーに付け、80 番は 443 番へリダイレクト。独自ドメインが必要。入門編「[Route 53・ACM・HTTPS](../../route53-acm-https/README.md)」 | ★★ |
| 2 | **秘密の値を安全に渡す** | Secrets Manager か Parameter Store（SecureString）の値を、タスク定義の **ValueFrom** で環境変数に入れる。取り出すのは **タスク実行ロール**。入門編「[KMS と Secrets Manager](../../kms-secrets-basics/README.md)」 | ★★ |
| 3 | **タスクをプライベートサブネットに置く** | パブリック IP をオフにし、**VPC エンドポイント**（`ecr.api`・`ecr.dkr`・`logs`・`ssm` と、**S3 のゲートウェイ**）か **NAT ゲートウェイ** を用意する。どちらも費用がかかる。入門編「[VPC のつなぎ方](../../vpc-connectivity/README.md)」 | ★★★ |
| 4 | **Fargate Spot を混ぜる** | サービスのコンピューティングオプションで **キャパシティプロバイダー戦略** を選び、`FARGATE` のベースを 1、`FARGATE_SPOT` の重みを大きくする | ★★ |
| 5 | **Graviton（ARM64）で動かす** | タスク定義のアーキテクチャを ARM64 に。**ARM64 用のイメージ** をビルドする必要がある。執筆時点の東京では、vCPU の料金が約 2 割安い | ★★★ |
| 6 | **動いているコンテナに入る（ECS Exec）** | サービスで ECS Exec をオンにし、**タスクロール** に `ssmmessages` の 4 つの権限を付ける。調査用。本番では使える人をしぼる | ★★ |
| 7 | **ECS Express Mode と比べる** | 同じイメージを Express Mode で動かし、自動で作られるものを、05・06 章で作ったものと見比べる | ★ |
| 8 | **定期的に動くバッチ** | 単発のタスクを **EventBridge Scheduler** で毎晩起動する | ★★ |
| 9 | **費用を下げる** | **Compute Savings Plans** は Fargate にも使える。入門編「[コスト最適化の基本](../../cost-optimization-basics/README.md)」 | ★ |

### Fargate Spot を使うときの考え方

- 最大 **70% 引き** ですが、AWS が容量を必要とすると **2 分前の通知** のあとに止められます。
- 止められるとき、コンテナに **SIGTERM** が届きます。`app/server.py` の `stopping` のログのように、**処理中のものを終わらせて止まる** 作りにします。
- Spot の空きがないとき、**自動でふつうの Fargate に置き換えてはくれません**。止まっては困る分は、`FARGATE` の **ベース** で確保します。

## 3. トラブルシューティング

まず見る場所は、この 4 つです。

1. サービスの **イベント** タブ（または `status.py`）
2. 停止したタスクの **停止理由**（**タスク** タブの表示を「停止済み」に切り替える）
3. CloudWatch Logs の **`/ecs/mamezo-web`**
4. ターゲットグループの **ターゲット** タブの、ヘルスステータスの詳細

### イメージと CloudShell（02・03 章）

| 症状 | よくある原因 | 対処 |
|---|---|---|
| `docker: command not found`／`Cannot connect to the Docker daemon` | CloudShell の環境が古い・起動直後 | **アクション** → **AWS CloudShell の再起動**。それでもだめならリージョンが東京か確かめる |
| `no space left on device` | Docker の容量がいっぱい | `docker system prune -a` |
| `no basic auth credentials`・`denied` | ログインの期限切れ（12 時間）・変数が空 | 03 章 4 の最初からやり直す |
| `name unknown: The repository … does not exist` | リポジトリ名・リージョンの違い | ECR の画面で名前を確かめる |
| `tag invalid … already exists` | イミュータブルなタグに上書きした | 新しいタグを付ける |

### タスク（04 章）

| 症状 | よくある原因 | 対処 |
|---|---|---|
| `ResourceInitializationError`（ECR に接続できない・タイムアウト） | **パブリック IP がオフ**、サブネットにインターネットへの道がない | パブリック IP をオンにして、もう一度実行する |
| `CannotPullContainerError … not found` | タグや URI のまちがい | ECR のイメージの URI をコピーし直す |
| `CannotPullContainerError … AccessDenied`／ログの `AccessDeniedException` | **タスク実行ロール** がない・権限がない | `mamezo-task-execution-role` と `AmazonECSTaskExecutionRolePolicy` を確かめる |
| `ResourceInitializationError … log group does not exist` | ロググループの名前の違い | `/ecs/mamezo-web` を作る。`awslogs-group` の値を確かめる |
| `exec format error` ですぐ止まる | イメージとタスクの **CPU の種類** が違う | どちらも x86_64 にする |
| ページが開かない（タイムアウト） | SG の「マイ IP」が変わった・`https` で開いた・ポートの書き忘れ | SG を「マイ IP」で更新し、`http://…:8000/` で開く |
| おすすめが `NoCredentialsError` | **タスクロール** がない | リビジョン 2 を使う |
| おすすめが `ClientError`（AccessDenied） | タスクロールのポリシーの ARN の違い | `parameter/mamezo/today`（`parameter` の後の `/` は 1 つ） |

### サービス・ALB・更新（05・06 章）

| 症状 | よくある原因 | 対処 |
|---|---|---|
| サービスの作成で、ターゲットグループが選べない | ターゲットタイプが **インスタンス**・VPC が違う・ALB につながっていない | ターゲットタイプ `ip` で作り直し、リスナーの転送先にする |
| ALB が **503** | 登録されたターゲットがない | タスクが実行中か、サービスにロードバランサーを設定したか |
| ALB が **504**、ターゲットが **Unhealthy（タイムアウト）** | タスクの SG が ALB の SG を許可していない | `mamezo-task-sg` の 8000 番のソース |
| タスクが起動と停止をくり返す | ヘルスチェックのパス・ポートの違い、猶予期間が短い | `/health`・8000・60 秒 |
| 最初のデプロイが失敗したまま戻らない | **戻る先（成功したデプロイ）がない** | 原因を直して更新するか、サービスを作り直す |
| 負荷をかけてもタスクが増えない | メトリクスの遅れ・負荷が足りない・デプロイ中 | 5 分待つ。`--workers 16` にする |
| タスクが減らない | 縮小はゆっくり（15 分ほど）・デプロイ中は縮小しない | 待つ |

### CDK（07 章）

| 症状 | よくある原因 | 対処 |
|---|---|---|
| `This stack uses assets, so the toolkit stack must be deployed` | ブートストラップをしていない | `npx cdk bootstrap` |
| `ImageBuild` のところで失敗する | CodeBuild のビルドの失敗 | **CodeBuild** のビルドのログを見る |
| `already exists` | 前に作ったものが残っている | 08 章の 1 と `leftovers.py` |

---

## ✅ チェックリスト

- [ ] 発展課題から、次に試したいものを 1 つ選んだ
- [ ] タスクが起動しないときに見る場所を 3 つ言える
- [ ] 確認テストに挑戦した

## 💡 考えてみよう

- まめぞう和菓子店のサイトを、ふだんは安く、でも止まらないように動かしたいです。Fargate と Fargate Spot を、どう組み合わせますか。
- タスクをプライベートサブネットに移すと、安全になる代わりに、何の費用が増えますか。

<details>
<summary>解答例</summary>

- 最低限の 2 個は、ふつうの **Fargate**（ベース 2）で動かし、混んだときに増える分を **Fargate Spot** にします。Spot が止められても、2 個は残るのでサイトは止まりません。アプリがステートレスで、SIGTERM できちんと止まることが前提です。
- **NAT ゲートウェイ** の時間とデータ量の料金か、**インターフェイス型 VPC エンドポイント** の時間（AZ ごと・種類ごと）とデータ量の料金が増えます（S3 のゲートウェイエンドポイントは無料）。一方、タスクのパブリック IPv4 アドレスの料金はなくなります。

</details>

## 📝 SAA 試験のポイント

- タスク定義の **シークレット**（ValueFrom）を取り出すのは **タスク実行ロール**。アプリが自分で API を呼んで取り出すなら **タスクロール**。
- **NAT なしのプライベートサブネット** で ECR を使う → `ecr.api`・`ecr.dkr` のインターフェイスエンドポイントと、**S3 のゲートウェイエンドポイント**。
- **Fargate Spot** は最大 70% 引き・2 分前の通知。**キャパシティプロバイダー** で通常の Fargate と混ぜられる。
- **Compute Savings Plans** は、EC2・**Fargate**・Lambda に使える。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [確認問題 →](quiz.md)

## この章のゴール

- GitHub Actions と AWS CodePipeline を比べて、選べる
- もっと安全に、もっと便利にする方法を知っている
- 困ったときに、表から原因を探せる

---

## 1. GitHub Actions と CodePipeline

AWS にも、CI/CD のためのサービスがあります。**AWS CodePipeline**（流れを決める）と **AWS CodeBuild**（テストや組み立てをする）です。[コンテナで動く Web アプリと CI/CD](../../container-cicd/README.md) では、こちらを使っています（[05 章](../../container-cicd/docs/05-cicd-pipeline.md)）。

| くらべる点 | GitHub Actions（この教材） | CodePipeline + CodeBuild（container-cicd） |
|---|---|---|
| 動く場所 | GitHub のランナー | 自分の AWS アカウントの中 |
| AWS の権限 | OIDC で、外から借りる | サービスに付けた IAM ロール。外から入る入口がない |
| プルリクエストとのつながり | とても強い。結果が同じ画面に出る | できるが、設定が要る |
| 部品 | 公開のアクションがたくさんある。**選ぶ目と、守りが必要** | AWS が用意したものが中心 |
| 承認 | environment。無料プランでは公開リポジトリだけ | 手動承認のステージ。プランによる制限はない |
| VPC の中のものを使う | そのままでは届かない | CodeBuild を VPC の中で動かせる |
| 記録 | GitHub の中。AWS での操作は CloudTrail | AWS の中にまとまる |
| 料金 | 公開は無料。非公開は、無料の枠を超えた分だけ | 動いた時間と、アクションの実行時間の分 |

どちらが上、ということはありません。選ぶときの目安です。

- コードが GitHub にあり、チームが GitHub で仕事をしている → **GitHub Actions**
- 外から AWS に入る道を作りたくない、VPC の中で組み立てたい、操作の記録を AWS にまとめたい → **CodePipeline**
- 両方のよいところを使う → テストは GitHub Actions、本番へのデプロイは CodePipeline、と分ける。または、**CodeBuild を GitHub Actions のランナーとして使う** 方法もある

## 2. 発展課題

### 課題 1：同じことを 2 回書かない（★☆☆）

`deploy-staging` と `deploy-production` は、ほとんど同じです。**再利用できるワークフロー**（reusable workflow）にまとめてみましょう。

- `.github/workflows/deploy-env.yml` を作り、`on: workflow_call` で、環境の名前を `inputs` として受け取る
- `deploy.yml` から、`uses: ./.github/workflows/deploy-env.yml` で 2 回呼ぶ
- `permissions` は、**呼ぶ側にも** 書く必要がある

できたら、信頼ポリシーに **`job_workflow_ref`** の条件を足してみてください。「このワークフローのファイルから動いたときだけ」と、さらにしぼれます。

### 課題 2：ロックファイルに変える（★☆☆）

06 章 3 節の `gh actions-lock` を使って、SHA の固定から、ロックファイルに変えてみましょう。

- `gh actions-lock --verify` は、ワークフローとロックファイルがずれていないかを調べる
- 変えたあとは、`check_workflows.py` が `PIN` の警告を出すようになる。どうしてか、考えてみよう（この道具は、ロックファイルを知らないため）

### 課題 3：構成の変化に気付く（★★☆）

だれかがコンソールで直接設定を変えると、コードと本物がずれます。これを **ドリフト** といいます。

- `schedule` で、毎朝 1 回動くワークフローを作る
- `npx cdk drift --fail` で、ずれがあれば失敗にする
- ドリフトの検出には、テンプレートを読むより広い権限が要る。`kujira-gha-diff` を広げるのではなく、**`main` からだけ使える、別のロール** を作る。なぜだろう？

### 課題 4：アクセス許可の境界を付ける（★★☆）

06 章 9 節の「IAM ロールを作れる人は、強くなれる」をふさぎます。

- 「S3・Lambda・ログのほかは、使えない」という境界のポリシーを、`infra/` に作る
- `cfn-exec` のポリシーの `iam:CreateRole` などに、「この境界が付いているときだけ」という条件（`iam:PermissionsBoundary`）を付ける
- お店の CDK アプリで、`PermissionsBoundary.of(this).apply(…)` を使い、すべてのロールに境界を付ける

境界を外す操作（`iam:DeleteRolePermissionsBoundary`）を許可しないことも、忘れないでください。

### 課題 5：環境ごとにアカウントを分ける（★★★）

いちばん確実な守り方です。考え方は [複数アカウントを安全に管理しよう](../../multi-account-governance/README.md) で学べます。

- 本番用のアカウントにも、土台（`infra/`）とブートストラップを用意する
- リポジトリの Secrets の `AWS_ACCOUNT_ID` は、検証用のアカウントのまま残す（プルリクエストの `diff` が使う）。**`production` の environment の Secrets** に、同じ名前で本番用のアカウント ID を入れる。同じ名前があると、environment のほうが優先される
- ワークフローは、1 行も変えずにすむはず。確かめてみよう

### 課題 6：検証環境を、関係者だけに見せる（★★☆）

- CloudFront Functions で、パスワード（Basic 認証）を求める。**パスワードをコードに書かない** 方法も考える
- または、AWS WAF で、学校や会社の IP アドレスだけに限る（WAF は、置いておくだけで月額がかかる）

### 課題 7：出し方を、もっとやさしくする（★★★）

いまは、承認すると、すべてのお客さんに一度に出ます。Lambda には、新しい版に **10% だけ** 流し、問題がなければ全部を切り替える方法があります（AWS CodeDeploy を使ったカナリアリリース）。[わざと壊して学ぶ障害訓練](../../chaos-drill/README.md) の「止める条件」と合わせて考えてみてください。

## 3. トラブルシューティング

### GitHub

| 症状 | 原因 | 対処 |
|---|---|---|
| push しても、Actions に何も出ない | `.github` がコピーされていない。フォルダの名前が違う | `.github/workflows/` が GitHub の画面で見えるか確かめる（02 章 7 節） |
| `Invalid workflow file` | YAML の書きまちがい | 出ている行の、字下げと `:` を見る（03 章 8 節） |
| Required reviewers が画面にない | リポジトリが非公開 | 公開にするか、有料のプランを使う（01 章 7 節） |
| 承認していないのに、本番に出てしまった | `production` の environment を作る前に動かし、守りのないものが自動でできた | **Settings** → **Environments** で、承認とブランチの決まりを付ける（04 章 3 節） |
| `Branch "…" is not allowed to deploy to staging` | `main` 以外から動かした | 正しい動き。`main` から動かす |
| プルリクエストが、`test` を待ったままマージできない | ルールセットの検査の名前と、ジョブの名前が違う | 名前をそろえる（03 章 5 節） |
| デプロイのジョブが、いつも飛ばされる | `DEPLOY_ENABLED` がない。`true` の打ちまちがい。Secrets のほうに入れた | **Variables** タブに `true` で作る |
| `diff` だけが飛ばされる | フォークか、Dependabot のプルリクエスト。または上と同じ | フォークと Dependabot なら、正しい動き |
| プルリクエストを作っても、検査が始まらない | `main` とぶつかっている（conflict） | プルリクエストの画面の **Resolve conflicts** で直す。直すと動き出す |
| 成果物が見つからない | 保存の期間が切れた。または、番号が違う | `release.yml` には、30 日以内の実行の番号を入れる |
| `git push` で 403 や 404 になる | 別のアカウントでサインインしている | Windows は **資格情報マネージャー**、Mac は **キーチェーンアクセス** で、GitHub の古い情報を消してやり直す |

### OIDC と権限

| 症状 | 原因 | 対処 |
|---|---|---|
| `Not authorized to perform sts:AssumeRoleWithWebIdentity` | 信頼ポリシーと、トークンが合わない | 07 章 3 節の順番で見比べる |
| `Did you mean to set the id-token permission?` | ジョブに `id-token: write` がない | ジョブの `permissions` を見る |
| ロールの ARN が正しくない、というエラー | Secrets の `AWS_ACCOUNT_ID` がない。名前の打ちまちがい | Secrets に入れ直す（04 章 10 節） |
| `EntityAlreadyExists`（土台のデプロイ） | GitHub の OIDC プロバイダーが、もうある | `createOidcProvider` を `false` にする（04 章 5 節） |
| `MalformedPolicyDocument`（信頼ポリシー） | GitHub を信頼するのに、`sub`（または `job_workflow_ref`）の条件がない | `sub` をしぼる。IAM が守ってくれた |
| `could not be used to assume … Proceeding anyway` のあとに、権限のエラー | ブートストラップをしていない。qualifier が違う | 04 章 8 節の 2 つのコマンドを、両方実行したか確かめる |
| `… is not authorized to perform: … ` （CloudFormation のイベント） | `cfn-exec` のポリシーに、必要な権限がない | `infra/lib/github-foundation-stack.ts` の ⑥ に足す（07 章 5 節） |

> [!NOTE]
> `cfn-exec` の権限を、この教材のとおりにしぼっても足りず、授業が止まってしまったときの、最後の手段です。`npx cdk bootstrap …` の `--cloudformation-execution-policies` を `arn:aws:iam::aws:policy/AdministratorAccess` にして実行し直すと、CDK のふつうの設定になります。**学習用のアカウントだけ** で行い、何が足りなかったのかを、イベントの画面から控えておいてください。

### AWS とサイト

| 症状 | 原因 | 対処 |
|---|---|---|
| CloudFront が作れない（`Your account must be verified`） | 新しいアカウントの確認が、終わっていない | AWS サポートに連絡する（アカウントと請求の相談は無料） |
| サイトが 403 になる | S3 にファイルがない | デプロイの最後まで成功しているか見る。`index.html` があるか確かめる |
| API が 403 になる | Lambda の関数 URL を、直接開いている | CloudFront の URL の `/api/health` を使う |
| API が 502 になる | Lambda の中のエラー | `aws logs tail /aws/lambda/kujira-shop-staging-menu --since 30m` |
| 新しい版にならない | ブラウザの古い写し | `Ctrl + Shift + R`（Mac は `Cmd + Shift + R`）。`/version.json` を見る |
| `cdk` が別のリージョンに作ろうとする | 自分のパソコンの設定が東京でない | `aws configure set region ap-northeast-1` |

## 4. もっと学ぶために

| 資料 | 内容 |
|---|---|
| [Secure use reference（GitHub）](https://docs.github.com/en/actions/reference/security/secure-use) | ワークフローを安全に書くための公式の手引き |
| [OpenID Connect reference（GitHub）](https://docs.github.com/en/actions/reference/security/oidc) | `sub` の形の一覧 |
| [OIDC フェデレーション用のロールを作成する（AWS）](https://docs.aws.amazon.com/ja_jp/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html) | 信頼ポリシーの公式の説明 |
| [configure-aws-credentials](https://github.com/aws-actions/configure-aws-credentials) | この教材で使った、AWS 公式のアクション |
| [CDK のブートストラップ（AWS）](https://docs.aws.amazon.com/ja_jp/cdk/v2/guide/bootstrapping.html) | 作られるロールと、設定のしかた |

---

## ✅ チェックリスト

- [ ] GitHub Actions と CodePipeline の違いを、3 つ言える
- [ ] 発展課題を 1 つ以上選んで、やり方を考えた
- [ ] [確認問題](quiz.md) を解いた

## 💡 考えてみよう

1. 発展課題 3 で、`kujira-gha-diff` の権限を広げずに、別のロールを作るのはなぜでしょうか？
2. あなたのチームが、これから新しいサービスを作ります。CI/CD は、いつ用意するのがよいでしょうか？

<details>
<summary>解答例</summary>

1. `kujira-gha-diff` は、**まだだれも確かめていないコード** が使えるロールだからです。読むだけの権限でも、広げると、設定や中身を外に持ち出せるようになります。`main` に入った、確かめずみのコードだけが使えるロールとは、分けておきます。
2. **最初** です。中身がまだ「こんにちは」と出るだけのうちに、本番まで通る道を作ります。小さいうちは、つまずいても原因がすぐ分かります。大きくなってから自動化しようとすると、手作業でしか分からない手順がたくさん見つかり、ずっと大変になります。

</details>

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [確認問題 →](quiz.md)

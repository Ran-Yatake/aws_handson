# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 最初のワークフロー →](03-first-workflow.md)

## この章のゴール

- 必要なツールが入っていて、AWS と GitHub の両方を使える
- お店のサイトのテストを、自分のパソコンで動かせる
- 自分の **公開リポジトリ** を作り、最初の push をした
- 公開リポジトリに入れてはいけないものを知っている

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 学習用。講師の指示に従う | ― |
| GitHub アカウント | 無料プランでよい | ― |
| Git | 2.30 以上 | `git --version` |
| Node.js | **24**（ワークフローと同じ版） | `node --version` |
| AWS CLI | v2（新しいもの） | `aws --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| エディタ | VS Code など | ― |

入っていないものは、それぞれの公式サイトから入れてください。

> [!IMPORTANT]
> Node.js は **24** にそろえてください。テストの動かし方が、版によって変わるためです。「自分のパソコンでは動くのに、GitHub では失敗する」という困りごとの多くは、版の違いから起きます。

> [!TIP]
> Mac では、`python` の代わりに `python3` と打ってください。

## 2. GitHub アカウントを用意する

まだ持っていなければ、[GitHub](https://github.com/) で作ります。

コードを公開する人には、**2 要素認証**（パスワードのほかに、スマートフォンなどで本人を確かめるしくみ）が求められます。右上の自分のアイコン → **Settings** → **Password and authentication** で設定できます。**復旧用のコード**（recovery codes）は、なくさない場所に保存してください。

GitHub の画面は英語です。この教材では、ボタンやメニューの名前を英語のまま書きます。

> [!NOTE]
> 仕事や学校のリポジトリに参加しているアカウントでも実習できます。ただし、学生の実習だと分かる名前のリポジトリを、**自分の個人アカウントの下に** 作ってください。組織（Organization）の下に作ると、組織の決まりで動かないことがあります。

## 3. 教材フォルダを用意する

講師から配られた `github-actions-cicd` フォルダを、作業する場所に置きます。ターミナルを開いて、そのフォルダに移動します。

```bash
cd github-actions-cicd
```

このあと「**教材フォルダ**」と書いたら、ここのことです。

## 4. AWS の認証情報を設定する

自分のパソコンから AWS を操作できるようにします。使うのは、土台を作る 04 章と、片付けの 08 章です。

- **IAM Identity Center を使う場合**：`aws configure sso` で設定し、`aws sso login` でサインイン
- **コンソールのサインイン情報を使う場合**：`aws login`（AWS CLI 2.32.0 以上）

どちらも、しばらくすると切れる **一時的な認証情報** です。この教材では、**アクセスキーは作りません**。

設定できたら、2 つのコマンドで確かめます。

```bash
aws sts get-caller-identity
aws configure get region
```

1 つ目は、12 桁のアカウント ID と、自分の名前が出れば成功です。2 つ目は **`ap-northeast-1`**（東京）と出ることを確かめます。違うときは、次のように直します。

```bash
aws configure set region ap-northeast-1
```

> [!IMPORTANT]
> この実習では、IAM のロールやポリシーを作ります。そのため、自分のユーザーには **管理者に近い権限** が必要です。学習用のアカウントで行ってください。GitHub Actions に渡す権限のほうは、04 章で小さくしぼります。

## 5. 予算アラートを設定する（強く推奨）

使いすぎに気付けるように、**AWS Budgets** で予算アラートを作ります。

1. AWS のコンソールで **Billing and Cost Management** → **予算** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 金額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作ります。

学校や会社のアカウントで、この画面を開けないときは、講師に確認してください。

## 6. Python の仮想環境を用意する

`tools/` フォルダのスクリプトのために、**仮想環境**（この教材だけの Python の置き場所）を作ります。

```bash
cd tools
python -m venv .venv
```

有効にします。

**Windows（PowerShell）**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Mac / Linux**

```bash
source .venv/bin/activate
```

先頭に `(.venv)` と出たら、パッケージを入れて、教材フォルダに戻ります。

```bash
pip install -r requirements.txt
cd ..
```

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と出たら、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度試してください。ターミナルを新しく開いたときは、毎回 仮想環境を有効にします。

## 7. お店のコードを、自分のフォルダにコピーする

教材フォルダの `sample-app` を、教材フォルダの **外** にコピーします。これが、あなたのリポジトリの中身になります。

教材フォルダにいることを確かめて、実行します。

**Windows（PowerShell）**

```powershell
Copy-Item -Recurse -Force sample-app "$HOME\kujira-gelato"
cd "$HOME\kujira-gelato"
```

**Mac / Linux**

```bash
cp -R sample-app "$HOME/kujira-gelato"
cd "$HOME/kujira-gelato"
```

このあと「**お店のフォルダ**」と書いたら、`kujira-gelato` のことです。

> [!IMPORTANT]
> 名前が `.` で始まるファイルとフォルダ（`.github`・`.gitignore`・`.gitattributes`）も、コピーされていることを確かめてください。エクスプローラーや Finder では、見えないことがあります。`.github` がないと、GitHub Actions は動きません。
>
> - PowerShell：`Get-ChildItem -Force`
> - Mac / Linux：`ls -a`

中身は、次のようになっています。

```text
kujira-gelato/
├── .github/
│   ├── dependabot.yml        ← 部品の更新を提案してもらう設定（06 章）
│   └── workflows/
│       ├── pr.yml            ← プルリクエストの検査（03・05 章）
│       ├── deploy.yml        ← 検証環境 → 承認 → 本番環境（05 章）
│       ├── release.yml       ← 前の版を本番に出す（07 章）
│       └── show-claims.yml   ← OIDC のトークンの中身を見る（04 章）
├── bin/・lib/                ← AWS の構成（CDK）
├── lambda/menu/              ← API。メニューは flavors.json に書いてある
├── site/                     ← サイトの HTML・CSS・JavaScript
├── scripts/                  ← ワークフローから呼ぶスクリプト
└── test/                     ← テスト
```

## 8. 手元でテストを動かす

GitHub に置く前に、自分のパソコンで動かします。お店のフォルダで実行します。

```bash
npm ci --ignore-scripts
npm run typecheck
npm test
npx cdk synth --quiet
```

| コマンド | すること |
|---|---|
| `npm ci` | `package-lock.json` に書かれた **とおりの版** の部品を入れる。`npm install` と違って、版を勝手に変えない |
| `--ignore-scripts` | 部品に付いている「入れたときに動くプログラム」を、動かさない（理由は 06 章） |
| `npm run typecheck` | TypeScript の型のまちがいを調べる |
| `npm test` | テストを動かす |
| `npx cdk synth` | CDK のコードから、CloudFormation のテンプレートを作る。**AWS にはつながない** |

テストの最後が、次のようになれば成功です。

```text
ℹ tests 16
ℹ pass 16
ℹ fail 0
```

> [!NOTE]
> `npm ci` のあとに `vulnerabilities`（弱点）の知らせが出ることがあります。開発の道具が使っている部品の話で、実習は進められます。言われるまま `npm audit fix --force` を実行すると、版が大きく変わって動かなくなることがあるので、ここでは実行しません。部品の更新のしかたは、06 章で扱います。

どんなテストがあるか、`test/` をのぞいてみましょう。

| ファイル | 調べること |
|---|---|
| `menu.test.mjs` | API。値段は 1 円以上の整数か、知らない場所を聞かれたら 404 を返すか、など |
| `site.test.mjs` | サイト。検証環境のときだけ、黄色い帯を出すか、など |
| `shop-stack.test.ts` | AWS の構成。バケットが非公開か、検証環境と本番環境が同じ形か、など |

どれも AWS につながずに、数秒で終わります。**速くて、お金がかからず、何度でも動かせる** ことが、自動化しやすいテストの条件です。

## 9. 公開リポジトリを作る

### GitHub で箱を作る

1. GitHub の右上の **＋** → **New repository** を選びます。
2. **Owner** は自分の名前、**Repository name** は **`kujira-gelato`** にします。
3. **Visibility** は **Public** を選びます（承認の機能を無料で使うため。01 章）。
4. README・.gitignore・ライセンスは **追加しません**。コピーしたファイルと、ぶつかるためです。
5. ハッシュの方式（hash algorithm）を選べる場合は、最初に選ばれている **SHA-1** のままにします。
6. **Create repository** を選びます。

### 最初の push

お店のフォルダで実行します。`YOUR_NAME` は、自分の GitHub のユーザー名に変えてください。

```bash
git init -b main
git add .
git status
```

`git status` に、`node_modules` や `cdk.out` が **出ていない** ことを確かめます（`.gitignore` が効いています）。`.github/workflows/` のファイルが **出ている** ことも確かめます。

```bash
git commit -m "くじら坂ジェラートのサイトを追加"
git remote add origin https://github.com/YOUR_NAME/kujira-gelato.git
git push -u origin main
```

初めてのときは、ブラウザが開いて GitHub へのサインインを求められます。画面のとおりに進めてください。

> [!NOTE]
> `git commit` で「Please tell me who you are」と出たら、名前とメールアドレスを設定します。ここに書いたものは、**コミットに残り、公開されます**。GitHub の **Settings** → **Emails** で **Keep my email addresses private** を選ぶと、代わりに使える `noreply` のアドレスが表示されるので、それを使いましょう。
>
> ```bash
> git config --global user.name "表示してよい名前"
> git config --global user.email "GitHub の画面に出た noreply のアドレス"
> ```

ブラウザでリポジトリを開き、ファイルが並んでいれば成功です。

### もう、何かが動いている

リポジトリの **Actions** タブを開いてみてください。「**デプロイ**」という名前の実行が、始まっているはずです。`main` に push したので、`deploy.yml` が動いたのです。

- `build` … 緑のチェックになる
- `deploy-staging`・`deploy-production` … 灰色で **飛ばされる**（skipped）

まだ AWS とつながっていないので、デプロイの部分は動かないようにしてあります。**`DEPLOY_ENABLED` という変数が `true` のときだけ** デプロイする決まりです。05 章で、自分でスイッチを入れます。

> [!NOTE]
> **Pull requests** タブに、**Dependabot** という名前のプルリクエストが、いくつか届くことがあります。`.github/dependabot.yml` を push すると、すぐに部品の新しい版を調べ始めるためです。故障ではありません。06 章 4 節で見方を学ぶまで、**マージせずに置いておいて** ください。

## 10. 公開リポジトリで気を付けること

> [!CAUTION]
> 一度 push したものは、あとから消しても **履歴に残ります**。だれかがすでに写しているかもしれません。鍵やパスワードを push してしまったら、消すことより先に、**その鍵を使えなくする** ことが必要です。

| 入れないもの | 理由 |
|---|---|
| AWS の認証情報、パスワード、トークン | 自動で探している人たちがいて、数分で見つかることがある |
| 本物の氏名・電話番号・学校名・勤め先 | 消しても残る |
| AWS のアカウント ID | 秘密の値ではないが、わざわざ広める必要もない。この教材では GitHub の Secrets に入れて、記録に出ないようにする（04 章） |

ワークフローの **ログも公開** されます。「画面に出しただけ」でも、公開したのと同じです。

> [!TIP]
> 公開リポジトリでは、GitHub が、鍵らしい文字列の入った push を止めてくれることがあります（push protection）。助かりますが、すべてを見つけられるわけではありません。

---

## ✅ チェックリスト

- [ ] `node --version` が 24 で始まる
- [ ] `aws sts get-caller-identity` が成功し、リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] お店のフォルダで、テストが 16 個すべて通った
- [ ] 公開リポジトリ `kujira-gelato` に、`.github` を含めて push した
- [ ] Actions タブで、`build` が成功し、デプロイのジョブが飛ばされたことを見た

## 💡 考えてみよう

1. `npm ci` と `npm install` の、どちらを自動化で使うべきでしょうか？ なぜでしょうか？
2. リポジトリを **非公開** にすれば、鍵を入れてもよいでしょうか？

<details>
<summary>解答例</summary>

1. `npm ci` です。`package-lock.json` のとおりの版だけを入れ、食い違いがあればエラーで止まります。`npm install` は、書き方によっては新しい版を入れることがあり、「昨日は通ったのに、今日は失敗する」原因になります。
2. いいえ。非公開でも、参加している人の全員が読めます。パソコンに写したものから、もれることもあります。あとから公開に変えると、履歴の中の鍵も公開されます。鍵は、リポジトリの外（専用の保管場所）に置くか、OIDC のように **そもそも置かない** 方法を選びます。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 最初のワークフロー →](03-first-workflow.md)

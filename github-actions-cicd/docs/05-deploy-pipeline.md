# 05 検証・承認・本番

[← 04 OIDC で AWS とつなぐ](04-oidc.md) ｜ [目次](../README.md) ｜ [次へ：06 CI/CD を守る →](06-security.md)

## この章のゴール

- `main` へのマージから本番までを、自動と承認で通せる
- 「1 回だけ作って、同じものを両方に出す」意味を説明できる
- プルリクエストに出る差分を読んで、何が変わるかを予想できる
- 同時に 2 つのデプロイが動かないようにする理由を説明できる

---

> [!NOTE]
> この章で、AWS にサイトができます（S3・CloudFront・Lambda を 2 組）。時間ごとに料金がかかるものはなく、実習の範囲なら **数円〜数十円** が目安です。途中で中断しても大丈夫ですが、使い終わったら 08 章で片付けてください。

## 1. deploy.yml を読む

お店のフォルダの `.github/workflows/deploy.yml` を開きます。3 つのジョブが、`needs` でつながっています。

```text
build ──→ deploy-staging ──→（承認）──→ deploy-production
```

`needs: build` は、「`build` が成功したら始める」という意味です。前のジョブが失敗すると、うしろは動きません。

### ① いつ動くか

```yaml
on:
  push:
    branches: [main]
```

`main` が新しくなったときだけです。プルリクエストのマージも、`main` への push の 1 つです。

### ② 1 回だけ作る

`build` ジョブは、テストをしてから `cdk synth` で一式を作り、**成果物** として保存します。

```yaml
      - name: テンプレートを作る（版の番号はコミットの ID）
        run: npx cdk synth --quiet -c version="$GITHUB_SHA"

      - name: 成果物として保存する
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: cdk-out
          path: cdk.out
          if-no-files-found: error
          retention-days: 30 # この日数の間は、前の版として本番に出し直せる
```

`GITHUB_SHA` は、コミットの ID です。これを **版の番号** として、API とサイトの両方に入れています。「いま動いているのは、どのコミットか」が、いつでも分かります。

### ③ 検証環境へ

```yaml
  deploy-staging:
    needs: build
    if: vars.DEPLOY_ENABLED == 'true'
    environment:
      name: staging
      url: ${{ steps.deploy.outputs.site-url }}
    permissions:
      contents: read
      id-token: write
```

`if` が、02 章から気になっていたスイッチです。リポジトリの変数 `DEPLOY_ENABLED` が `true` のときだけ動きます。

`environment` を書いたので、04 章で作った staging の決まり（`main` だけ）が効き、`sub` が `environment:staging` になります。

### ④ 同時に動かさない

```yaml
    concurrency:
      group: deploy-staging
      cancel-in-progress: false
```

5 節でくわしく見ます。

### ⑤ 認証情報をもらう

```yaml
      - name: AWS のロールを引き受ける
        uses: aws-actions/configure-aws-credentials@789683517d297d8e6dae7a179e3ab5483a61a739 # v6.3.3
        with:
          role-to-assume: arn:aws:iam::${{ secrets.AWS_ACCOUNT_ID }}:role/kujira-gha-staging
          aws-region: ap-northeast-1
          mask-aws-account-id: true
```

AWS が公式に出しているアクションです。04 章 1 節の、1〜5 の流れを全部してくれます。鍵を書く場所は、どこにもありません。

ステップの **順番** にも意味があります。`npm ci`（部品を入れる）を先に終わらせてから、認証情報をもらっています。部品の中に悪いプログラムがまぎれていても、そのときはまだ、AWS の認証情報がありません。

### デプロイする

`scripts/deploy.sh` の中心は、この 1 行です。

```bash
npx cdk deploy "$stack" --app cdk.out --require-approval never --progress events --outputs-file outputs.json
```

| 指定 | 意味 |
|---|---|
| `--app cdk.out` | TypeScript のコードを動かし直さず、**できあがっているもの** を使う |
| `--require-approval never` | 途中で `(y/n)?` と聞かない。答える人がいないため。確かめるのは、プルリクエストと承認で行う |
| `--outputs-file` | サイトの URL などの出力を、ファイルに書く |

### ⑥ 外から確かめる

`cdk deploy` が成功しても、サイトが正しく動いているとは限りません。`scripts/smoke-test.mjs` が、インターネットの側からサイトを開いて確かめます。

- トップページに、店の名前があるか
- サイトのファイルと API の **両方が、いま出した版** になっているか
- API が、正しい環境で動いているか
- メニューが 1 品以上あるか

このような、「まず煙が出ていないかを見る」軽い確認を、**スモークテスト** といいます。すぐに反映されないこともあるので、間をあけて 10 回まで試します。

### ⑦ 本番環境へ

`deploy-production` は、`deploy-staging` とほとんど同じです。違うのは、`environment` が `production` になっていることと、使うロールだけです。**承認の処理は、どこにも書いてありません**。environment の設定が、始まる前に止めてくれます。

## 2. 1 回だけ作る、という決まり

![1 回だけ作って、同じものを出す](../images/build-once.svg)

「検証環境用」と「本番環境用」を、別々に作る方法もあります。でも、それでは困ることがあります。

- 作る間に、部品の新しい版が出て、**中身が変わる** かもしれない
- 本番用を作るときだけ、失敗するかもしれない
- 「検証環境で確かめた」と言っても、**本番に出るのは別のもの** になる

そこで、この教材では、1 回の `cdk synth` で **両方の環境のテンプレート** を作っておき、同じ成果物から、順番に出します。

では、環境ごとに違うところは、どうするのでしょうか。

| 違うもの | どこで変えているか |
|---|---|
| 名前、使うロール | CDK のコードで、スタックごとに決める |
| 検証環境の黄色い帯 | サイトのファイルは **まったく同じ**。ブラウザが API に環境を聞いて、出すかどうかを決める |
| 検索サイトにのせない設定 | CloudFront が、検証環境でだけヘッダーを付ける |

サイトのファイルに「検証環境用」「本番環境用」の 2 種類を作らないのが、ポイントです。

> [!TIP]
> `test/shop-stack.test.ts` には、「検証環境と本番環境は、**同じ種類のものを同じ数だけ** 作る」というテストがあります。環境の差が、知らないうちに広がるのを防ぎます。

## 3. スイッチを入れて、最初のデプロイ

### 3-1. DEPLOY_ENABLED を true にする

1. リポジトリの **Settings** → **Secrets and variables** → **Actions** を開きます。
2. **Variables** タブ（Secrets の隣）で **New repository variable** を選びます。
3. **Name** は **`DEPLOY_ENABLED`**、**Value** は **`true`** にして、**Add variable** を選びます。

**Secret** と **Variable** の違いは、ログでかくすかどうかです。見られても困らない設定は、Variable に入れます。あとで画面から値を確かめられるので、まちがいにも気付きやすくなります。

### 3-2. 新しい味を加える

冬だけの味「**塩キャラメル**」を加えます。お店のフォルダで、ブランチを作ります。

```bash
git switch main
git pull
git switch -c salt-caramel
```

`lambda/menu/flavors.json` の最後に、1 行足します。**前の行の最後に `,` を付ける** のを忘れないでください。

```json
  { "id": "ichigo", "name": "つぶつぶいちご", "description": "果肉が半分", "price": 500 },
  { "id": "salt-caramel", "name": "塩キャラメル", "description": "冬だけの味", "price": 520 }
]
```

手元でテストしてから、push します。

```bash
npm test
git add lambda/menu/flavors.json
git commit -m "冬の味に塩キャラメルを加える"
git push -u origin salt-caramel
```

プルリクエストを作ります。今度は、`test` のあとに **`diff`** も動きます。プルリクエストのロール（`kujira-gha-diff`）で、AWS にあるテンプレートを読みにいくのです。

`diff` のログには、「KujiraShop-staging は、まだありません。すべて新しく作られます。」と出ます。そのあとに、`[+]` の行が並びます。これから作られるものの一覧です。

> [!NOTE]
> `diff` が `Not authorized to perform sts:AssumeRoleWithWebIdentity` で失敗したら、信頼ポリシーとトークンが合っていません。07 章 3 節の順番で調べてください。よくあるのは、`infra/cdk.json` の番号のまちがいと、`AWS_ACCOUNT_ID` の打ちまちがいです。

### 3-3. マージして、見守る

プルリクエストをマージし、**Actions** タブで「デプロイ」の実行を開きます。

1. `build` … 1〜3 分
2. `deploy-staging` … 初めては **5〜10 分**。CloudFront を世界中に配る準備に時間がかかります
3. `deploy-production` … **Waiting**（承認待ち）で止まる

`deploy-staging` のログを開くと、「AWS のロールを引き受ける」のあとに、CloudFormation が作っているものが、1 行ずつ流れていきます。アカウント ID が `***` になっていることも、確かめてください。

### 3-4. 検証環境を見る

実行の画面で、`deploy-staging` の箱に出ている URL（`https://….cloudfront.net`）を開きます。

- 上に、黄色い帯「検証環境です。お客さまには見せないでください。」が出ている
- メニューに「塩キャラメル」がある
- いちばん下に、版の番号が出ている。コミットの ID の先頭 7 文字と同じ

URL のうしろに `/api/health` を付けて、API も見てみましょう。

```json
{"status":"ok","environment":"staging","version":"1a2b3c4d…"}
```

> [!NOTE]
> 検証環境の URL も、知っていればだれでも開けます。検索サイトにはのらないようにしてありますが、秘密の場所ではありません。発表前の情報を置くなら、パスワードや、つなげる場所の制限が必要です（09 章）。

### 3-5. 承認して、本番に出す

確かめたら、承認します。

1. 実行の画面の上に出ている、確認の知らせから **Review deployments** を選びます。
2. **production** にチェックを入れます。
3. コメントに「検証環境で、塩キャラメルの表示を確かめた」のように書きます。
4. **Approve and deploy** を選びます。

本番の初めてのデプロイも、5〜10 分かかります。終わったら `deploy-production` の URL を開きます。**黄色い帯が出ていない** ことを確かめてください。

おめでとうございます。鍵を 1 つも置かずに、プルリクエストから本番までがつながりました。

> [!TIP]
> リポジトリの最初のページの右側に **Deployments** という欄ができています。いつ、どのコミットが、どの環境に出たのかの記録です。01 章の「いま本番で動いているのは、どの版？」に、もう答えられます。

### 承認するとき、何を見るか

承認は、ボタンを押す作業ではなく、**判断** です。次のことを確かめてから押します。

- [ ] 検証環境で、変えたところを **自分の目で見た**
- [ ] 前に本番へ出してから、**どのプルリクエストが入ったか** を知っている
- [ ] おかしくなったときの **戻し方** を知っている（07 章）
- [ ] いま出してよい時間か（混む時間や、だれもいなくなる直前ではないか）

出したくないときは **Reject** を選びます。その実行は失敗として終わり、本番は変わりません。何もしなければ、**30 日** で自動的に失敗になります（執筆時点）。

## 4. 差分を読む

2 回目からは、プルリクエストの差分が役に立ちます。塩キャラメルの値段を 520 円から 540 円に変える、プルリクエストを作ってみましょう。

```bash
git switch main
git pull
git switch -c caramel-price
```

`flavors.json` を直したら、`git add`・`git commit`・`git push -u origin caramel-price` をして、プルリクエストを作ります。`diff` が終わったら、**Checks** から実行を開き、**Summary** を見てください。「KujiraShop-staging の差分」が出ています。

```text
Stack KujiraShop-staging
Resources
[~] AWS::Lambda::Function KujiraShop-staging/MenuFunction MenuFunctionEF894312
 ├─ [~] Code
 │   └─ [~] .S3Key:
 │       ├─ [-] bbbc3683….zip
 │       └─ [+] 3e877472….zip
 ├─ [~] Environment
 │   └─ [~] .Variables:
 │       └─ [~] .APP_VERSION:
 │           ├─ [-] 1111111…
 │           └─ [+] 2222222…
 └─ [~] Metadata
     └─ （省略）
[~] Custom::CDKBucketDeployment KujiraShop-staging/DeploySite/CustomResource DeploySiteCustomResourceE47C9748
 └─ [~] SourceObjectKeys
     └─ @@ -1,4 +1,4 @@
        [ ] [
        [ ]   "4cbaf1ad….zip",
        [-]   "29ea8744….zip"
        [+]   "253532bd….zip"
        [ ] ]
```

（長い名前は `…` で短くしています。実際の文字は、人によって違います）

| 印 | 意味 |
|---|---|
| `[+]` | 新しく作る |
| `[~]` | いまのものを変える |
| `[-]` | 消す |
| `(requires replacement)` | **作り直す**。いまのものは消える。データが入っているものなら、とくに注意 |

上の `Lambda::Function` は API、下の `CDKBucketDeployment` はサイトのファイルを置く処理です。下のほうは、版の番号を書いた `version.json` が変わったためで、**どの変更でも必ず出ます**。つまり、この差分から分かるのは、「API のプログラムと、版の番号が変わる。ほかは変わらない」ということです。値段そのものは出てきません。中身の変更は、プルリクエストの **Files changed** で見ます。

> [!IMPORTANT]
> 差分で気を付けて見るのは、次の 3 つです。
> 1. **消す・作り直す** … 思っていないものが入っていないか
> 2. **IAM** … 権限が広がっていないか
> 3. **公開の設定** … 閉じていたものが、開いていないか

### どうやって差分を出しているか

`scripts/show-diff.sh` は、次の 2 つのことをしています。

1. `aws cloudformation get-template` で、いま AWS にあるテンプレートを読む（`kujira-gha-diff` にできるのは、これだけ）
2. `npx cdk diff … --template deployed.json` で、**ファイルどうしを比べる**

ふつうの `cdk diff` は、CDK の `lookup-role`（いろいろなものを読めるロール）を使ったり、変更の準備（変更セット）を作ったりします。まだだれも見ていないコードが動く場所で、そこまでの権限は渡したくありません。少し不便でも、**読むだけで比べる** 方法にしました。

その代わり、「作り直しになるかどうか」の判定は、おおまかになります。`cdk diff` が、テンプレートの違いだけから考えるためです。

プルリクエストをマージし、検証環境を見てから、本番に承認しておいてください。**07 章のロールバックで、この版を使います**。

## 5. 同時に動かさない

![承認と同時実行の制御](../images/approval-concurrency.svg)

2 人が続けてマージすると、「デプロイ」の実行が 2 つ動きます。もし、同じ環境に同時にデプロイしたら、どうなるでしょうか。

- 片方が「ほかの更新が進行中です」というエラーで失敗する
- 新しいほうが先に終わり、**古いほうがあとから上書き** する

`concurrency` で、同じ `group` の名前を付けたジョブは、同時に 1 つしか動かなくなります。

```yaml
    concurrency:
      group: deploy-production
      cancel-in-progress: false
```

| 設定 | `pr.yml` | `deploy.yml` |
|---|---|---|
| グループ | プルリクエストごと | 環境ごと |
| `cancel-in-progress` | **true**（古い検査は止める） | **false**（動いているデプロイは止めない） |

デプロイを途中で止めると、CloudFormation が半分だけ進んだ状態になり、あとの片付けが大変です。だから、デプロイでは **止めずに待たせます**。

決まりには、続きがあります。待てるのは **1 つだけ** です。3 つ目が来ると、待っていた 2 つ目は取り消され、3 つ目が代わりに待ちます。2 つ目の変更は、3 つ目にも入っているので、ふつうは困りません。

> [!NOTE]
> 全部を順番に待たせる書き方（`queue: max`）もあります（執筆時点では 100 個まで）。データベースの変更のように、「1 つずつ、飛ばさずに」行いたいときに使います。また、待っている順番どおりに始まることは、約束されていません。

### 承認待ちが、いくつも並んだら

金曜に 3 つのプルリクエストをマージすると、承認待ちの実行がいくつも残ることがあります。そのときは、

1. **いちばん新しい実行** を承認する（前の変更も、全部入っている）
2. **古い実行は Reject する**

古い実行をあとから承認すると、本番が **古い版に戻って** しまいます。01 章の「直したはずのメニューが、翌日に元へ戻った」と、同じことが起きるのです。

> [!NOTE]
> 承認待ちの間に、`concurrency` の順番の判定がどう働くかは、公式の説明に細かく書かれていません。「古い承認待ちは残さない」と決めておくのが確実です。

## 6. お店のスタックを読む

最後に、出したものの中身を見ておきましょう。お店のフォルダの `lib/shop-stack.ts` です。

### ① 環境ごとのブートストラップ

```ts
synthesizer: new DefaultStackSynthesizer({ qualifier: props.qualifier }),
```

検証環境のスタックは `kjstg` のロールとバケットを、本番環境は `kjprd` のものを使います。04 章で分けた 2 つの入口と、ここでつながります。

### ②〜④ サイトの置き場所と、API

S3 バケットは、公開しません（②）。Lambda には、環境の名前と版の番号を、**環境変数** で渡します（③）。

```ts
environment: {
  APP_ENV: props.envName,
  APP_VERSION: props.version,
},
```

Lambda の **関数 URL**（④）は、Lambda を直接呼べる URL です。`AWS_IAM` にしているので、署名のない呼び出しは断られます。署名は、CloudFront が付けます。

### ⑤〜⑥ CloudFront

安全のためのヘッダー（⑤）と、行き先の振り分け（⑥）です。`/api/*` は Lambda へ、それ以外は S3 へ届きます。サイトと API が同じ住所（ドメイン）になるので、ブラウザの制限（CORS）を気にしなくてすみます。

### ⑦ サイトのファイルを置く

`BucketDeployment` が、`site/` のファイルと、版の番号を書いた `version.json` を S3 に置き、CloudFront の古い **キャッシュ**（写し）を消します。スモークテストは、この `version.json` を見ています。

### ⑧ 出力

`SiteUrl` を出力しています。`deploy.sh` がこれを読んで、スモークテストと、GitHub の画面の URL に使います。

> [!NOTE]
> コードのどこにも、アカウント ID が書かれていません。CDK では、書かなければ「デプロイするときのアカウント」になります。成果物（`cdk.out`）は、公開リポジトリでは **GitHub にサインインした人がダウンロードできる** ので、アカウント ID や秘密の値が入らない作りにしてあります。

---

## ✅ チェックリスト

- [ ] 検証環境のサイトに黄色い帯が出て、本番環境には出ていない
- [ ] 自分で承認してから、本番に出たことを確かめた
- [ ] `/api/health` の版の番号が、コミットの ID と同じ
- [ ] 2 回目のプルリクエストで、`[~]` の差分を読んだ
- [ ] 値段の変更（540 円）を、本番まで出した
- [ ] `cancel-in-progress` が、`pr.yml` と `deploy.yml` で違う理由を説明できる

## 💡 考えてみよう

1. 本番のデプロイのときに、もう一度 `npm test` をしていません。しなくてよいのでしょうか？
2. 「検証環境では問題なかったのに、本番だけで失敗する」ことは、同じ成果物を使っていても起こります。どんな原因が考えられるでしょうか？

<details>
<summary>解答例</summary>

1. テストは `build` ジョブで終わっていて、本番に出すのは、そのとき作った **同じ成果物** です。もう一度テストしても、調べる相手が同じなので、新しく分かることはほとんどありません。代わりに、本番の環境でしか分からないこと（つながるか、版が合っているか）を、スモークテストで確かめています。
2. 環境のほうに違いがあるときです。たとえば、本番だけにあるデータの形、アクセスの量、アカウントの上限（クォータ）、権限の違い、本番だけの設定値などです。だから、検証環境は本番に近づけ、違いを小さくしておきます。それでも残る差は、スモークテストと監視、すぐに戻せるしくみで補います。

</details>

[← 04 OIDC で AWS とつなぐ](04-oidc.md) ｜ [目次](../README.md) ｜ [次へ：06 CI/CD を守る →](06-security.md)

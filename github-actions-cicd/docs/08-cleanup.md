# 08 後片付け（必ず実施）

[← 07 失敗の調べ方とロールバック](07-troubleshoot-rollback.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)

## この章のゴール

- AWS に作ったものを、正しい順番ですべて消す
- **GitHub から AWS に入る入口** を閉じる
- 消えずに残るものを知っていて、自分で消せる

---

> [!CAUTION]
> この教材には、時間ごとに高い料金がかかるものはありません。それでも、必ず片付けてください。**使わなくなった入口（OIDC のロール）を残しておくと、いつか悪用されるかもしれない** からです。料金より、こちらのほうが大きな理由です。

## 1. 消す順番

![後片付けの流れ](../images/cleanup.svg)

順番には、理由があります。

| 順番 | 消すもの | 先に消す理由 |
|---|---|---|
| 1 | 自動のデプロイを止める | 消している途中で、また作られないように |
| 2 | お店のスタック（2 つ） | 消すときに、ブートストラップのロールを使う |
| 3 | ブートストラップ（2 つ） | 土台のポリシーを使っている |
| 4 | 土台（ロール・ポリシー・OIDC プロバイダー） | 最後に消す |
| 5 | 残ったログと、GitHub の側 | |

> [!WARNING]
> **3 を 2 より先にすると、お店のスタックを消せなくなります**。CloudFormation が、作ったときと同じロール（`cdk-kjstg-cfn-exec-role-…`）で消そうとするためです。もし先に消してしまったら、この章の最後の表を見てください。

## 2. 自動のデプロイを止める

1. お店のリポジトリの **Settings** → **Secrets and variables** → **Actions** → **Variables** タブを開きます。
2. `DEPLOY_ENABLED` の値を **`false`** に変えます。
3. **Actions** タブで、動いている実行や、承認待ち（**Waiting**）の実行が残っていないか確かめます。承認待ちがあれば、**Reject** するか、実行を開いて **Cancel workflow** を選びます。

## 3. お店のスタックを消す

自分のパソコンから消します。AWS にサインインし、リージョンが東京であることを確かめます。

```bash
aws sts get-caller-identity
aws configure get region
```

お店のフォルダで実行します。

```bash
cd "$HOME/kujira-gelato"
npx cdk destroy KujiraShop-staging KujiraShop-production
```

`Are you sure you want to delete…` と聞かれたら、2 つの名前を確かめて `y` を入れます。CloudFront を世界中で止めるため、**1 つに 5〜10 分ほど** かかります。

S3 バケットの中身も、いっしょに消えます（`autoDeleteObjects` を付けてあるためです）。

> [!NOTE]
> 本番のデータが入ったバケットに、`autoDeleteObjects` を付けてはいけません。この教材では、中身がすべてコードから作り直せるので、付けています。

## 4. ブートストラップを消す

ブートストラップには、`cdk destroy` のようなコマンドがありません。CloudFormation のスタックとして消します。

### 4-1. スタックを消す

```bash
aws cloudformation delete-stack --stack-name CDKToolkit-kjstg
aws cloudformation delete-stack --stack-name CDKToolkit-kjprd
aws cloudformation wait stack-delete-complete --stack-name CDKToolkit-kjstg
aws cloudformation wait stack-delete-complete --stack-name CDKToolkit-kjprd
```

`wait` は、終わるまで待つコマンドです。何も出ずに戻ってきたら、成功です。

> [!CAUTION]
> 名前のうしろの `-kjstg`・`-kjprd` を、必ず確かめてください。何も付かない **`CDKToolkit` は、ほかの CDK の教材で使っているもの** です。消さないでください。

### 4-2. 残ったバケットを消す

デプロイ用のファイルを置いたバケットは、**スタックを消しても残ります**。まちがって消さないように、CDK がそう作っているためです。

1. コンソールの **S3** を開きます。
2. **`cdk-kjstg-assets-`** で始まるバケットを選び、**空にする** を選びます。画面のとおりに文字を入れて、進めます。
3. もう一度同じバケットを選び、**削除** を選びます。
4. **`cdk-kjprd-assets-`** で始まるバケットも、同じようにします。

このバケットは **バージョニング**（古い中身も残すしくみ）が有効です。ファイルを消しただけでは、空になりません。コンソールの **空にする** は、古い中身もまとめて消してくれます。

> [!CAUTION]
> `cdk-hnb659fds-assets-` で始まるバケットは、ほかの CDK の教材のものです。消さないでください。

## 5. 土台を消す

**ここで、GitHub から AWS への入口が閉じます。**

> [!WARNING]
> このアカウントの OIDC プロバイダーを、**ほかの授業や仕事でも使っている** 場合は、消すとそちらが動かなくなります。04 章で `createOidcProvider` を `false` にした人は、プロバイダーは消えないので、そのまま進めます。`true` で作ったあとに、ほかでも使い始めた人は、講師に相談してください。

ターミナルで **教材フォルダ** に移動してから、実行します。

```bash
cd infra
npx cdk destroy
```

`KujiraGithubFoundation` を消してよいか聞かれるので、`y` を入れます。1〜2 分で終わります。

## 6. 残ったロググループを消す

Lambda の **ロググループ** のうち、CDK が裏で用意した Lambda のものが、残っていることがあります。バケットの中身を消す Lambda などです。

コンソールの **CloudWatch** → **ロググループ** で **`KujiraShop`** を検索し、`/aws/lambda/KujiraShop-` で始まるものがあれば、選んで **アクション** → **ロググループの削除** をします。大文字と小文字は区別されます。

## 7. 道具で確かめる

教材フォルダの `tools` で、仮想環境を有効にして実行します。**読むだけ** の道具です。何も消しません。

```bash
cd ../tools
python leftovers.py
```

すべて片付いていれば、次のようになります。

```text
■ リージョン: ap-northeast-1

■ CloudFormation のスタック: なし
■ S3 バケット: なし
■ ECR のリポジトリ: なし
■ Lambda 関数: なし
■ CloudWatch Logs のロググループ: なし
■ CloudFront のディストリビューション: なし
■ Parameter Store のパラメータ: なし
■ IAM ロール: なし
■ IAM ポリシー: なし
■ OIDC プロバイダー: なし

何も残っていません。後片付けは完了です。
```

`★` の行があれば、その名前を手がかりに、上の節に戻って消してください。**OIDC プロバイダー** だけは、ほかで使っているなら、残っていてかまいません。

## 8. GitHub の側を片付ける

リポジトリを、どうするか決めます。

### 残す場合（作品として見せたいなど）

- **Settings** → **Secrets and variables** → **Actions** で、`AWS_ACCOUNT_ID` と `DEPLOY_ENABLED` を削除する
- **Actions** タブで、「デプロイ」「前の版を本番に出す」「OIDC の中身を見る」を選び、**…** → **Disable workflow** で止める
- Dependabot のプルリクエストが、毎週届き続ける。要らなければ `.github/dependabot.yml` を消す
- **README** に、教材で作ったものだと書いておく

使わないリポジトリは、**Settings** のいちばん下の **Archive this repository** で、読むだけにもできます。

### 消す場合

**Settings** のいちばん下の **Danger Zone** → **Delete this repository** で、画面のとおりに進めます。コード・プルリクエスト・実行の記録・成果物が、すべて消えます。**元に戻せないことがある** ので、残したいものがないか、先に確かめてください。

## 9. 自分のパソコン

- `kujira-gelato` フォルダと、教材フォルダの `infra/node_modules` は、要らなければ、エクスプローラーや Finder で消します
- `tools/my-trust.json` も消します（自分のアカウント ID が入っています）
- **AWS Budgets** の予算は、料金がかからないので、残しておくと安心です

## 10. 翌日に、料金を確かめる

次の日に **Billing and Cost Management** → **Cost Explorer** を開き、増え続けているものがないか確かめます。料金の反映には、1 日ほどかかります。

## 11. うまく消えないとき

| 表示・状態 | 原因 | 対処 |
|---|---|---|
| `KujiraShop-…` が `DELETE_FAILED`（S3 バケット） | 中身を消す処理が失敗した | コンソールの S3 で、そのバケットを空にしてから、もう一度 `npx cdk destroy` |
| `KujiraShop-…` を消すとき、`cfn-exec-role` が引き受けられない（`is invalid or cannot be assumed`） | 先にブートストラップを消した | 04 章 8 節の `npx cdk bootstrap …` を、もう一度実行してロールを作り直し、お店のスタックから消し直す |
| `KujiraGithubFoundation` が `DELETE_FAILED`（`Cannot delete a policy attached to entities`） | ブートストラップがまだ残っている | 4 節を先に行い、もう一度 `npx cdk destroy` |
| ブートストラップが `DELETE_FAILED`（ECR） | リポジトリに中身がある（この教材では、ふつう空） | コンソールの ECR で `cdk-kj…-container-assets-` を消してから、もう一度 |
| やり直しの `cdk bootstrap` が、「バケットがもうある」で失敗する | 前のバケットが残っている | 4-2 で、バケットを消してからやり直す |

---

## ✅ チェックリスト

- [ ] `DEPLOY_ENABLED` を `false` にし、承認待ちの実行をなくした
- [ ] `KujiraShop-staging`・`KujiraShop-production` を消した
- [ ] `CDKToolkit-kjstg`・`CDKToolkit-kjprd` を消し、残ったバケット 2 つも消した
- [ ] `KujiraGithubFoundation` を消した
- [ ] `leftovers.py` で「何も残っていません」と出た（OIDC プロバイダーをほかで使う場合を除く）
- [ ] GitHub のリポジトリを、残すか消すか決めて、片付けた

## 💡 考えてみよう

1. サイト（S3・CloudFront・Lambda）は消したのに、`kujira-gha-production` のロールだけを消し忘れました。どんな危険があるでしょうか？
2. この教材の片付けは、順番をまちがえると、つまずきます。仕事で使うなら、どんな工夫ができるでしょうか？

<details>
<summary>解答例</summary>

1. いまの信頼ポリシーなら、使えるのは「あなたのリポジトリの `main` の `production`」だけなので、すぐに危険とは言えません。でも、GitHub のアカウントやリポジトリが乗っとられたときに、AWS へ入る道が残っていることになります。使っていないので、使われても **気付きにくい** のも問題です。使わない入口は、閉じておくのが基本です。IAM のロールには「最後に使われた日」が記録されるので、ときどき見て、古いものを消すとよいです。
2. 片付けも、手順書やスクリプトにしておき、一度は試しておくことです。環境ごとに **アカウントを分けて** おけば、環境が要らなくなったときに、アカウントごと閉じる方法も選べます。また、「何をどの順番で作ったか」がコードと記録に残っていれば、逆の順番で消せます。

</details>

[← 07 失敗の調べ方とロールバック](07-troubleshoot-rollback.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)

# 02. 事前準備とイメージ作り

[← 前章：全体像をつかもう](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：クラスターを作って入ろう →](03-cluster.md)

---

## この章のゴール

- この教材で使う道具（AWS CLI・Node.js・Python・kubectl）がそろっている
- 予算アラートを作り、使いすぎに気づけるようになっている
- イメージの置き場（ECR）ができ、`v1` と `v2` のイメージが入っている

**クラスターはまだ作りません。** 時間課金が始まる前に、時間のかかる準備を終わらせておくのが、この章のねらいです。

---

## 1. 道具をそろえる

| 道具 | 版 | 何に使うか | 確かめるコマンド |
|---|---|---|---|
| AWS CLI | 2.32.0 以上 | AWS への命令・クラスターへのサインイン | `aws --version` |
| Node.js | 22 以上 | CDK を動かす | `node --version` |
| Python | 3.10 以上 | `tools/` の道具を動かす | `python --version`（Mac は `python3`） |
| kubectl | 1.36〜1.38 | Kubernetes への命令 | `kubectl version --client` |

Docker は **いりません**。イメージは、ブラウザで使える AWS CloudShell の中で作ります。

### kubectl を入れる

`kubectl` には「クラスターの版と、前後 1 つまでのちがい」という決まりがあります。この教材のクラスターは 1.37 なので、**1.36・1.37・1.38** のどれかを使います。

まず、もう入っていないか確かめます。Docker Desktop を入れた PC には、`kubectl` も入っていることがあります。

```bash
kubectl version --client
```

入っていないとき、または版が合わないときは、次の方法で入れます。

**Windows（PowerShell）**

```powershell
winget install -e --id Kubernetes.kubectl
```

**Mac**

```bash
brew install kubectl
```

入れたら、ターミナルを開き直して、もう一度 `kubectl version --client` を実行します。最新の版が 1.38 より新しくなっていたら、[公式の手順](https://docs.aws.amazon.com/eks/latest/userguide/install-kubectl.html) から、版を選んでダウンロードしてください。

> [!NOTE]
> 会社や学校の PC で入れられないときは、CloudShell を使う方法があります（[09 章のトラブルシューティング](09-next-steps.md#kubectl-を-pc-に入れられないとき)）。その場合、`port-forward` を使う確認だけは ALB ができてから行います。

---

## 2. AWS にサインインする

この教材では、**長期のアクセスキーを作りません**。時間がたつと切れる、一時的な認証情報を使います。また、**ルートユーザーは使いません**。03 章でクラスターに入るとき、ルートユーザーでは進めないからです。管理者の権限を持つ IAM ロール（IAM Identity Center のユーザーなど）か、IAM ユーザーで始めてください。

> [!IMPORTANT]
> **プロファイル名を付けて使っている人は、最初に `AWS_PROFILE` を設定してください。** これから先の `aws`・`npx cdk`・`kubectl`・`python tools/…` の全部が、この設定を見ます。ターミナルを開き直したら、もう一度設定します。
>
> - PowerShell：`$env:AWS_PROFILE = "プロファイル名"`
> - Mac / Linux：`export AWS_PROFILE=プロファイル名`

次の **どちらか** でサインインします。

- **IAM Identity Center を使う場合**：初めてなら `aws configure sso`、2 回目からは `aws sso login`
- **コンソールのサインイン情報を使う場合**：`aws login`（AWS CLI 2.32.0 以上）

リージョンを聞かれたら `ap-northeast-1`（東京）と答えます。終わったら、次の 2 つを確かめます。

```bash
aws sts get-caller-identity
aws configure get region
```

1 つ目は、自分のアカウント ID と名前が出れば成功です。2 つ目は `ap-northeast-1` と出るはずです。何も出ない、または別のリージョンのときは、次を実行します。

```bash
aws configure set region ap-northeast-1
```

> [!NOTE]
> この教材は、学習用のアカウントの管理者で行うことを前提にしています。ネットワーク・IAM ロール・クラスターを作るため、広い権限がいるからです。仕事のアカウントでは、作業に必要な分だけにしぼり、**検証用のアカウントを分ける** のが基本です。

### 新しい無料プランの人へ

2025 年 7 月 15 日よりあとに作ったアカウントには、クレジットを使う「無料プラン」があります。EKS は、執筆時点の公式の一覧で使えるサービスに入っています。ただし、EKS のクラスターや NAT ゲートウェイは **クレジットを早く減らします**。また、プランによって使える EC2 の種類が限られると、ノードができないことも考えられます。始める前に [公式の一覧](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html) と、請求のページでクレジットの残りを確かめてください。

---

## 3. 予算アラートを作る

消し忘れに気づくための「保険」です。すでに作ってある人は飛ばせます。

1. AWS コンソールで **Billing and Cost Management** を開く
2. 左のメニューの **予算（Budgets）** →「**予算を作成**」
3. 「テンプレートを使用」→「**月次コスト予算**」を選ぶ
4. 予算名 `eks-basics-budget`、金額 `10`（USD）、自分のメールアドレスを入れて作成する

> [!WARNING]
> 予算アラートは **お知らせ** です。使いすぎても、自動では止まりません。請求のデータが届くまで半日以上おくれることもあります。1 日で数百円になるこの教材では、**08 章の後片付けを自分で必ず行う** ことが、いちばんの対策です。

---

## 4. 教材の準備

ターミナルで、教材のフォルダに移ります。これから先のコマンドは、とくに書いていなければ **`eks-basics` フォルダ** で実行します。

```bash
cd aws_handson/eks-basics
```

### Python の仮想環境

`tools/` の道具が使うライブラリを、この教材専用の場所（仮想環境）に入れます。

**Windows（PowerShell）**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r tools/requirements.txt
```

**Mac / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r tools/requirements.txt
```

行の先頭に `(.venv)` と出れば、仮想環境に入れています。**ターミナルを開き直したら、Activate（`source`）の行だけ、もう一度実行します。**

> [!NOTE]
> - `tools/requirements.txt` の `boto3[crt]` は、Python から AWS を使う `boto3` に、`aws login` の認証情報を読むための部品（CRT）を足したものです。`[crt]` がないと、`aws login` を使う人の道具は `MissingDependencyException` で止まります。
> - PowerShell で「スクリプトの実行が無効」と出たら、`Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` を実行してから、もう一度試します。このターミナルだけに効く設定です。

### CDK の準備

```bash
cd infra
npm ci
npx cdk bootstrap
```

`cdk bootstrap` は、CDK がファイルを置く場所などを作る準備です。アカウントとリージョンの組ごとに 1 回だけ行います。前にほかの教材で行った人は「no changes」と出ます。

---

## 5. イメージの置き場（ECR）を作る

この教材の CDK は、スタックを 2 つに分けてあります。

| スタック | 中身 | 課金 |
|---|---|---|
| `EksBasicsImageStack` | ECR のリポジトリ | 保存した量だけ（月に数円） |
| `EksBasicsClusterStack` | VPC・NAT・クラスター・ロールなど | **時間課金**（03 章で作る） |

分けておけば、**イメージの準備にどれだけ時間がかかっても、クラスターの料金はかかりません。** それに、クラスターだけを消して翌日作り直すときも、イメージは残しておけます。

`infra` フォルダのまま、1 つ目だけを作ります。スタックの名前を忘れずに付けてください。

```bash
npx cdk deploy EksBasicsImageStack
```

1 分ほどで終わり、`RepositoryUri` が表示されます。コードは `infra/lib/image-stack.ts` です。大切な所は 2 つです。

- `imageTagMutability: IMMUTABLE`：一度付けたタグ（`v1` など）を、別のイメージで **上書きできなく** します。「きのうの v1 と今日の v1 が別物」という事故を防ぎます
- `emptyOnDelete: true`：スタックを消すとき、中のイメージごと消します。学習用の設定で、本番では付けません

---

## 6. アプリの中身を見る

`app/server.py` は、Python の標準ライブラリだけで動く小さな Web サーバーです（AWS を読む所だけ `boto3` を使います）。ECS 版のアプリを、Kubernetes に合わせて少し変えました。

| パス | 役目 | 使う章 |
|---|---|---|
| `/` | お店のページ。版・Pod の名前・ノードの名前も出る | 04〜 |
| `/whoami` | どの Pod が答えたかを JSON で返す | 04〜 |
| `/healthz` | 生きているか（liveness プローブ） | 06 |
| `/readyz` | お客さんを受けられるか（readiness プローブ） | 05・06 |
| `/staff` | 店員用のメモ。合言葉がいる | 04 |
| `/burn` | わざと CPU を使う（実験用） | 06 |

コードの番号（①〜⑤）に合わせて、見ておきましょう。

- **①** 設定は、全部 **環境変数** で受け取ります。コードにも、イメージにも、季節や合言葉は書いてありません
- **②** 自分の Pod の名前も、環境変数で受け取ります。ECS 版は専用の住所（メタデータ）に聞きに行きました。Kubernetes では、マニフェストに書けば世話係が入れてくれます（Downward API）
- **③** 「本日のおすすめ」は、AWS の Parameter Store から読みます。読めなくても、お店のページは出します。一部の故障で、全体を止めないためです
- **④** ヘルスチェック用のパスを 2 つに分けました。意味のちがいは 06 章で体験します
- **⑤** 止まるときの合図（SIGTERM）を受け取ったら、受付中の仕事を終えてから止まります。Kubernetes は Pod をよく入れ替えるので、**「いつ止められても困らない」** 作りが大切です

`app/Dockerfile` も、ECS 版とほとんど同じです。ちがいは 2 つです。

- **⑥** 季節（`SEASON`）をイメージに入れていません。04 章の ConfigMap で外から渡します
- **⑦** 動かすユーザーを、名前ではなく番号 `USER 10001` で書きました。Kubernetes の「root では動かさない」という検査は、番号でないと確かめられないからです

### Dockerfile を上から読む

ECS の教材をまだ行っていない人のために、`app/Dockerfile` の全体も見ておきます。Dockerfile は、イメージの作り方を上から順に書いた **レシピ** です。

| 番号 | 書いてあること | 意味と理由 |
|---|---|---|
| ① | `FROM …/python:3.12-slim` | 土台にするイメージ。Python が入った、小さめの Linux |
| ② | `ENV PYTHONUNBUFFERED=1` など | ログをためずに、すぐ出す。ためると、落ちたときに最後のログが消える |
| ③ | `WORKDIR /srv` | 作業するフォルダ |
| ④ | `COPY requirements.txt` → `RUN pip install` | ライブラリを **先に** 入れる |
| ⑤ | `COPY server.py menu.json` | アプリのコードは **あとから** 入れる |
| ⑥ | `ARG APP_VERSION` | ビルドのときに、外から版を渡す |
| ⑦ | `USER 10001` | root ではないユーザーで動かす |
| ⑧ | `CMD ["python", "server.py"]` | 起動するときのコマンド |

④と⑤の順番には、わけがあります。イメージは、1 行ごとに **層（レイヤー）** を重ねて作られ、変わっていない層は使い回されます。よく変わるコードをあとにすれば、コードを 1 行直しただけのときに、ライブラリを入れ直さなくてすみます。あとで v2 を作るときに、速さのちがいを感じられるはずです。

⑧の書き方にも、注意がいります。`["python", "server.py"]` のように **かっこで区切って** 書くと、Python がコンテナの中の「1 番のプログラム」になり、終了の合図（SIGTERM）を直接受け取れます。`CMD python server.py` と書くと、間にシェルが入り、合図が届かないことがあります。すると、Kubernetes は待ちきれずに強制終了し、受付中のお客さんにエラーが出ます。

---

## 7. CloudShell でイメージを作る

### 7-1. アプリを CloudShell に送る

`infra` から `eks-basics` フォルダに戻り、`app` を 1 つのファイルにまとめます。`tar` は、Windows 10 以降にも入っています。

```bash
cd ..
tar -czf mamezo.tar.gz app
```

1. AWS コンソールを開き、右上のリージョンが **東京** なのを確かめる
2. 画面の下か上にある **CloudShell** のアイコン（`>_`）を押す
3. CloudShell の画面の「**アクション**」→「**ファイルのアップロード**」で、`mamezo.tar.gz` を選ぶ

> [!NOTE]
> CloudShell は、20〜30 分ほど操作しないと切れます。切れても、ホームフォルダのファイル（1 GB まで）は残ります。ただし、作りかけのイメージは消えます。その場合は、7-2 の `cd` の行からやり直してください。

### 7-2. v1 を作って試す

**ここからは CloudShell の中で** 実行します。

```bash
mkdir -p ~/mamezo && tar -xzf ~/mamezo.tar.gz -C ~/mamezo && cd ~/mamezo/app
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REPO=$ACCOUNT.dkr.ecr.ap-northeast-1.amazonaws.com/eks-basics-web
echo $REPO
docker build --build-arg APP_VERSION=v1 -t $REPO:v1 .
```

`docker build` は 1〜2 分かかります。最後に `naming to …:v1` のような行が出れば成功です。送る前に、CloudShell の中で動かしてみます。

```bash
docker run -d --rm --name try -p 8000:8000 -e GREETING=test $REPO:v1
sleep 2
curl -s localhost:8000/whoami; echo
curl -s -o /dev/null -w '%{http_code}\n' localhost:8000/readyz
docker logs try
docker stop try
```

`{"version": "v1", "season": "spring", "pod": "local", "node": "-"}` と `200` が出れば、イメージは正しくできています。**クラスターで動かす前に、コンテナ単体で確かめる** のは、とても大切な習慣です。07 章のような故障の原因を、先に半分減らせます。

うまくいかないときは、次を見てください。

| 症状 | 対処 |
|---|---|
| `tar: … Cannot open` | アップロードが終わっていない。`ls ~` で `mamezo.tar.gz` があるか見る |
| `no space left on device` | 前の教材のイメージが残っている。`docker system prune -a` で、使っていないイメージを消す（CloudShell の中だけの話です） |
| `port is already allocated` | 前に試したコンテナが動いている。`docker stop try` を実行する |
| `curl` が `Connection refused` | まだ起動の途中。2〜3 秒待つ。だめなら `docker logs try` を読む |
| `echo $REPO` が `.dkr.ecr…` から始まる | `ACCOUNT` が空。その行をもう一度実行する |

### 7-3. ECR に送る

```bash
aws ecr get-login-password --region ap-northeast-1 | docker login --username AWS --password-stdin $ACCOUNT.dkr.ecr.ap-northeast-1.amazonaws.com
docker push $REPO:v1
```

`Login Succeeded` と出てから、層（レイヤー）が順に送られます。

### 7-4. v2 も作っておく

06 章の更新で使います。今のうちに作っておくと、クラスターの時間を使わずにすみます。

```bash
docker build --build-arg APP_VERSION=v2 -t $REPO:v2 .
docker push $REPO:v2
aws ecr list-images --repository-name eks-basics-web --region ap-northeast-1 --query 'imageIds[].imageTag'
```

`v1` と `v2` が出れば完成です。`v2` は、お店のページに「スタンプカード」の案内が増えた版です。土台とライブラリの層は同じなので、`Layer already exists` と出て、変わった所だけが送られます。

CloudShell は、ここで閉じてかまいません。

---

## ✅ チェックリスト

- [ ] `kubectl version --client` が 1.36〜1.38 を返す
- [ ] `aws sts get-caller-identity` で、ルートユーザーではない自分が出る
- [ ] 予算アラートを作った
- [ ] `EksBasicsImageStack` をデプロイした（`EksBasicsClusterStack` は **まだ**）
- [ ] ECR に `v1` と `v2` がある

## 💡 考えてみよう

1. イメージの置き場とクラスターを、1 つのスタックにまとめると、何が困りますか。2 つ挙げてください。
2. ECR のタグを「上書きできない」設定にしました。`v1` にまちがいを見つけて直したいときは、どうすればよいですか。
3. CloudShell は `linux/amd64` のイメージを作ります。もし Apple シリコンの Mac の Docker で、そのままビルドして送ったら、何が起こるでしょうか。

<details><summary>解答例</summary>

1. ① イメージを作っている間も、クラスターの時間課金が続く。② クラスターだけを消して作り直したいとき、イメージまで消えてしまう。ほかに「まだイメージがないのにクラスターだけできて、Pod が動かない」ということも起こります。
2. 新しいタグ（`v1.1` など）を付けて送り、マニフェストのタグを書きかえます。「タグが同じなら中身も同じ」と信じられることが、巻き戻しや調査の土台になります。
3. ふつうは `arm64` のイメージができます。この教材のノードプール（`general-purpose`）は `amd64` だけなので、Pod はイメージを取れないか、`exec format error` で起動に失敗します。`docker build --platform linux/amd64` のように、動かす場所に合わせて作ります。

</details>

## 📝 SAA 試験のポイント

- ECR は、イメージの保管・脆弱性のスキャン・ライフサイクルポリシー（古いイメージの自動削除）ができる
- 人には長期のアクセスキーではなく、**一時的な認証情報**（IAM Identity Center など）を使わせる
- 予算（AWS Budgets）は通知のしくみ。止めるには、予算アクションなどの別の設定がいる

---

[← 前章：全体像をつかもう](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：クラスターを作って入ろう →](03-cluster.md)

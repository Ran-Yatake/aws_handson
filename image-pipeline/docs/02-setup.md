# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

## この章のゴール

- 必要なツールがインストールされている
- AWS CLI から自分の AWS アカウントを操作できる
- 使いすぎを防ぐ **予算アラート** が設定されている
- サムネイル用の **Pillow のレイヤー** を、**Docker を使わずに** 用意できている
- 実習用の **サンプル画像** ができている
- CDK のブートストラップが済んでいる

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 講師の指示に従う | ― |
| AWS CLI | v2（新しいもの） | `aws --version` |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| ブラウザ | Chrome / Edge / Safari など（**開発者ツール** を使う） | ― |
| エディタ | VS Code など | ― |
| メールアドレス（任意） | 管理者への通知を受け取る | ― |

インストールされていないものは、各公式サイトからインストールしてください。

> [!NOTE]
> **Docker は不要です**。Python の Lambda で外部のライブラリ（Pillow）を使うときは、Docker で Lambda と同じ環境を作ってビルドする方法がよく紹介されますが、この教材では Docker を使わない方法（5 節）を使います。

> [!TIP]
> Mac では `python` ではなく `python3` と打つ場合があります。この教材の `python` は、自分の環境に合わせて読み替えてください。

## 2. 教材フォルダを用意する

講師から配布されたフォルダ（`image-pipeline`）を作業用の場所に置き、ターミナルで開きます。

```bash
cd image-pipeline
```

以降、コマンドは **このフォルダを起点に** 説明します。

## 3. AWS の認証情報を設定する

講師の指示に従って、AWS CLI に認証情報を設定してください。主な方法は次のとおりです。

- **IAM Identity Center (SSO) を使う場合**：`aws configure sso`
- **コンソールのサインイン情報を使う場合**：`aws login`
- **アクセスキーを使う場合**：`aws configure`

> [!CAUTION]
> アクセスキーは **パスワードと同じ** です。チャットや GitHub に貼り付けないでください。

設定できたら、次のコマンドで確認します。

```bash
aws sts get-caller-identity
```

`Account`（12 桁のアカウント ID）と `Arn` が表示されれば OK です。

この教材は **東京リージョン (ap-northeast-1)** で動かします。Rekognition の DetectModerationLabels・DetectLabels も東京で使えます。

```bash
aws configure get region
aws configure set region ap-northeast-1
```

> [!NOTE]
> SSO やプロファイルを使っている場合は、以降のコマンドに `--profile 名前` を付けるか、環境変数 `AWS_PROFILE` を設定してください。`tools/` のスクリプトも `AWS_PROFILE` を読みます。

## 4. 予算アラートを設定する（強く推奨）

使いすぎを防ぐため、最初に **AWS Budgets** で予算アラートを作っておきましょう。

1. AWS マネジメントコンソールで **Billing and Cost Management** → **予算 (Budgets)** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 予算額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作成します。

> [!NOTE]
> 学校や組織のアカウントでは、この画面を開けない場合があります。その場合は講師に確認してください。

## 5. Python の仮想環境を用意する

学生の PC で動かすスクリプト（`tools/` フォルダ）用に、Python の **仮想環境 (venv)** を作ります。

```bash
cd tools
python -m venv .venv
```

仮想環境を **有効化** します（OS によってコマンドが違います）。

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Mac / Linux**

```bash
source .venv/bin/activate
```

プロンプトの先頭に `(.venv)` と表示されたら、パッケージをインストールします。

```bash
pip install -r requirements.txt
```

- `boto3`：AWS SDK for Python。スタックの出力の読み込み、承認 / 却下、DLQ の操作などに使います。
- `pillow`：画像を扱うライブラリ。**サンプル画像を作る** のに使います（7 節）。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と表示される場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。
> ターミナルを新しく開いたときは、`tools` フォルダで **毎回 venv を有効化** してください。

## 6. Pillow の Lambda レイヤーを作る（Docker なし）

サムネイルを作る Lambda は、画像のライブラリ **Pillow** を使います。Pillow には C 言語で書かれた部分があるので、**Lambda が動く環境（Linux・arm64・Python 3.12）用にビルドされたもの** が必要です。自分の PC（Windows や Mac）で普通に `pip install pillow` したものは、Lambda では動きません。

よく紹介される方法と、この教材の方法を比べます。

| 方法 | Docker | 説明 |
|---|---|---|
| CDK の `PythonFunction`（alpha モジュール）や `bundling` | **必要** | Docker の中で Lambda と同じ環境を作り、`pip install` する |
| 第三者が公開しているレイヤー（ARN）を使う | 不要 | 手軽だが、提供が続く保証がなく、中身を確かめにくい |
| **`pip` に Lambda 用の wheel を選ばせる（この教材）** | **不要** | PyPI にある **ビルド済みのファイル（wheel）** のうち、Linux・arm64・Python 3.12 用のものをダウンロードして展開する |

`tools` フォルダ（venv を有効にした状態）で、次を実行します。

```bash
python build_layer.py
```

中では、次のようなコマンドが動いています。

```text
python -m pip install -r ../layers/pillow/requirements.txt --target ../layers/pillow/python
    --platform manylinux_2_28_aarch64 --implementation cp --python-version 3.12 --only-binary=:all:
```

| オプション | 意味 |
|---|---|
| `--platform manylinux_2_28_aarch64` | Linux の **arm64（Graviton）** 用。この教材の Lambda は arm64 で動かす |
| `--python-version 3.12` | Lambda の **ランタイム** に合わせる |
| `--only-binary=:all:` | ビルド済みのファイルだけを使う（自分の PC でコンパイルしない） |
| `--target .../python` | Lambda の **レイヤー** は、`python/` フォルダの中身を import できるようにする決まり |

最後に次のように表示されれば成功です（大きさは版によって違います）。

```text
できました: .../image-pipeline/layers/pillow/python（約 20 MB）
```

> [!NOTE]
> Lambda のアーキテクチャ（arm64 か x86_64 か）と、レイヤーの中身のアーキテクチャは **必ずそろえる** 必要があります。そろっていないと、Lambda の実行時に `ImportError`（`cannot import name '_imaging'` など）になります（09 章のトラブルシューティング）。

## 7. サンプル画像を作る

実習では、**図形を描いて作った画像** を使います（実在の写真や、だれかの作品は使いません）。

```bash
python make_samples.py
```

`tools/samples/` に、次のファイルができます。

| ファイル | 中身 | どうなるはずか | 使う章 |
|---|---|---|---|
| `landscape.jpg` | 夕焼けの山と湖 | 公開 | 04・05 |
| `pet.png` | 図形で描いた猫の顔 | 公開 | 04 |
| `flowers.jpg` | 花だん | 公開 | 07 |
| `sign_text.png` | 大きな文字の看板 | **確認待ち**（文字が写っている） | 06 |
| `broken.jpg` | JPEG のふりをした壊れたファイル | **失敗** | 07 |
| `huge_pixels.png` | ファイルは小さいが 6,400 万画素 | **失敗** | 07 |
| `too_big.jpg` | 5 MB を超えるファイル | **S3 が受け取らない** | 04 |

## 8. CDK の依存パッケージをインストールする

教材フォルダに戻り、`infra` フォルダに移動します。

```bash
cd ../infra
npm install
```

インストールが終わったら、CDK が動くことを確認します。

```bash
npx cdk --version
```

## 9. CDK のブートストラップ

CDK は、デプロイに使うファイル（Lambda のコードやレイヤーなど）を置く S3 バケットや IAM ロールを、事前に作っておく必要があります。これを **ブートストラップ** と呼びます。アカウントとリージョンごとに 1 回だけ必要です。

```bash
npx cdk bootstrap
```

次のように表示されれば成功です（数字は自分のアカウント ID）。

```text
 ✅  Environment aws://xxxxxxxxxxxx/ap-northeast-1 bootstrapped.
```

すでに実行済みの場合は「no changes」と表示されますが、問題ありません。

---

## ✅ チェックリスト

- [ ] `aws sts get-caller-identity` で自分のアカウントが表示された
- [ ] リージョンが `ap-northeast-1` になっている
- [ ] 予算アラートを設定した
- [ ] `tools/.venv` を作り、`pip install` が成功した
- [ ] `python build_layer.py` で `layers/pillow/python/PIL` ができた
- [ ] `python make_samples.py` で `tools/samples/` に 7 つのファイルができた
- [ ] `npx cdk bootstrap` が成功した

## 💡 考えてみよう

- 自分の PC で `pip install pillow` したものを、そのまま Lambda に入れると動かないのはなぜでしょうか？
- レイヤーにしないで、Lambda のコードのフォルダ（`lambda/thumbnail/`）に Pillow を入れることもできます。レイヤーに分けると、どんな良い点があるでしょうか？

<details>
<summary>解答例</summary>

- Pillow には、OS と CPU の種類ごとにコンパイルされた部分（`.pyd` や `.so` のファイル）があるからです。Windows 用・Mac 用にコンパイルされたものは、Lambda の Linux（しかも arm64）では読み込めません。Python のバージョンが違っても読み込めません。そのため、Lambda と同じ「Linux・arm64・Python 3.12」用の wheel を選ぶ必要があります。
- コードを直すたびに、20 MB ほどある Pillow を毎回アップロードし直さなくてよくなります（コードだけが変わるので、デプロイが速い）。同じレイヤーを複数の Lambda で使い回せます。コンソールの Lambda のエディタでも、自分のコードだけが表示されて読みやすくなります。

</details>

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 インフラ構築 →](03-deploy-infra.md)

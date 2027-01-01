# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 道具を使うくり返しを書く →](03-converse-loop.md)

## この章のゴール

- 必要なツールが入っていて、Python の仮想環境を使える
- 付属のテストを動かし、まねのモデルとの会話が、**AWS なしで** できる
- 一時的な認証情報で AWS にサインインし、予算アラートを作った
- CDK のブートストラップが済んでいる

---

## 1. 必要なもの

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| AWS アカウント | 学習用。講師の指示に従う | ― |
| Python | 3.11 以上 | `python --version`（Mac は `python3 --version`） |
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| AWS CLI | v2。`aws login` を使うなら **2.32.0 以上** | `aws --version` |
| エディタ | VS Code など | ― |

Docker は使いません。入っていないものは、それぞれの公式サイトから入れてください。

> [!TIP]
> Mac で `python` が見つからないときは、`python3` と打ってください。次の節で仮想環境を有効にしたあとは、どの OS でも `python` で動きます。

## 2. 教材フォルダと仮想環境

講師から配られた `ai-agent-assistant` フォルダを、作業する場所に置き、ターミナルで開きます。

```bash
cd ai-agent-assistant
```

このあと「**教材フォルダ**」と書いたら、ここのことです。断りがなければ、コマンドは教材フォルダで実行します。

**仮想環境**（この教材だけの Python の置き場所）を作ります。

```bash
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

行の先頭に `(.venv)` と出たら、ライブラリを入れます。

```bash
python -m pip install -r tools/requirements.txt
```

入るのは **boto3**（Python から AWS を使うライブラリ）です。`requirements.txt` には `boto3[crt]` と書いてあります。`[crt]` は追加の部品で、あとで使う `aws login` の認証情報を読むために必要です。付けずに入れると、`MissingDependencyException` というエラーになります。

> [!IMPORTANT]
> ターミナルを新しく開いたら、**毎回、仮想環境を有効にしてください**。05 章のデプロイでも、この Python を使います。
> PowerShell で「スクリプトの実行が無効」と出たら、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度試します。

## 3. フォルダの中身

```text
ai-agent-assistant/
├── agent/                      … エージェントの本体
│   ├── main.py                 … AgentCore Runtime の中で動く入口
│   ├── requirements.txt        … Runtime に一緒に載せるライブラリ
│   └── facility/
│       ├── loop.py             … 道具を使うくり返し（中心）
│       ├── tools.py            … 7 つの道具
│       ├── approvals.py        … 承認待ちを作る・承認して実行する
│       ├── store.py            … データの読み書き（メモリ用と DynamoDB 用）
│       ├── identity.py         … だれの頼みごとかを決める
│       ├── guard.py            … 悪い指示を探す係
│       ├── prompts.py          … モデルへの指示（v1 と v2）
│       ├── models.py・models.json … モデルの選び方と料金
│       ├── mock_model.py       … まねのモデル
│       ├── settings.py         … 上限と会社のルール
│       ├── seed.py             … 架空の部屋・備品・予約
│       └── logs.py             … 記録
├── lambda/approvals/handler.py … 承認の API
├── eval/                       … 正解つきの質問と、採点のプログラム
├── tools/                      … 手元で使う道具
├── tests/                      … テスト
└── infra/                      … AWS の構成（CDK）
```

`agent/facility/` のコードは、**手元でも AWS でも同じもの** が動きます。違うのは、データの置き場所（メモリか DynamoDB か）と、モデル（まねか本物か）だけです。

## 4. 動作を確かめる（AWS なし・料金なし）

まず、テストを動かします。

```bash
python -m unittest discover -s tests
```

最後が次のようになれば成功です。

```text
Ran 38 tests in 1.0s

OK (skipped=10)
```

`skipped=10` は、DynamoDB のまねをするライブラリ（moto）がないときに省かれるテストです。このままで問題ありません。

次に、まねのモデルと話します。

```bash
python tools/chat.py --user staff-a
```

`あなた>` と出たら、次のように入れてみてください。

```text
あなた> 明日の14時から15時まで、けやきを予約してください
  ・道具 get_room_schedule … 成功
  ・道具 request_room_booking … 成功
アシスタント> 申請しました：会議室「けやき」を 2027-01-13 14:00〜15:00 に予約する。まだ確定していません。利用者本人が画面で承認すると確定します。
  ★ 承認待ちができました
  [PENDING] apv-98408fcd12  会議室「けやき」を 2027-01-13 14:00〜15:00 に予約する
     申請した人: staff-a / 承認する人: 本人 / 期限: 2027-01-12 09:10
  （モデル 3 回・入力 15044・出力 380 トークン）
```

日付と番号は、実行した日によって変わります。続けて、承認します。

```text
あなた> /approve
  [PENDING] apv-98408fcd12  会議室「けやき」を 2027-01-13 14:00〜15:00 に予約する
  この内容で実行しますか？ (yes/no): yes
  [DONE] apv-98408fcd12  会議室「けやき」を 2027-01-13 14:00〜15:00 に予約する
```

`私の予約を教えて` と聞くと、いま入れた予約が出ます。`/quit` で終わります。

| 命令 | すること |
|---|---|
| `/list` | 自分が承認できるものの一覧 |
| `/show 番号` | 1 件の中身を見る |
| `/approve 番号` | 中身を見てから、承認して実行する |
| `/reject 番号` | 却下する |
| `/user 名前` | 別の人になる（`staff-a`・`staff-b`・`soumu-a`） |
| `/new` | 新しい会話を始める |
| `/quit` | 終わる |

番号は、待っているものが 1 件だけなら省けます。

> [!NOTE]
> 手元のデータはメモリの中だけにあり、`/quit` で消えます。利用者は 3 人います。`staff-a` と `staff-b` はふつうの社員、`soumu-a` は総務の担当者です。

## 5. AWS にサインインする

ここから先は AWS を使います。**アクセスキー**（ずっと使える鍵）は作りません。時間がたつと切れる、**一時的な認証情報** を使います。

- **IAM Identity Center を使う場合**：`aws configure sso` で設定し、`aws sso login` でサインインします。
- **コンソールのサインイン情報を使う場合**：`aws login` を実行し、ブラウザでサインインします。

どちらの方法でも、設定に **プロファイル**（名前を付けた設定）を使っているときは、**先に** 環境変数 `AWS_PROFILE` に、その名前を入れます。AWS CLI・boto3・CDK のすべてが、この名前の設定を使うようになります。

**Windows（PowerShell）**

```powershell
$env:AWS_PROFILE = "handson"   # 自分のプロファイルの名前
```

**Mac / Linux**

```bash
export AWS_PROFILE=handson     # 自分のプロファイルの名前
```

名前を付けずに設定した人（`default` を使う人）は、何もしなくてかまいません。ターミナルを開き直したら、もう一度設定します。

確かめます。

```bash
aws sts get-caller-identity
aws configure get region
```

1 つ目は 12 桁のアカウント ID が、2 つ目は `ap-northeast-1`（東京）が出れば成功です。リージョンが違うときは、次のように直します。

```bash
aws configure set region ap-northeast-1
```

> [!IMPORTANT]
> この実習では、IAM のロールや Cognito のユーザーを作ります。自分には、**管理者に近い権限** が必要です。必ず、学習用のアカウントを使ってください。エージェントに渡す権限は、05 章で小さくしぼります。

## 6. 予算アラートを作る（強く推奨）

生成 AI の料金は、**使ったトークンの量** で決まります。プログラムのまちがいで呼び続けると、気付かないうちに増えます。

1. コンソールで **Billing and Cost Management** → **予算** を開きます。
2. **予算を作成** → **テンプレートを使用** → **月次コスト予算** を選びます。
3. 金額を **5 USD** など小さめにし、通知先に自分のメールアドレスを入れて作ります。

> [!WARNING]
> 予算アラートは **知らせるだけ** で、止めてはくれません。しかも、料金の情報が届くまでに、数時間から 1 日ほど遅れます。だから、プログラムの側にも上限を付けます（07 章）。

学校や会社のアカウントで、この画面を開けないときは、講師に確認してください。

## 7. 使うモデルを決める

既定の **Claude Haiku 5.5** を使う人は、特別な申し込みは要りません。以前は「モデルアクセス」という画面で申し込みましたが、いまは、**はじめて呼んだときに自動で使えるようになります**。

知っておくことが 3 つあります。

- **はじめての呼び出しは、利用規約に同意したことになります。** Anthropic のモデルは AWS Marketplace を通した契約で、裏で手続きが進みます。最大で 15 分ほど、`AccessDeniedException` が出ることがあります。
- **最初に呼ぶ人に、契約の権限が要ります**（`aws-marketplace:Subscribe` など）。エージェントのロールには、この権限を渡しません。そこで、**03 章で、自分（管理者に近い権限）が最初の 1 回を呼びます**。
- 支払い方法が登録されていないアカウントでは、失敗することがあります。

使えるかどうかは、次のコマンドで調べられます。

```bash
aws bedrock get-foundation-model-availability --model-id anthropic.claude-haiku-5-5
```

`agreementAvailability` は契約の状態、`regionAvailability` はこのリージョンで使えるかどうかです。まだ呼んだことがないと、契約の状態は `NOT_AVAILABLE` などになります。03 章で呼んだあとに、もう一度見てください。

> [!NOTE]
> Claude Haiku 4.5 など、少し前の Anthropic のモデルを使うときは、利用目的を書くフォーム（First Time Use）の提出が必要です。Amazon Nova は AWS のモデルなので、Marketplace の契約はありません。会社や学校のアカウントで、モデルの利用が止められている場合は、講師に確認してください。

## 8. CDK の準備

**AWS CDK** は、AWS の構成を TypeScript などのコードで書く道具です。部品を入れます。

```bash
cd infra
npm install
```

はじめて使うアカウントでは、**ブートストラップ**（CDK がファイルを置く場所などを作る、最初の 1 回の準備）をします。

```bash
npx cdk bootstrap
cd ..
```

`Environment aws://123456789012/ap-northeast-1 bootstrapped` のように出れば成功です（数字は自分のアカウント ID です）。前にほかの教材で済ませていれば、`(no changes)` と出ます。

---

## ✅ チェックリスト

- [ ] `(.venv)` と出た状態で、テストが `OK` になった
- [ ] まねのモデルと話して、予約を 1 件、承認した
- [ ] `aws sts get-caller-identity` で、自分のアカウント ID が出た
- [ ] `aws configure get region` が `ap-northeast-1` になっている
- [ ] 予算アラートを作った
- [ ] `npx cdk bootstrap` が成功した

## 💡 考えてみよう

1. エージェントのロールに、Marketplace の契約の権限を渡さないのは、なぜでしょうか？
2. `agent/facility/` を、手元と AWS で同じコードにしておくと、何がうれしいでしょうか？

<details>
<summary>解答例</summary>

1. エージェントの仕事は、決まったモデルを呼ぶことだけだからです。契約の権限があると、プログラムが乗っ取られたり、まちがえたりしたときに、別の高いモデルの契約まで始められてしまいます。契約は、人が 1 回だけ行えばよい作業です。
2. 料金のかからない手元で、たくさん試せます。「手元では動いたのに、AWS では違う動きをする」ことも減ります。違いをデータの置き場所とモデルだけに閉じこめているので、問題が起きたときに、調べる場所もしぼれます。

</details>

---

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 道具を使うくり返しを書く →](03-converse-loop.md)

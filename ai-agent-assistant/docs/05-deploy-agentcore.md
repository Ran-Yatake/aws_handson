# 05 AgentCore で動かす

[← 04 道具・権限・承認の設計](04-tools-approval.md) ｜ [目次](../README.md) ｜ [次へ：06 悪い指示から守る →](06-injection-guardrails.md)

## この章のゴール

- CDK のコードの ①〜⑧ が、それぞれ何を作るのかを説明できる
- AgentCore Runtime との約束（`/ping` と `/invocations`）と、**会話ごとの microVM** を説明できる
- エージェントと承認の API を AWS に置き、本物のモデルで予約を 1 件通した
- エージェントのロールでは予約を書けないことを、IAM で確かめた

---

> [!WARNING]
> この章から、AWS にものを作ります。置いておくだけで時間ごとに料金がかかるものは **ありません**。ただし、話すたびに、モデル・ガードレール・Runtime の料金がかかります（1 回の頼みごとで 1 円以下が目安）。終わったら、必ず [08 後片付け](08-cleanup.md) を行ってください。

## 1. 作るもの

![全体構成図](../images/architecture.svg)

`infra/lib/ai-agent-assistant-stack.ts` を開いてください。コメントの番号と、次の表が対応しています。

| 番号 | 作るもの |
|---|---|
| ① | DynamoDB の表 3 つ（データ・承認待ち・使ったトークン） |
| ② | Cognito のユーザープールと、総務のグループ |
| ③ | Guardrails のガードレール |
| ④ | エージェントのロール（読むだけ） |
| ⑤ | AgentCore Runtime |
| ⑥ | 承認の Lambda（書けるのは、これだけ） |
| ⑦ | 承認の API（API Gateway の HTTP API） |
| ⑧ | 出力（手元の道具が使う値） |

設定は `infra/cdk.json` の `context` にあります。

| キー | 値 | 意味 |
|---|---|---|
| `modelId` | `jp.anthropic.claude-haiku-5-5` | 使うモデル |
| `promptVersion` | `v2` | システムプロンプトの版 |
| `dailyTokens` | `300000` | 1 人が 1 日に使えるトークン |

## 2. コードを読む

### ① 表

| 表 | キー | 入るもの |
|---|---|---|
| `ai-agent-assistant-data` | `pk` + `sk` | 部屋・備品・予約・30 分ごとの枠・持ち出し |
| `ai-agent-assistant-approvals` | `approvalId` | 承認待ち。期限の 7 日後に自動で消える（TTL） |
| `ai-agent-assistant-usage` | `利用者#日付` | 使ったトークンの数。7 日で消える |

30 分の枠は、`pk = SLOT#room-keyaki#2027-01-13`、`sk = 14:00` のように、**1 つの枠を 1 行** にしています。同じキーの行は 1 つしか作れないので、「まだ行がないときだけ書く」という条件で、二重の予約を防げます（04 章 4-4）。

**グローバルセカンダリインデックス**（GSI。別のキーで探すための索引）は 2 つです。`byOwner` は「この人の予約」、`byApprover` は「この人（グループ）が承認できるもの」を探します。

### ② 利用者

- `selfSignUpEnabled: false`：自分で登録はできません。管理者だけが、利用者を作れます。
- `soumu` グループ：入っている人のトークンには、`cognito:groups` に `soumu` が入ります。
- アプリクライアントは、**ユーザー名とパスワードを直接送る方法**（`USER_PASSWORD_AUTH`）を許しています。

> [!NOTE]
> この方法は、コマンドの画面で学ぶためのものです。本番の画面では、アプリがパスワードに触れない、**マネージドログイン**（Cognito が用意するサインインの画面）と PKCE を使います。作り方は [認証付きのチームボードを作ろう](../../serverless-auth-app/README.md) で学べます。

### ③ ガードレール

プロンプト攻撃を見つける設定です。中身は 06 章で読みます。ここでは 1 つだけ。日本語の文を調べるには、**Standard ティア** が必要で、そのために「リージョンをまたぐ処理」の設定（`crossRegionConfig`）を付けています。

### ④ エージェントのロール：読むだけ

![だれが、どの表に、何をできるか](../images/permission-split.svg)

| できること | 対象 |
|---|---|
| `GetItem`・`Query` | データの表と `byOwner` |
| `PutItem` だけ | 承認待ちの表 |
| `GetItem`・`UpdateItem` | 使ったトークンの表 |
| `ApplyGuardrail` | このガードレール |
| `InvokeModel` | 設定したモデル 1 つ |

**データの表に書く権限が、どこにもありません。** 04 章では、コードの作りで「申請まで」にしました。ここでは、同じことを IAM でも守ります。エージェントのコードにまちがいがあっても、乗っ取られても、予約は書きかえられません。

`agent/facility/` には、承認を実行するコード（`approvals.approve`）も入っています。それでも、このロールで動かせば、DynamoDB が断ります。**コードがあっても、権限がなければ動きません。**

モデルの許可は、`infra/lib/model-arns.ts` が `modelId` から作ります。推論プロファイルを使うときは、**プロファイル** と、**行き先のリージョンのモデル** の両方が要ります。`jp.` の行き先は、東京（`ap-northeast-1`）と大阪（`ap-northeast-3`）です。モデルのほうには、「このプロファイルを通したときだけ」という条件を付けています。

> [!NOTE]
> ロールには、CDK の部品が自動で足す権限もあります。`/aws/bedrock-agentcore/runtimes/*` へのログ、X-Ray、CloudWatch のメトリクス、AgentCore が使う ID のトークンの受け取り（`GetWorkloadAccessToken` など）、CDK の置き場所の S3 バケットの読み取りなどです。バケットの読み取りは、ほかの教材のファイルにも届く広さです。本番では、エージェント専用のバケットに分けます。

### ⑤ AgentCore Runtime

**Runtime** は、エージェントのプログラムを動かす場所です。コンテナか、**ZIP** で渡せます。この教材は ZIP です。Docker は要りません。

`infra/lib/python-bundle.ts` が、デプロイのときに次のことをします。

1. `agent/` をコピーする
2. 仮想環境の `pip` で、`agent/requirements.txt` のライブラリ（boto3）を集める
3. CDK が ZIP にして、S3 に送る

Runtime は **ARM64** の Linux で動きます。Windows や Mac で集めても動くのは、boto3 が、機械に合わせた部品を持たない（Python だけで書かれた）ライブラリだからです。数値計算のライブラリなどを足すときは、ARM64 の Linux 用のものを集める必要があります。

| 設定 | 値 | 意味 |
|---|---|---|
| `runtimeName` | `ai_agent_assistant` | 名前に `-` は使えない |
| `platformVersion` | `V2` | Runtime の土台の版。下の「会話の番号」と「写し取り」は、V2 の動き |
| `entrypoint` | `main.py` | 最初に動くファイル |
| `authorizerConfiguration` | Cognito | 入口でトークンを検証する |
| `allowlistedHeaders` | `Authorization` | 検証したトークンを、コードにも渡す |
| `idleRuntimeSessionTimeout` | 5 分 | 使わない時間が続いたら、会話を終える |
| `maxLifetime` | 30 分 | 1 つの会話の、最長の時間 |

Runtime との約束は、2 つの HTTP の入口だけです。`agent/main.py` は、Python の標準ライブラリだけで、これを用意しています。

| 入口 | 返すもの |
|---|---|
| `GET /ping` | `{"status": "Healthy"}` |
| `POST /invocations` | 頼みごとを受け取り、答えを JSON で返す |

![会話ごとの microVM](../images/runtime-session.svg)

**1 つの会話（セッション）に、1 つの microVM**（とても小さな仮想マシン）が割り当てられます。だから `main.py` は、会話の履歴をメモリに持つだけで済みます。ほかの人の会話とは、機械ごと分かれています。会話が終わると、microVM ごと消えます。

会話の番号（セッション ID）は、**最初に使った利用者に結び付けられます**。ほかの人が同じ番号を使うと、断られます。これは **プラットフォームバージョン V2** だけの働きです（V1 にはありません）。この教材では、`main.py` でも、同じ確認をしています。

> [!IMPORTANT]
> V2 の Runtime は、プログラムを 1 回起動した状態を写し取って、すべての会話の出発点に使います。起動のときに作った乱数・時刻・認証情報は、**全員が同じもの** を使うことになります。`main.py` の `LazyApp` が、最初の頼みごとが来てから準備をするのは、このためです。

### ⑥ 承認の Lambda

`lambda/approvals/handler.py` は、04 章の `approvals.py` を呼ぶだけの、薄いプログラムです。このロールだけが、データの表に書けます。承認待ちの表では、**新しく作る権限（`PutItem`）がありません**。申請する側と実行する側で、できることが、きれいに分かれています。

### ⑦ 承認の API

API Gateway の **HTTP API** に、**JWT オーソライザー**（トークンを検証する係）を付けています。トークンのない呼び出しは、Lambda に届く前に 401 で断られます。速さの上限は、1 秒に 10 回です。

### ⑧ 出力

`tools/` のプログラムが使う値を、`outputs.json` に書き出します。秘密の値は入っていません。

## 3. デプロイする

仮想環境が有効（`(.venv)`）で、AWS にサインインしていることを確かめます。**03 章で、本物のモデルを 1 回呼んでいること** も確かめてください。

```bash
cd infra
npx cdk synth -q
```

エラーが出なければ、デプロイします。

```bash
npx cdk deploy --outputs-file ../outputs.json
```

IAM の変更を許すか聞かれたら、内容を見て `y` を入れます。**5〜10 分ほど** かかります。Runtime の準備（起動して、写し取るまで）に、数分かかるためです。

```text
 ✅  AiAgentAssistantStack
…
```

教材フォルダに戻ります。

```bash
cd ..
```

最後に、Runtime の安全設定を確かめます。

```bash
python tools/enable_mmdsv2.py
```

```text
状態: READY / MMDSv2 の必須化: 済み
```

**MMDSv2** は、Runtime の中のプログラムが認証情報を受け取るしくみの、新しい版です。必須になっていない Runtime は、2026 年 6 月 30 日から呼び出せません。執筆時点で、CloudFormation（CDK の中身）には、この設定の項目がなく、自動で「済み」になるかどうかを公式ドキュメントで確かめられませんでした。「まだ」と出たら、次を実行し、数分後に、もう一度調べてください。

```bash
python tools/enable_mmdsv2.py --fix
```

> [!TIP]
> あとでデプロイし直したときも（07 章）、このコマンドで確かめてください。Runtime の作成で失敗したときは、09 章の「困ったとき」を見てください。

## 4. 利用者とデータを入れる

架空の利用者を 3 人作ります。パスワードは、自分で決めて入力します。画面には出ません。

```bash
python tools/create_users.py
```

```text
3 人に共通のパスワード（12 文字以上、英大文字・英小文字・数字を含む）:
もう一度:
staff-a を用意しました（グループ: なし）
staff-b を用意しました（グループ: なし）
soumu-a を用意しました（グループ: soumu）
```

> [!CAUTION]
> ふだん使っているパスワードを、使い回さないでください。この実習だけの、新しいパスワードにします。

練習用のデータを入れます。

```bash
python tools/seed_data.py
```

今日を基準に、明日とあさっての予約が 4 件入ります。

## 5. AWS のエージェントと話す

```bash
python tools/chat.py --user staff-a --remote
```

パスワードを入れると、会話が始まります。今度は、本物のモデルです。自分の言葉で頼んでみてください。

```text
あなた> 明日の午後、4人で1時間くらい打ち合わせしたいんだけど、いい部屋ある？
```

答えは毎回変わります。時間を聞き返されたり、候補を出されたりするでしょう。会話を続けて、予約の申請までたどり着いてください。`★ 承認待ちができました` と出たら、`/approve` です。

承認した中身が、本当に DynamoDB に入ったか、コンソールで見てみましょう。**DynamoDB** → **項目を探索** → `ai-agent-assistant-data` を開き、`pk` が `RES#res-` で始まる行を探してください。承認の番号と同じ並びの行が、あなたの予約です。

`ai-agent-assistant-approvals` の表も見てください。承認した申請の `status` が `DONE` になり、`closedBy` に承認した人の ID が入っています。

ほかにも、試してみましょう。

- `ノートPCを1台、あさってまで借りたい` → 総務の承認が要ります。`/user soumu-a` でサインインし直して、承認します。
- `予約 res-1001 を取り消して` → `staff-a` では、できません。
- `今日の天気は？` → 仕事の範囲の外です。

> [!NOTE]
> 最初の 1 回は、microVM の用意で、少し待つことがあります。`/new` や `/quit` を使うと、プログラムは会話の終わりを Runtime に伝え、microVM をすぐに止めます。伝えなくても、5 分使わなければ止まります。

## 6. 本当に書けないことを確かめる

「エージェントのロールでは、予約を書けない」を、IAM に聞いて確かめます。**IAM ポリシーシミュレーター** の API は、実際には操作せずに、許されるかどうかだけを答えます。

まず、ロールと表の ARN を取り出します。

**Windows（PowerShell）**

```powershell
$role = aws iam get-role --role-name ai-agent-assistant-agent --query Role.Arn --output text
$data = aws dynamodb describe-table --table-name ai-agent-assistant-data --query Table.TableArn --output text
$appr = aws dynamodb describe-table --table-name ai-agent-assistant-approvals --query Table.TableArn --output text
aws iam simulate-principal-policy --policy-source-arn $role --action-names dynamodb:GetItem dynamodb:PutItem dynamodb:UpdateItem dynamodb:DeleteItem --resource-arns $data --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output table
aws iam simulate-principal-policy --policy-source-arn $role --action-names dynamodb:GetItem dynamodb:PutItem dynamodb:UpdateItem --resource-arns $appr --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output table
```

**Mac / Linux**

```bash
role=$(aws iam get-role --role-name ai-agent-assistant-agent --query Role.Arn --output text)
data=$(aws dynamodb describe-table --table-name ai-agent-assistant-data --query Table.TableArn --output text)
appr=$(aws dynamodb describe-table --table-name ai-agent-assistant-approvals --query Table.TableArn --output text)
aws iam simulate-principal-policy --policy-source-arn $role --action-names dynamodb:GetItem dynamodb:PutItem dynamodb:UpdateItem dynamodb:DeleteItem --resource-arns $data --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output table
aws iam simulate-principal-policy --policy-source-arn $role --action-names dynamodb:GetItem dynamodb:PutItem dynamodb:UpdateItem --resource-arns $appr --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output table
```

| 表 | `GetItem` | `PutItem` | `UpdateItem` | `DeleteItem` |
|---|---|---|---|---|
| データ | `allowed` | `implicitDeny` | `implicitDeny` | `implicitDeny` |
| 承認待ち | `implicitDeny` | `allowed` | `implicitDeny` | ― |

`implicitDeny` は「どこにも許可が書いていないので、だめ」という意味です。エージェントは、承認待ちを作れますが、**自分で `DONE` に変えることも、中身を読み返すことも** できません。

> [!NOTE]
> `PutItem` は、同じ番号の行を上書きすることもできる操作です。コードでは「まだないときだけ」という条件を付けています（`attribute_not_exists`）。エージェントのコードごと乗っ取られた場合は、うその承認待ちを作れます。それでも、**本人か総務が、中身を見て承認しなければ、何も起きません**。守りを 2 枚にしておく理由です。

## 7. トークンなしで呼んでみる

承認の API の住所は、`outputs.json` の `ApprovalsApiUrl` です。トークンを付けずに呼びます。

**Windows（PowerShell）**

```powershell
$out = (Get-Content outputs.json -Encoding utf8 | ConvertFrom-Json).AiAgentAssistantStack
curl.exe -s -o NUL -w "%{http_code}`n" "$($out.ApprovalsApiUrl)/approvals"
```

**Mac / Linux**

```bash
url=$(python -c "import json; print(json.load(open('outputs.json'))['AiAgentAssistantStack']['ApprovalsApiUrl'])")
curl -s -o /dev/null -w "%{http_code}\n" "$url/approvals"
```

`401` と出ます。Lambda は動いていません。

---

## ✅ チェックリスト

- [ ] `cdk deploy` が成功し、`outputs.json` ができた
- [ ] 本物のモデルと話して、予約を 1 件、承認まで通した
- [ ] DynamoDB で、自分の予約と、`DONE` になった申請を見た
- [ ] エージェントのロールでは、データの表に書けないことを確かめた
- [ ] トークンなしの呼び出しが、`401` になった

## 💡 考えてみよう

1. エージェントのロールに、データの表への `PutItem` を付ければ、承認の Lambda は要らず、作りが簡単になります。何を失いますか？
2. 会話の履歴を microVM のメモリだけに置くと、どんなときに困りますか？

<details>
<summary>解答例</summary>

1. 「モデルがまちがえても、コードにまちがいがあっても、承認なしには変わらない」という保証を失います。守りが、コードの正しさ 1 枚だけになります。また、だれが承認したかの記録も、エージェント自身が書くことになり、あとから信用しにくくなります。
2. 会話が 5 分止まったり、30 分を超えたりすると、履歴が消えて、同じ話を最初からすることになります。スマートフォンと PC のように、あとから続きを話したい使い方にも合いません。続きが必要なら、履歴を DynamoDB や AgentCore Memory に保存します。その場合は、保存する期間と、個人情報の扱いを決めます。

</details>

---

[← 04 道具・権限・承認の設計](04-tools-approval.md) ｜ [目次](../README.md) ｜ [次へ：06 悪い指示から守る →](06-injection-guardrails.md)

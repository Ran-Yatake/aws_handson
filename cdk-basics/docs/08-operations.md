# 08 運用：失敗・ドリフト・watch

[← 07 環境分け](07-environments.md) ｜ [目次](../README.md) ｜ [次へ：09 ほかの教材を読む →](09-read-cdk.md)

## この章のゴール

- わざとデプロイを失敗させ、**ロールバック**（巻き戻し）の様子と、原因の探し方を体験した
- スタックの状態（`UPDATE_ROLLBACK_COMPLETE` など）を見て、次にすることを言える
- コンソールでの手作業の変更（**ドリフト**）を、`cdk drift` で見つけて直した
- `cdk watch` と **hotswap** の便利さと、**本番で使ってはいけない理由** がわかった

---

> [!NOTE]
> 料金：練習用の SSM パラメータ（標準）は無料です。ほかは、これまでに作ったものを使います。

## 1. わざと失敗させる

練習用の `labs/rollback/` を使います。**SSM パラメータストア**（設定の値を入れておく場所）に、値を 2 つ置くだけのスタックです。

```typescript
// ★ 08 章では、この 2 つの値を変えます
const GREETING = 'hello-v1';
const LIMIT = '10';

const greeting = new ssm.StringParameter(stack, 'Greeting', { stringValue: GREETING });

// L1 を使うのは、CDK の事前の検査を通り抜けて、AWS の側で失敗させるため
const limit = new ssm.CfnParameter(stack, 'Limit', {
  type: 'String',
  value: LIMIT,
  allowedPattern: '^[0-9]+$', // 数字だけを許す
});
limit.node.addDependency(greeting); // 必ず Greeting の後に更新する
```

`Limit` には、「**数字だけ**」（`^[0-9]+$`）という決まりが付いています。最後の行は「`Greeting` の後に、`Limit` を変える」という順番の指定です。

教材のいちばん上のフォルダから移動して、まず成功させます（`work` にいる人は、先に `cd ..`）。

```bash
cd labs/rollback
npx cdk deploy
```

次に、`app.ts` の 2 つの値を変えます。`LIMIT` は、数字ではない **まちがった値** です。

```typescript
const GREETING = 'hello-v2';
const LIMIT = 'ten';
```

```bash
npx cdk diff
```

```text
[~] AWS::SSM::Parameter MikazukiLabRollback/Greeting Greeting7772ECD5
 └─ [~] Value
     ├─ [-] hello-v1
     └─ [+] hello-v2
[~] AWS::SSM::Parameter MikazukiLabRollback/Limit Limit
 └─ [~] Value
     ├─ [-] 10
     └─ [+] ten
```

diff は、**まちがいだとは教えてくれません**。「変わる」と言っているだけです。そのままデプロイします。

```bash
npx cdk deploy
```

`❌  MikazukiLabRollback failed` と出て、途中で止まります。エラーの文の中に、`allowedPattern` に合わない、という意味の英語が入っているはずです。

### 何が起きたか

![更新が失敗したときの流れ](../images/rollback.svg)

コンソールの **CloudFormation** → `MikazukiLabRollback` → **イベント** を開き、時刻の順（下から上）に読みます。

1. `Greeting…` が `UPDATE_COMPLETE`（`hello-v2` に変わった）
2. `Limit` が `UPDATE_FAILED`（**ここが原因**。「状況の理由」に説明がある）
3. スタックが `UPDATE_ROLLBACK_IN_PROGRESS`（巻き戻し開始）
4. `Greeting…` が、もう一度更新される（`hello-v1` に **戻された**）
5. スタックが `UPDATE_ROLLBACK_COMPLETE`

成功していた `Greeting` も、元に戻っています。CloudFormation は「**全部成功か、全部元どおりか**」にして、中途半端な状態を残しません。確かめてみましょう。**Systems Manager** → **パラメータストア** で、`CFN-Greeting…` の値を見ると、`hello-v1` です。

> [!NOTE]
> CloudFormation は、更新を始める前にも、書き方のまちがいなどを調べます。この検査は少しずつ増えているので、`Greeting` が変わる **前に** 止まることがあるかもしれません。そのときは、ロールバックのイベントは出ません。`Greeting` が `hello-v1` のままなのを確かめ、上の図で流れを読んで、先に進んでください。

> [!IMPORTANT]
> 原因を探すときは、**時刻がいちばん早い `FAILED`** を見ます。後から出る `FAILED` や `Resource update cancelled` は、最初の失敗に巻き込まれただけのことが多いからです。

### 手元で気づけたかもしれない

この練習では、わざと **L1** の `CfnParameter` を使っています。L2 の `ssm.StringParameter` なら、同じまちがいを `cdk synth` のときに見つけてくれます。

```text
The supplied value (ten) does not match the specified allowedPattern (^[0-9]+$)
```

L2 を使う良さが、ここにもあります。ただし、L2 でも全部のまちがいには気づけません。「同じ名前のものがもうある」「上限に達した」などは、AWS に聞かないとわからないからです。

### 直して、もう一度

`LIMIT` を `'20'` に直して、デプロイします。前の状態にきれいに戻っているので、そのまま続けられます。

```bash
npx cdk deploy
```

### 状態の名前と、次にすること

| 状態 | 意味 | 次にすること |
|---|---|---|
| `CREATE_COMPLETE`・`UPDATE_COMPLETE` | 成功 | とくになし |
| `ROLLBACK_COMPLETE` | **最初の作成** に失敗し、作ったものを消した | このスタックは更新できない。消してから作り直す（`cdk deploy` は、自動で消してから作り直してくれる） |
| `UPDATE_ROLLBACK_COMPLETE` | 更新に失敗し、**前の状態に戻った** | 原因を直して、もう一度デプロイ |
| `UPDATE_ROLLBACK_FAILED` | **戻すのにも** 失敗した | 原因（手で消されたリソースなど）を直し、`npx cdk rollback <スタック名>` |
| `DELETE_FAILED` | 消せないものがあった（中身のあるバケットなど） | 原因を直し、もう一度消す |

> [!TIP]
> 失敗の理由をまとめて見せる `cdk diagnose` というコマンドもあります。執筆時点では **プレビュー** なので、`npx cdk --unstable=diagnose diagnose <スタック名>` のように、印を付けて使います。

練習用スタックを消して、`work` に戻ります。

```bash
npx cdk destroy
cd ../../work
```

## 2. ドリフト：手作業の変更を見つける

07 章で作った **開発用** の環境で行います。夜中に API が遅くなり、だれかがあわてて画面でメモリを増やした、という場面をまねします。

1. コンソールの **Lambda** で、名前が `MikazukiDev-Api-BookApiFunction…` の関数を開きます（`FunctionName` の出力と同じ名前です）。
2. **設定** → **一般設定** → **編集** を押します。
3. **メモリ** を `256` から `512` に変えて、**保存** を押します。

まず、いつもの diff を見ます。

```bash
npx cdk diff "MikazukiDev/Api"
```

違いは **ないと言われます**。diff は「コード」と「最後にデプロイしたテンプレート」を比べるだけで、**本物は見ていない** からです。

![diff と drift は、比べる相手が違う](../images/diff-vs-drift.svg)

次に、本物と比べるコマンドを使います。

```bash
npx cdk drift "MikazukiDev/Api"
```

```text
Stack MikazukiDev-Api
Modified Resources
[~] AWS::Lambda::Function MikazukiDev/Api/BookApi/Function BookApiFunction870DDC66
 └─ [~] /MemorySize
     ├─ [-] 256
     └─ [+] 512

1 resource has drifted from their expected configuration

✨  Number of resources with drift: 1
```

（表示の形は、CDK の版で少し変わることがあります。）`[-]` が本来の値、`[+]` が本物の値です。

### 直し方は 2 つ

- **手の変更がまちがいなら**：本物を、テンプレートに合わせて戻す
- **手の変更が正しいなら**：コードの `memorySize` を直して、デプロイする

ここでは、戻してみましょう。

```bash
npx cdk deploy "MikazukiDev/Api" --revert-drift
npx cdk drift "MikazukiDev/Api"
```

`No drift detected` と出れば、元に戻っています。

> [!NOTE]
> `--revert-drift` は、CloudFormation の新しい機能（**ドリフト対応の変更セット**）を使います。何も付けない `cdk deploy` は、コードに変更がなければ **何もせずに終わる** ので、ドリフトは直りません。もし `--revert-drift` でうまく戻らないときは、コンソールで `256` に戻してから、もう一度 `cdk drift` で確かめてください。

> [!WARNING]
> ドリフトの検出にも限りがあります。**スタックの外で新しく作られたもの** は見つかりません。また、対応していない種類のリソースや設定もあります。大事なのは、**コンソールで変えない** というチームの約束です。

## 3. watch と hotswap：開発を速くする

プログラムのことばを 1 つ直すたびに、`cdk deploy` で 1 分近く待つのは、たいへんです。開発のときだけ使える、速い方法があります。

| | ふつうの `cdk deploy` | `cdk deploy --hotswap` | `cdk watch` |
|---|---|---|---|
| すること | CloudFormation で更新 | Lambda のプログラムなどを、**直接** 入れ替える | ファイルの保存を見張り、変わるたびに hotswap |
| 速さ | 数十秒〜 | 数秒 | 数秒 |
| 失敗したときの巻き戻し | ある | **ない** | **ない** |
| テンプレートと本物 | 一致する | **ずれる**（わざとドリフトを作る） | **ずれる** |
| 本番で使えるか | 使う | **使わない** | **使わない** |

試してみましょう。

```bash
npx cdk watch "MikazukiDev/Api"
```

最初に 1 回デプロイの確認が動き、その後は待ち続けます。別のウィンドウのエディターで `work/lambda/book_api/app.py` の `MESSAGE` を変えて保存してください。ターミナルに変化が出て、数秒で終わります。開発用のページを読み込み直すと、ことばが変わっています。

`watch` は、Lambda のログも同じ画面に流してくれます。ページを開くたびに、`{"route": "GET /", …}` の行が出ます。

終わるときは、**Ctrl + C** を押します。

> [!NOTE]
> 何を見張るかは、`cdk.json` の `watch` に書いてあります。見張れるのは、**`cdk.json` のあるフォルダの中** です。Lambda のプログラムを `work/` の外に置くと、保存しても気づいてくれません。

### watch の後にすること

いま、開発用の Lambda の中身は、CloudFormation が知っているものと **ずれています**。最後に、ふつうのデプロイで整えます。

```bash
npx cdk deploy "MikazukiDev/Api" --revert-drift
```

> [!CAUTION]
> **hotswap と watch を、本番で使ってはいけません**。理由は 3 つあります。
>
> 1. CloudFormation を通らないので、失敗しても **巻き戻せない**
> 2. 本物とテンプレートがずれ、**次のデプロイで何が起きるか** が読みにくくなる
> 3. hotswap できない変更（表の設定など）は **入らないことがある** のに、終わったように見える
>
> `cdk deploy --express`（安定するのを待たずに終わる、速いデプロイ）も、開発用です。

### 場面ごとの使い分け

| 場面 | 使うもの |
|---|---|
| 1 人で、開発用の Lambda を何度も直している | `cdk watch` |
| 開発用で、構成も変えた | `cdk diff` → `cdk deploy` |
| 本番 | テスト → `cdk diff` を人が読む → `cdk deploy`（できれば CI/CD から） |
| 「なんだか本物の設定が違う」 | `cdk drift` |

---

## ✅ チェックリスト

- [ ] `Limit` の失敗で、`Greeting` も `hello-v1` に戻ったのを見た
- [ ] イベントの中から、いちばん早い `FAILED` を見つけた
- [ ] メモリを手で変えて、`cdk diff` では出ず、`cdk drift` では出ることを確かめた
- [ ] `cdk watch` でことばを変え、終わった後に `--revert-drift` で整えた
- [ ] `MikazukiLabRollback` を消した

## 💡 考えてみよう

- 本番で事故が起き、どうしてもすぐに、コンソールで設定を変えるしかありませんでした。落ち着いた後に、何をしますか。
- イベントに `FAILED` が 5 つ並んでいます。どれから見ますか。なぜですか。

<details>
<summary>解答例</summary>

- 何を・なぜ変えたかを記録し、**同じ変更をコードに入れて** デプロイします。そのままにすると、次に CloudFormation が同じところを更新したときに、手の変更が消えて、事故がもう一度起きるかもしれません。`cdk drift` で、ずれが残っていないことも確かめます。
- 時刻がいちばん早いものです。1 つが失敗すると、CloudFormation は、同時に進めていたほかの作業を取り消すので、後の `FAILED` は **巻き添え** のことが多いからです。

</details>

## 📝 SAA 試験のポイント

- CloudFormation は、失敗すると **自動でロールバック** する（既定）。原因は **イベント** の最初の失敗を見る。
- **ドリフト検出** は、CloudFormation の外で行われた変更を見つける。
- 手作業の変更を記録・検査するには、**AWS CloudTrail**（だれが・いつ・どの API を呼んだか）と **AWS Config**（設定がどう変わったか）。
- 設定の値は **Systems Manager パラメータストア**、秘密の値は SecureString か **Secrets Manager** に置く。
- **「開発を速くする機能」と「本番を安全にする機能」** は、目的が違う。本番は、巻き戻せる方法でデプロイする。

[← 07 環境分け](07-environments.md) ｜ [目次](../README.md) ｜ [次へ：09 ほかの教材を読む →](09-read-cdk.md)

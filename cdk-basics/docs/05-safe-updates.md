# 05 安全な更新：置き換えと、論理 ID の落とし穴

[← 04 API を育てる](04-api.md) ｜ [目次](../README.md) ｜ [次へ：06 部品とテスト →](06-constructs-tests.md)

## この章のゴール

- 更新の種類（**中断なし・一時的な中断・置き換え**）を区別できる
- 名前（construct ID）を直しただけで **データが消える** 様子を、練習用の表で体験した
- `cdk diff` の `[-]`・`[+]`・`destroy`・`orphan`・`replace` を見て、危ない変更に気づける
- データを守る方法を 4 つ言える

---

> [!CAUTION]
> この章では、**わざとデータを消します**。必ず `labs/replace/` の練習用スタック（`MikazukiLabReplace`）で行ってください。`work/` は、この章では変えません。

## 1. 更新には 3 つの種類がある

![更新の 3 つの種類](../images/update-types.svg)

CloudFormation がリソースを更新するとき、何が起きるかは、**どのプロパティ（設定）を変えたか** で決まっています。公式のテンプレートリファレンスには、プロパティごとに **Update requires**（更新に必要なこと）が書いてあります。

| Update requires | 意味 | 物理 ID |
|---|---|---|
| No interruption | 動いたまま変わる | 同じ |
| Some interruptions | 少しの間、止まることがある | 同じ |
| **Replacement** | **新しく作って、古いものを消す** | **変わる** |

置き換えのとき、CloudFormation は、**中のデータを引っ越してくれません**。

> [!TIP]
> 調べるときは、「AWS::DynamoDB::GlobalTable cloudformation」のように、リソースの種類の名前で検索します。種類の名前は、`cdk diff` の行に出ています。

## 2. 練習用の表を作る

`labs/replace/app.ts` は、表が 1 つだけの、小さなスタックです。`bin/` も `lib/` も使わず、1 つのファイルに書いています。

```typescript
// ★ 05 章では、この表の書き方を少しずつ変えて、何が起きるかを見ます
const table = new dynamodb.TableV2(stack, 'MemoTable', {
  partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
  removalPolicy: cdk.RemovalPolicy.DESTROY,
});

new cdk.CfnOutput(stack, 'BooksTableName', { value: table.tableName });
```

教材のいちばん上のフォルダから移動して、デプロイし、本を 3 冊入れます（`work` にいる人は、先に `cd ..` で 1 つ上に戻ります）。

```bash
cd labs/replace
npx cdk deploy
python ../../tools/books.py put --stack MikazukiLabReplace --count 3
```

最後に `3 冊入れました` と出ます。その前の行に出る **表の名前** の、最後の部分をメモしておきましょう（例：`MikazukiLabReplace-MemoTable68FB2B69-〇〇〇〇`）。

## 3. 実験 A：設定を足す（中断なし）

`app.ts` の `removalPolicy` の上に、1 行足します。**TTL**（決めた時刻を過ぎた項目を、自動で消す機能）の設定です。

```typescript
  timeToLiveAttribute: 'expiresAt',
```

```bash
npx cdk diff
```

```text
Resources
[~] AWS::DynamoDB::GlobalTable MikazukiLabReplace/MemoTable MemoTable68FB2B69
 └─ [+] TimeToLiveSpecification
     └─ {"AttributeName":"expiresAt","Enabled":true}
```

行の先頭は `[~]`（変わる）だけで、`replace` の文字はありません。デプロイして、データを確かめます。

```bash
npx cdk deploy
python ../../tools/books.py list --stack MikazukiLabReplace
```

表の名前は同じで、3 冊とも残っています。**これが安全な更新** です。

## 4. 実験 B：名前を直す（データが消える）

「`MemoTable` より、`StoreMemoTable` のほうがわかりやすい」と考えて、名前を直すことにします。`app.ts` の **`'MemoTable'` を `'StoreMemoTable'` に** 変えてください。設定は、何も変えません。

```bash
npx cdk diff
```

```text
Resources
[-] AWS::DynamoDB::GlobalTable MikazukiLabReplace/MemoTable MemoTable68FB2B69 destroy
[+] AWS::DynamoDB::GlobalTable MikazukiLabReplace/StoreMemoTable StoreMemoTableBAB8C1E5

Outputs
[~] Output BooksTableName BooksTableName: {"Value":{"Ref":"MemoTable68FB2B69"}} to {"Value":{"Ref":"StoreMemoTableBAB8C1E5"}}
```

「名前が変わる」とは、どこにも書いていません。書いてあるのは「**1 つ消えて（destroy）、1 つ増える**」です。

![construct ID を変えると、別のものになる](../images/logical-id.svg)

> [!IMPORTANT]
> `[-] … destroy` が、**DynamoDB・S3・RDS** などのデータを持つものに付いていたら、必ず手を止めます。本番なら、ここで `n` と答えるところです。

今回は練習なので、このままデプロイして、データを見ます。

```bash
npx cdk deploy
python ../../tools/books.py list --stack MikazukiLabReplace
```

```text
表: MikazukiLabReplace-StoreMemoTableBAB8C1E5-…
合計 0 冊
```

デプロイは **成功** と表示されるのに、データは **0 冊** になりました。エラーも、警告の画面も出ません。この静かさが、怖いところです。

> [!NOTE]
> CDK の確認（`Do you wish to deploy these changes`）は、既定では **権限が広がるとき** だけ出ます。表が消えるときには出ません。
>
> CloudFormation には、2026 年の終わりごろから、使っている表やバケットの削除・置き換えに気づいて知らせる **プロアクティブコントロール** という仕組みも加わりました。ただし、執筆時点の既定は「警告だけで、止めない」で、`cdk deploy` の画面には出ないことがあります。**自分で diff を読む** ことが、いまも基本です。

## 5. 実験 C：元に戻しても、データは戻らない

あわてて、`'StoreMemoTable'` を `'MemoTable'` に戻したとします。実際に戻して、デプロイしてみましょう。

```bash
npx cdk deploy
python ../../tools/books.py list --stack MikazukiLabReplace
```

論理 ID は `MemoTable68FB2B69` に戻りましたが、表の名前の最後の部分は、メモしたものと違うはずです。中身も 0 冊です。**コードは元に戻せますが、消えたデータは戻りません**。

## 6. 実験 D：守り方を、diff で見比べる

ここからは **デプロイせず、`cdk diff` だけ** で確かめます。1 つ終わるごとに、`app.ts` を元（`'MemoTable'` と `DESTROY`）に戻してください。

### 守り方 1：RETAIN にしておく

`RemovalPolicy.DESTROY` を `RemovalPolicy.RETAIN` に変えて **デプロイした後** で、名前を変えると、diff はこうなります（例を見るだけでかまいません）。

```text
[-] AWS::DynamoDB::GlobalTable MikazukiLabReplace/MemoTable MemoTable68FB2B69 orphan
[+] AWS::DynamoDB::GlobalTable MikazukiLabReplace/StoreMemoTable StoreMemoTableBAB8C1E5
```

`destroy` が **`orphan`**（みなしご）に変わりました。古い表は、CloudFormation の管理から外れるだけで、**本物とデータは残ります**。新しい空の表もできるので、データを移す作業は必要ですが、失うことはありません。

> [!WARNING]
> `RETAIN` は、**先にデプロイしておかないと効きません**。`DESTROY` のままの表に対して、「名前の変更」と「RETAIN への変更」を同時に行っても、古い表は、前にデプロイした `DESTROY` の設定で消えます。

### 守り方 2：論理 ID を固定する

どうしてもコードの名前を直したいときは、論理 ID だけを、前のものに固定できます。名前を `'StoreMemoTable'` に変え、`new cdk.CfnOutput(…)` の上に 1 行足します。

```typescript
(table.node.defaultChild as cdk.CfnElement).overrideLogicalId('MemoTable68FB2B69');
```

```bash
npx cdk diff
```

```text
[~] AWS::DynamoDB::GlobalTable MikazukiLabReplace/StoreMemoTable MemoTable68FB2B69
 └─ [~] Metadata
     └─ [~] .aws:cdk:path:
         ├─ [-] MikazukiLabReplace/MemoTable/Resource
         └─ [+] MikazukiLabReplace/StoreMemoTable/Resource
```

`[-]` と `[+]` の組が消え、変わるのはメモ書き（Metadata）だけになりました。`table.node.defaultChild` は、L2 の部品の中にある **L1 の部品** を取り出す書き方です。このように、L2 の中の L1 を直接さわる方法を **エスケープハッチ**（非常口）と呼びます。

### 守り方 3：cdk refactor（執筆時点ではプレビュー）

`cdk refactor` は、「これは削除と追加ではなく、**引っ越し** だ」と CloudFormation に伝えて、本物を残したまま論理 ID を変えるコマンドです。

```bash
npx cdk refactor --unstable=refactor --dry-run
```

`--dry-run` は、計画を見るだけで、何も変えません。`'StoreMemoTable'` に変えた状態で実行すると、古いパスと新しいパスの対応表が出ます。

> [!NOTE]
> 執筆時点の `cdk refactor` は **プレビュー** で、`--unstable=refactor`（変わるかもしれないことを承知で使う）が必要です。引っ越しと、設定の変更・追加・削除を **同時にはできません**。`cdk diff` に `(OR move to … via refactoring)` と出ることがあるのも、この機能の案内です。使う前に、[公式の説明](https://docs.aws.amazon.com/cdk/v2/guide/refactor.html) で最新の状態を確かめてください。

### 守り方 4：テストで見張る

「表の論理 ID は `Books8C439C90` のはずだ」というテストを書いておけば、だれかが名前を変えたときに、**デプロイの前に** 気づけます。06 章で実際に書きます。

### まとめ

| 守り方 | いつ使うか |
|---|---|
| construct ID を変えない | **いつでも**。最初に、長く使える名前を付ける |
| `RETAIN` と削除保護 | 本番のデータには必ず |
| 論理 ID のテスト | 本番のデータには必ず |
| `overrideLogicalId`・`cdk refactor` | どうしても名前や場所を変えたいとき |
| バックアップ | 上の全部が失敗したときのため |

## 7. 実験 E：プロパティが原因の置き換え

論理 ID が同じでも、置き換えになることがあります。`app.ts` を元に戻してから、`partitionKey` の上に 1 行足して、diff だけを見ます。

```typescript
  tableName: 'mikazuki-memo',
```

```text
[~] AWS::DynamoDB::GlobalTable MikazukiLabReplace/MemoTable MemoTable68FB2B69 replace
 └─ [+] TableName (requires replacement)
     └─ mikazuki-memo
```

行の最後に **`replace`**、変わるプロパティに **`(requires replacement)`** と出ました。表の名前は、後から変えられないプロパティだからです。

| diff の見え方 | 原因 | データ |
|---|---|---|
| `[-] … destroy` と `[+]` の組 | 論理 ID が変わった | 消える |
| `[~] … replace` | 置き換えが必要なプロパティが変わった | 消える（`RETAIN` なら古いものが残る） |
| `[~] … may be replaced` | 変え方によっては、置き換えになる | 公式の説明で確かめる |
| `[-] … orphan` | RETAIN のものが、スタックから外れた | 残る |

> [!TIP]
> **名前を固定した表** は、置き換えにもっと弱くなります。「新しいものを作ってから、古いものを消す」という順番なので、同じ名前では新しいものを作れず、更新が失敗します。物理名を決めないほうがよい理由の 1 つです。

## 8. 練習用スタックを片付ける

`app.ts` を元に戻し（`steps/` に見本はないので、上の 2 節のコードと見比べます）、スタックを消します。

```bash
npx cdk destroy
```

`Are you sure you want to delete: MikazukiLabReplace (y/n)?` に `y` と答えます。終わったら、いつもの場所に戻ります。

```bash
cd ../../work
```

---

## ✅ チェックリスト

- [ ] TTL を足したときは、データが残った
- [ ] construct ID を変えたら、`[-] destroy` と `[+]` が出て、データが 0 冊になった
- [ ] コードを元に戻しても、データは戻らないことを見た
- [ ] `overrideLogicalId` と `tableName` の diff を見比べた
- [ ] `MikazukiLabReplace` を消した

## 💡 考えてみよう

- `work/` の `BooksStack` で、`'BookApiFunction'` という名前を変えたら、何が起きるでしょうか。表の名前を変えたときと、困り方はどう違うでしょうか。
- 同僚が「diff に `[-]` が 1 つありますが、`[+]` も 1 つあるので、合計は同じです。問題ありません」と言っています。何と答えますか。

<details>
<summary>解答例</summary>

- Lambda 関数も、消して作り直しになります。ただし Lambda は **データを持たない**（状態がない）ので、プログラムから同じものがもう一度できます。表は、中のデータが失われるので、取り返しがつきません。**「状態を持つか」で、危険の大きさが変わります**。
- 「数は同じでも、**中のデータは引っ越しません**。`[-]` の種類がデータを持つものかどうかと、`destroy` か `orphan` かを確かめましょう」と答えます。

</details>

## 📝 SAA 試験のポイント

- CloudFormation の更新は、**プロパティごとに**「中断なし・一時的な中断・置き換え」が決まっている。
- 置き換えのときは、**新しいものを作ってから古いものを消す**。物理 ID が変わる。
- データを守る設定：**DeletionPolicy: Retain**、**UpdateReplacePolicy: Retain**（置き換えのとき）、スタックの **終了保護**（削除保護）、**スタックポリシー**（更新で変えてはいけないものを決める）。
- **DynamoDB の TTL** は、期限を過ぎた項目を追加料金なしで自動で消す。
- 更新の前に影響を見るなら **変更セット**（CDK では `cdk diff`）。

[← 04 API を育てる](04-api.md) ｜ [目次](../README.md) ｜ [次へ：06 部品とテスト →](06-constructs-tests.md)

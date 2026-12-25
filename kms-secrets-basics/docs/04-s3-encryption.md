# 04 S3 の暗号化と「読めない」実験

[← 03 KMS の基本](03-kms-basics.md) ｜ [目次](../README.md) ｜ [次へ：05 キーの運用 →](05-key-operations.md)

## この章のゴール

- **SSE-S3・SSE-KMS・DSSE-KMS・SSE-C** の違いを説明できる
- 「**S3 の権限はあるのに、KMS の権限がなくて読めない**」を体験し、2 つの方法で直した
- **バケットキー** が何を減らすかを説明できる
- **HTTPS 以外を拒否する** バケットポリシーを付けた

---

## 1. S3 の 4 つのサーバー側の暗号化

![S3 のサーバー側の暗号化](../images/s3-encryption-options.svg)

S3 では、2023 年 1 月から **新しいファイルは必ず暗号化** されます。何も選ばなければ **SSE-S3** です。

| 種類 | 鍵を持つ人 | 読むのに必要な権限 | 向いているとき |
|---|---|---|---|
| **SSE-S3** | S3 | S3 の権限だけ | 特別な決まりがない。いちばん手軽で、追加料金なし |
| **SSE-KMS** | KMS（`aws/s3` か、自分のキー） | S3 ＋ **KMS** の権限 | 鍵の権限を分けたい・使用履歴を残したい・止めたい |
| **DSSE-KMS** | KMS | S3 ＋ **KMS** の権限 | 2 層の暗号化が、決まりで求められる。料金は SSE-KMS より高い |
| **SSE-C** | **利用者** | S3 の権限 ＋ **鍵そのもの** | 鍵を AWS に預けられない、特別な場合 |

> [!IMPORTANT]
> **SSE-C は、2026 年 4 月から、新しいバケットでは既定で使えなく** なりました（SSE-C を使っていないアカウントの既存のバケットも同じ）。使うには、`PutBucketEncryption` API で、わざわざ有効にします。古い教材や問題集には「すぐ使える」と書かれていることがあります。

## 2. バケットを作る

1. コンソールで **S3** を開き、**バケットを作成**（Create bucket）を押します。
2. 次のように入れます。ほかは既定のままにします。

   | 項目 | 値 |
   |---|---|
   | バケット名 | `aoba-dental-records-＜自分の文字列＞`（小文字・数字・ハイフン。世界で 1 つだけの名前） |
   | パブリックアクセスをすべてブロック | **オン**（既定のまま） |
   | 暗号化タイプ（Encryption type） | **AWS Key Management Service キーを使用したサーバー側の暗号化 (SSE-KMS)** |
   | AWS KMS キー | **AWS KMS キーから選択する** → `aoba-dental-key` |
   | バケットキー（Bucket Key） | **無効にする**（Disable） |

3. **バケットを作成** を押します。

> [!NOTE]
> バケットキーは、ふつうは **有効のまま** にします。この章では、KMS とのやり取りをはっきり見るために、いったん無効にします（6 で有効にします）。

## 3. 暗号化の種類を変えて、ファイルを置く

`tools` フォルダで実行します（`＜バケット名＞` は自分のものに）。

```bash
python s3_encryption_demo.py upload --bucket ＜バケット名＞
```

```text
○ SSE-S3: demo/1-sse-s3.csv
○ SSE-KMS（aws/s3）: demo/2-sse-kms-aws-managed.csv
○ SSE-KMS（自分のキー）: demo/3-sse-kms-customer.csv
○ DSSE-KMS（自分のキー）: demo/4-dsse-kms.csv
× SSE-C: demo/5-sse-c.csv
    AccessDenied: …
```

5 つ目の **SSE-C が拒否される** のは、1 で説明した新しい既定のためです。**正しい動き** です。

S3 のコンソールで `demo/3-sse-kms-customer.csv` を開き、**サーバー側の暗号化設定** で、暗号化の種類とキーの ARN を確かめましょう。まとめて見るには、次のコマンドを使います。

```bash
python s3_encryption_demo.py list --bucket ＜バケット名＞
```

管理者のあなたは、どのファイルも開けます。S3 が裏で復号してくれるので、**暗号化されていることに気づかない** はずです。

## 4. 実験：S3 の権限はあるのに、読めない

![S3 の権限だけでは、暗号化したファイルは読めない](../images/key-policy-iam.svg)

受付の人のためのロールを作り、**S3 を読む権限だけ** を付けます。

### 4-1. ロールを作る

1. **IAM** → **ロール**（Roles）→ **ロールを作成**（Create role）を押します。
2. **信頼されたエンティティタイプ** で **AWS アカウント** → **このアカウント** を選び、**次へ** を押します。
3. 許可ポリシーは **何も選ばず** に **次へ** を押します。
4. ロール名を `aoba-reception-role` にして、**ロールを作成** を押します。

### 4-2. S3 を読む権限を付ける

1. 作ったロールを開き、**許可を追加** → **インラインポリシーを作成**（Create inline policy）→ **JSON** を選びます。
2. [`policies/reception-s3-read.json`](../policies/reception-s3-read.json) の中身を貼り付け、`BUCKET_NAME`（**2 か所**）を自分のバケット名に変えます。
3. **次へ** を押し、ポリシー名を `reception-s3-read` にして、**ポリシーの作成** を押します。

### 4-3. 読んでみる

```bash
python s3_encryption_demo.py read --bucket ＜バケット名＞ --role aoba-reception-role
```

```text
ロール aoba-reception-role に切り替えて読みます

○ 読めた   demo/1-sse-s3.csv（243 バイト）
○ 読めた   demo/2-sse-kms-aws-managed.csv（243 バイト）
× 読めない demo/3-sse-kms-customer.csv
    AccessDenied: User: arn:aws:sts::123456789012:assumed-role/aoba-reception-role/kms-demo is not authorized to perform: kms:Decrypt on resource: … because no identity-based policy allows the kms:Decrypt action
× 読めない demo/4-dsse-kms.csv
    AccessDenied: …
```

（エラーの文は、少し違うことがあります。）**同じバケット・同じ S3 の権限** なのに、結果が分かれました。

| ファイル | 結果 | 理由 |
|---|---|---|
| 1（SSE-S3） | ○ | KMS の権限がいらない |
| 2（SSE-KMS・`aws/s3`） | ○ | `aws/s3` のキーポリシーは、**S3 を通すなら、このアカウントの人に** 使用を許可している |
| 3・4（自分のキー） | × | このロールに `kms:Decrypt` を許可していない |

> [!IMPORTANT]
> 「SSE-KMS にすれば、S3 の権限だけの人は読めなくなる」とは限りません。**`aws/s3` では、読めてしまいます**。人を絞りたいなら、**カスタマーマネージドキー** を使います。

> [!TIP]
> 画面で試したい人は、右上のユーザー名 → **ロールの切り替え** で `aoba-reception-role` に切り替え、バケットの URL（`https://ap-northeast-1.console.aws.amazon.com/s3/buckets/＜バケット名＞`）を直接開いてください。このロールは、バケットの一覧は見られません。手順は「[スイッチロール](../../iam-basics/docs/06-roles-and-audit.md)」にあります。終わったら、必ず元のユーザーに戻ります。

## 5. 2 つの方法で直す

「受付の人にも、中身を見せてよい」と方針が変わったとして、読めるようにしてみます。

### 方法 A：IAM ポリシーで許可する

1. ロール `aoba-reception-role` に、もう 1 つインラインポリシーを付けます。中身は [`policies/reception-kms-decrypt.json`](../policies/reception-kms-decrypt.json) です。
2. `KEY_ARN` を、`aoba-dental-key` の ARN に変えます（KMS の画面でキーを開くと、上のほうに表示されます）。
3. ポリシー名を `reception-kms-decrypt` にして作ります。
4. 1 分ほど待ってから、4-3 のコマンドをもう一度実行します。**4 つとも読めます**。

`"kms:ViaService": "s3.ap-northeast-1.amazonaws.com"` という条件は、「**S3 を通したときだけ** 使ってよい」という意味です。このロールが KMS を直接呼んで復号することは、できません。

> [!WARNING]
> `Resource` に **エイリアスは書けません**（エイリアスそのものを指してしまいます）。キーの ARN を書きます。`"Resource": "*"` にすると、ほかのキーまで使えてしまうので避けます。

### 方法 B：キーポリシーで許可する

1. 方法 A のポリシー `reception-kms-decrypt` を **削除** し、また 3・4 が読めなくなることを確かめます。
2. KMS で `aoba-dental-key` を開き、**キーポリシー** タブの **キーユーザー**（Key users）→ **追加**（Add）で `aoba-reception-role` を選びます。
3. 4-3 のコマンドを実行します。今度も、4 つとも読めます。

**ポリシービュー** に切り替えると、`Allow use of the key` という文が増え、`kms:Encrypt`・`kms:GenerateDataKey*` なども許可されています。**方法 A より権限が広い** ことに注意しましょう。

| | 方法 A（IAM ポリシー） | 方法 B（キーポリシー） |
|---|---|---|
| 書く場所 | 使う人の側 | 鍵の側 |
| 見つけやすいこと | この人は何ができるか | この鍵を使えるのはだれか |
| 別アカウントの人 | これだけでは不可 | **必要**（相手側の IAM も必要） |

4. 最後に、キーユーザーから `aoba-reception-role` を **削除** して、「受付の人は読めない」状態に戻します。

## 6. バケットキーで、KMS へのリクエストを減らす

![S3 バケットキー](../images/bucket-key.svg)

SSE-KMS では、ファイルを読み書きするたびに KMS へのリクエストが発生します。ファイルが何百万個もあると、料金と、KMS の **1 秒あたりのリクエスト数の上限** が問題になります。**S3 バケットキー** は、S3 の中で短い間だけ使う鍵を作り、KMS へのリクエストを **最大 99% 減らします**。

1. バケットの **プロパティ** → **デフォルトの暗号化** → **編集** で、**バケットキー** を **有効にする** に変えて保存します。
2. **オブジェクト** タブ → **アップロード** で、PC の `tools/sample_data/patients_dummy.csv` をアップロードします。
3. `python s3_encryption_demo.py list --bucket ＜バケット名＞` を実行します。新しいファイルだけ `バケットキー: True` になっています。

> [!NOTE]
> - 設定を変えても、**すでにあるファイルは変わりません**。既存のファイルに使うには、コピーし直すなどの作業が必要です。
> - 暗号化コンテキストが、ファイルの ARN から **バケットの ARN** に変わります。CloudTrail の KMS の記録も減ります（05 章）。
> - S3 が手元のバケットキーを使っている間は、KMS は呼ばれず、**キーポリシーもその都度は確認されません**。
> - **DSSE-KMS では使えません**。

## 7. HTTPS 以外を拒否する（転送時の暗号化）

1. バケットの **アクセス許可**（Permissions）→ **バケットポリシー** → **編集** を開きます。
2. [`policies/bucket-https-only.json`](../policies/bucket-https-only.json) を貼り付け、`BUCKET_NAME`（**2 か所**）を変えて保存します。

`aws:SecureTransport` が `false`（＝HTTPS ではない）のリクエストを、**明示的に拒否** します。わざと HTTP でアクセスして、確かめましょう。

```bash
aws s3 ls s3://＜バケット名＞ --endpoint-url http://s3.ap-northeast-1.amazonaws.com
aws s3 ls s3://＜バケット名＞
```

1 つ目は `AccessDenied`、2 つ目（ふつうの HTTPS）は成功します。AWS CLI や SDK は、既定で HTTPS を使います。

---

## ✅ チェックリスト

- [ ] 暗号化の種類が違う 4 つのファイルを置き、SSE-C が拒否されることを確かめた
- [ ] 受付のロールで、1・2 は読めて、3・4 は読めないことを確かめた
- [ ] 方法 A・方法 B のそれぞれで読めるようにし、最後に元に戻した
- [ ] バケットキーを有効にし、新しいファイルが `True` になった
- [ ] HTTP でのアクセスが拒否された

## 💡 考えてみよう

- 受付の人に **ファイルを置くこと** だけを許可したいとき、KMS のどの権限が必要でしょうか。
- S3 で `AccessDenied` が出たとき、S3 のポリシーは正しいように見えます。次に何を確かめますか。

<details>
<summary>解答例</summary>

- SSE-KMS のファイルを置くには **`kms:GenerateDataKey`** が必要です（読むときは `kms:Decrypt`）。大きなファイルを分けて送る **マルチパートアップロード** では、`kms:Decrypt` も必要です。
- **ファイルの暗号化の種類と、キー** を確かめます。カスタマーマネージドキーなら、① エラーの文に `kms:Decrypt` がないか、② IAM ポリシーに KMS の許可があるか、③ キーポリシーが認めているか、④ キーが **有効** か、⑤ キーが別のアカウントのものではないか、を順に見ます。

</details>

## 📝 SAA 試験のポイント

- 「**使用履歴（監査）・鍵の権限を分けたい**」→ **SSE-KMS**。「**運用の手間が最小**」→ **SSE-S3**。「**2 層の暗号化**」→ **DSSE-KMS**。「**鍵は自社で持ち、AWS に保存しない**」→ **SSE-C** か **クライアント側の暗号化**。
- **SSE-KMS のファイルが読めない** → `kms:Decrypt`。**置けない** → `kms:GenerateDataKey`。
- 「SSE-KMS の **KMS の料金やスロットリング** を減らしたい」→ **S3 バケットキー**。
- 「**HTTPS だけ** を許可したい」→ バケットポリシーで `aws:SecureTransport` が `false` を **Deny**。
- 別アカウントと SSE-KMS のファイルを共有 → **カスタマーマネージドキー**（`aws/s3` は不可）。

[← 03 KMS の基本](03-kms-basics.md) ｜ [目次](../README.md) ｜ [次へ：05 キーの運用 →](05-key-operations.md)

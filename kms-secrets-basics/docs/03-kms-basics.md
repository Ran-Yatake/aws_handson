# 03 KMS の基本：キーとエンベロープ暗号化

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 S3 の暗号化 →](04-s3-encryption.md)

## この章のゴール

- カスタマーマネージドキー `aoba-dental-key` を作った
- **キーポリシー** と **IAM ポリシー** の関係を説明できる
- **エンベロープ暗号化** を Python で動かし、**データキー** の役割を説明できる
- **暗号化コンテキスト** が違うと復号できないことを確かめた

---

> [!WARNING]
> この章で作るキーは、**1 個につき月 1 USD ほど**（時間で割って計算。執筆時点）かかります。1 日なら数円ですが、**消すまで続きます**。

## 1. カスタマーマネージドキーを作る

1. コンソールの検索欄で `KMS` と入力し、**Key Management Service** を開きます。右上が **東京** であることを確かめます。
2. 左のメニューの **カスタマー管理型のキー**（Customer managed keys）→ **キーの作成**（Create key）を押します。
3. 次のように選んで、**次へ** を押します。

   | 項目 | 値 |
   |---|---|
   | キーのタイプ（Key type） | **対称**（Symmetric） |
   | キーの使用法（Key usage） | **暗号化および復号化**（Encrypt and decrypt） |

4. ラベルを入れて、**次へ** を押します。

   | 項目 | 値 |
   |---|---|
   | エイリアス（Alias） | `aoba-dental-key` |
   | 説明（Description） | `Aoba dental (fictional) data key` |
   | タグ | キー `Project`、値 `aoba-dental` |

5. **キー管理者**（Key administrators）は、**だれも選ばず** に **次へ** を押します。
6. **キーユーザー**（Key users）も、**だれも選ばず** に **次へ** を押します。
7. キーポリシーと設定の内容を確かめ、**完了**（Finish）を押します。

> [!IMPORTANT]
> **エイリアス・説明・タグに、秘密の情報や患者の名前を書かない** でください。CloudTrail の記録などに、平文で残ります。

**エイリアス**（別名）は、キーに付ける呼び名です。長いキー ID の代わりに `alias/aoba-dental-key` と書けます。あとで別のキーに付け替えることもできます。

確認用のコマンドです。

```bash
aws kms describe-key --key-id alias/aoba-dental-key --query "KeyMetadata.{Id:KeyId,State:KeyState,Manager:KeyManager,Spec:KeySpec}"
```

`State` が `Enabled`、`Manager` が `CUSTOMER` なら OK です。

## 2. キーポリシーを読む

作ったキーを開き、**キーポリシー**（Key policy）タブで **ポリシービューへの切り替え**（Switch to policy view）を押します。次の文があります。

```json
{
  "Sid": "Enable IAM User Permissions",
  "Effect": "Allow",
  "Principal": { "AWS": "arn:aws:iam::123456789012:root" },
  "Action": "kms:*",
  "Resource": "*"
}
```

**キーポリシー** は、キーに付けるリソースベースのポリシーで、**どのキーにも必ず 1 つ** あります。この `root` は「ルートユーザーだけ」という意味では **ありません**。「**このアカウントは、キーの権限を IAM ポリシーで配ってよい**」という意味です。

| キーポリシーの状態 | IAM ポリシーで `kms:Decrypt` を許可 | 結果 |
|---|---|---|
| 上の文が **ある** | している | **使える** |
| 上の文が **ある** | していない | 使えない |
| 上の文が **ない** | している | **使えない**（IAM の許可が効かない） |
| そのロールを **直接** 許可している | していない | **使える**（同じアカウントの場合） |

- ほかの多くのサービスでは、IAM ポリシーだけで許可できます。**KMS では、必ずキーポリシーが出発点** です。
- IAM ポリシーの **明示的な Deny** は、いつでも優先されます（「[評価ロジック](../../iam-basics/docs/05-evaluation-logic.md)」）。
- あなたがいまキーを使えるのは、AdministratorAccess（IAM）に `kms:*` が含まれ、上の文がそれを認めているからです。

> [!CAUTION]
> この `root` の文を消し、特定のユーザーだけを許可すると、**そのユーザーを削除したときに、だれもキーを管理できなく** なります（AWS サポートへの連絡が必要です）。

> [!TIP]
> **キー管理者** は、キーの設定や削除はできますが、暗号化・復号の権限は付きません。**キーユーザー** はその逆です。本番では、この 2 つを別の人にします。ただし、キー管理者はキーポリシーを変えられるので、自分に権限を足すことはできます。だから、変更の記録（CloudTrail）も見ます。

## 3. 小さなデータを直接暗号化する

`tools` フォルダで、ダミーの CSV を KMS に直接暗号化してもらいます。

```bash
aws kms encrypt --key-id alias/aoba-dental-key --plaintext fileb://sample_data/patients_dummy.csv --query CiphertextBlob --output text
```

読めない長い文字列（Base64 の暗号文）が表示されます。

ただし、`Encrypt` で直接暗号化できるのは **最大 4 KB（4,096 バイト）** です。大きなファイルを毎回 KMS に送るのは、時間もかかります。そこで、次の **エンベロープ暗号化** を使います。

## 4. エンベロープ暗号化

![エンベロープ暗号化](../images/envelope.svg)

**エンベロープ**（envelope）は「封筒」の意味です。

- **データ** は、使い捨ての **データキー** で暗号化する（自分の PC やサービスの中で。速い）
- **データキー** は、**KMS キー** で暗号化する（KMS の中で）
- 暗号文と、**暗号化されたデータキー** を、いっしょに置いておく

`tools/envelope_encrypt.py` を開いて、`encrypt` 関数を見てみましょう。

```python
res = kms.generate_data_key(KeyId=key_id, KeySpec="AES_256", EncryptionContext=context)
data_key, encrypted_data_key = res["Plaintext"], res["CiphertextBlob"]
nonce = os.urandom(12)
ciphertext = AESGCM(data_key).encrypt(nonce, plaintext, aad(context))
```

`GenerateDataKey` は、**同じデータキーを 2 つの形**（平文と、暗号化されたもの）で返します。暗号化が終わったら、平文のほうは捨てます。

### 暗号化する

```bash
python envelope_encrypt.py encrypt --file sample_data/patients_dummy.csv
```

```text
① GenerateDataKey: 平文のデータキー 32 バイト（表示しません）、暗号化されたデータキー 184 バイト
② PC の中で AES-256-GCM で暗号化: 243 バイト → 259 バイト
③ 平文のデータキーを捨てました
④ patients_dummy.enc.json に保存しました
```

（バイト数は、少し違うことがあります。）`patients_dummy.enc.json` をエディタで開いてください。患者の名前はどこにもなく、**暗号化されたデータキー**（`encrypted_data_key`）が、暗号文の隣に置いてあります。

### 復号する

```bash
python envelope_encrypt.py decrypt --file patients_dummy.enc.json
```

`restored_patients_dummy.csv` ができ、元の CSV と同じ内容になっています。KMS に送ったのは **暗号化されたデータキーだけ** で、患者のデータは送っていません。

> [!IMPORTANT]
> 暗号化されたデータキーは、暗号文の隣に置いても安全です。元に戻すには、KMS キーへの **`kms:Decrypt` の権限** が必要だからです。**S3・EBS・RDS・Secrets Manager なども、裏で同じことをしています**。

### 暗号化コンテキストを変えてみる

**暗号化コンテキスト** は、暗号化するときに付ける「ラベル」です。**復号のときも、まったく同じものを渡さないと失敗** します。わざと違うものを渡してみましょう。

```bash
python envelope_encrypt.py decrypt --file patients_dummy.enc.json --wrong-context
```

```text
KMS のエラー: InvalidCiphertextException
```

暗号化コンテキストは **秘密ではなく**、CloudTrail に平文で残ります。個人情報は入れず、「どのシステムの、どのファイルか」のような目印に使います。

> [!WARNING]
> このスクリプトは **しくみを学ぶためのもの** です。本番で自分で暗号化するときは、**AWS Encryption SDK** のような、実績のあるライブラリを使ってください。

---

## ✅ チェックリスト

- [ ] `aoba-dental-key` を作り、状態が **有効** になっている
- [ ] キーポリシーの `root` の文が、「IAM ポリシーに任せる」という意味だと説明できる
- [ ] エンベロープ暗号化で、ファイルを暗号化して元に戻せた
- [ ] 暗号化コンテキストが違うと `InvalidCiphertextException` になることを確かめた

## 💡 考えてみよう

- 1 GB のファイルを暗号化するとき、`Encrypt` ではなく `GenerateDataKey` を使う理由を 2 つ挙げてください。
- `patients_dummy.enc.json` を、うっかり人に渡してしまいました。中身を読まれるでしょうか。

<details>
<summary>解答例</summary>

- ① `Encrypt` は **4 KB まで** しか扱えません。② 1 GB をネットワークで KMS に送る代わりに、**手元で** 暗号化できるので速く、KMS へのリクエストも 1 回で済みます。データを KMS に送らなくてよいのも利点です。
- `aoba-dental-key` を使う権限（`kms:Decrypt`）がなければ読めません。相手が権限を持っている場合は読めるので、そのときはキーポリシーや IAM を見直します。`aoba-dental-key` を無効にすれば、だれも復号できなくなります（05 章）。ただし、**すでに復号したファイル** や、手に入れてしまった平文のデータキーまでは取り消せません。

</details>

## 📝 SAA 試験のポイント

- KMS の `Encrypt` は **4 KB まで**。大きなデータは **エンベロープ暗号化**（`GenerateDataKey`）。
- **IAM ポリシーだけでは、KMS キーは使えない**。キーポリシーが、IAM に任せるか、相手を直接許可している必要がある。
- 別アカウントに使わせるには、**キーポリシーで相手のアカウントを許可** ＋ **相手側の IAM ポリシーで許可** の両方。
- **KMS キー（対称）は KMS の外に出ない**。外に出るのはデータキー。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 S3 の暗号化 →](04-s3-encryption.md)

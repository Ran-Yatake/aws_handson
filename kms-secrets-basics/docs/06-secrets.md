# 06 シークレットの管理：取り出す・入れ替える

[← 05 キーの運用](05-key-operations.md) ｜ [目次](../README.md) ｜ [次へ：07 答え合わせ →](07-cdk.md)

## この章のゴール

- **Secrets Manager** と **Parameter Store** の違いと、選び方を説明できる
- ダミーの API キーを Secrets Manager に、設定値を Parameter Store に置いた
- Lambda から、**コードに値を書かずに** シークレットを取り出した
- ローテーション用の Lambda で、API キーを **自動で入れ替えた**

---

> [!IMPORTANT]
> 始める前に、`aoba-dental-key` が **有効** になっていることを確かめてください（05 章で無効や削除待機にしたままだと、この章は失敗します）。

## 1. Secrets Manager と Parameter Store

![Secrets Manager と Parameter Store](../images/secrets-vs-parameters.svg)

| | Secrets Manager | Parameter Store（標準） |
|---|---|---|
| 主な目的 | **秘密の値** | **設定値**（秘密の値も置ける） |
| 暗号化 | 必ず KMS で暗号化 | `SecureString` 型だけ KMS で暗号化 |
| 自動ローテーション | **ある**（RDS などは設定だけ。ほかは Lambda） | ない |
| 大きさ | 64 KB まで | 4 KB まで（アドバンストは 8 KB） |
| 別リージョンへの複製 | **ある** | ない |
| 別アカウントとの共有 | リソースポリシーで可能 | 標準は不可（アドバンストは可能） |
| 削除 | **7〜30 日の復旧期間** | **すぐ消える** |
| 料金 | **1 個につき月 0.40 USD ほど** ＋ API 1 万回につき 0.05 USD ほど | 標準のパラメータは **無料** |

（執筆時点）

迷ったら、「**定期的に入れ替えるか**」で選びます。入れ替えるなら Secrets Manager、設定値やめったに変えない値なら Parameter Store です。

## 2. ダミーの値を作る

```bash
python make_dummy_key.py
```

3 つの値が表示されます。**この画面を開いたまま**、3 と 4 で貼り付けます。貼り終えたら、画面を閉じます。

- **ダミーの API キー**（`DUMMY-` で始まる）
- **そのハッシュ**（SHA-256。元の値に戻せない「指紋」）
- **署名用の値**（`DUMMY-SIGN-` で始まる）

> [!WARNING]
> AWS CLI の `--secret-string` に値を直接書くと、**コマンドの履歴に残ります**。だから、ここではコンソールで入力します。

## 3. Secrets Manager に API キーを預ける

1. コンソールで **Secrets Manager** を開き、**新しいシークレットを保存する**（Store a new secret）を押します。
2. 次のように入れて、**次** を押します。

   | 項目 | 値 |
   |---|---|
   | シークレットのタイプ | **その他のシークレットのタイプ**（Other type of secret） |
   | キー/値のペア（1 つ目） | `service` ： `moshimoshi-bin` |
   | キー/値のペア（2 つ目） | `api_key` ： 作った **ダミーの API キー** |
   | 暗号化キー | `aoba-dental-key` |

3. **シークレットの名前** に `aoba-dental/reminder-api`、説明に `Dummy key for a fictional service` を入れて、**次** を押します。
4. ローテーションは **設定せず** に **次** → **保存**（Store）を押します。
5. 一覧からシークレットを開き、**シークレットの ARN** を控えます（最後に、ランダムな 6 文字が付いています）。

## 4. Parameter Store に 2 つの値を置く

1. コンソールで **Systems Manager** を開き、左のメニューの **パラメータストア**（Parameter Store）→ **パラメータの作成**（Create parameter）を押します。
2. 次の 2 つを作ります。

   | 名前 | 利用枠 | タイプ | KMS キー | 値 |
   |---|---|---|---|---|
   | `/aoba-dental/vendor/accepted-key-hashes` | 標準 | **文字列**（String） | ― | 作った **ハッシュ** |
   | `/aoba-dental/app/message-signature` | 標準 | **安全な文字列**（SecureString） | `alias/aoba-dental-key` | 作った **署名用の値** |

1 つ目は、「もしもし便」が **受け付けるキーの台帳** の代わりです。本物の値ではなくハッシュを置くので、台帳を見てもキーはわかりません。

SecureString の動きを、CLI で確かめます。

```bash
aws ssm get-parameter --name /aoba-dental/app/message-signature --query Parameter.Value --output text
aws ssm get-parameter --name /aoba-dental/app/message-signature --with-decryption --query Parameter.Value --output text
```

1 つ目は **暗号文のまま**、2 つ目（`--with-decryption`）は、KMS で復号された値が返ります。2 つ目には `kms:Decrypt` の権限が必要です。

> [!NOTE]
> Git Bash で `/aoba-dental/…` が Windows のパスに変わってしまうときは、PowerShell で実行してください。

## 5. Lambda からシークレットを取り出す

### 5-1. 関数を作る

1. **Lambda** → **関数の作成** → **一から作成** で、次のように作ります。

   | 項目 | 値 |
   |---|---|
   | 関数名 | `aoba-send-reminder` |
   | ランタイム | **Python 3.12** |
   | 実行ロール | **基本的な Lambda アクセス権限で新しいロールを作成** |

2. **コード** タブの `lambda_function.py` の中身を全部消し、[`lambda/send_reminder/app.py`](../lambda/send_reminder/app.py) を貼り付けて、**Deploy** を押します。
3. **設定** → **一般設定** → **編集** で、**タイムアウト** を **30 秒** にします。
4. **設定** → **環境変数** → **編集** で、次の 4 つを入れます。

   | キー | 値 |
   |---|---|
   | `SECRET_ID` | `aoba-dental/reminder-api` |
   | `VENDOR_PARAM` | `/aoba-dental/vendor/accepted-key-hashes` |
   | `SIGNATURE_PARAM` | `/aoba-dental/app/message-signature` |
   | `CACHE_SECONDS` | `60` |

> [!IMPORTANT]
> 環境変数に入れたのは、**シークレットの「名前」だけ** です。**API キーそのものを環境変数に入れてはいけません**。関数の設定を見られる人なら、だれでも読めてしまいます。

### 5-2. わざと、権限なしで動かす

**テスト** タブで、イベント名を `reminder`、イベント JSON を次のようにして保存し、**テスト** を押します。

```json
{ "patient_id": "DUMMY-0001" }
```

`AccessDeniedException` で失敗します。実行ロールに、`secretsmanager:GetSecretValue` の権限がないからです。

### 5-3. 必要な権限だけを付ける

1. **設定** → **アクセス権限** → **ロール名** のリンクを押し、IAM の画面を開きます。
2. **許可を追加** → **インラインポリシーを作成** → **JSON** で、[`policies/send-reminder-lambda.json`](../policies/send-reminder-lambda.json) を貼り付けます。
3. 次の 3 つを自分の値に変えて、`send-reminder` という名前で作ります。

   | 書いてある文字 | 変える値 |
   |---|---|
   | `SECRET_ARN` | 3 で控えたシークレットの ARN |
   | `ACCOUNT_ID` | 自分の 12 桁のアカウント ID |
   | `KEY_ARN` | `aoba-dental-key` の ARN |

4. 1 分ほど待って、もう一度 **テスト** を押します。

```json
{
  "status": "sent",
  "patient_id": "DUMMY-0001",
  "key_fingerprint": "c6fc13de",
  "secret_version": "a1b2c3d4",
  "from_cache": false,
  "signed": true
}
```

（指紋と版の値は、人によって違います。）続けてもう一度押すと、`from_cache` が `true` になります。

> [!NOTE]
> `kms:Decrypt` も必要なのは、シークレットを **カスタマーマネージドキー** で暗号化したからです。既定の `aws/secretsmanager` なら、同じアカウントの中では `kms:Decrypt` を足す必要はありません。

### 5-4. コードを読む

```python
if not force and _cache["value"] and now < _cache["expires"]:
    return _cache["value"], _cache["version"], True
res = secrets.get_secret_value(SecretId=SECRET_ID)
```

- **キャッシュ**：毎回取りに行くと、時間も料金もかかるので、60 秒だけメモリに覚えておきます。
- **取り直し**：キーが拒否されたら、シークレットを **1 回だけ取り直して** やり直します。入れ替えの直後に古い値を覚えていても、自動で直ります。
- **ログ**：キーそのものは出さず、**指紋**（ハッシュの先頭 8 文字）だけを出します。

> [!TIP]
> 自分でキャッシュを書く代わりに、AWS が用意した **AWS Parameters and Secrets Lambda Extension**（レイヤー）を使う方法もあります。既定で 5 分間キャッシュします。

## 6. API キーを自動で入れ替える

![シークレットのローテーション](../images/secret-rotation.svg)

Secrets Manager のローテーションは、「**値を新しくする**」だけではありません。**相手のサービスにも新しい値を登録し、使えることを試してから切り替えます**。

| 手順 | すること | この教材では |
|---|---|---|
| ① `createSecret` | 新しい値を作り、`AWSPENDING` として保存 | `DUMMY-` で始まるランダムな値 |
| ② `setSecret` | 相手のサービスに登録 | 台帳に、**新旧 2 つ** のハッシュを書く |
| ③ `testSecret` | 新しい値で使えるか試す | 台帳に新しいハッシュがあるか |
| ④ `finishSecret` | `AWSCURRENT` を新しい版に付け替え | 前の版には `AWSPREVIOUS` が付く |

### 6-1. ローテーション用の Lambda を作る

1. 5-1 と同じように、関数 `aoba-rotate-api-key`（Python 3.12）を作ります。
2. [`lambda/rotate_api_key/app.py`](../lambda/rotate_api_key/app.py) を貼り付けて、**Deploy** を押します。
3. **タイムアウト** を **30 秒** にします。
4. 環境変数に、`VENDOR_PARAM` ＝ `/aoba-dental/vendor/accepted-key-hashes` を入れます。
5. 実行ロールに、[`policies/rotate-api-key-lambda.json`](../policies/rotate-api-key-lambda.json) をインラインポリシー `rotate-api-key` として付けます。`SECRET_ARN`（**2 か所**）・`ACCOUNT_ID`・`KEY_ARN` を変えてください。

このポリシーの `kms:EncryptionContext:SecretARN` という条件は、「**このシークレットのためだけ** に、キーを使ってよい」という意味です。03 章の暗号化コンテキストが、ここで役に立っています。

### 6-2. Secrets Manager に、呼び出しを許可する

1. `aoba-rotate-api-key` の **設定** → **アクセス権限** → **リソースベースのポリシーステートメント** → **アクセス許可を追加**（Add permissions）を押します。
2. **AWS のサービス** を選び、次のように入れて保存します。

   | 項目 | 値 |
   |---|---|
   | サービス | **Secrets Manager** |
   | ステートメント ID | `allow-secrets-manager` |
   | ソースアカウント | 自分のアカウント ID |
   | アクション | `lambda:InvokeFunction` |

**ソースアカウント** を入れるのは、ほかのアカウントのシークレットから、この関数を呼ばせないためです（**混乱した代理** の対策）。

### 6-3. ローテーションを有効にする

1. Secrets Manager で `aoba-dental/reminder-api` を開き、**ローテーション** タブ → **ローテーションを編集**（Edit rotation）を押します。
2. 次のようにして、**保存** を押します。

   | 項目 | 値 |
   |---|---|
   | 自動ローテーション | **オン** |
   | スケジュール | **30 日** ごと |
   | シークレットの保存時にすぐにローテーションする（Rotate immediately…） | **チェックを付ける** |
   | ローテーション関数 | `aoba-rotate-api-key` |

3. 1 分ほど待って、版のラベルを確かめます。

   ```bash
   aws secretsmanager describe-secret --secret-id aoba-dental/reminder-api --query VersionIdsToStages
   ```

   ```json
   {
       "a1b2c3d4-…": ["AWSPREVIOUS"],
       "e5f6a7b8-…": ["AWSCURRENT", "AWSPENDING"]
   }
   ```

   `AWSCURRENT` が、新しい版に移っていれば成功です（`AWSPENDING` は、表示されないこともあります）。
4. CloudWatch Logs の `/aws/lambda/aoba-rotate-api-key` で、`createSecret` → `setSecret` → `testSecret` → `finishSecret` の順に動いたことを確かめます。

### 6-4. アプリは、直さなくてよい

`aoba-send-reminder` の **テスト** を押します。前に取った値を覚えている間は古い指紋のまま、60 秒を過ぎると **新しい指紋** になります。どちらでも **`status` は `sent`** です。

- 台帳に **新旧 2 つ** を登録したので、古いキーを覚えているアプリも、しばらく動き続けます。
- アプリは「いまの版（`AWSCURRENT`）」を取るだけなので、**コードも環境変数も変えていません**。

> [!NOTE]
> もう一度入れ替えたいときは、**ローテーション** タブの **シークレットをすぐにローテーションさせる**（Rotate secret immediately）を押します。間隔は、最短で **4 時間** ごとにできます。

> [!TIP]
> RDS・Aurora などのパスワードなら、ローテーション用の Lambda を自分で書く必要はほとんどありません。「[EC2 と RDS で 2 層構成](../../rds-two-tier/docs/04-create-rds.md)」では、RDS の管理機能を使っています。

## 7. だれがシークレットを取り出したか

CloudTrail の **イベント履歴** で、イベントソースを `secretsmanager.amazonaws.com` にすると、`GetSecretValue` や `RotateSecret` が見つかります。**値そのものは記録されません**。

---

## ✅ チェックリスト

- [ ] API キーを Secrets Manager に、台帳と署名用の値を Parameter Store に置いた
- [ ] 権限がないと Lambda が失敗し、付けると `sent` になった
- [ ] ローテーションで `AWSCURRENT` が新しい版に移り、4 つの手順がログに出た
- [ ] コードを直さずに、新しいキーが使われた

## 💡 考えてみよう

- `setSecret` で、台帳を新しいキー **だけ** にしたら、何が起きるでしょうか。
- ローテーションが、`testSecret` で失敗しました。アプリはどうなりますか。

<details>
<summary>解答例</summary>

- `setSecret` から `finishSecret` までの間、`AWSCURRENT` はまだ古いキーなので、アプリが **取り直しても拒否され**、リマインドが送れない時間ができます。新旧の 2 つを、少しの間だけ両方使えるようにするのがコツです。データベースで 2 人のユーザーを交互に使う **交代ユーザー戦略** も、同じ考え方です。
- `AWSCURRENT` は古い版のままなので、**アプリはそのまま動き続けます**。新しい版は `AWSPENDING` のまま残るので、ログで原因を調べて直します。Secrets Manager は、失敗すると何度かやり直します。

</details>

## 📝 SAA 試験のポイント

- 「**自動でローテーション**」「DB の認証情報」→ **Secrets Manager**。「設定値を安く・階層で管理」→ **Parameter Store**。
- 「コードや環境変数に認証情報を書かない」→ **Secrets Manager ＋ IAM ロール**。
- カスタマーマネージドキーで暗号化したシークレットには、`GetSecretValue` と **`kms:Decrypt`** の両方が必要。
- ローテーションは **Lambda** が行う（RDS などの **マネージドローテーション** は Lambda 不要）。版は `AWSCURRENT`・`AWSPENDING`・`AWSPREVIOUS`。
- 災害対策で別リージョンでも使いたい → Secrets Manager の **レプリケーション**。

[← 05 キーの運用](05-key-operations.md) ｜ [目次](../README.md) ｜ [次へ：07 答え合わせ →](07-cdk.md)

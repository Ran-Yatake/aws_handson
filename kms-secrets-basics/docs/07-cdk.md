# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 シークレットの管理](06-secrets.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- `infra/` の CDK のコード ①〜⑨ と、コンソールで作ったものの **対応** がわかる
- `grantRead` が、S3 と KMS の **両方** の権限を付けることを確かめた
- デプロイして、「受付は読めない・歯科医師は読める」と、最初のローテーションを確かめた

---

## 1. CDK とは

**AWS CDK** は、AWS の構成を **プログラム（ここでは TypeScript）** で書く道具です。`cdk synth` で CloudFormation のテンプレートに変換し、`cdk deploy` で作ります。こうした管理のしかたを **Infrastructure as Code（IaC）** と呼びます。

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

名前が違うので、コンソール編のものと同じアカウントに並べて置けます。

> [!WARNING]
> CDK 版でも **KMS キーとシークレットが 1 つずつ増え**、その分の月額（1 日で数円ほど）がかかります。確かめたら、08 章で消してください。

## 2. 準備

Node.js 22 以上と、02 章で設定した AWS CLI を使います。

```bash
cd kms-secrets-basics/infra
npm install
npx cdk bootstrap
```

`cdk bootstrap` は、アカウントとリージョンごとに 1 回だけの準備です。済んでいる人が、もう一度実行しても問題ありません。

## 3. コードを読む

`infra/lib/kms-secrets-basics-stack.ts` を開き、番号順に読みます。

### ① 共通の設定

名前の先頭 `kms-secrets-basics` と、タグ `Project` を決めています。

### ② カスタマーマネージドキー

```ts
const key = new kms.Key(this, 'DentalKey', {
  alias: `alias/${project}-key`,
  enableKeyRotation: true,
  rotationPeriod: Duration.days(props.keyRotationDays),
  pendingWindow: Duration.days(props.keyPendingDays),
  removalPolicy: RemovalPolicy.DESTROY,
});
```

- `removalPolicy` の既定は **RETAIN**（残す）です。データを守るための既定ですが、学習では **キーが残って課金が続く** ので、`DESTROY` にしています。
- `DESTROY` でも、すぐには消えません。`pendingWindow`（7 日）の **削除待機** になります。
- キーポリシーを書かないと、CDK は 03 章で見た「IAM に任せる」文を入れます。

> [!WARNING]
> **本番のキーに `DESTROY` を使ってはいけません**。スタックを消しただけで、データが永久に読めなくなるおそれがあります。

### ③ バケット

```ts
const bucket = new s3.Bucket(this, 'RecordsBucket', {
  encryption: s3.BucketEncryption.KMS,
  encryptionKey: key,
  bucketKeyEnabled: true,
  enforceSSL: true,
  ...
});
```

`enforceSSL: true` の 1 行が、04 章の 7 で貼り付けたバケットポリシーに当たります。

### ④ 2 つのロール

```ts
receptionRole.addToPolicy(new iam.PolicyStatement({
  actions: ['s3:GetObject', 's3:ListBucket'], ...
}));
bucket.grantRead(dentistRole);
```

- **受付** は、S3 の権限だけを手で書いています。だから読めません。
- **歯科医師** は `grantRead` を使っています。バケットがカスタマーマネージドキーで暗号化されているので、CDK が **`kms:Decrypt` もいっしょに** 付けます。

### ⑤ シークレット

```ts
generateSecretString: {
  secretStringTemplate: JSON.stringify({ service: 'moshimoshi-bin (fictional)' }),
  generateStringKey: 'api_key', ...
},
```

**値をコードに書かず、Secrets Manager に作らせます**。値を書くと、Git や CloudFormation のテンプレートに残ってしまいます。

### ⑥ もしもし便の台帳

最初の値は `NOT-REGISTERED` です。デプロイの直後の、最初のローテーションで書き換わります。

> [!NOTE]
> **CloudFormation（と CDK）では、`SecureString` のパラメータを新しく作れません**。値がテンプレートに残るのを避けるためと考えるとよいでしょう。だから CDK 版には、06 章の `message-signature` がありません（Lambda の `SIGNATURE_PARAM` を空にして、使わないようにしています）。

### ⑦ ローテーション

```ts
secret.addRotationSchedule('Rotation', {
  rotationLambda: rotateFn,
  automaticallyAfter: Duration.days(props.secretRotationDays),
});
```

06 章の 6-1〜6-3（シークレットの権限・KMS の権限・呼び出しの許可・スケジュール）を、まとめて行います。

> [!NOTE]
> CDK は、シークレットに「`DeleteSecret` を拒否する」リソースポリシーも付けます。ローテーション中のシークレットを、手でうっかり消さないためのものです。CDK 版は、コンソールではなく `cdk destroy` で消してください。

### ⑧ リマインドの Lambda

`secret.grantRead(reminderFn)` で、`GetSecretValue`（ロールの IAM ポリシー）と `kms:Decrypt`（**キーポリシー**）の両方が付きます。キーポリシーには、「Secrets Manager を通したときだけ」という `kms:ViaService` の条件も入ります。

### ⑨ 出力

動作確認のコマンドを表示します。

## 4. synth でテンプレートを見る

```bash
npx cdk synth
```

次のものを探してみましょう（AWS の認証情報なしでも動きます）。

- `AWS::KMS::Key` の `EnableKeyRotation: true`・`PendingWindowInDays: 7`、`KeyPolicy` の `kms:ViaService`
- `AWS::S3::Bucket` の `BucketKeyEnabled: true`、`AWS::S3::BucketPolicy` の `aws:SecureTransport`
- `ReceptionRoleDefaultPolicy…`（S3 だけ）と、`DentistRoleDefaultPolicy…`（`kms:Decrypt` もある）
- `AWS::SecretsManager::RotationSchedule` の `rate(30 days)`

## 5. デプロイして確かめる

```bash
npx cdk deploy
```

確認の質問に、内容を見て `y` を入れます。数分で終わり、**Outputs** が表示されます。`tools` フォルダで、出力されたコマンドを順に実行します。

1. **UploadCommand**：ファイルを置きます（SSE-C は、ここでも拒否されます）。
2. **ReadAsReceptionCommand**：`demo/3`・`demo/4` が **読めません**。
3. **ReadAsDentistCommand**：4 つとも **読めます**。
4. Lambda の `kms-secrets-basics-send-reminder` を、06 章と同じイベントでテストします。`status` が **`sent`** なら、最初のローテーションが終わって、台帳にキーが登録されています。`rejected` のときは、1〜2 分待ってから、もう一度試します。
5. 使用履歴も見てみましょう。

   ```bash
   python key_history.py --key alias/kms-secrets-basics-key
   ```

## 6. 対応表

| コンソール編 | CDK | 違い |
|---|---|---|
| `aoba-dental-key`（03・05 章） | ② `kms.Key` | 自動ローテーションは最初から有効 |
| キーユーザーの追加（04 章の方法 B） | ⑧ `secret.grantRead` | キーポリシーに、`ViaService` の条件つきで入る |
| バケット・HTTPS の強制（04 章） | ③ `s3.Bucket` | バケットキーは最初から有効 |
| `aoba-reception-role`（04 章） | ④ `ReceptionRole` | 比べるための `DentistRole` もある |
| `aoba-dental/reminder-api`（06 章） | ⑤ `Secret` | 値は Secrets Manager が作る |
| `/aoba-dental/vendor/…`（06 章） | ⑥ `StringParameter` | 最初の値は `NOT-REGISTERED` |
| `/aoba-dental/app/message-signature` | （なし） | SecureString は CloudFormation で作れない |
| 2 つの Lambda とポリシー（06 章） | ⑦⑧ | 同じコード。ロググループは **保持 1 週間** |

---

## ✅ チェックリスト

- [ ] ①〜⑨ と、コンソールの操作の対応がわかる
- [ ] 受付のロールと歯科医師のロールのポリシーの違いを、テンプレートで見つけた
- [ ] 受付は読めず、歯科医師は読めることを確かめた
- [ ] `kms-secrets-basics-send-reminder` が `sent` になった

## 💡 考えてみよう

- `new secretsmanager.Secret(...)` に、API キーの値をそのまま書くと、どこに残るでしょうか。

<details>
<summary>解答例</summary>

- ① ソースコード（Git の履歴）、② `cdk.out` のテンプレート、③ CDK がテンプレートを置く S3 バケット、④ CloudFormation の「テンプレート」タブ、に残ります。どれか 1 つでも見られれば漏れます。だから、値は **Secrets Manager に作らせる** か、入れ物だけを作って、値はあとから安全な方法で入れます。

</details>

## 📝 SAA 試験のポイント

- IaC に **シークレットの値を書かない**。`GenerateSecretString` や **動的参照**（`{{resolve:secretsmanager:…}}`）を使う。
- 守りたいデータのリソースには **`DeletionPolicy: Retain`** を付ける。KMS キーは特に注意。
- S3 の読み取りを許可するときは、**KMS キーの権限もセット** で考える。

[← 06 シークレットの管理](06-secrets.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

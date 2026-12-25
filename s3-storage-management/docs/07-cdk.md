# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 受け渡しと通知](06-share-notify.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- `infra/` の CDK のコード ①〜⑨ を読み、コンソールで作ったものとの **対応** がわかる
- **2 つのリージョン** に、2 つのスタックで作る方法を説明できる
- `cdk synth` で、ライフサイクルとレプリケーションの設定がテンプレートになっていることを確かめた
- デプロイして、複製と通知が動くことを確かめた

---

## 1. CDK とは

**AWS CDK（Cloud Development Kit）** は、AWS の構成をプログラム（この教材では TypeScript）で書く道具です。`cdk synth` で **CloudFormation のテンプレート** に変換し、`cdk deploy` でその通りに作ります。このように構成をコードで管理することを **Infrastructure as Code（IaC）** と呼びます。

ストレージの設定は、特にコードと相性がよいです。「バージョニングを入れ忘れた」「大阪側のライフサイクルルールを忘れた」といった、**見えにくい設定もれ** を防げるからです。

CDK 版のバケット名は `namioto-photo-cdk-<アカウント ID>` なので、コンソール編のものと並べて置けます。

## 2. 準備

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| AWS CLI | v2（02 章で設定済み） | `aws sts get-caller-identity` |

```bash
cd s3-storage-management/infra
npm install
npx cdk bootstrap
```

`bootstrap` は、CDK がデプロイに使うバケットやロールを、**アカウントとリージョンごとに 1 回** 作る作業です。この教材は 2 つのリージョンを使うので、**東京と大阪の両方** に作られます。ほかの教材で東京だけ済ませた人も、もう一度実行してください（済んでいるリージョンは、そのままです）。

## 3. コードを読む

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（リージョン・ライフサイクルの日数） |
| `infra/bin/app.ts` | ① 2 つのスタックを組み立てる |
| `infra/lib/names.ts` | バケットの名前（2 つのスタックで共通） |
| `infra/lib/photo-replica-stack.ts` | ② 大阪のバケット |
| `infra/lib/photo-main-stack.ts` | ③〜⑨ 東京のバケット・ルール・通知 |

### ① 2 つのリージョンに、2 つのスタック

```ts
const replica = new PhotoReplicaStack(app, 'S3StorageReplicaStack', { env: { account, region: replicaRegion }, ... });
const main = new PhotoMainStack(app, 'S3StorageMainStack', { env: { account, region }, ... });
main.addStackDependency(replica);
```

CloudFormation の **スタックは 1 つのリージョン** のものです。だから、大阪と東京で分けます。レプリケーションは **送信先のバケットが先に必要** なので、`addStackDependency` で「大阪が先」と決めています。削除のときは、逆の順（東京が先）になります。

### ② 大阪のバケット

`versioned: true` がバージョニングです。05 章で学んだとおり、**ライフサイクルルールは複製されない** ので、大阪側にも `cleanup-replica` を書いています。コンソール編では作らなかったルールです。

### ③ 送信先を「名前で」参照する

```ts
export const REPLICA_BUCKET_NAME = `namioto-photo-cdk-replica-${Aws.ACCOUNT_ID}`;
const replica = s3.Bucket.fromBucketName(this, 'Replica', REPLICA_BUCKET_NAME);
```

別のリージョンのスタックの値は、そのままでは参照できません。そこで、**両方のスタックが同じ式から名前を作り**、名前で参照します。`Aws.ACCOUNT_ID` は **デプロイするときに決まる値** なので、コードにアカウント ID を書かずに済み、`synth` に認証情報もいりません。

### ④ 東京のバケット

`blockPublicAccess: BLOCK_ALL`（公開しない）、`encryption: S3_MANAGED`（SSE-S3）、`enforceSSL: true`（HTTP でのアクセスを断るバケットポリシー）を書いています。最後の 1 つは、コンソール編にはない守りです。

### ⑤ ライフサイクルルール

```ts
{
  id: 'originals-archive',
  prefix: 'originals/',
  transitions: [
    { storageClass: s3.StorageClass.INFREQUENT_ACCESS, transitionAfter: Duration.days(props.originalsToIaDays) },
    { storageClass: s3.StorageClass.DEEP_ARCHIVE, transitionAfter: Duration.days(props.originalsToDeepArchiveDays) },
  ],
},
```

| コード | コンソールの画面 |
|---|---|
| `transitions` | オブジェクトの現行バージョンをストレージクラス間で移動 |
| `expiration` | オブジェクトの現行バージョンを有効期限切れにする |
| `noncurrentVersionExpiration` | オブジェクトの非現行バージョンを完全に削除 |
| `expiredObjectDeleteMarker` | 期限切れのオブジェクト削除マーカーを削除する |
| `abortIncompleteMultipartUploadAfter` | 不完全なマルチパートアップロードを削除 |

### ⑥ レプリケーション

```ts
replicationRules: [{ id: 'to-osaka', destination: replica, priority: 1, deleteMarkerReplication: false }],
```

コンソールの「新しいロールの作成」にあたる **IAM ロールは、CDK が自動で** 作ります。読む権限は東京のバケットだけ、書く権限は大阪のバケットだけに絞られています。

### ⑦ 消すときの設定

`removalPolicy: DESTROY` と `autoDeleteObjects: true` で、`cdk destroy` のときに **すべての版と削除マーカーを消してから** バケットを削除します。

> [!CAUTION]
> これは **学習用** の設定です。本番の写真のバケットに付けると、スタックの削除で **写真が全部なくなります**。本番では `RemovalPolicy.RETAIN`（既定）にします。

### ⑧ イベント通知

`addEventNotification` を書くと、通知の設定と一緒に、**キューのアクセスポリシー**（06 章で手で書いた JSON）も自動で付きます。

### ⑨ 出力

デプロイが終わると、バケットの名前とキューの名前が表示されます。

## 4. synth でテンプレートを見る

```bash
npx cdk synth S3StorageMainStack
```

次のものを探してみましょう。

- `AWS::S3::Bucket` の `VersioningConfiguration`・`LifecycleConfiguration`・`ReplicationConfiguration`
- `AWS::IAM::Policy` の `s3:GetObjectVersionForReplication` と `s3:ReplicateObject`（`Resource` が別々のバケット）
- `AWS::SQS::QueuePolicy` の `Principal: Service: s3.amazonaws.com` と `aws:SourceArn`
- `Custom::S3AutoDeleteObjects` と `Custom::S3BucketNotifications`（CDK が裏で使う、小さな Lambda の仕事）

## 5. デプロイする

```bash
npx cdk deploy --all
```

大阪 → 東京の順に作られます。IAM の変更の確認が出たら、内容を見て `y` を入力します（スタックごとに聞かれます）。

```text
Outputs:
S3StorageMainStack.PhotoBucketName = namioto-photo-cdk-123456789012
S3StorageMainStack.UploadQueueName = s3-storage-management-upload-queue
```

## 6. 動作を確かめる

コンソールで `namioto-photo-cdk-…` を開き、**`photos/uploads` フォルダごと** アップロードします（**フォルダを追加**）。そのあと、`tools` フォルダで実行します。バケット名は、出力されたものに変えてください。

```bash
python read_events.py --queue s3-storage-management-upload-queue
python replication_status.py --source namioto-photo-cdk-123456789012 --replica namioto-photo-cdk-replica-123456789012
```

1. 通知は `customer-001.png` の 1 件だけです（設定のときの `s3:TestEvent` も出ることがあります）。
2. 1〜2 分後に、2 つのファイルとも `COMPLETED` になります。
3. バケットの **管理** タブで、3 つのライフサイクルルールとレプリケーションルールが、コンソール編と同じ形で見えます。

## 7. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編 | CDK | 違い |
|---|---|---|
| 東京のバケット（03・04 章） | ④ `s3.Bucket` | 最初からバージョニング有効。HTTPS だけに限定 |
| ライフサイクルルール 3 つ（04 章） | ⑤ `lifecycleRules` | 同じ |
| 大阪のバケット（05 章） | ② `PhotoReplicaStack` | 大阪側にも掃除のルールがある |
| ルール `to-osaka` と IAM ロール（05 章） | ⑥ `replicationRules` | ロールは CDK が作り、`destroy` で消える |
| SQS のキューとアクセスポリシー（06 章） | ⑧ `sqs.Queue`・`addEventNotification` | ポリシーは自動 |
| 署名付き URL・マルチパート（06 章） | なし | 設定ではなく、**使うときの操作** だから |
| 復元（03 章）・版を戻す（04 章） | なし | 同上 |

---

## ✅ チェックリスト

- [ ] スタックを 2 つに分ける理由を言える
- [ ] `synth` のテンプレートで、ライフサイクルとレプリケーションの設定を見つけた
- [ ] `npx cdk deploy --all` が成功した
- [ ] 通知と複製が動くことを確かめた

## 💡 考えてみよう

- `cdk.json` の `deliveriesExpireDays` を 90 から 30 に変えてデプロイすると、すでに置いてある 60 日前の納品用の写真はどうなるでしょうか。

<details>
<summary>解答例</summary>

ライフサイクルルールは **既存のオブジェクトにも効く** ので、60 日前の写真はすぐに期限切れの対象になり、次の処理で削除マーカーが付きます。コードの 1 行の変更で、たくさんのデータに影響が出ます。だから、レビューと、`npx cdk diff` での確認が大切です。バージョニングが有効なので、非現行の 30 日が過ぎるまでは戻せます。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation のスタックは 1 リージョン**。同じテンプレートを多くのリージョン・アカウントに配るなら **StackSets**。
- **IaC** なら、災害対策のリージョンにも同じ構成を正確に作れる。
- バケットを消すには **空** でなければならない。CloudFormation の **DeletionPolicy: Retain** で、スタックを消してもデータを残せる。
- 転送中の暗号化を強制するには、バケットポリシーで `aws:SecureTransport` が `false` のアクセスを **拒否** する。

[← 06 受け渡しと通知](06-share-notify.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

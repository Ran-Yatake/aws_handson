# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 バックアップを取る →](04-backup.md)

## この章のゴール

- CDK のコード ①〜⑮ が、それぞれ何を作っているかを説明できる
- 東京と大阪のスタックが、**値を受け渡さずに「決まった名前」でつながっている** ことを説明できる
- `npx cdk deploy --all` で 2 つのスタックを作った
- 架空の予約データを入れ、サイトを開き、**ベースライン**（正しい状態の記録）を取った

---

## 1. ファイルの構成

| ファイル | 中身 |
|---|---|
| `infra/cdk.json` | 設定値（リージョン・保持日数・07 章で使うホスト名） |
| `infra/bin/app.ts` | 設定を読み、スタックを組み立てる（大阪 → 東京 → 切り替えの順） |
| `infra/lib/primary-stack.ts` | 東京。①〜⑩ |
| `infra/lib/dr-stack.ts` | 大阪。⑪〜⑮ |
| `infra/lib/reservation-api.ts` | 予約 API の部品（Lambda + ロググループ + API Gateway）。東京・大阪で共通 |
| `infra/lib/dns-stack.ts` | 切り替えのしくみ。⑯〜⑳（07 章で使う） |
| `lambda/api/app.py` | 予約 API（Python 3.12） |
| `site/index.html` | 予約サイト（1 枚の HTML） |

## 2. 設定を確かめる

`infra/cdk.json` の `context` を開きます。

```json
"context": {
  "primaryRegion": "ap-northeast-1",
  "drRegion": "ap-northeast-3",
  "backupRetentionDays": 3,
  "copyRetentionDays": 3,
  "pitrRecoveryDays": 7,
  "primaryApiHost": "",
  "drApiHost": "",
  "dnsAvailabilityZone": "ap-northeast-3a",
  "drillZoneName": "minamo-drill.internal",
  "healthCheckIntervalSeconds": 30
}
```

| キー | 意味 | 最初の値 |
|---|---|---|
| `primaryRegion` / `drRegion` | ふだんの場所 / DR の場所 | 東京 / 大阪 |
| `backupRetentionDays` | 毎日のバックアップを残す日数 | 3（本番では 35 日・1 年など、決まりに合わせる） |
| `copyRetentionDays` | 大阪へのコピーを残す日数 | 3 |
| `pitrRecoveryDays` | PITR で戻れる日数（1〜35） | 7 |
| `primaryApiHost` / `drApiHost` | 07 章で書く。空なら切り替えのしくみは作らない | 空 |

## 3. コードを読む（東京：①〜⑩）

`infra/lib/primary-stack.ts` を開き、丸数字のコメントを順に読みながら進めましょう。

![全体構成図](../images/architecture.svg)

### ① 共通：教材のリソースの目印と、大阪の「決まった名前」

```ts
Tags.of(this).add('Project', project);   // 'backup-dr-drill'
const drVaultName = `${project}-osaka-vault`;
const drVaultArn = `arn:${Aws.PARTITION}:backup:${props.drRegion}:${Aws.ACCOUNT_ID}:backup-vault:${drVaultName}`;
const replicaBucketName = `${project}-site-${Aws.ACCOUNT_ID}-${props.drRegion}`;
```

- `Project=backup-dr-drill` のタグは、`tools/` のスクリプトの **安全装置** が確かめる目印です（「このタグがないテーブル・バケットには触らない」）。
- 東京のスタックは、大阪のボールトとバケットを、**決まった名前から組み立てた ARN・名前** で指します。CDK には、別のリージョンのスタックの値を受け取るしくみ（クロスリージョン参照）もありますが、裏で補助のリソースが増え、削除の順番の問題も起きやすいので、この教材では使いません。

> [!NOTE]
> 「決まった名前」でつなぐので、**大阪のスタックを先に作る** 必要があります（東京のレプリケーションとバックアップのコピーの、受け取り先だからです）。`bin/app.ts` の `primary.addStackDependency(dr)` が、「値は受け渡さず、作る順番だけを決める」設定です。

### ② 予約のテーブル（DynamoDB・PITR あり）

```ts
pointInTimeRecoverySpecification: {
  pointInTimeRecoveryEnabled: true,
  recoveryPeriodInDays: props.pitrRecoveryDays,   // 7
},
deletionProtection: false, // 学習用：cdk destroy で消せるように（本番は true）
```

- **PITR**（ポイントインタイムリカバリ）を有効にすると、**戻せる日数の範囲の好きな秒** に戻せます（05 章）。戻せる日数は 1〜35 日で選べます（執筆時点）。費用はテーブルの大きさで決まり、日数で大きくは変わりません（詳しくは料金ページで確認しましょう）。
- 読み書きの量に合わせて費用がかかる **オンデマンド** にしています。

> [!WARNING]
> **学習用の簡略化**：`deletionProtection: false`（削除保護なし）にしています。本番の大事なテーブルは **削除保護を有効** にし、`cdk destroy` やコンソールの誤操作でテーブルごと消えないようにします。

### ③ サイトのバケット（バージョニング + 大阪へのレプリケーション）

```ts
versioned: true,
lifecycleRules: [{ id: 'expire-old-versions', noncurrentVersionExpiration: Duration.days(7) }],
replicationRules: [{
  id: 'to-osaka',
  destination: replicaBucket,        // 大阪のバケット（名前で指す）
  priority: 1,
  deleteMarkerReplication: false,    // 削除マーカーは大阪へ送らない
}],
```

- **バージョニング**：上書き・削除しても、前の版（バージョン）が残ります。レプリケーションにも必須です。
- **古い版は 7 日で消す** ライフサイクルのルールで、費用が増え続けないようにしています。
- **レプリケーション（CRR）**：東京に置いたファイルを、大阪のバケットへ自動で複製します。`deleteMarkerReplication: false` なので、東京でファイルを消しても **大阪には残ります**（05 章で確かめます）。

> [!NOTE]
> レプリケーションは、**設定したあとに置いたファイル** から複製されます。だから、サイトのファイルはデプロイの **あと** に `seed.py` で置きます。

### ④ 擬似障害のスイッチ（SSM パラメータ）

`/backup-dr-drill/maintenance-mode` に `off` を入れて作ります。07 章で `failover.py outage` が `on` にすると、東京の API がすべて **503** を返します。本物のリージョンの障害は起こせないので、これで「東京が止まった」ことにします。

### ⑤ 予約 API（`lib/reservation-api.ts`）

```ts
this.api = new apigw.LambdaRestApi(this, 'Api', {
  handler: this.fn,
  endpointTypes: [apigw.EndpointType.REGIONAL],
  cloudWatchRole: false,
  deployOptions: { stageName: 'prod', throttlingRateLimit: 20, throttlingBurstLimit: 40 },
  ...
```

- 東京と大阪で **同じ部品** を使います。違うのは、環境変数（`TABLE_NAME`・`SITE_ROLE`・`MAINTENANCE_PARAM`）だけです。
- `lambda/api/app.py` を開いてみましょう。`/health` は、**スイッチが on なら 503**、**テーブルがなければ 503**（大阪でリストアする前）、それ以外は **200** を返します。Route 53 のヘルスチェック（07 章）は、この `/health` を見ます。
- ロググループは自分で作り（`/aws/lambda/backup-dr-drill-api-primary`、保存 1 週間）、`cdk destroy` で消えるようにしています。

> [!WARNING]
> **学習用の簡略化**：予約 API は **認証なし** で、だれでも呼べます（CORS も `*`）。本番では、Cognito や IAM の認証を付け、呼べるサイトを絞ります。教材の API の URL は人に教えないようにしましょう。

### ⑥ バックアップの保管庫（ボールト）

```ts
const vault = new backup.BackupVault(this, 'Vault', {
  backupVaultName: `${project}-tokyo-vault`,
  removalPolicy: RemovalPolicy.DESTROY,
});
```

**ボールト**（vault＝金庫）は、バックアップ（**リカバリーポイント**）をしまう場所です。`RemovalPolicy.DESTROY` にしていますが、**中にリカバリーポイントが 1 つでも残っていると、削除に失敗します**。08 章で、先に中身を消す理由です。

### ⑦ AWS Backup が使う IAM ロール

AWS が用意した管理ポリシー `AWSBackupServiceRolePolicyForBackup`（バックアップ用）と `...ForRestores`（リストア用）を付けたロールです。名前にリージョンを入れているのは、IAM のロールの名前が **アカウントで 1 つ**（リージョンをまたいで共通）だからです。

### ⑧ バックアッププラン：毎日 3:00 → 大阪へコピー

```ts
scheduleExpression: events.Schedule.cron({ minute: '0', hour: '3' }),
scheduleExpressionTimezone: TimeZone.ASIA_TOKYO,
startWindow: Duration.hours(1),
completionWindow: Duration.hours(3),
deleteAfter: Duration.days(props.backupRetentionDays),          // 3 日
copyActions: [{
  destinationBackupVault: backup.BackupVault.fromBackupVaultArn(this, 'OsakaVault', drVaultArn),
  deleteAfter: Duration.days(props.copyRetentionDays),          // 3 日
}],
```

- **いつ**（毎日 3:00 日本時間）・**どれだけ残す**（3 日）・**どこへコピー**（大阪のボールト）を決めます。
- `startWindow`（1 時間以内に始める）・`completionWindow`（3 時間以内に終える）は、バックアップの「窓」です。
- 授業では 3:00 を待てないので、04 章で **今すぐのバックアップ（オンデマンド）** を取ります。

### ⑨ バックアップの対象（リソースの割り当て）

```ts
plan.addSelection('Selection', {
  resources: [backup.BackupResource.fromDynamoDbTable(table)],
  role: backupRole,
});
```

予約のテーブルをプランに割り当てます。S3 のサイトは、AWS Backup ではなく **バージョニング + レプリケーション** で守ります（AWS Backup で S3 をバックアップすることもできます。09 章）。

### ⑩ 出力

`tools/` のスクリプトが読む値（API の URL・テーブル名・バケット名・ボールト名・ロールの ARN など）を出力します。

## 4. コードを読む（大阪：⑪〜⑮）

`infra/lib/dr-stack.ts` を開きます。

| 番号 | 作るもの | ポイント |
|---|---|---|
| ⑪ | タグ | `Project=backup-dr-drill`・`DrRole=dr` |
| ⑫ | ボールト `backup-dr-drill-osaka-vault` | 東京のプランが、**この名前** にコピーしてくる |
| ⑬ | レプリカのバケット `backup-dr-drill-site-<アカウント>-ap-northeast-3` | 東京からの複製を受け取る。**バージョニング必須** |
| ⑭ | AWS Backup のロール（大阪） | 大阪でリストアするときに使う |
| ⑮ | 待機中の予約 API | テーブル名は `backup-dr-drill-reservations-dr`。**まだテーブルはない** ので、`/health` は 503 を返す |

⑮ の Lambda の権限は、まだ存在しないテーブルの ARN（`.../table/backup-dr-drill-reservations-dr`）に対して付けています。06 章でこの名前のテーブルをリストアすると、**デプロイし直さなくても** API が動き出します。これが「種火（パイロットライト）」です。

## 5. デプロイする

`infra` フォルダで実行します。2 つのスタックをまとめて作るので `--all` を付けます。

```bash
npx cdk deploy --all
```

IAM の変更の確認が表示されたら `y` を入力します。**大阪 → 東京の順** に作られ、合わせて **5〜10 分** ほどかかります。最後に、出力が表示されます（値は人によって違います）。

```text
 ✅  BackupDrDrillDrStack

Outputs:
BackupDrDrillDrStack.ApiHost = yyyyyyyyyy.execute-api.ap-northeast-3.amazonaws.com
BackupDrDrillDrStack.ApiUrl = https://yyyyyyyyyy.execute-api.ap-northeast-3.amazonaws.com/prod/
BackupDrDrillDrStack.DrTableName = backup-dr-drill-reservations-dr
...
 ✅  BackupDrDrillPrimaryStack

Outputs:
BackupDrDrillPrimaryStack.ApiHost = xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com
BackupDrDrillPrimaryStack.ApiUrl = https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/prod/
BackupDrDrillPrimaryStack.TableName = backup-dr-drill-reservations
BackupDrDrillPrimaryStack.VaultName = backup-dr-drill-tokyo-vault
...
```

出力は、あとで `tools` フォルダの `python common.py` でもまとめて見られます。

## 6. 架空の予約データを入れる

`tools` フォルダで実行します（venv を有効にしておきます）。

```bash
python seed.py
```

```text
予約を 200 件書き込みました（backup-dr-drill-reservations）
サイトのファイルを 7 個アップロードしました（backup-dr-drill-site-xxxxxxxxxxxx-ap-northeast-1）
ベースライン（正しい状態の記録）を取っています…
  テーブル: 200 件  チェックサム 3f9a0c2e7b1d4a58
  バケット: 7 個  チェックサム 9c41e0b7a2d35f16
  保存先: ...\tools\.drill\baseline.json
```

- 予約のデータは **すべて架空** です（お店・お名前は作りもの）。乱数の種を固定しているので、何度実行しても同じ中身になります。
- **ベースライン** は、「これが正しい状態」という記録です。件数と、1 件ごとの中身のハッシュ、全体の **チェックサム** を `tools/.drill/baseline.json` に保存します。05 章以降、戻したデータがこれと一致するかを `verify.py` で比べます。

すぐに確かめてみましょう。

```bash
python verify.py table
```

```text
■ テーブル backup-dr-drill-reservations（ap-northeast-1）
                    ベースライン        いま
  件数                     200         200
  チェックサム    3f9a0c2e7b1d4a58  3f9a0c2e7b1d4a58
  足りない: 0  中身が違う: 0  増えた: 0
  結果: [OK] 一致  テーブルはベースラインと同じです
```

## 7. サイトを開く

```bash
python site.py
```

```text
tokyo のサイト（60 分だけ有効）:

https://backup-dr-drill-site-xxxxxxxxxxxx-ap-northeast-1.s3.ap-northeast-1.amazonaws.com/index.html?X-Amz-Algorithm=...#api=https%3A%2F%2F...
```

表示された URL をブラウザで開きます。右上に **「東京（通常）で運転中」**、下に予約の一覧が表示されれば OK です。フォームから予約を 1 件作ってみましょう（お名前は架空のものにします）。

> [!NOTE]
> バケットは公開していません。`site.py` は、**1 時間だけ使える署名付き URL** を作ります。API の URL は、URL の最後の `#api=...`（フラグメント）でページに渡しています。フラグメントはサーバーに送られないので、署名を壊しません。本番では、**CloudFront（OAC）** でサイトを配信します（09 章）。

> [!TIP]
> 予約を作ったので、テーブルはベースラインより 1 件多くなりました。`python verify.py table` を実行すると「[ほぼ一致]（増えた 1）」になります。04 章に進む前に、`python verify.py baseline` で **いまの状態を新しいベースラインにしておきましょう**。

## 8. 大阪を確かめる

```bash
python failover.py status
```

```text
■ 擬似障害のスイッチ: off
■ 東京の API /health: HTTP 200 ok
■ 大阪の API /health: HTTP 503 no-data
■ Route 53: 切り替えのしくみ（BackupDrDrillDnsStack）はまだありません（07 章で作ります）
```

大阪の API は **503（no-data）** です。API は待機していますが、データ（テーブル）がまだありません。06 章で、バックアップから戻して動かします。

S3 のレプリケーションも確かめます（数十秒〜数分かかることがあります）。

```bash
python verify.py bucket --region osaka
```

「[OK] 一致」になれば、サイトのファイルが大阪にも届いています。

---

## ✅ チェックリスト

- [ ] `npx cdk deploy --all` が 2 つのスタックとも成功した
- [ ] `seed.py` で予約 200 件とサイトのファイルを入れ、ベースラインを取った
- [ ] `site.py` の URL でサイトを開き、予約を 1 件作った（そのあと `verify.py baseline` を実行した）
- [ ] `failover.py status` で、東京が 200・大阪が 503（no-data）だった
- [ ] `verify.py bucket --region osaka` で、大阪のレプリカが一致した

## 💡 考えてみよう

- ① で、東京のスタックは大阪のボールトを「決まった名前」で指しています。この方法の弱点は何でしょうか。
- ⑮ の大阪の API は、ふだんは呼ばれません。「呼ばれないものを、なぜ最初からデプロイしておく」のでしょうか。障害が起きてからデプロイするのと比べて考えましょう。

<details>
<summary>解答例</summary>

- 名前を **2 か所（東京と大阪のコード）で同じに保つ** 必要があります。片方だけ名前を変えると、デプロイは成功するのに、**コピーやレプリケーションが失敗し続ける**（実際にバックアップのコピーが行われる 3:00 まで気づかない）おそれがあります。だから、名前は共通の変数（`project`）から組み立て、04 章のように **実際にコピーが届くことを確かめる** のが大切です。
- 障害が起きてからデプロイすると、**デプロイの時間** に加えて、**その日に初めて実行するので失敗するかもしれない**（権限・上限・大阪での設定の違い・ブートストラップの忘れ）という不確かさが RTO に入ります。最初からデプロイしておけば、ふだんから `/health` を呼んで **動くことを確かめておけます**。サーバーレス（API Gateway + Lambda）なら、待機中の費用はほとんどかからないので、種火として置いておく価値が高いです。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 バックアップを取る →](04-backup.md)

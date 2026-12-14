# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 ジオフェンス →](04-geofences.md)

## この章のゴール

- CDK のコードを読んで、**どんなリソースが作られるか** を説明できる
- コマンド 1 つで、すべてのリソースをデプロイできる

---

## 1. CDK のしくみ（おさらい）

**AWS CDK** は、TypeScript などのプログラミング言語でインフラを書くツールです。

```text
TypeScript のコード ──(cdk synth)──▶ CloudFormation テンプレート ──(cdk deploy)──▶ AWS 上のリソース
```

何度でも同じ環境を作れて、まとめて消せるのが利点です。

## 2. コードを読んでみよう

| ファイル | 役割 |
|---|---|
| `infra/bin/app.ts` | エントリーポイント。スタック（リソースのまとまり）を 1 つ作る |
| `infra/lib/location-tracker-stack.ts` | リソースの定義本体 |

`location-tracker-stack.ts` をエディタで開き、次の説明と見比べてください。コメントの番号と対応しています。

### ① Amazon Location Service

```ts
const tracker = new location.CfnTracker(this, 'Tracker', {
  trackerName: 'DeliveryTracker',
  positionFiltering: 'TimeBased',
});

const geofenceCollection = new location.CfnGeofenceCollection(this, 'GeofenceCollection', {
  collectionName: 'DeliveryGeofences',
});

new location.CfnTrackerConsumer(this, 'TrackerConsumer', {
  trackerName: tracker.trackerName,
  consumerArn: geofenceCollection.attrArn,
});
```

- **トラッカー** `DeliveryTracker`：デバイスの位置を保存します。`positionFiltering` については 05 章で説明します。
- **ジオフェンスコレクション** `DeliveryGeofences`：柵を入れておく「箱」です。中身（柵そのもの）は 04 章で登録します。
- **トラッカーコンシューマー**：トラッカーとジオフェンスコレクションを **関連付け** ます。これがあるから、位置が届くたびに柵の判定が自動で行われます。

```ts
const mapKey = new location.CfnAPIKey(this, 'MapApiKey', {
  keyName: 'DeliveryMapKey',
  noExpiry: true,
  forceDelete: true,
  restrictions: {
    allowActions: ['geo-maps:GetTile', 'geo-maps:GetStaticMap'],
    allowResources: [`arn:aws:geo-maps:${this.region}::provider/default`],
  },
});
```

- **API キー** `DeliveryMapKey`：ダッシュボードで地図を表示するための鍵です。**地図の取得だけ** を許可しています（07 章）。

> [!NOTE]
> `Cfn` で始まるクラスは、CloudFormation のリソースをそのまま書く **L1 コンストラクト** です。Location Service には便利な上位のクラス（L2）がまだ少ないため、L1 を使っています。

### ② DynamoDB

到着・出発の **イベントの記録** を保存するテーブル `TrackerGeofenceEvents` です。

| キー | 属性 | 理由 |
|---|---|---|
| パーティションキー | `deviceId` | デバイスごとにまとめる |
| ソートキー | `sampleTime` | ISO 8601 形式の時刻文字列（`2026-12-08T05:02:31.000Z`）。文字列のまま時刻順に並ぶ |

`expiresAt`（TTL）を過ぎた項目は自動で削除されます（30 日）。

> [!TIP]
> **位置そのもの** は DynamoDB ではなく、トラッカーに保存されます。トラッカーは位置の履歴を 30 日間自動で保持してくれるので、自分でテーブルを用意する必要はありません。

### ③ SNS

到着・出発のメールを送るトピック `TrackerAlerts` です。デプロイ時に指定したメールアドレスを購読者として登録します。

### ④ EventBridge + Lambda (geofence_handler)

```ts
new events.Rule(this, 'GeofenceEventRule', {
  eventPattern: {
    source: ['aws.geo'],
    detailType: ['Location Geofence Event'],
  },
  targets: [new targets.LambdaFunction(geofenceHandler, { retryAttempts: 2 })],
});
```

- **イベントパターン**：EventBridge に届くたくさんのイベントのうち、「送り主が `aws.geo`（Location Service）で、種類が `Location Geofence Event`」のものだけを選びます。
- **ターゲット**：選んだイベントを Lambda に届けます。失敗したら 2 回まで再試行します。

### ⑤ IoT Core（モノ・ポリシー・ルール）

```ts
{ Effect: 'Allow', Action: 'iot:Publish', Resource: iotArn(`topic/tracker/${thingVar}/location`) },
```

`${iot:Connection.Thing.ThingName}`（ポリシー変数）を使い、**各デバイスは自分のトピックにしか送信できない** ようにしています。

ルールは、届いた位置をトラッカーに書き込みます。

```ts
location: {
  trackerName: tracker.trackerName,
  deviceId: '${topic(2)}',
  latitude: '${lat}',
  longitude: '${lon}',
  timestamp: { value: '${ts}', unit: 'MILLISECONDS' },
  roleArn: ruleRole.roleArn,
},
```

詳しくは 05 章で説明します。ルールのロールには、トラッカーへの書き込み (`geo:BatchUpdateDevicePosition`) だけを許可しています。

### ⑥ API Gateway + Lambda (api)

ダッシュボード用に 3 つの API を作ります。

| API | 中身 | 読み取り先 |
|---|---|---|
| `GET /positions` | 位置の履歴 | トラッカー（`GetDevicePositionHistory`） |
| `GET /geofences` | ジオフェンスの一覧 | ジオフェンスコレクション（`ListGeofences`） |
| `GET /events` | 到着・出発の記録 | DynamoDB |

> [!WARNING]
> この API は **学習用のため認証がありません**。URL を知っていれば誰でもデータを読めるので、公開しないでください。

## 3. デプロイ前の確認

```bash
cd infra
npx cdk diff -c alertEmail=あなたのメールアドレス
```

緑色の `[+]` が「これから作られるリソース」です。

## 4. デプロイ

```bash
npx cdk deploy -c alertEmail=あなたのメールアドレス
```

- `-c alertEmail=...` で、到着・出発メールの送り先を指定します。
- `Do you wish to deploy these changes (y/n)?` と聞かれたら `y` を入力します。
- 完了まで **3〜5 分** ほどかかります。

成功すると、最後にこのような **Outputs** が表示されます。

```text
 ✅  LocationTrackerStack

Outputs:
LocationTrackerStack.AlertTopicArn = arn:aws:sns:ap-northeast-1:123456789012:TrackerAlerts
LocationTrackerStack.ApiUrl = https://abcde12345.execute-api.ap-northeast-1.amazonaws.com
LocationTrackerStack.DevicePolicyName = LocationTrackerDevicePolicy
LocationTrackerStack.GeofenceCollectionName = DeliveryGeofences
LocationTrackerStack.MapApiKeyName = DeliveryMapKey
LocationTrackerStack.Region = ap-northeast-1
LocationTrackerStack.ThingName = delivery-01
LocationTrackerStack.TrackerName = DeliveryTracker
```

**`ApiUrl` は 07 章で使う** ので、メモしておきましょう。

> [!NOTE]
> Outputs を見失った場合は、次のコマンドで再表示できます。
> ```bash
> aws cloudformation describe-stacks --stack-name LocationTrackerStack --query "Stacks[0].Outputs" --output table
> ```

## 5. メールの購読を承認する

デプロイ直後に **「AWS Notification - Subscription Confirmation」** というメールが届きます。本文の **Confirm subscription** をクリックしてください。**これをしないと通知メールが届きません。**

## 6. コンソールで確認してみよう

リージョンが **東京** になっていることを確認してから、次のリソースを確認しましょう。

| コンソール | 確認するもの |
|---|---|
| CloudFormation | スタック `LocationTrackerStack` が `CREATE_COMPLETE` |
| Amazon Location Service → トラッカー | `DeliveryTracker`（**リンクされたジオフェンスコレクション** に `DeliveryGeofences`） |
| Amazon Location Service → ジオフェンスコレクション | `DeliveryGeofences`（まだ空っぽ） |
| Amazon Location Service → API キー | `DeliveryMapKey` |
| Amazon EventBridge → ルール | `LocationGeofenceEventRule` |
| IoT Core → メッセージのルーティング → ルール | `TrackerLocationToLocationService` |
| Lambda → 関数 | `location-tracker-geofence-handler`、`location-tracker-api` |
| DynamoDB → テーブル | `TrackerGeofenceEvents` |

---

## ✅ チェックリスト

- [ ] `npx cdk deploy` が成功し、Outputs が表示された
- [ ] `ApiUrl` をメモした
- [ ] SNS の購読確認メールで **Confirm subscription** をクリックした
- [ ] コンソールで、トラッカーにジオフェンスコレクションがリンクされていることを確認した

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 ジオフェンス →](04-geofences.md)

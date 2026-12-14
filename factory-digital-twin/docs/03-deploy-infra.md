# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 センサーをつなぐ →](04-device.md)

## この章のゴール

- CDK のコードを読んで、**どんなリソースが作られるか** を説明できる
- コマンド 1 つで、すべてのリソースをデプロイできる

> [!TIP]
> デプロイには 5〜10 分ほどかかります。先に「3. 通知先のメールアドレスを設定する」と「5. デプロイ」を済ませてから、待っている間にコードを読むのもおすすめです。

---

## 1. コードの構成

| ファイル | 役割 |
|---|---|
| `infra/bin/app.ts` | エントリーポイント。`factory.json` と `cdk.json` の設定を読み込んで、スタックを 1 つ作る |
| `infra/lib/factory-twin-stack.ts` | リソースの定義本体 |
| `infra/factory.json` | 工場・ライン・設備の定義（ID・名前・平常時の値） |
| `infra/cdk.json` | しきい値 `anomalyThreshold` と、通知先のメール `notifyEmail` |
| `lambda/twin/` | Lambda のコード（`scorer.py`、`api.py`） |

`factory-twin-stack.ts` をエディタで開き、次の説明と見比べてください。コメントの番号と対応しています。

## 2. コードを読んでみよう

### ① S3 バケットと SageMaker の実行ロール

```ts
const mlBucket = new s3.Bucket(this, 'MlBucket', {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  removalPolicy: RemovalPolicy.DESTROY,
  autoDeleteObjects: true, // cdk destroy のときに中身ごと削除する
});
const sageMakerRole = new iam.Role(this, 'SageMakerRole', {
  roleName: 'factory-twin-sagemaker-role',
  assumedBy: new iam.ServicePrincipal('sagemaker.amazonaws.com'),
});
mlBucket.grantReadWrite(sageMakerRole);
```

- 学習データと学習済みモデルを置く **S3 バケット** です。`autoDeleteObjects: true` にしているので、`cdk destroy` のときに中のファイルごと削除されます。
- **SageMaker の実行ロール** は、学習ジョブやエンドポイントが「誰として」S3 やログにアクセスするかを決めるものです。06 章のスクリプトがこのロールを指定します。

### ② IoT SiteWise のアセットモデル

```ts
const equipmentModel = new sitewise.CfnAssetModel(this, 'EquipmentModel', {
  assetModelName: 'factory-twin-equipment',
  assetModelProperties: [
    { logicalId: 'anomaly_threshold', name: 'anomaly_threshold', type: { typeName: 'Attribute', ... } },
    { logicalId: 'vibration', name: 'vibration', unit: 'mm/s', type: { typeName: 'Measurement' } },
    { logicalId: 'power_kw', name: 'power_kw', type: { typeName: 'Transform',
        transform: { expression: 'sqrt(3) * v * i * pf / 1000', variables: [...] } } },
    { logicalId: 'vibration_max_5m', name: 'vibration_max_5m', type: { typeName: 'Metric',
        metric: { expression: 'max(v)', variables: [...], window: { tumbling: { interval: '5m' } } } } },
    ...
  ],
});
```

**アセットモデル** は、設備の「設計図」です。設備のモデル `factory-twin-equipment` と、ラインのモデル `factory-twin-line` の 2 つを作ります。

- **属性 (Attribute)**：電圧・力率・しきい値など、めったに変わらない値
- **測定値 (Measurement)**：センサーから届く温度・振動・電流と、Lambda が書き込む異常スコア
- **変換 (Transform)**：届いた値を 1 件ずつ計算し直す（消費電力 `power_kw`、しきい値を超えたか `anomaly_flag`）
- **メトリクス (Metric)**：5 分ごとに集計する（平均温度・最大振動・異常回数）

ラインのモデルには **階層 (Hierarchy)** `equipment` があり、「ラインの下に設備がぶら下がる」という親子関係を表します。ラインのメトリクスは、子（設備）のメトリクスを集計します。詳しくは 05 章で説明します。

> [!NOTE]
> SiteWise には、まだ便利な L2 コンストラクトがないため、CloudFormation をそのまま表した **L1 コンストラクト**（`Cfn` で始まるもの）を使っています。

### ③ IoT SiteWise のアセット

```ts
const asset = new sitewise.CfnAsset(this, `Asset-${eq.id}`, {
  assetName: eq.id,
  assetModelId: equipmentModel.attrAssetModelId,
  assetProperties: MEASUREMENTS.map((m) => ({ logicalId: m.logicalId, alias: aliasOf(eq.id, m.name) })),
});
```

**アセット** は、設計図から作った「実物」です。`factory.json` の 3 台の設備と、ライン `line-a` を作ります。

測定値には **プロパティエイリアス**（`/factory-twin/line-a/press-01/vibration` のような文字列）を付けています。エイリアスは「データの宛先の住所」で、IoT ルールや Lambda は、アセット ID を知らなくても、この住所でデータを書き込めます。

### ④ IoT Core のモノとポリシー

```ts
const thing = new iot.CfnThing(this, 'GatewayThing', { thingName: 'factory-twin-gateway' });
const devicePolicy = new iot.CfnPolicy(this, 'GatewayPolicy', {
  policyName: 'FactoryTwinGatewayPolicy',
  policyDocument: { Statement: [
    { Effect: 'Allow', Action: 'iot:Connect', Resource: iotArn(`client/${thingVar}`) },
    { Effect: 'Allow', Action: 'iot:Publish', Resource: iotArn('topic/factory/line-a/*/telemetry') },
  ] },
});
```

- **モノ (Thing)** `factory-twin-gateway` は、ラインの **ゲートウェイ**（3 台分のデータをまとめて送る機械）を表します。
- **ポリシー** は「証明書を持つデバイスに、何を許可するか」です。`${iot:Connection.Thing.ThingName}`（接続してきたモノの名前）と同じクライアント ID での接続と、**自分のラインのトピックへの送信だけ** を許可しています。
- 証明書は、CDK ではなく 04 章のスクリプトで作ります（秘密鍵を安全に PC に保存するため）。

### ⑤ Lambda (scorer)

```ts
const scorer = new lambda.Function(this, 'ScorerFunction', {
  functionName: 'factory-twin-scorer',
  handler: 'scorer.handler',
  timeout: Duration.seconds(30), // サーバーレス推論のコールドスタートに備えて長め
  environment: { ENDPOINT_NAME, BASELINES: JSON.stringify(baselines), ... },
});
scorer.addToRolePolicy(new iam.PolicyStatement({
  actions: ['sagemaker:InvokeEndpoint'],
  resources: [`arn:aws:sagemaker:${this.region}:${this.account}:endpoint/factory-twin-rcf`],
}));
```

- 異常スコアを計算する Lambda です。設備ごとの「平常時の平均とばらつき」（`factory.json` の `nominal` と `sigma`）を環境変数 `BASELINES` で渡しています。
- 権限は、**名前が `factory-twin-rcf` のエンドポイントを呼ぶこと**、SiteWise への書き込み、CloudWatch の名前空間 `FactoryTwin` へのメトリクスの送信 **だけ** です。
- エンドポイントは 06 章で作ります。それまでは、scorer は「まだエンドポイントがない」とログに書いて、何もせずに終わります。

### ⑥ IoT ルール

```ts
new iot.CfnTopicRule(this, 'TelemetryRule', {
  ruleName: 'FactoryTwinTelemetry',
  topicRulePayload: {
    sql: "SELECT *, topic(2) AS lineId, topic(3) AS equipmentId FROM 'factory/+/+/telemetry'",
    actions: [
      { iotSiteWise: { roleArn, putAssetPropertyValueEntries: [
          { propertyAlias: '/factory-twin/${topic(2)}/${topic(3)}/temperature',
            propertyValues: [{ value: { doubleValue: '${temperature}' },
                               timestamp: { timeInSeconds: '${floor(ts / 1000)}', ... } }] },
          ... ] } },
      { lambda: { functionArn: scorer.functionArn } },
    ],
    errorAction: { cloudwatchLogs: { logGroupName: '/factory-twin/iot-rule-errors', ... } },
  },
});
```

- 届いたメッセージを **2 か所** に配ります。1 つ目は SiteWise（温度・振動・電流を、エイリアスで保存）、2 つ目は scorer です。
- `${...}` は **置換テンプレート** です。`${topic(3)}` はトピックの 3 番目（設備 ID）、`${temperature}` はメッセージの温度の値に置き換わります。
- 失敗したときは、ロググループ `/factory-twin/iot-rule-errors` に記録されます（**エラーアクション**）。困ったときに見る場所です。

### ⑦ SNS トピックと CloudWatch アラーム

```ts
const alertTopic = new sns.Topic(this, 'AlertTopic', { topicName: 'factory-twin-alerts' });
if (props.notifyEmail) {
  alertTopic.addSubscription(new subscriptions.EmailSubscription(props.notifyEmail));
}
for (const eq of factory.equipment) {
  const alarm = new cloudwatch.Alarm(this, `AnomalyAlarm-${eq.id}`, {
    alarmName: `factory-twin-anomaly-${eq.id}`,
    metric: new cloudwatch.Metric({ namespace: 'FactoryTwin', metricName: 'AnomalyScore',
      dimensionsMap: { EquipmentId: eq.id }, statistic: cloudwatch.Stats.MAXIMUM, period: Duration.minutes(1) }),
    threshold: props.anomalyThreshold,
    comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
    evaluationPeriods: 1,
    treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
  });
  alarm.addAlarmAction(new cwActions.SnsAction(alertTopic));
  alarm.addOkAction(new cwActions.SnsAction(alertTopic));
}
```

- 設備ごとに 1 つ、**「1 分間の異常スコアの最大値がしきい値を超えたら ALARM」** というアラームを作ります。
- ALARM になったとき・OK に戻ったときに、SNS トピックからメールが届きます。
- `treatMissingData: NOT_BREACHING`：データが届いていない（シミュレーターを止めた）ときは、「異常ではない」とみなします。

### ⑧ 3D ビュー用 API

```ts
httpApi.addRoutes({ path: '/status', methods: [apigwv2.HttpMethod.GET], integration });
httpApi.addRoutes({ path: '/history', methods: [apigwv2.HttpMethod.GET], integration });
```

`GET /status`（全設備の最新値）と `GET /history`（1 台分の履歴）の 2 つの API を作ります。Lambda (api) は、SiteWise から値を **読むだけ** の権限を持っています。

> [!WARNING]
> この API は **学習用のため認証がありません**。URL を知っていれば誰でも設備の状態を読めるので、公開しないでください。本番では、Amazon Cognito などでログインした人だけが呼べるようにします。

### ⑨ 出力 (Outputs)

デプロイ後に使う値（API の URL、S3 バケット名、SageMaker のロールなど）を表示します。`tools/` のスクリプトは、この Outputs を自動で読み取るので、手でコピーする必要はありません。

> [!NOTE]
> 2 つの Lambda は、同じフォルダ `lambda/twin/` のコードを使い、`handler` の設定（`scorer.handler`、`api.handler`）で呼び出す関数を切り替えています。

## 3. 通知先のメールアドレスを設定する

異常のメールを受け取りたい場合は、`infra/cdk.json` の `notifyEmail` に、自分のメールアドレスを書きます。

```json
  "context": {
    "anomalyThreshold": 2.5,
    "notifyEmail": "you@example.com"
  }
```

> [!CAUTION]
> メールアドレスは個人情報です。`cdk.json` をそのまま GitHub などに公開しないでください。空のまま (`""`) でもデプロイできます（その場合、メールは届きませんが、アラームの状態はコンソールで確認できます）。

`anomalyThreshold`（異常と判定するしきい値）は、06 章でデータを見て決めます。今は `2.5` のままにしておきます。

## 4. デプロイ前の確認

```bash
cd infra
npx cdk diff
```

緑色の `[+]` が「これから作られるリソース」です。IoT・SiteWise・Lambda・S3・CloudWatch・SNS・API Gateway のリソースが並んでいることを確認しましょう。

## 5. デプロイ

```bash
npx cdk deploy
```

- `Do you wish to deploy these changes (y/n)?` と聞かれたら `y` を入力します。
- **完了まで 5〜10 分** ほどかかります（SiteWise のアセットモデル・アセットの作成に時間がかかります）。

成功すると、最後にこのような **Outputs** が表示されます。

```text
 ✅  FactoryTwinStack

Outputs:
FactoryTwinStack.AlertTopicArn = arn:aws:sns:ap-northeast-1:123456789012:factory-twin-alerts
FactoryTwinStack.ApiUrl = https://abcde12345.execute-api.ap-northeast-1.amazonaws.com
FactoryTwinStack.DevicePolicyName = FactoryTwinGatewayPolicy
FactoryTwinStack.EndpointName = factory-twin-rcf
FactoryTwinStack.LineAssetId = 1a2b3c4d-....
FactoryTwinStack.MlBucketName = factorytwinstack-mlbucketxxxxxxxx-xxxxxxxxxxxx
FactoryTwinStack.SageMakerRoleArn = arn:aws:iam::123456789012:role/factory-twin-sagemaker-role
FactoryTwinStack.ThingName = factory-twin-gateway
```

**`ApiUrl` は 07 章で使う** ので、メモしておきましょう。

> [!NOTE]
> Outputs を見失った場合は、次のコマンドで再表示できます。
> ```bash
> aws cloudformation describe-stacks --stack-name FactoryTwinStack --query "Stacks[0].Outputs" --output table
> ```

### メールの購読を確認する（notifyEmail を設定した場合）

デプロイ後、**「AWS Notification - Subscription Confirmation」** という件名のメールが届きます。本文の **Confirm subscription** をクリックすると、通知を受け取れるようになります。迷惑メールのフォルダも確認してください。

## 6. コンソールで確認してみよう

リージョンが **東京** になっていることを確認してから、次のリソースを確認しましょう。

| コンソール | 確認するもの |
|---|---|
| CloudFormation | スタック `FactoryTwinStack` が `CREATE_COMPLETE` |
| IoT SiteWise → 構築 → モデル | `factory-twin-line`、`factory-twin-equipment`（ステータスが **ACTIVE**） |
| IoT SiteWise → 構築 → アセット | `line-a` の下に `conveyor-01`、`press-01`、`motor-01` |
| IoT Core → 管理 → モノ | `factory-twin-gateway` |
| IoT Core → メッセージのルーティング → ルール | `FactoryTwinTelemetry` |
| Lambda → 関数 | `factory-twin-scorer`、`factory-twin-api` |
| CloudWatch → アラーム | `factory-twin-anomaly-...` が 3 つ（最初は **データ不足** または **OK** の状態） |

---

## ✅ チェックリスト

- [ ] `npx cdk deploy` が成功し、Outputs が表示された
- [ ] `ApiUrl` をメモした
- [ ] SiteWise のアセット `line-a` の下に、3 台の設備があることを確認した
- [ ] （notifyEmail を設定した場合）購読の確認メールの **Confirm subscription** をクリックした

## 💡 考えてみよう

- 3 台の設備を、`factory.json` を読み込んで **ループで** 作っているのはなぜでしょうか？ 設備が 30 台になったら、どうなるでしょうか？
- scorer の IAM ポリシーで、`sagemaker:InvokeEndpoint` の対象を `*`（すべてのエンドポイント）にしないのはなぜでしょうか？

<details>
<summary>解答例</summary>

- 設備の情報を **データ（JSON）** として分けておけば、設備を増やすときにコードを変えずに済みます。30 台になっても、`factory.json` に 27 台分を書き足して `cdk deploy` するだけです（09 章の発展課題）。シミュレーターや学習データも同じファイルを読むので、すべてがそろいます。
- **最小権限の原則** のためです。もし scorer のコードに不具合があったり、乗っ取られたりしても、呼べるのは異常検知用のエンドポイント 1 つだけなので、ほかのモデル（たとえば別のチームの、料金の高いモデル）を勝手に呼ばれる心配がありません。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 センサーをつなぐ →](04-device.md)

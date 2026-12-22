# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 アラームと通知](06-alarms.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- `infra/` の CDK のコード ①〜⑭ を読み、コンソールで作ったものとの **対応** がわかる
- エージェントの設定を **SSM パラメータ** に置く部分を、コードで説明できる
- コンソール編（Run Command）と CDK 版（user data）で、**エージェントの入れ方が違う理由** を説明できる
- CDK でスタックをデプロイし、ダッシュボード・アラーム・通知が動くことを確かめた

---

## 1. CDK とは（ふりかえり）

**AWS CDK（Cloud Development Kit）** は、AWS の構成を **プログラム（TypeScript）** で書く道具です。`cdk synth` で **CloudFormation のテンプレート** に変換され、`cdk deploy` で CloudFormation がその通りにリソースを作ります。構成をコードで管理することを **Infrastructure as Code（IaC）** と呼びます。くわしくは、入門編「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/07-cdk.md)」の 07 章も参考にしてください。

監視の設定は、**アラームのしきい値・ダッシュボードのグラフ・ログの保持期間** など、細かい項目がとても多く、コンソールで同じものを何度も作るのは大変です。**監視こそ、コードで管理する価値が大きい** 分野です。

## 2. コンソール編との違い

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

| | コンソール編（03〜06 章） | CDK 版（この章） |
|---|---|---|
| VPC | デフォルト VPC | 最小の VPC を **自分で作る**（`fromLookup` は使わない） |
| エージェントの入れ方 | **Run Command**（サーバーが動いてから、あとで送る） | **user data**（起動のときに、最初から入れる） |
| エージェントの設定 | パラメータストアに **手で貼り付け** | **同じ JSON ファイル** を読み、ロググループ名だけ置き換えて **SSM パラメータを作る** |
| ロググループ | エージェントが自動で作る → 保持期間を **手で** 変更 | CDK が **先に作る**（保持期間 1 週間・`cdk destroy` で削除） |
| カスタムメトリクスの名前空間 | `Yunoka/Web` | `Yunoka/CDK`（両方あってもぶつからないように） |
| リソースの名前 | `yunoka-*` | `cloudwatch-monitoring-*` |
| canary | 任意（コンソールで作る） | `cdk.json` の `createCanary`（既定は `false`） |

> [!NOTE]
> **なぜエージェントの入れ方を変えるのか**：Run Command は「**もう動いているサーバー**」に命令を送るしくみなので、CloudFormation が「インスタンスができた」直後に送ると、SSM Agent の準備がまだで失敗することがあります。CDK のように **サーバーを作るときに一緒に入れる** 場合は、**user data** で入れるのが簡単で確実です。（Systems Manager の **State Manager の関連付け** を使うと、Run Command と同じドキュメントを「新しいサーバーにも自動で」実行できます。09 章の発展課題です。）

## 3. 準備

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| AWS CLI | v2（02 章で設定済み） | `aws sts get-caller-identity` |

```bash
cd cloudwatch-monitoring/infra
npm install
npx cdk bootstrap
```

`cdk bootstrap` は、CDK がデプロイに使う S3 バケットや IAM ロールを、アカウントとリージョンに **1 回だけ** 作る作業です（ほかの教材でブートストラップ済みでも、もう一度実行して問題ありません）。

## 4. コードを読む

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（リージョン・AZ・インスタンスタイプ・**通知先のメール**・詳細モニタリング・canary） |
| `infra/bin/app.ts` | 設定を読み、スタック `CloudwatchMonitoringStack` を作る |
| `infra/lib/cloudwatch-monitoring-stack.ts` | 本体。①〜⑭ の番号のコメントがある |
| `infra/canary/index.js` | canary のスクリプト（`createCanary=true` のときだけ使う） |

`infra/lib/cloudwatch-monitoring-stack.ts` を開き、番号ごとに読んでいきましょう。

### ① 共通の設定 ／ ② VPC ／ ③ セキュリティグループ

入門編「はじめての EC2」の CDK とほぼ同じです。**パブリックサブネット 1 つ・NAT ゲートウェイなし** の小さな VPC と、**80 番だけ** を開ける SG を作ります。`Tags.of(this).add('Project', project)` で、すべてのリソースに `Project=cloudwatch-monitoring` のタグが付きます。

### ④ IAM ロール：SSM ＋ エージェント

```ts
managedPolicies: [
  iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore'),
  iam.ManagedPolicy.fromAwsManagedPolicyName('CloudWatchAgentServerPolicy'),
],
```

03 章で、コンソールでロールに付けた 2 つのポリシーと同じです。

### ⑤ ロググループ：保持期間 1 週間

```ts
const accessLogGroup = new logs.LogGroup(this, 'AccessLogGroup', {
  logGroupName: `/${project}/web/access`,
  retention: logs.RetentionDays.ONE_WEEK,
  removalPolicy: RemovalPolicy.DESTROY,
});
```

コンソール編では、エージェントがロググループを **自動で作り**（保持期間は「失効しない」）、04 章で **手で 1 週間に** 変えました。CDK 版では、**先にロググループを作っておく** ので、最初から 1 週間です。`RemovalPolicy.DESTROY` で、`cdk destroy` のときに **ログごと削除** されます（既定では、ロググループはスタックを消しても **残ります**）。

### ⑥ エージェントの設定：SSM パラメータ

```ts
const agentConfig = fs
  .readFileSync(path.join(__dirname, '..', '..', 'web', 'cloudwatch-agent-config.json'), 'utf8')
  .split('/yunoka/web/access').join(accessLogGroup.logGroupName)
  .split('/yunoka/web/error').join(errorLogGroup.logGroupName);
const agentConfigParamName = `AmazonCloudWatch-${project}`;
new ssm.StringParameter(this, 'AgentConfig', { parameterName: agentConfigParamName, stringValue: agentConfig });
```

04 章でパラメータストアに貼り付けたものと **同じ JSON ファイル** を読み、**ロググループの名前だけ** CDK 版のもの（`/cloudwatch-monitoring/web/…`）に置き換えて、SSM パラメータ `AmazonCloudWatch-cloudwatch-monitoring` を作ります。名前が `AmazonCloudWatch-` で始まるのは、④ のポリシーで読めるようにするためです（04 章と同じ理由）。

### ⑦ EC2 インスタンス：user data ＋ エージェント

```ts
const agentCommands = [
  'dnf install -y amazon-cloudwatch-agent',
  `/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c ssm:${agentConfigParamName}`,
].join('\n');
...
userData: ec2.UserData.custom(script + agentCommands),
detailedMonitoring: props.detailedMonitoring,
...
instance.node.addDependency(agentConfigParam, accessLogGroup, errorLogGroup);
```

| コード | 意味 | コンソール編では |
|---|---|---|
| `dnf install -y amazon-cloudwatch-agent` | Amazon Linux 2023 のパッケージからエージェントを入れる | Run Command `AWS-ConfigureAWSPackage`（Install） |
| `amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c ssm:…` | **SSM パラメータから設定を読んで**（`-c ssm:名前`）起動する（`-s`） | Run Command `AmazonCloudWatch-ManageAgent`（configure・ssm） |
| `detailedMonitoring: true` | 詳細モニタリング（1 分） | 03 章の **詳細モニタリングを管理** |
| `addDependency(...)` | パラメータとロググループが **できてから** インスタンスを起動する | （手作業の順番で自然にそうなっていた） |

> [!NOTE]
> `addDependency` がないと、CloudFormation は **並べて同時に** 作ろうとするので、インスタンスが先に起動して、まだ無いパラメータを読みに行き、エージェントの起動に失敗することがあります。**作る順番の依存** をコードで書くのが、IaC のポイントの 1 つです。

### ⑧ SNS トピック

```ts
const topic = new sns.Topic(this, 'AlertTopic', { topicName: `${project}-alerts` });
if (props.alertEmail) {
  topic.addSubscription(new subs.EmailSubscription(props.alertEmail));
}
```

`cdk.json` の `alertEmail`（または `-c alertEmail=...`）にアドレスを入れたときだけ、メールの購読を作ります。**確認のメールのリンクを押す** 必要があるのは、コンソール編と同じです。

### ⑨ メトリクスフィルター

```ts
new logs.MetricFilter(this, 'Http5xxFilter', {
  logGroup: accessLogGroup,
  filterPattern: logs.FilterPattern.numberValue('$.status', '>=', 500), // { $.status >= 500 }
  metricNamespace: customNamespace, metricName: 'Http5xxCount', metricValue: '1', defaultValue: 0,
});
```

05 章の `yunoka-5xx` と同じ条件です。`FilterPattern.numberValue` が、`{ $.status >= 500 }` という文字列を作ります。

### ⑩ アラーム：CPU 高・5xx 多発・自動復旧・複合アラーム

```ts
statusAlarm.addAlarmAction(new cw_actions.Ec2Action(cw_actions.Ec2InstanceAction.RECOVER), notify);
...
alarmRule: cloudwatch.AlarmRule.allOf(
  cloudwatch.AlarmRule.fromAlarm(cpuAlarm, cloudwatch.AlarmState.ALARM),
  cloudwatch.AlarmRule.fromAlarm(http5xxAlarm, cloudwatch.AlarmState.ALARM),
),
```

| アラーム | 条件 | 欠落データ | アクション |
|---|---|---|---|
| ⑩-a `cloudwatch-monitoring-cpu-high` | CPU 平均 ≥ 70%・1 分 × 3 / 3 | `MISSING` | SNS（ALARM と OK） |
| ⑩-b `cloudwatch-monitoring-5xx-high` | 5xx の合計 ≥ 3・1 分 × 1 / 1 | `NOT_BREACHING` | SNS |
| ⑩-c `cloudwatch-monitoring-system-check-recover` | `StatusCheckFailed_System` 最大 ≥ 1・1 分 × 2 | `MISSING` | **EC2 の recover** ＋ SNS |
| ⑩-d `cloudwatch-monitoring-site-trouble`（複合） | `ALARM(a) AND ALARM(b)` | ― | SNS |

`Ec2InstanceAction.RECOVER` は、CloudFormation のテンプレートでは `arn:aws:automate:ap-northeast-1:ec2:recover` という **特別な ARN** になります（`cdk synth` の結果で探してみましょう）。

### ⑪ EventBridge のルール

```ts
eventPattern: {
  source: ['aws.ec2'],
  detailType: ['EC2 Instance State-change Notification'],
  detail: { 'instance-id': [instance.instanceId], state: ['stopping', 'stopped', 'shutting-down', 'terminated'] },
},
targets: [new targets.SnsTopic(topic, { message: events.RuleTargetInput.fromText(`… ${events.EventField.fromPath('$.detail.state')} …`) })],
```

06 章のイベントパターンと **入力トランスフォーマー** を、そのままコードにしたものです。`targets.SnsTopic` を使うと、EventBridge から SNS に発行するための **トピックのポリシー** も CDK が自動で作ります。

### ⑫ ダッシュボード

`GraphWidget`（線のグラフ）・`AlarmStatusWidget`（アラームの状態）・`LogQueryWidget`（Logs Insights のクエリの結果）・`TextWidget`（説明の文字）を並べています。05 章で **ソースを表示/編集** で見た JSON を、CDK が作ってくれます。

```ts
new cloudwatch.LogQueryWidget({
  title: '404 が多いパス（上位 10）',
  logGroupNames: [accessLogGroup.logGroupName],
  queryLines: ['filter status = 404', 'stats count(*) as cnt by path', 'sort cnt desc', 'limit 10'],
}),
```

> [!NOTE]
> ディスクのグラフは、ディメンションを `InstanceId`・`path=/`・`fstype=xfs` の 3 つで指定しています（04 章の NOTE）。AMI が変わってファイルシステムの種類が変わると、グラフが空になることがあります。

### ⑬ Synthetics の canary（任意）

`cdk.json` の `createCanary` が `true` のときだけ作ります。結果の置き場の **S3 バケット**（7 日で自動削除・`cdk destroy` で中身ごと削除）、canary 本体（5 分ごと）、`SuccessPercent < 100` のアラームを作ります。`provisionedResourceCleanup: true` で、canary を消すときに **裏の Lambda 関数とレイヤーも削除** します。

```ts
runtime: new synthetics.Runtime(props.canaryRuntime, synthetics.RuntimeFamily.NODEJS),
```

canary のランタイムは **頻繁に新しくなり、古いものは使えなくなる** ので、CDK の定数ではなく `cdk.json` の `canaryRuntime`（執筆時点の最新 `syn-nodejs-puppeteer-19.0`）で名前を指定しています。スクリプト（`infra/canary/index.js`）は、`syn-nodejs-puppeteer-13.1` 以降の新しい名前空間 `@aws/synthetics-puppeteer` を使っています。

### ⑭ 出力

サイトの URL・インスタンス ID・**ダッシュボードの URL**・ロググループの名前・SNS トピックの ARN を表示します。

## 5. synth で CloudFormation のテンプレートを見る

```bash
npx cdk synth
```

次のものを探してみましょう。

- `AWS::SSM::Parameter`（`Name: AmazonCloudWatch-cloudwatch-monitoring`）の `Value` に、エージェントの設定の JSON が入っている
- `AWS::Logs::LogGroup` の `RetentionInDays: 7`
- `AWS::Logs::MetricFilter` の `FilterPattern: "{ $.status >= 500 }"`
- `AWS::CloudWatch::Alarm` の `AlarmActions` に `arn:…:automate:ap-northeast-1:ec2:recover`
- `AWS::CloudWatch::CompositeAlarm` の `AlarmRule`（`ALARM("…") AND ALARM("…")`）
- `AWS::Events::Rule` の `InputTransformer`
- `AWS::EC2::Instance` の `Monitoring: true`（詳細モニタリング）と `DependsOn`

> [!NOTE]
> `cdk synth` は **AWS の認証情報なしでも動きます**（`fromLookup` を使っていないため）。AMI の ID は、デプロイのときに CloudFormation が SSM のパブリックパラメータから読みます。

## 6. デプロイする

通知を受け取るメールアドレスを指定して、デプロイします（`you@example.com` は **自分のアドレス** に置き換えます）。

```bash
npx cdk deploy -c alertEmail=you@example.com
```

IAM のロールやセキュリティグループを作ることの確認が出たら、内容を見て `y` を入力します。**4〜6 分** ほどで終わり、次のように出力されます。

```text
 ✅  CloudwatchMonitoringStack

Outputs:
CloudwatchMonitoringStack.AccessLogGroupName = /cloudwatch-monitoring/web/access
CloudwatchMonitoringStack.DashboardUrl = https://ap-northeast-1.console.aws.amazon.com/cloudwatch/home?region=ap-northeast-1#dashboards/dashboard/cloudwatch-monitoring-ops
CloudwatchMonitoringStack.InstanceId = i-0def…
CloudwatchMonitoringStack.TopicArn = arn:aws:sns:ap-northeast-1:123456789012:cloudwatch-monitoring-alerts
CloudwatchMonitoringStack.WebsiteUrl = http://198.51.100.20/
```

1. 届いた **購読の確認メール** のリンクを押します。
2. `WebsiteUrl` をブラウザで開き、ゆのか温泉ナビが表示されることを確かめます（1〜2 分待つことがあります）。
3. 自分の PC から、いろいろなアクセスを送ります。

   ```bash
   python traffic.py http://198.51.100.20/ --mode mix --count 200 --interval 0.3
   python traffic.py http://198.51.100.20/ --mode error --count 15 --interval 1
   ```

4. 5 分ほど待ってから `DashboardUrl` を開き、CPU・メモリ・ディスク・5xx のグラフと、404 の上位・遅いリクエストの表、アラームの状態が **1 枚に** 出ていることを確かめます。`cloudwatch-monitoring-5xx-high` が ALARM になり、メールが届いたことも確かめます。

> [!TIP]
> canary も試したいときは、`npx cdk deploy -c alertEmail=you@example.com -c createCanary=true` とします。**費用がかかり続ける** ので、確かめたらすぐに 08 章の `cdk destroy` をしてください。

## 7. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編（03〜06 章） | CDK（`cloudwatch-monitoring-stack.ts`） | 違い |
|---|---|---|
| デフォルト VPC（使っただけ） | ② `ec2.Vpc` | CDK は最小の VPC を自分で作る |
| `yunoka-web-sg` | ③ `ec2.SecurityGroup` | 同じルール（80 番だけ） |
| `yunoka-ec2-cwagent-role` | ④ `iam.Role` | 同じ 2 つのポリシー |
| エージェントが作った `/yunoka/web/*` ＋ 保持期間を手で変更 | ⑤ `logs.LogGroup` × 2 | **先に作る**。最初から 1 週間・destroy で削除 |
| パラメータストア `AmazonCloudWatch-yunoka-web` | ⑥ `ssm.StringParameter` | **同じ JSON**（ロググループ名だけ置き換え） |
| `yunoka-web`＋詳細モニタリング＋Run Command 2 回 | ⑦ `ec2.Instance`（`detailedMonitoring`・user data） | エージェントは **user data** で入れる |
| `yunoka-alerts`（メールの購読） | ⑧ `sns.Topic`・`EmailSubscription` | `-c alertEmail=` のときだけ購読 |
| `yunoka-5xx`（`Yunoka/Web`） | ⑨ `logs.MetricFilter`（`Yunoka/CDK`） | 同じパターン |
| `yunoka-cpu-high`・`yunoka-5xx-high`・`yunoka-system-check-recover`・`yunoka-site-trouble` | ⑩ `cloudwatch.Alarm` × 3・`CompositeAlarm` | 同じ条件。recover は `Ec2Action` |
| `yunoka-ec2-state` | ⑪ `events.Rule` | 同じパターン・入力トランスフォーマー。SNS のポリシーも自動 |
| `yunoka-ops` | ⑫ `cloudwatch.Dashboard` | 404 の表に加えて、遅いリクエストの表も |
| `yunoka-top`（任意） | ⑬ `synthetics.Canary`（`createCanary=true`） | 失敗のアラームも作る |
| CloudTrail のイベント履歴（見ただけ） | （作らない） | イベント履歴は設定なしで見られる |

---

## ✅ チェックリスト

- [ ] コードの ①〜⑭ と、コンソールの操作の対応がわかる
- [ ] エージェントの設定が **SSM パラメータ** に入り、user data の `fetch-config -c ssm:…` で読まれることを説明できる
- [ ] Run Command と user data の使い分けを説明できる
- [ ] `addDependency` が必要な理由を説明できる
- [ ] `npx cdk deploy` が成功し、ダッシュボード `cloudwatch-monitoring-ops` にグラフとログの表が出た

## 💡 考えてみよう

- `RemovalPolicy.DESTROY` を書かずにロググループを作り、`cdk destroy` したら、どうなるでしょうか。本番の監査用のログなら、どちらがよいでしょうか。
- CDK でデプロイしたあと、コンソールで `cloudwatch-monitoring-cpu-high` のしきい値を **90** に手で変えました。次に `cdk deploy` すると、どうなるでしょうか。

<details>
<summary>解答例</summary>

- ロググループの既定の削除ポリシーは **RETAIN（残す）** なので、スタックを消しても **ロググループとログは残ります**（保存の費用も続きます）。学習用の教材では、消し忘れを防ぐために DESTROY にしています。**本番の監査用のログ** は、間違ってスタックを消しても失われないよう、**RETAIN のほうが安全** です。
- アラームのしきい値は CloudFormation が管理しているプロパティです。コードを変えていなくても、**`cdk deploy` で変更がないと判断されると、手で変えた 90 のまま残る** ことがあります（CloudFormation は「前回のテンプレート」と比べるため）。これが **ドリフト** です。コードのしきい値を変えてデプロイし直すと、コードの値で上書きされます。CloudFormation の **ドリフトの検出** で、手作業の変更を見つけられます。監視の設定も「**変更はコードで**」が原則です。

</details>

## 📝 SAA 試験のポイント

- 監視の設定（アラーム・ダッシュボード・ロググループ・メトリクスフィルター）も **CloudFormation / CDK で IaC** にできる。同じ監視を **別の環境・別のリージョン** にすぐ作れる。
- エージェントの配布は、**起動時なら user data**、**動いているサーバーには Run Command**、**新しいサーバーにも自動で** なら **State Manager の関連付け**。設定は **パラメータストア** に 1 つ。
- CloudFormation の **DeletionPolicy / RemovalPolicy**：ロググループや S3 バケットは既定で残る（Retain）ことが多い。監査ログは残す設計に。
- リソースの作成の順番は **依存関係**（`DependsOn`）で決まる。参照していない依存は自分で書く。
- 手作業の変更は **ドリフト**。**ドリフトの検出** で見つけ、コードに戻す。

[← 06 アラームと通知](06-alarms.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

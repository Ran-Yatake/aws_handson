# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 混んだら増やそう](06-scaling.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- 03〜06 章でコンソールから作ったものが、**CDK のコードのどこに当たるか** を対応づけられる
- `npx cdk deploy` で同じ構成を作り、ALB の URL でページを表示できた
- コードで作ることの良さ（**同じものを何度でも・すぐに・まちがいなく** 作れる）を説明できる

---

## 1. なぜコードで作るのか

03〜06 章では、コンソールで **数十回** クリックして構成を作りました。もう一度作るとしたら、同じ手順を **まちがえずに** くり返せるでしょうか。

**AWS CDK**（Cloud Development Kit）は、AWS の構成を **TypeScript などのプログラム** で書き、**AWS CloudFormation** を通して作るツールです。

| | コンソール | CDK（コード） |
|---|---|---|
| 作る速さ | 1 つずつクリック（この教材で 1〜2 時間） | `npx cdk deploy` 1 回（10 分ほど） |
| くり返し | 手順書を見ながら、毎回同じ操作 | 何度でも同じものができる |
| 変更の記録 | 残りにくい | Git で「いつ・だれが・何を」変えたかが残る |
| 消す | 依存関係の順番を考えて 1 つずつ（08 章） | `npx cdk destroy` 1 回 |

## 2. 準備（費用に注意）

> [!WARNING]
> コンソールで作った構成（`hikari-*`）を残したまま CDK 版（`alb-autoscaling-*`）を作ると、**ALB と EC2 が 2 セット** になり、費用も 2 倍になります。名前が違うのでぶつかりはしませんが、**先に [08 後片付け](08-cleanup.md) の「1. コンソールで作ったものを消す」を済ませてから** この章を進めるのがおすすめです。

必要なもの（02 章の 6.）：

- AWS CLI（`aws sts get-caller-identity` が成功すること）
- Node.js 22 以上

`infra` フォルダで、ライブラリを入れます。

```bash
cd alb-autoscaling/infra
npm install
```

その AWS アカウント・リージョンで **初めて CDK を使う** ときは、**ブートストラップ**（CDK が使う S3 バケットや IAM ロールの準備）を 1 回だけ行います。

```bash
npx cdk bootstrap
```

## 3. コードを読む

![コンソールで作ったもの ↔ CDK のコード](../images/cdk-mapping.svg)

`infra/lib/alb-autoscaling-stack.ts` を開いてください。コメントの **① 〜 ⑫** が、全体構成図の番号と対応しています。

### ① VPC

```typescript
const vpc = new ec2.Vpc(this, 'Vpc', {
  vpcName: `${PROJECT}-vpc`,
  ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
  availabilityZones: props.availabilityZones,   // cdk.json の ["ap-northeast-1a", "ap-northeast-1c"]
  natGateways: 0,
  subnetConfiguration: [
    { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
  ],
});
```

03 章の **「VPC など」のウィザード** と同じです。`natGateways: 0` が「NAT ゲートウェイ：なし」、`subnetConfiguration` が「パブリック 2・プライベート 0」に当たります。CDK のパブリックサブネットは、**パブリック IPv4 の自動割り当てが最初から有効** なので、03 章で手で設定した作業は要りません。インターネットゲートウェイやルートテーブルも、CDK が自動で作ります。

### ②③ セキュリティグループ（SG 参照）

```typescript
albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from anywhere');
...
webSg.addIngressRule(albSg, ec2.Port.tcp(80), 'HTTP from ALB only');
```

`webSg` のソースに **`albSg`（SG そのもの）** を渡しています。04 章でソースに `hikari-alb-sg` を選んだのと同じ **SG 参照** です。22 番のルールはありません。

### ④ IAM ロール

```typescript
managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
```

03 章の `hikari-web-ec2-role` と同じ、Session Manager 用の権限だけです。

### ⑤ 起動テンプレート

```typescript
const userData = ec2.UserData.custom(
  fs.readFileSync(path.join(__dirname, '..', '..', 'userdata', 'web.sh'), 'utf8'),
);
const launchTemplate = new ec2.LaunchTemplate(this, 'WebLaunchTemplate', {
  machineImage: ec2.MachineImage.latestAmazonLinux2023(),
  instanceType: new ec2.InstanceType(props.instanceType),
  securityGroup: webSg,
  role,
  userData,
  requireImdsv2: true,        // IMDSv2（トークン必須）
  detailedMonitoring: true,   // 1 分間隔のメトリクス
  ...
});
```

- ユーザーデータは、**03 章でコンソールに貼り付けたのと同じファイル**（`userdata/web.sh`）を読み込んでいます。
- `latestAmazonLinux2023()` は、AWS が公開している **SSM パラメータ** から、デプロイのときに **最新の AL2023 の AMI ID** を調べて使います。
- `role` を渡すと、CDK が **インスタンスプロファイル** も作ります（コンソールでは、ロールを作ると自動で作られていました）。

### ⑥ Auto Scaling グループ

```typescript
const asg = new autoscaling.AutoScalingGroup(this, 'WebAsg', {
  autoScalingGroupName: `${PROJECT}-asg`,
  vpc,
  vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
  launchTemplate,
  minCapacity: props.minCapacity,   // 2
  maxCapacity: props.maxCapacity,   // 4
  healthChecks: autoscaling.HealthChecks.withAdditionalChecks({
    additionalTypes: [autoscaling.AdditionalHealthCheckType.ELB],
    gracePeriod: Duration.seconds(120),
  }),
  defaultInstanceWarmup: Duration.seconds(60),
  groupMetrics: [autoscaling.GroupMetrics.all()],
});
```

05 章の設定とそっくりです。`withAdditionalChecks({ additionalTypes: [ELB] })` が「**Elastic Load Balancing のヘルスチェックをオンにする**」、`gracePeriod` が **猶予期間** です。

> [!NOTE]
> **希望する容量（desired）を書いていない** のには理由があります。CDK で desired を書くと、**再デプロイのたびに、その値に戻されて** しまいます（スケールアウトして 4 台になっていても、デプロイで 2 台に戻る）。書かなければ、最初は最小と同じ 2 台で始まり、そのあとはスケーリングポリシーに任せられます。

### ⑦ ターゲットグループとヘルスチェック

```typescript
const webTg = new elbv2.ApplicationTargetGroup(this, 'WebTg', {
  port: 80,
  targets: [asg],   // ASG のインスタンスを自動で登録・解除
  healthCheck: {
    path: '/health.html',
    interval: Duration.seconds(10),
    healthyThresholdCount: 2,
    unhealthyThresholdCount: 2,
    ...
  },
  deregistrationDelay: Duration.seconds(30),   // 登録解除の遅延
});
```

04 章のヘルスチェックの詳細設定と、**属性** タブの「登録解除の遅延 30 秒」が、ここにまとまっています。`targets: [asg]` は、05 章の「既存のロードバランサーにアタッチする」に当たります。

### ⑧ ALB とリスナー

```typescript
const alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
  vpc,
  internetFacing: true,
  securityGroup: albSg,
  ...
});
const listener = alb.addListener('Http', {
  port: 80,
  open: false,                 // SG のルールは ② で書いたので、自動では足さない
  defaultTargetGroups: [webTg],
});
```

### ⑨ ターゲット追跡スケーリング

```typescript
asg.scaleOnCpuUtilization('CpuTarget', {
  targetUtilizationPercent: props.cpuTargetPercent,   // 50
});
```

06 章の「動的スケーリングポリシーを作成」が、この **3 行** です。CloudWatch のアラーム 2 つも自動で作られます。

### ⑩（任意）パスベースルーティング

```typescript
new elbv2.ApplicationListenerRule(this, 'InfoRule', {
  listener,
  priority: 10,
  conditions: [elbv2.ListenerCondition.pathPatterns(['/info', '/info/*'])],
  action: elbv2.ListenerAction.forward([infoTg]),
});
```

06 章の 7. と同じ `/info` のルールです。`cdk.json` の `enablePathRouting` が `true`（既定）のときに作られます。8080 番の SG のルールも一緒に作ります。

### ⑪（任意）アクセスログ

`enableAccessLogs` を `true` にすると、S3 バケットを作り、`alb.logAccessLogs(bucket, 'alb')` でアクセスログを有効にします。06 章で手で書いた **バケットポリシー（ELB からの書き込みの許可）も、CDK がリージョンに合わせて自動で作ります**。

### ⑫ 出力

デプロイが終わると、ブラウザで開く URL（`SiteUrl`）と、ASG の名前が表示されます。

## 4. 設定値（cdk.json）

`infra/cdk.json` の `context` で、コードを書き換えずに設定を変えられます。

| キー | 既定値 | 意味 |
|---|---|---|
| `availabilityZones` | `["ap-northeast-1a", "ap-northeast-1c"]` | 使う AZ |
| `instanceType` | `t3.micro` | インスタンスタイプ |
| `minCapacity` / `maxCapacity` | `2` / `4` | ASG の最小・最大 |
| `cpuTargetPercent` | `50` | ターゲット追跡の目標の CPU 使用率 |
| `enablePathRouting` | `true` | `/info` のルールと 8080 番のターゲットグループを作るか |
| `enableAccessLogs` | `false` | アクセスログ用の S3 バケットを作り、ログを有効にするか |

コマンドで一時的に変えることもできます（例：`npx cdk deploy -c enableAccessLogs=true`）。

## 5. デプロイする

まず、どんなリソースができるかを確かめます。

```bash
npx cdk synth
```

CloudFormation のテンプレート（YAML）が表示されます。`AWS::AutoScaling::AutoScalingGroup` を探すと、`HealthCheckType: ELB`、`HealthCheckGracePeriod: 120`、`MinSize: "2"`、`MaxSize: "4"` が見つかるはずです。

デプロイします。

```bash
npx cdk deploy
```

IAM やセキュリティグループの変更の確認が表示されたら、`y` を入力します。**5〜10 分** ほどかかります。

```text
 ✅  AlbAutoscalingStack

Outputs:
AlbAutoscalingStack.AutoScalingGroupName = alb-autoscaling-asg
AlbAutoscalingStack.SiteUrl = http://alb-autoscaling-alb-1234567890.ap-northeast-1.elb.amazonaws.com/
AlbAutoscalingStack.TargetGroupArn = arn:aws:elasticloadbalancing:ap-northeast-1:123456789012:targetgroup/alb-autoscaling-web-tg/...
```

## 6. 動きを確かめる

1. `SiteUrl` をブラウザで開き、更新して **1a と 1c が交互に** 応答することを確かめます（インスタンスが healthy になるまで、デプロイ後 1〜2 分かかることがあります）。
2. `/info/` も開いてみます。
3. ツールで様子を見ます。

```bash
python watch_site.py http://alb-autoscaling-alb-1234567890.ap-northeast-1.elb.amazonaws.com/
python asg_status.py --name alb-autoscaling-asg
```

4. 時間があれば、05 章の **実験 A**（インスタンスを手で終了）を、CDK 版でもやってみましょう。同じように自動で復旧します。

> [!NOTE]
> **コンソールで CDK 版のリソースを手で変更しない** でください。CDK（CloudFormation）が知っている状態と、実際の状態がずれます（**ドリフト**）。変えたいときは、コードか `cdk.json` を変えて `npx cdk deploy` します。ただし、05 章の実験のように **インスタンスを終了する** のは ASG の通常の動きの範囲なので問題ありません。

## 7. コンソールとの対応表

| コンソールで作ったもの（章） | CDK のコード | CloudFormation のリソース |
|---|---|---|
| VPC・サブネット 2 つ・IGW・ルートテーブル（03） | ① `ec2.Vpc` | `AWS::EC2::VPC`・`Subnet`・`InternetGateway` など |
| サブネットのパブリック IPv4 の自動割り当て（03） | ① の既定値（自動で有効） | `Subnet` の `MapPublicIpOnLaunch: true` |
| `hikari-alb-sg`（04） | ② `ec2.SecurityGroup` | `AWS::EC2::SecurityGroup` |
| `hikari-web-sg` とソースの SG 参照（03・04） | ③ `addIngressRule(albSg, …)` | `AWS::EC2::SecurityGroupIngress` |
| IAM ロール `hikari-web-ec2-role`（03） | ④ `iam.Role` | `AWS::IAM::Role`・`InstanceProfile` |
| 起動テンプレート `hikari-web-lt`（03） | ⑤ `ec2.LaunchTemplate` | `AWS::EC2::LaunchTemplate` |
| Auto Scaling グループ `hikari-asg`（05） | ⑥ `autoscaling.AutoScalingGroup` | `AWS::AutoScaling::AutoScalingGroup` |
| ターゲットグループ `hikari-web-tg` と属性（04） | ⑦ `elbv2.ApplicationTargetGroup` | `AWS::ElasticLoadBalancingV2::TargetGroup` |
| ALB `hikari-alb` とリスナー（04） | ⑧ `elbv2.ApplicationLoadBalancer`・`addListener` | `LoadBalancer`・`Listener` |
| 動的スケーリングポリシー `cpu50`（06） | ⑨ `scaleOnCpuUtilization` | `AWS::AutoScaling::ScalingPolicy` |
| `hikari-info-tg` と `/info` のルール（06・任意） | ⑩ `ApplicationListenerRule` | `TargetGroup`・`ListenerRule` |
| アクセスログのバケットとポリシー（06・任意） | ⑪ `s3.Bucket`・`logAccessLogs` | `AWS::S3::Bucket`・`BucketPolicy` |
| 1 台目 `hikari-web-single`（03） | （なし。CDK 版は最初から ASG） | ― |

---

## ✅ チェックリスト

- [ ] `npx cdk synth` で、ASG の `HealthCheckType: ELB` を見つけた
- [ ] `npx cdk deploy` が成功し、`SiteUrl` でページが表示された
- [ ] コンソールで作ったものと CDK のコードの ①〜⑫ を対応づけられた
- [ ] CDK で desired を書かない理由を説明できる

## 💡 考えてみよう

- CDK のスタックを `npx cdk deploy` したあとに、`cdk.json` の `maxCapacity` を 6 に変えて、もう一度 `npx cdk deploy` すると、何が起きるでしょうか。
- コンソールでの作業と CDK、それぞれどんな場面で使い分けるとよいでしょうか。

<details>
<summary>解答例</summary>

- CloudFormation が「前の状態」と「新しいテンプレート」の **差分** を計算し、ASG の **最大の値だけを 4 → 6 に更新** します。インスタンスは入れ替わりません。`npx cdk diff` を実行すると、デプロイする前に差分を確かめられます。
- **コンソール**：初めてのサービスを触って理解するとき、画面で状態を確かめるとき、障害のときの一時的な調査。**CDK（コード）**：本番・ステージングなど **同じ構成を何度も作る** とき、チームで変更をレビューしたいとき、後片付けを確実にしたいとき。この教材のように「コンソールで理解 → コードで再現」の順で学ぶと、コードの 1 行が何をしているのかがわかるようになります。

</details>

## 📝 SAA 試験のポイント

- **Infrastructure as Code（IaC）**：**CloudFormation**（JSON/YAML のテンプレート）や **CDK**（プログラミング言語 → CloudFormation）で構成をコードにする。「同じ環境を複数のリージョン・アカウントにくり返し作る」と問われたら IaC。
- CloudFormation の **スタック** 単位で作成・更新・削除する。**変更セット**（CDK では `cdk diff`）で、更新の前に影響を確かめられる。
- 手で変えると **ドリフト** が起きる。CloudFormation の **ドリフト検出** で見つけられる。
- **AMI ID をテンプレートに書き込まない**：SSM パラメータ（`/aws/service/ami-amazon-linux-latest/...`）から最新の ID を取る方法がよく使われる。

[← 06 混んだら増やそう](06-scaling.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

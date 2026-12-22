# 07 答え合わせ：同じ構成をコードで作る

[← 06 バックアップから戻そう](06-backup-restore.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- 03〜05 章でクリックして作ったものが、**AWS CDK のコード** ではどう書かれるかを読み取れる
- `npx cdk synth` で、コードから **CloudFormation のテンプレート** を作り、中身を確かめられる
- （任意）`npx cdk deploy` で同じ構成をまとめて作り、`npx cdk destroy` でまとめて消せる

---

## 1. なぜコードにするのか

コンソールでの作業は、しくみを理解するのには最適ですが、

- 同じものをもう一度作るとき、**手順を間違えやすい**（SG の選び忘れ・パラメータグループの選び忘れなど）
- **何をどう設定したか** が、あとから分かりにくい
- 消すときも、1 つずつ順番に消す必要がある

という弱点があります。**IaC（Infrastructure as Code）** では、構成をコードに書き、同じものを何度でも同じように作れます。**AWS CDK** は、TypeScript などのプログラミング言語で書いたコードを **CloudFormation のテンプレート** に変換し、CloudFormation が実際のリソースを作ります。

## 2. コンソールとの対応表

![コンソールの作業と CDK のコード](../images/cdk-mapping.svg)

| 章 | コンソールでやったこと | CDK（`infra/lib/rds-two-tier-stack.ts`） | コンソール版との違い |
|---|---|---|---|
| 03 | VPC を作成（VPC など） | ① `ec2.Vpc` | 名前は `rds-two-tier-vpc`、CIDR は `10.1.0.0/16`、サブネットは /24 |
| 03 | S3 ゲートウェイエンドポイント | ② `gatewayEndpoints` | 同じ |
| 03 | `hoshizora-web-sg` | ③ `ec2.SecurityGroup`（WebSg） | HTTP のソースは `cdk.json` の `allowedCidr` |
| 03 | `hoshizora-db-sg` | ④ `ec2.SecurityGroup`（DbSg） | アウトバウンドのルールを消している |
| 03 | DB サブネットグループ | ⑤ `rds.SubnetGroup` | 同じ |
| 04 | パラメータグループ | ⑥ `rds.ParameterGroup` | 同じ（`time_zone`・`require_secure_transport`） |
| 04 | データベースの作成 | ⑦ `rds.DatabaseInstance` | 識別子は `rds-two-tier-db` |
| 05 | IAM ロール ＋ インラインポリシー | ⑧ `iam.Role` ＋ `grantRead` | 同じ（シークレット 1 つだけ） |
| 05 | user data の 2 行を書き換え | ⑨ `user-data.sh` を読んで置き換え | 人が書き換える代わりにコードで置き換える |
| 05 | インスタンスを起動 | ⑩ `ec2.Instance` | 名前は `rds-two-tier-web` |
| 05 | エンドポイントや URL をメモ | ⑪ `CfnOutput` | デプロイの最後に表示される |

## 3. コードを読む

`infra/lib/rds-two-tier-stack.ts` を開き、①〜⑪ のコメントを探しながら読みましょう。

### ① VPC と ② S3 ゲートウェイエンドポイント

```typescript
const vpc = new ec2.Vpc(this, 'Vpc', {
  vpcName: `${prefix}-vpc`,
  ipAddresses: ec2.IpAddresses.cidr('10.1.0.0/16'),
  availabilityZones: props.availabilityZones,
  natGateways: 0,
  subnetConfiguration: [
    { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
    { name: 'db', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 },
  ],
  ...
  gatewayEndpoints: {
    S3: { service: ec2.GatewayVpcEndpointAwsService.S3, subnets: [{ subnetType: ec2.SubnetType.PRIVATE_ISOLATED }] },
  },
});
```

- `natGateways: 0` が、コンソールの **NAT ゲートウェイ：なし** にあたります。
- `PRIVATE_ISOLATED` は「**インターネットへの道が無い**」プライベートサブネットです（CDK には、NAT 経由で外に出られる `PRIVATE_WITH_EGRESS` もあります）。
- AZ は `cdk.json` の `availabilityZones`（ap-northeast-1a と 1c）で指定しています。

### ③④ セキュリティグループの参照

```typescript
webSg.addIngressRule(ec2.Peer.ipv4(props.allowedCidr), ec2.Port.tcp(80), 'HTTP from allowed CIDR');
...
dbSg.addIngressRule(webSg, ec2.Port.tcp(3306), 'MySQL from web tier');
```

`addIngressRule` の 1 つ目に **IP ではなく `webSg`（SG そのもの）** を渡しています。これが「Web の SG からだけ 3306 を許可」です。

### ⑤⑥ DB サブネットグループとパラメータグループ

```typescript
const engine = rds.DatabaseInstanceEngine.mysql({
  version: rds.MysqlEngineVersion.of('8.4', '8.4'), // 8.4 の最新のマイナーバージョン（作成時に RDS が決める）
});
const parameterGroup = new rds.ParameterGroup(this, 'DbParams', {
  engine,
  name: `${prefix}-mysql84`,
  parameters: {
    time_zone: 'Asia/Tokyo',
    require_secure_transport: '1',
  },
  ...
});
```

### ⑦ RDS for MySQL

```typescript
const db = new rds.DatabaseInstance(this, 'Db', {
  instanceIdentifier: `${prefix}-db`,
  engine,
  instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.MICRO),
  vpc, subnetGroup, securityGroups: [dbSg],
  publiclyAccessible: false,
  multiAz: false,
  credentials: rds.Credentials.fromUsername('admin'),
  manageMasterUserPassword: true,
  databaseName: 'hoshizora',
  parameterGroup,
  allocatedStorage: 20,
  storageType: rds.StorageType.GP3,
  storageEncrypted: true, // 暗号化は作成時にしか選べない
  backupRetention: Duration.days(1),
  preferredBackupWindow: '18:00-18:30', // UTC。日本時間の 3:00〜3:30
  deleteAutomatedBackups: true,
  enablePerformanceInsights: true,
  databaseInsightsMode: rds.DatabaseInsightsMode.STANDARD, // 無料の範囲（7 日間）
  deletionProtection: false, // 学習用。本番では true
  removalPolicy: props.snapshotOnDelete ? RemovalPolicy.SNAPSHOT : RemovalPolicy.DESTROY,
});
```

- `manageMasterUserPassword: true` が、コンソールの **AWS Secrets Manager で管理** にあたります。パスワードはコードにもテンプレートにも出てきません。
- `deleteAutomatedBackups: true` は、削除するときに **自動バックアップを残さない** 設定です。
- `removalPolicy` は、`cdk destroy` のときの扱いです。`DESTROY` は **最終スナップショットを作らずに削除**、`SNAPSHOT` は **最終スナップショットを残して削除** します（`cdk.json` の `snapshotOnDelete` で切り替え）。

> [!WARNING]
> 本番では `deletionProtection: true` と `RemovalPolicy.SNAPSHOT`（CDK の RDS の既定値）にします。この教材は **学習用に、全部が消える設定** にしています。

### ⑧ IAM ロール

```typescript
const role = new iam.Role(this, 'WebRole', {
  roleName: `${prefix}-web-role`,
  assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
  managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
});
dbSecret.grantRead(role);
```

`grantRead` は、**このシークレット 1 つだけ** を読む権限（`GetSecretValue`・`DescribeSecret`）を足します。05 章で手で書いたインラインポリシーと同じ考え方です。

### ⑨⑩ user data と EC2

```typescript
const script = fs
  .readFileSync(path.join(__dirname, '..', '..', 'app', 'user-data.sh'), 'utf-8')
  .replace('DB_HOST="__DB_HOST__"', `DB_HOST="${db.dbInstanceEndpointAddress}"`)
  .replace('DB_SECRET_ARN="__DB_SECRET_ARN__"', `DB_SECRET_ARN="${dbSecret.secretArn}"`)
  ...
const web = new ec2.Instance(this, 'HoshizoraWeb', {
  vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
  associatePublicIpAddress: true,
  securityGroup: webSg,
  role,
  instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.MICRO),
  machineImage: ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 }),
  requireImdsv2: true,
  userData: ec2.UserData.custom(script),
  ...
});
```

- コンソール版と **同じ `app/user-data.sh`** を読み、05 章で人が書き換えた 2 行を、**作った RDS の値** に置き換えています。
- RDS の値を使っているので、CloudFormation は **RDS ができあがってから EC2 を作ります**（依存関係が自動で決まる）。
- キーペアは指定していません（SSH なし）。`requireImdsv2: true` が **IMDSv2 必須** です。

### ⑪ 出力

デプロイが終わると、`SiteUrl`（Web サイトの URL）、`SessionCommand`（Session Manager で入るコマンド）、`DbEndpoint`、`DbSecretArn` が表示されます。

## 4. synth してテンプレートを確かめる

Node.js 22 以上が入った PC（または CloudShell）で、次を実行します。

```bash
cd infra
npm install
npx cdk synth
```

`synth`（シンセサイズ）は、コードから CloudFormation のテンプレートを作るだけで、**AWS には何も作りません**。画面に YAML が表示され、`infra/cdk.out/RdsTwoTierStack.template.json` にも保存されます。次のところを探してみましょう。

| 探す文字 | 確かめること |
|---|---|
| `AWS::RDS::DBInstance` | `"ManageMasterUserPassword": true`・`"StorageEncrypted": true`・`"PubliclyAccessible": false`・`"MultiAZ": false`・`"BackupRetentionPeriod": 1` |
| `"MasterUserPassword"`（前に `Manage` が付かないもの） | **出てこない**（パスワードはテンプレートにも無い） |
| `AWS::EC2::SecurityGroupIngress` | `"FromPort": 3306` と `"SourceSecurityGroupId"`（SG の参照） |
| `HttpTokens` | `"required"`（IMDSv2） |
| `AWS::IAM::Policy` | `secretsmanager:GetSecretValue` の `Resource` が `MasterUserSecret.SecretArn` だけ |

> [!NOTE]
> この教材の CDK は、`cdk synth` に **AWS の認証情報がいりません**（AZ は `cdk.json` で指定し、AMI はデプロイのときに SSM パラメータから決まるため）。

## 5. （任意）デプロイして、同じものができるか確かめる

> [!WARNING]
> デプロイすると、**RDS・EC2・パブリック IPv4 アドレス** の時間課金が、コンソール版とは **別に** かかります。試すなら、**08 章 1〜6 節でコンソール版を先に消してから** にするか、確かめたらすぐに `npx cdk destroy`（08 章 7 節）を実行してください。デプロイには **15〜25 分** かかります。

1. AWS CLI の認証情報を設定し（02 章 6 節）、初めて CDK を使うアカウント・リージョンなら、ブートストラップをします（CDK が使う S3 バケットや IAM ロールを作ります）。

```bash
npx cdk bootstrap
```

2. 自分の IP アドレスだけに Web を開くようにして、デプロイします（`203.0.113.10` は例です。自分の IP は、ブラウザで「what is my ip」などで調べます）。

```bash
npx cdk deploy -c allowedCidr=203.0.113.10/32
```

3. 変更内容（IAM や SG の変更）を聞かれたら `y` を入力します。最後に、次のような出力が表示されます。

```text
Outputs:
RdsTwoTierStack.SiteUrl = http://198.51.100.20/
RdsTwoTierStack.SessionCommand = aws ssm start-session --target i-0123456789abcdef0 --region ap-northeast-1
RdsTwoTierStack.DbEndpoint = rds-two-tier-db.xxxxxxxxxxxx.ap-northeast-1.rds.amazonaws.com
RdsTwoTierStack.DbSecretArn = arn:aws:secretsmanager:ap-northeast-1:123456789012:secret:rds!db-...
```

4. 数分待ってから `SiteUrl` を開き、予約ページが表示されれば、**コンソール版と同じもの** ができています。

> [!TIP]
> `SessionCommand` を自分の PC で使うには、AWS CLI に加えて **Session Manager プラグイン** が必要です。コンソールの EC2 の画面から **接続** → **Session Manager** でも入れます。

---

## 📝 SAA 試験のポイント

- **CloudFormation** はテンプレート（JSON/YAML）でリソースを作る **IaC** のサービス。**CDK** はプログラミング言語でテンプレートを作る道具。同じ構成を何度でも、別のリージョン・アカウントにも作れる。
- テンプレートに **パスワードを書かない**。RDS なら `ManageMasterUserPassword`、ほかは **Secrets Manager の動的参照**（`{{resolve:secretsmanager:...}}`）や Parameter Store を使う。
- CloudFormation の **DeletionPolicy**：`Delete`・`Retain`・`Snapshot`（RDS・EBS など）。本番の DB は `Snapshot` か `Retain` にして、スタックを消してもデータが残るようにする。
- **ドリフト検出**：コンソールで手で変えた設定と、テンプレートの違いを見つけられる。

## ✅ チェックリスト

- [ ] コンソールの作業と ①〜⑪ の対応を、表を見ずに 5 つ以上言える
- [ ] `npx cdk synth` が成功し、テンプレートにパスワード（`"MasterUserPassword"`）が無いことを確かめた
- [ ] `removalPolicy`（DESTROY と SNAPSHOT）の違いを説明できる
- [ ] （任意）`npx cdk deploy` で予約ページが表示された

## 💡 考えてみよう

- CDK でデプロイしたあとに、コンソールで `rds-two-tier-db-sg` のルールを手で変えました。次に `npx cdk deploy` すると、どうなるでしょうか。
- コンソール版の `hoshizora-*` を作るのにかかった時間と、CDK でかかる時間・手間を比べて、それぞれのよさを考えましょう。

<details>
<summary>解答例</summary>

- CloudFormation は「テンプレートに書かれた状態」を目指すので、手で足したルールは **そのまま残ることも、コードの内容で上書きされることも** あり、結果が分かりにくくなります（これを **ドリフト** と呼びます）。IaC で作ったものは、**コードを直してデプロイする** のが原則です。CloudFormation の **ドリフト検出** で、手で変えたところを見つけられます。
- コンソールは、**1 つ 1 つの設定の意味を見ながら** 作れるので、学ぶのに向いています。CDK は、最初にコードを書く手間はありますが、**何度でも同じものを短い手間で作れ**、**レビューや履歴の管理（Git）** ができ、**まとめて消せる** ので、本番や複数の環境（開発・検証・本番）に向いています。

</details>

[← 06 バックアップから戻そう](06-backup-restore.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

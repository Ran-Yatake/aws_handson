# 07 答え合わせ：同じ構成をコードで作る

[← 06 通信を止めて観察しよう](06-sg-nacl-flowlogs.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **IaC（Infrastructure as Code）** と **AWS CDK** が何かを説明できる
- `infra/lib/vpc-network-basics-stack.ts` の **①〜⑪** を読み、コンソールで作ったものとの **対応** を説明できる
- （任意）CDK でデプロイし、同じ構成ができることを確かめ、**`cdk destroy` で 1 回で消せた**

---

## 1. なぜコードで作るのか

03〜06 章では、コンソールで **30 回以上** クリックしてネットワークを作りました。部品の役割を理解するには良い方法ですが、現場では次のような困りごとがあります。

- **同じものをもう 1 つ**（テスト用・別の図書館用）作るとき、手順を間違えやすい
- **だれが・いつ・何を変えたか** がわかりにくい
- **消し忘れ** が起きやすい（08 章で実感します）

そこで、インフラを **コード** で書き、そのコードから作る方法が使われます。これを **IaC（Infrastructure as Code）** といいます。**AWS CDK（Cloud Development Kit）** は、TypeScript や Python で AWS のリソースを書き、**AWS CloudFormation** の **スタック** として作る（デプロイする）道具です。

![コンソールで作ったもの と CDK のコード の対応](../images/cdk-mapping.svg)

## 2. コードを読もう

`infra/lib/vpc-network-basics-stack.ts` を開いてください。コメントの **①〜⑪** の順に読みます。

### ① 共通の設定

```typescript
const project = 'vpc-network-basics';
Tags.of(this).add('Project', project);
const userDataDir = path.join(__dirname, '..', '..', 'userdata');
```

このスタックで作る **すべてのリソースに `Project=vpc-network-basics` のタグ** を付けます。user data は、コンソールで貼り付けたのと **同じファイル**（`userdata/web.sh`・`staff.sh`）を読みます。

### ② VPC とサブネット（＋ IGW・ルートテーブル）

```typescript
const vpc = new ec2.Vpc(this, 'Vpc', {
  vpcName: `${project}-vpc`,
  ipAddresses: ec2.IpAddresses.cidr(props.vpcCidr),       // 10.0.0.0/16
  availabilityZones: props.availabilityZones,              // 1a と 1c
  enableDnsSupport: true,
  enableDnsHostnames: true,
  natGateways: props.enableNat ? 1 : 0,                    // ③
  subnetConfiguration: [
    { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
    { name: 'private', subnetType: props.enableNat ? ec2.SubnetType.PRIVATE_WITH_EGRESS : ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 },
  ],
  restrictDefaultSecurityGroup: false,
});
```

`ec2.Vpc` は **L2 コンストラクト**（よく使う形をまとめた部品）で、この数行から、03 章で作ったもの **すべて** を作ります。

| コンソール（03 章） | `ec2.Vpc` が作るもの |
|---|---|
| 「VPC のみ」・DNS ホスト名を有効化 | VPC（`enableDnsHostnames: true`） |
| サブネット × 4（/24） | `subnetConfiguration` × 2 つの AZ = 4 つ。CIDR は **書いた順** に 10.0.0.0/24（public 1a）→ 10.0.1.0/24（public 1c）→ 10.0.2.0/24（private 1a）→ 10.0.3.0/24（private 1c） |
| IGW を作ってアタッチ | PUBLIC のサブネットがあるので **自動で作る** |
| `midorino-public-rt`（0.0.0.0/0 → IGW） | **サブネットごとに 1 つ**（計 4 つ）のルートテーブル。PUBLIC には 0.0.0.0/0 → IGW |
| パブリック IPv4 の自動割り当て | PUBLIC のサブネットで **有効** |

> [!NOTE]
> コンソールでは、パブリック用・プライベート用のルートテーブルを **2 つ** 作って共有しましたが、`ec2.Vpc` は **サブネットごとに 1 つ** ずつ作ります。AZ ごとに別の NAT ゲートウェイへ向けるなど、AZ ごとに道を変えられるようにするためです。中身（ルート）は同じです。

`restrictDefaultSecurityGroup: false` は、VPC の既定の SG のルールを消すための **補助の Lambda**（カスタムリソース）を作らない設定です。教材をシンプルにするためで、本番では既定の SG を使わない運用にするか、`true` にします。

### ③ NAT ゲートウェイ（既定は作らない）

`natGateways: props.enableNat ? 1 : 0` と、プライベートのサブネットの種類で切り替えます。

| `enableNat` | プライベートのサブネット | 作られるもの |
|---|---|---|
| `false`（既定） | `PRIVATE_ISOLATED`（外へ出られない） | NAT なし |
| `true` | `PRIVATE_WITH_EGRESS`（NAT 経由で外へ出られる） | 1a のパブリックサブネットに **NAT ゲートウェイ 1 つ ＋ Elastic IP**、プライベートのルートテーブルに 0.0.0.0/0 → NAT |

`cdk.json` の `"enableNat": false` が既定値です。コマンドで `-c enableNat=true` を付けたときだけ NAT を作ります。

### ④ セキュリティグループ

```typescript
webSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from internet');
staffSg.addIngressRule(webSg, ec2.Port.tcp(8080), 'Staff page from web-sg');
endpointSg.addIngressRule(ec2.Peer.ipv4(vpc.vpcCidrBlock), ec2.Port.tcp(443), 'HTTPS from VPC');
```

04 章の 3 つの SG と同じです。`staffSg` の送信元に **`webSg`（SG そのもの）** を渡しているところに注目してください。

### ⑤ インターフェイス型エンドポイント

```typescript
const endpointSubnets: ec2.SubnetSelection = { subnetGroupName: 'private', availabilityZones: [azA] };
// SSM・SSM_MESSAGES・EC2_MESSAGES の 3 つを、ループで作る
vpc.addInterfaceEndpoint(`${name}Endpoint`, {
  service, subnets: endpointSubnets, securityGroups: [endpointSg],
  privateDnsEnabled: true, open: false,
});
```

費用を抑えるため、**1a のプライベートサブネットだけ** に置きます（04 章と同じ）。`open: false` は、CDK が自動で「VPC の CIDR から 443 を許可」するルールを足さないようにする設定です（④ で明示的に書いたため）。

### ⑥ S3 ゲートウェイエンドポイント

```typescript
vpc.addGatewayEndpoint('S3Endpoint', {
  service: ec2.GatewayVpcEndpointAwsService.S3,
  subnets: [{ subnetGroupName: 'private' }],
});
```

**プライベートのサブネットのルートテーブル** に、`pl-… → vpce-…` のルートを足します（05 章と同じ）。

### ⑦ IAM ロール

```typescript
managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
```

04 章の `midorino-ec2-ssm-role` と同じです。インスタンスプロファイルは `ec2.Instance` が自動で作ります。

### ⑧⑨ EC2（Web 用・社内用）

```typescript
const webInstance = new ec2.Instance(this, 'WebInstance', {
  vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC, availabilityZones: [azA] },
  associatePublicIpAddress: true,
  instanceType: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MICRO),
  machineImage: ami,                       // Amazon Linux 2023（最新を SSM パラメータで解決）
  securityGroup: webSg,
  role: ec2Role,
  userData: readUserData('web.sh'),
  httpTokens: ec2.HttpTokens.REQUIRED,     // IMDSv2 必須
});
```

**キーペアは指定していません**（SSH を使わないため）。社内用は `vpcSubnets` が private、`associatePublicIpAddress` なし、SG が `staffSg`、user data が `staff.sh` です。

### ⑩ フローログ

```typescript
const flowLogGroup = new logs.LogGroup(this, 'FlowLogGroup', {
  logGroupName: `/${project}/flow-logs`,
  retention: logs.RetentionDays.ONE_WEEK,
  removalPolicy: RemovalPolicy.DESTROY,       // cdk destroy で消す
});
new ec2.FlowLog(this, 'FlowLog', {
  resourceType: ec2.FlowLogResourceType.fromVpc(vpc),
  destination: ec2.FlowLogDestination.toCloudWatchLogs(flowLogGroup),
  trafficType: ec2.FlowLogTrafficType.ALL,
  maxAggregationInterval: ec2.FlowLogMaxAggregationInterval.ONE_MINUTE,
});
```

06 章で手で作った **ロググループ・IAM ロール・フローログ** の 3 つが、これだけで作られます（IAM ロールは `toCloudWatchLogs` が自動で作ります）。

### ⑪ 出力

ブラウザで開く URL（`WebUrl`）、Session Manager で使うインスタンス ID などを、デプロイの最後に表示します。

### CDK に入れていないもの

| もの | 理由 |
|---|---|
| `midorino-public-nacl`（06 章） | 実験用。本番の構成は既定の NACL（すべて許可）＋ SG で守る |
| Reachability Analyzer のパス | その場の調査用（分析ごとに料金がかかる） |
| 予算アラート・作業用のユーザー | アカウントの準備（02 章）で、このシステムの一部ではない |

## 3. （任意）デプロイして確かめる

> [!WARNING]
> デプロイすると、**EC2 × 2 台・パブリック IPv4・インターフェイス型エンドポイント × 3** の時間課金が始まります（コンソール版と同じくらい。1 時間あたり 10 円程度・執筆時点の概算）。**確かめたら、すぐに `cdk destroy`** してください。コードを読むだけでも、この章のゴールは達成できます。

### 3-1. 準備

Node.js 22 以上と、AWS CLI の認証情報（02 章の 6.）が必要です。

```bash
cd infra
npm install
npx tsc --noEmit
```

エラーが出なければ、コードの型のチェックは OK です。

初めて CDK を使うアカウント・リージョンでは、**ブートストラップ**（CDK が使う S3 バケットや IAM ロールの準備）を 1 回だけ行います。

```bash
npx cdk bootstrap
```

### 3-2. テンプレートを見る（synth）

```bash
npx cdk synth
```

CDK のコードから作られた **CloudFormation のテンプレート**（YAML）が表示されます。`AWS::EC2::Subnet` を探して、`CidrBlock` が `10.0.0.0/24`〜`10.0.3.0/24` になっていること、`AWS::EC2::NatGateway` が **ない** ことを確かめましょう。

### 3-3. デプロイする

```bash
npx cdk deploy
```

IAM やセキュリティグループの変更の確認が表示されたら `y` を入力します。5〜10 分ほどで終わり、最後に **出力（Outputs）** が表示されます。

```text
Outputs:
VpcNetworkBasicsStack.WebUrl = http://203.0.113.20/
VpcNetworkBasicsStack.WebInstanceId = i-0123456789abcdef0
VpcNetworkBasicsStack.StaffInstanceId = i-0fedcba9876543210
VpcNetworkBasicsStack.StaffPrivateIp = 10.0.2.15
VpcNetworkBasicsStack.VpcId = vpc-0123456789abcdef0
VpcNetworkBasicsStack.FlowLogGroupName = /vpc-network-basics/flow-logs
VpcNetworkBasicsStack.NatEnabled = false
```

確かめること：

1. `WebUrl` をブラウザで開き、蔵書検索ページが表示される（数分待つことがあります）
2. VPC のコンソールで `vpc-network-basics-vpc` の **リソースマップ** を開き、03 章で作ったものと同じ形になっている
3. EC2 のコンソールで `vpc-network-basics-staff` に Session Manager で接続し、`curl -s http://localhost:8080/ | head -3` と `sudo dnf -y makecache`（S3 ゲートウェイエンドポイント）が動く

> [!NOTE]
> コンソール版の `midorino-vpc` と、CDK 版の `vpc-network-basics-vpc` は、**どちらも 10.0.0.0/16** です。別々の VPC なので、つながない限り問題ありません（09 章で、VPC どうしをつなぐときは CIDR が重なってはいけないことを学びます）。

### 3-4. （任意）NAT を付けたり外したりする

> [!CAUTION]
> NAT ゲートウェイの時間課金がかかります。試したら、**すぐに** 元に戻してください。

```bash
npx cdk diff -c enableNat=true      # 何が増えるかを見る（NAT・EIP・ルート）
npx cdk deploy -c enableNat=true    # NAT を作る
npx cdk deploy                      # NAT を消す（cdk.json の既定値 false に戻る）
```

`cdk diff` で、**NAT ゲートウェイ・Elastic IP・プライベートのルートテーブルの 0.0.0.0/0** が追加されることを確かめましょう。コードの 1 行（設定 1 つ）で、05 章の手作業がまとめてできます。消すときも、**Elastic IP まで CDK が消してくれます**。

### 3-5. 消す

```bash
npx cdk destroy
```

確認が表示されたら `y` を入力します。5〜10 分ほどで、このスタックで作ったものが **すべて** 消えます（ロググループも `RemovalPolicy.DESTROY` なので消えます）。コンソールで作ったもの（`midorino-*`）は消えないので、08 章で消します。

---

## ✅ チェックリスト

- [ ] IaC と CDK の役割を説明できる
- [ ] ①〜⑪ のそれぞれが、コンソールで作ったどれに当たるかを言える
- [ ] `ec2.Vpc` が IGW・ルートテーブルまで作ること、CIDR が書いた順に割り当てられることを説明できる
- [ ] NAT を `enableNat` で切り替えるしくみを説明できる
- [ ] （デプロイした人）`cdk destroy` で消した

## 💡 考えてみよう

- 本番で、`enableNat=true` にして AZ ごとに NAT を置きたいとき、コードのどこを変えればよいでしょうか。
- コンソールで作ったものと、CDK で作ったものが混ざっていると、どんな困りごとが起きるでしょうか。

<details>
<summary>解答例</summary>

- `natGateways: props.enableNat ? 1 : 0` を `props.enableNat ? 2 : 0`（AZ の数）にします。`ec2.Vpc` は、各 AZ のパブリックサブネットに NAT を 1 つずつ作り、**同じ AZ のプライベートサブネットのルートテーブル** をその NAT に向けます（サブネットごとにルートテーブルがあるのは、このためです）。費用は NAT の数だけ増えます。
- CDK で作ったリソースを **コンソールで手で変更** すると、コードと実物がずれます（**ドリフト**）。次の `cdk deploy` で手の変更が上書きされたり、`cdk destroy` で消えなかったりします。逆に、CDK で作った VPC の中に **手で EC2 を作る** と、`cdk destroy` のときに「VPC が使われている」と削除に失敗します。**作り方を 1 つに決める**（変更もコードで行う）のが基本です。

</details>

## 📝 SAA 試験のポイント

- **同じ環境をくり返し・確実に作る** → **IaC**（**CloudFormation**・CDK）。CDK は最終的に CloudFormation のスタックとしてデプロイされる。
- CloudFormation で作ったものを手で変えたかどうかは **ドリフト検出** で確かめられる。
- **複数のアカウント・リージョンに同じスタックを配る** → **CloudFormation StackSets**。
- 「インフラの変更を **レビューしてから** 反映したい」→ CloudFormation の **変更セット**（CDK なら `cdk diff`）。

[← 06 通信を止めて観察しよう](06-sg-nacl-flowlogs.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

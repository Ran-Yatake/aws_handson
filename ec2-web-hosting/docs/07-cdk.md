# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 止める・消す・複製する](06-stop-snapshot-ami.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **AWS CDK** が何をするもので、コンソールでの作業とどう違うかを説明できる
- **デフォルト VPC** と、CDK で作る **教材用の最小の VPC** の違いを説明できる
- `infra/` の CDK のコード ①〜⑨ を読み、コンソールで作ったものとの **対応** がわかる
- CDK でスタックをデプロイし、同じこむぎ堂のページが表示された

---

## 1. CDK とは

**AWS CDK（Cloud Development Kit）** は、AWS の構成を **プログラム（この教材では TypeScript）** で書くための道具です。CDK のコードは、`cdk synth` で **CloudFormation のテンプレート**（構成の設計書）に変換され、`cdk deploy` で **CloudFormation** がその通りにリソースを作ります。

| | コンソール（03〜06 章） | CDK（この章） |
|---|---|---|
| 作り方 | 画面をクリックして 1 つずつ | コードに書いて、コマンド 1 つで |
| もう一度作る | 同じ手順をもう一度（間違えやすい） | 同じコードで **何度でも同じもの** |
| 何を作ったかの記録 | 自分のメモ頼み | **コードそのものが記録**（Git でレビュー・履歴） |
| 消すとき | 作った順の逆に 1 つずつ（消し忘れやすい） | `cdk destroy` で **まとめて** |

このように、構成をコードで管理することを **Infrastructure as Code（IaC）** と呼びます。

## 2. コンソール編との違い：デフォルト VPC を使わない

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

コンソール編では、AWS が最初から用意している **デフォルト VPC** にサーバーを置きました。CDK でも、`Vpc.fromLookup()` を使えば、デプロイの前にアカウントを調べて既存の VPC を探せます。しかし、この教材では **`fromLookup` を使わず**、同じ形の **小さな VPC を自分で作ります**。

| | デフォルト VPC（コンソール編） | 教材用の最小の VPC（CDK 版） |
|---|---|---|
| だれが作るか | AWS がアカウントに最初から作る | CDK のコード（② のところ） |
| CIDR | `172.31.0.0/16` | `10.0.0.0/16` |
| サブネット | **すべての AZ** にパブリックサブネット | **1 つの AZ**（ap-northeast-1a）に **パブリックサブネット 1 つ**（`10.0.0.0/24`） |
| インターネットゲートウェイ | あり | あり（CDK が作る） |
| NAT ゲートウェイ | なし | なし（時間課金なので作らない） |
| 消すとき | 消さない（ほかでも使う） | `cdk destroy` で一緒に消える |

**`fromLookup` を使わない理由**

- `cdk synth` の時点で **AWS に問い合わせる** ので、認証情報がないと synth できず、結果がファイル（`cdk.context.json`）に保存されて、**アカウントによって違うもの** ができてしまいます。
- デフォルト VPC は、**アカウントによっては削除されている** ことがあります。
- 自分で VPC を作れば、**コードを読むだけでネットワークの形がわかり**、`cdk destroy` で **きれいに消せます**。

> [!NOTE]
> VPC・サブネット・インターネットゲートウェイ・ルートテーブルは、作るだけなら **無料** です（執筆時点）。課金されるのは、NAT ゲートウェイや、パブリック IPv4 アドレスなどです。

## 3. 準備

この章では、**自分の PC** で CDK を動かします（CloudShell でも動かせますが、ここでは PC の手順を説明します）。

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| AWS CLI | v2（02 章で設定済み） | `aws sts get-caller-identity` |

`infra` フォルダで、必要なパッケージを入れます。

```bash
cd ec2-web-hosting/infra
npm install
```

**CDK のブートストラップ**（CDK がデプロイに使う S3 バケットや IAM ロールを、アカウントとリージョンに 1 回だけ作る作業）をします。すでにほかの教材でブートストラップ済みなら、もう一度実行しても問題ありません。

```bash
npx cdk bootstrap
```

## 4. コードを読む

ファイルは 3 つです。

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（リージョン・AZ・インスタンスタイプ・Elastic IP を付けるか・アラームを作るか） |
| `infra/bin/app.ts` | 設定を読み、スタック `Ec2WebHostingStack` を作る |
| `infra/lib/ec2-web-hosting-stack.ts` | 本体。①〜⑨ の番号のコメントがある |

`infra/lib/ec2-web-hosting-stack.ts` を開き、番号ごとに読んでいきましょう。

### ① 共通の設定：名前の先頭とタグ

```ts
const project = 'ec2-web-hosting';
Tags.of(this).add('Project', project);
```

スタックの中のすべてのリソースに、`Project=ec2-web-hosting` のタグが付きます。コンソール編で手で付けたタグと同じです。

### ② VPC：教材用の最小の VPC

```ts
const vpc = new ec2.Vpc(this, 'Vpc', {
  ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
  availabilityZones: [props.availabilityZone], // AZ は 1 つだけ
  natGateways: 0,
  subnetConfiguration: [
    { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
  ],
  restrictDefaultSecurityGroup: false,
});
```

- `SubnetType.PUBLIC` にすると、CDK が **インターネットゲートウェイ** と、そこへ向かう **ルート**（`0.0.0.0/0 → IGW`）を自動で作ります。これがあるから「パブリック」サブネットです。
- `natGateways: 0` で、時間課金の NAT ゲートウェイを作りません。
- AZ は `cdk.json` の `availabilityZone`（既定 `ap-northeast-1a`）で **名前を指定** しています。AZ の一覧を AWS に問い合わせないので、認証情報なしで synth できます。

### ③ セキュリティグループ：80 番だけ

```ts
const webSg = new ec2.SecurityGroup(this, 'WebSg', { vpc, allowAllOutbound: true, ... });
webSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from anywhere');
```

03 章の `komugido-web-sg` と同じです。戻りの通信のルールを書いていないのは、**SG がステートフル** だからです（04 章）。

### ④ IAM ロール：Session Manager 用

```ts
const role = new iam.Role(this, 'InstanceRole', {
  assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
  managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
});
```

`assumedBy` が **信頼ポリシー**（EC2 が引き受ける）、`managedPolicies` が **許可ポリシー** です。03 章で、コンソールの「ユースケース：EC2」と「AmazonSSMManagedInstanceCore」を選んだのと同じ意味です。インスタンスプロファイルは、⑥ で CDK が自動で作ります。

### ⑤ user data：コンソール編と同じファイル

```ts
const script = fs.readFileSync(path.join(__dirname, '..', '..', 'web', 'user-data.sh'), 'utf8');
const userData = ec2.UserData.custom(script);
```

05 章で貼り付けた [`web/user-data.sh`](../web/user-data.sh) を、そのまま読み込んでいます。**1 つのファイルを、コンソールでも CDK でも使う** ので、ページの中身がずれません。

### ⑥ EC2 インスタンス

```ts
const instance = new ec2.Instance(this, 'WebServer', {
  vpc,
  vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
  instanceType: new ec2.InstanceType(props.instanceType), // t3.micro
  machineImage: ec2.MachineImage.latestAmazonLinux2023(),
  securityGroup: webSg,
  role,
  userData,
  userDataCausesReplacement: true,
  requireImdsv2: true,
  blockDevices: [{ deviceName: '/dev/xvda',
    volume: ec2.BlockDeviceVolume.ebs(8, { volumeType: ec2.EbsDeviceVolumeType.GP3, encrypted: true, deleteOnTermination: true }) }],
});
```

| コード | コンソールの起動の画面 |
|---|---|
| `machineImage: latestAmazonLinux2023()` | AMI：Amazon Linux 2023（x86）。**最新の AMI の ID を、デプロイのときに SSM パラメータ**（`/aws/service/ami-amazon-linux-latest/…`）から読む |
| `instanceType` | インスタンスタイプ：t3.micro |
| （`keyPair` を書かない） | キーペアなしで続行 |
| `vpcSubnets: PUBLIC` | パブリックサブネット・パブリック IP の自動割り当て |
| `securityGroup` | 既存のセキュリティグループを選択 |
| `role` | IAM インスタンスプロフィール |
| `requireImdsv2: true` | メタデータのバージョン：V2 のみ |
| `blockDevices` | ストレージ：gp3・8 GiB・暗号化・終了時に削除 |
| `userData` | ユーザーデータ |

`userDataCausesReplacement: true` に注目してください。**user data は初回の起動でしか動かない** ので、user-data.sh を書き換えてデプロイしても、いまのインスタンスでは何も起きません。この設定にすると、user data が変わったときに CDK が **インスタンスを新しく作り直します**（作り直すと、パブリック IP も変わります）。

### ⑦ Elastic IP（任意）

```ts
if (props.useElasticIp) {
  const eip = new ec2.CfnEIP(this, 'WebEip', { domain: 'vpc', instanceId: instance.instanceId });
}
```

`cdk.json` の `useElasticIp` が `true` のときだけ作ります。既定は `false` です（自動のパブリック IP だけ）。`CfnEIP` のように **`Cfn` で始まるクラス** は、CloudFormation のリソースをそのまま書く **L1** のクラスです（`ec2.Instance` などの使いやすいクラスは **L2**）。

### ⑧ CloudWatch アラーム（任意）

05 章で作った `komugido-cpu-high` と同じ条件（5 分平均が 70% 以上）のアラームです。通知先は付けていません。

### ⑨ 出力

デプロイが終わると、**ブラウザで開く URL**・**インスタンス ID**・**Session Manager でつなぐコマンド** が表示されます。

## 5. synth で CloudFormation のテンプレートを見る

```bash
npx cdk synth
```

画面に、CDK が作った CloudFormation のテンプレート（YAML）が表示されます。次のものを探してみましょう。

- `AWS::EC2::VPC`・`AWS::EC2::Subnet`・`AWS::EC2::InternetGateway`・`AWS::EC2::Route`（`0.0.0.0/0`）
- `AWS::EC2::SecurityGroup` の `SecurityGroupIngress`（80 番だけ）
- `AWS::IAM::Role` と `AWS::IAM::InstanceProfile`
- `AWS::EC2::Instance` と、`MetadataOptions: HttpTokens: required` を持つ `AWS::EC2::LaunchTemplate`（IMDSv2 の設定のために CDK が作る）
- `Parameters` の `/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-6.1-x86_64`（AMI の ID を読む場所）

> [!NOTE]
> `cdk synth` は、**AWS の認証情報なしでも動きます**（`fromLookup` を使っていないため）。AMI の ID も、synth のときではなく、デプロイのときに CloudFormation が SSM パラメータから読みます。

## 6. デプロイする

```bash
npx cdk deploy
```

IAM のロールやセキュリティグループを作ることの確認（`Do you wish to deploy these changes (y/n)?`）が表示されたら、内容を見て `y` を入力します。**3〜5 分** ほどで終わり、次のように出力されます。

```text
 ✅  Ec2WebHostingStack

Outputs:
Ec2WebHostingStack.InstanceId = i-0def…
Ec2WebHostingStack.SessionManagerCommand = aws ssm start-session --target i-0def…
Ec2WebHostingStack.WebsiteUrl = http://198.51.100.20/
```

1. `WebsiteUrl` をブラウザで開き、こむぎ堂のページが表示されることを確かめます（user data の実行のため、1〜2 分待つことがあります）。ページの下の「返したサーバー」は、**CDK が作ったインスタンスの ID** です。
2. EC2 の **インスタンス** に `ec2-web-hosting-cdk` があり、**VPC** に `ec2-web-hosting-vpc` があることを確かめます。
3. コンソールの **CloudFormation** → **スタック** → `Ec2WebHostingStack` → **リソース** タブで、作られたものの一覧を見ます。
4. EC2 の画面から、`ec2-web-hosting-cdk` に **Session Manager** でつなげることも確かめます。

> [!TIP]
> Elastic IP も付けて試したいときは、`npx cdk deploy -c useElasticIp=true` とします。Elastic IP の課金に注意してください（08 章で `cdk destroy` すると一緒に解放されます）。

## 7. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編（03〜06 章） | CDK（`ec2-web-hosting-stack.ts`） | 違い |
|---|---|---|
| デフォルト VPC（使っただけ） | ② `ec2.Vpc`（`ec2-web-hosting-vpc`） | CDK は最小の VPC を **自分で作る**。`fromLookup` は使わない |
| `komugido-web-sg`（HTTP 80） | ③ `ec2.SecurityGroup`（`ec2-web-hosting-web-sg`） | 同じルール |
| `komugido-ec2-ssm-role` | ④ `iam.Role`（`ec2-web-hosting-ec2-ssm-role`） | 同じポリシー。インスタンスプロファイルは CDK が作る |
| ユーザーデータの欄に貼り付け | ⑤ `UserData.custom(web/user-data.sh)` | 同じファイル。書き換えるとインスタンスを作り直す |
| `komugido-web-2`（起動の画面） | ⑥ `ec2.Instance`（`ec2-web-hosting-cdk`） | 同じ設定。AMI はデプロイ時に最新を読む |
| `komugido-eip` | ⑦ `ec2.CfnEIP`（`useElasticIp=true` のとき） | 既定では作らない |
| `komugido-cpu-high` | ⑧ `cloudwatch.Alarm`（`ec2-web-hosting-cpu-high`） | 同じ条件 |
| `komugido-web-1`（手作業）、スナップショット・AMI・`komugido-web-copy` | （作らない） | 手作業の体験・複製の体験はコンソール編だけ |

> [!NOTE]
> 本番で「同じサーバーを何台も」作るときは、06 章の AMI か、この章の user data を **起動テンプレート** にまとめて、**Auto Scaling グループ** で台数を管理します（入門編「[ALB と Auto Scaling で落ちない Web サイトにしよう](../../alb-autoscaling/README.md)」）。

---

## ✅ チェックリスト

- [ ] IaC のよいところを 2 つ以上言える
- [ ] デフォルト VPC と、CDK で作った最小の VPC の違い（CIDR・サブネットの数・消え方）を説明できる
- [ ] `fromLookup` を使わない理由を説明できる
- [ ] コードの ①〜⑨ と、コンソールの操作の対応がわかる
- [ ] `npx cdk deploy` が成功し、`WebsiteUrl` でこむぎ堂のページが表示された

## 💡 考えてみよう

- CDK でデプロイしたあと、コンソールで `ec2-web-hosting-web-sg` に **22 番のルールを手で足した** ら、どうなるでしょうか。次に `cdk deploy` したときは？
- `userDataCausesReplacement: true` にしないで user-data.sh を書き換え、`cdk deploy` すると、何が起きるでしょうか。

<details>
<summary>解答例</summary>

- コンソールでの変更はすぐに効き、**22 番が開いてしまいます**。CDK（CloudFormation）が知らない変更なので、**ドリフト**（コードと実際の食い違い）と呼ばれます。次に `cdk deploy` しても、CloudFormation は「SG のルールが変わった」と判断しないことが多く、手で足したルールが **残ったまま** になることがあります（リソースの種類によって違います）。CloudFormation の **ドリフトの検出** で見つけられます。IaC にしたら、**変更はコードで行う** のが原則です。
- CloudFormation は **インスタンスの user data を更新** します（インスタンスを止めて書き換えることがあります）。しかし、**user data は初回の起動でしか実行されない** ので、ページは **変わりません**。「デプロイは成功したのに反映されない」という分かりにくい状態になるので、この教材では作り直す設定にしています。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation**（と、その上の CDK）は IaC。**同じ環境を何度でも・別のリージョンにも** 作れる。**ドリフトの検出** で手作業の変更を見つけられる。
- **デフォルト VPC** は各リージョンにあり、全 AZ にパブリックサブネット（`/20`）と IGW がある。本番では、**自分で設計した VPC** を使うのが一般的。
- **パブリックサブネット** ＝ ルートテーブルに **`0.0.0.0/0 → インターネットゲートウェイ`** があるサブネット。プライベートサブネットから外に出るには **NAT ゲートウェイ**（時間課金）。
- 最新の AMI の ID は、**SSM パブリックパラメータ**（`/aws/service/ami-amazon-linux-latest/…`）から取得できる。AMI の ID は **リージョンごとに違う** ので、ID を直接書かないのがよい。
- 同じ設定のインスタンスをくり返し起動するなら **起動テンプレート**（Launch Template）。Auto Scaling でも使う。

[← 06 止める・消す・複製する](06-stop-snapshot-ami.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

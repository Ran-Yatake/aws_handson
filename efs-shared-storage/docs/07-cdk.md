# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 EFS を使いこなし、S3 と比べよう](06-efs-options-s3.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- `infra/` の CDK のコード ①〜⑪ を読み、コンソールで作ったものとの **対応** がわかる
- **EFS の `RemovalPolicy.DESTROY`**・**user data での自動マウント**・**EBS の AZ の指定** がコードでどう書かれるかを説明できる
- CDK でスタックをデプロイし、2 台のサーバーで **最初から EFS が共有されている** ことを確かめた

---

## 1. CDK とは（おさらい）

**AWS CDK（Cloud Development Kit）** は、AWS の構成を **プログラム（TypeScript）** で書く道具です。`cdk synth` で **CloudFormation のテンプレート** に変換され、`cdk deploy` で CloudFormation がその通りにリソースを作ります。CDK のはじめの一歩（IaC のよいところ・`fromLookup` を使わない理由など）は、入門編「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/07-cdk.md)」の 07 章を見てください。

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

| | コンソール編（03〜06 章） | CDK 版（この章） |
|---|---|---|
| VPC | デフォルト VPC の 1a・1c | **自分で作る** 2 つの AZ の VPC（`10.0.0.0/16`・パブリックサブネット × 2・NAT なし） |
| EFS のマウント | Session Manager で手で `mount`・`/etc/fstab` | **user data** で、起動のときに自動で |
| EBS | 手で作成・アタッチ・`mkfs`・`mount`、スナップショット | 1 台目に **1 GiB の追加ボリューム** を付け、user data でフォーマットして `/data` に |
| 名前 | `kamome-*` | `efs-shared-storage-*` |

## 2. 準備

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| AWS CLI | v2（02 章で設定済み） | `aws sts get-caller-identity` |

```bash
cd efs-shared-storage/infra
npm install
npx cdk bootstrap
```

**ブートストラップ**（CDK がデプロイに使う S3 バケットや IAM ロールを、アカウントとリージョンに 1 回だけ作る作業）は、ほかの教材ですでに済んでいれば、もう一度実行しても問題ありません。

## 3. コードを読む

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（リージョン・2 つの AZ・インスタンスタイプ・EBS を足すか・アクセスポイントを作るか） |
| `infra/bin/app.ts` | 設定を読み、スタック `EfsSharedStorageStack` を作る |
| `infra/lib/efs-shared-storage-stack.ts` | 本体。①〜⑪ の番号のコメントがある |

`infra/lib/efs-shared-storage-stack.ts` を開き、番号ごとに読んでいきましょう。

### ① 共通の設定

`Tags.of(this).add('Project', project)` で、スタックの中のすべてのリソースに `Project=efs-shared-storage` のタグが付きます。

### ② VPC：2 つの AZ にパブリックサブネット

```ts
const vpc = new ec2.Vpc(this, 'Vpc', {
  ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
  availabilityZones: props.availabilityZones, // ["ap-northeast-1a", "ap-northeast-1c"]
  natGateways: 0,
  subnetConfiguration: [{ name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
  enableDnsHostnames: true,
  enableDnsSupport: true,
});
```

- AZ を `cdk.json` で **名前で指定** しているので、AWS に問い合わせずに（認証情報なしで）synth できます。
- **DNS の 2 つの設定** は、EFS のマウント（`fs-xxxx.efs.ap-northeast-1.amazonaws.com` の名前を引く）に必要です（既定でも有効ですが、大事なので明示しています）。

### ③ セキュリティグループ：EC2 用と EFS 用

```ts
const ec2Sg = new ec2.SecurityGroup(this, 'Ec2Sg', { vpc, allowAllOutbound: true, ... });
// ★ インバウンドのルールは 1 つもない

const efsSg = new ec2.SecurityGroup(this, 'EfsSg', { vpc, allowAllOutbound: false, ... });
efsSg.addIngressRule(ec2Sg, ec2.Port.tcp(2049), 'NFS from editorial servers');
```

`addIngressRule` の 1 つ目に **IP アドレスではなく `ec2Sg`（SG そのもの）** を渡しています。05 章で、ソースに `kamome-ec2-sg` を選んだのと同じです。EFS 用の SG は、外へ出ていく通信が要らないので `allowAllOutbound: false` にしています。

### ④ EFS ファイルシステム

```ts
const fileSystem = new efs.FileSystem(this, 'DraftsFs', {
  vpc,
  vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC }, // 各 AZ にマウントターゲット
  securityGroup: efsSg,
  encrypted: true,
  performanceMode: efs.PerformanceMode.GENERAL_PURPOSE,
  throughputMode: efs.ThroughputMode.ELASTIC,
  lifecyclePolicy: efs.LifecyclePolicy.AFTER_30_DAYS,
  outOfInfrequentAccessPolicy: efs.OutOfInfrequentAccessPolicy.AFTER_1_ACCESS,
  enableAutomaticBackups: false,
  allowAnonymousAccess: true,
  removalPolicy: RemovalPolicy.DESTROY,
});
```

| コード | 05 章のコンソールの設定 |
|---|---|
| `vpcSubnets`・`securityGroup` | マウントターゲット：1a・1c、SG は `kamome-efs-sg` |
| `encrypted: true` | 保管中のデータの暗号化 |
| `throughputMode: ELASTIC`・`performanceMode: GENERAL_PURPOSE` | スループットモード Elastic・パフォーマンスモード 汎用 |
| `lifecyclePolicy`・`outOfInfrequentAccessPolicy` | IA への移行 30 日・標準への移行は最初のアクセス時 |
| `enableAutomaticBackups: false` | 自動バックアップ：オフ |
| `allowAnonymousAccess: true` | ファイルシステムポリシー：なし（IAM でマウントを制限しない） |

**`removalPolicy: RemovalPolicy.DESTROY`** に注目してください。CDK の EFS は、既定では **`cdk destroy` してもファイルシステムを残す**（RETAIN）設定です。**大事なファイルが消えないように** するためです。この教材は学習用なので、**中身ごと消える DESTROY** にしています。

> [!WARNING]
> **`RemovalPolicy.DESTROY` と `allowAnonymousAccess: true` は学習用の簡略化** です。本番では、ファイルシステムは **RETAIN** にし、**自動バックアップをオン**、**ファイルシステムポリシーで IAM の認可と TLS を必須** にすることを検討します（09 章の発展課題）。

### ⑤ アクセスポイント（任意）

`fileSystem.addAccessPoint()` で、06 章の `kamome-desk-ap` と同じ `/desk`・UID 1000 の入口を作ります。`cdk.json` の `createAccessPoint` が `true` のときだけ作ります。

### ⑥ S3 バケット

```ts
const bucket = new s3.Bucket(this, 'DraftsBucket', {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
  removalPolicy: RemovalPolicy.DESTROY,
  autoDeleteObjects: true,
});
```

- `bucketName` を書いていないので、CDK が **重ならない名前を自動で** 付けます（出力の `BucketName` で確かめます）。
- `enforceSSL: true` は、**HTTPS 以外のアクセスを拒否する** バケットポリシーを足します。
- `autoDeleteObjects: true` は、`cdk destroy` のときに **中身を消してからバケットを消す** ための設定です（S3 は、中身があるバケットを消せないため）。CDK が **補助の Lambda** を作って中身を消します。

### ⑦ IAM ロール

```ts
const role = new iam.Role(this, 'InstanceRole', {
  assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
  managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
});
bucket.grantReadWrite(role);
```

`bucket.grantReadWrite(role)` の **1 行** で、03 章で JSON を書いたインラインポリシー（バケットへの `ListBucket`・オブジェクトへの `GetObject`・`PutObject` など）と同じ意味の権限が、**このバケットだけ** に対して作られます。

### ⑧ user data：EFS を自動でマウントする

```ts
ud.addCommands(
  'dnf install -y amazon-efs-utils',
  'mkdir -p /mnt/efs',
  `echo "${fileSystem.fileSystemId}:/ /mnt/efs efs _netdev,noresvport,tls 0 0" >> /etc/fstab`,
  'for i in $(seq 1 30); do mount -a -t efs && mountpoint -q /mnt/efs && break; sleep 10; done',
  ...
);
```

05 章で手で打ったコマンドと **ほとんど同じ** です。

- `${fileSystem.fileSystemId}` は、synth の時点ではまだ決まっていない値（**トークン**）です。CloudFormation が、EFS を作ったあとに本当の ID（`fs-…`）に置き換えます。
- `mount -a` を **最大 30 回（約 5 分）くり返す** のは、マウントターゲットの名前が引けるようになるまで、少し時間がかかることがあるからです。
- 1 台目（`withEbs: true`）では、追加の EBS を探して **まだフォーマットされていなければ** `mkfs -t xfs` し、**UUID と `nofail`** で `/etc/fstab` に書いて `/data` にマウントします（04 章の TIP の内容）。

### ⑨ EC2 インスタンス × 2

```ts
const instance = new ec2.Instance(this, id, {
  vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC, availabilityZones: [az] },
  machineImage: ec2.MachineImage.latestAmazonLinux2023(),
  securityGroup: ec2Sg,
  role,
  userData: makeUserData(withEbs),
  requireImdsv2: true,
  ...
});
instance.node.addDependency(fileSystem.mountTargetsAvailable);
```

- `availabilityZones: [az]` で、**1 台目は 1a、2 台目は 1c** のサブネットに置きます（03 章でサブネットを選んだのと同じ）。
- `addDependency(fileSystem.mountTargetsAvailable)` は、「**マウントターゲットができてから、インスタンスを作る**」という順番の指定です。先にインスタンスが起動すると、user data のマウントが失敗しやすいからです（05 章で「使用可能になるまで待つ」としたのと同じ）。

### ⑩ EBS の追加ボリューム

```ts
const volume = new ec2.Volume(this, 'DataVolume', {
  availabilityZone: azA, // ★ instanceA と同じ AZ
  size: Size.gibibytes(1),
  volumeType: ec2.EbsDeviceVolumeType.GP3,
  encrypted: true,
  removalPolicy: RemovalPolicy.DESTROY,
});
new ec2.CfnVolumeAttachment(this, 'DataVolumeAttachment', {
  instanceId: instanceA.instanceId, volumeId: volume.volumeId, device: '/dev/sdf',
});
```

`ec2.Volume` では **`availabilityZone` が必須** です。EBS が **AZ のリソース** だからです。ためしに `availabilityZone: azC` に変えてデプロイすると、アタッチのところで **ZoneMismatch** のエラーになり、デプロイが失敗します（04 章で CLI で見たのと同じ）。アタッチには L2 のクラスがないので、**L1**（`Cfn` で始まる、CloudFormation のリソースをそのまま書くクラス）を使っています。

### ⑪ 出力

`FileSystemId`・`BucketName`・2 台への **Session Manager のコマンド**・**アクセスポイントでマウントするコマンド** を出力します。

## 4. synth で CloudFormation のテンプレートを見る

```bash
npx cdk synth
```

次のものを探してみましょう。

- `AWS::EFS::FileSystem`：`ThroughputMode: elastic`、`LifecyclePolicies`（`TransitionToIA: AFTER_30_DAYS`）、そして **`DeletionPolicy: Delete`**（`RemovalPolicy.DESTROY` の結果）
- `AWS::EFS::MountTarget` が **2 つ**（サブネットが違う）
- `AWS::EC2::SecurityGroupIngress`：`FromPort: 2049`・`SourceSecurityGroupId`（EC2 の SG）
- `AWS::EC2::Volume`：`AvailabilityZone: ap-northeast-1a` と、`AWS::EC2::VolumeAttachment`
- `AWS::EC2::Instance` が 2 つ。`DependsOn` に `MountTarget` が入っている

> [!NOTE]
> `cdk synth` は、**AWS の認証情報なしでも動きます**（`fromLookup` を使っていないため）。AMI の ID も、デプロイのときに CloudFormation が SSM パラメータから読みます。

## 5. デプロイして確かめる

> [!WARNING]
> デプロイすると、**EC2 が 2 台・パブリック IPv4 アドレスが 2 個** 増えます。コンソール編のものと合わせて 4 台になるので、確かめ終わったら **08 章で `cdk destroy`** してください。

```bash
npx cdk deploy
```

IAM やセキュリティグループの変更の確認（`Do you wish to deploy these changes (y/n)?`）が表示されたら、内容を見て `y` を入力します。**5〜10 分** ほどで終わり、次のように出力されます。

```text
 ✅  EfsSharedStorageStack

Outputs:
EfsSharedStorageStack.AccessPointMountCommand = sudo mount -t efs -o tls,accesspoint=fsap-0abc… fs-0def…:/ /mnt/desk
EfsSharedStorageStack.BucketName = efssharedstoragestack-draftsbucket…
EfsSharedStorageStack.ConnectServerA = aws ssm start-session --target i-0aaa…
EfsSharedStorageStack.ConnectServerC = aws ssm start-session --target i-0ccc…
EfsSharedStorageStack.FileSystemId = fs-0def…
```

1. EC2 の **インスタンス** で、`efs-shared-storage-ec2-a`（1a）・`efs-shared-storage-ec2-c`（1c）に **Session Manager** でつなぎます（起動から 2〜3 分は user data が動いています）。
2. **両方** で次を実行し、**手で何もしていないのに** EFS がマウントされていることを確かめます。

   ```bash
   $ df -hT /mnt/efs /data
   $ tail -n 2 /etc/fstab
   ```

   `/data`（EBS）は **ec2-a だけ** にあります。

3. ec2-a で `echo "CDK 版からこんにちは" > /mnt/efs/drafts/hello-cdk.txt`、ec2-c で `cat /mnt/efs/drafts/hello-cdk.txt` を実行し、共有されていることを確かめます。
4. ec2-c で `aws s3 cp /mnt/efs/drafts/hello-cdk.txt s3://<BucketName>/drafts/` を実行し、S3 にも置けることを確かめます。
5. うまくマウントされていないときは、`sudo cat /var/log/cloud-init-output.log` で user data の記録を見ます。

## 6. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編（03〜06 章） | CDK（`efs-shared-storage-stack.ts`） | 違い |
|---|---|---|
| デフォルト VPC の 1a・1c | ② `ec2.Vpc`（`efs-shared-storage-vpc`） | CDK は 2 つの AZ の VPC を **自分で作る** |
| `kamome-ec2-sg`（インバウンドなし） | ③ `ec2Sg`（`efs-shared-storage-ec2-sg`） | 同じ |
| `kamome-efs-sg`（2049・ソースは EC2 の SG） | ③ `efsSg`（`efs-shared-storage-efs-sg`） | CDK はアウトバウンドも空にしている |
| `kamome-drafts-efs` | ④ `efs.FileSystem`（`efs-shared-storage-drafts`） | 同じ設定。**DESTROY** で `cdk destroy` のときに消える |
| `kamome-desk-ap` | ⑤ `addAccessPoint`（`efs-shared-storage-desk-ap`） | 同じ（`createAccessPoint=true` のとき） |
| `kamome-drafts-<アカウント ID>` | ⑥ `s3.Bucket`（名前は自動） | `autoDeleteObjects` で中身ごと消える |
| `kamome-ec2-role` ＋ インラインポリシー | ⑦ `iam.Role` ＋ `bucket.grantReadWrite` | JSON を書かずに 1 行で |
| 05 章の `mount`・`/etc/fstab`（手作業） | ⑧ user data | 起動のときに自動 |
| `kamome-ec2-a`・`kamome-ec2-c` | ⑨ `ec2.Instance` × 2 | マウントターゲットの完成を待ってから作る |
| `kamome-ebs-a`（手で `mkfs`） | ⑩ `ec2.Volume` ＋ `CfnVolumeAttachment` | user data でフォーマット・`nofail` で fstab |
| `kamome-ebs-a-snap`・`kamome-ebs-c` | （作らない） | スナップショットで別の AZ にコピーする体験はコンソール編だけ |

---

## ✅ チェックリスト

- [ ] コードの ①〜⑪ と、コンソールの操作の対応がわかる
- [ ] EFS の `RemovalPolicy.DESTROY` が何のためか、本番ではどうするかを言える
- [ ] `addIngressRule(ec2Sg, Port.tcp(2049))` が「SG を参照するルール」であることを説明できる
- [ ] `ec2.Volume` で AZ が必須な理由を説明できる
- [ ] `npx cdk deploy` が成功し、2 台で `/mnt/efs` が **自動で** マウントされていた

## 💡 考えてみよう

- `removalPolicy` を書かずに（既定の RETAIN のまま）デプロイし、`cdk destroy` したら、EFS はどうなるでしょうか。
- user data に `/etc/fstab` を書かずに `mount` だけしていたら、サーバーを再起動したときにどうなるでしょうか。

<details>
<summary>解答例</summary>

- スタックは消えますが、**EFS のファイルシステムは残ります**（CloudFormation の管理からは外れる）。中身のデータは守られますが、**保存の料金はかかり続け**、コンソールから手で削除する必要があります。大事なデータを持つリソース（EFS・RDS・S3 など）は、本番では RETAIN にして **うっかり消さない** ようにするのが一般的です。
- 再起動すると **EFS がマウントされず**、`/mnt/efs` はただの空のフォルダになります。アプリがそこにファイルを書くと、**EFS ではなくルートの EBS** に書いてしまい、もう 1 台からは見えない、という分かりにくい事故になります。user data は初回の起動でしか動かないので、`/etc/fstab` に書いておくことが大切です。

</details>

## 📝 SAA 試験のポイント

- CloudFormation の **DeletionPolicy**（CDK の RemovalPolicy）：**Retain**（残す）・**Delete**（消す）・**Snapshot**（スナップショットを取ってから消す。EBS ボリューム・RDS など）。データを持つリソースは Retain や Snapshot で守る。
- EFS を **起動時に自動でマウント** するには、**user data**（初回）＋ **/etc/fstab**（毎回）。起動テンプレートと Auto Scaling で台数が増えても、同じ EFS を自動で共有できる。
- **SG の参照**（ソースに SG ID）は、台数や IP アドレスが変わる構成（Auto Scaling など）で特に便利。
- EBS は **AZ を指定して作る**。Auto Scaling で複数の AZ にサーバーを増やす構成では、**サーバーごとの EBS にデータを置かず、EFS・S3・RDS などの共有の置き場所** に置く（ステートレスにする）。

[← 06 EFS を使いこなし、S3 と比べよう](06-efs-options-s3.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

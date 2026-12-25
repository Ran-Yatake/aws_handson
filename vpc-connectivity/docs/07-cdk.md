# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 PrivateLink と選び方](06-privatelink.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- `infra/` の CDK のコード ①〜⑨ を読み、コンソールで作ったものとの **対応** がわかる
- **`mode`** という設定 1 つで、ピアリング・Transit Gateway・PrivateLink を切り替えられることを確かめた
- `cdk synth` で、つなぎ方ごとのテンプレートの違いを見た
- （任意）CDK でデプロイし、`reach` の結果が同じになることを確かめた

---

> [!WARNING]
> デプロイすると、`mode` に応じて課金されます（執筆時点・概算）：`peering` **1 時間 約 9 円** ／ `privatelink` **約 15 円** ／ `tgw` **約 54 円**。**`tgw` は放置すると 1 日 約 1,300 円** です。試し終わったら、すぐに `npx cdk destroy` を実行してください。**4 の synth まで** なら、費用はかかりません。

## 1. CDK と `mode`

**AWS CDK** は、AWS の構成を **プログラム** で書く道具です（はじめての人は、[VPC とネットワークの基本 07 章](../../vpc-network-basics/docs/07-cdk.md) も見てください）。

03〜06 章では、つなぎ方を変えるたびに、ルートや SG を何か所も直しました。CDK なら、**どれを作るかを設定で選ぶ** ように書けます。

| 設定（context） | 既定 | 意味 |
|---|---|---|
| `mode` | **`peering`** | つなぎ方：`peering`（いちばん安い） / `tgw` / `privatelink` |
| `fullMesh` | `false` | `mode=peering` のとき、本社 ⇔ 店舗の 3 本目も作るか |
| `isolateStores` | `true` | `mode=tgw` のとき、店舗どうしを分離するか |
| `availabilityZone` | `ap-northeast-1a` | サブネットを置く AZ |

`fullMesh` は `tgw`・`privatelink` では、`isolateStores` は `peering`・`privatelink` では、使われません（指定しても結果は変わりません）。

## 2. 準備

> [!IMPORTANT]
> デプロイする人は、先に [08 章の 2](08-cleanup.md#2-コンソールで作ったものを削除するこの順番で) で、**コンソールで作った VPC を削除** してください。VPC は 1 リージョンに 5 つまで（既定）なので、コンソール編の 3 つと CDK 版の 3〜4 つは、同時に置けません。

Node.js 22 以上を入れ、`infra` フォルダで実行します。

```bash
cd vpc-connectivity/infra
npm install
```

デプロイする人だけ、ブートストラップ（アカウントとリージョンに 1 回だけ）をします。

```bash
npx cdk bootstrap
```

## 3. コードを読む

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（`mode` など） |
| `infra/bin/app.ts` | 設定を読む。`mode` のつづりを間違えると、ここでエラーにする |
| `infra/lib/site.ts` | **1 つの拠点**（VPC + サブネット + SG + EC2）の作り方 |
| `infra/lib/vpc-connectivity-stack.ts` | 本体。①〜⑨ の番号のコメントがある |
| `userdata/site.sh` | コンソール編で貼り付けたのと **同じファイル** |

### ① 共通の設定

```ts
const project = 'vpc-connectivity';
Tags.of(this).add('Project', project);
const allSites = '10.0.0.0/8'; // すべての拠点を含む大きな範囲
```

名前の先頭は `vpc-connectivity-` です。すべてのリソースに `Project` タグが付きます。

### ② IAM ロール

`AmazonSSMManagedInstanceCore` だけを付けた、EC2 用のロールです。03 章の `akatsuki-ec2-role` と同じです。

### ③ 3 つの拠点

```ts
const hq = newSite('Hq', 'hq', '10.10.0.0/16', '10.10.0.10');
const store = newSite('Store', 'store', '10.20.0.0/16', '10.20.0.10');
const shared = newSite('Shared', 'shared', '10.30.0.0/16', '10.30.0.10');
```

03 章で 3 回くり返した作業が、**3 行** になりました。中身は `site.ts` の `Site` という部品（**コンストラクト**）にまとめてあります。

```ts
this.vpc = new ec2.Vpc(this, 'Vpc', {
  ipAddresses: ec2.IpAddresses.cidr(props.cidr),
  availabilityZones: [props.availabilityZone],
  natGateways: 0,
  subnetConfiguration: [{ name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
  ...
});
```

EC2 は `privateIpAddress` で IP を固定し、`httpTokens: REQUIRED` で IMDSv2 を必須にしています。

### ④ SG のルール

本社・店舗は 10.0.0.0/8 から 8080 番を許可。共有サービスは、相手の CIDR を **1 つずつ** 許可し、管理画面の 9090 番は本社だけです。`mode=privatelink` のときは、CIDR の許可を作りません（NLB からだけ受け取るため）。

### ⑤ VPC ピアリング（`mode=peering`）

```ts
const peer = (id: string, name: string, a: Site, b: Site) => {
  const pcx = new ec2.CfnVPCPeeringConnection(this, id, { vpcId: a.vpc.vpcId, peerVpcId: b.vpc.vpcId, ... });
  a.routeToPeering(`${id}Go`, b.cidr, pcx);     // 行き
  b.routeToPeering(`${id}Return`, a.cidr, pcx); // 帰り
};
peer('PcxHqShared', 'pcx-hq-shared', hq, shared);
peer('PcxStoreShared', 'pcx-store-shared', store, shared);
if (fullMesh) peer('PcxHqStore', 'pcx-hq-store', hq, store);
```

**接続と、行き・帰りのルートを 1 組** にした関数を作っています。こうすると、「帰りのルートを忘れた」という失敗が起きません。同じアカウント・同じリージョンなので、承諾は CloudFormation が自動で行います。

### ⑥ 2 号店（`mode=tgw`）

Transit Gateway のときだけ、4 つ目の拠点を作ります。

### ⑦ Transit Gateway（`mode=tgw`）

```ts
const tgw = new ec2.CfnTransitGateway(this, 'Tgw', {
  defaultRouteTableAssociation: 'disable',
  defaultRouteTablePropagation: 'disable',
  ...
});
...
commonAtt.forEach((a) => associate(commonRt, a));                              // 関連付け
storeAtt.forEach((a) => associate(storeRt, a));
[...commonAtt, ...storeAtt].forEach((a) => propagate('Common', commonRt, a)); // 伝播
commonAtt.forEach((a) => propagate('Store', storeRt, a));
if (!isolateStores) storeAtt.forEach((a) => propagate('Store', storeRt, a));
```

05 章の 5 と 7 が、そのままコードになっています。**店舗を分離するかどうか** は、最後の 1 行（店舗の表に、店舗を載せるか）だけで決まります。

VPC 側のルート（10.0.0.0/8 → TGW）には、`route.addResourceDependency(attachment)` を付けています。アタッチメントができる前にルートを作ると、エラーになるからです。コンソールでは、人が「Available になるまで待つ」ことで順番を守っていました。

### ⑧ PrivateLink（`mode=privatelink`）

```ts
const service = new ec2.VpcEndpointService(this, 'StockService', {
  vpcEndpointServiceLoadBalancers: [nlb],
  acceptanceRequired: false,
  allowedPrincipals: [new iam.ArnPrincipal(`arn:${this.partition}:iam::${this.account}:root`)],
});
const endpoint = new ec2.InterfaceVpcEndpoint(this, 'StockEndpoint', {
  vpc: store.vpc,
  service: new ec2.InterfaceVpcEndpointService(service.vpcEndpointServiceName, 80),
  ...
});
```

コンソール編と違うのは、`acceptanceRequired: false` です。人が承諾するのを待たずに、自動でつながるようにしています。取引先に公開するときは `true` にします。**VPC のルートを足すコードが、どこにもない** ことにも注目してください。

### ⑨ 出力

`mode` と、Session Manager で使うインスタンス ID などを表示します。

## 4. synth で違いを見る

`cdk synth` は、AWS に接続せずに、CloudFormation のテンプレートを作ります。**認証情報も費用もいりません**。3 つのつなぎ方を比べましょう（コマンドは PowerShell と bash で同じです）。

```bash
npx cdk synth
npx cdk synth -c mode=peering -c fullMesh=true
npx cdk synth -c mode=tgw
npx cdk synth -c mode=tgw -c isolateStores=false
npx cdk synth -c mode=privatelink
```

| リソースの種類 | `peering` | `tgw` | `privatelink` |
|---|---|---|---|
| `AWS::EC2::VPC`・`AWS::EC2::Instance` | 3 | **4** | 3 |
| `AWS::EC2::VPCPeeringConnection` | **2**（`fullMesh` で 3） | 0 | 0 |
| `AWS::EC2::TransitGatewayVpcAttachment` | 0 | **4** | 0 |
| `AWS::EC2::TransitGatewayRouteTablePropagation` | 0 | **6**（分離しないと 8） | 0 |
| `AWS::ElasticLoadBalancingV2::LoadBalancer`・`AWS::EC2::VPCEndpoint` | 0 | 0 | **1 ずつ** |
| `AWS::EC2::Route`（0.0.0.0/0 の分も含む） | 7（`fullMesh` で 9） | 8 | **3**（0.0.0.0/0 だけ） |

`privatelink` のルートが、インターネットゲートウェイへの 3 本だけなのが、はっきり見えます。`-c mode=vpn` のように間違った値を入れると、エラーで止まることも試してみましょう。

> [!NOTE]
> 表示の量が多いときは、`-q` を付けると画面には出ず、`cdk.out/VpcConnectivityStack.template.json` に書き出されます。

## 5. （任意）デプロイして確かめる

まず、いちばん安い `peering` です。

```bash
npx cdk deploy
```

IAM などの変更の確認が出たら `y` を入力します。数分で終わり、`HqInstanceId` などが表示されます。EC2 のコンソールで `vpc-connectivity-hq-ec2` に **Session Manager** で入り、`reach` を実行します。

| `mode` | どこで試すか | 期待する結果 |
|---|---|---|
| `peering` | 本社 | 共有サービスが OK、店舗 1 は **NG**（推移的に行けない） |
| `peering` + `fullMesh=true` | 本社 | 店舗 1 も OK |
| `tgw` | 店舗 1 | 本社・共有サービスが OK、店舗 2 は **NG**（分離） |
| `tgw` + `isolateStores=false` | 店舗 1 | 店舗 2 も OK |
| `privatelink` | 店舗 1 | `reach` は自分だけ OK。エンドポイントの DNS 名で `/stock.json` が見える |

`mode` を変えて、もう一度デプロイすると、CloudFormation が差分だけを作り替えます。先に差分を見ておくと安心です。

```bash
npx cdk diff -c mode=tgw
npx cdk deploy -c mode=tgw
```

> [!CAUTION]
> `tgw` で試したら、続けて別の `mode` に変えるか、`npx cdk destroy` を実行してください。destroy も、**同じ設定**（`-c mode=tgw`）を付けて実行するのがわかりやすいです。
>
> また、日をあけて同じスタックを更新すると、新しい Amazon Linux の AMI に合わせて EC2 の **作り直し** が起こり、固定した IP（x.x.0.10）が「使用中」でエラーになることがあります。その場合は、一度 `cdk destroy` してから、デプロイし直してください。

## 6. 対応表：コンソールで作ったもの ⇔ CDK

| コンソール編 | CDK | 違い |
|---|---|---|
| 3 つの VPC・サブネット・IGW・ルートテーブル（03 章） | ③ `Site`（`ec2.Vpc`） | 同じ CIDR |
| SG 3 つ（03・04 章） | ③④ `ec2.SecurityGroup` | 同じ |
| EC2 3 台・`akatsuki-ec2-role`（03 章） | ②③ `iam.Role`・`ec2.Instance` | 同じ `site.sh` |
| ピアリング 2 本・ルート 4 行（04 章） | ⑤ `CfnVPCPeeringConnection`・`CfnRoute` | 承諾が自動 |
| 2 号店・Transit Gateway・アタッチメント・表 2 枚（05 章） | ⑥⑦ `CfnTransitGateway` など | 最初から最終の形（分離あり） |
| NLB・エンドポイントサービス・エンドポイント（06 章） | ⑧ `NetworkLoadBalancer`・`VpcEndpointService`・`InterfaceVpcEndpoint` | 承諾が自動 |
| お試し VPC・Reachability Analyzer | なし | 実験用なので作らない |

> [!NOTE]
> `CfnTransitGateway` のように **`Cfn` で始まる** ものは、CloudFormation のリソースと 1 対 1 の、いちばん基本の部品（**L1**）です。`ec2.Vpc` のように、まとめて作ってくれる部品は **L2** と呼びます。

---

## ✅ チェックリスト

- [ ] `mode` を変えて `cdk synth` し、リソースの違いを見た
- [ ] コードの ①〜⑨ と、コンソールの操作の対応がわかる
- [ ] 店舗の分離が、伝播の 1 行で決まることを説明できる
- [ ] デプロイした人は、`reach` の結果が表のとおりになった
- [ ] デプロイした人は、**`npx cdk destroy` を実行した**

## 💡 考えてみよう

- 3 号店（10.22.0.0/16）を足すには、コードのどこを変えればよいですか。
- デプロイしたあとで、だれかがコンソールで `store-rt` に店舗の伝播を足しました。どうやって気づけますか。

<details>
<summary>解答例</summary>

- ⑥ で `newSite('Store3', 'store3', '10.22.0.0/16', '10.22.0.10')` を足し、SG のルールを書いて、`[store, store2]` のリストに `store3` を加えます。アタッチメント・関連付け・伝播・ルートは、**リストを回しているので自動で** 増えます。
- 手作業で **追加された** 伝播は、CloudFormation が管理しているリソースではないので、ドリフトの検出では見つからないことがあります。**AWS CloudTrail** で変更の記録を見る、**AWS Config** で変更を監視する、`reach` のような **疎通のテスト** を定期的に実行する、などの方法を組み合わせます。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation**（と CDK）は IaC。**同じネットワークを何度でも** 作れ、検証環境と本番の差をなくせる。
- リソースの **作る順番**（依存関係）は、CloudFormation が参照から判断する。判断できないときは `DependsOn` で指定する。
- 同じアカウント・同じリージョンの VPC ピアリングは、CloudFormation が **自動で承諾** する。別のアカウントのときは、相手側の **IAM ロール** が必要。
- ネットワークの変更は影響が大きい。**変更セット**（`cdk diff`）で、先に差分を確かめる。

[← 06 PrivateLink と選び方](06-privatelink.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

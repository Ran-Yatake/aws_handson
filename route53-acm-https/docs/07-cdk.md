# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 HTTPS で公開](06-https.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **AWS CDK** とコンソールでの作業の違いを説明できる
- `infra/` のコード ①〜⑫（A コース）を読み、コンソールで作ったものとの **対応** がわかる
- デプロイして、加重の割合をコードで変えた
- （B コース）⑬〜⑱ で、証明書から HTTPS までが 1 回のコマンドで作られることを確かめた

---

## 1. CDK とは

**AWS CDK（Cloud Development Kit）** は、AWS の構成を **プログラム（この教材では TypeScript）** で書く道具です。`cdk synth` で **CloudFormation のテンプレート** に変換され、`cdk deploy` でその通りにリソースが作られます。

| | コンソール | CDK |
|---|---|---|
| もう一度作る | 同じ手順をくり返す | 同じコードで **何度でも同じもの** |
| DNS の変更の記録 | だれが何を変えたか残りにくい | **コードの差分** として残り、レビューできる |
| 消すとき | 順番を考えて 1 つずつ | `cdk destroy` でまとめて |

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

> [!NOTE]
> CDK 版も `yamabiko.example.com` という **同じ名前** のプライベートホストゾーンを作ります。**別の VPC** に関連付けるので、コンソール編のものと同時に置けます（同じ VPC に、同じ名前のゾーンを 2 つは関連付けられません）。

## 2. 準備

**自分の PC** に、Node.js 22 以上と、サインイン済みの AWS CLI v2 が必要です。

```bash
cd route53-acm-https/infra
npm install
npx cdk bootstrap
```

`bootstrap` は、CDK が使う S3 バケットや IAM ロールを、アカウントとリージョンに 1 回だけ作る作業です。ほかの教材で済んでいれば、もう一度実行しても問題ありません。

## 3. コードを読む（A コース）

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（ゾーンの名前・加重の割合・B コースのドメイン名など） |
| `infra/bin/app.ts` | 設定を読み、スタックを組み立てる |
| `infra/lib/private-dns-stack.ts` | A コース。①〜⑫ |
| `infra/lib/public-site-stack.ts` | B コース。⑬〜⑱ |

### ①〜③ タグ・VPC・EC2

```ts
enableDnsSupport: true, // ★ プライベートホストゾーンには、
enableDnsHostnames: true, // ★ この 2 つがどちらも必要
```

EC2 には受信のルールが 1 つもなく、user data は 03 章で貼り付けた `web/user-data.sh` と **同じファイル** です。

### ④⑤ ホストゾーンと基本のレコード

```ts
const www = new route53.ARecord(this, 'Www', {
  zone,
  recordName: 'www',
  target: route53.RecordTarget.fromIpAddresses(client.instancePrivateIp),
  ttl: Duration.seconds(60),
});
```

IP アドレスを手で写す必要がありません。`client.instancePrivateIp` と書けば、**作られた EC2 の IP アドレス** が自動で入ります。頂点のレコードは `RecordTarget.fromAlias(...)` で、エイリアスになっています。

### ⑥〜⑨ ルーティングポリシー

同じ `ARecord` に、どの項目を付けるかでポリシーが決まります。

| 番号 | 名前 | 付ける項目 |
|---|---|---|
| ⑥ 加重 | `new` | `weight` |
| ⑦ レイテンシー | `tour` | `region` |
| ⑧ 位置情報 | `guide` | `geoLocation` |
| ⑨ 複数値回答 | `map` | `multiValueAnswer` |

`setIdentifier` は、コンソールの **レコード ID** です。

### ⑩⑪ ヘルスチェックとフェイルオーバー

```ts
const healthCheck = new route53.HealthCheck(this, 'DeskHealth', {
  type: route53.HealthCheckType.CLOUDWATCH_METRIC,
  alarmIdentifier: { name: alarm.alarmName, region: this.region },
  insufficientDataHealthStatus: route53.InsufficientDataHealthStatusEnum.LAST_KNOWN_STATUS,
});
```

CDK 版は、メトリクスの名前空間が **`YamabikoCdk`** です（コンソール編は `Yamabiko`）。⑫ は、デプロイのあとに表示する出力です。

## 4. テンプレートを見る（synth）

```bash
npx cdk synth Route53PrivateDnsStack
```

長い YAML が表示されます。`AWS::Route53::RecordSet` の `Weight`・`GeoLocation`・`Failover` を探してみましょう。

> [!NOTE]
> `cdk synth` は、AWS の認証情報がなくても動きます。AWS には何も作られません。

## 5. デプロイする

```bash
npx cdk deploy Route53PrivateDnsStack
```

IAM ロールなどの変更の確認が出たら、`y` を入力します。5 分ほどで終わり、次のような出力が出ます。

```text
Outputs:
Route53PrivateDnsStack.ClientInstanceId = i-0123456789abcdef0
Route53PrivateDnsStack.MakeDeskUnhealthyCommand = aws cloudwatch put-metric-data --region ap-northeast-1 --namespace YamabikoCdk --metric-name DeskHealthy --value 0
Route53PrivateDnsStack.PrivateZoneId = Z0123456789EXAMPLE
```

## 6. 動作を確かめる

1. EC2 の `route53-acm-https-client` に **Session Manager** でつなぎ、`bash` を入力します。
2. 04 章と同じように `dig_count.sh` を貼り付けて、調べます。

```bash
dig +short www.yamabiko.example.com
dig +short yamabiko.example.com
bash ~/dig_count.sh new.yamabiko.example.com 50
```

次に、**コードで割合を変えます**。PC で実行してください。

```bash
npx cdk diff Route53PrivateDnsStack -c greenWeight=50
npx cdk deploy Route53PrivateDnsStack -c greenWeight=50
```

`diff` で、変わるのが **2 つのレコードの `Weight` だけ** だとわかります。デプロイのあとにもう一度数えると、およそ半分ずつになります。

余裕があれば、出力の `MakeDeskUnhealthyCommand` を CloudShell で実行し、`desk.yamabiko.example.com` が `10.20.5.99` に切り替わることも確かめましょう。

## 7. B コース：独自ドメインの HTTPS

> [!IMPORTANT]
> `domainName` と `hostedZoneId` の **両方** を渡したときだけ、`Route53PublicSiteStack` が作られます。A コースの人は、この節を読むだけにしてください。

```ts
// ⑬ すでにあるホストゾーンを参照する（作らない・消さない）
const zone = route53.HostedZone.fromHostedZoneAttributes(this, 'Zone', {
  zoneName: props.domainName,
  hostedZoneId: props.hostedZoneId,
});
// ⑭ DNS 検証の CNAME も自動で登録される
const certificate = new acm.Certificate(this, 'Certificate', {
  domainName: siteName,
  validation: acm.CertificateValidation.fromDns(zone),
  ...
});
```

⑮ は非公開の S3、⑯ は CloudFront（`REDIRECT_TO_HTTPS` と証明書）、⑰ は A と AAAA のエイリアス、⑱ はファイルのアップロードと出力です。スタック全体を **us-east-1** に作るのは、CloudFront の証明書がそこに必要だからです。

ホストゾーン ID は、ホストゾーンの詳細の画面にあります（`Z` で始まる文字列）。us-east-1 のブートストラップも必要です（`123456789012` は自分のアカウント ID に変えます）。

```bash
npx cdk bootstrap aws://123456789012/us-east-1
npx cdk deploy Route53PublicSiteStack -c domainName=example.com -c hostedZoneId=Z0123456789EXAMPLE -c siteHost=camp-cdk
```

| ゾーン | 渡す値 | できるサイト |
|---|---|---|
| パターン 1：`example.com` | `-c domainName=example.com -c siteHost=camp-cdk` | `https://camp-cdk.example.com/` |
| パターン 2：`camp.example.com` | `-c domainName=camp.example.com -c siteHost=cdk` | `https://cdk.camp.example.com/` |

> [!WARNING]
> 06 章で作った `camp` と **別の名前** にします。同じ名前だと、レコードも CloudFront の代替ドメイン名も **重なってエラー** になります。

証明書の検証と CloudFront の作成で、10〜30 分ほどかかります。途中で止まって見えても、待ってください。終わったら確かめます。

```bash
python ../tools/check_https.py camp-cdk.example.com
```

## 8. 対応表

| コンソール編 | CDK 版 | 番号 |
|---|---|---|
| `yamabiko-vpc`・`yamabiko-client` | `route53-acm-https-vpc`・`route53-acm-https-client` | ②③ |
| プライベートホストゾーンとレコード | 同じ名前・同じ値 | ④〜⑨⑪ |
| `yamabiko-desk-alarm`・`yamabiko-desk-health` | `route53-acm-https-desk-alarm`・`…-desk-health` | ⑩ |
| 証明書（05 章） | `camp-cdk.example.com` の証明書 | ⑭ |
| S3・CloudFront・エイリアス（06 章） | 同じ構成 | ⑮〜⑰ |

---

## ✅ チェックリスト

- [ ] `npx cdk synth` で `AWS::Route53::RecordSet` を見つけた
- [ ] `greenWeight` を変えて、加重の割合を変えた
- [ ] B コースが、2 つの設定を渡したときだけ作られる理由がわかった

## 💡 考えてみよう

- B コースのコードは、ホストゾーンを **新しく作らず**、あるものを参照しています。もしスタックの中で公開ホストゾーンを作ると、作り直すたびに何が困るでしょうか。

<details>
<summary>解答例</summary>

- ホストゾーンを作るたびに **NS の 4 つの値が変わる** ので、登録しているドメインの委任を毎回直さなければなりません。直すまでサイトもメールも引けなくなり、月額も作るたびにかかります。**長く使う DNS** と、**作り直すことのあるサイト** は、寿命が違うので分けて管理するのが基本です。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation / CDK** で DNS も含めて管理すると、変更の履歴が残り、別の環境へ同じものを作れる。
- CloudFormation の ACM 証明書は、**DNS 検証が終わるまで** スタックの作成が待ち状態になる。
- 参照しているだけのリソース（ここでは公開ホストゾーン）は、スタックを消しても **残る**。

[← 06 HTTPS で公開](06-https.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

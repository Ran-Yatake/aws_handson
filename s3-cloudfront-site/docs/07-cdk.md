# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 運用の工夫](06-operations.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **AWS CDK** で、04〜06 章と同じ構成を **1 つのコマンド** で作った
- CDK のコード ①〜⑫ が、コンソールで作ったどれにあたるかを説明できる
- コードで作ることの良い点（**同じものを何度でも作れる・差分が見える・消し忘れない**）を説明できる

---

## 1. CDK とは

**AWS CDK**（Cloud Development Kit）は、TypeScript や Python などの **プログラミング言語でインフラを書く** ツールです。`cdk deploy` を実行すると、コードから **CloudFormation のテンプレート** が作られ、CloudFormation が順番にリソースを作ります。

| | コンソール（03〜06 章） | CDK（この章） |
|---|---|---|
| 作り方 | 画面をクリックして 1 つずつ | コードを書いて `cdk deploy` |
| もう 1 セット作る | 同じ手順をもう一度（まちがえやすい） | 同じコマンドをもう一度 |
| 変更の確認 | 画面を見比べる | `cdk diff` で差分が見える。Git で履歴が残る |
| 後片付け | 1 つずつ順番に消す（08 章） | `cdk destroy` でまとめて消える |

コンソール版のリソースは、比べられるように **08 章まで残しておいてかまいません**（名前が重ならないようにしてあります）。

## 2. 準備（初めての場合）

`infra` フォルダで、必要なパッケージを入れます（Node.js 22 以上）。

```bash
cd s3-cloudfront-site/infra
npm install
npx cdk --version
```

**CDK のブートストラップ**（CDK が使う S3 バケットや IAM ロールを、アカウントとリージョンに 1 回だけ用意する作業）をします。姉妹教材ですでに東京リージョンでやっていれば不要です。

```bash
npx cdk bootstrap
```

```text
 ✅  Environment aws://123456789012/ap-northeast-1 bootstrapped.
```

> [!NOTE]
> 02 章で設定したプロファイル（`AWS_PROFILE=study` など）が有効なターミナルで実行してください。`Unable to resolve AWS account` と出たら、認証情報が切れています（`aws sso login --profile study`）。

## 3. 設定を確かめる

`infra/cdk.json` の `context` を開きます。

```json
"context": {
  "region": "ap-northeast-1",
  "priceClass": "PriceClass_200",
  "htmlDefaultTtlSeconds": 300,
  "customDomainName": "",
  "certificateArn": ""
}
```

| キー | 意味 | 最初の値 |
|---|---|---|
| `region` | バケットを作るリージョン | 東京 |
| `priceClass` | CloudFront の価格クラス（06 章） | `PriceClass_200`（日本を含む） |
| `htmlDefaultTtlSeconds` | HTML 用のキャッシュポリシーの **既定の TTL**（秒） | 300（5 分） |
| `customDomainName` / `certificateArn` | （任意）独自ドメインと、us-east-1 の ACM 証明書の ARN（09 章） | 空（使わない） |

## 4. コードを読む（①〜⑫）

`infra/lib/s3-cloudfront-site-stack.ts` を開き、丸数字のコメントを順に読みながら進めましょう。

![全体構成図](../images/architecture.svg)

### ① 共通の設定

```ts
const project = 's3-cloudfront-site';
Tags.of(this).add('Project', project);
```

このスタックが作るリソースに `Project=s3-cloudfront-site` のタグを付けます。費用を **タグ別** に見るときにも役立ちます。

### ② S3 バケット（非公開）

```ts
const siteBucket = new s3.Bucket(this, 'SiteBucket', {
  bucketName: `${project}-cdk-${this.account}`,
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
```

03 章の **バケットの作成** にあたります。バケット名は世界で 1 つなので、**アカウント ID** を入れて重ならないようにしています。`enforceSSL: true` は、**HTTPS 以外での S3 へのアクセスを拒否する** バケットポリシーを追加します（コンソール版にはない、一歩進んだ設定です）。

### ③ バージョニング ／ ④ ライフサイクルルール

```ts
  versioned: true,
  lifecycleRules: [
    {
      id: 'expire-noncurrent-versions',
      noncurrentVersionExpiration: Duration.days(30),
      noncurrentVersionsToRetain: 3,
      abortIncompleteMultipartUploadAfter: Duration.days(7),
    },
    {
      id: 'archive-to-standard-ia',
      prefix: 'archive/',
      transitions: [{ storageClass: s3.StorageClass.INFREQUENT_ACCESS, transitionAfter: Duration.days(30) }],
    },
  ],
  removalPolicy: RemovalPolicy.DESTROY,
  autoDeleteObjects: true,
});
```

06 章の 1・2 と同じ内容です。`removalPolicy: DESTROY` と `autoDeleteObjects: true` は、**`cdk destroy` で、中身（古い版も含む）ごとバケットを消す** ための学習用の設定です。

> [!WARNING]
> `autoDeleteObjects: true` は、スタックを消すと **バケットの中身をすべて消す** 設定です。本番のデータが入ったバケットでは使わず、`RemovalPolicy.RETAIN`（スタックを消してもバケットは残す）にします。

### ⑤ CloudFront Functions

```ts
const viewerRequestFn = new cloudfront.Function(this, 'ViewerRequestFunction', {
  functionName: `${project}-viewer-request`,
  runtime: cloudfront.FunctionRuntime.JS_2_0,
  code: cloudfront.FunctionCode.fromFile({ filePath: path.join(rootDir, 'edge', 'viewer-request.js') }),
});
```

06 章の 3 で貼り付けたのと **同じファイル**（`edge/viewer-request.js`）を読み込みます。CDK では、作成・発行が自動で行われます。

### ⑥ レスポンスヘッダーポリシー

```ts
securityHeadersBehavior: {
  strictTransportSecurity: { accessControlMaxAge: Duration.days(365), includeSubdomains: false, override: true },
  contentTypeOptions: { override: true },
  frameOptions: { frameOption: cloudfront.HeadersFrameOption.DENY, override: true },
  referrerPolicy: { referrerPolicy: cloudfront.HeadersReferrerPolicy.STRICT_ORIGIN_WHEN_CROSS_ORIGIN, override: true },
  contentSecurityPolicy: { contentSecurityPolicy: "default-src 'self'; img-src 'self' data:; ...", override: true },
},
customHeadersBehavior: { customHeaders: [{ header: 'x-site-name', value: 'hidamari-photo-club', override: true }] },
removeHeaders: ['server'],
```

06 章ではマネージドの **SecurityHeadersPolicy** を選びましたが、ここでは **自分でポリシーを作って** います。中身が見えるので、何を付けているかがはっきりします。**Content-Security-Policy**（読み込んでよいものの出どころを自分のサイトだけに限定）と、独自のヘッダー、`server` ヘッダーの削除も加えています。

> [!NOTE]
> `site/` の HTML は、CSP に合わせて **インラインの `<script>`・`style=""` を使わず**、CSS は外部ファイル（`/assets/style.css`）にしてあります。CSP を厳しくすると、インラインのスクリプトや外部のフォントが **読み込まれなくなる** ので、本番では少しずつ確かめながら設定します。

### ⑦ キャッシュポリシー

```ts
const htmlCachePolicy = new cloudfront.CachePolicy(this, 'HtmlCachePolicy', {
  cachePolicyName: `${project}-html`,
  minTtl: Duration.seconds(0),
  defaultTtl: Duration.seconds(props.htmlDefaultTtlSeconds), // 既定 300 秒
  maxTtl: Duration.days(1),
  cookieBehavior: cloudfront.CacheCookieBehavior.none(),
  queryStringBehavior: cloudfront.CacheQueryStringBehavior.none(),
  headerBehavior: cloudfront.CacheHeaderBehavior.none(),
  enableAcceptEncodingGzip: true,
  enableAcceptEncodingBrotli: true,
});
```

05 章では、管理ポリシー **CachingOptimized**（既定 24 時間）のせいで更新が反映されませんでした。CDK 版では、HTML 用に **既定の TTL が 5 分** の独自のポリシーを作り、デフォルトのビヘイビアに使います。`/assets/*` には CachingOptimized を使います（⑧）。

### ⑧ ディストリビューション（OAC）

```ts
const s3Origin = origins.S3BucketOrigin.withOriginAccessControl(siteBucket);

const distribution = new cloudfront.Distribution(this, 'Distribution', {
  defaultRootObject: 'index.html',
  defaultBehavior: {
    origin: s3Origin,
    viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
    cachePolicy: htmlCachePolicy,
    responseHeadersPolicy: securityHeaders,
    functionAssociations: [{ function: viewerRequestFn, eventType: cloudfront.FunctionEventType.VIEWER_REQUEST }],
  },
  additionalBehaviors: {
    '/assets/*': { origin: s3Origin, cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED, ... },
  },
```

- `S3BucketOrigin.withOriginAccessControl` が **OAC を作り**、バケットポリシーに **「このディストリビューションからの `s3:GetObject` だけを許可」** を自動で追加します（04 章の 3・4 にあたる）。
- `additionalBehaviors` で、**`/assets/*` だけ別のキャッシュの設定** にしています。コンソールでは **ビヘイビアを作成** で追加するものです。

### ⑨ カスタムエラーページ

```ts
errorResponses: [
  { httpStatus: 403, responseHttpStatus: 404, responsePagePath: '/404.html', ttl: Duration.seconds(10) },
  { httpStatus: 404, responseHttpStatus: 404, responsePagePath: '/404.html', ttl: Duration.seconds(10) },
],
priceClass: props.priceClass as cloudfront.PriceClass,
httpVersion: cloudfront.HttpVersion.HTTP2_AND_3,
```

04 章の 7 と同じです。

### ⑩ （任意）独自ドメイン

`customDomainName` と `certificateArn` の **両方** を入れたときだけ、代替ドメイン名と証明書を設定します。証明書は **us-east-1 の ACM** で作ったものしか使えません（09 章）。`fromLookup` は使っていないので、DNS のレコードは自分で作ります。

### ⑪ サイトのファイルのアップロード（BucketDeployment）

```ts
// (a) HTML など：Cache-Control は 5 分。更新したらディストリビューションを無効化（/*）
new s3deploy.BucketDeployment(this, 'DeployPages', {
  sources: [s3deploy.Source.asset(path.join(rootDir, 'site'), { exclude: ['assets/**'] })],
  destinationBucket: siteBucket,
  exclude: ['assets/*'],
  cacheControl: [s3deploy.CacheControl.setPublic(), s3deploy.CacheControl.maxAge(Duration.minutes(5))],
  distribution,
  distributionPaths: ['/*'],
  logGroup: deployLogGroup,
});

// (b) assets/（CSS・画像）：ファイル名にバージョンを入れる前提で 1 年キャッシュ
new s3deploy.BucketDeployment(this, 'DeployAssets', {
  sources: [s3deploy.Source.asset(path.join(rootDir, 'site', 'assets'))],
  destinationBucket: siteBucket,
  destinationKeyPrefix: 'assets/',
  cacheControl: [s3deploy.CacheControl.setPublic(), s3deploy.CacheControl.maxAge(Duration.days(365)), s3deploy.CacheControl.immutable()],
  logGroup: deployLogGroup,
});
```

03 章の **アップロード** と、05 章の **`Cache-Control`・無効化** を、まとめて自動で行います。

- `BucketDeployment` は、裏で **Lambda**（AWS CLI 入り）を動かして、`site/` の中身を S3 に同期します（**Docker は不要** です）。
- (a) は HTML などに `Cache-Control: public, max-age=300` を付け、アップロードのあとに **`/*` を無効化** します（`/*` は 1 パスとして数えます）。
- (b) は `assets/` に **1 年** の `Cache-Control` と `immutable`（「この URL の中身は変わらない」）を付けます。CSS を変えるときは、**ファイル名を変える**（05 章の方法 B）前提です。
- Lambda のログは、明示的に作ったロググループ `/aws/lambda/s3-cloudfront-site-deploy`（保存期間 1 週間）に出ます。

### ⑫ 出力

デプロイのあとに、バケット名・ディストリビューション ID・ドメイン名・サイトの URL を表示します。

## 5. コンソール版との対応表

| コンソールで行ったこと（章） | CDK のコード |
|---|---|
| バケットを作る・BPA をすべてブロック・SSE-S3（03） | ② `s3.Bucket`（`blockPublicAccess`・`encryption`） |
| 静的ウェブサイトホスティング（03） | **作らない**（本命は CloudFront + OAC のため） |
| `site/` をアップロード（03） | ⑪ `BucketDeployment` |
| ディストリビューションを作る・OAC・バケットポリシー（04） | ⑧ `Distribution` + `S3BucketOrigin.withOriginAccessControl` |
| HTTP → HTTPS のリダイレクト（04） | ⑧ `viewerProtocolPolicy: REDIRECT_TO_HTTPS` |
| デフォルトルートオブジェクト（04） | ⑧ `defaultRootObject: 'index.html'` |
| カスタムエラーレスポンス 403・404（04） | ⑨ `errorResponses` |
| キャッシュポリシー CachingOptimized（04・05） | ⑦ HTML 用の独自ポリシー（5 分）＋ `/assets/*` に CachingOptimized |
| 無効化（05） | ⑪ `distributionPaths: ['/*']`（デプロイのたびに自動） |
| `Cache-Control` のメタデータ（05） | ⑪ `cacheControl` |
| バージョニング（06） | ③ `versioned: true` |
| ライフサイクルルール 2 つ（06） | ④ `lifecycleRules` |
| CloudFront Functions の作成・発行・関連付け（06） | ⑤ `cloudfront.Function` + ⑧ `functionAssociations` |
| レスポンスヘッダーポリシー（06） | ⑥ 独自の `ResponseHeadersPolicy`（コンソールは管理ポリシー） |
| 価格クラス（06） | ⑧ の `priceClass`（値は cdk.json） |
| （任意）独自ドメイン + ACM（09） | ⑩ `domainNames`・`certificate` |

## 6. 合成して、デプロイする

まず、CloudFormation のテンプレートを作って中身を確かめます（AWS には何も作りません）。

```bash
npx cdk synth
```

`cdk.out/S3CloudFrontSiteStack.template.json` に、`AWS::S3::Bucket`・`AWS::CloudFront::Distribution`・`AWS::CloudFront::OriginAccessControl`・`AWS::CloudFront::Function` などが並んでいます。`AWS::S3::BucketPolicy` を探して、04 章で見たのと同じ「`cloudfront.amazonaws.com` に `s3:GetObject` を許可、`AWS:SourceArn` で限定」が入っていることを確かめましょう。

デプロイします。

```bash
npx cdk deploy
```

IAM の変更（`BucketDeployment` の Lambda のロールなど）の確認が出たら、内容を見て `y` を入力します。**5〜15 分** ほどかかります（CloudFront の作成に時間がかかります）。

```text
 ✅  S3CloudFrontSiteStack

Outputs:
S3CloudFrontSiteStack.BucketName = s3-cloudfront-site-cdk-123456789012
S3CloudFrontSiteStack.DistributionDomainName = d2xxxxxxxxxxxx.cloudfront.net
S3CloudFrontSiteStack.DistributionId = E2XXXXXXXXXXXX
S3CloudFrontSiteStack.SiteUrl = https://d2xxxxxxxxxxxx.cloudfront.net/
```

## 7. 確かめる

`SiteUrl` をブラウザで開くと、ひだまり写真部のトップページ（**v1**・オレンジ）が表示されます。`tools` フォルダで、コンソール版との違いを確かめましょう。

```bash
python check_headers.py https://<CDK 版のドメイン名>/ --count 2 --security
python check_headers.py https://<CDK 版のドメイン名>/assets/style.css --count 2
python check_headers.py https://<CDK 版のドメイン名>/old-gallery.html --count 1
python check_headers.py https://<CDK 版のドメイン名>/nothing.html --count 1
```

| 確かめること | 期待する結果 |
|---|---|
| `/` の `cache-control` | `public, max-age=300` |
| `/assets/style.css` の `cache-control` | `public, max-age=31536000, immutable` |
| `/` のセキュリティヘッダー | `content-security-policy`・`x-site-name` があり、`x-frame-options` は `DENY`、`server` は **(なし)** |
| `/old-gallery.html` | `HTTP 301`・`location: /gallery/` |
| `/nothing.html` | `HTTP 404`（カスタムの 404 ページ） |
| バケットへの直接アクセス | `https://s3-cloudfront-site-cdk-<アカウント ID>.s3.ap-northeast-1.amazonaws.com/index.html` は 403 |

**コードを変えて、もう一度デプロイしてみましょう**。たとえば `site/index.html` の「ページの版：v1」を「ページの版：v1（CDK で更新）」に変えて、`npx cdk diff` で差分を見てから `npx cdk deploy` します。デプロイのあとすぐに表示が変わるのは、`BucketDeployment` が **自動で無効化** しているからです。

> [!NOTE]
> 変更したら、`site/index.html` は元に戻しておきましょう（ほかの人と教材を共有している場合）。

---

## ✅ チェックリスト

- [ ] `npx cdk synth` でテンプレートを作り、バケットポリシーの中身を確かめた
- [ ] `npx cdk deploy` が成功し、`SiteUrl` でサイトが表示された
- [ ] HTML と `assets/` の `Cache-Control` が違うことを確かめた
- [ ] コンソールで行ったことと、CDK のコード ①〜⑫ の対応を説明できる

## 💡 考えてみよう

- コンソール版では、05 章の更新のたびに手で無効化しました。CDK 版の `BucketDeployment` は毎回 `/*` を無効化します。サイトの更新が 1 日に 100 回あったら、費用はどうなるでしょうか。
- 写真部が「先生の確認用（ステージング）」と「本番」の 2 つのサイトを持ちたいと言い出しました。コンソールと CDK、どちらが楽でしょうか。CDK ではどこを変えればよいでしょうか。

<details>
<summary>解答例</summary>

- `/*` は **1 回で 1 パス** と数えるので、1 日 100 回 × 30 日 = 3,000 パスとなり、毎月の無料枠（1,000 パス。執筆時点）を **超えます**。超えた分には料金がかかります。HTML の TTL を短くしているなら、無効化をやめる（`distribution` を渡さない）、更新をまとめてデプロイする、などで減らせます。
- **CDK のほうが楽** です。同じコードから 2 つのスタックを作れます。たとえば `bin/app.ts` で `new S3CloudFrontSiteStack(app, 'S3CloudFrontSiteStaging', {...})` のように **別の名前** でもう 1 つ作ります。ただし、この教材のコードは **リソース名が固定**（`s3-cloudfront-site-*`）なので、名前に環境名（`-staging` など）を入れられるように変える必要があります。

</details>

## 📝 SAA 試験のポイント

- **Infrastructure as Code（IaC）**：**CloudFormation**（テンプレート）と、それを言語で書く **CDK**。同じ構成を **再現性よく** 何度でも作れる。
- スタックを消したときにデータを残すかどうかは **DeletionPolicy / RemovalPolicy**（`Retain`・`Delete`・`Snapshot`）で決める。
- S3 バケットへのアクセスを **HTTPS に限定** する → バケットポリシーの条件 **`aws:SecureTransport`**。
- 静的サイトのデプロイを自動化するときは、**アップロード → 必要なパスの無効化** の順にする。ファイル名にバージョンを入れれば無効化を減らせる。

[← 06 運用の工夫](06-operations.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

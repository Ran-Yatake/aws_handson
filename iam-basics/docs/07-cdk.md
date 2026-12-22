# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 ロールと見える化](06-roles-and-audit.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **AWS CDK** で、02〜06 章と同じバケット・ポリシー・グループ・ユーザー・ロールを **1 つのコマンド** で作った
- CDK のコード ①〜⑩ が、コンソールで作ったどれにあたるかを説明できる
- **IAM ユーザーのパスワードを CDK で作らない理由** を説明できる
- 権限の設定をコードで管理する良い点（**レビューできる・差分が見える・同じものを何度でも作れる**）を説明できる

---

## 1. CDK とは

**AWS CDK**（Cloud Development Kit）は、TypeScript などの **プログラミング言語でインフラを書く** ツールです。`cdk deploy` を実行すると、コードから **CloudFormation のテンプレート** が作られ、CloudFormation が順番にリソースを作ります。

![コンソールと CDK](../images/console-vs-cdk.svg)

| | コンソール（02〜06 章） | CDK（この章） |
|---|---|---|
| 作り方 | 画面をクリックして 1 つずつ | コードを書いて `cdk deploy` |
| ポリシーの変更 | 画面で JSON を編集（だれが・なぜ変えたかは CloudTrail を見る） | **Git の履歴** と **プルリクエストのレビュー** で、変更の理由まで残る |
| 変更の確認 | 画面を見比べる | `cdk diff` で **権限の差分** が見える |
| 後片付け | 1 つずつ順番に消す（08 章） | `cdk destroy` でまとめて消える |

> [!TIP]
> 権限の設定は、**まちがえると事故につながる** のに、画面からは変更の経緯が見えにくいものです。だから、IAM は特に **コードで管理してレビューする** 価値が高い分野です。

コンソール版のリソースは、比べられるように **08 章まで残しておいてかまいません**（名前が `tsubame-*` と `iam-basics-*` で分かれています）。

## 2. 準備（初めての場合）

`infra` フォルダで、必要なパッケージを入れます（Node.js 22 以上）。

```bash
cd iam-basics/infra
npm install
npx cdk --version
```

**CDK のブートストラップ**（CDK が使う S3 バケットや IAM ロールを、アカウントとリージョンに 1 回だけ用意する作業）をします。姉妹教材ですでに東京リージョンでやっていれば不要です。

```bash
npx cdk bootstrap
```

> [!NOTE]
> 02 章で設定した **作業用の管理者** の認証情報（`aws configure sso` や `aws login`）が有効なターミナルで実行してください。`Unable to resolve AWS account` と出たら、認証情報が切れています。

## 3. 設定を確かめる

`infra/cdk.json` の `context` を開きます。

```json
"context": {
  "region": "ap-northeast-1",
  "requireMfaForSwitchRole": false,
  "attachBoundaryToDeveloper": false
}
```

| キー | 意味 | 最初の値 |
|---|---|---|
| `region` | バケットを作るリージョン（IAM はグローバル） | 東京 |
| `requireMfaForSwitchRole` | メンテナンス用ロールの信頼ポリシーに **MFA 必須** の条件を付けるか（06 章の発展） | `false` |
| `attachBoundaryToDeveloper` | `iam-basics-ken` に **パーミッションバウンダリ** を付けるか（05 章の 5） | `false` |

## 4. コードを読む（①〜⑩）

`infra/lib/iam-basics-stack.ts` を開き、丸数字のコメントを順に読みながら進めましょう。

### ① 共通の設定 と policies/ の読み込み

```ts
const bucketName = `${project}-files-${this.account}`;
const maintenanceRoleName = `${project}-s3-maintenance-role`;

const loadPolicy = (fileName: string): iam.PolicyDocument => {
  const text = fs
    .readFileSync(path.join(policiesDir, fileName), 'utf-8')
    .split('tsubame-files-<ACCOUNT_ID>').join(bucketName)
    .split('tsubame-s3-maintenance-role').join(maintenanceRoleName)
    .split('<ACCOUNT_ID>').join(this.account);
  return iam.PolicyDocument.fromJson(JSON.parse(text));
};
```

この CDK の一番の工夫は、**04〜06 章でコンソールに貼り付けた `policies/*.json` を、そのまま読み込む** ことです。名前だけを CDK 版（`iam-basics-*`）に置き換えます。こうすると、**コンソール版と CDK 版で、ポリシーの中身が必ず同じ** になります。`this.account` は、デプロイするときに **自分のアカウント ID** に置き換わります。

### ② ファイル置き場の S3 バケット

```ts
const bucket = new s3.Bucket(this, 'FilesBucket', {
  bucketName,
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
  encryption: s3.BucketEncryption.S3_MANAGED,
  enforceSSL: true,
  removalPolicy: RemovalPolicy.DESTROY,
  autoDeleteObjects: true,
});
```

02 章の 6 にあたります。`enforceSSL: true` は、05 章のバケットポリシーの `DenyInsecureTransport`（HTTPS 以外を拒否）と同じものを、CDK が自動で追加します。

> [!WARNING]
> `removalPolicy: DESTROY` と `autoDeleteObjects: true` は、`cdk destroy` で **中身ごとバケットを消す** ための学習用の設定です。本番の大切なデータのバケットでは `RemovalPolicy.RETAIN` にします。

### ③ カスタマー管理ポリシー

```ts
const designersS3 = managed('DesignersS3', 'designers-s3', 'tsubame-designers-s3.json', '...');
const denyAccounting = managed('DenyAccountingFolder', 'deny-accounting-folder', 'tsubame-deny-accounting-folder.json', '...');
const regionGuard = managed('RegionGuard', 'region-guard', 'tsubame-region-guard.json', '...');
// ほかに developers-s3・accounting-s3・developers-assume-maintenance・boundary-s3-only・maintenance-s3・ec2-shared-read
```

04〜06 章で作った **9 つのカスタマー管理ポリシー** です（ABAC の `tsubame-s3-team-abac` は任意の実験なので作りません）。

### ④ グループ（AWS 管理ポリシー ＋ カスタマー管理ポリシー）

```ts
const developers = new iam.Group(this, 'Developers', {
  groupName: `${project}-developers`,
  managedPolicies: [
    iam.ManagedPolicy.fromAwsManagedPolicyName('ReadOnlyAccess'),
    developersS3,
    denyAccounting,
    regionGuard,
    assumeMaintenance,
  ],
});
```

04 章の 2・4・6、05 章の 2、06 章の 2 で、開発者のグループに付けた 5 つのポリシーが、**1 か所にまとまって** 見えます。コンソールでは、グループの画面を開かないとわからなかったことです。経理のグループには `job-function/Billing` を付けています。

### ⑤ IAM ユーザー（パスワードは作らない）

```ts
const user = new iam.User(this, id, {
  userName: `${project}-${name}`,
  groups: [group],
  permissionsBoundary: name === 'ken' && props.attachBoundaryToDeveloper ? boundary : undefined,
});
Tags.of(user).add('team', team);
```

`iam.User` には `password` という設定もありますが、**わざと使っていません**。

> [!IMPORTANT]
> **IAM ユーザーのパスワードを CDK で作らない理由**
>
> - コードにパスワードを書くと、**Git の履歴に残り**、リポジトリを見られる人全員に漏れます。一度コミットすると、消しても履歴から読めます。
> - Secrets Manager などで作ったパスワードを渡す方法もありますが、それでも **CloudFormation のテンプレートやスタックの情報を通る** ので、扱いに注意が必要です。そして、**本人以外（コードを書いた人）がパスワードを知っている** 状態になります。
> - パスワードは「**本人だけが知っている**」ことに意味があります。**構造（だれがどのグループか）はコードで、秘密（パスワード・MFA）は本人が設定** と分けるのが安全です。
> - そもそも本番では、人のサインインは **IAM Identity Center** を使い、IAM ユーザーを作らないのが基本です（03 章）。

### ⑥ スイッチロール用のロール

```ts
const accountPrincipal = new iam.AccountRootPrincipal();
const maintenanceRole = new iam.Role(this, 'MaintenanceRole', {
  roleName: maintenanceRoleName,
  assumedBy: props.requireMfaForSwitchRole
    ? accountPrincipal.withConditions({ Bool: { 'aws:MultiFactorAuthPresent': 'true' } })
    : accountPrincipal,
  maxSessionDuration: Duration.hours(1),
  managedPolicies: [maintenanceS3],
});
```

`assumedBy` が **信頼ポリシー** です。`AccountRootPrincipal` は、06 章の `"Principal": { "AWS": "arn:aws:iam::<ACCOUNT_ID>:root" }`（＝このアカウント）になります。`requireMfaForSwitchRole` を `true` にすると、`trust-maintenance-role-mfa.json` と同じ条件が付きます。

### ⑦ EC2 用のロールとインスタンスプロファイル

```ts
const ec2Role = new iam.Role(this, 'Ec2AppRole', {
  roleName: `${project}-ec2-app-role`,
  assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
  managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore'), ec2SharedRead],
});
const instanceProfile = new iam.InstanceProfile(this, 'Ec2AppInstanceProfile', {
  instanceProfileName: `${project}-ec2-app-role`,
  role: ec2Role,
});
```

コンソールでは自動で作られた **インスタンスプロファイル** を、CDK では明示的に作っています。EC2 のインスタンスは作りません（06 章の任意の確認は、コンソールで行いました）。

### ⑧ ダミーのファイルのアップロード

```ts
new s3deploy.BucketDeployment(this, 'DeploySampleFiles', {
  sources: [s3deploy.Source.asset(sampleFilesDir)],
  destinationBucket: bucket,
  logGroup: deployLogGroup,
});
```

02 章の 6 で手でアップロードした `sample-files/` を、自動でバケットに置きます。裏で **Lambda** が動き、そのログは明示的に作ったロググループ `/aws/lambda/iam-basics-deploy`（保存期間 1 週間）に出ます。

### ⑨ バケットポリシー（リソースベースのポリシー）

```ts
bucket.addToResourcePolicy(new iam.PolicyStatement({
  sid: 'DenySharedWriteExceptMaintenanceRole',
  effect: iam.Effect.DENY,
  principals: [new iam.AnyPrincipal()],
  actions: ['s3:PutObject'],
  resources: [bucket.arnForObjects('shared/*')],
  conditions: {
    ArnNotEquals: { 'aws:PrincipalArn': [maintenanceRole.roleArn, deployment.handlerRole.roleArn] },
  },
}));
```

05 章の 4 のバケットポリシーと同じ考え方ですが、1 つだけ違いがあります。⑧ の **ファイルをアップロードする Lambda のロール** も、`shared/` に書き込む必要があるので、**例外に加えて** います。こうしないと、⑧ のアップロードが **明示的な Deny で失敗** します。「Deny は最強」なので、自動化の仕組みにも例外が必要になる、という実例です。

### ⑩ 出力

デプロイのあとに、バケット名・サインイン URL・スイッチロールの URL・インスタンスプロファイル名を表示します。

## 5. コンソール版との対応表

| コンソールで行ったこと（章） | CDK のコード |
|---|---|
| ルートユーザーの MFA・パスワードポリシー・アカウントエイリアス（02・03） | **作らない**（アカウントの設定は、コードの外で一度だけ行う） |
| バケットを作る・ダミーのファイルを置く（02） | ② `s3.Bucket` ・ ⑧ `BucketDeployment` |
| IAM ユーザーを 3 人・タグ `team`（03） | ⑤ `iam.User` ＋ `Tags.of(user)`（**パスワードは作らない**） |
| グループ ＋ AWS 管理ポリシー（04） | ④ `iam.Group` ＋ `ManagedPolicy.fromAwsManagedPolicyName` |
| カスタマー管理ポリシー（04〜06） | ③ `iam.ManagedPolicy` ＋ ① `loadPolicy`（**同じ JSON を読む**） |
| （任意）ABAC のポリシー（04） | **作らない** |
| 明示的な Deny（05） | ③ `deny-accounting-folder` を ④ で開発者のグループに |
| バケットポリシー（05） | ⑨ `addToResourcePolicy`（＋ `enforceSSL`） |
| パーミッションバウンダリ（05） | ③ `boundary-s3-only` ＋ ⑤ `permissionsBoundary`（`cdk.json` で切り替え） |
| メンテナンス用ロール・信頼ポリシー（06） | ⑥ `iam.Role` の `assumedBy` |
| EC2 用のロール（06） | ⑦ `iam.Role` ＋ `iam.InstanceProfile` |
| Access Analyzer・認証情報レポート・CloudTrail（06） | **作らない**（コンソール版のアナライザーを使う。イベント履歴は設定不要） |

## 6. 合成して、デプロイする

まず、CloudFormation のテンプレートを作って中身を確かめます（AWS には何も作りません）。

```bash
npx cdk synth
```

`cdk.out/IamBasicsStack.template.json` に、`AWS::IAM::ManagedPolicy`（9 個）・`AWS::IAM::Group`（3 個）・`AWS::IAM::User`（3 個）・`AWS::IAM::Role`・`AWS::IAM::InstanceProfile`・`AWS::S3::Bucket`・`AWS::S3::BucketPolicy` などが並んでいます。`iam-basics-designers-s3` の `PolicyDocument` を探して、04 章で貼り付けた JSON と同じ内容（バケット名だけ `iam-basics-files-...`）になっていることを確かめましょう。

デプロイします。

```bash
npx cdk deploy
```

**IAM の変更の一覧**（だれに・どの権限を付けるか）が表として表示され、`Do you wish to deploy these changes (y/n)?` と聞かれます。**権限が増える変更は、CDK が必ず確認を求めます**。内容を読んでから `y` を入力しましょう。数分で終わります。

```text
 ✅  IamBasicsStack

Outputs:
IamBasicsStack.BucketName = iam-basics-files-123456789012
IamBasicsStack.Ec2InstanceProfileName = iam-basics-ec2-app-role
IamBasicsStack.SignInUrl = https://123456789012.signin.aws.amazon.com/console
IamBasicsStack.SwitchRoleUrl = https://signin.aws.amazon.com/switchrole?roleName=iam-basics-s3-maintenance-role&account=123456789012
```

## 7. パスワードを設定して、確かめる

CDK で作った `iam-basics-ken` には、まだパスワードがありません。**コンソールで** 設定します。

1. 管理者のタブで、IAM → **ユーザー** → `iam-basics-ken` → **セキュリティ認証情報** のタブを開きます。
2. **コンソールサインイン** の欄の **コンソールアクセスを有効にする**（Enable console access）を押します。
3. **自動生成されたパスワード** を選び、**ユーザーは次回のサインイン時に新しいパスワードを作成する必要があります** にチェックして、**コンソールアクセスを有効にする** を押します。表示されたパスワードを控えます。
4. プライベートウィンドウで `SignInUrl` を開き、`iam-basics-ken` でサインインします（新しいパスワードを決めます）。

   > [!NOTE]
   > 「次回のサインイン時に新しいパスワードを作成」にチェックすると、コンソール版と同じように `IAMUserChangePassword` が **コンソールの操作で** ユーザーに付きます。これは CDK の管理の外のものなので、`cdk destroy` のときに CloudFormation がユーザーを消せるように、08 章では先に **コンソールアクセスを無効にする** 手順を入れています。

5. 次のことを確かめます。

   | 確かめること | 期待する結果 |
   |---|---|
   | `iam-basics-files-...` の `dev/` の読み書き | 成功 |
   | `accounting/invoices.csv` を開く | **拒否**（明示的な Deny） |
   | 大阪リージョンの EC2 | **拒否**（リージョン制限） |
   | `SwitchRoleUrl` を開いてロールを切り替え、`shared/` にアップロード | 成功 |

6. **管理者のターミナル** で、ポリシーシミュレーターのスクリプトを CDK 版に向けて実行します。

   ```bash
   python ../tools/access_matrix.py --prefix iam-basics
   ```

   04・05 章のコンソール版と **同じ表** になれば、答え合わせは成功です（`iam-basics-hana`・`iam-basics-mio` はパスワードがなくても、シミュレーターでは評価できます）。

**コードを変えて、差分を見てみましょう**。`cdk.json` の `attachBoundaryToDeveloper` を `true` にして、次を実行します。

```bash
npx cdk diff
```

`iam-basics-ken` の `PermissionsBoundary` が追加されることが、デプロイの前にわかります。試したら `false` に戻しておきましょう（デプロイした場合は、`false` に戻してもう一度 `npx cdk deploy`）。

---

## ✅ チェックリスト

- [ ] `npx cdk synth` で、`policies/` の JSON と同じポリシーがテンプレートに入っていることを確かめた
- [ ] `npx cdk deploy` の IAM の変更の確認を読んでから、デプロイした
- [ ] `iam-basics-ken` のパスワードを **コンソールで** 設定し、権限がコンソール版と同じことを確かめた
- [ ] パスワードを CDK で作らない理由を説明できる
- [ ] コンソールで行ったことと、CDK のコード ①〜⑩ の対応を説明できる

## 💡 考えてみよう

- つばめデザインに、2 人目のデザイナーが入社しました。CDK 版では、どこを変えればよいでしょうか。コンソールで作る場合と比べて、何がうれしいでしょうか。
- だれかが、コンソールで `iam-basics-developers` のグループから `iam-basics-deny-accounting-folder` を外してしまいました。CDK を使っていると、どうやって気づき、元に戻せるでしょうか。

<details>
<summary>解答例</summary>

- `users` の配列に `['UserSora', 'sora', designers, 'design']` のような 1 行を足して `npx cdk deploy` します。**グループもタグも、ほかのデザイナーと必ず同じ** になり、「付け忘れ」が起きません。変更は **プルリクエストでレビュー** でき、だれがいつ追加したかも Git に残ります（パスワードは、本人がコンソールで設定します）。
- コンソールでの変更は CloudFormation の外の変更（**ドリフト**）です。CloudFormation の **ドリフトの検出** で見つけられます。もう一度 `npx cdk deploy` すれば、コードのとおり（Deny を付けた状態）に戻せることが多いです（CloudFormation が変更を検知できない場合は、いったんコードから外して戻すなどの工夫が必要です）。CloudTrail を見れば、**だれが外したか** もわかります。本番では、そもそも人がコンソールで IAM を変えられないように、権限を絞ります。

</details>

## 📝 SAA 試験のポイント

- **Infrastructure as Code（IaC）**：**CloudFormation**（テンプレート）と、それを言語で書く **CDK**。IAM の設定も、コードでレビュー・再現できる。
- **シークレット（パスワード・API キー）はコードに書かない**。**Secrets Manager**（自動ローテーション）や **Systems Manager Parameter Store**（SecureString）に置き、必要なときに参照する。
- CloudFormation の外で変えた設定は **ドリフト**。**ドリフトの検出** で見つけられる。
- `cdk deploy` は、**権限が広がる変更** をデプロイの前に表示して確認を求める（セキュリティの変更のレビュー）。

[← 06 ロールと見える化](06-roles-and-audit.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

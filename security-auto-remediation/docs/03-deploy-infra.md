# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 設定ミスを検知 →](04-detect-config.md)

## この章のゴール

- CDK のコード ①〜⑯ が、それぞれ何を作っているかを説明できる
- 自動修復の **安全装置** が、コードのどこに入っているかを指させる
- `npx cdk deploy --all` で 2 つのスタックを作り、通知のメールの購読を確定した
- ダミー EC2 を **止めて**、費用を抑えた

---

## 1. ファイルの構成

| ファイル | 中身 |
|---|---|
| `infra/cdk.json` | 設定値（通知先・有効にするサービス・DRY_RUN・承認の期限） |
| `infra/bin/app.ts` | 設定を読み、2 つのスタックを組み立てる |
| `infra/lib/security-auto-remediation-stack.ts` | 本体（東京）。①〜⑮ |
| `infra/lib/global-events-stack.ts` | us-east-1 から東京へイベントを転送する（⑯） |
| `lambda/` | Lambda のコード（Python 3.12）。全部を 1 つの zip にして、関数ごとに `handler` を変える |

## 2. 設定を確かめる

`infra/cdk.json` の `context` を開きます。

```json
"context": {
  "region": "ap-northeast-1",
  "availabilityZone": "ap-northeast-1a",
  "notifyEmail": "you@example.com",
  "enableGuardDuty": true,
  "enableConfigRecorder": true,
  "enableSecurityHub": true,
  "forwardGlobalEvents": true,
  "createDummyInstance": true,
  "dryRun": true,
  "approvalTimeoutMinutes": 60
}
```

| キー | 意味 | 最初の値 |
|---|---|---|
| `notifyEmail` | 通知先（02 章で自分のアドレスを入れた） | 自分のアドレス |
| `enableGuardDuty` / `enableConfigRecorder` / `enableSecurityHub` | このスタックで有効にするか | **preflight.py の推奨値** |
| `forwardGlobalEvents` | us-east-1 の転送用スタックを作るか | true |
| `createDummyInstance` | 承認付き修復の練習用に、ダミー EC2 を作るか | true |
| `dryRun` | true なら、自動修復・隔離を **せずに**、記録と通知だけをする | **true**（05 章で false にする） |
| `approvalTimeoutMinutes` | 承認を待つ時間（分） | 60 |

> [!IMPORTANT]
> 最初は **`dryRun: true`**（直さずに記録だけ）でデプロイします。04 章で「検知の流れ」と「DRY_RUN の記録」を確かめてから、05 章で自動修復を有効にします。現場でも、自動修復は **まず DRY_RUN で動かし、誤検知がないことを確かめてから** 有効にします。

## 3. コードを読む（①〜⑯）

`infra/lib/security-auto-remediation-stack.ts` を開き、丸数字のコメントを順に読みながら進めましょう。

![全体構成図](../images/architecture.svg)

### ① 共通の設定：教材のリソースの目印（タグ）

```ts
const tagKey = 'Project';
const tagValue = project; // 'security-auto-remediation'
Tags.of(this).add(tagKey, tagValue);
const drillSource = 'hakoniwa.security-drill';
```

`Tags.of(this).add(...)` で、このスタックが作る **タグを付けられるリソースすべて** に `Project=security-auto-remediation` を付けます。このタグが、自動修復の **いちばん大事な安全装置** の目印になります（「このタグがあるものだけを直す」）。

`drillSource` は、07 章で使う **模擬の検出結果** の source の名前です。本物のイベントの source は `aws.guardduty` のように `aws.` で始まり、自分では `aws.` で始まるイベントを送れないので、独自の名前にして本物と区別します。

### ② 通知：SNS トピック

トピック `security-auto-remediation-alerts` を作り、`notifyEmail` があればメールの購読を付けます。メールを送るのは Lambda だけです。

### ③ 監査ログ：DynamoDB

テーブル `security-auto-remediation-audit` に、**いつ・何を見つけて・どう対処したか** を 1 件ずつ記録します。

| pk | sk | 中身 |
|---|---|---|
| `AUDIT` | `時刻#ID` | 監査ログ（`tools/audit.py` が新しい順に読む） |
| `APPROVAL#承認ID` | `-` | 承認待ちの記録（タスクトークン・状態）。TTL で自動で消える |
| `EVENT#イベントID` | `-` | 重複チェックの印（同じイベントを 2 回処理しない）。TTL で自動で消える |

### ④ 練習用のリソース

| リソース | 名前 | break.py がすること |
|---|---|---|
| VPC | `security-auto-remediation-vpc` | ―（isolated サブネットだけ。インターネットにつながらない） |
| 練習用 SG | `security-auto-remediation-practice` | 0.0.0.0/0 から 22 番を追加する（**どのインスタンスにも付いていない**） |
| 練習用 S3 バケット | 自動で決まる名前 | パブリックアクセスブロックを外す（**中身は空**） |
| 練習用 IAM ユーザー | `security-auto-remediation-practice-user` | アクセスキーと「すべて拒否」のポリシーを付ける |

### ⑤ ダミー EC2 と隔離用 SG

- ダミー EC2 `security-auto-remediation-dummy`：**t4g.nano**（いちばん小さい Graviton）・Amazon Linux 2023・**パブリック IP なし**・isolated サブネット（NAT ゲートウェイなし）。何もしないインスタンスです。
- 隔離用 SG `security-auto-remediation-quarantine`：**入る通信も出る通信も、1 つも許可しない** SG です（`allowAllOutbound: false`）。
- `dummyInstance.node.addDependency(quarantineSg)` で、削除のときに **インスタンス → 隔離用 SG の順** に消えるようにしています（隔離中のまま `cdk destroy` しても、SG が「使用中」で消せない事故を防ぐため）。

> [!NOTE]
> AMI の ID は、`MachineImage.latestAmazonLinux2023()` が **SSM パラメータ**（`/aws/service/ami-amazon-linux-latest/…`）から、デプロイのときに解決します。`fromLookup` を使わないので、`cdk synth` に AWS の認証情報は要りません。

### ⑥ AWS Config：レコーダーと配信チャネル（`enableConfigRecorder` が true のとき）

```ts
recordingGroup: {
  allSupported: false,
  includeGlobalResourceTypes: false,
  resourceTypes: ['AWS::EC2::SecurityGroup', 'AWS::S3::Bucket', 'AWS::IAM::User'],
  recordingStrategy: { useOnly: 'INCLUSION_BY_RESOURCE_TYPES' },
},
recordingMode: { recordingFrequency: 'CONTINUOUS' },
```

- Config は、**記録した構成の変更（構成アイテム）の数** で費用がかかります。そこで、記録する種類を **3 種類だけ** に絞っています。
- `CONTINUOUS` は「変更があるたびに記録する」設定です（`DAILY` にすると 1 日 1 回になり安くなりますが、検知が遅れます）。
- 記録したデータは、専用の S3 バケット（30 日で自動削除）に届きます。レコーダーと配信チャネルがそろうと、記録が始まります。

### ⑦ Config のマネージドルール 4 つ

| ルール名（`security-auto-remediation-` のあと） | AWS のマネージドルール | 見つけるもの | 05 章での対処 |
|---|---|---|---|
| `restricted-ssh` | `restricted-ssh`（`INCOMING_SSH_DISABLED`） | 0.0.0.0/0 から 22 番に入れる SG | **自動修復** |
| `s3-bucket-level-public-access` | `s3-bucket-level-public-access-prohibited` | バケットのパブリックアクセスブロックが外れている | **自動修復** |
| `s3-public-read` | `s3-bucket-public-read-prohibited` | だれでも読めるバケット | 通知だけ |
| `iam-user-no-policies` | `iam-user-no-policies-check` | ポリシーが直接付いた IAM ユーザー | 通知だけ |

```ts
const ruleScope = config.RuleScope.fromTag(tagKey, tagValue);
```

**評価の範囲（スコープ）をタグで限定** しているので、アカウントにあるほかの SG やバケットは評価しません（評価の回数の費用も抑えられます）。

### ⑧ GuardDuty（`enableGuardDuty` が true のとき）

```ts
features: [ off('S3_DATA_EVENTS'), off('EKS_AUDIT_LOGS'), off('EBS_MALWARE_PROTECTION'),
            off('RDS_LOGIN_EVENTS'), off('LAMBDA_NETWORK_LOGS'), off('RUNTIME_MONITORING') ],
```

GuardDuty の基本の検知（CloudTrail の管理イベント・VPC フローログ・DNS のログ）だけを使い、追加の **保護プラン**（有料）は無効にしています。

### ⑨ Security Hub CSPM（`enableSecurityHub` が true のとき）

`enableDefaultStandards: false` で、**セキュリティ標準（たくさんの自動チェック）を有効にしません**。標準を有効にすると、チェックの数に応じて費用がかかり、Config の記録も増えます。この教材では、GuardDuty と Config の結果が **集まってくる** ことを見るだけにします（06 章）。

### ⑩ Lambda の共通部分と、通知の Lambda（notify）

```ts
const makeFn = (id, name, handler, description, env = {}) => {
  const logGroup = new logs.LogGroup(this, `${id}Logs`, {
    logGroupName: `/aws/lambda/${project}-${name}`,
    retention: logs.RetentionDays.ONE_WEEK,
    removalPolicy: RemovalPolicy.DESTROY,
  });
  const fn = new lambda.Function(this, id, {
    runtime: lambda.Runtime.PYTHON_3_12,
    handler, // 例: 'notify.app.handler'
    code: lambda.Code.fromAsset(lambdaDir, { exclude: ['**/__pycache__', '**/*.pyc'] }),
    ...
```

- `lambda/` フォルダ全体を 1 つの zip にし、関数ごとに `handler`（例：`notify.app.handler`）を変えています。共通の部品 `lambda/shared/common.py` を、全員で使えるようにするためです。
- 共通の環境変数：`TABLE_NAME`・`TOPIC_ARN`・`TAG_KEY`・`TAG_VALUE`・**`DRY_RUN`**・`DRILL_SOURCE`。
- **notify**（`lambda/notify/app.py`）は、危険な操作と GuardDuty の検出結果を **深刻度** で判定し、すべて記録して、**中（MEDIUM）以上だけメール** します。自動では何も直しません（06 章）。

### ⑪ 自動修復の Lambda（remediate）

```ts
remediateFn.addToRolePolicy(new iam.PolicyStatement({
  sid: 'RevokeOnlyTaggedSecurityGroups',
  actions: ['ec2:RevokeSecurityGroupIngress'],
  resources: [`arn:${Aws.PARTITION}:ec2:${Aws.REGION}:${Aws.ACCOUNT_ID}:security-group/*`],
  conditions: { StringEquals: { [`aws:ResourceTag/${tagKey}`]: tagValue } },
}));
remediateFn.addToRolePolicy(new iam.PolicyStatement({
  sid: 'FixOnlyPracticeBucket',
  actions: ['s3:PutBucketPublicAccessBlock'],
  resources: [practiceBucket.bucketArn],
}));
```

**IAM の権限でも安全装置** をかけています。SG のルールを消せるのは **教材のタグが付いた SG だけ**、パブリックアクセスブロックを変えられるのは **練習用のバケットだけ** です。コードにバグがあっても、ほかのリソースは IAM が守ります（05 章）。

### ⑫ 承認付き修復の Lambda

| 関数 | 役割 |
|---|---|
| `check-target` | 検出結果の対象が、**教材のダミー EC2** かを確かめる |
| `request-approval` | 承認ページのリンクをメールで送り、**タスクトークン** を DynamoDB に保存する |
| `approval-page` | 承認ページ（**Lambda 関数 URL**）。承認・却下を Step Functions に返す（`states:SendTaskSuccess`） |
| `isolate` | EC2 の SG を隔離用に付け替える（**教材のタグ付きのインスタンスだけ** に IAM で限定） |
| `record-outcome` | 結果（隔離・却下・期限切れ・対象外・失敗）を記録し、メールで知らせる |

> [!WARNING]
> **学習用の簡略化**：承認ページは **認証なし**（`FunctionUrlAuthType.NONE`）の関数 URL です。本番では、Cognito や IAM Identity Center で **だれが承認したかを確かめられる** ようにします（07 章）。

### ⑬ Step Functions：承認フロー

`RequestApproval` は `IntegrationPattern.WAIT_FOR_TASK_TOKEN` で、**人が承認ページで押すまで待ちます**。`taskTimeout` を過ぎると `States.Timeout` になり、「隔離しない」で終わります。すべての結末は `RecordOutcome` に集まります（07 章で詳しく）。

### ⑭ EventBridge のルール 6 つ

| ルール | パターン（要点） | 行き先 |
|---|---|---|
| (a) `config-noncompliant` | `aws.config` の `NON_COMPLIANT`（教材のルール 4 つ） | remediate |
| (b) `dangerous-api` | CloudTrail の危険な操作 19 種類 | notify |
| (c) `root-signin` | `userIdentity.type = Root` のサインイン | notify |
| (d) `finding-high-instance` | GuardDuty の深刻度 7 以上・対象が EC2 | Step Functions |
| (e) `finding-other` | GuardDuty の深刻度 4 以上・対象が EC2 以外 | notify |
| (f) `finding-medium-instance` | GuardDuty の深刻度 4 以上 7 未満・対象が EC2 | notify |

(b)〜(f) の source には、本物（`aws.〜`）に加えて模擬の `hakoniwa.security-drill` も入れています（06・07 章）。

### ⑮ 出力

`tools/` のスクリプトが読む値（練習用のリソースの ID・承認ページの URL など）と、preflight.py が使う印（`ManagedGuardDuty` など）を出力します。

### ⑯ us-east-1 の転送ルール（`lib/global-events-stack.ts`）

IAM はリージョンのない **グローバルなサービス** なので、`CreateAccessKey` などのイベントと **ルートのサインイン** のイベントは、**us-east-1 の EventBridge** に届きます。そこで、us-east-1 に小さなスタックを作り、東京の default イベントバスへ **転送** します（06 章の図）。

## 4. デプロイする

`infra` フォルダで実行します。2 つのスタックをまとめて作るので `--all` を付けます。

```bash
npx cdk deploy --all
```

IAM の変更の確認が表示されたら `y` を入力します。**10〜15 分** ほどかかります。最後に、出力が表示されます（値は人によって違います）。

```text
 ✅  SecurityAutoRemediationStack

Outputs:
SecurityAutoRemediationStack.ApprovalPageUrl = https://xxxxxxxx.lambda-url.ap-northeast-1.on.aws/
SecurityAutoRemediationStack.DryRun = true
SecurityAutoRemediationStack.DummyInstanceId = i-0123456789abcdef0
SecurityAutoRemediationStack.PracticeSecurityGroupId = sg-0123456789abcdef0
...
```

> [!NOTE]
> デプロイが **GuardDuty・Config・Security Hub のところで失敗** した場合は、そのサービスがすでに有効です。02 章の `preflight.py` をもう一度実行し、推奨値を `cdk.json` に反映してから、もう一度デプロイしてください（09 章のトラブルシューティング）。

## 5. メールの購読を確定する

`notifyEmail` のアドレスに、件名 **AWS Notification - Subscription Confirmation** のメールが届きます。本文の **Confirm subscription** を押してください。押さないと、通知のメールは届きません。

> [!TIP]
> 届かない場合は、迷惑メールのフォルダを確認してください。コンソールの **SNS** → **トピック** → `security-auto-remediation-alerts` → **サブスクリプション** で、状態が「確認済み」になっていれば OK です。

## 6. ダミー EC2 を止める（費用を抑える）

ダミー EC2 は、07 章の隔離の練習の **相手** になるだけで、中で何も動かしません。すぐに止めておきましょう。`tools` フォルダで実行します（venv を有効にしておきます）。

```bash
python dummy_ec2.py stop
```

```text
i-0123456789abcdef0 を止めています（1〜2 分）
状態: stopping  種類: t4g.nano  パブリック IP: なし
セキュリティグループ: security-auto-remediation-dummy-web(sg-0aaa…)
```

> [!NOTE]
> 止めていても、**EBS（8 GB）の容量の費用** はかかります（ごくわずかです）。07 章の隔離（SG の付け替え）は、**止めたままでも** 試せます。

## 7. 様子を確かめる

```bash
python status.py
```

```text
=== 10:15:03 の様子 ===
■ AWS Config のルール（教材のタグ付きリソースだけを評価）
  restricted-ssh                    準拠
  s3-bucket-level-public-access     準拠
  s3-public-read                    準拠
  iam-user-no-policies              準拠
■ 練習用のリソース
  セキュリティグループ              閉じている    sg-0123456789abcdef0
  S3 パブリックアクセスブロック     有効          securityautoremediation…practicebucket…
  IAM ユーザー                      鍵なし        security-auto-remediation-practice-user
  ダミー EC2                        stopped       i-0123456789abcdef0
■ GuardDuty の検出結果（アーカイブしていないもの）
  高（7〜）: 0 件  中（4〜6.9）: 0 件  低（〜3.9）: 0 件
■ 承認フロー（Step Functions）の最近の実行
  まだありません
  DRY_RUN: true
```

Config のルールは、デプロイ直後は「評価待ち」のことがあります。数分待ってからもう一度見てください。

---

## ✅ チェックリスト

- [ ] `npx cdk deploy --all` が 2 つのスタックとも成功した
- [ ] メールの購読を確定した（SNS のサブスクリプションが「確認済み」）
- [ ] ダミー EC2 を止めた
- [ ] `status.py` で、4 つのルールが「準拠」または「評価待ち」と表示された
- [ ] 自動修復の安全装置が、①（タグ）・⑪（IAM）・環境変数 `DRY_RUN` にあることを確かめた

## 💡 考えてみよう

- ⑦ で Config のルールの範囲を **タグで限定** しました。現場で、アカウントのすべてのリソースを評価したいときは、どうすればよいでしょうか。そのとき、自動修復の安全装置はどうすべきでしょうか。
- ⑪ では、コードの中でもタグを確かめ、IAM でもタグで制限しています。どちらか 1 つではいけないのでしょうか。

<details>
<summary>解答例</summary>

- `ruleScope` を外す（またはリソースの種類で指定する）と、すべての対象のリソースを評価します。ただし、評価の範囲を広げても、**自動修復の対象まで広げる必要はありません**。「全部を評価して見える化する」と「直すのは、直してよいと決めたもの（タグや一覧で明示したもの）だけ」を分けるのが安全です。範囲を広げるなら、まず DRY_RUN で、どれくらいのリソースが対象になるかを確かめます。
- **両方あるほうが安全** です（多層防御）。コードのタグの確認だけだと、バグや設定の間違い（タグの名前の打ち間違いなど）で、ほかのリソースを直してしまうかもしれません。IAM の制限だけだと、権限が足りなくて **失敗** するまで気づけず、失敗の記録しか残りません。コードで「直さない」と判断して「通知だけ」と記録し、IAM で「万一のときも直せない」ようにしておく、という 2 段構えです。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 設定ミスを検知 →](04-detect-config.md)

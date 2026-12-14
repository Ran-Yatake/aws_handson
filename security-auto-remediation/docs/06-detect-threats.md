# 06 脅威と危険な操作を検知しよう

[← 05 自動で直す](05-auto-remediation.md) ｜ [目次](../README.md) ｜ [次へ：07 人が承認して対処 →](07-approval-flow.md)

## この章のゴール

- GuardDuty の検出結果の **種類の名前・深刻度・対象** を読める
- **サンプルの検出結果** を作り、EventBridge が **深刻度と対象** で行き先を振り分けることを確かめた
- CloudTrail の **危険な操作**（アクセスキーの作成・監視の停止・ルートのサインイン）を検知した
- **グローバルなサービスのイベントが us-east-1 に届く** 理由と、転送のしくみを説明できる
- Security Hub CSPM に、GuardDuty と Config の結果が **集まっている** ことを確かめた

---

## 1. GuardDuty のしくみ

GuardDuty は、エージェントを入れなくても、AWS の中の次のログを自動で分析して **脅威** を見つけます。

| 基本のデータソース | わかること（例） |
|---|---|
| CloudTrail の管理イベント | ふだんと違う場所・時間からの API の呼び出し、漏れた鍵の利用 |
| VPC フローログ | 既知の悪いサーバーとの通信、ポートスキャンを受けている |
| DNS のログ | 不審なドメインへの問い合わせ |

GuardDuty は、これらのログを **利用者が保存しなくても**、GuardDuty の中で直接読みます（この教材では CloudTrail の証跡も VPC フローログも作っていません）。

### 1.1 検出結果の読み方

検出の種類は、次の形の名前になっています。

```text
ThreatPurpose : ResourceType / ThreatFamilyName . DetectionMechanism ! Artifact
例）CryptoCurrency:EC2/BitcoinTool.B!DNS
    └ 目的        └ 対象  └ 脅威の種類   └ 見つけた手がかり（DNS）
```

| 深刻度 | 数値 | この教材での扱い |
|---|---|---|
| 重大（Critical） | 9.0〜10.0 | 高と同じ扱い |
| 高（High） | 7.0〜8.9 | EC2 なら **承認フロー**（07 章）、それ以外は **メール** |
| 中（Medium） | 4.0〜6.9 | **メール** |
| 低（Low） | 1.0〜3.9 | 通知しない（コンソールでまとめて見る） |

> [!NOTE]
> 深刻度の区分（Critical の追加など）や、検出の種類は増えたり変わったりします。執筆時点の情報なので、最新の一覧は GuardDuty のユーザーガイドの「検出結果のタイプ」で確認してください。

## 2. EventBridge の振り分け

![EventBridge の振り分け](../images/event-routing.svg)

CDK の ⑭ で作ったルールの (d)〜(f) が、GuardDuty の検出結果を振り分けます。

```ts
// (d) GuardDuty：深刻度「高」（7 以上）で EC2 が対象 → 人の承認付きの隔離フロー
detail: {
  severity: events.Match.greaterThanOrEqual(7),
  resource: { resourceType: ['Instance'] },
},
```

```ts
// (f) GuardDuty：中（4 以上 7 未満）で EC2 が対象 → 記録と通知（隔離はしない）
severity: events.Match.allOf(events.Match.greaterThanOrEqual(4), events.Match.lessThan(7)),
```

EventBridge のパターンでは、**数値の範囲**（`numeric`）や **「〜以外」**（`anything-but`）も書けます。コンソールの **EventBridge** → **ルール** → `security-auto-remediation-finding-high-instance` を開き、**イベントパターン** の JSON を見てみましょう。

```json
{
  "source": ["aws.guardduty", "hakoniwa.security-drill"],
  "detail-type": ["GuardDuty Finding"],
  "detail": {
    "severity": [{ "numeric": [">=", 7] }],
    "resource": { "resourceType": ["Instance"] }
  }
}
```

## 3. サンプルの検出結果を作る

GuardDuty には、**練習用のサンプルの検出結果** を作る機能があります。本物の脅威は起きていません。`tools` フォルダで実行します。

```bash
python sample_findings.py guardduty
```

```text
GuardDuty のサンプル検出結果を作りました:
  - Recon:EC2/PortProbeUnprotectedPort
  - CryptoCurrency:EC2/BitcoinTool.B!DNS
  - UnauthorizedAccess:IAMUser/InstanceCredentialExfiltration.OutsideAWS
  - Policy:S3/BucketBlockPublicAccessDisabled
```

> [!WARNING]
> コンソールの「**サンプル検出結果の生成**」ボタンは、**すべての種類**（数百件）のサンプルを一度に作ります。この教材の EventBridge のルールで、中以上のものは全部メールになるので、**メールが大量に届きます**。この教材では、`sample_findings.py` で **4 種類だけ** 作ってください。

数分待つと、コンソールの **GuardDuty** → **検出結果** に、名前の先頭に **[SAMPLE]** が付いた検出結果が表示されます。1 つを開き、**深刻度・リソース（インスタンス ID など）・アクション・アクター** を読んでみましょう。

メールと監査ログを確かめます。

```bash
python audit.py
```

| 検出の種類 | 深刻度（例） | 通ったルール | 結果 |
|---|---|---|---|
| `CryptoCurrency:EC2/BitcoinTool.B!DNS` | 高 | (d) → Step Functions | **対象外**（サンプルのインスタンス ID は実在しない） |
| `UnauthorizedAccess:IAMUser/…OutsideAWS` | 高 | (e) → notify | **メール** |
| `Recon:EC2/PortProbeUnprotectedPort` | 低〜中 | (f) または どれにも当てはまらない | 中ならメール、低なら何もしない |
| `Policy:S3/BucketBlockPublicAccessDisabled` | 低 | どれにも当てはまらない | 何もしない |

> [!NOTE]
> サンプルの深刻度は、種類ごとに決まった値で作られます。表の「例」と違う値のこともあります。`status.py` で深刻度ごとの件数も見られます。

EC2 のサンプルは、承認フロー（Step Functions）に入りますが、最初の `CheckTarget` で「**インスタンスが見つかりません**」となり、**承認を求めずに「対象外」で終わります**。教材のダミー EC2 ではないものを、勝手に隔離しない安全装置です。コンソールの **Step Functions** → `security-auto-remediation-incident` → **実行** で、`NotOwned` の道を通ったことを確かめましょう。

## 4. CloudTrail の危険な操作を検知する

CDK の ⑭ (b) のルールは、CloudTrail が記録した **19 種類の危険な操作** を見張っています。

| 分類 | 操作の例 | 深刻度 |
|---|---|---|
| 監視・記録を止める | `StopLogging`・`DeleteTrail`・`StopConfigurationRecorder`・`DeleteDetector`・`DisableSecurityHub` | 高 |
| 外に開く | `AuthorizeSecurityGroupIngress`（0.0.0.0/0 の 22・3389 なら高）・`DeleteBucketPublicAccessBlock` | 高〜低 |
| 鍵・権限 | `CreateAccessKey`・`PutUserPolicy`・`AttachUserPolicy`・`CreateLoginProfile` | 中 |

> [!IMPORTANT]
> **監視を止める操作** は、攻撃者が侵入したあとに **足あとを消すため** によく行う操作です。「GuardDuty が止まった」こと自体を、GuardDuty は知らせてくれません。だから、**CloudTrail の記録から「監視が止められた」ことを検知するしくみ** を、監視とは別に用意しておきます。

CloudTrail の管理イベントは、**証跡（トレイル）を作らなくても**、イベント履歴として記録され、EventBridge にも届きます（読み取りだけの操作は届きません）。

### 4.1 アクセスキーの作成（本物のイベント）

```bash
python break.py iam
```

数分すると、`[MEDIUM] security alert: security-auto-remediation-practice-user` のメールが届きます。

```text
【中】IAM ユーザーのアクセスキーが作られました

操作: CreateAccessKey（iam.amazonaws.com）
だれが: arn:aws:iam::…:user/あなたのユーザー名
どこから: （あなたの IP アドレス）
いつ: 2026-12-14T02:40:11Z
リージョン: us-east-1

まずやること: だれが・何のために作ったかを確認する。不要なら無効化
※ この通知では、自動では何も直していません（人が判断してください）。
```

**リージョンが us-east-1** になっていることに注目してください。

### 4.2 グローバルなイベントは us-east-1 に届く

![グローバルなイベントは us-east-1 に届く](../images/global-events.svg)

IAM は、リージョンのない **グローバルなサービス** です。IAM の操作のイベントと、**ルートユーザーのサインイン** のイベントは、**us-east-1（バージニア北部）の EventBridge** に届きます。東京のルールだけでは、受け取れません。

そこで、CDK の ⑯（`lib/global-events-stack.ts`）で、us-east-1 に **転送ルール** を作り、東京の default イベントバスに送っています。

```ts
const targetBus = events.EventBus.fromEventBusArn(this, 'TargetBus',
  `arn:${Aws.PARTITION}:events:${props.targetRegion}:${Aws.ACCOUNT_ID}:event-bus/default`);
new events.Rule(this, 'ForwardIamCalls', {
  eventPattern: { source: ['aws.iam'], detailType: ['AWS API Call via CloudTrail'], detail: { eventName: [...] } },
  targets: [new targets.EventBus(targetBus)],
});
```

コンソールでリージョンを **us-east-1** に切り替え、**EventBridge** → **ルール** に `security-auto-remediation-forward-iam` があることを確かめましょう（確かめたら、リージョンを東京に戻します）。

> [!TIP]
> 「東京でしか使わないから、東京だけ見張れば十分」ではありません。**使っていないリージョン** でリソースを作られる（たとえば、高価なインスタンスを勝手に動かされる）こともあります。現場では、すべてのリージョンの CloudTrail を 1 つの証跡に集め、GuardDuty も **すべてのリージョンで** 有効にするのが基本です（09 章）。

### 4.3 監視の停止・ルートのサインイン（模擬のイベント）

本当に CloudTrail を止めたり、ルートユーザーでサインインしたりするのは危険なので、**模擬のイベント** で練習します。source が `hakoniwa.security-drill` のイベントを EventBridge に送ります。

```bash
python sample_findings.py mock-stop-logging
python sample_findings.py mock-root-login
```

```text
EventBridge に送りました（source=hakoniwa.security-drill, detail-type=AWS API Call via CloudTrail）
イベント ID: 1a2b3c4d-....
```

すぐに、件名に `[DRILL] [HIGH]` が付いたメールが 2 通届きます。本文の先頭は **【訓練】【高】** です。

> [!NOTE]
> 模擬のイベントは、本物と **同じルール・同じ Lambda** を通ります（ルールの source に `hakoniwa.security-drill` も入れてあるため）。本物の source（`aws.〜`）は自分では送れないので、**訓練と本物が混ざることはありません**。

## 5. Security Hub CSPM で 1 か所にまとめて見る

`enableSecurityHub` を true にした人は、コンソールの **Security Hub CSPM** を開きます（false の人も、前から有効にしていれば同じように見られます）。

1. **検出結果**（Findings）を開きます。
2. **製品名**（Product name）で絞り込み、**GuardDuty** の検出結果（さっきのサンプル）と、**Config** の検出結果（ルールの評価の結果）が **同じ画面に並んでいる** ことを確かめます。

> [!NOTE]
> 表示されるまで数分〜十数分かかることがあります。この教材では **セキュリティ標準を有効にしていない** ので、「コントロール」や「セキュリティスコア」の画面は空のままです。新しい **Security Hub**（CSPM ではないほう）は、別のメニューから有効にするもので、この教材では有効にしていません（09 章）。メニューの名前は変わることがあるので、見つからないときは公式ドキュメントを確認してください。

## 6. サンプルをアーカイブする

練習が終わったら、サンプルの検出結果を片付けます。GuardDuty のコンソールで、[SAMPLE] の検出結果を選び、**アクション** → **アーカイブ** を選びます。アーカイブした検出結果は、一覧から消えます（削除ではなく、「アーカイブ済み」で絞り込むと見られます）。

---

## ✅ チェックリスト

- [ ] 検出の種類の名前から、目的・対象・脅威の種類を読み取れる
- [ ] `sample_findings.py guardduty` でサンプルを作り、深刻度と対象で行き先が変わることを確かめた
- [ ] EC2 のサンプルが、承認フローの `NotOwned` で終わったことを確かめた
- [ ] `break.py iam` のアクセスキーの作成が、us-east-1 から転送されてメールで届いた
- [ ] 模擬の「監視の停止」「ルートのサインイン」で、【訓練】のメールが届いた
- [ ] Security Hub CSPM で、GuardDuty と Config の結果が同じ画面に並んだ（有効にした人）

## 💡 考えてみよう

- 深刻度「低」の検出結果を通知しないと、何を見落とすおそれがあるでしょうか。それでも通知しないのはなぜでしょうか。
- 攻撃者が最初に GuardDuty を無効にしたとします（`DeleteDetector`）。この教材のしくみは、それに気づけるでしょうか。気づけない場合があるとしたら、どんなときでしょうか。

<details>
<summary>解答例</summary>

- 低い検出結果の中には、**本格的な攻撃の前ぶれ**（ポートスキャンなど）が含まれることがあります。それでもメールにしないのは、件数が多く、ほとんどが「インターネットに公開していれば毎日起きること」なので、**メールにすると大事な通知が埋もれる** からです。低いものは、Security Hub やダッシュボードで **定期的にまとめて見る**、**同じ相手から急に増えたら知らせる**、といった別の方法で扱います。
- 東京の GuardDuty が無効にされた場合、CloudTrail の `DeleteDetector` を (b) のルールが捉えて **通知できます**。気づけない例は、(1) 攻撃者が先に **EventBridge のルールや notify の Lambda、SNS の購読** を消した場合（だから、監視のしくみ自体を変更できる権限を絞る・**別のアカウント**（組織のセキュリティ用アカウント）に検出結果を集めることが大切）、(2) **ほかのリージョン** で無効にされた場合（このルールは東京だけ）、などです。

</details>

[← 05 自動で直す](05-auto-remediation.md) ｜ [目次](../README.md) ｜ [次へ：07 人が承認して対処 →](07-approval-flow.md)

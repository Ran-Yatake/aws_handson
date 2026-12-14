# 04 設定ミスを検知しよう（AWS Config）

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 自動で直す →](05-auto-remediation.md)

## この章のゴール

- AWS Config の **構成アイテム・ルール・評価・準拠 / 違反** の関係を説明できる
- `break.py` で設定ミスを作り、Config が **違反（NON_COMPLIANT）** を見つけるまでの流れを観察した
- **DRY_RUN** の状態で、自動修復の Lambda が「直すはずだったこと」を記録したことを、監査ログで確かめた
- 違反が見つかってから通知が届くまでに、**数分かかる** ことを体験した

---

## 1. AWS Config のしくみ

![AWS Config で設定ミスを見つけるまで](../images/config-flow.svg)

| 用語 | 意味 | この教材では |
|---|---|---|
| **レコーダー** | リソースの設定の変更を記録するもの | SG・S3 バケット・IAM ユーザーの 3 種類だけを記録 |
| **構成アイテム**（CI） | ある時点のリソースの設定の記録。変更のたびに 1 つ増える | 費用はこの数で決まる |
| **ルール** | 「こうなっているべき」という決まり。AWS が用意した **マネージドルール** と、自分で作る **カスタムルール** がある | マネージドルール 4 つ |
| **評価** | ルールに照らして、リソースが **準拠（COMPLIANT）** か **違反（NON_COMPLIANT）** かを決めること | 変更があったときに評価 |
| **コンプライアンスの変化のイベント** | 評価の結果が **変わった** ときに、EventBridge に届くイベント | 違反になったら自動修復の Lambda へ |

> [!NOTE]
> Config のイベントは「結果が **変わった** とき」にだけ届きます。違反のまま放っておいても、同じイベントは何度も届きません。この性質は、05 章で自動修復をやり直すときに大切になります。

## 2. コンソールで確かめる

1. AWS マネジメントコンソールで **AWS Config** を開きます（リージョンが **東京** であることを確認）。
2. 左のメニューの **設定** で、レコーダーが **記録中** で、記録するリソースの種類が 3 つになっていることを確かめます。
3. **ルール** を開き、`security-auto-remediation-` で始まる 4 つのルールがあることを確かめます。1 つを開くと、**範囲（スコープ）** が「タグ：`Project` = `security-auto-remediation`」になっています。

> [!NOTE]
> `enableConfigRecorder=false` で、前からあるレコーダーを使っている人は、レコーダーの名前や記録する種類が教材と違います。教材の 3 種類が記録されていれば、ルールは同じように動きます。

## 3. 設定ミスを作る（SSH を全世界に開く）

`tools` フォルダで、ターミナルを 2 つ開きます（どちらも venv を有効にします）。

**ターミナル 1**（様子を見続ける）

```bash
python status.py --watch
```

**ターミナル 2**（設定ミスを作る）

```bash
python break.py ssh
```

```text
[ssh] sg-0123456789abcdef0 に 0.0.0.0/0 → 22 番 を追加しました（どのインスタンスにも付いていない SG です）

Config が変更を記録してルールを評価するまで、数分かかります。
様子は python status.py、記録は python audit.py で確認できます。
```

> [!CAUTION]
> `break.py` は、**教材のタグが付いた練習用のリソース** だけを操作します。タグがない場合は中止します。ほかの SG やバケットを `break.py` と同じように変更しないでください。

## 4. 違反が見つかるまで待つ

数分（長いと 10 分程度）すると、ターミナル 1 の表示が変わります。

```text
■ AWS Config のルール（教材のタグ付きリソースだけを評価）
  restricted-ssh                    ★違反
  ...
■ 練習用のリソース
  セキュリティグループ              ★開いている  sg-0123456789abcdef0
```

その間に、次の 2 通のメールが届きます（届く順番は前後します）。

| 件名（英語） | どの道で届いたか | 内容 |
|---|---|---|
| `[HIGH] security alert: sg-0123…` | **CloudTrail** → (b) `dangerous-api` → notify | 「インターネット全体に SSH / RDP が開かれました」 |
| `[DRY_RUN] config restricted-ssh: sg-0123…` | **Config** → (a) `config-noncompliant` → remediate | 「DRY_RUN のため、ルール 1 個を消しませんでした」 |

> [!TIP]
> 同じ設定ミスを **2 つの道** で見つけていることに注目してください。CloudTrail（操作の記録）は「**だれが・いつ** 開けたか」がわかり、届くのも速いです。Config（設定の評価）は「**今、どういう状態か**」がわかり、操作の方法（コンソール・CLI・CloudFormation）にかかわらず見つけられます。

## 5. 監査ログを読む

ターミナル 2 で実行します。

```bash
python audit.py
```

```text
時刻           種類         結果       深刻度   対象                      内容
--------------------------------------------------------------------------------------------------------------
12/14 10:31:22 remediation  DRY_RUN    HIGH     sg-0123456789abcdef0      DRY_RUN のため、ルール 1 個を消しませんでした
12/14 10:24:05 alert        通知       HIGH     sg-0123456789abcdef0      セキュリティグループで、インターネット全体に SSH / RDP が開かれました
```

CloudWatch Logs でも確かめましょう。コンソールの **CloudWatch** → **ロググループ** → `/aws/lambda/security-auto-remediation-remediate` を開くと、1 行 1 JSON のログが見られます。

```json
{"message": "config event", "rule": "security-auto-remediation-restricted-ssh", "resourceType": "AWS::EC2::SecurityGroup", "resourceId": "sg-0123456789abcdef0", "compliance": "NON_COMPLIANT"}
{"message": "audit", "kind": "remediation", "action": "DRY_RUN", ...}
```

## 6. Config のタイムラインを見る

コンソールの **AWS Config** → **リソース** で、練習用の SG（`security-auto-remediation-practice`）を開き、**リソースのタイムライン** を見ます。

- **設定の変更**：いつ、どのルールが追加されたか（変更前と変更後の差分）
- **コンプライアンスの変化**：いつ「準拠」から「違反」に変わったか
- **CloudTrail のイベント**：その変更をした API の呼び出し（だれが）

> [!NOTE]
> このように「いつから違反だったか」をあとから追えることが、Config のもう 1 つの大きな価値です。監査（「その日、その設定はどうなっていたか」を説明すること）に使えます。

## 7. S3 と IAM の設定ミスも作る

```bash
python break.py s3
python break.py iam
```

```text
[s3]  securityautoremediation…practicebucket… のパブリックアクセスブロックを外しました（バケットは空・公開のポリシーなし）
[iam] security-auto-remediation-practice-user にアクセスキーを作りました（ID: AKIAXXXX…・秘密の値は捨てました）
[iam] security-auto-remediation-practice-user にインラインポリシー drill-deny-all（すべて拒否）を直接付けました
```

> [!NOTE]
> **公開はしていません**。外したのは「バケットのパブリックアクセスブロック」という **安全柵** だけで、バケットは空、公開するポリシーも付けていません。さらに、アカウント全体のパブリックアクセスブロック（多くのアカウントで有効）が残っていれば、公開はできません。Config のルール `s3-bucket-level-public-access-prohibited` は、**バケット単位の柵が外れていること** を見つけます。
> IAM のアクセスキーは、**秘密の値をだれも知らない** 鍵で、付けたポリシーは「**すべて拒否**」なので、権限は何も増えていません。

数分待つと、次のようになります。

| ルール | 結果 | 監査ログ |
|---|---|---|
| `s3-bucket-level-public-access` | ★違反 | `DRY_RUN`（直すはずだった） |
| `iam-user-no-policies` | ★違反 | `通知のみ`（このルールは自動では直さない） |
| `s3-public-read` | 準拠のまま | ―（公開のポリシーや ACL はないため） |

IAM のアクセスキーの作成は、06 章で扱う **us-east-1 からの転送** を通って、`[MEDIUM] security alert` のメールとしても届きます。

> [!IMPORTANT]
> 練習で作った設定ミスは、**05 章で自動修復で直す** ので、まだ戻さないでください。IAM の鍵とポリシーは自動では直さないので、08 章の `cleanup.py` で消します。

---

## ✅ チェックリスト

- [ ] `break.py ssh` のあと、`restricted-ssh` が「★違反」になった
- [ ] CloudTrail 経由と Config 経由の 2 通のメールが届いた
- [ ] `audit.py` で、`DRY_RUN` の記録を見つけた
- [ ] Config のリソースのタイムラインで、変更とコンプライアンスの変化を見た
- [ ] S3 と IAM の設定ミスも作り、IAM は「通知のみ」になったことを確かめた

## 💡 考えてみよう

- CloudTrail の通知（数十秒〜数分）と、Config の通知（数分〜十数分）では、届くまでの時間が違います。それぞれ、どんな場面で役に立つでしょうか。
- `s3-public-read` が「準拠」のままだったのはなぜでしょうか。パブリックアクセスブロックが外れているのに「準拠」でよいのでしょうか。

<details>
<summary>解答例</summary>

- **CloudTrail** は「操作した瞬間」を捉えるので、**すばやい通知** や「だれがやったか」の調査に向いています。ただし、操作の名前で判断するので、別の API（たとえば `ModifySecurityGroupRules`）で同じ設定にされると見逃すことがあります。**Config** は「結果の状態」を評価するので、どんな方法で変えられても見逃しにくく、**今の状態の確認・監査・自動修復のきっかけ** に向いています。両方を組み合わせると、速さと確実さの両方が得られます。
- `s3-bucket-public-read-prohibited` は、バケットポリシーや ACL などで **実際にだれでも読める状態か** を評価します。柵（ブロック）は外れていても、**公開する設定は何もない** ので「準拠」です。一方 `s3-bucket-level-public-access-prohibited` は **柵そのもの** を評価します。「今は公開されていない」と「うっかり公開できない状態になっている」は別のことで、安全のためには **柵も戻す** べきです。そのため、05 章ではこちらを自動修復の対象にしています。

</details>

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 自動で直す →](05-auto-remediation.md)

# 08 後片付け（必ず実施）

[← 07 人が承認して対処](07-approval-flow.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- 練習で作った設定ミスの残り（鍵・ポリシー・SG のルール・隔離）を片付けた
- `npx cdk destroy --all` で、2 つのスタックを削除した
- GuardDuty・Config・Security Hub を **CDK で有効にした場合・しなかった場合** の扱いを決め、実施した
- 翌日に、費用が増えていないことを確かめる

---

> [!CAUTION]
> **GuardDuty・AWS Config・Security Hub CSPM は、有効にしている間ずっと費用がかかります**。初めて有効にしたときの **30 日間の無料トライアル**（執筆時点）が終わると、**自動で有料** になります。ダミー EC2 の EBS も、止めていても費用がかかります。**実習が終わったら、その日のうちに** この章を実施してください。

![後片付けの流れ](../images/cleanup.svg)

## 1. 練習の残りを片付ける（先に必ず）

`tools` フォルダで、まず何が残っているかを見ます。

```bash
python cleanup.py
```

```text
予定: IAM: security-auto-remediation-practice-user のアクセスキー AKIAXXXX… を削除
予定: IAM: security-auto-remediation-practice-user のインラインポリシー drill-deny-all を削除

実際に片付けるには --yes を付けて実行してください。
```

片付けます。

```bash
python cleanup.py --yes
```

もう一度 `python cleanup.py` を実行し、「片付けるものはありません。」と表示されれば OK です。

> [!IMPORTANT]
> IAM ユーザーに **アクセスキーやインラインポリシーが残っていると、CloudFormation は IAM ユーザーを削除できず**、`cdk destroy` が `DELETE_FAILED` で止まります。必ず先に `cleanup.py --yes` を実行してください。

`audit.py --watch` や `status.py --watch` を動かしているターミナルは、**Ctrl + C** で止めておきます。

## 2. スタックを削除する

`infra` フォルダで実行します。

```bash
npx cdk destroy --all
```

確認が表示されたら `y` を入力します。**10〜15 分** ほどかかります。

`cdk destroy` で、次のものが消えます。

- 東京のスタック：Lambda 7 つ・Step Functions・EventBridge のルール 6 つ・SNS のトピック・DynamoDB のテーブル（監査ログごと）・練習用の SG・S3 バケット（中身ごと）・IAM ユーザー・ダミー EC2（EBS ごと）・隔離用 SG・VPC
- 東京のスタック（`enable〜` が **true** だったもの）：**GuardDuty のディテクター**（検出結果ごと）・**Config のレコーダーと配信チャネル**・Config の記録用バケット・**Security Hub CSPM**
- Config のルール 4 つ
- us-east-1 のスタック：転送ルール 2 つ
- 教材で作ったロググループ（保存期間 1 週間・`RemovalPolicy.DESTROY`）

> [!NOTE]
> 削除の途中で、`[HIGH] security alert` の **「GuardDuty が無効にされました」「AWS Config の記録が止められました」** などのメールが届くことがあります。`cdk destroy` が GuardDuty や Config を消す操作を、まだ消えていない EventBridge のルールが **正しく検知した** ものです。自分の操作なので心配いりません（本物の運用なら「予定された作業か」を確かめる、まさにその場面です）。

## 3. GuardDuty・Config・Security Hub の扱い

02 章の preflight の結果によって、やることが違います。

| `cdk.json` の設定 | `cdk destroy` のあと | やること |
|---|---|---|
| `true`（教材で有効にした） | **削除される**（無効になる） | 4 章の確認で、本当に消えたかを確かめる |
| `false`（前から有効だった） | **そのまま残る** | **何もしない**（もともとの監視を止めない） |

> [!WARNING]
> `false` だったもの（前から有効だった GuardDuty など）は、**自分や組織がもともと使っていたもの** です。教材の後片付けのために **無効にしないでください**。ただし、「この教材のためだけに、02 章より前に自分で手作業で有効にした」場合は、講師に確認してから、次の手順で無効にします。

手作業で無効にする場合（講師に確認してから）：

- **GuardDuty**：コンソールの **GuardDuty** → **設定** → **GuardDuty を無効にする**（検出結果も消えます）。一時的に止めるだけなら **停止（サスペンド）** もあります。
- **Config**：コンソールの **AWS Config** → **設定** → **記録を停止** → 必要ならレコーダーを削除。記録先の S3 バケットに残ったデータも、不要なら削除します。
- **Security Hub CSPM**：コンソールの **Security Hub CSPM** → **設定** → **全般** → **無効化**。

## 4. 消し残りを確かめる

コンソールで、リージョンが **東京** であることを確認して見ていきます。

- [ ] **CloudFormation**：`SecurityAutoRemediationStack` がない（us-east-1 に切り替えて `SecurityAutoRemediationGlobalStack` もない）
- [ ] **EC2** → **インスタンス**：`security-auto-remediation-dummy` が「終了済み」
- [ ] **EC2** → **ボリューム**：教材の EBS が残っていない
- [ ] **GuardDuty**：教材で有効にした人は「GuardDuty を使ってみる（有効にする）」の画面に戻っている
- [ ] **AWS Config** → **設定**：教材で作った人は、レコーダーがない
- [ ] **Security Hub CSPM**：教材で有効にした人は、有効にする前の画面に戻っている
- [ ] **S3**：名前に `practicebucket` や `configbucket` を含み、`securityautoremediation` で始まるバケットがない
- [ ] **CloudWatch** → **ロググループ**：`/aws/lambda/security-auto-remediation-` で始まるものがない

> [!NOTE]
> CDK が S3 の中身を消すために作った補助の Lambda のロググループ（`/aws/lambda/SecurityAutoRemediationSt-CustomS3AutoDeleteObj…` のような名前）が残ることがあります。残っていたら、選んで **削除** します（中身はごくわずかで、費用はほとんどかかりません）。
> SNS のメールの購読は、トピックと一緒に消えます。

削除が `DELETE_FAILED` で止まった場合は、09 章のトラブルシューティングを見てください。

## 5. 翌日に費用を確かめる

翌日（費用の反映には時間がかかります）に、コンソールの **Billing and Cost Management** → **Cost Explorer** で、サービスごとの費用を見ます。

- **GuardDuty・Config・Security Hub** の費用が、増え続けていないこと
- **EC2**（インスタンス・EBS）の費用が、増え続けていないこと

> [!TIP]
> 無料トライアルの残りの日数や、トライアル後の **見積もりの費用** は、GuardDuty と Security Hub CSPM のコンソールの **使用状況**（Usage）の画面で見られます（執筆時点）。トライアル中は請求額が 0 でも、**トライアル後にいくらかかるか** を見ておくと、本番での見積もりの練習になります。

---

## ✅ チェックリスト

- [ ] `cleanup.py --yes` を実行し、「片付けるものはありません」になった
- [ ] `npx cdk destroy --all` が 2 つのスタックとも成功した
- [ ] GuardDuty・Config・Security Hub を、preflight の結果に合わせて正しく扱った（前から有効だったものは止めていない）
- [ ] コンソールで、消し残りがないことを確かめた
- [ ] 翌日に Cost Explorer を確認する予定を立てた

## 💡 考えてみよう

- 「後片付けで GuardDuty を止める」ことは、教材では正しい操作ですが、本番のアカウントで同じことをしたら何が困るでしょうか。
- この章の手順の中で、本物の運用なら「変更の記録」や「事前の連絡」が必要な操作はどれでしょうか。

<details>
<summary>解答例</summary>

- 止めている間、**脅威を見つける人がいなくなります**。さらに GuardDuty を無効にすると **それまでの検出結果も消える** ので、あとで調べる手がかりも失います。攻撃者が足あとを消すために GuardDuty を止めることもあるので、本番では、メンバーのアカウントから止められないよう **組織で管理** し、止める操作そのものを **検知して知らせる**（この教材の (b) のルール）ようにします。
- **監視のサービスの無効化**（GuardDuty・Config・Security Hub）、**IAM ユーザーと鍵の削除**、**監査ログ（DynamoDB）の削除** です。監視を止める前には関係者に知らせ、監査ログは消す前に **保存期間のルール** に従って別の場所に残します（多くの会社で、監査の記録は 1 年以上保存する決まりがあります）。この教材では学習用なので、まとめて消しています。

</details>

[← 07 人が承認して対処](07-approval-flow.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

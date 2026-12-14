# 08 後片付け（必ず実施）

[← 07 切り替え訓練](07-failover-drill.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- 擬似障害のスイッチを戻し、訓練の記録を保存した
- **リカバリーポイント** と **リストアしたテーブル** を、先に片付けた
- `npx cdk destroy --all` で、3 つのスタックを削除した
- **東京と大阪の両方** で、消し残りがないことを確かめた
- 翌日に、費用が増えていないことを確かめる

---

> [!CAUTION]
> **AWS Backup のリカバリーポイント**・**Route 53 のヘルスチェックとホストゾーン**・**DynamoDB の PITR**・**S3 の古いバージョン** は、残しておくだけで費用がかかります。ヘルスチェックは、東京の API を呼び続けます。**実習が終わったら、その日のうちに** この章を実施してください。

![後片付けの流れ](../images/cleanup.svg)

## 1. スイッチを戻し、記録を保存する

`tools` フォルダで実行します。

```bash
python failover.py recover --yes
```

`rto_timer.py watch` を動かしているターミナルは、**Ctrl + C** で止めます。

訓練の記録（`tools/.drill/` の中の `rto-*.md` など）と、自分で書いた `my-runbook.md`・`drill-record-*.md` は、提出や振り返りに使うので、必要なら別の場所に保存しておきましょう。

## 2. リカバリーポイントとリストアしたテーブルを片付ける（先に必ず）

まず、何が残っているかを見ます（何も消しません）。

```bash
python cleanup.py
```

```text
予定: リカバリーポイントを削除  backup-dr-drill-tokyo-vault  12/15 10:21:05 作成  状態 COMPLETED
予定: リカバリーポイントを削除  backup-dr-drill-tokyo-vault  12/16 03:04:11 作成  状態 COMPLETED
予定: リカバリーポイントを削除  backup-dr-drill-osaka-vault  12/15 10:21:05 作成  状態 COMPLETED
予定: リカバリーポイントを削除  backup-dr-drill-osaka-vault  12/16 03:04:11 作成  状態 COMPLETED
予定: テーブルを削除  backup-dr-drill-reservations-restored-1215-110305（ap-northeast-1）
予定: テーブルを削除  backup-dr-drill-reservations-dr（ap-northeast-3）
予定: 擬似障害のスイッチ /backup-dr-drill/maintenance-mode を off にする

（予定だけ表示しました）実際に片付けるには --yes を付けて実行してください。
```

片付けます。

```bash
python cleanup.py --yes
```

```text
  削除を始めました: backup-dr-drill-tokyo-vault …
  ...
ボールトが空になるのを待っています（数十秒〜数分）…
  12:41:10  残り 2 個
ボールトは空になりました。08 章の cdk destroy に進めます。
```

### なぜ先に消すのか

> [!IMPORTANT]
> **ボールトの中にリカバリーポイントが 1 つでも残っていると、AWS Backup はボールトを削除できません**。CDK で `RemovalPolicy.DESTROY` にしていても、CloudFormation はボールトの削除に失敗し、`cdk destroy` が **`DELETE_FAILED`** で止まります（エラーには「Backup vault cannot be deleted because it contains recovery points」のような内容が出ます）。
>
> これは、**バックアップを守るための安全装置** です。「スタックを消したら、バックアップも全部消えた」という事故を防ぐため、リカバリーポイントは **意識して消さないと消えない** ようになっています。本番では、この性質のおかげで、インフラを作り直してもバックアップが残ります。

ほかにも注意することがあります。

- **毎日 3:00 のバックアップ** が、片付けの途中で新しく作られることがあります。`cdk destroy` の直前に、もう一度 `python cleanup.py` で「片付けるものはありません」を確かめましょう。
- 作成中（`CREATING`）のリカバリーポイントは消せません。終わるのを待ってから、もう一度 `cleanup.py --yes` を実行します。
- **大阪のボールト** のコピーも、忘れずに消えていることを確かめます（コンソールで、リージョンを大阪に切り替えて見ます）。
- `restore.py` で作ったテーブルは **CloudFormation の管理の外** なので、`cdk destroy` では消えません。`cleanup.py` が、教材の名前（`...-restored-...`・`...-reservations-dr`）のテーブルだけを消します。

> [!WARNING]
> もし自分で **Vault Lock** を設定してしまった場合、リカバリーポイントを消せず、`cleanup.py` が失敗します。ガバナンスモードなら、権限のある人がロックを外せます。**コンプライアンスモードで猶予期間を過ぎていたら、保持期間が終わるまで消せません**。すぐに講師に相談してください（04 章）。

## 3. スタックを削除する

`infra` フォルダで実行します。

```bash
npx cdk destroy --all
```

確認が表示されたら `y` を入力します。**DNS → 東京 → 大阪** の順に消え、合わせて **15〜25 分** ほどかかります。

> [!NOTE]
> `BackupDrDrillDnsStack` の削除は、VPC の中の Lambda のネットワークインターフェース（ENI）が解放されるのを待つため、**10〜20 分以上** かかることがあります。止まっているように見えても、待ってください。

> [!IMPORTANT]
> `cdk.json` の `primaryApiHost`・`drApiHost` を **空にしてから** `cdk destroy --all` を実行すると、`BackupDrDrillDnsStack` がアプリに現れないため、**削除されずに残ります**。その場合は、コンソールの **CloudFormation**（リージョンは **大阪**）で `BackupDrDrillDnsStack` を選んで **削除** してください。

`cdk destroy` で、次のものが消えます。

- 大阪の DNS のスタック：ヘルスチェック・プライベートホストゾーンとレコード・DNS の確認役・VPC
- 東京のスタック：予約 API・予約のテーブル（PITR ごと）・サイトのバケット（古い版も含めて中身ごと）・スイッチ・バックアッププラン・ボールト・ロール
- 大阪のスタック：待機中の API・ボールト・レプリカのバケット（中身ごと）・ロール
- 教材で作ったロググループ（保存期間 1 週間・`RemovalPolicy.DESTROY`）

> [!NOTE]
> PITR が有効なテーブルを削除すると、DynamoDB が **削除の直前の状態のシステムバックアップ** を一定期間残すことがあります（執筆時点）。DynamoDB のコンソールの **バックアップ** で見つかったら、不要なら削除してください（AWS Backup の高度な機能が有効な場合は、AWS Backup の画面に出ることもあります）。

## 4. 消し残りを確かめる

コンソールで、**東京と大阪の両方** を確かめます（右上のリージョンを切り替えます）。

**東京（ap-northeast-1）**

- [ ] **CloudFormation**：`BackupDrDrillPrimaryStack` がない
- [ ] **DynamoDB** → **テーブル**：`backup-dr-drill-` で始まるテーブルがない
- [ ] **AWS Backup** → **バックアップボールト**：`backup-dr-drill-tokyo-vault` がない
- [ ] **AWS Backup** → **バックアッププラン**：`backup-dr-drill-daily` がない
- [ ] **S3**：`backup-dr-drill-site-` で始まるバケットがない（S3 の一覧はすべてのリージョンのバケットが出ます）
- [ ] **CloudWatch** → **ロググループ**：`/aws/lambda/backup-dr-drill-` で始まるものがない

**大阪（ap-northeast-3）**

- [ ] **CloudFormation**：`BackupDrDrillDrStack`・`BackupDrDrillDnsStack` がない
- [ ] **DynamoDB**：`backup-dr-drill-reservations-dr` がない
- [ ] **AWS Backup** → **バックアップボールト**：`backup-dr-drill-osaka-vault` がない
- [ ] **VPC**：`backup-dr-drill-dns-vpc` がない
- [ ] **CloudWatch** → **ロググループ**：`/aws/lambda/backup-dr-drill-` で始まるものがない

**グローバル**

- [ ] **Route 53** → **ヘルスチェック**：`backup-dr-drill-primary-api` がない
- [ ] **Route 53** → **ホストゾーン**：`minamo-drill.internal` がない
- [ ] **IAM** → **ロール**：`backup-dr-drill-backup-role-` で始まるものがない

> [!NOTE]
> CDK が S3 の中身を消すために作った補助の Lambda のロググループ（`/aws/lambda/BackupDrDrillPrimaryStack-CustomS3AutoDeleteObj…` のような名前）が、東京・大阪に残ることがあります。残っていたら、選んで **削除** します（中身はごくわずかです）。

削除が `DELETE_FAILED` で止まった場合は、09 章のトラブルシューティングを見てください。

## 5. 翌日に費用を確かめる

翌日（費用の反映には時間がかかります）に、コンソールの **Billing and Cost Management** → **Cost Explorer** で、サービスごとの費用を見ます。

- **AWS Backup**（バックアップの保管・コピー）の費用が、増え続けていないこと
- **Route 53**（ヘルスチェック・ホストゾーン）の費用が、増え続けていないこと
- **データ転送**（リージョン間）の費用が、ごくわずかであること

> [!TIP]
> Route 53 のホストゾーンは **月単位** の料金です。料金ページには、作ってから短い時間（執筆時点では 12 時間以内）で削除したホストゾーンには料金がかからない、という説明があります。最新の条件は公式の料金ページで確かめてください。

---

## ✅ チェックリスト

- [ ] `failover.py recover --yes` でスイッチを off にした
- [ ] `cleanup.py --yes` を実行し、「片付けるもの…はありません」になった
- [ ] `npx cdk destroy --all` が 3 つのスタックとも成功した
- [ ] 東京・大阪・グローバル（Route 53・IAM）の消し残りがないことを確かめた
- [ ] 翌日に Cost Explorer を確認する予定を立てた

## 💡 考えてみよう

- 「ボールトにリカバリーポイントが残っていると、ボールトを削除できない」という AWS Backup の性質は、本番の運用ではどんな事故を防いでいるでしょうか。
- この章の手順の中で、本番なら「だれかの承認」や「記録」が必要な操作はどれでしょうか。

<details>
<summary>解答例</summary>

- 例：インフラのコード（CDK・CloudFormation）を作り直すときや、間違えて `cdk destroy` を実行したときに、**バックアップまで一緒に消える** 事故を防ぎます。攻撃者がスタックを消しても、バックアップは残ります。さらに Vault Lock やボールトのアクセスポリシーを組み合わせると、「バックアップを消す」操作そのものを、限られた人にしかできないようにできます。
- **リカバリーポイントの削除**（二度と戻せなくなる）、**テーブル・バケットの削除**、**Route 53 のヘルスチェックの削除**（切り替えのしくみが止まる）です。本番では、バックアップの削除は **保持期間のルールと承認** に従い、だれが・いつ・どのリカバリーポイントを消したかを記録します（AWS Backup の操作は CloudTrail に記録されます）。

</details>

[← 07 切り替え訓練](07-failover-drill.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

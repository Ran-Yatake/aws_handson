# 05 誤削除から戻そう

[← 04 バックアップを取る](04-backup.md) ｜ [目次](../README.md) ｜ [次へ：06 大阪へ戻す →](06-cross-region.md)

## この章のゴール

- 「**別名に戻して → 確かめて → 足りない分だけ書き戻す**」という、安全なリストアの手順で予約を戻した
- **PITR** と **AWS Backup** の両方でリストアし、**RPO・かかった時間・手間** を比べた
- S3 の **誤削除（削除マーカー）** と **上書き** を、バージョニングで戻した
- **レプリケーションが壊れた中身も運ぶ** ことを確かめた

---

> [!CAUTION]
> この章の `break.py` は、**教材のテーブルとバケットのデータを本当に消したり書き換えたり** します。スタックの出力にある名前と `Project=backup-dr-drill` のタグを確かめてから動きますが、**自分の学習用のアカウントでだけ** 実行してください。

## 1. 戻し方の流れ

![誤削除から戻す流れ](../images/restore-flow.svg)

DynamoDB の PITR も AWS Backup も、**元のテーブルに上書きはできません**。必ず **新しい名前のテーブル** に戻ります。これは不便に見えますが、安全のためでもあります。

- 戻した結果が **本当に正しいか** を、本番に触る前に確かめられる
- 事故のあとに入った **新しい予約** を、古い状態で消してしまわずに済む

そこで、次の 3 段で戻します。

1. **別名に戻す**：`restore.py pitr` または `restore.py backup`
2. **確かめる**：`verify.py table --name <戻したテーブル>`（ベースラインと比べる）
3. **書き戻す**：`restore.py copy-back`（本番に「足りない・中身が違う」予約だけを書く）

> [!TIP]
> 本番では、3. の代わりに「アプリの設定を、戻したテーブルの名前に切り替える」方法もあります。ただし、新しいテーブルには **PITR・タグ・アラーム・IAM の権限・自動スケーリング** などの設定が付いていないことが多い（執筆時点）ので、付け直す手間がかかります。

## 2. 準備：訓練の記録を始める

この章の訓練も記録しておきましょう。`templates/drill-record.md` をコピーして `my-drill-record-05.md` などの名前にし、時刻をメモしながら進めます。

ベースラインが最新であることを確かめます（03 章の最後で `verify.py baseline` を実行していれば OK）。

```bash
python verify.py table
```

「[OK] 一致」であれば準備完了です。

## 3. 事故その 1：予約を誤って削除する

```bash
python break.py delete-items --count 30
```

```text
予定: backup-dr-drill-reservations から予約を 30 件削除（例: R-00017, R-00154, R-00088, …）

（予定だけ表示しました）実際に削除するには --yes を付けて実行してください。
```

`--yes` を付けないと、何もしません。確かめたら、本当に消します。

```bash
python break.py delete-items --count 30 --yes
```

```text
削除しました（12/15 10:40:12 の直前の状態に戻せば元どおりです）
```

サイトを再読み込みして、件数が減ったことを見ましょう。`verify.py` でも確かめます。

```bash
python verify.py table
```

```text
  件数                     201         171
  足りない: 30  中身が違う: 0  増えた: 0
    足りないの例: R-00017, R-00031, ...
  結果: [NG] 不一致  テーブルはベースラインと違います
```

## 4. PITR で戻す

事故の **直前** の状態を、別名のテーブルに戻します。`--before-break` は、`break.py` が記録した時刻の 30 秒前に戻します。

```bash
python restore.py pitr --before-break
```

事故から 5 分たっていないと、次のように表示されます。

```text
戻したい時刻      : 12/15 10:39:42
戻せるいちばん古い: 12/15 09:58:10
戻せるいちばん新しい: 12/15 10:36:30（ふつう、いまの約 5 分前）
戻したい時刻が、まだ戻せる範囲に入っていません。あと 222 秒ほど待ってから、もう一度実行してください。
```

> [!NOTE]
> PITR は、**直近の約 5 分はまだ戻せません**。この待ち時間も、実際の対応では RTO に入ります。待っている間に「次の手順」と「お客さまへの連絡」を準備するのが、現場の動き方です。

時間をおいて、もう一度実行します。

```text
（戻したい時刻などの表示は省略）

backup-dr-drill-reservations の 12/15 10:39:42 の状態を、新しいテーブル backup-dr-drill-reservations-restored-1215-104512 に戻します
  10:45:13  テーブル backup-dr-drill-reservations-restored-1215-104512: CREATING
  10:52:44  テーブル backup-dr-drill-reservations-restored-1215-104512: ACTIVE
  かかった時間: 451 秒

次は: python verify.py table --name backup-dr-drill-reservations-restored-1215-104512
```

PITR のリストアは、データが少なくても **数分〜十数分** かかります。表示どおりに確かめましょう。

```bash
python verify.py table --name backup-dr-drill-reservations-restored-1215-104512
```

「[OK] 一致」なら、戻したテーブルは事故の前と同じです。

### 書き戻す

```bash
python restore.py copy-back --from backup-dr-drill-reservations-restored-1215-104512
```

```text
backup-dr-drill-reservations-restored-1215-104512（ap-northeast-1） → backup-dr-drill-reservations（ap-northeast-1）
  本番にない予約     : 30 件（書き戻す）
  本番と中身が違う予約: 0 件（書き戻す）
  本番にだけある予約 : 0 件（触らない）

（予定だけ表示しました）実際に書き戻すには --yes を付けて実行してください。
```

予定を確かめてから、`--yes` を付けて実行し、最後にもう一度確かめます。

```bash
python restore.py copy-back --from backup-dr-drill-reservations-restored-1215-104512 --yes
python verify.py table
```

「[OK] 一致」になれば、誤削除からの復旧は完了です。

> [!IMPORTANT]
> **「本番にだけある予約」は触りません**。事故のあとにお客さまが入れた予約（サイトから試しに 1 件作ってみましょう）は、戻したテーブルにはありません。もし「戻したテーブルで本番を丸ごと置き換える」と、その予約が消えてしまいます。これが、別名に戻して「足りない分だけ」書き戻す理由です。

## 5. 事故その 2：データ破損を AWS Backup で戻す

今度は、消すのではなく **中身を壊し** ます。

```bash
python break.py corrupt-items --count 20 --yes
python verify.py table
```

```text
  足りない: 0  中身が違う: 20  増えた: 0
```

サイトを見ると、お名前が「???」、状態が「BROKEN」の予約があります。

今度は **AWS Backup**（04 章で取ったリカバリーポイント）から戻してみましょう。

```bash
python restore.py backup
```

```text
リカバリーポイント: 12/15 10:21 作成（…recovery-point:abcd1234）
リストア先        : backup-dr-drill-reservations-restored-1215-110305（ap-northeast-1）
リストアのジョブを始めました: 9f8e7d6c-....
  11:03:06  リストア: PENDING
  11:03:21  リストア: RUNNING
  11:09:52  リストア: COMPLETED
  ...
```

確かめます。

```bash
python verify.py table --name backup-dr-drill-reservations-restored-1215-110305
```

ここで、**完全には一致しない** かもしれません。たとえば、04 章のバックアップのあとに、サイトから予約を作っていたら、その予約は **バックアップにはありません**（「足りない」に出ます）。これが **RPO** です。バックアップの時点より後のデータは、バックアップからは戻りません。

壊れた 20 件は、バックアップの時点の正しい中身で戻せます。

```bash
python restore.py copy-back --from backup-dr-drill-reservations-restored-1215-110305 --yes
python verify.py table
```

> [!WARNING]
> `copy-back` は「中身が違う予約」を、戻したテーブルの中身で **上書き** します。バックアップのあとに **正しく更新された予約**（例：お客さまが人数を変えた）があると、古い中身に戻ってしまいます。本番では、`updatedAt`（更新日時）を見て「事故の時刻より前に更新されたものだけ戻す」など、**どれを正とするか** を決めてから書き戻します。`--only-missing`（足りないものだけ）という選択肢もあります。

## 6. PITR と AWS Backup を比べる

2 つの事故の記録（`tools/.drill/restore-log.json`）と、自分のメモから、表を埋めてみましょう。

| | PITR（事故その 1） | AWS Backup（事故その 2） |
|---|---|---|
| 戻せた時点 | 事故の 30 秒前 | 04 章のバックアップの時刻 |
| 失ったデータ（RPO） | ほぼなし | バックアップのあとの変更 |
| 待ち時間（すぐ戻せたか） | 約 5 分待った | 待ちなし |
| リストアにかかった時間 | （記入）分 | （記入）分 |
| 大阪で使えるか | × | ○（コピーがあれば） |

## 7. S3 のファイルを戻す

![S3 のバージョニングとレプリケーション](../images/s3-versioning.svg)

### 誤削除

```bash
python break.py delete-objects --prefix notices/ --yes
python verify.py bucket
```

お知らせのファイルが 3 個「足りない」になります。でも、バージョニングが有効なので、実際には **削除マーカー** という「消した印」が、いちばん新しい版として付いただけです。コンソールの S3 で、**バージョンの表示** をオンにして見てみましょう。

大阪のレプリカはどうでしょうか。

```bash
python verify.py bucket --region osaka
```

大阪は **[OK] 一致** のはずです。削除マーカーを送らない設定（`deleteMarkerReplication: false`）なので、大阪には残っています。

東京を戻します。削除マーカーを消すと、1 つ前の版が「いまの版」に戻ります。

```bash
python restore.py s3-undelete --prefix notices/ --yes
python verify.py bucket
```

### 上書き

```bash
python break.py overwrite-object --key index.html --yes
```

サイトを再読み込みすると、「（訓練）ページが壊れました」と表示されます。大阪も見てみましょう（レプリケーションに数十秒〜数分かかります）。

```bash
python verify.py bucket --region osaka
```

今度は大阪も **中身が違う** になります。**上書き（新しい版）は、そのまま大阪へ届く** からです。レプリケーションは、壊れた中身も運びます。

東京を、1 つ前の版に戻します。

```bash
python restore.py s3-rollback --key index.html --yes
python verify.py bucket
python verify.py bucket --region osaka
```

`s3-rollback` は、古い版を **コピーして新しい版として置く** ので、その新しい版が大阪にも届き、両方とも元に戻ります（壊れた版も履歴に残ります）。

> [!NOTE]
> 古い版は、ライフサイクルのルールで **7 日後** に消えます。それより前の事故には気づけないと戻せない、ということです。本番では、気づくまでの時間を考えて日数を決めます。

## 8. 戻したテーブルの扱い

戻したテーブル（`...-restored-...`）は、**CloudFormation の管理の外** にあり、`cdk destroy` では消えません。役目が終わったら消しておきましょう（消し忘れても、08 章の `cleanup.py` がまとめて消します）。

```bash
python restore.py drop --name backup-dr-drill-reservations-restored-1215-104512 --yes
```

---

## ✅ チェックリスト

- [ ] 誤削除の 30 件を、PITR → 確かめる → 書き戻す の流れで戻した
- [ ] データ破損の 20 件を、AWS Backup から戻した
- [ ] PITR と AWS Backup の違い（戻せる時点・待ち時間・大阪で使えるか）を表にまとめた
- [ ] S3 の誤削除を `s3-undelete` で、上書きを `s3-rollback` で戻した
- [ ] 大阪のレプリカが、削除では無事で、上書きでは壊れたことを確かめた
- [ ] 最後に `verify.py table` と `verify.py bucket` が一致（または、ほぼ一致）になった

## 💡 考えてみよう

- `copy-back` は、本番のテーブルに直接書き込みます。この作業を、本番で「安全に」行うには、ほかに何を準備すればよいでしょうか。
- 「事故に気づいたのが 10 日後だった」としたら、この教材の設定（PITR 7 日・AWS Backup 3 日・S3 の古い版 7 日）では、戻せるでしょうか。

<details>
<summary>解答例</summary>

- 例：書き戻す前に **本番のテーブルのバックアップをもう 1 つ取る**（書き戻しに失敗しても戻れるように）、**書き戻す件数と中身を、別の人が確認する**（2 人で確認）、アプリを **メンテナンスモード** にして書き込みを止める、**書き戻しの手順を手順書にして、ふだんから訓練しておく**、作業の記録（いつ・だれが・何件）を残す、など。
- **戻せません**。PITR は 7 日、AWS Backup は 3 日、S3 の古い版は 7 日で消えるので、10 日前の正しい状態はどこにも残っていません。本番では、「**事故に気づくまでに何日かかりうるか**」を考えて保持期間を決めます。データの破損は、すぐには気づかれないことが多い（月末の集計で初めて気づく、など）ので、毎日のバックアップとは別に、**週ごと・月ごとのバックアップを長く残す** のが一般的です。

</details>

[← 04 バックアップを取る](04-backup.md) ｜ [目次](../README.md) ｜ [次へ：06 大阪へ戻す →](06-cross-region.md)

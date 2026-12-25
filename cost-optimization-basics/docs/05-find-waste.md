# 05 無駄を探す：わざと作って、見つけて、消す

[← 04 見積もりと購入オプション](04-pricing-options.md) ｜ [目次](../README.md) ｜ [次へ：06 設計で減らす →](06-redesign.md)

## この章のゴール

- よくある 4 つの無駄を **わざと作り**、コンソールとツールの両方で見つけた
- 見つけたものを **自分で確かめてから** 消した
- **Compute Optimizer・Trusted Advisor・Cost Optimization Hub** の役割の違いを言える

---

> [!WARNING]
> この章で作る **Elastic IP** と **EBS ボリューム** は、**置いているだけで課金** されます。金額は 1 日あたり約 0.12 USD（十数円）と小さいですが、忘れると 1 か月で数 USD になります。**4 の削除まで、続けて行ってください**。途中でやめるときは、先に 4 を行います。

![無駄は、こうして生まれる](../images/waste-map.svg)

## 1. わざと無駄を作る

右上のリージョンが **東京** であることを確かめてください。4 つとも、次のタグを付けます（ロググループは名前だけでも構いません）。

| キー | 値 |
|---|---|
| `Project` | `cost-optimization-basics` |
| `Environment` | `dev` |
| `System` | `tracking` |

### ① どこにも付いていない EBS ボリューム

1. **EC2** → 左のメニューの **Elastic Block Store** → **ボリューム** → **ボリュームの作成** を押します。
2. 次のように入力します。

   | 項目 | 値 |
   |---|---|
   | ボリュームタイプ | **汎用 SSD (gp2)** |
   | サイズ | `1` GiB |
   | アベイラビリティーゾーン | `ap-northeast-1a` |
   | タグ | 上の 3 つ ＋ `Name` = `hayabusa-unused-volume` |

3. **ボリュームの作成** を押し、状態が **使用可能**（available）になるのを待ちます。

> [!NOTE]
> **使用可能** は「正常に使えます」ではなく、「**どのインスタンスにも付いていない**」という意味です。付いているものは **使用中**（in-use）になります。

### ② スナップショット

1. ボリュームの一覧で `hayabusa-unused-volume` を選び、**アクション** → **スナップショットの作成** を押します。
2. 説明に `hayabusa before migration` と入れ、上の 3 つのタグと `Name` = `hayabusa-old-snapshot` を付けて作成します。

### ③ 使われていない Elastic IP

1. **ネットワーク & セキュリティ** → **Elastic IP** → **Elastic IP アドレスを割り当てる** を押します。
2. 設定は既定のまま、上の 3 つのタグと `Name` = `hayabusa-unused-eip` を付けて **割り当て** を押します。**どこにも関連付けません**。

### ④ 保持期間のないロググループ

1. **CloudWatch** → **ログ** → **ロググループ**（Log groups）→ **ロググループを作成** を押します。
2. 名前に `/hayabusa/old-app` と入れます。**保持期間の設定** は **失効しない**（Never expire）のままにして、作成します。

## 2. コンソールで見つける

作ったことを忘れたつもりで、探してみましょう。

| 探すもの | 場所 | 見つけ方 |
|---|---|---|
| 未アタッチの EBS | EC2 → ボリューム | フィルターで **ボリュームの状態 = available** |
| 未使用の Elastic IP | EC2 → Elastic IP | **関連付けられたインスタンス** と **関連付け ID** が空 |
| 古いスナップショット | EC2 → スナップショット | **開始済み** の列で並べ替え、古い順に見る |
| 期限のないログ | CloudWatch → ロググループ | **保持** の列が **失効しない** |

> [!TIP]
> EC2 の画面は **リージョンごと** です。ほかのリージョンに忘れ物がないかは、検索欄で **EC2 Global View** を開くと、全リージョンのインスタンスやボリュームなどの数をまとめて見られます。

## 3. ツールで見つける

### 3-1. まず、はやぶさ運送の台帳で

```bash
cd cost-optimization-basics/tools
python find_waste.py --sample
```

```text
■ 架空の「はやぶさ運送」の台帳（2026-11-30 時点）

■ どこにも付いていない EBS ボリューム: 3 件
  ★ vol-sample-0901  (名前なし)  200 GB gp2  約 24.00 USD/月
  ★ vol-sample-0902  old-migration  200 GB gp2  約 24.00 USD/月
  ★ vol-sample-0903  test-please-delete  200 GB gp2  約 24.00 USD/月

■ 使われていない Elastic IP: 3 件
  ★ eipalloc-sample-01  old-web  約 3.65 USD/月
…
■ 停止スケジュールのない開発用インスタンス（Environment=dev で AutoStop タグなし）: 5 件
…
見直しの候補: 29 件、金額の目安 185.29 USD/月（練習用の単価で計算）
```

03 章で見た「タグなし」の費用の正体が、ここで分かります。

### 3-2. 自分のアカウントで

02 章のとおりに AWS CLI でサインインした状態で実行します。いま作ったスナップショットも見つかるように、`--snapshot-days 0` を付けます。

```bash
python find_waste.py --snapshot-days 0
```

`hayabusa-unused-volume`・`hayabusa-unused-eip`・`hayabusa-old-snapshot`・`/hayabusa/old-app` の 4 つが表示されれば成功です。ほかの教材の消し忘れが見つかることもあります。

> [!IMPORTANT]
> `find_waste.py` は **読むだけ** で、削除の機能はありません。使うのは EC2 と CloudWatch Logs の一覧を読む API だけです。**「使われていないように見える」と「本当に要らない」は違う** ので、消す判断は人がします。

ツールの中身も見てみましょう。`tools/find_waste.py` の `check` 関数では、たとえば「状態が `available` のボリューム」を未アタッチと判断しています。

```python
if x["type"] == "volume" and x["state"] == "available":
```

### 3-3. CLI で確かめる（確認用）

```bash
aws ec2 describe-volumes --filters Name=status,Values=available --query "Volumes[].[VolumeId,Size,VolumeType]" --output table
aws ec2 describe-addresses --query "Addresses[?AssociationId==null].[PublicIp,AllocationId]" --output table
```

PowerShell・bash のどちらでも、このまま動きます。

## 4. 確かめてから消す

本番では、消す前に次のことを確かめます。

| 確かめること | 方法 |
|---|---|
| だれのものか | タグ、CloudTrail（作った人の記録）、チームに聞く |
| 本当に使っていないか | アタッチの履歴、メトリクス、最後のログの日時 |
| 消した後に戻せるか | EBS は **スナップショットを取ってから** 消す。**解放した Elastic IP は、同じものに戻せないことがある** |
| 決まりで残す必要はないか | 法律や社内の保存期間 |

今回は自分で作ったものなので、そのまま消します。

1. **ロググループ**：`/hayabusa/old-app` は、まず **保持期間を直す** 練習をします。選んで **アクション** → **保持設定を編集** → **1 週間 (7 日)** → **保存**。一覧の **保持** が変わったのを確かめてから、**アクション** → **ロググループの削除** を押します。
2. **Elastic IP**：`hayabusa-unused-eip` を選び、**アクション** → **Elastic IP アドレスの解放** → **解放** を押します。
3. **EBS ボリューム**：`hayabusa-unused-volume` を選び、**アクション** → **ボリュームの削除** を押します。
4. **スナップショット**：`hayabusa-old-snapshot` を選び、**アクション** → **スナップショットの削除** を押します。
5. もう一度 `python find_waste.py --snapshot-days 0` を実行し、`hayabusa` のものが **0 件** になったのを確かめます。

> [!NOTE]
> ボリュームを消しても、**スナップショットは残ります**。逆に、スナップショットを消しても、ボリュームはそのままです。スナップショットは **変更のあった部分だけ** を保存する（増分）ので、1 つ消しても、減る金額は「表示サイズ × 単価」より小さいことがあります。

### 無駄を生まないしくみ

| 無駄 | 予防するしくみ |
|---|---|
| 未アタッチの EBS | インスタンスの **終了時に削除**（Delete on termination）を有効にする |
| 古いスナップショット | **Amazon Data Lifecycle Manager** や **AWS Backup** で、世代数・期限を決めて自動で消す |
| 未使用の Elastic IP | そもそも使わない（ALB や、プライベートサブネット ＋ Session Manager） |
| 期限のないログ | ロググループを作るときに保持期間を決める（CDK では 07 章のように書く） |
| だれのものか分からない | 作るときのタグを必須にする（Organizations の **タグポリシー** など） |

## 5. AWS が見つけてくれるサービス

| サービス | 何をするか | 使えるようになるまで（執筆時点） | 料金 |
|---|---|---|---|
| **AWS Compute Optimizer** | EC2・EBS・Lambda・RDS などの **適切なサイズ** と、**使われていないもの** を提案 | オプトインが必要。EC2 は過去 14 日のうち **30 時間以上** のメトリクス。未アタッチの EBS は **32 日間** 付いていないとき | 基本は無料 |
| **Cost Optimization Hub** | Compute Optimizer や Savings Plans などの提案を **1 か所にまとめ**、重なりを除いて節約額を見せる | 有効化が必要。取り込みに最大 24 時間 | 追加料金なし |
| **AWS Trusted Advisor** | コスト・セキュリティ・耐障害性などの **ベストプラクティスの点検** | コストの項目を使うには、**有料のサポートプラン** が必要 | サポートプランの料金 |

> [!NOTE]
> **サポートプランの変更**：Developer・Business・Enterprise On-Ramp の各プランは、**2027 年 1 月 1 日に終了** すると案内されています（執筆時点。一部のリージョンを除く）。後継は **Business Support+**・**Enterprise Support**・**Unified Operations** です。古い教材や問題集の「Business サポート以上で、Trusted Advisor の全項目が使える」は、**Business Support+ 以上** と読み替えてください。無料のベーシックサポートで使えるのは、サービスの制限（クォータ）と、セキュリティ・耐障害性の一部の項目です。

### 画面を見てみよう（任意）

1. **請求とコスト管理** → **Cost Optimization Hub** を開きます。有効にする画面が出たら、**このアカウントだけ** を選んで有効にできます。
2. 検索欄で **Compute Optimizer** を開き、**オプトイン** の画面を確かめます。
3. どちらも、データがたまるまで **提案は出ません**。学習用のアカウントでは「まだない」のがふつうです。

> [!TIP]
> 有効にしても、リソースが勝手に変更されることはありません（提案だけです）。どちらも、ほかの AWS サービスの情報を読むための **サービスリンクロール** が作られます。Compute Optimizer の **拡張インフラストラクチャメトリクス** は有料なので、有効にしないでください。

**提案をうのみにしない** ことも大切です。CPU の使用率が低くても、メモリをたくさん使っていたり、月末だけ忙しかったりします。EC2 の **メモリ** の使用率は、CloudWatch エージェントを入れないと分かりません（[CloudWatch の入門編](../../cloudwatch-monitoring/README.md)）。

---

## ✅ チェックリスト

- [ ] 4 つの無駄を作り、コンソールで見つけた
- [ ] `find_waste.py` で、自分のアカウントの無駄を見つけた
- [ ] 4 つとも削除し、`hayabusa` のものが 0 件になった
- [ ] Compute Optimizer・Cost Optimization Hub・Trusted Advisor の違いを言える

## 💡 考えてみよう

- はやぶさ運送の `test-please-delete`（200 GB の EBS）は、名前のとおり消してよいでしょうか。
- 開発用サーバー `tracking-dev-1` の CPU 使用率が、2 週間の平均で 3% でした。すぐに小さいサイズに変えてよいでしょうか。

<details>
<summary>解答例</summary>

- 名前だけでは決められません。作った人を CloudTrail やチームで確かめ、わからなければ **スナップショットを取ってから** 削除し、一定の期間（たとえば 30 日）何も起きなければスナップショットも消します。EBS は 24 USD/月ですが、スナップショット（標準）は同じサイズでも 10 USD/月以下で、待っている間の費用も下がります。
- **最大値**（ピーク）と **メモリ** を確かめてからにします。平均 3% でも、朝のビルドで 90% になっているかもしれません。使っていない時間が長いなら、サイズを下げる前に **止める**（06 章）ほうが効果が大きいこともあります。

</details>

## 📝 SAA 試験のポイント

- **未使用の Elastic IP** にも課金される（執筆時点では、使用中のパブリック IPv4 にも同じ単価で課金）。
- インスタンスを終了しても、**終了時に削除** が無効の EBS は残り、課金が続く。
- 適切な **サイズの提案 → Compute Optimizer**、**ベストプラクティスの点検 → Trusted Advisor**、**提案の一元化 → Cost Optimization Hub**。
- スナップショットは **増分** で、世代管理の自動化は **Data Lifecycle Manager** か **AWS Backup**。
- CloudWatch Logs の保持期間の既定は **失効しない**。

[← 04 見積もりと購入オプション](04-pricing-options.md) ｜ [目次](../README.md) ｜ [次へ：06 設計で減らす →](06-redesign.md)

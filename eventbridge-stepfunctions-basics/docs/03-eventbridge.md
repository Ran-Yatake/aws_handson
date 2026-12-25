# 03 EventBridge：イベントを配る・決まった時刻に動かす

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 Step Functions →](04-stepfunctions.md)

## この章のゴール

- **カスタムイベントバス** `komorebi-bus` を作り、自分のイベントを発行した
- **ルール** と **イベントパターン** で、条件に合うイベントだけをログに届けた
- どのルールにも合わないイベントが、**エラーにならずに捨てられる** ことを確かめた
- **EventBridge Scheduler** で、一回限りの予定と、平日 9:00（日本時間）の予定を作った

---

## 1. EventBridge のしくみ

![イベントバス・ルール・ターゲット](../images/event-rule-pattern.svg)

| 言葉 | 意味 |
|---|---|
| **デフォルトのイベントバス** | どのアカウントにも最初からある。EC2 や S3 など **AWS のサービスのイベント** が流れてくる |
| **カスタムイベントバス** | 自分のアプリのイベント用に作るバス。この章で作る |
| **ルール** | **イベントパターン**（条件）と **ターゲット**（送り先）の組。1 つのルールにターゲットは 5 つまで（執筆時点） |

イベントは、次のような JSON です。

```json
{
  "source": "komorebi.reception",
  "detail-type": "WorkRequested",
  "time": "2027-02-01T00:00:00Z",
  "region": "ap-northeast-1",
  "detail": { "request_id": "KR-1002", "service": "window", "amount": 48000 }
}
```

- **`source`**：だれが出したか（自分のアプリでは `aws.` で始まる名前は使えません）
- **`detail-type`**：何が起きたか
- **`detail`**：くわしい中身。自由に決められます

> [!IMPORTANT]
> **イベントバスには 2 種類あります**（2026 年 9 月から）。新しい「**カスタムイベントバス**」は、受け取る側が **サブスクライバー** を作る方式です。この教材で使うのは、以前からある **ルールとターゲットの方式** で、いまは「**カスタムイベントバス - Classic**」（Custom event bus - classic）という名前になっています。Classic は引き続き使え、SAA の学習でよく出てくるのもこの方式です。AWS は新しいアプリに新しいほうを勧めているので、本番で新しく作るときは両方を比べてください（09 章）。

## 2. ログの保存先を作る

ルールのターゲットにする **ロググループ** を、先に作ります。

1. コンソールで **CloudWatch** を開き、左のメニューの **ロググループ**（Log groups）→ **ロググループを作成**（Create log group）を押します。
2. 名前に `/aws/events/komorebi`、**保持期間の設定**（Retention setting）に **1 週間**（1 week）を選び、作成します。

> [!NOTE]
> 名前は `/aws/events/` で始めてください。EventBridge の画面でターゲットに選ぶとき、この始まりのロググループが対象になります。

## 3. カスタムイベントバスを作る

1. コンソールで **Amazon EventBridge** を開き、**イベントバス**（Event buses）→ **イベントバスを作成**（Create event bus）を押します。メニューに **Classic** のまとまりがある場合は、その中のイベントバスを開きます。
2. 次のように入力します。

   | 項目 | 値 |
   |---|---|
   | バスのタイプ（Bus type） | **Custom event bus - classic** |
   | 名前（Name） | `komorebi-bus` |
   | 暗号化（KMS key） | 既定（AWS が所有するキー） |
   | ログ（Logs） | **オフ**（送信先のチェックを外す） |
   | アーカイブ・スキーマ検出 | オフ |

3. **作成**（Create）を押します。

> [!WARNING]
> **ログの設定は、最初からオンになっていることがあります**。そのまま作ると、別のロググループが増えます。この教材ではオフにします。本番では、配信の失敗を調べるためにオンにしておくと役に立ちます。

> [!NOTE]
> **アーカイブ** はイベントを保存し、あとで **リプレイ**（もう一度流す）する機能です。「不具合を直したので、昨日のイベントを流し直したい」ときに使います。

## 4. すべてのイベントをログに残すルールを作る

まずは、バスを流れるものを全部見えるようにします。

1. `komorebi-bus` を開き、**ルール**（Rules）→ **ルールを作成**（Create rule）を押します。
2. 作り方を選ぶ画面が出たら、**Advanced Builder** を選びます。
3. 名前に `komorebi-log-all`、イベントバスが `komorebi-bus` であることを確かめ、ルールタイプは **イベントパターンを持つルール**（Rule with an event pattern）にして **次へ** を押します。
4. **作成のメソッド**（Creation method）で **カスタムパターン (JSON エディタ)** を選び、[events/pattern-log-all.json](../events/pattern-log-all.json) の中身を貼り付けます。

   ```json
   {
     "source": [{ "prefix": "komorebi." }]
   }
   ```

5. **次へ** を押し、ターゲットは **AWS のサービス** → **CloudWatch ロググループ**、ロググループは `/aws/events/komorebi` を選びます。
6. **次へ** → **次へ** → **ルールの作成** を押します。

> [!NOTE]
> EventBridge がログに書くには、**CloudWatch Logs のリソースポリシー** での許可が必要です。コンソールでルールを作ると、ふつうは自動で追加されます。07 章の CDK では、自分で書きます。

## 5. イベントを発行してみる

### 5-1. コンソールから

1. `komorebi-bus` の画面で **イベントを送信**（Send events）を押します。
2. 次のように入れて **送信** を押します。

   | 項目 | 値 |
   |---|---|
   | イベントバス | `komorebi-bus` |
   | イベントソース | `komorebi.reception` |
   | 詳細タイプ（Detail type） | `WorkRequested` |
   | イベントの詳細（Event detail） | [events/input-large.json](../events/input-large.json) の中身 |

3. CloudWatch の `/aws/events/komorebi` を開き、**ログストリーム** の中にイベントがあることを確かめます（1 分ほどかかることがあります）。`id`・`time`・`account` などが、自動で付いています。

### 5-2. スクリプトから

```bash
python send_requests.py --count 3
```

```text
  KR-0201101530-01  みなも書店（架空）  north  daily  12,000 円  部屋 2
  （略）
イベントバス komorebi-bus に 3 件を発行しました（失敗 0 件）。
```

スクリプトは **PutEvents** という API を使っています（1 回に 10 件まで）。

### 5-3. 実験：どのルールにも合わないイベント

```bash
python send_requests.py --count 1 --source other.system
```

「発行しました（失敗 0 件）」と表示されますが、ログには **出てきません**。

> [!IMPORTANT]
> PutEvents の成功は「**受け付けた**」という意味で、「届いた」ではありません。どのルールにも合わないイベントは、**エラーにならずに捨てられます**。イベントバスの名前を間違えた場合も、API はエラーを返しません（だから、スクリプトは先にバスがあるかを確かめています）。すべてを記録する `komorebi-log-all` のようなルールがあると、原因を調べやすくなります。

## 6. イベントパターンを試す

条件をくわしく書いてみます。「3 万円以上の窓清掃」だけを選ぶパターンです（[events/pattern-large-window.json](../events/pattern-large-window.json)）。

```json
{
  "source": ["komorebi.reception"],
  "detail-type": ["WorkRequested"],
  "detail": {
    "service": ["window"],
    "amount": [{ "numeric": [">=", 30000] }]
  }
}
```

ルールを作らなくても、**サンドボックス** で試せます。

1. EventBridge の左のメニューの **デベロッパーリソース** → **サンドボックス**（Sandbox）を開きます。
2. サンプルイベントで **自分で入力**（Enter my own）を選び、[events/sample-event.json](../events/sample-event.json) を貼り付けます。
3. イベントパターンに上の JSON を貼り付け、**パターンをテスト**（Test pattern）を押します。**一致しました** と出ます。
4. サンプルイベントの `amount` を `12000` に変えて、もう一度テストします。今度は一致しません。

CLI でも同じことができます（`tools` フォルダで実行）。

```bash
aws events test-event-pattern --event-pattern file://../events/pattern-large-window.json --event file://../events/sample-event.json
```

パターンの読み方を覚えましょう。

| 書き方 | 意味 |
|---|---|
| `"service": ["window", "daily"]` | どちらか（配列の中は **OR**） |
| 別々のキーを並べる | すべて満たす（キーどうしは **AND**） |
| `[{ "prefix": "komorebi." }]` | その文字で始まる |
| `[{ "numeric": [">=", 30000] }]` | 数の範囲 |
| `[{ "anything-but": ["island"] }]` | それ以外 |
| `[{ "exists": false }]` | その項目がない |

> [!TIP]
> `"amount": "48000"` のように **文字列** で書かれた数には、`numeric` の条件は合いません。「なぜか届かない」の原因になりやすいところです。

## 7. EventBridge Scheduler で決まった時刻に動かす

![EventBridge Scheduler の 2 種類の予定](../images/scheduler.svg)

**EventBridge Scheduler** は、決まった時刻に AWS の API を呼ぶ、サーバーのいらない予約係です。

### 7-1. 一回限りの予定

5 分後に、定期清掃の依頼を 1 回だけ発行します。

1. EventBridge の左のメニューの **スケジューラ** → **スケジュール**（Schedules）→ **スケジュールを作成**（Create schedule）を押します。
2. 次のように入力して **次へ** を押します。

   | 項目 | 値 |
   |---|---|
   | スケジュール名 | `komorebi-once-test` |
   | スケジュールグループ | `default` |
   | 頻度（Occurrence） | **1 回限りのスケジュール** |
   | 日付と時刻 | **いまから 5 分後** |
   | タイムゾーン | **Asia/Tokyo** |
   | フレックスタイムウィンドウ | **オフ** |

3. ターゲット API は、**テンプレート化されたターゲット** の **Amazon EventBridge PutEvents** を選び、次のように入れます。

   | 項目 | 値 |
   |---|---|
   | イベントバス | `komorebi-bus` |
   | 詳細タイプ | `WorkRequested` |
   | ソース | `komorebi.reception` |
   | 詳細（Detail） | [events/schedule-detail.json](../events/schedule-detail.json) の中身 |

4. **次へ** を押し、設定の画面で **スケジュール完了後のアクション**（Action after schedule completion）を **DELETE** にします。
5. **アクセス許可**（Permissions）は **このスケジュールの新しいロールを作成** を選び、ロール名を `komorebi-scheduler-role` にします。
6. **次へ** → **スケジュールを作成** を押します。

時刻になったら、CloudWatch のログを見ます。`request_id` が `KR-REG-2027-02-01T01:23:00Z` のようになっています。`<aws.scheduler.scheduled-time>` という書き方が、**予定の時刻（UTC）** に置きかわったものです。少したってスケジュールの一覧を見ると、`komorebi-once-test` は **自動で消えています**。

> [!NOTE]
> **DELETE** を選ばないと、終わった予定が一覧に残ります。また、Scheduler の時刻の精度は **60 秒** です。9:00 の予定は、9:00:00〜9:00:59 の間に動きます。

### 7-2. 平日の 9:00 の予定

1. もう一度 **スケジュールを作成** を押し、次のように入力します。

   | 項目 | 値 |
   |---|---|
   | スケジュール名 | `komorebi-daily-cleaning` |
   | 頻度 | **定期的なスケジュール** → **cron ベース** |
   | cron 式 | `cron(0 9 ? * MON-FRI *)` |
   | タイムゾーン | **Asia/Tokyo** |
   | フレックスタイムウィンドウ | **オフ** |

2. 画面に **次の 10 回の実行日** が出るので、平日の 9:00 になっていることを確かめます。
3. ターゲットは 7-1 と同じ内容にし、ロールは **既存のロール** の `komorebi-scheduler-role` を選びます。
4. 作成したら、一覧で `komorebi-daily-cleaning` を選び、**無効化**（Disable）を押します。

> [!CAUTION]
> 終了日のないくり返しの予定は、**消すか無効にするまで、ずっと動き続けます**。この教材では、すぐに無効にしておき、08 章で必ず削除します。

### 7-3. cron 式と rate 式

| 式 | 意味 |
|---|---|
| `cron(0 9 ? * MON-FRI *)` | 平日の 9:00 |
| `cron(30 18 L * ? *)` | 毎月の最後の日の 18:30 |
| `rate(5 minutes)` | 5 分ごと |
| `at(2027-02-01T09:00:00)` | 一回限り |

EventBridge の cron は **6 つの欄**（分・時・日・月・曜日・年）です。Linux の cron（5 つ）と違うので注意しましょう。**日と曜日のどちらかは `?`** にします。

> [!NOTE]
> EventBridge の **ルール** にもスケジュールの機能がありますが、時刻は UTC だけです。タイムゾーンの指定・一回限り・完了後の自動削除ができる **Scheduler** が、いまのおすすめです。

---

## ✅ チェックリスト

- [ ] `komorebi-bus` に発行したイベントが、`/aws/events/komorebi` に出た
- [ ] `other.system` のイベントが、エラーにならずに捨てられることを確かめた
- [ ] イベントパターンの AND と OR の書き方を言える
- [ ] `komorebi-once-test` が 1 回だけ動き、自動で消えた
- [ ] `komorebi-daily-cleaning` を作り、**無効** にした

## 💡 考えてみよう

- `cron(0 9 ? * MON-FRI *)` を、タイムゾーンを **UTC** のままで作ると、日本時間の何時に動くでしょうか。
- ターゲットが止まっていて、イベントを届けられなかったら、どうなるでしょうか。

<details>
<summary>解答例</summary>

- 日本時間は UTC より 9 時間進んでいるので、**18:00** です。UTC で日本時間の朝 9 時に動かすなら `cron(0 0 ? * MON-FRI *)` ですが、曜日がずれる時間帯もあるので、タイムゾーンを指定するほうが安全です。
- ルールも Scheduler も、既定では **最大 24 時間・185 回** やり直します。それでも届かなければ、イベントは失われます。失いたくないときは、ターゲットに **デッドレターキュー（SQS）** を設定します。

</details>

## 📝 SAA 試験のポイント

- **AWS サービスのイベント** は **デフォルトのイベントバス** に流れる。自分のアプリのイベントは **カスタムイベントバス** に発行する。
- **イベントパターン** で中身を絞り込む。合わないイベントは届かず、費用のかかる処理を起動しない。
- ターゲットへの配信は **少なくとも 1 回**。届かなかったものは **DLQ** で受け止める。
- 「過去のイベントを流し直したい」→ **アーカイブとリプレイ**。
- 「決まった時刻に、サーバーなしで」→ **EventBridge Scheduler**（タイムゾーン・一回限りに対応）。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 Step Functions →](04-stepfunctions.md)

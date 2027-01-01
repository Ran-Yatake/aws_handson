# 03 移行元を動かして、棚卸しをする

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [04 7 つの R と計画書 →](04-plan.md)

> [!WARNING]
> **この章から、時間ごとの料金がかかり始めます。** この章で作るものだけなら、1 時間に約 0.04 USD（約 6 円）です。05・06 章で増えて、全部で 1 時間に約 0.15 USD（約 22 円）、1 日放置すると約 3.5 USD（約 530 円）になります（東京リージョン、執筆時点の概算、1 USD＝150 円）。途中でやめるときは、[10 章の 1 節](10-cleanup.md#1-途中でやめるとき) へ進んでください。

## この章のゴール

- 「社内の古いサーバー」を動かし、注文台帳をブラウザで開ける
- 引き継ぎメモを信じ切らず、自分で調べて、隠れたつながりを見つけられる
- 棚卸しの結果を、計画書に書ける形にまとめられる

---

## 1. 作るもののコードを読む

`infra/lib/old-server-stack.ts` を開きます。番号は、コードの中のコメントと同じです。

- **①** アプリと引っ越しの道具を 1 つにまとめて、サーバーに置きます。起動したサーバーの中で `app/setup/setup-old.sh` が動き、MariaDB を入れて、架空の注文データを作ります。
- **②** Web（80 番）は、社内と AWS の VPC からだけ受け付けます。データベース（3306 番）は、AWS の側からだけです。インターネットからは、どちらも届きません。
- **③** DMS が使うユーザーのパスワードです。Secrets Manager に作らせるので、コードにも画面にも出ません。
- **④** 古いサーバーに許す操作です。CA 証明書を 1 か所に置くこと、添付ファイルをバケットへ写すことだけです。
- **⑤** `old-server.asagiri.internal` という、サーバーそのものの名前です。社員が使う `orders` の行き先を変えても、この名前はずっと古いサーバーを指します。

`infra/lib/linux-server.ts` は、3 台のサーバーに共通の形です。IMDSv2 を必須にし、キーペアを付けず、ディスクを暗号化しています。

## 2. デプロイする

はじめて CDK を使うアカウントの人は、先に [02 章の 6 節](02-setup.md#6-cdk-の準備) のブートストラップを済ませてください。

教材フォルダから `infra` に移り、3 つのスタックを作ります。

```bash
cd infra
npx cdk deploy OnpremMigrationNetwork OnpremMigrationOldServer OnpremMigrationDns
cd ..
```

スタックごとに、作られる権限の一覧が出て、`Do you wish to deploy these changes (y/n)?` と聞かれます。中身を見てから `y` と答えます。全部で 10 分ほどです。最後に、次のような出力が出ます。

```text
Outputs:
OnpremMigrationDns.OrdersPointsTo = old
```

> [!CAUTION]
> `OnpremMigrationOldServer` のデプロイは、**この 1 回だけ** です。コードを変えてもう一度デプロイすると、サーバーが置きかわり、中のデータが消えることがあります。

### サーバーの準備が終わるのを待つ

CDK が「できた」と言うのは、サーバーが起動したところまでです。中の準備には、さらに 5 分ほどかかります。古いサーバーに入って確かめます。

```bash
python tools/connect.py old
```

`sh-5.2$` のような表示に変わったら、サーバーの中です。これより下で「**古いサーバーで**」と書いてあるコマンドは、ここに打ちます。

```bash
sudo tail -n 3 /var/log/onprem-setup.log
```

最後の行が `OLD SERVER READY` なら完了です。まだなら、1 分ほど待ってもう一度見ます。

> [!NOTE]
> - サーバーから出るときは `exit` と打ちます。
> - **20 分間、何も打たないと、自動で切れます**。データは消えません。もう一度 `connect.py` で入り直してください。

| 出るもの | 理由と、直し方 |
|---|---|
| `TargetNotConnected` | サーバーが起動したばかり。2〜3 分待ってから、もう一度入る |
| `session-manager-plugin が見つかりません` | 02 章の 1 節の手順で入れ、ターミナルを開き直す |
| ログに `★ 失敗しました` | その上の行に理由がある。多いのは、部品のダウンロードの一時的な失敗。`sudo bash /opt/asagiri/setup/setup-old.sh` で、もう一度最初から動かせる |

## 3. 社員になって使ってみる

**新しいターミナル** を開き、仮想環境を有効にしてから（02 章の 4 節）、教材フォルダで実行します。

```bash
python tools/connect.py web
```

ブラウザで `http://localhost:8080/` を開きます。「あさぎり木工 注文台帳」が出て、上に **このページを出したサーバー：古いサーバー（社内）** と書いてあれば成功です。

このブラウザの通信は、社内 PC の役をするサーバーを通って、`orders.asagiri.internal` に届いています。

1. 「最近の注文」から 1 つ開き、明細を見ます。
2. 一覧に戻り、得意先と商品を選んで **登録する** を押します。
3. 開いた注文の画面で **次の状態へ進める** を押します。「受付」が「製作中」に変わります。

見終わったら、このターミナルで `Ctrl + C` を押して終えます。

## 4. 引き継ぎメモを読む

ここからが棚卸しです。**古いサーバーで**、残っていたメモを読みます。

```bash
cat /opt/asagiri/HANDOVER.txt
```

```text
注文台帳 引き継ぎメモ（最終更新 2021 年）
- Web アプリ : このサーバーの 80 番
- データベース : このサーバーの MariaDB。DB の名前は asagiri
- 再起動するときは systemctl restart asagiri
- ほかに動いているものは、とくにありません
```

最後の行は、本当でしょうか。このまま信じて引っ越すと、何かが止まるかもしれません。自分で調べます。

> [!TIP]
> 先に自分で考えたい人は、次の節を読む前に「どこを見れば、ほかに動いているものがわかるか」を 3 つ書き出してみてください。

## 5. 5 つの方向から調べる

![隠れたつながり](../images/hidden-dependencies.svg)

全部、**古いサーバーで** 実行します。どれも読むだけです（5-2 の最後だけは、バッチを 1 回動かします）。

### 5-1. 何が、どの入口で待っているか

```bash
sudo ss -tlnp
```

待ち受けている番号（ポート）と、そのプログラムの一覧です。`:80` の行に注文台帳（`waitress-serve`）、`:3306` の行に MariaDB（`mariadbd`）が見つかります。メモのとおりです。`:22`（SSH）も待っていますが、セキュリティグループで開けていないので、外からは届きません。

### 5-2. 時間で動くものはないか

決まった時刻に動く処理は、`cron` に書いてあることが多いです。

```bash
ls /etc/cron.d
cat /etc/cron.d/asagiri
```

```text
# 毎日 2:00 に、前の日の注文を集計して、倉庫に渡す CSV を書く
0 2 * * * asagiri ASAGIRI_CONFIG=/etc/asagiri/app.ini ... -m asagiri.nightly >> /var/log/asagiri-nightly.log 2>&1
```

**メモになかったものが、1 つ見つかりました。** 先頭の `0 2 * * *` は「毎日 2 時 0 分」という意味です。しかも「倉庫に渡す」とあります。別の部署が関わっています。

どんなファイルができるのかを、手で 1 回動かして見ます。

```bash
sudo -u asagiri env ASAGIRI_CONFIG=/etc/asagiri/app.ini PYTHONPATH=/opt/asagiri /opt/asagiri/venv/bin/python -m asagiri.nightly
sudo ls -l /srv/asagiri/export
```

```text
2026-12-31 の注文 4 件、951,500 円を集計しました: /srv/asagiri/export/summary-20261231-103012.csv
```

日付・件数・金額は、人によって違います。`/srv/asagiri/export` が、倉庫への受け渡し場所でした。

> [!IMPORTANT]
> このファイルを **だれが、どうやって取りに来るのか** は、サーバーを見てもわかりません。本番では、倉庫の人に聞きます。新しいサーバーでは置き場所が変わるので、切り替えの日までに、倉庫の側の手順も変えてもらう必要があります。

### 5-3. ファイルは、どこに、いくつあるか

```bash
sudo ls /srv/asagiri/files | wc -l
sudo du -sh /srv/asagiri/files
```

添付ファイルが **40 個** あります。画面から見えるものなのに、メモには置き場所がありません。データベースだけを移すと、図面や写真が全部なくなるところでした。

### 5-4. 設定と、秘密の置き場所

```bash
sudo sed 's/^password = .*/password = ****/' /etc/asagiri/app.ini
```

```text
[app]
server_label = 古いサーバー（社内）
mode = normal
files_dir = /srv/asagiri/files
export_dir = /srv/asagiri/export

[db]
host = localhost
...
password = ****
```

画面に出さないように `****` に置きかえましたが、ファイルの中にはパスワードが **そのまま** 書いてあります。新しいサーバーでは、ここを Secrets Manager に変えます。

`mode` の行は、あとで大事になります。`readonly` にすると、アプリが書き込みを全部断ります。

### 5-5. データベースの中

まず、版と、変更の記録（バイナリログ）が動いているかを見ます。

```bash
sudo mysql -t -e "SELECT VERSION() AS version, @@log_bin AS log_bin, @@time_zone AS time_zone"
```

`version` は `10.5` で始まり、`log_bin` は `0` です。0 は「記録していない」という意味です。このままでは CDC が使えないので、06 章で設定を変えます。

次に、表の行数を数えます。

```bash
for t in customers products orders order_items attachments daily_summary access_log orders_2019_bak; do echo "$t $(sudo mysql -N asagiri -e "SELECT COUNT(*) FROM $t")"; done
```

| 表 | 最初の行数 | 中身 |
|---|---|---|
| `customers` | 60 | 得意先 |
| `products` | 8 | 商品 |
| `orders` | 3,000 | 注文（自分で登録した分だけ増えている） |
| `order_items` | 7,505 | 注文の明細（同上） |
| `attachments` | 40 | 添付ファイルの記録 |
| `daily_summary` | 30 | 夜のバッチの集計 |
| `access_log` | 20,000 | 画面を見た記録（開くたびに増える） |
| `orders_2019_bak` | 500 | **だれが使っている？** |

`orders_2019_bak` を、アプリが使っているかを調べます。

```bash
grep -rl --include='*.py' --include='*.sql' orders_2019_bak /opt/asagiri/asagiri
```

`schema.sql` と `seed.py` だけが出ます。表を作るファイルと、この教材の架空データを作るファイルです。画面やバッチのプログラムからは使われていません。

最後に、DMS で困りやすい 2 つを調べます。

```bash
sudo mysql -t -e "SELECT t.table_name FROM information_schema.tables t LEFT JOIN information_schema.table_constraints c ON c.table_schema = t.table_schema AND c.table_name = t.table_name AND c.constraint_type = 'PRIMARY KEY' WHERE t.table_schema = 'asagiri' AND c.constraint_name IS NULL"
sudo mysql -t -e "SELECT table_name, constraint_name, delete_rule FROM information_schema.referential_constraints WHERE constraint_schema = 'asagiri'"
```

- 1 つ目は **主キーのない表** です。`access_log` が出ます。主キーがないと、DMS は 1 行ずつの検証ができません（07 章）。フルロードの間に行が増えると、同じ行が 2 回入ることもあります（06 章）。
- 2 つ目は **外部キー** です。4 つあり、そのうち 2 つの `delete_rule` が `CASCADE` です。親の注文を消すと、データベースが明細と添付の記録を自動で消します。この自動の削除は、DMS には見えません（06 章）。

## 6. 棚卸しの結果をまとめる

[templates/migration-plan.md](../templates/migration-plan.md) を自分用にコピーして、**3. 依存関係** の表に書き込みます。見つけたものは、次のとおりです。

| 向き | 見つけたもの | メモに | 確かめた方法 |
|---|---|---|---|
| 入ってくる | 社員のブラウザ（`orders.asagiri.internal` の 80 番） | あり | `ss`、アクセスの記録 |
| 出ていく | 倉庫に渡す CSV（`/srv/asagiri/export`） | **なし** | バッチの設定、動かして確認 |
| 時間で動く | 毎日 2:00 の集計 | **なし** | `/etc/cron.d` |
| 人の作業 | 倉庫の人が CSV を取りに来る（聞いて確かめる） | **なし** | 聞き取り |
| 中にあるもの | 添付ファイル 40 個 | **なし** | 設定ファイル、`ls` |
| 中にあるもの | 平文のパスワード | **なし** | 設定ファイル |
| 使われていないもの | `orders_2019_bak`（500 行） | **なし** | プログラムを検索 |

メモに書いてあったのは、7 つのうち 1 つだけでした。

> [!NOTE]
> この教材のサーバーは作ったばかりなので、調べられるのは「いまの設定」だけです。本番では、月末や年度末にだけ動く処理もあります。少なくとも 1 か月は、アクセスと通信の記録を取ってください。サーバーが何十台もあるときは、調べる道具（04 章の AWS Transform など）も使います。

古いサーバーから `exit` で出ます。

---

## ✅ チェックリスト

- [ ] 注文台帳が開き、「古いサーバー（社内）」と出た
- [ ] メモにない夜のバッチと、倉庫に渡す CSV を見つけた
- [ ] 表の行数を控えた
- [ ] 主キーのない表と、`CASCADE` の外部キーを見つけた
- [ ] 計画書の依存関係の表に書き込んだ

## 💡 考えてみよう

**Q1.** 夜のバッチに気付かないまま引っ越しました。だれが、いつ気付くでしょうか。

<details>
<summary>解答例</summary>

翌朝、CSV を取りに来た倉庫の人が最初に気付くでしょう。運が悪いと、取りに来る人が「今日は注文がなかった」と思い、何日も気付かないこともあります。引っ越しの日には問題が見えないので、切り替えは「成功した」と報告されてしまいます。だから、動く前の棚卸しと、動いたあとのバッチの確認の両方が必要です。
</details>

**Q2.** `orders_2019_bak` は、プログラムから使われていませんでした。すぐに捨ててよいですか。

<details>
<summary>解答例</summary>

すぐには捨てません。年に 1 回だけ、人が直接見ているかもしれません。プログラムの検索は、使われて **いない** ことの証拠としては弱いのです。関係する部署に聞き、控えを保存してから、移行の対象から外します。この教材では、09 章で控えを取ります。
</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [04 7 つの R と計画書 →](04-plan.md)

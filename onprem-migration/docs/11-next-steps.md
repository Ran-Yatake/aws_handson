# 11 発展課題とトラブルシューティング

[← 10 中断と後片付け](10-cleanup.md) ｜ [目次](../README.md) ｜ [確認問題 →](quiz.md)

## この章のゴール

- 困ったときに、どこから調べるかがわかる
- この教材と本番の違いを説明できる
- 次に試すことを、自分で選べる

---

## 1. 困ったときの調べ方

### まず、どこで止まっているかを決める

注文台帳が開けないときは、社員に近いほうから順に見ます。

| 順番 | 調べること | コマンド（場所） | 正しいとき |
|---|---|---|---|
| 1 | 名前の行き先 | `getent hosts orders.asagiri.internal`（社内 PC） | 切り替え前は `10.50.0.10`、後は `10.60.` で始まる |
| 2 | アプリの返事 | `curl -s http://orders.asagiri.internal/api/status`（社内 PC） | `"database":"ok"` がある |
| 3 | アプリの状態 | `sudo asagiri-ctl show`（それぞれのサーバー） | `normal` か `readonly` が、思ったとおり |
| 4 | アプリのログ | `sudo journalctl -u asagiri -n 50`（それぞれのサーバー） | エラーがない |
| 5 | データベース | `python tools/dms.py test`（手元。DMS があるとき） | 2 つとも `successful` |

`curl` の返事では、日本語が `\u53e4` のような記号で出ます。こわれているわけではありません。

### 準備とデプロイ

| 症状 | 理由と、直し方 |
|---|---|
| `AWS の認証情報が使えません` | サインインが切れた。02 章の 2 節をもう一度行う。`AWS_PROFILE` も、ターミナルごとに設定する |
| `MissingDependencyException` | `[crt]` の部品がない。仮想環境を有効にして `pip install -r tools/requirements.txt` |
| `Has the environment been bootstrapped?` など、bootstrap の文字がある | ブートストラップがまだ。02 章の 6 節 |
| `dms-vpc-role already exists` | 前から同じ名前のロールがある。05 章の 3 節の ⑦ の確認を行い、`createDmsRoles` を `false` にする |
| `cdk ls` に `OnpremMigrationDms` が出ない | `infra/certs` に証明書が 2 つそろっていない。06 章の 4-1 |
| `No export named … found` | 先に作るスタックが足りない。03 章・05 章の順番で作る |
| DNS のデプロイをしたら、古いほうに戻った | `-c orders=new` を付け忘れた。08 章の 6 節で `cdk.json` に固定する |

### サーバー

| 症状 | 理由と、直し方 |
|---|---|
| `TargetNotConnected` | 起動したばかりか、止まっている。`pause.py start` のあと、数分待つ |
| 突然 `Connection closed` や `timed out` と出た | 20 分間キーを押さなかった。入り直す |
| `asagiri-ctl: command not found` | 準備が途中。`/var/log/onprem-setup.log` を見る。`sudo /usr/local/bin/asagiri-ctl show` と、長い名前でも試す |
| 新しいサーバーの画面が全部エラー | 表がまだない（06 章の 3 節の前なら正しい）。そうでなければ `sudo journalctl -u asagiri -n 50` |
| 新しいサーバーで、添付だけが開けない | `mountpoint /srv/asagiri/files` で、S3 がつながっているかを見る。つながっていなければ `sudo mount /srv/asagiri/files` のあと `sudo systemctl restart asagiri` |
| 登録すると「引っ越しの作業中です」と出る | `readonly` になっている。切り替えの途中でなければ `sudo asagiri-ctl normal`。**書き込めるサーバーが 1 台だけになること** を、先に確かめる |

### DMS

06 章の [7 節](06-dms.md#7-うまくいかないとき) にあります。

## 2. この教材と、本番の違い

| この教材 | 本番では |
|---|---|
| 社内を VPC でまねている | Site-to-Site VPN か Direct Connect。回線の用意に何週間もかかる |
| VPC ピアリングの中を、注文台帳は HTTP で通る | HTTPS にする（社内用の証明書と、ロードバランサーなど） |
| サーバーもデータベースも 1 台 | RDS はマルチ AZ、アプリは 2 台以上とロードバランサー |
| 新しいサーバーが、管理者のシークレットも読める | 引っ越し専用の作業サーバーに分け、終わったら消す |
| 自分で作った CA を 90 日だけ使う | 会社の認証局か、AWS Private CA |
| `RemovalPolicy.DESTROY`・削除保護なし | `RETAIN`・削除保護あり。バックアップは必要な日数だけ残す |
| パスワードの自動の入れかえなし | Secrets Manager のローテーションを使う |
| 遅れや停止を、人が見ている | CloudWatch アラームで知らせる |
| リハーサルは 1 回 | 2 回以上。本番と同じ量のデータで行う |

## 3. 発展課題

どれも、10 章の片付けの前に行うなら、その間も料金がかかります。追加で作ったものは、自分で消してください。

### 課題 1：明細の自動の削除を、アプリに任せない（やさしい）

`app/asagiri/store.py` の `cancel` は、注文の行だけを消しています。明細と添付の記録も、アプリが自分で消すように変えると、何がよくなりますか。手元のテスト（02 章の 5 節）が通ることまで確かめてください。

<details>
<summary>ヒント</summary>

明細の削除もバイナリログに残るので、フルロードの間も取り消しを止めずにすみます。消す順番は、子（明細・添付）が先、親（注文）が後です。ただし、「引っ越しと作りかえを同時にしない」という方針とぶつかります。本番で行うなら、引っ越しの何週間も前に変えて、落ち着いてから始めます。

`app/` を変えると、次のデプロイで古いサーバーが置きかわります。デプロイした環境では試さず、手元のテストだけにしてください。
</details>

### 課題 2：遅れが大きくなったら、知らせる（ふつう）

DMS の `CDCLatencyTarget` が 60 秒を超えたら知らせる CloudWatch アラームを、`infra/lib/dms-stack.ts` に足してください。[cloudwatch-monitoring](../../cloudwatch-monitoring/README.md) が参考になります。

<details>
<summary>ヒント</summary>

名前空間は `AWS/DMS`、ディメンションは `ReplicationInstanceIdentifier` と `ReplicationTaskIdentifier` です。タスクのほうは、名前ではなく、ARN の最後の部分を使います。`tools/dms.py` の `latency` が、同じ値を読んでいます。
</details>

### 課題 3：注文をスクリプトで戻す（難しい）

09 章の方法 B を作ります。`app/migration/changes.py` の結果をもとに、新しい注文を、古いほうの `/api/orders` に送る道具を書いてください。

<details>
<summary>ヒント</summary>

- 送った結果の「元の番号 → 新しい番号」を、必ずファイルに残します。途中で止まったとき、どこまで送ったかがわかるようにします。
- 同じ注文を 2 回送らないしくみが要ります。
- 状態の変更と取り消しも、`/advance` と `/cancel` で送れます。添付は、画面からになります。
- 手元のテスト用のサーバー（`app/tests` が使っているもの）で、先に試します。
</details>

### 課題 4：サーバーをまるごと写す方法と比べる（調べる）

AWS Transform MGN で古いサーバーをまるごと写した場合の計画を、同じひな形で書いてください。止まる時間、残る問題（古い MariaDB、平文のパスワード）、向いている場面を、この教材の方法と比べます。作らなくてかまいません。

### 課題 5：新しい環境を育てる（次の一歩）

引っ越しが終わったので、ようやく作りかえを始められます。

- アプリを 2 台にする → [alb-autoscaling](../../alb-autoscaling/README.md)
- アプリをコンテナにする → [ecs-fargate-basics](../../ecs-fargate-basics/README.md)
- バックアップから戻す練習をする → [backup-dr-drill](../../backup-dr-drill/README.md)
- パスワードと暗号鍵の扱いを学ぶ → [kms-secrets-basics](../../kms-secrets-basics/README.md)

## 4. 移行の仕事で、覚えておきたいこと

1. **運ばないものを先に決める。** いちばん速い移行は、しない移行です。
2. **メモより、動いているものを信じる。** 隠れたつながりは、必ずあります。
3. **書き込めるサーバーは、いつも 1 台だけ。**
4. **基準と条件は、始める前に数字で決める。**
5. **戻す練習をしてから、本番を迎える。**
6. **検証の道具が、違いを見つけられることも確かめる。**

## 5. くわしく知りたい人へ

- [AWS DMS ユーザーガイド](https://docs.aws.amazon.com/ja_jp/dms/latest/userguide/Welcome.html)
- [MySQL 互換のデータベースを移行元にする](https://docs.aws.amazon.com/ja_jp/dms/latest/userguide/CHAP_Source.MySQL.html)（前提と制限）
- [DMS のトラブルシューティング](https://docs.aws.amazon.com/ja_jp/dms/latest/userguide/CHAP_Troubleshooting.html)（外部キーとカスケードの扱いも、ここにあります）
- [AWS 規範ガイダンス：移行戦略（7 つの R）](https://docs.aws.amazon.com/ja_jp/prescriptive-guidance/latest/large-migration-guide/migration-strategies.html)

---

## ✅ チェックリスト

- [ ] 注文台帳が開けないとき、どの順番で調べるかを言える
- [ ] この教材と本番の違いを 3 つ以上言える
- [ ] 発展課題を 1 つ選んだ
- [ ] [10 章](10-cleanup.md) の後片付けが終わり、`leftovers.py` で確かめた

## 💡 考えてみよう

**Q1.** あなたの学校や職場の古いシステムを 1 つ思いうかべてください。引っ越すとしたら、最初の 1 週間に何をしますか。

<details>
<summary>解答例</summary>

例：使っている人を探して話を聞く。動いている処理と、つながっている相手を書き出す。止めてよい時間を、仕事の責任者に聞く。「捨てられないか」を考える。回線や費用の見積もりを始める。サーバーを作るのは、このあとです。
</details>

[← 10 中断と後片付け](10-cleanup.md) ｜ [目次](../README.md) ｜ [確認問題 →](quiz.md)

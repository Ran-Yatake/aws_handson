# 05 FlexMatch でマッチングしよう

[← 04 GameLift につなぐ](04-gamelift-anywhere.md) ｜ [目次](../README.md) ｜ [次へ：06 結果の記録 →](06-results-rating.md)

## この章のゴール

- FlexMatch の **ルールセット**（distance ルールと expansion）を読み、意味を説明できる
- マッチングの申し込みから接続までの流れと、**チケットの状態** の変わり方を説明できる
- **ボット** を使ってマッチングの様子を観察し、ルールセットを調整して **新しい版** をデプロイできる

---

## 1. ルールセットを読む

`infra/rulesets/starpick-rules.json` が、スターピックのマッチングのルールです。

![ルールセットの expansion](../images/ruleset-expansion.svg)

| 部分 | 中身 | 意味 |
|---|---|---|
| `playerAttributes` | `rating`（数値・既定 1000） | プレイヤーごとに渡す属性。マッチングの申し込みのときに Lambda が添える |
| `teams` | `red`・`blue`（各 1 人） | 1 対 1 の試合 |
| `rules` | `CloseRating`（`distance`） | 各チームのレートの平均が、全員の平均から `maxDistance` 以内 |
| `expansions` | 30 秒で 150、60 秒で 1000 | 待ち時間に応じて `maxDistance` を広げる |

`distance` ルールは「ある値（`measurements`）と基準の値（`referenceValue`）の **距離** が、`maxDistance` 以内か」を調べます。2 人の場合、各チームの値は「その人のレート」、基準は「2 人の平均」なので、**2 人の差は `maxDistance` の 2 倍まで** 許されます。

| 待ち時間 | `maxDistance` | 許されるレート差 |
|---|---|---|
| 0〜30 秒 | 50 | 100 以内 |
| 30〜60 秒 | 150 | 300 以内 |
| 60 秒〜 | 1000 | 2000 以内（ほぼだれとでも） |
| 120 秒 | ― | 時間切れ（`requestTimeoutSeconds`） |

> [!NOTE]
> ルールセットの書き方は、[FlexMatch のルールセットのドキュメント](https://docs.aws.amazon.com/gamelift/latest/flexmatchguide/match-rulesets.html) にまとまっています。ほかにも、チームの人数をそろえる `batchDistance`、条件を組み合わせる `compound`、遅延（レイテンシー）を見る `latency` などのルールがあります。

## 2. 申し込みから接続までの流れ

![マッチングの流れとチケットの状態](../images/matchmaking-flow.svg)

| 番号 | 何が起きるか | どこで |
|---|---|---|
| ① | `POST /match` で申し込む（ID トークン付き） | クライアント → API Gateway |
| ② | チケットを DynamoDB に `QUEUED` で記録する | `matchmaking.py` |
| ③ | `StartMatchmaking` を呼ぶ。プレイヤーのレートを `PlayerAttributes` に添える | `matchmaking.py` |
| ④ | 2 秒ごとに `GET /match/{ticketId}` でチケットを読む | クライアント |
| ⑤〜⑧ | FlexMatch の通知が SNS 経由で届き、チケットの状態を書き換える | `match_events.py` |
| ⑦ | キューが Anywhere フリートで空いているプロセスを選び、ゲームセッションを始める | GameLift Servers |
| ⑨ | `COMPLETED` になったら、IP・ポート・プレイヤーセッション ID を受け取る | クライアント |
| ⑩ | ゲームサーバーにつないで対戦する（04 章と同じ） | クライアント → ゲームサーバー |

### ポーリングせずに「通知」を使う

`DescribeMatchmaking` という API を何度も呼んでチケットの状態を調べることもできますが、プレイヤーが増えると API の呼び出しが多くなりすぎます。公式のガイドでも、**通知（SNS や EventBridge）を使う** ことがすすめられています。この教材では、通知を受けた `match_events.py` が DynamoDB のチケットを書き換え、クライアントは自分たちの API（DynamoDB）を読むだけにしています。

### 通知の順番の入れ替わりに強くする

SNS の通知は、**送った順に届くとは限りません**。「成立（Succeeded）」のあとに、遅れて「探し中（Searching）」が届くと、状態が戻ってしまいます。そこで `match_events.py` では、状態ごとに **進み具合（statusRank）** を決め、**今より進んだ状態にだけ** 書き換えるようにしています。

```python
ConditionExpression="attribute_not_exists(statusRank) OR statusRank < :r",
```

条件に合わないときは、`skip-old-notification` というログを出して無視します。

| 通知（`detail.type`） | チケットの状態 | 進み具合 |
|---|---|---|
| `MatchmakingSearching` | `SEARCHING` | 1 |
| `PotentialMatchCreated` | `PLACING` | 2 |
| `MatchmakingSucceeded` | `COMPLETED` | 3 |
| `MatchmakingTimedOut` / `Cancelled` / `Failed` | `TIMED_OUT` / `CANCELLED` / `FAILED` | 3 |

> [!NOTE]
> FlexMatch のイベントは、設定しなくても **Amazon EventBridge** にも送られます（ベストエフォート）。この教材では、マッチメイキング設定ごとに送り先を決められる SNS を使っています。

## 3. 2 人でマッチングする

`run_servers.py` が動いていることを確認してください（止めていたら、04 章の 5 のとおりに起動します）。

**プレイヤーを登録する**：`tools` フォルダで 2 人分登録します。パスワードはランダムに作られ、`tools/.players/` に保存されます。

```bash
python play.py signup alice
python play.py signup bob
```

**2 つのターミナルで、ほぼ同時にマッチングする**

```bash
python play.py match alice
```

```bash
python play.py match bob
```

```text
[  0.4 秒] QUEUED     受付済み
[  2.5 秒] SEARCHING  相手を探しています
[  4.6 秒] PLACING    相手が決まりました。ゲームサーバーを準備しています
[  6.7 秒] COMPLETED  マッチング成立！
相手: bob  接続先: 127.0.0.1:7001
```

そのまま対戦が始まります。今度は、プレイヤーセッション ID を自分で入力する必要はありません。

> [!TIP]
> 1 人だけでマッチングすると、相手が見つからずに 120 秒で `TIMED_OUT` になります。途中でやめたいときは Ctrl+C で止めると、`DELETE /match/{ticketId}`（`StopMatchmaking`）でチケットを取り消します。

## 4. ボットでマッチングを観察する

人間が何人も集まるのは大変なので、**ボット**（自動で遊ぶプレイヤー）を使います。`bots.py` は、ボットを登録し、同時にマッチングさせ、対戦まで自動で行います。

まず、ゲームサーバーのプロセスを増やします。`run_servers.py` を Ctrl+C で止めてから、4 つで起動し直します。

```bash
python run_servers.py --count 4
```

別のターミナルで、レートがばらばらな 6 人のボットを走らせます。

```bash
python bots.py --ratings 800,850,1000,1050,1300,1350
```

```text
■ 結果（待ち時間・レート差を見て、ルールセットの効き方を確かめよう）
  bot01  レート   800  COMPLETED  待ち   8.2 秒  相手 bot02  レート差 50   win
  bot02  レート   850  COMPLETED  待ち   8.2 秒  相手 bot01  レート差 50   loss
  bot03  レート  1000  COMPLETED  待ち   6.1 秒  相手 bot04  レート差 50   loss
  ...
```

レートが近いボット同士（差 100 以内）が、すぐに組まれることを確かめましょう。

### 観察 1：条件がゆるむのを見る

次は、レートが大きく離れた 2 人だけでマッチングさせます。

```bash
python bots.py --count 2 --ratings 1000,1250
```

レート差は 250 です。最初の 30 秒は「差 100 以内」なので組まれず、**30 秒をすぎて「差 300 以内」に広がったところで成立** するはずです。待ち時間を見てみましょう。

### 観察 2：遅れてきたプレイヤー

```bash
python bots.py --ratings 1000,1010,1020,1030,1040,1400 --delay 0,0,0,0,0,20
```

6 人目（レート 1400）だけ 20 秒遅れて申し込みます。ほかの 5 人のうち 1 人が余るので、その 1 人と 6 人目がどうなるかを観察します。

> [!NOTE]
> FlexMatch は、数秒ごとに「その時点で待っているチケット」をまとめて見て、組み合わせを決めます。そのため、待ち時間は数秒単位でばらつきます。

### CloudWatch Logs で流れを追う

`match_events.py` は、通知を受けるたびに 1 行の JSON をログに出します。

```bash
aws logs tail /aws/lambda/game-matchmaking-match-events --since 10m
```

`MatchmakingSearching` → `PotentialMatchCreated` → `MatchmakingSucceeded` の順に並んでいるか、`skip-old-notification` が出ていないかを見てみましょう。

## 5. ルールセットを調整する

「最初の 30 秒は差 100 以内」は厳しすぎるかもしれません。ルールを変えて、新しい版をデプロイしてみます。

1. `infra/rulesets/starpick-rules.json` の `maxDistance` や `expansions` の値を変えます（例：最初を `75`、30 秒の段階を `15` 秒に）。
2. `infra/cdk.json` の `ruleSetVersion` を `1` から `2` に上げます。
3. デプロイします。

```bash
cd infra
npx cdk deploy
```

`game-matchmaking-rules-v2` という **新しいルールセット** ができ、マッチメイキング設定がそちらを使うように切り替わります。古い `v1` は、設定から外れたあとで削除されます。

> [!IMPORTANT]
> ルールセットは **作成後に中身を変更できません**。`ruleSetVersion` を上げずに JSON だけ変えると、同じ名前のルールセットを置き換えようとして、デプロイが失敗することがあります。ルールを変えたら、必ず版を上げてください。

> [!TIP]
> デプロイの前に、ルールセットの書き方が正しいかを確かめられます。
> `aws gamelift validate-matchmaking-rule-set --rule-set-body file://rulesets/starpick-rules.json`

もう一度 `bots.py` を走らせて、待ち時間とレート差がどう変わったかを比べましょう。

---

## ✅ チェックリスト

- [ ] `CloseRating` ルールと expansion の意味を説明できる
- [ ] チケットの状態が `QUEUED` → `SEARCHING` → `PLACING` → `COMPLETED` と変わることを確認できた
- [ ] `play.py match` で、2 人のプレイヤーがマッチングして対戦できた
- [ ] `bots.py` で、レート差が大きいと待ち時間が長くなることを観察できた
- [ ] ルールセットの版を上げてデプロイできた

## 💡 考えてみよう

- 遊んでいる人が少ない時間帯と多い時間帯では、ちょうどよい expansion の設定は変わるでしょうか？
- 通知の順番が入れ替わることに備えないと、プレイヤーにはどんな困ったことが起きるでしょうか？

<details>
<summary>解答例</summary>

- 変わります。人が多い時間帯は、厳しい条件のままでもすぐ相手が見つかるので、公平さを優先できます。人が少ない時間帯は、早めに条件をゆるめないと待ち時間が長くなります。実際のゲームでは、待ち時間とレート差の記録（ログやメトリクス）を見ながら調整し、時間帯や地域ごとに設定を分けることもあります。
- 「成立」で接続先が分かったのに、遅れて届いた「探し中」で状態が戻ると、クライアントはいつまでも「相手を探しています」と表示し、試合に入れません。相手は 60 秒待って試合が取りやめになり、2 人とも損をします。通知（メッセージ）を扱うときは、「順番どおりに届かない」「2 回届く」ことを前提に作るのが基本です。

</details>

[← 04 GameLift につなぐ](04-gamelift-anywhere.md) ｜ [目次](../README.md) ｜ [次へ：06 結果の記録 →](06-results-rating.md)

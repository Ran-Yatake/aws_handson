# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

## この章のゴール

- この教材の構成を、本番のゲームに近づけるための発展課題を知る
- うまく動かないときに、どこを見ればよいかが分かる

---

## 1. 発展課題

難しさの目安：★ すぐできる ／ ★★ 少し調べる ／ ★★★ しっかり取り組む

| # | 課題 | 難しさ | ヒント |
|---|---|---|---|
| 1 | ゲームのルールを変える（カードの枚数・流れ星の点数・持ち時間） | ★ | `server/game.go` と `match.go` の定数。ローカルモードで試してから GameLift で動かす |
| 2 | ルールセットに「待ち時間が長い人を優先する」などの条件を足す | ★★ | ルールセットの `algorithm`（`batchingPreference` など）のドキュメント |
| 3 | 3〜4 人対戦にする（チームの人数・ゲームの進め方） | ★★★ | `teams` の `maxPlayers`、ゲームサーバーの人数のチェック |
| 4 | ランキングを DynamoDB から作り直すスクリプトを書く | ★★ | 07 章の「考えてみよう」。`players` を Scan して `ZADD` |
| 5 | 試合結果の記録を DynamoDB のトランザクションにする | ★★ | `TransactWriteItems`。06 章の「考えてみよう」 |
| 6 | 「自分の前後 5 人」を表示する API を作る | ★★ | `ZREVRANK` で自分の順位を出し、`ZREVRANGE` でその前後を取る |
| 7 | FlexMatch の通知を EventBridge で受け取る | ★★ | EventBridge のルール（`source: aws.gamelift`）→ Lambda。SNS との違いを比べる |
| 8 | ゲームサーバーで `DescribePlayerSessions` を使い、参加予定のプレイヤーを確かめる | ★★ | Server SDK の `DescribePlayerSessions` |
| 9 | Anywhere の認証を、トークンではなく IAM の認証情報で行う | ★★★ | `InitSDK` の `AccessKey`・`SecretKey`・`SessionToken`（SigV4 での接続） |
| 10 | GameLift Agent を使って、プロセスの起動と管理を任せる | ★★★ | 下の 2 を参照 |
| 11 | マネージド EC2 フリートに移す | ★★★ | 下の 3 を参照（**費用に注意**） |
| 12 | `valkey_lite.py` を Valkey GLIDE や valkey-py に置き換える | ★★ | Lambda レイヤーかコードと一緒にパッケージを入れる |

## 2. GameLift Agent

この教材では、`run_servers.py` が「トークンを取る」「プロセスを起動する」「終わったら起動し直す」を行っていました。**GameLift Agent**（公式に GitHub で公開されている Java のプログラム）を使うと、これを Agent に任せられます。

- フリートの **ランタイム設定**（どの実行ファイルを、いくつ、どのポートで動かすか）に従って、プロセスを起動・監視します。
- コンピュートの登録や認証トークンの取得も Agent が行います。
- マネージドフリートの動き方に近いので、移行の練習になります。

> [!NOTE]
> GameLift Agent を使う場合、試合結果を Lambda に送る部分（`run_servers.py` の ③）は別に用意する必要があります。例えば、ゲームサーバーの中から AWS SDK for Go で Lambda を呼ぶ（Anywhere なら PC の認証情報、マネージドフリートならフリートの IAM ロール）方法があります。

## 3. マネージド EC2 フリートに移す

本番のゲームでは、ゲームサーバーを **運営だけが管理する場所** で動かします。GameLift Servers の **マネージド EC2 フリート** なら、AWS が EC2 のインスタンスを用意し、ゲームサーバーの起動や入れ替えも行ってくれます。

> [!CAUTION]
> マネージド EC2 フリート（とコンテナフリート）は、**インスタンスが動いている間、時間で費用がかかり続けます**。試合がなくても、インスタンスが 1 台でもあればかかります。**1 日放置しただけで、この教材のほかのすべてを合わせたより高くなる** ことがあります。
> - 試すときは、いちばん小さいインスタンスタイプ・1 台・1 つのロケーションにしてください。
> - 終わったら **その日のうちに** フリートを削除し、コンソールで `ACTIVE` のフリートが残っていないことを確認してください。
> - 無料利用枠の対象になるかどうかは、公式の料金ページで確認してください。

大まかな流れは次のとおりです。

1. ゲームサーバーを **Linux 用** にビルドします（`GOOS=linux GOARCH=amd64 go build -o starpick-server .`、Graviton なら `GOARCH=arm64`）。
2. 実行ファイルを **ビルド** としてアップロードします（`aws gamelift upload-build`）。
3. ランタイム設定（起動するプロセスとポート）とインバウンドの許可（TCP のポート範囲）を決めて、EC2 フリートを作ります。
4. キューの行き先を、Anywhere フリートから EC2 フリートに変えます（またはキューに追加します）。

マネージドフリートでは、`InitSDK` を **引数なし** で呼べます（AWS が接続情報を渡してくれます）。`main.go` を、環境変数があれば Anywhere、なければマネージドとして動くように変えてみましょう。試合結果は、フリートに付けた **IAM ロール**（`GetFleetRoleCredentials`）で Lambda を呼んで報告します。

> [!TIP]
> **コンテナフリート** を使うと、ゲームサーバーをコンテナイメージとして配れます。コンテナに慣れている場合は、こちらも比べてみましょう。いずれも時間課金です。

## 4. トラブルシューティング

### デプロイ・削除

| 症状 | 原因と対処 |
|---|---|
| `cdk deploy` で `ap-northeast-1x` のサブネットが作れない | アカウントによって使える AZ が違います。`cdk.json` の `availabilityZones` を、`aws ec2 describe-availability-zones` で表示される AZ に変えてください |
| ルールセットの作成で失敗する | JSON の中身が FlexMatch の文法に合っていません。`aws gamelift validate-matchmaking-rule-set --rule-set-body file://rulesets/starpick-rules.json` で確かめます |
| ルールセットを変えたらデプロイが失敗した | ルールセットは変更できません。`cdk.json` の `ruleSetVersion` を上げてください（05 章） |
| `cdk destroy` がサブネットやセキュリティグループで長く止まる | VPC の中の Lambda の ENI の片付けを待っています。20〜30 分待ってください。失敗した場合は、少し待ってからもう一度 `cdk destroy` を実行します |
| `cdk destroy` でフリートの削除に失敗する | コンピュートが残っています。`python register_compute.py --deregister` を実行してから、もう一度 `cdk destroy` を実行します |

### ゲームサーバー・Anywhere

| 症状 | 原因と対処 |
|---|---|
| `go build` で `requires go >= 1.26` | Go が古いです。Go 1.26 以上を入れてください |
| `InitSDK に失敗しました` | トークンの期限切れ、フリート ID やコンピュート名の間違い、登録の解除済みなどです。`register_compute.py --list` で登録を確認し、`run_servers.py` を起動し直します |
| `register_compute.py` で `ConflictException` | 同じ名前のコンピュートがすでにあります。`--deregister` で解除してから登録し直すか、`--name` で別の名前にします |
| `127.0.0.1` での登録がエラーになる | `--ip` に PC の LAN の IP アドレスを指定して登録します（同じ PC の中で遊ぶ場合も動きます） |
| ほかの PC からつながらない | OS のファイアウォールで TCP 7001〜のポートを許可しているか、登録した IP が正しいかを確認します |
| `プレイヤーセッションを確認できません` | プレイヤーセッション ID が違う、すでに使われた、または時間がたって失効しています。新しくマッチングし直してください |
| `相手が接続してきませんでした` | 相手が 60 秒以内に接続しませんでした。もう一度マッチングしてください |

### マッチング

| 症状 | 原因と対処 |
|---|---|
| ずっと `SEARCHING` のまま、120 秒で `TIMED_OUT` | 相手がいない、またはレート差が大きすぎます。2 人目を同時にマッチングさせるか、`bots.py` を使います |
| `PLACING` のあと `FAILED` になる | 空いているゲームサーバーのプロセスがありません。`run_servers.py` が動いているか、`--count` が足りているかを確認します |
| ずっと `QUEUED` のまま | 通知が届いていません。`/aws/lambda/game-matchmaking-match-events` のログにエラーがないか、SNS トピックのサブスクリプションがあるかを確認します |
| `POST /match` が 401 | ID トークンの期限切れか、別のユーザープールのトークンです。`tools/.players/名前.json` を削除してから `play.py signup` し直します（スタックを作り直した場合） |
| `POST /match` が 500 | `/aws/lambda/game-matchmaking-matchmaking` のログを見ます。`StartMatchmaking` の権限やマッチメイキング設定の名前を確認します |

### 結果の記録・ランキング

| 症状 | 原因と対処 |
|---|---|
| `結果の記録に失敗` | `/aws/lambda/game-matchmaking-report-result` のログを見ます。`players は 2 人分…` は、ゲームの途中で切断された試合などです |
| `ランキング更新` が `Valkey エラー` | ElastiCache がまだ作成中、またはセキュリティグループで 6379 番が許可されていません。コンソールでキャッシュの状態を確認します。DynamoDB の記録は残っているので、あとから作り直せます（発展課題 4） |
| `Task timed out`（VPC の中の Lambda） | Valkey か DynamoDB に届いていません。DynamoDB のゲートウェイエンドポイントがルートテーブルに付いているか、Lambda のセキュリティグループを確認します |
| ランキング画面に `読み込めませんでした` | ApiUrl の貼り間違い（末尾に余計な文字がある）か、スタックを削除済みです。`python play.py leaderboard` で API が動くか確かめます |
| 日次ランキングが朝 9 時にリセットされる | 日付を UTC で区切っています。`ranking.py` の日付が日本時間（JST）になっているか確認します |

### ログの見方

```bash
aws logs tail /aws/lambda/game-matchmaking-matchmaking --since 30m
aws logs tail /aws/lambda/game-matchmaking-match-events --since 30m
aws logs tail /aws/lambda/game-matchmaking-report-result --since 30m
aws logs tail /aws/lambda/game-matchmaking-leaderboard --since 30m
```

`--follow` を付けると、新しいログを待ち続けて表示します。ゲームサーバーのログは、`run_servers.py` のターミナルに出ています。

---

## ✅ チェックリスト

- [ ] 発展課題を 1 つ以上選んで取り組んだ
- [ ] マネージド EC2 フリートを試した場合は、その日のうちに削除した
- [ ] うまくいかないとき、どの Lambda のログを見ればよいかが分かる

## 💡 考えてみよう

- Anywhere フリートとマネージド EC2 フリートを、1 つのキューの行き先に両方入れることもできます。どんな使い方が考えられるでしょうか？
- 世界中のプレイヤーが遊ぶゲームでは、マッチングの条件にレーティング以外に何を入れるとよいでしょうか？

<details>
<summary>解答例</summary>

- 例えば、ふだんは自社のデータセンターのサーバー（Anywhere）で試合を開き、足りなくなったときだけ AWS のマネージドフリートで開く、という使い方があります。開発中は手元の PC（Anywhere）で、本番はマネージドフリートで、と環境を分ける使い方もよくあります。
- プレイヤーとゲームサーバーの間の **遅延（レイテンシー）** が大事です。FlexMatch では、プレイヤーごとの地域ごとの遅延を渡して、`latency` ルールで「遅延が小さい地域のサーバー」で試合を開けます。ほかにも、言語・ゲームのモード・同じパーティーの仲間かどうか、などを条件にします。

</details>

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

# 04 ゲームサーバーを GameLift につなごう

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 FlexMatch →](05-flexmatch.md)

## この章のゴール

- スターピックのゲームサーバー（Go）が、どのように試合を進めているかを説明できる
- 自分の PC を **Anywhere フリートのコンピュート** として登録し、ゲームサーバーを GameLift Servers につなげられる
- **ゲームセッション** と **プレイヤーセッション** を作り、GameLift 経由で対戦できる

---

## 1. スターピックのしくみ

### ゲームサーバーのファイル

| ファイル | 役割 |
|---|---|
| `server/game.go` | ゲームのルール（カードを配る・はしを取る・点数を数える・勝敗を決める） |
| `server/match.go` | TCP で 2 人の接続を受け付け、手番を進め、最後に結果を出す |
| `server/main.go` | GameLift Servers とつなぐ部分（Server SDK の呼び出し） |

ルール（`game.go`）と通信（`match.go`）と GameLift（`main.go`）を分けてあるので、GameLift を使わない **ローカルモード** でも同じゲームが動きます。

### 通信のしかた

クライアントとゲームサーバーは、TCP の上に **「1 行 = 1 つの JSON」** を流してやり取りします。

| 向き | メッセージ | 意味 |
|---|---|---|
| クライアント → サーバー | `{"type":"join","playerId":"alice","playerSessionId":"psess-..."}` | 入場（プレイヤーセッション ID を見せる） |
| クライアント → サーバー | `{"type":"pick","side":"L"}` | 左はし（L）か右はし（R）を取る |
| サーバー → クライアント | `wait` / `start` / `state` / `picked` / `end` / `error` | 待機中・開始・盤面・取ったカード・終了・エラー |

クライアントが送れるのは **「入場」と「L か R」だけ** です。カードの中身や点数、勝敗はすべてサーバーが決めます（06 章の「サーバー権威」）。

- 1 手の持ち時間は **20 秒** です。過ぎると、サーバーが代わりに点数の大きい方を取ります。
- 2 人目が **60 秒** たっても来なければ、試合を取りやめます。
- 試合が終わると、サーバーは標準出力に `RESULT {...}` という 1 行を出します。

## 2. まずはローカルモードで遊ぶ

GameLift を使う前に、ゲームそのものが動くことを確かめます。

**ターミナル 1（ゲームサーバー）**：`server` フォルダで次を実行します。

```bash
./starpick-server -local -port 7001
```

Windows (PowerShell) では `.\starpick-server.exe -local -port 7001` です。`ローカルモードで待ち受け中` と表示されれば OK です。

**ターミナル 2・3（プレイヤー）**：それぞれ `tools` フォルダで venv を有効化してから、別の名前でつなぎます。

```bash
python play.py connect alice --server 127.0.0.1:7001
```

```bash
python play.py connect bob --server 127.0.0.1:7001
```

2 人そろうと試合が始まります。自分の番になったら `L` か `R` を入力してください。

```text
  [L]  3  7  ★5  1  9  2  6  4  [R]
  alice: 0 点   bob: 0 点
  左はし L = 3 点 ／ 右はし R = 4 点（持ち時間 20 秒）
  あなたの番です。L か R を入力 >
```

試合が終わると、ゲームサーバーのターミナルに `RESULT {...}` が表示されます。ローカルモードでは、この結果はどこにも記録されません。確認できたら、ゲームサーバーを **Ctrl+C** で止めます。

> [!TIP]
> ローカルモードでは、`connect` だけで遊べます（サインアップ不要）。ルールを変えてみたいときは、ローカルモードで試すと早いです。

## 3. Anywhere でつなぐ流れ

マネージドのフリートなら AWS が自動でやってくれることを、Anywhere では自分（スクリプト）でやります。

![Anywhere フリートにつなぐ流れ](../images/anywhere-setup.svg)

| 手順 | やること | API | この教材のスクリプト |
|---|---|---|---|
| 1 | PC を **コンピュート** として登録し、SDK の接続先（WebSocket の URL）を受け取る | `RegisterCompute` | `register_compute.py` |
| 2 | **認証トークン** を取る（短い時間で失効する） | `GetComputeAuthToken` | `run_servers.py` |
| 3 | 環境変数でトークンなどを渡して、ゲームサーバーを起動する | ― | `run_servers.py` |
| 4 | ゲームサーバーが **InitSDK** → **ProcessReady** で GameLift につながる | Server SDK | `server/main.go` |

## 4. コンピュートを登録する

`tools` フォルダで実行します。

```bash
python register_compute.py
```

次のように表示され、`tools/.compute.json` に保存されます。

```text
{
  "fleetId": "fleet-xxxxxxxx-...",
  "computeName": "pc-my-laptop",
  "ipAddress": "127.0.0.1",
  "location": "custom-game-matchmaking-pc",
  "sdkEndpoint": "wss://ap-northeast-1.api.amazongamelift.com"
}
```

- `ipAddress` は、**プレイヤーが接続してくる先** です。既定では `127.0.0.1`（この PC の中だけ）で登録します。
- `sdkEndpoint` は、ゲームサーバーが GameLift Servers とつながるための **WebSocket の URL** です。

> [!NOTE]
> 教室のほかの PC から接続して対戦したい場合は、`python register_compute.py --ip 192.168.x.x` のように **自分の PC の LAN の IP アドレス** で登録し、OS のファイアウォールで TCP 7001 番からのポートを許可してください。登録し直すときは、先に `--deregister` で解除します。

## 5. ゲームサーバーを起動する

`run_servers.py` は、ゲームサーバーを起動して見張る **「番人」** です。

```bash
python run_servers.py
```

```text
[番人] 認証トークンを取得しました（期限: 05:42:10 UTC）
[7001] GameLift Servers に接続しました（process=starpick-7001-1765260000）
[7001] ProcessReady: ゲームセッションの割り当てを待っています
[7002] GameLift Servers に接続しました（process=starpick-7002-1765260000）
[7002] ProcessReady: ゲームセッションの割り当てを待っています
```

2 つのプロセス（ポート 7001 と 7002）が、試合の割り当てを待つ状態になりました。**このターミナルは開いたまま** にしておきます。

`run_servers.py` がやっていることは次の 4 つです。

1. `get_compute_auth_token` で認証トークンを取る（期限の 5 分前になったら取り直す）
2. 環境変数 `GAMELIFT_SDK_ENDPOINT`・`GAMELIFT_FLEET_ID`・`GAMELIFT_COMPUTE_NAME`・`GAMELIFT_AUTH_TOKEN`・`GAMELIFT_PROCESS_ID` を渡してゲームサーバーを起動する
3. ゲームサーバーが出した `RESULT {...}` を、`report-result` の Lambda に送る（06 章）
4. 1 試合ごとにプロセスが終わるので、**2 秒後に起動し直す**

> [!IMPORTANT]
> `run_servers.py` が動いている間は、サーバープロセスの **接続時間** の分の費用がかかります（わずかです）。実習を中断するときは **Ctrl+C** で止めてください。

## 6. ゲームサーバーの 1 試合の流れ

![ゲームサーバーの 1 試合の流れ](../images/session-lifecycle.svg)

`server/main.go` では、Server SDK の関数を次の順に呼んでいます。

| 順番 | 関数 | 意味 |
|---|---|---|
| ② | `InitSDK` | 環境変数の値（URL・フリート・コンピュート・トークン・プロセス ID）で GameLift Servers につながる |
| ② | `ProcessReady` | 「このポートで試合を受け付けられます」と知らせる。コールバック関数も渡す |
| ③ | `OnStartGameSession`（コールバック） | GameLift から「試合を始めて」と呼ばれる。マッチの情報（だれとだれか）も届く |
| ④ | `ActivateGameSession` | 「準備ができた。プレイヤーを入れてよい」と知らせる |
| ⑥ | `AcceptPlayerSession` | プレイヤーが見せたプレイヤーセッション ID が **本物か** を確かめる |
| ⑨ | `RemovePlayerSession`・`ProcessEnding` | プレイヤーの退出と、プロセスの終了を知らせる |

`OnHealthCheck` はおよそ 1 分ごとに呼ばれ、「元気です」と答えます。`OnProcessTerminate` は、GameLift から終了を求められたときに呼ばれます。

> [!NOTE]
> ゲームセッションを受け持てるのは、**1 プロセスにつき同時に 1 つ** です。そのため `run_servers.py` は、ポートを変えてプロセスを複数動かしています。

## 7. 手動でゲームセッションを作って対戦する

FlexMatch を使う前に、AWS CLI で **ゲームセッション** と **プレイヤーセッション** を直接作って、GameLift 経由の対戦を試します。新しいターミナルで、フリート ID を確認します。

```bash
aws cloudformation describe-stacks --stack-name GameMatchmakingStack --query "Stacks[0].Outputs[?OutputKey=='FleetId'].OutputValue" --output text
```

**ゲームセッション（試合）を作る**：`fleet-xxxx` は自分のフリート ID に置き換えます。

```bash
aws gamelift create-game-session --fleet-id fleet-xxxx --location custom-game-matchmaking-pc --maximum-player-session-count 2
```

返ってきた `GameSessionId`（`arn:aws:gamelift:...` で始まる長い値）・`IpAddress`・`Port` を控えます。`run_servers.py` のターミナルに `ゲームセッション開始: ...` と表示されます（`OnStartGameSession` が呼ばれた印です）。

**プレイヤーセッション（入場券）を 2 人分作る**

```bash
aws gamelift create-player-session --game-session-id "arn:aws:gamelift:...（控えた値）" --player-id alice
aws gamelift create-player-session --game-session-id "arn:aws:gamelift:...（控えた値）" --player-id bob
```

それぞれの `PlayerSessionId`（`psess-` で始まる値）を控えます。

**2 つのターミナルからつなぐ**：`--server` には、ゲームセッションの `IpAddress:Port` を指定します。

```bash
python play.py connect alice --server 127.0.0.1:7001 --psid psess-xxxx（alice の分）
```

```bash
python play.py connect bob --server 127.0.0.1:7001 --psid psess-yyyy（bob の分）
```

試合が終わると、`run_servers.py` のターミナルに `結果を記録しました: alice win 1000→1016, ...` のように表示されます（記録のしくみは 06 章）。

> [!TIP]
> 試しに `--psid` に適当な値を入れてつないでみましょう。`AcceptPlayerSession` が失敗し、サーバーから入場を断られます。GameLift が発行した入場券を持つプレイヤーしか試合に入れないことが分かります。

> [!WARNING]
> この手順ではプレイヤー名を自由に指定できるので、**だれでもだれにでもなりすませます**。動作の確認のための手順です。次の 05 章からは、Cognito でサインインしたプレイヤーだけが、FlexMatch を通して入場券を受け取るようにします。

---

## ✅ チェックリスト

- [ ] ローカルモードで 2 人対戦ができた
- [ ] `register_compute.py` でコンピュートを登録できた
- [ ] `run_servers.py` で 2 つのプロセスが `ProcessReady` になった
- [ ] CLI で作ったゲームセッションに、プレイヤーセッション ID を使って入場し、対戦できた

## 💡 考えてみよう

- 認証トークンを長く使える固定のパスワードにせず、短時間で失効するトークンにしているのは、なぜでしょうか？
- 1 試合ごとにプロセスを終わらせて起動し直す設計には、どんな良い点と悪い点があるでしょうか？

<details>
<summary>解答例</summary>

- Anywhere のコンピュートは、AWS の外（自分の PC やほかのクラウド）にあることが多く、トークンが漏れる危険があります。短時間で失効すれば、漏れても悪用できる時間が短くて済みます。ゲームサーバーに AWS のアクセスキーそのものを渡さずに済むのも利点です。
- 良い点：前の試合の状態（変数・メモリー）が次の試合に残らないので、不具合が持ち越されにくく、コードも単純になります。新しいトークンで接続し直せます。悪い点：起動のたびに少し時間がかかり、プロセスが空く時間ができます。たくさんの試合を回すゲームでは、1 つのプロセスで試合をくり返し受け持つ設計もよく使われます。

</details>

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 FlexMatch →](05-flexmatch.md)

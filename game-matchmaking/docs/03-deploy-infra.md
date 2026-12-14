# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 GameLift につなぐ →](04-gamelift-anywhere.md)

## この章のゴール

- CDK のコード（`infra/lib/game-matchmaking-stack.ts`）の ①〜⑨ が、それぞれ何を作るのかを説明できる
- `cdk deploy` で、この教材の AWS リソースをまとめて作成できる
- デプロイの出力（API の URL・フリート ID など）を確認できる

---

## 1. 作るリソースの全体

![全体構成図](../images/architecture.svg)

`infra/lib/game-matchmaking-stack.ts` には、コメントで **①〜⑨** の番号を付けてあります。この章では、番号の順にコードを読んでいきます。エディタでファイルを開き、横に並べて読んでください。

| 番号 | 作るもの | 使う章 |
|---|---|---|
| ① | VPC（NAT ゲートウェイなし）・DynamoDB 用のエンドポイント・セキュリティグループ | 07 |
| ② | ElastiCache Serverless for Valkey | 07 |
| ③ | DynamoDB のテーブル 4 つ | 05・06 |
| ④ | Cognito ユーザープールとアプリクライアント | 04〜 |
| ⑤ | カスタムロケーション・Anywhere フリート・ゲームセッションキュー | 04 |
| ⑥ | FlexMatch のルールセット・SNS トピック・マッチメイキング設定 | 05 |
| ⑦ | Lambda 関数 5 つ | 05〜07 |
| ⑧ | API Gateway（HTTP API）と Cognito の JWT 認可 | 05〜07 |
| ⑨ | 出力（次の章で使う値） | 04〜 |

## 2. 設定値（cdk.json）

変えることのある値は、`infra/cdk.json` の `context` にまとめてあります。

| キー | 値 | 意味 |
|---|---|---|
| `region` | `ap-northeast-1` | 東京リージョン |
| `availabilityZones` | `["ap-northeast-1a", "ap-northeast-1c"]` | VPC のサブネットを置く AZ |
| `customLocationName` | `custom-game-matchmaking-pc` | Anywhere の「場所」の名前（`custom-` で始める決まり） |
| `ruleSetFile` | `rulesets/starpick-rules.json` | FlexMatch のルールセットのファイル |
| `ruleSetVersion` | `1` | ルールセットの版（05 章で上げる） |
| `matchmakingTimeoutSeconds` | `120` | マッチングを待つ最大の秒数 |
| `queueTimeoutSeconds` | `60` | キューがサーバーを探す最大の秒数 |
| `valkeyMajorVersion` | `8` | Valkey のメジャーバージョン |
| `cacheMaxDataGb` / `cacheMaxEcpuPerSecond` | `1` / `1000` | ElastiCache の使用量の上限 |

> [!NOTE]
> AZ は、AWS に問い合わせず（`fromLookup` を使わず）固定値で渡しています。こうすると、`cdk synth` が AWS の認証情報なしでも動き、結果がいつも同じになります。

## 3. コードを読む

### ① VPC（NAT ゲートウェイなし）

ElastiCache は VPC の中にしか置けないので、VPC を作ります。

- `natGateways: 0` と `PRIVATE_ISOLATED`（インターネットに出られないサブネット）で、**時間課金の NAT ゲートウェイを作りません**。
- `addGatewayEndpoint(... DYNAMODB)` で、VPC の中の Lambda から DynamoDB に行けるようにします。**ゲートウェイ型のエンドポイントは無料** です。
- セキュリティグループを 2 つ作り、**Lambda 用（lambda-sg）から ElastiCache 用（cache-sg）への 6379〜6380 番ポートだけ** を許可します。

くわしい理由は 07 章で説明します。

### ② ElastiCache Serverless for Valkey

`CfnServerlessCache` は、CloudFormation の `AWS::ElastiCache::ServerlessCache` をそのまま書く **L1 コンストラクト** です（ElastiCache には、まだ便利な L2 コンストラクトがありません）。

- `engine: 'valkey'`：Redis 互換のオープンソースのエンジン Valkey を使います。
- `cacheUsageLimits`：保存量と処理量（ECPU）の **上限** を決めておきます。上限に達すると遅くなったり書き込めなくなったりしますが、費用が増え続けることはありません。
- `snapshotRetentionLimit: 0`：自動スナップショットは取りません。
- `applyRemovalPolicy(RemovalPolicy.DESTROY)`：`cdk destroy` で消えるようにします。

> [!WARNING]
> 学習用に、上限を小さく、スナップショットなしにしています。ランキングは DynamoDB から作り直せる「写し」なので、消えても困らない設計です（09 章）。本番では、データの大きさと失ったときの影響を考えて決めてください。

### ③ DynamoDB のテーブル

| テーブル | パーティションキー | ソートキー | 中身 |
|---|---|---|---|
| `game-matchmaking-players` | `playerId` | ― | レーティング・勝敗の数 |
| `game-matchmaking-matches` | `matchId` | ― | 試合の結果（1 試合 1 件） |
| `game-matchmaking-history` | `playerId` | `playedAt`（`日時#試合ID`） | プレイヤーごとの試合履歴 |
| `game-matchmaking-tickets` | `ticketId` | ― | マッチングのチケット（TTL `expiresAt` で自動削除） |

すべて **オンデマンド（PAY_PER_REQUEST）** で、使った分だけの料金です。

### ④ Cognito ユーザープール

- `signInAliases: { username: true }`：メールアドレスではなく、プレイヤー名でサインインします。
- `lambdaTriggers: { preSignUp }`：サインアップの直前に `presignup.py` が動き、名前の形をチェックして、**確認コードなしで登録を完了** させます。
- `authFlows: { userPassword: true }`：ターミナルのクライアントから、名前とパスワードで直接サインインできるようにします。

> [!WARNING]
> 確認コードなしの簡易登録・パスワードの回復なし（`AccountRecovery.NONE`）は、学習用の簡略化です。本番のゲームでは、メールや電話の確認、ゲームのプラットフォームのアカウントとの連携などを使います。

### ⑤ GameLift Servers（Anywhere フリートとキュー）

GameLift Servers には、まだ L2 コンストラクトがないので、L1（`CfnLocation`・`CfnFleet`・`CfnGameSessionQueue`）で書きます。

- `CfnLocation`：**カスタムロケーション**。Anywhere フリートの「場所」で、名前は `custom-` で始めます（ここでは「自分の PC」という場所）。
- `CfnFleet`：`computeType: 'ANYWHERE'` で、**EC2 を借りないフリート** を作ります。ゲームサーバーを動かすコンピューターは、04 章で自分で登録します。
- `CfnGameSessionQueue`：FlexMatch が組んだ試合を、**どのフリートで開くか** を決めるキューです。行き先はこの Anywhere フリートだけです。

`fleet.node.addDependency(location)` で、ロケーションを作ってからフリートを作るように順番を決めています。

### ⑥ FlexMatch（ルールセット・SNS・マッチメイキング設定）

- **ルールセット**：`rulesets/starpick-rules.json` を読み込んで `CfnMatchmakingRuleSet` にします。`JSON.parse` で、JSON の書き間違いを `cdk synth` の時点で見つけます。
  - ルールセットは **一度作ると中身を変更できません**。そこで名前に版（`-v1`）を入れ、変えるときは `ruleSetVersion` を上げて **新しいルールセットを作る** ようにしています（05 章）。
- **SNS トピック**：FlexMatch の通知の送り先です。リソースポリシーで、`gamelift.amazonaws.com` が **このマッチメイキング設定の通知だけ** を発行できるようにしています（`aws:SourceArn` の条件）。
- **マッチメイキング設定**（`CfnMatchmakingConfiguration`）

| 設定 | 値 | 意味 |
|---|---|---|
| `flexMatchMode` | `WITH_QUEUE` | マッチができたら、キューを使ってゲームセッションまで作る |
| `requestTimeoutSeconds` | `120` | 2 分たっても相手が見つからなければ時間切れ |
| `acceptanceRequired` | `false` | 「このマッチで OK？」の確認はしない |
| `backfillMode` | `MANUAL` | 試合の途中で人を補充（バックフィル）しない |
| `notificationTarget` | SNS トピック | 状態が変わるたびに通知する |

### ⑦ Lambda 関数

| 関数 | 呼ばれ方 | 置き場所 | 主な権限 |
|---|---|---|---|
| `game-matchmaking-presignup` | Cognito のサインアップ前 | VPC の外 | ― |
| `game-matchmaking-matchmaking` | `POST /match` など | **VPC の外** | `gamelift:StartMatchmaking`・`StopMatchmaking`、players・tickets |
| `game-matchmaking-match-events` | SNS の通知 | VPC の外 | tickets |
| `game-matchmaking-report-result` | ゲームサーバー側から直接（IAM） | **VPC の中** | players・matches・history、Valkey |
| `game-matchmaking-leaderboard` | `GET /leaderboard`・`GET /me` | **VPC の中** | players・history（読み取り）、Valkey |

- GameLift の API を呼ぶ Lambda は、インターネット側の窓口に行く必要があるので **VPC の外** に置きます。
- Valkey を使う Lambda だけを **VPC の中** に置きます。
- `StartMatchmaking`・`StopMatchmaking` は、IAM で「どのリソースに対して」を指定できない操作なので、`resources: ['*']` にしています。
- それぞれの Lambda に、**保存期間 1 週間のロググループ** を明示的に作っています（`logGroupFor`）。`cdk destroy` でログも消えます。

### ⑧ API Gateway（HTTP API）

| ルート | 認可 | Lambda |
|---|---|---|
| `POST /match` | Cognito の JWT | matchmaking |
| `GET /match/{ticketId}`・`DELETE /match/{ticketId}` | Cognito の JWT | matchmaking |
| `GET /me` | Cognito の JWT | leaderboard |
| `GET /leaderboard` | なし（だれでも読める） | leaderboard |

`HttpUserPoolAuthorizer` は、リクエストの `Authorization: Bearer <ID トークン>` を API Gateway が検証してくれる **JWT オーソライザー** です。Lambda の中では、検証済みのクレーム（`cognito:username`）からプレイヤー名を取り出すだけで済みます。

> [!IMPORTANT]
> 試合結果を記録する `report-result` には、**API のルートを作っていません**。プレイヤーが持っている Cognito のトークンでは呼べず、ゲームサーバー側の AWS の認証情報（IAM）でしか呼べません。理由は 06 章で説明します。

### ⑨ 出力

デプロイが終わると、次の章で使う値が表示されます。`tools/` のスクリプトは、これらを CloudFormation から自動で読み込みます（`stack_outputs.py`）。

## 4. デプロイする

`infra` フォルダで、まずテンプレートを作れるか確認します。

```bash
cd infra
npx cdk synth -q
```

エラーが出なければ、デプロイします。

```bash
npx cdk deploy
```

IAM やセキュリティグループの変更の確認が表示されたら、内容を見て `y` を入力します。

> [!NOTE]
> デプロイには **10〜20 分ほど** かかります。いちばん時間がかかるのは ElastiCache Serverless の作成です。待っている間に、04 章の「1. スターピックのしくみ」を読んでおきましょう。

成功すると、次のような出力が表示されます（値は人によって違います）。

```text
Outputs:
GameMatchmakingStack.ApiUrl = https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com
GameMatchmakingStack.FleetId = fleet-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
GameMatchmakingStack.MatchmakingConfigName = game-matchmaking-config
GameMatchmakingStack.RuleSetName = game-matchmaking-rules-v1
...
```

## 5. コンソールで確認する

AWS マネジメントコンソールで、リージョンが **東京** になっていることを確認してから、次を見てみましょう。

- **Amazon GameLift Servers** → **フリート**：`game-matchmaking-anywhere` が **ACTIVE**（コンピュートタイプは Anywhere）
- **Amazon GameLift Servers** → **マッチメイキング設定**・**ルールセット**：`game-matchmaking-config`・`game-matchmaking-rules-v1`
- **ElastiCache** → **Valkey キャッシュ**：`game-matchmaking-cache` が **利用可能**
- **DynamoDB** → **テーブル**：`game-matchmaking-` で始まる 4 つのテーブル

> [!TIP]
> コンソールのメニュー名や画面は、時期によって変わることがあります。見つからないときは、上の検索欄でサービス名を検索してください。

---

## ✅ チェックリスト

- [ ] ①〜⑨ のそれぞれが何を作るかを説明できる
- [ ] `npx cdk deploy` が成功し、出力が表示された
- [ ] コンソールで、Anywhere フリートとマッチメイキング設定、Valkey キャッシュを確認できた

## 💡 考えてみよう

- ルールセットを「上書き」ではなく「版を上げて新しく作る」ようにしているのは、なぜでしょうか？ 変更できないこと以外の良い点も考えてみましょう。
- `report-result` を API Gateway のルートにしてしまうと、どんな困ったことが起きるでしょうか？

<details>
<summary>解答例</summary>

- FlexMatch のルールセットは作成後に変更できないためですが、版を分けると「どの版のルールで組まれた試合か」が名前で分かり、うまくいかなければ前の版に戻すことも簡単です。ルールの調整は「実験」なので、元に戻せることは大切です。
- API にすると、Cognito のトークンを持っているプレイヤーなら、だれでも「自分が勝った」という結果を送れてしまいます。レーティングやランキングを好きなように書き換えられてしまうので、ゲームサーバーだけが持つ IAM の権限でしか呼べないようにしています。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 GameLift につなぐ →](04-gamelift-anywhere.md)

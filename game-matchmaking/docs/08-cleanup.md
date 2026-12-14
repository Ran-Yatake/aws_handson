# 08 後片付け（必ず実施）

[← 07 リーダーボード](07-leaderboard.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)

## この章のゴール

- ゲームサーバーを止め、**Anywhere のコンピュートの登録を解除** できる
- `cdk destroy` で、この教材で作った AWS リソースをすべて削除できる
- 削除できたことを、コンソールと CLI で確認できる
- この教材の費用が、何によって、どのようにかかるのかを説明できる

---

> [!CAUTION]
> **ElastiCache Serverless for Valkey は、使っていなくても時間で費用がかかり続けます。** 実習が終わったら、**その日のうちに** この章の手順をすべて行ってください。翌日も続ける場合でも、いったん削除して、次回 `cdk deploy` し直すことをおすすめします（デプロイは 10〜20 分ほどです）。

## 1. 片付けの全体の流れ

![後片付けの流れ](../images/cleanup.svg)

| 順番 | やること | 自動か手動か |
|---|---|---|
| 1 | ボット・クライアント・`run_servers.py` を Ctrl+C で止める | 手動 |
| 2 | コンピュートの登録を解除する | 手動（スクリプト） |
| 3 | `cdk destroy` で AWS リソースを削除する | 自動 |
| 4 | 削除できたかを確認する | 手動 |
| 5 | 手元のファイルを片付ける（任意） | 手動 |

## 2. ゲームサーバーとボットを止める

`bots.py`・`play.py`・`run_servers.py` を動かしているすべてのターミナルで、**Ctrl+C** を押して止めます。`run_servers.py` は、子プロセス（ゲームサーバー）も止めてから終わります。

> [!NOTE]
> ゲームサーバーが止まると、GameLift Servers との接続が切れ、サーバープロセスの接続時間の課金も止まります。マッチングの途中だったチケットは、時間切れ（`TIMED_OUT`）で終わります。

## 3. コンピュートの登録を解除する

04 章で登録した自分の PC（コンピュート）の登録を解除します。`tools` フォルダで実行します。

```bash
python register_compute.py --deregister
python register_compute.py --list
```

`（登録されているコンピュートはありません）` と表示されれば OK です。

> [!IMPORTANT]
> コンピュートの登録は、CDK で作ったものではない（スクリプトで登録した）ので、**`cdk destroy` だけでは消えない場合があります**。登録が残っていると、フリートの削除に時間がかかったり、失敗したりすることがあります。**必ず `cdk destroy` の前に解除** してください。

## 4. cdk destroy で削除する

`infra` フォルダで実行します。

```bash
cd infra
npx cdk destroy
```

`Are you sure you want to delete: GameMatchmakingStack (y/n)?` と聞かれたら、`y` を入力します。

> [!NOTE]
> 削除には **15〜30 分ほど** かかることがあります。時間がかかる主な理由は次の 2 つです。
> - **ElastiCache Serverless** の削除
> - **VPC の中の Lambda** のネットワークインターフェース（ENI）の削除。Lambda を消したあと、AWS が ENI を片付けるまで、サブネットやセキュリティグループを削除できません。
>
> 途中で止まっているように見えても、しばらく待ってください。

`GameMatchmakingStack: destroyed` と表示されれば完了です。

### この教材のリソースと削除のされ方

| リソース | 削除のされ方 |
|---|---|
| ElastiCache Serverless（`game-matchmaking-cache`） | `cdk destroy` で削除（スナップショットは作らない設定） |
| DynamoDB のテーブル 4 つ | `cdk destroy` で削除（`RemovalPolicy.DESTROY`） |
| Anywhere フリート・カスタムロケーション・キュー | `cdk destroy` で削除 |
| ルールセット・マッチメイキング設定・SNS トピック | `cdk destroy` で削除 |
| Lambda 関数 5 つとロググループ | `cdk destroy` で削除（ロググループも CDK で作っている） |
| Cognito ユーザープール | `cdk destroy` で削除（登録したプレイヤーも消える） |
| VPC・サブネット・エンドポイント・セキュリティグループ | `cdk destroy` で削除 |
| API Gateway | `cdk destroy` で削除 |
| **コンピュートの登録** | **3 で手動で解除** |
| **ルールセットの古い版**（05 章で版を上げた場合） | 通常は自動で削除。残っていたら 5 で確認して手動で削除 |
| CDK のブートストラップ（`CDKToolkit` スタック） | 残る（ほかの教材でも使う。費用はごくわずか） |

## 5. 削除できたことを確認する

**CLI で確認する**

```bash
aws cloudformation describe-stacks --stack-name GameMatchmakingStack
```

`Stack with id GameMatchmakingStack does not exist` というエラーになれば、スタックは削除されています。

```bash
aws gamelift list-fleets
aws gamelift describe-matchmaking-rule-sets --query "RuleSets[].RuleSetName"
aws elasticache describe-serverless-caches --query "ServerlessCaches[].ServerlessCacheName"
```

`game-matchmaking` のフリート・ルールセット・キャッシュが出てこなければ OK です。

> [!TIP]
> ルールセットの古い版（`game-matchmaking-rules-v1` など）が残っていた場合は、次のコマンドで削除できます（ルールセット自体に費用はかかりません）。
> `aws gamelift delete-matchmaking-rule-set --name game-matchmaking-rules-v1`

**コンソールで確認する**（リージョンが **東京** になっていることを確認）

- **CloudFormation**：`GameMatchmakingStack` がない
- **Amazon GameLift Servers**：フリート・マッチメイキング設定・ルールセット・カスタムロケーションに `game-matchmaking` がない
- **ElastiCache**：`game-matchmaking-cache` がない
- **VPC**：`game-matchmaking-vpc` がない
- **CloudWatch Logs**：`/aws/lambda/game-matchmaking-` で始まるロググループがない

> [!WARNING]
> 09 章の発展課題で **マネージド EC2 フリート** やコンテナフリートを作った場合は、`cdk destroy` とは別に、**そのフリートを必ず削除** してください。インスタンスが動いている間、時間で費用がかかり続けます。GameLift Servers のコンソールの **フリート** で、`ACTIVE` のフリートが 1 つも残っていないことを確認しましょう。アップロードしたビルドも削除します。

## 6. 手元のファイルを片付ける（任意）

次のファイルやフォルダは、手元にだけあるものです。必要なければ、エクスプローラー（Mac は Finder）で削除してかまいません。

| 場所 | 中身 |
|---|---|
| `tools/.players/` | プレイヤーのパスワードとトークン（ユーザープールを消したので、もう使えない） |
| `tools/.compute.json` | 登録したコンピュートの情報 |
| `tools/.venv/` | Python の仮想環境 |
| `server/starpick-server`（`.exe`） | ビルドしたゲームサーバー |
| `infra/node_modules/`・`infra/cdk.out/` | CDK のパッケージと生成物 |

## 7. 費用のかかり方をふり返る

| サービス | 何に対して費用がかかるか | 放置すると | 目安 |
|---|---|---|---|
| **ElastiCache Serverless for Valkey** | 保存量（GB・時間。**最低の保存量あり**）と処理量（ECPU） | **時間でかかり続ける** | 1 日あたり数十円程度 |
| GameLift Servers（Anywhere） | 配置したゲームセッションの数と、サーバープロセスの接続時間 | プロセスを止めればかからない | 無料利用枠の範囲〜数円程度 |
| FlexMatch | マッチングしたプレイヤーの数と、マッチングの処理時間 | 申し込みがなければほぼかからない | 数円程度 |
| Lambda・API Gateway・SNS | 呼び出し回数と時間 | 使わなければかからない | 無料利用枠の範囲〜数円程度 |
| DynamoDB（オンデマンド） | 読み書きの回数と保存量 | 保存量の分だけ（ごくわずか） | 数円程度 |
| Cognito | 月間のアクティブユーザー数 | ほぼかからない | 無料利用枠の範囲 |
| CloudWatch Logs | ログの量 | 保存期間 1 週間で消える | 数円程度 |
| （作らない）NAT ゲートウェイ・インターフェース型エンドポイント | 時間 + データ量 | ― | ― |
| （09 章）マネージド EC2 フリート | インスタンスの時間 | **時間でかかり続ける** | 1 日あたり数百円〜 |

> [!NOTE]
> 金額は目安で、使い方や料金の改定によって変わります。正確な金額は、各サービスの公式料金ページと、Billing and Cost Management の **Cost Explorer** で確認してください。費用が反映されるまで、1 日ほどかかることがあります。

---

## ✅ チェックリスト

- [ ] ボット・クライアント・`run_servers.py` をすべて止めた
- [ ] `register_compute.py --list` で、コンピュートが残っていないことを確認した
- [ ] `npx cdk destroy` が完了した
- [ ] CLI とコンソールで、フリート・ルールセット・キャッシュ・VPC が残っていないことを確認した
- [ ] （09 章を試した場合）マネージドフリートとビルドを削除した

## 💡 考えてみよう

- この教材で「時間でかかり続ける」リソースは何でしょうか？ それを減らすために、どんな工夫をしていたでしょうか？
- コンピュートの登録のように、CDK（CloudFormation）の外で作ったものは、なぜ消し忘れやすいのでしょうか？ 消し忘れを防ぐには、どうすればよいでしょうか？

<details>
<summary>解答例</summary>

- ElastiCache Serverless（最低の保存量の分）と、動かしている間のゲームサーバーのプロセス（接続時間）です。ノードベースではなく Serverless を選ぶ、上限を決める、NAT ゲートウェイやインターフェース型エンドポイントを作らない、EC2 のフリートではなく Anywhere を使う、といった工夫をしていました。
- CloudFormation は、自分で作ったリソースしか知らないので、`cdk destroy` で一緒に消してくれません。対策として、手で作ったものを手順書（この章）に書いておく、作成と削除のスクリプトを対にしておく（`register_compute.py` と `--deregister`）、タグを付けてあとから探せるようにする、予算アラートで気づけるようにする、などがあります。

</details>

[← 07 リーダーボード](07-leaderboard.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)

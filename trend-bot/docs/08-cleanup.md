# 08 後片付け（必ず実施）

[← 07 ダッシュボード](07-visualize.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

> [!CAUTION]
> **OpenSearch のドメインと Kinesis のストリームは、使っていなくても 1 時間ごとに料金がかかります。** 1 か月放置すると数千円以上になることがあります。授業が終わったら、**その日のうちに** この章の手順を実施してください。

## この章のゴール

- 作ったリソースを **すべて削除** できる
- 削除できたことを **自分の目で確認** できる

---

## 1. 削除されるもの

![後片付けの流れ](../images/cleanup.svg)

`cdk destroy` を実行すると、スタック `TrendBotStack` で作ったリソースがまとめて削除されます。

| リソース | 削除されると… |
|---|---|
| OpenSearch のドメイン `trend-bot` | 保存した投稿・作ったグラフやダッシュボードも **すべて消えます** |
| Kinesis のストリーム `trend-bot-stream` | 残っていたデータも消えます |
| EventBridge Scheduler `trend-bot-collect` | 定期的な収集が止まります |
| Lambda 3 つ、ロググループ | ログも消えます |
| API Gateway | トレンドページは表示できなくなります |
| Secrets Manager `trend-bot/opensearch-admin` | パスワードが削除されます |

> [!TIP]
> Dashboards で作ったダッシュボードを残しておきたい場合は、削除する前に **Dashboards Management → Saved objects → Export** で、設定をファイルに保存しておけます（データそのものは保存されません）。

## 2. 送信中のスクリプトを止める

`post_samples.py --interval 3` を動かしたままの場合は、ターミナルで `Ctrl + C` を押して止めます。トレンドページのタブも閉じておきましょう（60 秒ごとに API を呼び続けるため）。

## 3. スタックを削除する

```bash
cd infra
npx cdk destroy
```

`Are you sure you want to delete: TrendBotStack (y/n)?` と聞かれたら `y` を入力します。

- **完了まで 10〜20 分** ほどかかります（ほとんどが OpenSearch のドメインの削除時間です）。
- `✅  TrendBotStack: destroyed` と表示されれば完了です。

## 4. 削除できたことを確認する

コンソールで、リージョンが **東京** になっていることを確認してから、次を確認します。

| コンソール | 確認すること |
|---|---|
| CloudFormation | `TrendBotStack` が一覧にない（または `DELETE_COMPLETE`） |
| Amazon OpenSearch Service → ドメイン | `trend-bot` がない |
| Kinesis → データストリーム | `trend-bot-stream` がない |
| Amazon EventBridge → スケジュール | `trend-bot-collect` がない |

CLI でも確認できます。

```bash
aws opensearch list-domain-names
aws kinesis list-streams
```

`trend-bot` と `trend-bot-stream` が含まれていなければ OK です。

> [!NOTE]
> OpenSearch のドメインは、削除の処理中もしばらく一覧に表示されることがあります。数分おいてから、もう一度確認してください。

## 5. 料金を確認する

数日後に、**Billing and Cost Management → 請求書 (Bills)** で、OpenSearch Service・Kinesis・Comprehend の料金が増え続けていないことを確認しましょう。02 章で設定した予算アラートのメールが届いていないかも確認します。

## 6. うまく削除できないとき

| 症状 | 対処 |
|---|---|
| `cdk destroy` が `DELETE_FAILED` で止まった | CloudFormation の **イベント** タブで、失敗したリソースと理由を確認します。原因を取り除いてから、もう一度 `npx cdk destroy` を実行します |
| 認証の期限が切れていた（`ExpiredToken` など） | 02 章の方法で再ログインしてから、もう一度 `npx cdk destroy` を実行します |
| 再デプロイすると「シークレットが削除予定 (scheduled for deletion)」というエラーになる | Secrets Manager のシークレットは、削除後しばらく **復元できる期間** が設けられることがあり、その間は同じ名前で作れません。講師に相談のうえ、`aws secretsmanager delete-secret --secret-id trend-bot/opensearch-admin --force-delete-without-recovery` で完全に削除してから再デプロイします |
| `cdk` コマンドが見つからない | `infra` フォルダで `npm install` を実行してから、もう一度試します |

> [!WARNING]
> どうしても `cdk destroy` がうまくいかない場合は、**そのままにせず** 講師に相談してください。最低限、コンソールの **OpenSearch Service → ドメイン → trend-bot → 削除** と、**Kinesis → trend-bot-stream → 削除** だけは先に行うと、大きな料金の発生を防げます。

## 7. 学生の PC のファイル

不要であれば、次のフォルダも削除してかまいません（どれも作り直せます）。

- `infra/node_modules`、`infra/cdk.out`
- `tools/.venv`
- `response.json`（`aws lambda invoke` で作られたファイル）

---

## ✅ チェックリスト

- [ ] `npx cdk destroy` が完了した
- [ ] OpenSearch のドメイン `trend-bot` が消えたことを確認した
- [ ] Kinesis のストリーム `trend-bot-stream` が消えたことを確認した
- [ ] 数日後に、料金が増えていないことを確認する（予定を入れておく）

[← 07 ダッシュボード](07-visualize.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

# 08 後片付け（必ず実施）

[← 07 ダッシュボード](07-dashboard.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

> [!CAUTION]
> **Managed Service for Apache Flink のアプリ（実行中）と、Kinesis のシャード（2 本）は、使っていなくても 1 時間ごとに料金がかかります。** とくに Flink は、動かしたまま 1 日放置すると千円前後、1 か月放置すると数万円になることがあります。Flink を止めていても、Kinesis のシャードだけで 1 か月に数千円かかります。授業が終わったら、**その日のうちに** この章の手順を実施してください。

## この章のゴール

- 作ったリソースを **すべて削除** できる
- 削除できたことを **自分の目で確認** できる

---

## 1. 削除されるもの

![後片付けの流れ](../images/cleanup.svg)

`cdk destroy` を実行すると、スタック `MarketDashboardStack` で作ったリソースがまとめて削除されます。

| リソース | 削除されると… |
|---|---|
| Flink のアプリ `market-dashboard-flink` | 実行中なら停止してから削除されます。KPU の課金が止まります |
| Kinesis のストリーム `market-dashboard-ticks`・`market-dashboard-signals` | 残っていたデータも消えます。シャードの課金が止まります |
| DynamoDB のテーブル `market-dashboard-latest`・`market-dashboard-alerts` | 保存した最新値・アラートも **すべて消えます** |
| AppSync の Event API `market-dashboard-events` | API キーも無効になり、ダッシュボードは接続できなくなります |
| Lambda 2 つ（writer・snapshot）と関数 URL | URL は使えなくなります |
| ロググループ（Lambda 2 つ・Flink） | ログも消えます |
| IAM ロール | Flink と Lambda のロールが消えます |

## 2. 送信と画面を止める

1. `ticker.py` を動かしているターミナルで、`Ctrl + C` を押して止めます。
2. ダッシュボードのタブを閉じます（開いたままだと、AppSync Events の接続が続きます）。

## 3. （先に）Flink のアプリを止める

`cdk destroy` でも Flink のアプリは削除されますが、**まず止めておく** と、万が一 `cdk destroy` が失敗しても KPU の課金はすぐに止まります。

```bash
aws kinesisanalyticsv2 stop-application --application-name market-dashboard-flink
```

すでに止まっている（`READY`）場合は、エラーになりますが問題ありません。

## 4. スタックを削除する

```bash
cd infra
npx cdk destroy
```

`Are you sure you want to delete: MarketDashboardStack (y/n)?` と聞かれたら `y` を入力します。

- **完了まで 5〜10 分** ほどかかります。
- `✅  MarketDashboardStack: destroyed` と表示されれば完了です。

## 5. 削除できたことを確認する

コンソールで、リージョンが **東京** になっていることを確認してから、次を確認します。

| コンソール | 確認すること |
|---|---|
| CloudFormation | `MarketDashboardStack` が一覧にない（または `DELETE_COMPLETE`） |
| Managed Apache Flink → アプリケーション | `market-dashboard-flink` がない |
| Kinesis → データストリーム | `market-dashboard-ticks`・`market-dashboard-signals` がない |
| DynamoDB → テーブル | `market-dashboard-latest`・`market-dashboard-alerts` がない |
| AppSync → API | `market-dashboard-events` がない |

CLI でも確認できます。

```bash
aws kinesisanalyticsv2 list-applications --query "ApplicationSummaries[].ApplicationName"
aws kinesis list-streams --query "StreamNames"
```

`market-dashboard-flink`、`market-dashboard-ticks`、`market-dashboard-signals` が含まれていなければ OK です。

## 6. 手動で削除するもの（任意）

`cdk destroy` では消えないものがあります。どれも、そのままにしても料金はごくわずかか、かかりません。

| もの | 説明 | 消し方 |
|---|---|---|
| CDK のブートストラップ用の S3 バケット（`cdk-hnb659fds-assets-…`）の中のファイル | Flink のアプリの zip（約 11 MB）や Lambda のコードが残ります。S3 の保存料金がわずかにかかります | 同じアカウントで他の CDK のプロジェクトを使っていない場合は、講師に相談のうえ、バケットの中のファイルを削除します |
| CDK のブートストラップのスタック（`CDKToolkit`） | 他の教材でも使うので、ふつうは残しておきます | 講師の指示に従ってください |
| 予算アラート（02 章） | 料金はかかりません | 残しておくことをおすすめします |

## 7. 料金を確認する

数日後に、**Billing and Cost Management → 請求書 (Bills)** で、Managed Service for Apache Flink（請求書では「Kinesis Analytics」と表示されることがあります）・Kinesis・AppSync の料金が増え続けていないことを確認しましょう。02 章で設定した予算アラートのメールが届いていないかも確認します。

## 8. うまく削除できないとき

| 症状 | 対処 |
|---|---|
| `cdk destroy` が `DELETE_FAILED` で止まった | CloudFormation の **イベント** タブで、失敗したリソースと理由を確認します。原因を取り除いてから、もう一度 `npx cdk destroy` を実行します |
| Flink のアプリの削除で失敗した | アプリが `STARTING` や `UPDATING` などの途中の状態だと削除できません。数分待ってから、もう一度 `npx cdk destroy` を実行します |
| 認証の期限が切れていた（`ExpiredToken` など） | 02 章の方法で再ログインしてから、もう一度 `npx cdk destroy` を実行します |
| `Flink のコネクタが見つかりません` と表示されて `cdk destroy` が動かない | `cdk destroy` でもアプリの定義を読み込むためです。`npx cdk destroy -c skipJarCheck=true` で実行します |
| `cdk` コマンドが見つからない | `infra` フォルダで `npm install` を実行してから、もう一度試します |

> [!WARNING]
> どうしても `cdk destroy` がうまくいかない場合は、**そのままにせず** 講師に相談してください。最低限、コンソールの **Managed Apache Flink → market-dashboard-flink → 停止**、**Kinesis → 2 本のストリーム → 削除** だけは先に行うと、大きな料金の発生を防げます。

## 9. 学生の PC のファイル

不要であれば、次のフォルダ・ファイルも削除してかまいません（どれも作り直せます）。

- `infra/node_modules`、`infra/cdk.out`
- `tools/.venv`
- `flink/lib/` の JAR ファイル（`download_connector.py` でもう一度取得できます）

ブラウザに保存したダッシュボードの設定（API キーを含む）は、スタックを削除すると使えなくなりますが、気になる場合はブラウザの **サイトデータの削除** で消せます。

---

## ✅ チェックリスト

- [ ] `ticker.py` を止め、ダッシュボードのタブを閉じた
- [ ] `npx cdk destroy` が完了した
- [ ] Flink のアプリ `market-dashboard-flink` が消えたことを確認した
- [ ] Kinesis のストリーム 2 本が消えたことを確認した
- [ ] 数日後に、料金が増えていないことを確認する（予定を入れておく）

## 💡 考えてみよう

- Flink のアプリを「止める」ことと、スタックを「削除する」ことの、料金の面での違いは何でしょうか？

<details>
<summary>解答例</summary>

- Flink を止めると **KPU の課金だけ** が止まります。Kinesis のシャード（2 本）は残るので、その時間課金は続きます。スタックを削除すると、Kinesis も含めて時間課金されるリソースがすべてなくなります。「次の授業までの数日間」でも、止めるだけではなく削除しておくのが安全です（`cdk deploy` で数分で作り直せます）。

</details>

[← 07 ダッシュボード](07-dashboard.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

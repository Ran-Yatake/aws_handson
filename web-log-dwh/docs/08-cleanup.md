# 08 後片付け（必ず実施）

[← 07 Redshift Serverless](07-redshift.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

> [!CAUTION]
> この教材のリソースは、ほとんどが「使った分だけ」の課金ですが、**S3 のデータ・Redshift のストレージ・Secrets Manager は、置いてあるだけで毎月課金** されます。また、**Redshift Serverless は、クエリを実行するたびに RPU 時間（最低 60 秒ぶん）** が課金されます。ダッシュボードやスケジュールされたクエリなどが残っていると、知らないうちに料金がかかり続けることもあります。授業が終わったら、**その日のうちに** この章の手順を実施してください。

## この章のゴール

- 作ったリソースを **すべて削除** できる
- `cdk destroy` では消えないものを、**手動で削除** できる
- 削除できたことを **自分の目で確認** できる

---

## 1. 削除されるもの

![後片付けの流れ](../images/cleanup.svg)

`cdk destroy` を実行すると、スタック `WebLogDwhStack` で作ったリソースがまとめて削除されます。

| リソース | 削除されると… |
|---|---|
| S3 バケット `weblog-dwh-data-…` | 保存したログ（JSON・Parquet）も **すべて消えます**（`autoDeleteObjects`） |
| S3 バケット `weblog-dwh-athena-results-…` | Athena のクエリ結果も消えます |
| Firehose `weblog-dwh-parquet`、`weblog-dwh-json` | ログを受け取れなくなります |
| Glue データベース `weblog_db`、Crawler | Crawler が作ったテーブルも一緒に消えます |
| Athena ワークグループ `weblog-dwh-wg` | 保存済みクエリ・クエリの履歴も消えます |
| Redshift Serverless の名前空間・ワークグループ | 取り込んだテーブル・外部スキーマも **すべて消えます**（スナップショットは作りません） |
| VPC、IAM ロール、Lambda、API Gateway、ロググループ | 自作サイトは表示できなくなります |
| Secrets Manager `weblog-dwh/redshift-admin` | パスワードが削除されます（後述の注意あり） |

> [!TIP]
> ワークシートの記入が終わっていない場合は、**削除する前に** 結果をメモやスクリーンショットで残しておきましょう。Athena の結果は CSV でダウンロードできます。

## 2. 送信中のスクリプトを止める

`generate_logs.py` を動かしたままの場合は、ターミナルで `Ctrl + C` を押して止めます。自作サイトのタブも閉じておきましょう。

## 3. スタックを削除する

```bash
cd infra
npx cdk destroy
```

`Are you sure you want to delete: WebLogDwhStack (y/n)?` と聞かれたら `y` を入力します。

- **完了まで 10〜15 分** ほどかかります（Redshift Serverless のワークグループの削除に時間がかかります）。
- `✅  WebLogDwhStack: destroyed` と表示されれば完了です。

## 4. `cdk destroy` では消えないものを削除する

次のものは、CDK のスタックの外で自動的に作られるため、`cdk destroy` では削除されません。どれも料金はごくわずかですが、きれいに片付けておきましょう。

| もの | 作られた理由 | 削除方法 |
|---|---|---|
| ロググループ `/aws-glue/crawlers` | Crawler の実行ログ（**ほかの Crawler と共通**） | CloudWatch → ロググループ。**ほかに Glue Crawler を使っていなければ** 削除 |
| ロググループ `/aws/lambda/WebLogDwhStack-CustomS3AutoDeleteObjects…` | `autoDeleteObjects` 用の Lambda のログ | CloudWatch → ロググループで削除 |
| Redshift の使用制限 | 07 章で設定（ワークグループと一緒に消えます） | 確認のみ |
| クエリエディタ v2 に保存したクエリ・設定 | 07 章で接続したとき | そのままでも料金はかかりません |

CLI で削除する場合は、次のようにします（ロググループ名は `aws logs describe-log-groups` で確認してください）。

```bash
aws logs describe-log-groups --log-group-name-prefix /aws/lambda/WebLogDwhStack --query "logGroups[].logGroupName"
aws logs delete-log-group --log-group-name <上で表示された名前>
```

## 5. 削除できたことを確認する

コンソールで、リージョンが **東京** になっていることを確認してから、次を確認します。

| コンソール | 確認すること |
|---|---|
| CloudFormation | `WebLogDwhStack` が一覧にない（または `DELETE_COMPLETE`） |
| Amazon Redshift → Redshift Serverless | 名前空間・ワークグループ `weblog-dwh` がない |
| Amazon Data Firehose | `weblog-dwh-parquet`、`weblog-dwh-json` がない |
| S3 | `weblog-dwh-data-…`、`weblog-dwh-athena-results-…` がない |
| AWS Glue → データベース | `weblog_db` がない |

CLI でも確認できます。

```bash
aws redshift-serverless list-workgroups --query "workgroups[].workgroupName"
aws firehose list-delivery-streams
aws s3 ls | grep weblog-dwh
```

`weblog-dwh` を含むものが表示されなければ OK です（Windows の PowerShell では `grep` の代わりに `Select-String weblog-dwh` を使います）。

## 6. 料金を確認する

数日後に、**Billing and Cost Management → 請求書 (Bills)** で、Redshift・Athena・Firehose・Glue・S3 の料金が増え続けていないことを確認しましょう。02 章で設定した予算アラートのメールが届いていないかも確認します。

## 7. うまく削除できないとき

| 症状 | 対処 |
|---|---|
| `cdk destroy` が `DELETE_FAILED` で止まった | CloudFormation の **イベント** タブで、失敗したリソースと理由を確認します。原因を取り除いてから、もう一度 `npx cdk destroy` を実行します |
| Redshift のワークグループの削除で失敗した | クエリエディタ v2 で実行中のクエリがないか確認し、タブを閉じてから、少し待ってもう一度 `npx cdk destroy` を実行します |
| 認証の期限が切れていた（`ExpiredToken` など） | 02 章の方法で再ログインしてから、もう一度 `npx cdk destroy` を実行します |
| 再デプロイすると「シークレットが削除予定 (scheduled for deletion)」というエラーになる | Secrets Manager のシークレットは、削除後しばらく **復元できる期間** が設けられることがあり、その間は同じ名前で作れません。講師に相談のうえ、`aws secretsmanager delete-secret --secret-id weblog-dwh/redshift-admin --force-delete-without-recovery` で完全に削除してから再デプロイします |
| `cdk` コマンドが見つからない | `infra` フォルダで `npm install` を実行してから、もう一度試します |

> [!WARNING]
> どうしても `cdk destroy` がうまくいかない場合は、**そのままにせず** 講師に相談してください。最低限、コンソールの **Redshift Serverless → ワークグループ → weblog-dwh → 削除** と、**名前空間 → weblog-dwh → 削除**、**S3 のバケットを空にして削除** だけは先に行うと、料金の発生を防げます。

## 8. 学生の PC のファイル

不要であれば、次のフォルダ・ファイルも削除してかまいません（どれも作り直せます）。

- `infra/node_modules`、`infra/cdk.out`
- `tools/.venv`
- `tools/try.jsonl` など、`--out` で書き出したファイル

---

## ✅ チェックリスト

- [ ] `npx cdk destroy` が完了した
- [ ] Redshift Serverless の名前空間・ワークグループが消えたことを確認した
- [ ] S3 のバケット 2 つが消えたことを確認した
- [ ] `cdk destroy` で消えないロググループを確認し、不要なものを削除した
- [ ] 数日後に、料金が増えていないことを確認する（予定を入れておく）

## 💡 考えてみよう

- 本番環境では、`autoDeleteObjects: true` や `RemovalPolicy.DESTROY` を使わないことが多いです。なぜでしょうか？

<details>
<summary>解答例</summary>

本番のデータ（何年分ものログや売上のデータ）は、一度消すと二度と戻りません。スタックを間違えて削除したり、コードの変更でリソースが作り直されたりしたときに、**データまで一緒に消えてしまう事故** を防ぐため、本番では `RemovalPolicy.RETAIN`（スタックを消してもリソースを残す）を使うのが一般的です。Redshift でも、削除の前に **最終スナップショット** を取る設定にします。

</details>

[← 07 Redshift Serverless](07-redshift.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

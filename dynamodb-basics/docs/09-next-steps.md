# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

## この章のゴール

- 注文テーブルを本番に近づけるための、発展の方向を知る
- うまく動かないときに、どこを見ればよいかがわかる

---

## 1. 発展課題

> [!NOTE]
> 発展課題で紹介する機能は、名前・画面・料金が変わることがあります（執筆時点の情報）。試す前に公式ドキュメントで確認し、**試したら必ず後片付け** をしましょう。

### 課題 1：注文番号だけで探せるようにする

`orderId` をパーティションキーにした GSI を足し、`customerId` がわからなくても 1 件を探せるようにしてみましょう。射影はどれを選びますか。

### 課題 2：スパースインデックスにする

未発送の注文にだけ `pendingSince` を付け、発送したら属性を消すようにして、**未発送だけが入る GSI** を作ってみましょう。GSI の項目数を、`status-orderId-index` と比べます。

### 課題 3：マルチ属性キーを使う

GSI のソートキーに `status` と `amount` の 2 つの属性を並べ、「C-001 さんの未発送の注文を、金額の順に」を 1 回の Query で取り出してみましょう。どの属性から順に指定しなければならないかも、確かめます。

### 課題 4：期限切れの取り置きだけを Lambda に渡す

トリガーの **フィルター条件** に、次のパターンを設定すると、TTL の削除だけで関数が動きます。余計な呼び出しが減ります。

```json
{"userIdentity": {"type": ["Service"], "principalId": ["dynamodb.amazonaws.com"]}}
```

### 課題 5：シングルテーブル設計を調べる

お客さんの情報・注文・商品を **1 つのテーブル** に入れ、`PK = CUSTOMER#C-001`、`SK = ORDER#20261216-0017` のようなキーで見分ける設計があります。1 回の Query で「お客さんの情報と注文」をまとめて読める利点と、読みにくくなる欠点を整理してみましょう。

### 課題 6：S3 にエクスポートして分析する

PITR を有効にしたテーブルは、**S3 にエクスポート** できます。テーブルの読み込みキャパシティーは消費しません。Amazon Athena で「商品ごとの売上」を集計してみましょう。

### 課題 7：API から使う

入門編「[Lambda と API Gateway ではじめるサーバーレス API](../../serverless-api-basics/README.md)」の構成で、この注文テーブルを **Query** する API を考えてみましょう。Lambda の実行ロールには、テーブルとインデックスの、どの ARN が必要でしょうか（ヒント：`table/kotori-orders/index/*`）。

### 課題 8：権限を絞る

IAM の条件キー `dynamodb:LeadingKeys` を使い、「自分の `customerId` の注文だけ」を読めるポリシーを書いてみましょう。応用編「[認証付きのチームボード](../../serverless-auth-app/README.md)」が参考になります。

### 課題 9：スロットリングを見張る

CloudWatch の `ReadThrottleEvents`・`WriteThrottleEvents` にアラームを付け、**CloudWatch Contributor Insights** で、アクセスの多いキーを調べてみましょう（Contributor Insights には料金がかかります）。CloudWatch の基本は、入門編「[CloudWatch で監視とアラートを始めよう](../../cloudwatch-monitoring/README.md)」で学べます。

## 2. トラブルシューティング

| 症状 | よくある原因 | 確かめること・対処 |
|---|---|---|
| `NoCredentialsError`・`ExpiredToken` | 認証情報がない・期限切れ | `aws sts get-caller-identity`。`aws sso login` や `aws login` をやり直す |
| `ResourceNotFoundException` | テーブル名の間違い・リージョンが違う・作成中 | `aws dynamodb list-tables`、ステータスがアクティブか |
| `ValidationException: The provided key element does not match the schema` | キーが足りない・型が違う | `kotori-orders` の GetItem には **両方のキー** が必要 |
| `ValidationException: ... reserved keyword: status` | 予約語をそのまま式に書いた | `ExpressionAttributeNames` で `#s` = `status` のように置き換える |
| `ValidationException: Type mismatch for Index Key amount` | `amount` を文字列で入れた | インデックスのキーは、決めた型（数値）で入れる |
| 比較スクリプトに「LSI がありません」と出る | テーブルを作るときに LSI を忘れた | テーブルを削除して、03 章の 2 から作り直す |
| GSI がなかなかアクティブにならない | 既存の項目をコピーしている | 数分以上待つ。テーブルはその間も使える |
| GSI を Query したら、書いたばかりの項目がない | GSI は結果整合性 | 少し待つ。すぐに必要なら、テーブルを強い整合性で読む |
| Query の結果が途中までしかない | 1 MB の上限 | `LastEvaluatedKey` がなくなるまで続けて読む |
| `TransactionCanceledException` | 条件に合わない・ほかの書き込みとぶつかった | `CancellationReasons` を順番に見る |
| `throttle_test.py` で断られない | Auto Scaling がオン・ユニットが 1 より大きい・オンデマンドになっている | `kotori-lab-provisioned` のキャパシティーの設定 |
| 期限が過ぎた取り置きが消えない | TTL の削除は数日以内／属性名の大文字小文字／文字列型・ミリ秒 | **追加の設定** タブの TTL の属性名、`expiresAt` が 10 桁の数値か |
| Lambda が動かない | トリガーの準備中・権限不足・ストリームがオフ | トリガーの状態、`AWSLambdaDynamoDBExecutionRole`、**エクスポートとストリーム** タブ |
| Lambda で同じエラーがくり返される | 失敗した記録で止まっている | 再試行の回数、CloudWatch Logs のエラー、**IteratorAge** |
| PITR で、戻したい時刻が選べない | 有効にする前・直近の約 5 分 | 復元できる最も早い時刻・最も遅い時刻を確かめる |
| テーブルを削除できない | 削除保護・復元やインデックスの作成中 | **追加の設定** タブ、ステータスがアクティブになるまで待つ |

---

## ✅ チェックリスト

- [ ] 発展課題から、次に試したいものを 1 つ選んだ
- [ ] 「予約語」のエラーの直し方がわかる
- [ ] スロットリングが起きたときに見る場所を 2 つ言える

## 💡 考えてみよう

- 課題 5 のシングルテーブル設計は、いつでも最善でしょうか。
- 注文テーブルが 5 年分たまり、読まれるのはほとんど直近の 3 か月だけです。費用を下げる方法を 2 つ考えてください。

<details>
<summary>解答例</summary>

- いつでも最善とは限りません。**一緒に読むもの** が多いときは、Query の回数を減らせます。一方で、キーの意味がわかりにくくなり、新しい問いを足すのも難しくなります。一緒に読まないデータは、テーブルを分けたほうが、権限・バックアップ・TTL を別々に設定できて扱いやすくなります。
- ① **TTL ＋ ストリーム** で、古い注文を S3 に書き出してからテーブルから消す。② 古い注文を別のテーブルに移し、テーブルクラスを **Standard-IA** にする。ほかに、使っていない GSI を消す方法もあります。

</details>

## 📝 SAA 試験のポイント

- 「DynamoDB のデータを、**本番のテーブルに負荷をかけずに分析** したい」→ **S3 へのエクスポート ＋ Athena**（PITR が必要）。
- 「**特定のキーにアクセスが集中**」→ キー設計の見直し・シャーディング・**DAX**。**Contributor Insights** で原因のキーを調べる。
- 「**自分のデータだけ** を読ませたい」→ `dynamodb:LeadingKeys` の条件。
- 「古いデータの保存費用を下げたい」→ **TTL**、**Standard-IA** テーブルクラス、S3 への移動。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

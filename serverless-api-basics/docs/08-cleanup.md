# 08 後片付け（必ず実施）

[← 07 答え合わせ（CDK）](07-cdk.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- CDK のスタックを `npx cdk destroy` で削除した
- コンソールで作ったもの（API・関数・テーブル・ロググループ・IAM ロール）を、**正しい順番で** 削除した
- `leftovers.py` やコンソールで、**この教材のものが残っていない** ことを確かめた
- 翌日に、費用が増えていないことを確かめる予定を立てた

---

> [!CAUTION]
> この教材の API には **認証がありません**。残しておくと、URL を知っている人がだれでも呼べ、そのぶん課金されます。また、**DynamoDB のデータ** と **CloudWatch Logs のログ** は、残っている間ずっと保存の費用がかかります（少額でも、ロググループは **関数を消しても自動では消えません**）。実習が終わったら、**その日のうちに** この章を実施してください。

![後片付けの流れ](../images/cleanup.svg)

作業の前に、コンソールの右上のリージョンが **アジアパシフィック (東京)** であることを確かめてください。06 章の簡易 Web サーバー（`python -m http.server`）を動かしたままなら、ターミナルで **Ctrl + C** を押して止めます。

## 1. CDK のスタックを削除する

07 章でデプロイした人は、`infra` フォルダで実行します。

```bash
npx cdk destroy
```

`Are you sure you want to delete: ServerlessApiBasicsStack (y/n)?` と聞かれたら `y` を入力します。**1〜3 分** ほどで、次のものがまとめて消えます。

- HTTP API `serverless-api-basics-api`（ルート・統合・ステージ）
- Lambda 関数 `serverless-api-basics-notices-api` と、そのリソースベースのポリシー
- ロググループ `/aws/lambda/serverless-api-basics-notices-api`（`RemovalPolicy.DESTROY` のため）
- 実行ロール `serverless-api-basics-notices-api-role`
- DynamoDB テーブル `serverless-api-basics-notices`（**データごと**）

> [!NOTE]
> CDK の **ブートストラップ**（`CDKToolkit` というスタックと、その S3 バケット）は残ります。ほかの教材でも使うので、残しておいて構いません（Lambda のコードの zip が入っていますが、ごくわずかで、費用もほとんどかかりません）。完全に消したい場合は、講師に確認してください。

## 2. コンソールで作ったものを削除する（この順番で）

**外から呼ばれる入口（API）を最初にふさぎ**、権限（IAM ロール）は **最後** に消します。

### ① API Gateway の API を削除する

1. **API Gateway** → **API** で `sorairo-notices-http-api` を選びます。
2. **アクション** → **削除**（または API を開いて右上の **削除**）を押し、確認のため API の名前などを入力して **削除** します。
3. 05 章の `<API の URL>/notices` をブラウザで開いても、つながらない（`{"message":"Not Found"}` やエラーになる）ことを確かめます。

### ② Lambda 関数を削除する

1. **Lambda** → **関数** で `sorairo-notices-api` と `sorairo-hello` にチェックを付けます。
2. **アクション** → **削除** を押し、確認の文字（`confirm` など）を入力して **削除** します。

> [!NOTE]
> 06 章で **予約済み同時実行数** を設定したままでも、関数を削除すれば一緒に消えます。

### ③ DynamoDB のテーブルを削除する

1. **DynamoDB** → **テーブル** で `sorairo-notices` にチェックを付け、**削除** を押します。
2. **このテーブルのオンデマンドバックアップを作成する** などの選択肢が表示されたら、**チェックを外します**（バックアップを作ると、その保存の費用がかかります）。
3. 確認の文字（`confirm` など）を入力して **削除** します。

> [!WARNING]
> テーブルを削除すると、**中のデータ（お知らせ）も元に戻せません**。この教材のデータは架空のものなので削除して構いませんが、本番のテーブルでは、**削除保護**（Deletion protection）をオンにしたり、**ポイントインタイムリカバリ（PITR）** やバックアップを取ったりして守ります。

### ④ CloudWatch Logs のロググループを削除する

1. **CloudWatch** → **ログ** → **ロググループ** で、検索欄に `/aws/lambda/sorairo` と入力します。
2. `/aws/lambda/sorairo-hello` と `/aws/lambda/sorairo-notices-api` にチェックを付けます。
3. **アクション** → **ロググループの削除** → **削除** を押します。

### ⑤ IAM ロールを削除する

Lambda の関数を作ったときに、自動で作られた **実行ロール** が 2 つ残っています。課金はされませんが、**使わない権限を残さない** ために削除します。

1. **IAM** → **ロール** で、検索欄に `sorairo` と入力します。
2. `sorairo-hello-role-xxxxxxxx` と `sorairo-notices-api-role-xxxxxxxx` にチェックを付け、**削除** を押し、確認のためロールの名前を入力して削除します（インラインポリシー `sorairo-notices-dynamodb` も一緒に消えます）。

> [!NOTE]
> 自動で作られたロールには、ログを書くための **カスタマー管理ポリシー**（`AWSLambdaBasicExecutionRole-…` のような名前）が付いていることがあります。**IAM** → **ポリシー** で、検索欄に `AWSLambdaBasicExecutionRole-` と入力し、**タイプ** が「カスタマー管理」で、**どこにも使われていない**（アタッチ先がない）ものがあれば、選んで **削除** します。AWS が管理する `AWSLambdaBasicExecutionRole`（タイプが「AWS 管理」）は削除できませんし、消す必要もありません。

### ⑥ PC に作ったファイル（任意）

- 03 章の `out.json`（CLI で関数を呼んだ結果）は、消して構いません。
- `tools/.venv`（Python の仮想環境）と `infra/node_modules` は、PC の容量が気になる場合だけ消してください（AWS の費用には関係ありません）。

## 3. 消し残りを確かめる

### leftovers.py で確かめる

02 章で用意した仮想環境を有効にして、`tools` フォルダで実行します（AWS の認証情報が必要です。**読むだけで、何も削除しません**）。

```bash
python leftovers.py
```

すべて消えていれば、次のように表示されます。

```text
■ リージョン: ap-northeast-1

■ Lambda 関数

■ API Gateway（HTTP API / REST API）

■ DynamoDB テーブル

■ CloudWatch Logs のロググループ（Lambda 関数を消しても残る）

■ IAM ロール（課金なし。ただし不要な権限は残さない）

この教材のリソースは見つかりませんでした。おつかれさまでした。
```

`★` の付いた行が残っていたら、上の手順に戻って削除してください。

### コンソールで確かめる

- [ ] **API Gateway** → **API**：`sorairo-notices-http-api`・`serverless-api-basics-api` がない
- [ ] **Lambda** → **関数**：`sorairo-*`・`serverless-api-basics-*` がない
- [ ] **DynamoDB** → **テーブル**：`sorairo-notices`・`serverless-api-basics-notices` がない
- [ ] **CloudWatch** → **ロググループ**：`/aws/lambda/sorairo-*`・`/aws/lambda/serverless-api-basics-*` がない
- [ ] **IAM** → **ロール**：`sorairo-*`・`serverless-api-basics-*` がない
- [ ] **CloudFormation**：`ServerlessApiBasicsStack` がない

CLI で確かめる場合（PowerShell・bash 共通）：

```bash
aws apigatewayv2 get-apis --query 'Items[].Name' --output table
aws lambda list-functions --query 'Functions[].FunctionName' --output table
aws dynamodb list-tables --output table
aws logs describe-log-groups --log-group-name-prefix /aws/lambda/ --query 'logGroups[].logGroupName' --output table
```

## 4. 翌日に費用を確かめる

費用の反映には時間がかかるので、**翌日** に確かめます。

1. **Billing and Cost Management** → **Cost Explorer** を開きます。
2. **サービス** ごとに、**Lambda**・**API Gateway**・**DynamoDB**・**CloudWatch** の費用が、**増え続けていない** ことを確かめます（実習の日の分が、数円〜数十円ほど出ていることはあります）。

> [!TIP]
> 予算アラート（02 章）のメールが届いたら、まず **リージョン** を確かめ、この章の手順と `leftovers.py` をもう一度実行しましょう。サーバーレスのサービスで費用が増え続けるのは、**だれかに API を呼ばれ続けている**・**データやログが残っている** のどちらかが多いです。

---

## ✅ チェックリスト

- [ ] `npx cdk destroy` が成功した（07 章をやった人）
- [ ] API Gateway の API を **最初に** 削除した
- [ ] Lambda 関数を 2 つ、DynamoDB のテーブルを削除した
- [ ] ロググループを 2 つ削除した（関数を消しても残っていた）
- [ ] 実行ロールを 2 つ削除した
- [ ] `leftovers.py` かコンソールで、消し残りがないことを確かめた
- [ ] 翌日に Cost Explorer を見る予定を立てた

## 💡 考えてみよう

- EC2 の教材の後片付けと比べて、サーバーレスの後片付けで **気をつけるところ** はどこが違うでしょうか。
- 削除の順番を「IAM ロール → Lambda → API」のように逆にすると、何が起きる可能性があるでしょうか。

<details>
<summary>解答例</summary>

- EC2 では「**動いている時間** に課金されるもの（インスタンス・Elastic IP など）」を止めるのが中心でした。サーバーレスでは、時間で課金されるものはほとんどありませんが、**外から呼べる入口（API）** と、**関数を消しても残るもの（ロググループ・テーブルのデータ・自動で作られた IAM ロールやポリシー）** に気をつけます。「自動で作られたもの」は、自分で作った覚えがないので、消し忘れやすいです。
- IAM ロールを先に消すと、API と関数が残っている間に呼ばれたとき、関数は **権限がなくてエラー** になります（ロールを消したあとは、関数の設定を変えることもできなくなることがあります）。API が残っている限り、**外から呼ばれ続けて課金** されます。「**入口をふさぐ → 中身を消す → 権限を消す**」の順番が安全です。

</details>

## 📝 SAA 試験のポイント

- サーバーレスは **使った分だけ課金** だが、**データの保存（DynamoDB・S3）とログ（CloudWatch Logs）** は残っている限り課金。ロググループの **保存期間** を決める。
- **Lambda 関数を削除しても、ロググループは消えない**。CloudFormation / CDK で作るときは、ロググループもスタックで管理する。
- DynamoDB の本番テーブルは **削除保護**、**PITR**（ポイントインタイムリカバリ）、**オンデマンドバックアップ** / **AWS Backup** で守る。
- 認証のない API を公開したままにしない。公開するなら **認証・スロットリング・WAF**（REST API や CloudFront で）と、**予算アラート**。
- 費用の見える化は **Cost Explorer**、**AWS Budgets**、**コスト配分タグ**（`Project` タグなど）。

[← 07 答え合わせ（CDK）](07-cdk.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

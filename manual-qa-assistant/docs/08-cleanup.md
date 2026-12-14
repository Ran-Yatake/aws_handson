# 08 後片付け（必ず実施）

[← 07 ガードレールと評価](07-guardrails-evaluation.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- `cdk destroy` で、この教材で作ったリソースを削除できる
- コンソールで、リソースが残っていないことを確認できる
- この教材の費用のかかり方を説明できる

---

## 1. 後片付けの流れ

![後片付けの流れ](../images/cleanup.svg)

> [!IMPORTANT]
> この教材では、使っていなくても時間で課金され続けるリソース（サーバーなど）は作っていません。それでも、**認証のない API が残っていると、URL を知っている人に使われて費用が発生する** おそれがあります。実習が終わったら、その日のうちに削除しましょう。

## 2. cdk destroy を実行する

`infra` フォルダで、次を実行します。

```bash
cd infra
npx cdk destroy
```

`Are you sure you want to delete: ManualQaStack (y/n)?` と聞かれたら `y` を入力します。**数分** で終わります。

削除される主なリソースは次のとおりです。

| リソース | 削除のされ方 |
|---|---|
| S3 バケット（手順書） | 中身ごと削除（`autoDeleteObjects`） |
| ナレッジベース・データソース | 削除。データソースの削除でベクトルも削除（`dataDeletionPolicy: DELETE`） |
| ベクトルインデックス・ベクトルバケット | 削除（`RemovalPolicy.DESTROY`） |
| ガードレール（下書き・バージョン） | 削除 |
| Lambda・API Gateway・IAM ロール | 削除 |
| ロググループ `/aws/lambda/manual-qa-assistant-qa` | 削除（`RemovalPolicy.DESTROY`） |

> [!NOTE]
> ベクトルバケットは、**中にインデックスが残っていると削除できません**。CloudFormation がインデックス → バケットの順に削除するので、通常は問題ありません。`DELETE_FAILED` になった場合は、[09 章のトラブルシューティング](09-next-steps.md#4-トラブルシューティング) を見てください。

## 3. コンソールで確認する

リージョンが **東京** になっていることを確認してから、次を確認します。

| コンソール | 確認すること |
|---|---|
| CloudFormation | `ManualQaStack` が一覧にない（または `DELETE_COMPLETE`） |
| Amazon Bedrock → ナレッジベース | `manual-qa-assistant-kb` がない |
| Amazon Bedrock → ガードレール | `manual-qa-assistant-guardrail` がない |
| Amazon S3 → 汎用バケット | `manual-qa-assistant-docs-…` がない |
| Amazon S3 → ベクトルバケット | `manual-qa-assistant-vectors-…` がない |
| Lambda → 関数 | `manual-qa-assistant-qa` がない |
| API Gateway | `manual-qa-assistant-api` がない |

## 4. 手で消すもの（あれば）

| もの | 理由と消し方 |
|---|---|
| ロググループ `/aws/lambda/ManualQaStack-CustomS3AutoDeleteObjects…` | S3 バケットを中身ごと消すために CDK が自動で作る補助の Lambda のログです。スタックの管理外なので残ります。CloudWatch → ロググループで、名前に `ManualQaStack` を含むものを選んで削除します |
| コンソールで手作業で作ったもの | ナレッジベースのテストやプレイグラウンドだけなら、何も残りません。自分で別のナレッジベースやガードレールを作った場合は、それも削除します |
| `chat/index.html` に保存した API の URL | ブラウザの保存データ（localStorage）に残っています。気になる場合はブラウザの閲覧データの削除で消せます。API 自体はもう消えているので、使われることはありません |
| （任意）CDK のブートストラップ | スタック `CDKToolkit` は他の教材でも使います。**講師の指示がない限り残しておいて** かまいません（費用はごくわずかです） |

> [!NOTE]
> 02 章で開始した **モデルの利用（Claude Haiku 5.5 など）** は、そのままにしておいても費用はかかりません。呼び出したときだけ課金されます。

## 5. 費用の確認

翌日以降に、**Billing and Cost Management** → **請求書** や **Cost Explorer** で、Amazon Bedrock・S3・Lambda などの費用を確認してみましょう。

| 費用のもと | かかり方 |
|---|---|
| Claude（回答生成） | 入力・出力のトークン数に応じて。この教材の使い方なら **数十円〜数百円程度** |
| Titan（埋め込み） | 取り込んだ文字数と、質問の文字数に応じて。手順書 10 本ならごくわずか |
| Guardrails | チェックした文字数に応じて |
| S3 Vectors | 保存量・書き込み・検索の回数に応じて。この教材の量ならごくわずか |
| Lambda・API Gateway・S3・CloudWatch Logs | 使った分だけ。無料利用枠に収まることが多い |

> [!NOTE]
> 料金は変わることがあります。正確な金額は、各サービスの公式の料金ページで確認してください。

---

## ✅ チェックリスト

- [ ] `npx cdk destroy` が成功した
- [ ] コンソールで、ナレッジベース・ガードレール・ベクトルバケット・S3 バケットが残っていないことを確認した
- [ ] 残っていた補助のロググループを削除した（あれば）

## 💡 考えてみよう

- もし OpenSearch Serverless をベクトルストアに選んでいたら、後片付けを忘れたときの影響はどう違ったでしょうか？
- 本番の Q&A アシスタントでは、`cdk destroy` でナレッジベースや手順書が消えてしまうと困ります。CDK のコードのどこを変えるとよいでしょうか？

<details>
<summary>解答例</summary>

- OpenSearch Serverless は、使っていなくても最小の処理能力の分が時間で課金されるので、放置すると 1 か月で大きな金額になります。S3 Vectors は保存量と検索回数に応じた課金なので、消し忘れても費用は小さく済みます（それでも消すのが基本です）。
- S3 バケットの `removalPolicy` を `RETAIN` にし、`autoDeleteObjects` を外します。ベクトルバケットやナレッジベースも `RETAIN` にしておくと、スタックを消してもデータは残ります。そもそも本番のスタックには、削除の保護（`terminationProtection`）を付けておくと安全です。

</details>

[← 07 ガードレールと評価](07-guardrails-evaluation.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

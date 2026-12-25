# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 承認待ちとつなぐ](06-approval.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- 03〜06 章で作ったものを、**AWS CDK（TypeScript）** で作った
- コードの ①〜⑩ が、コンソールのどの操作にあたるかを言える
- CDK で作ったステートマシンでも、承認の流れが動いた

---

## 1. コンソール編と CDK 版

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

**AWS CDK** は、AWS の構成をプログラムで書き、**CloudFormation** で作るツールです。名前の先頭が違うので、コンソール編のものと並べて置けます。

| コンソール編 | CDK 版 |
|---|---|
| `komorebi-…` | `eventbridge-stepfunctions-basics-…` |

## 2. 準備する

Node.js 22 以上と、02 章で設定した AWS CLI の認証情報が必要です。

```bash
cd eventbridge-stepfunctions-basics/infra
npm install
npx cdk synth -q
```

`cdk synth` は、コードから CloudFormation のテンプレートを作るコマンドです。まだ AWS には何も作られません。

このアカウントと東京リージョンで CDK を初めて使う人は、一度だけ **ブートストラップ** を行います。

```bash
npx cdk bootstrap
```

## 3. コードを読む

[infra/lib/eventbridge-stepfunctions-basics-stack.ts](../infra/lib/eventbridge-stepfunctions-basics-stack.ts) を開き、番号のコメントと見比べます。

| 番号 | コード | コンソール編 | ちがい |
|---|---|---|---|
| ① | 名前の先頭とタグ | ― | すべてのリソースにまとめてタグが付く |
| ② | `TableV2` | 04 章 2-1 | スタックを消すとテーブルも消える設定 |
| ③ | `LogGroup`・`Function` | 04 章 2-2 | ログの保持期間を 1 週間にしている |
| ④ | `Topic` | 06 章 2 | メールの購読は、アドレスを渡したときだけ |
| ⑤ | `EventBus` | 03 章 3 | Classic のバス |
| ⑥ | `StateMachine` | 04〜06 章 | 06 章の ASL ファイルをそのまま読む |
| ⑦ | `grant…` | 04 章 2-3 | 実際のリソースの ARN で権限を絞る |
| ⑧ | `Rule` | 03 章 4・06 章 5 | ログのリソースポリシーも書く |
| ⑨ | `Schedule` | 03 章 7-2 | 最初は **無効** |
| ⑩ | `CfnOutput` | ― | 確認用のコマンドを表示する |

### ⑥ ASL と CDK のつなぎ方

ステートマシンの設計図は、コンソールで使った `04-approval.asl.json` を **そのまま** 使っています。違うのはリソースの名前だけなので、`komorebi-requests` などを `${RequestsTable}` のような印に置きかえ、`definitionSubstitutions` で CDK 版の名前を入れています。

CDK には、`tasks.DynamoPutItem` のようにステートをコードで書く方法もあります。Workflow Studio で作った図を活かしたいときは、この教材のように ASL を読み込む形が便利です。

### ⑦ 権限

定義を文字列で渡すと、CDK は **どのサービスを呼ぶかを知りません**。そのため、`grantInvoke` などで権限を自分で足しています。これを忘れると、デプロイはできても、実行したときに権限のエラーになります。

## 4. デプロイする

メールを受け取る場合は、`you@example.com` を **自分のアドレス** に変えて実行します。

```bash
npx cdk deploy -c approverEmail=you@example.com
```

作られる IAM の権限が表示されるので、内容を見てから `y` を入力します。終わったら、届いた確認メールの **Confirm subscription** を押します。

> [!NOTE]
> アドレスは `cdk.json` に書かず、`-c` で渡しましょう。ファイルに書くと、Git などで公開してしまうことがあります。ただし、CloudFormation のテンプレートには残るので、アカウントの中の人には見えます。

> [!IMPORTANT]
> もう一度 `cdk deploy` するときも、**同じ `-c approverEmail=…`** を付けてください。付けないと、メールの購読が削除されます。

## 5. 動かしてみる

`tools` フォルダで、CDK 版の名前を指定して実行します。

```bash
python send_requests.py --bus eventbridge-stepfunctions-basics-bus --count 2
python send_requests.py --bus eventbridge-stepfunctions-basics-bus --count 1 --large
python flow_status.py --state-machine eventbridge-stepfunctions-basics-request-flow
python approve.py list --state-machine eventbridge-stepfunctions-basics-request-flow
```

高額の依頼を承認します（番号は一覧のものに置きかえます）。

```bash
python approve.py approve KR-0201110000-01 --state-machine eventbridge-stepfunctions-basics-request-flow
```

コンソールで、2 つのステートマシンのグラフが **同じ形** になっていることも見てみましょう。

### 変えてみる

1. `infra/lib/` のコードで、ルールのパターンに `detail: { amount: [{ numeric: ['>=', 30000] }] }` を足し、`npx cdk diff -c approverEmail=you@example.com` で違いを見ます（デプロイはしなくて構いません）。
2. 見終わったら、元に戻します。

> [!CAUTION]
> `-c scheduleEnabled=true` でデプロイすると、平日 9:00 の予定が **有効** になります。試した場合は、必ず 08 章で削除してください。

---

## ✅ チェックリスト

- [ ] `npx cdk synth -q` がエラーなしで終わった
- [ ] ①〜⑩ と、コンソール編の章の対応がわかった
- [ ] CDK 版のステートマシンで、承認まで動いた

## 💡 考えてみよう

- コンソールで作るのと、コードで作るのは、それぞれどんなときに向いているでしょうか。
- CDK 版のステートマシンを、コンソールの Workflow Studio で直接直すと、何が困るでしょうか。

<details>
<summary>解答例</summary>

- コンソールは、しくみを学ぶときや、試しに作るときに向いています。コードは、同じものを **何度も・間違えずに** 作るときや、変更の履歴を残したいときに向いています。
- コードと実物がずれます（**ドリフト**）。あとで `cdk deploy` したときに、コンソールでの変更が上書きされて消えることがあります。設計は Workflow Studio で行い、**ASL をファイルに書き出してコードに戻す** のがよい方法です。

</details>

## 📝 SAA 試験のポイント

- **CloudFormation / CDK** で、同じ構成を何度でも再現できる（**Infrastructure as Code**）。
- スタックを消すと、中のリソースもまとめて消える（**削除ポリシー** が Retain のものは残る）。
- コンソールでの手作業の変更は **ドリフト** になる。CloudFormation の **ドリフト検出** で見つけられる。
- サービスどうしの呼び出しには **IAM ロール**。権限はリソースの ARN で絞る。

[← 06 承認待ちとつなぐ](06-approval.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

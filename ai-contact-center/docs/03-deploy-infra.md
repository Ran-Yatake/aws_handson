# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 問い合わせフロー →](04-contact-flow.md)

## この章のゴール

- `infra/` の CDK のコードを、番号（①〜⑪）ごとに読んで説明できる
- インスタンスのエイリアスなどの設定を決めて、スタックをデプロイできる
- Connect の **管理画面に「緊急アクセス」で入り**、CDK が作ったものを確かめられる
- **架空の予約データ** を DynamoDB に入れられる

---

## 1. ファイルの構成

| ファイル | 中身 |
|---|---|
| `infra/bin/app.ts` | `cdk.json` の設定を読み、スタックを組み立てる |
| `infra/lib/ai-contact-center-stack.ts` | S3・DynamoDB・Lambda・Connect のインスタンス・キュー・Firehose・CloudFront（①〜⑤・⑧〜⑪） |
| `infra/lib/bot.ts` | Lex V2 のボット・バージョン・エイリアス（⑥〜⑦） |
| `infra/lib/flows.ts` | 問い合わせフロー（⑨。Flow language の JSON を組み立てる） |
| `infra/cdk.json` | 設定値（`context`） |
| `lambda/` | Lambda のコード（Python 3.12） |
| `web/index.html` | お客様役のページ（⑩ で CloudFront から配信） |

> [!NOTE]
> Amazon Connect と Lex V2 には、CDK の使いやすい部品（L2 コンストラクト）がまだありません。そのため、CloudFormation のリソースをそのまま書く **L1 コンストラクト**（`CfnInstance`・`CfnContactFlow`・`CfnBot` など、名前が `Cfn` で始まるもの）を使っています。

## 2. 設定を決める

`infra/cdk.json` の `context` を開きます。

```json
"context": {
  "region": "ap-northeast-1",
  "instanceAlias": "hoshimame-change-me",
  "shopName": "洋食屋 ほしまめ亭",
  "voiceId": "Kazuha",
  "operatorOpen": "09:00",
  "operatorClose": "21:00",
  "operatorClosedDays": [],
  "retentionDays": 30
}
```

| 設定 | 意味 | この教材でのおすすめ |
|---|---|---|
| `instanceAlias` | Connect のインスタンスのエイリアス（**世界で 1 つだけ**） | **02 章で決めた名前に必ず変える** |
| `shopName` | 店の名前（あいさつで読み上げる） | そのまま |
| `voiceId` | Polly の日本語の声（`Kazuha`・`Tomoko`・`Takumi`） | `Kazuha` |
| `operatorOpen` / `operatorClose` | オペレーターの受付時間（日本時間） | `09:00` / `21:00`（04 章で変えて試す） |
| `operatorClosedDays` | オペレーターが休みの曜日（例：`["MONDAY"]`） | 空（毎日） |
| `retentionDays` | 録音・チャットの記録・分析結果・CTR を S3 に残す日数 | 30 |

`instanceAlias` を自分の名前に書き換えて保存します。

> [!TIP]
> ファイルを書き換えずに、`npx cdk deploy -c instanceAlias=hoshimame-s2401234` のように、コマンドで渡すこともできます。ただし、毎回付け忘れないように、この教材ではファイルに書く方法を使います。

## 3. コードを読む（①〜⑪）

`infra/lib/ai-contact-center-stack.ts` と `infra/lib/bot.ts` を開き、コメントの番号と見比べながら読みましょう。

### ① S3 バケット（問い合わせのデータ）

通話の **録音**・チャットの **記録**・Contact Lens の **分析結果**・**問い合わせレコード（CTR）** を、1 つのバケットに入れます（07 章）。

- `blockPublicAccess: BLOCK_ALL`・`enforceSSL`・`encryption: S3_MANAGED`：**録音は個人情報** なので、公開せず、通信と保存の両方を暗号化します。
- `lifecycleRules`：`retentionDays` 日たったものを自動で消します。本番の録音は、社内規程や法令で決めた期間だけ残します。
- `removalPolicy: DESTROY` + `autoDeleteObjects: true`：学習用に、`cdk destroy` で中身ごと消します。

### ② DynamoDB のテーブル

架空の予約（`RES#1001` など）と、「店からのお知らせ」（`NOTICE`）を入れます。キーは `pk` の 1 つだけで、オンデマンド（使った分だけ）の料金です。データは、この章の最後に `seed_data.py` で入れます。

### ③ Lambda 2 つ

| 関数 | だれが呼ぶか | 何をするか | 詳しく |
|---|---|---|---|
| `ai-contact-center-bot-hook` | **Lex** のボット | 予約番号の確認、日付と人数の検証、予約の照会・変更、営業時間の案内、引き継ぎの準備 | 05 章 |
| `ai-contact-center-notice` | **問い合わせフロー** | 「店からのお知らせ」を入れた、最初のあいさつの文を作る | 04 章 |

どちらも **arm64・Python 3.12** で、タイムアウトは **5 秒** です。Connect のフローは Lambda の応答を **最大 8 秒** しか待たず、Lex もお客様を長く待たせられないので、短く保ちます。**保存期間 1 週間のロググループ**（`/aws/lambda/ai-contact-center-*`）を明示的に作っています。

### ④ Connect のインスタンス

```typescript
const instance = new connect.CfnInstance(this, 'Instance', {
  instanceAlias: props.instanceAlias,
  identityManagementType: 'CONNECT_MANAGED', // ID とパスワードを Connect の中で管理する
  attributes: {
    inboundCalls: true,   // 着信（電話番号・ウェブ通話）を受ける
    outboundCalls: false, // 発信はしない（電話番号がないため）
    contactflowLogs: true, // ★ フローのログを CloudWatch Logs に出す
    contactLens: true,     // ★ Contact Lens（会話の分析）を使う
    autoResolveBestVoices: true,
  },
});
```

- `CONNECT_MANAGED`：オペレーターなどのユーザーを、Connect の中で作って管理します（ほかに、SAML で会社の ID とつなぐ方法などがあります）。
- `contactflowLogs`：フローのどのブロックを通ったかを、ロググループ `/aws/connect/<エイリアス>` に出します。Connect に自動で作らせると **保存期間なし・スタックを消しても残る** ので、先に CDK で（1 週間・削除あり）作っています。

![Connect の中のリソースの関係](../images/connect-resources.svg)

### ⑤ データの保存先（ストレージの設定）

`CfnInstanceStorageConfig` で、インスタンスに「何を、どこに保存するか」を設定します。

| 種類（`resourceType`） | 保存先 | 中身 |
|---|---|---|
| `CALL_RECORDINGS` | S3 の `connect/<エイリアス>/CallRecordings` | 通話の録音（と音声の分析結果） |
| `CHAT_TRANSCRIPTS` | S3 の `connect/<エイリアス>/ChatTranscripts` | チャットの記録（とチャットの分析結果） |
| `CONTACT_TRACE_RECORDS` | **Firehose** → S3 の `ctr/` | 問い合わせレコード（CTR）。1 件の問い合わせの記録 |

CTR は S3 に直接は書けないので、**Amazon Data Firehose** で受けて、1 分ごとにまとめて S3 に書きます。

### ⑥〜⑦ Lex V2 のボット（`lib/bot.ts`）

- **⑥-a ボットのロール**：Lex が Polly で声を作り、会話ログ（`/aws/lex/ai-contact-center-bot`）を書くための権限です。
- **⑥-b インテントとスロット**：日本語（`ja_JP`）のロケールに、6 つのインテント（予約の確認・予約の変更・営業時間・オペレーター・用件なし・フォールバック）を定義します（05 章）。`autoBuildBotLocales: true` で、デプロイのときに **ボットのビルド**（言語のモデルを作る）まで行います。
- **⑦ バージョンとエイリアス**：Connect のフローは、編集中の `DRAFT` ではなく、**バージョン** を指す **エイリアス**（`live`）を呼びます。ボットの定義が変わったときだけ新しいバージョンができるよう、定義の **ハッシュ** をバージョンの ID に含めています。エイリアスには、日本語のロケールで呼ぶ **Lambda（bot-hook）** と、会話ログの出力先を設定します。

スタック側では、`CfnIntegrationAssociation` で **ボットのエイリアスと notice の Lambda を、インスタンスに関連付けます**。関連付けたものだけが、問い合わせフローから使えます。Lambda には、Lex とこのインスタンスからだけ呼べる **リソースポリシー**（`addPermission`）を付けています。

### ⑧ 受付時間・キュー・ルーティングプロファイル

| リソース | 名前 | 設定 |
|---|---|---|
| `CfnHoursOfOperation` | ほしまめ亭 オペレーター受付時間 | `operatorOpen`〜`operatorClose`、タイムゾーン `Asia/Tokyo` |
| `CfnQueue` | ほしまめ亭 予約窓口 | 上の受付時間、待てる問い合わせは最大 10 件 |
| `CfnRoutingProfile` | ほしまめ亭 オペレーター | 予約窓口のキューから、**電話 1 件・チャット 2 件** まで同時に受ける |

オペレーター（ユーザー）は、パスワードをテンプレートに書かないよう、CDK ではなく 06 章の `create_agent.py` で作ります。

### ⑨ 問い合わせフロー（`lib/flows.ts`）

2 つのフローを、**Flow language**（Connect のフローを表す JSON）で組み立てます。

| フロー | 種類（`type`） | 役割 |
|---|---|---|
| ほしまめ亭 オペレーターへのささやき | `AGENT_WHISPER` | オペレーターが応答した瞬間に、用件と予約番号を **オペレーターだけ** に伝える（06 章） |
| ほしまめ亭 予約受付 | `CONTACT_FLOW` | あいさつ → ボット → 必要なときだけオペレーター（04 章） |

フローの中で ARN（ボットのエイリアス・Lambda・キューなど）を使うので、`this.toJsonString(...)` で、CloudFormation の参照を含んだ JSON の文字列にしています。

### ⑩ お客様役のページ（S3 + CloudFront）

`web/index.html` を S3 に置き、**CloudFront** から HTTPS で配信します。ウェブ通話はブラウザのマイクを使うので、**HTTPS のページ** が必要です。バケットは公開せず、CloudFront からだけ読ませます（**OAC**）。05 章で、ここに Connect のウィジェットを置きます。

### ⑪ 出力

管理画面の URL・CCP の URL・お客様役のページの URL などを出力します。`tools/stack_outputs.py` が、この値を CloudFormation から読みます。

## 4. デプロイする

`infra` フォルダで、まず **合成（synth）** して、エラーがないことを確かめます。

```bash
cd infra
npx cdk synth -q
```

`instanceAlias` が初期値のままだと、次の警告が出ます。2 節に戻って、自分の名前に変えてください。

```text
WARNING instanceAlias が初期値のままです。インスタンスのエイリアスは世界で 1 つだけの名前なので、03 章の手順で自分だけの名前に変えてください。 (Construct Annotations)
   AiContactCenterStack
```

問題がなければデプロイします。IAM の変更の確認で `Do you wish to deploy these changes (y/n)?` と聞かれたら `y` を入力します。**Connect のインスタンス・Lex のビルド・CloudFront の作成があるので、15〜25 分ほどかかります**。

```bash
npx cdk deploy
```

終わると、出力が表示されます。

```text
Outputs:
AiContactCenterStack.AdminUrl = https://hoshimame-s2401234.my.connect.aws/
AiContactCenterStack.BotAliasId = XXXXXXXXXX
AiContactCenterStack.BotId = XXXXXXXXXX
AiContactCenterStack.CcpUrl = https://hoshimame-s2401234.my.connect.aws/ccp-v2/
AiContactCenterStack.InstanceAlias = hoshimame-s2401234
AiContactCenterStack.InstanceId = xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
AiContactCenterStack.OperatorHoursText = 09:00から21:00まで
AiContactCenterStack.SiteUrl = https://dxxxxxxxxxxxxx.cloudfront.net
AiContactCenterStack.TableName = ai-contact-center-reservations
...
```

> [!WARNING]
> `cdk deploy` が `Instance alias ... already exists`（または `DuplicateResourceException`）で失敗したら、そのエイリアスは **ほかの人が使っています**。別の名前にしてデプロイし直してください。
> `InboundFlow` の作成で `InvalidContactFlowException` が出た場合は、エラーのメッセージに **問題のあるブロック** が書かれています（09 章のトラブルシューティング）。

## 5. 管理画面に入る（緊急アクセス）

Connect の **管理画面**（Connect admin website）は、AWS のコンソールとは別の画面です。CDK で作ったインスタンスには、まだユーザーがいないので、**AWS のコンソールから「緊急アクセス」で** 入ります。

1. AWS マネジメントコンソールで、リージョンが **東京** になっていることを確かめ、**Amazon Connect** を開きます。
2. インスタンスの一覧で、自分のエイリアスを選びます。
3. **緊急アクセスのログイン**（Log in for emergency access）を選びます。新しいタブで管理画面が開きます。

> [!NOTE]
> 緊急アクセスは、AWS のコンソールに入れる人（IAM の権限を持つ人）が、管理者として管理画面に入る方法です。本番では、管理者のユーザーを別に作り、緊急アクセスは文字どおり緊急のときだけ使います。管理画面の表示言語は、右上の言語のメニューで **日本語** にできます。

管理画面で、CDK が作ったものを確かめましょう（メニューの名前は、画面の更新で変わることがあります）。

| 見る場所（左のメニュー） | あるはずのもの |
|---|---|
| **ルーティング** → **フロー**（Routing → Flows） | 「ほしまめ亭 予約受付」「ほしまめ亭 オペレーターへのささやき」 |
| **ルーティング** → **キュー**（Queues） | 「ほしまめ亭 予約窓口」 |
| **ルーティング** → **オペレーション時間**（Hours of operation） | 「ほしまめ亭 オペレーター受付時間」 |
| **ユーザー** → **ルーティングプロファイル**（Routing profiles） | 「ほしまめ亭 オペレーター」 |

AWS のコンソールのインスタンスの画面では、**データストレージ**（通話の録音・チャットの記録が S3、問い合わせレコードが Firehose）と、**フロー** の中の **Amazon Lex のボット**（`ai-contact-center-bot`）・**Lambda 関数**（`ai-contact-center-notice`）の関連付けも確認できます。

## 6. 架空の予約データを入れる

`tools` フォルダ（venv を有効化）で、架空の予約を DynamoDB に入れます。日付は **実行した日** をもとに決まります（月曜日は定休日なので避けます）。

```bash
cd ../tools
python seed_data.py
```

```text
8 件の架空の予約を入れました（テーブル ai-contact-center-reservations）。

番号  名前    日付        時刻   人数 状態       更新者  メモ
1001    星野     2026-12-15   18:00   2     CONFIRMED   seed     窓側の席を希望
1002    豆田     2026-12-17   12:00   4     CONFIRMED   seed
...
1006    畑中     2026-12-16   13:00   2     CANCELLED   seed     キャンセル済み（ボットからは見つからない）
...
お知らせ：（なし）
```

> [!TIP]
> `python stack_outputs.py` で、スタックの出力をいつでも一覧で見られます。

---

## ✅ チェックリスト

- [ ] `cdk.json` の `instanceAlias` を自分の名前にした
- [ ] ①〜⑪ が、それぞれ何を作っているかを説明できる
- [ ] `npx cdk deploy` が成功し、出力が表示された
- [ ] 緊急アクセスで管理画面に入り、フロー・キュー・受付時間・ルーティングプロファイルを確かめた
- [ ] `seed_data.py` で架空の予約を入れた

## 💡 考えてみよう

- ⑦ で、Connect のフローが Lex の `DRAFT` ではなく **エイリアス** を呼ぶのはなぜでしょうか。
- ⑧ で、キューにオペレーターを直接ひもづけず、**ルーティングプロファイル** をはさむのはなぜでしょうか。

<details>
<summary>解答例</summary>

- `DRAFT` は「編集中」のボットなので、だれかが画面で変更した瞬間に、本番のお客様の会話が変わってしまいます。**バージョン** は変更できない「固定した版」で、エイリアスはどのバージョンを使うかを指す「名札」です。新しい版を試してから、エイリアスの向き先を切り替えれば、問題があったときもすぐに前の版に戻せます。
- オペレーターは、複数のキュー（予約窓口・苦情窓口・英語窓口など）を、チャネル（電話・チャット）ごとに、優先順位をつけて受け持つことがあります。それを **1 人ずつ設定するのは大変** なので、「どのキューを・どのチャネルで・何件まで・どの順で」をルーティングプロファイルにまとめ、オペレーターにはプロファイルを 1 つ割り当てます。担当の変更も、プロファイルを替えるだけで済みます。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 問い合わせフロー →](04-contact-flow.md)

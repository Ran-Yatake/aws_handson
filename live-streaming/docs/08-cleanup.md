# 08 後片付け（必ず実施）

[← 07 録画とアーカイブ](07-recording-archive.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)

## この章のゴール

- 配信を止め、変換が終わるのを待ってから、`cdk destroy` ですべてのリソースを削除する
- 削除できたことを、東京リージョンのコンソールで確かめる
- `cdk destroy` で消えずに残るもの（自動で作られたもの）を知り、必要なら手で消す

---

![後片付けの流れ](../images/cleanup.svg)

## 1. 配信を止める・待つ

1. OBS の **配信終了** を押す（ffmpeg は Ctrl + C）。OBS も閉じます。
2. `tools` フォルダで、配信が止まっていることを確かめます。

```bash
python status.py
```

`いまは配信していません（OFFLINE）` と出れば OK です。

3. 07 章の変換が動いている場合は、`python status.py archives` で `COMPLETE`（または `ERROR`）になるまで待ちます。
4. `python -m http.server` を動かしているターミナルで **Ctrl + C** を押して止めます。

> [!IMPORTANT]
> **配信中のチャンネルは削除できません**。配信が続いていると、`cdk destroy` がチャンネルの削除で失敗します。ストリームキーが漏れて、だれかが配信している可能性があるときは、先に `python stream_key.py stop` と `rotate` を実行してください。

## 2. cdk destroy

`infra` フォルダで実行します。

```bash
cd ../infra
npx cdk destroy
```

確認の表示で `y` を押します。数分で終わります。次のものが削除されます。

| リソース | 中身 |
|---|---|
| IVS のチャンネル・ストリームキー・録画の設定 | `rotate` で作り直したキーも、チャンネルと一緒に消える |
| IVS Chat の部屋・ログの設定 | |
| S3 のバケット | **録画と MP4 も中身ごと**（`autoDeleteObjects`） |
| DynamoDB のテーブル | 投票・応援・出入り禁止・アーカイブの一覧 |
| Lambda（4 つ）とロググループ | `/aws/lambda/live-streaming-*` |
| チャットのロググループ | `/aws/vendedlogs/ivschat/live-streaming` |
| API Gateway・EventBridge のルール・SNS トピック | メールの購読も |
| MediaConvert のジョブテンプレートと IAM ロール | |

> [!CAUTION]
> 見逃し配信の MP4 も **消えます**。残しておきたい MP4 は、`cdk destroy` の前に自分の PC にダウンロードしてください。

## 3. 東京リージョンで確かめる

AWS マネジメントコンソールで、リージョンが **東京** になっていることを確かめてから、次を見ます。

- **CloudFormation** → スタックの一覧に `LiveStreamingStack` が **ない**（または `DELETE_COMPLETE`）
- **Amazon IVS** → **低レイテンシーストリーミング** → **チャンネル** と **録画の設定** に `live-streaming-` が **ない**
- **Amazon IVS** → **チャット** → **ルーム** と **ログ設定** に `live-streaming-` が **ない**
- **S3** → `livestreamingstack-` で始まるバケットが **ない**
- **MediaConvert** → **ジョブテンプレート** に `live-streaming-archive-mp4` が **ない**

## 4. 残るもの（必要なら手で消す）

次のものは、CDK が作ったものではない（AWS が自動で作った）ため、`cdk destroy` では消えません。

| 残るもの | 場所 | 費用 | どうするか |
|---|---|---|---|
| CDK の補助の Lambda のロググループ | CloudWatch → ロググループ → `/aws/lambda/LiveStreamingStack-` で始まるもの | ほぼなし（ログの保存の分） | 選んで **削除** |
| IVS の録画用の **サービスにリンクされたロール** `AWSServiceRoleForIVSRecordToS3` | IAM → ロール | なし | 残しておいて問題ない（ほかの IVS の録画でも使う） |
| チャットのログを書くための **リソースポリシー** | CloudWatch Logs のリソースポリシー（コンソールでは見られない。CLI の `aws logs describe-resource-policies`） | なし | 残しておいて問題ない（数の上限があるので、気になるなら講師に相談） |
| MediaConvert の **ジョブの履歴** | MediaConvert → ジョブ | なし | 一定の期間がたつと自動で消える |
| CDK のブートストラップ（`CDKToolkit` スタックと、その S3 バケット） | CloudFormation | ごくわずか | ほかの教材でも使うので、**講師の指示に従う** |

> [!NOTE]
> CDK の補助の Lambda は、S3 バケットを中身ごと消す（`autoDeleteObjects`）ためにあります。スタックと一緒に Lambda は消えますが、その Lambda が書いたログ（ロググループ）が残ることがあります。

## 5. 手元の後片付け

- `web/config.json`：API の URL と再生 URL が入っています。もう使えない値ですが、消しても構いません。
- `tools/.venv`：ほかの教材で使わないなら、フォルダごと消して構いません。
- **OBS の配信の設定**：ストリームキーが保存されたままです。**設定** → **配信** で、ストリームキーの欄を **空** にしておきましょう（チャンネルは消えたので使えませんが、念のため）。

---

## ✅ チェックリスト

- [ ] OBS / ffmpeg を止め、`status.py` で OFFLINE を確かめた
- [ ] `npx cdk destroy` が成功した
- [ ] CloudFormation に `LiveStreamingStack` がない
- [ ] IVS のチャンネル・部屋、S3 のバケット、MediaConvert のジョブテンプレートがない
- [ ] 残ったロググループを確認し、必要なら削除した
- [ ] OBS のストリームキーの欄を空にした

## 💡 考えてみよう

- `cdk destroy` を忘れて 1 か月たったら、何に費用がかかっているでしょうか？ 配信しなければ 0 円でしょうか？
- ストリームキーが漏れたまま `cdk destroy` を忘れていたら、どんなことが起こりうるでしょうか？

<details>
<summary>解答例</summary>

- チャンネルと部屋は、使わなければ費用はかかりません。ただし、**S3 の録画と MP4**、**CloudWatch Logs のログ**、**DynamoDB のデータ** には、ごくわずかですが保存の費用がかかります（録画の元は 7 日、ログは 1 週間で消える設定なので、多くは自然に減っていきます）。「ほぼ 0 円」ですが、「0 円」とは限りません。
- だれかが **あなたのチャンネルで勝手に配信** できます。配信した時間・視聴された時間の費用は **あなたのアカウント** にかかり、録画も S3 に残ります（不適切な映像が録画されるかもしれません）。使い終わったリソースを消すことは、費用だけでなく **セキュリティの対策** でもあります。

</details>

[← 07 録画とアーカイブ](07-recording-archive.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)

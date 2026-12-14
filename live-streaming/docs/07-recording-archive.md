# 07 録画とアーカイブ（MediaConvert）・配信の通知

[← 06 チャットとモデレーション](06-chat-moderation.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- IVS の **自動録画** が、S3 にどんな形で保存されるかを説明できる
- **EventBridge** で「録画が終わった」を受け取り、**MediaConvert** で MP4 の見逃し配信を作れる
- 配信開始・見逃し配信の完成を **メールで通知** するしくみと、**費用の安全装置** を説明できる

---

## 1. 全体の流れ

![録画から見逃し配信の MP4 ができるまで](../images/recording-archive.svg)

1. 配信している間、IVS が **自動で S3 に録画** する（③ の録画の設定）
2. 配信を止めて **30 秒ほど**（`recordingReconnectWindowSeconds`）たつと、EventBridge に **Recording End** が届く
3. `archive` の Lambda が、録画の情報を読み、**MediaConvert のジョブ** を作る
4. MediaConvert が HLS を **MP4 1 本** に変換し、`archives/` に保存する
5. ジョブが終わると、EventBridge に **Job State Change（COMPLETE / ERROR）** が届き、また `archive` の Lambda が動く
6. DynamoDB の状態を **COMPLETE** にして、SNS で **メール** を送る
7. 視聴ページの **見逃し配信** に、サムネイルと MP4 のリンクが出る

## 2. 録画してみる

1. OBS（または `test_stream.py --minutes 2`）で、**2〜3 分** 配信します。途中でチャットや応援もしてみましょう。
2. 配信を止めます。
3. **1 分ほど** 待ってから、状態を確かめます。

```bash
python status.py archives
```

```text
2026-12-09T03:00:00Z  SUBMITTED          152 秒  live-streaming/…
MediaConvert のジョブ（新しい順）:
  1234567890123-abcdef  PROGRESSING  作成 12:03:41
```

数分で `COMPLETE` になります。`notifyEmail` を設定した人には、**「見逃し配信ができました」** というメールが届きます。

視聴ページの **見逃し配信** の **更新** を押すと、サムネイルと **MP4 を開く** のリンクが出ます。リンクは **署名付き URL**（1 時間だけ有効）なので、バケットを公開しなくても見られます。

## 3. S3 に保存されるもの

S3 のコンソールで、`BucketName` のバケットを開きます。

```text
ivs/v1/<アカウント ID>/<チャンネル ID>/<年>/<月>/<日>/<時>/<分>/<録画 ID>/
├── events/
│   ├── recording-started.json   ← 録画が始まった（画質の一覧など）
│   └── recording-ended.json     ← 録画が終わった（長さ・各画質のプレイリストの場所）
└── media/
    ├── hls/
    │   ├── master.m3u8          ← 全部の画質のプレイリストの一覧
    │   └── 720p30/              ← 画質ごとのフォルダ（BASIC は届いた画質 1 つ）
    │       ├── playlist.m3u8
    │       └── 0.ts, 1.ts, ...  ← セグメント
    ├── thumbnails/              ← 30 秒ごとのサムネイル（連番）
    └── latest_thumbnail/        ← 最新の 1 枚
archives/<セッション ID>/
└── playlist_archive.mp4         ← MediaConvert が作った MP4
```

- 録画は、04 章で見た HLS と **同じ形** です。数秒ずつの細かいファイルが、たくさんできます。
- そのままでは、ダウンロードして配ったり、動画編集ソフトで開いたりしにくいので、**MP4 1 本** にします。

> [!NOTE]
> `ivs/` の下は、① のライフサイクルルールで **7 日後に自動で削除** されます。MP4 にしたものは `archives/` にあるので残ります。録画を長く取っておくと、保存の費用がかかり続けるためです。

## 4. Recording End のイベントと archive の Lambda

EventBridge に届く Recording End のイベントは、次のような形です（一部）。

```json
{
  "source": "aws.ivs",
  "detail-type": "IVS Recording State Change",
  "detail": {
    "recording_status": "Recording End",
    "recording_s3_bucket_name": "livestreamingstack-recordingbucket…",
    "recording_s3_key_prefix": "ivs/v1/xxxxxxxxxxxx/xxxxxxxxxxxx/2026/12/9/3/0/xxxxxxxxxxxx",
    "recording_duration_ms": 152000,
    "recording_session_id": "st-xxxxxxxx…"
  }
}
```

`lambda/archive/app.py` の `on_recording_end()` は、次のことをします。

1. `events/recording-ended.json` を読み、**いちばん高い画質** のプレイリストを選ぶ（`pick_rendition()`）
2. DynamoDB に **ARCHIVE** の項目（開始時刻・長さ・サムネイルの場所）を書く
3. **長さが `maxArchiveMinutes`（30 分）を超えていたら、変換しない**（`SKIPPED_TOO_LONG`）
4. ジョブテンプレートを読み、**入力（プレイリスト）と出力先（`archives/<セッション ID>/`）だけ** を書き足して、`CreateJob` を呼ぶ
5. ジョブの **ユーザーメタデータ** に、DynamoDB の項目のキーを入れておく（完了のイベントにそのまま付いてくる）

> [!IMPORTANT]
> **費用の安全装置**：MediaConvert は、**出力した動画の分数** で課金されます。OBS を止め忘れて 10 時間配信したとき、そのまま MP4 にすると、10 時間分の変換の費用がかかります。そのため、この教材では **30 分を超える録画は変換しない** ようにしています（`cdk.json` の `maxArchiveMinutes`）。

> [!NOTE]
> EventBridge のイベントは **ベストエフォート**（まれに届かない・順番が入れ替わる）です。この教材では、届かなかったときは `status.py archives` で気づける程度にしています。本番では、定期的に S3 の録画と DynamoDB を突き合わせて、取りこぼしを拾う処理を足すと安心です。

## 5. MediaConvert のジョブテンプレート

MediaConvert のコンソールで **ジョブテンプレート** → `live-streaming-archive-mp4` を開きます（コードは `infra/lib/archive.ts` の ⑩）。

| 設定 | 値 | 意味 |
|---|---|---|
| 出力グループ | ファイルグループ | ファイル（MP4）として書き出す |
| コンテナ | MP4 | よく使われる動画ファイルの形 |
| 映像 | H.264・QVBR（品質レベル 7）・最大 3 Mbps | 画質を一定にしつつ、ファイルを小さくする |
| 音声 | AAC・128 kbps・ステレオ・48 kHz | よく使われる音声の形 |
| 名前の付け足し | `_archive` | `playlist.m3u8` → `playlist_archive.mp4` |

> [!NOTE]
> MediaConvert が HLS を入力として読むには、セグメントが **MPEG-TS** である必要があります。③ のチャンネルで `containerFormat: 'TS'` にしているのはそのためです。

MediaConvert のコンソールの **ジョブ** から、実行したジョブを開くと、入力・出力・かかった時間・エラーの内容を確かめられます。

## 6. 完了の通知

MediaConvert のジョブが終わると、EventBridge に次のようなイベントが届きます（一部）。

```json
{
  "source": "aws.mediaconvert",
  "detail-type": "MediaConvert Job State Change",
  "detail": {
    "status": "COMPLETE",
    "userMetadata": {"project": "live-streaming", "pk": "ARCHIVE", "sk": "…", "sessionId": "…"},
    "outputGroupDetails": [{"outputDetails": [{"outputFilePaths": ["s3://…/archives/…/playlist_archive.mp4"]}]}]
  }
}
```

⑪ のルールは、`userMetadata.project` が `live-streaming` のものだけを拾います（同じアカウントのほかの MediaConvert のジョブには反応しない）。`archive` の Lambda は、ユーザーメタデータのキーで DynamoDB の項目を探し、`COMPLETE`（MP4 の場所）または `ERROR`（エラーの内容）を書いて、SNS でメールを送ります。

## 7. 配信開始の通知（Lambda なし）

04 章で届いた「配信が始まりました」のメールは、⑨ のルールで作っています。

- `IVS Stream State Change` のうち、`event_name` が **`Stream Start`** のものだけを拾う
- **入力トランスフォーマー** で、イベントの時刻などを埋め込んだ文章を作り、**SNS に直接** 送る

ほかの `event_name`（`Stream End`・`Stream Failure` など）も届いています。EventBridge のコンソールの **ルール** → `live-streaming-stream-start` → **編集** で、イベントのパターンを確かめてみましょう。

> [!TIP]
> 「配信が切れたら（`Stream Failure`）すぐ知りたい」「配信が 2 時間を超えたら知らせてほしい」などの通知を足すのは、09 章の課題にしています。

---

## ✅ チェックリスト

- [ ] 2〜3 分配信し、止めてから数分で `status.py archives` が `COMPLETE` になった
- [ ] 視聴ページの見逃し配信から、サムネイルと MP4 を開けた
- [ ] S3 で、録画（`ivs/`）と MP4（`archives/`）の場所を確かめた
- [ ] MediaConvert のコンソールで、ジョブテンプレートとジョブを確かめた
- [ ] 長すぎる録画を変換しない理由（費用の安全装置）を説明できる
- [ ] （メールを使う場合）配信開始と、見逃し配信の完成のメールが届いた

## 💡 考えてみよう

- 配信を止めてから Recording End が届くまで、なぜ 30 秒ほど待つのでしょうか？ 0 秒にするとどうなりますか？
- MP4 にせず、録画の HLS（`master.m3u8`）を、そのまま見逃し配信として見せることはできるでしょうか？

<details>
<summary>解答例</summary>

- `recordingReconnectWindowSeconds: 30` で、「配信が切れても 30 秒以内に戻れば、同じ録画として続ける」ようにしているからです。IVS は、その 30 秒の間に配信が戻ってくるかを待ってから、録画を終わりにします。0 秒にすると、回線が一瞬切れただけでも **録画が 2 つに分かれ**、見逃し配信も 2 本になります。
- できます。S3 の HLS を、**CloudFront**（署名付き URL / Cookie）などで配り、IVS Player や HLS に対応したプレイヤーで再生すれば、変換の費用はかかりません。セグメントのファイルがたくさんあるので、1 つずつ署名するのではなく、CloudFront の **署名付き Cookie** などを使います（09 章）。一方、ダウンロードして編集したい・SNS に投稿したい、などの用途には MP4 が便利です。用途で選びましょう。

</details>

[← 06 チャットとモデレーション](06-chat-moderation.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

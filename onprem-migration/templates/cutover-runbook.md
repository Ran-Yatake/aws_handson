# 切り替え当日の手順書（ひな形）

2 つコピーして、リハーサル用と当日用にします。「予定」には、リハーサルで測った時間から決めた時刻を書きます。

種類：リハーサル ／ 当日　　　日時：

決める人：　　　　　作業する人：　　　　　記録する人：　　　　　連絡先：

止めてよい時間：　　分　／　リハーサルで測った時間：　　分

## 始める前の確認

- [ ] DMS が `running` で、遅れがほぼ 0 秒で続いている
- [ ] DMS の外部キーの確認が「効いている（CDC 用）」になっている
- [ ] DMS の検証で、`Mismatched records` の表がない
- [ ] DNS の TTL を短くしてから、もとの TTL より長い時間がたった
- [ ] `cdk diff` で、変わるのが名前の行き先だけだと確かめた
- [ ] 関係する部署（倉庫も）に、止まる時間と、CSV の新しい場所を知らせた
- [ ] 戻す条件を、全員で読み合わせた
- [ ] 停止時間の測定（`probe.py`）が動いている

## 手順

どこで：古＝古いサーバー、新＝新しいサーバー、手元＝教材フォルダ、CDK＝`infra` フォルダ

| 番号 | 予定 | 実際 | どこで | すること | 成功のしるし | だめなとき |
|---|---|---|---|---|---|---|
| 1 | | | 古 | `sudo asagiri-ctl batch-off` | 夜のバッチが「止まっている」 | 中止 |
| 2 | | | 古 | `sudo asagiri-ctl readonly`（**停止の始まり**） | `readonly`・`ON`。注文の登録が断られる | 中止 |
| 3 | | | 手元 | `python tools/dms.py status` を 1 分あけて 2 回 | 読む遅れ・書く遅れが 0 秒 | 中止 |
| 4 | | | 新 | `sudo asagiri-compare` | `一致しました` | 30 秒待ってもう 1 回。だめなら中止 |
| 5 | | | 古 | `sudo asagiri-files copy`、`sudo asagiri-files check` | `一致しました` | `copy-all` のあと `check`。だめなら中止 |
| 6 | | | 手元 | `python tools/connect.py web-new` | 一覧・詳細・添付が開ける | 中止 |
| 7 | | | 決める人 | **続けるか、やめるかを決める**（停止から 20 分以内） | 「続ける」と言った | 中止 |
| 8 | | | 手元 | `python tools/dms.py stop`、`status`（リハーサルでは飛ばす） | `stopped` | 決める人に相談 |
| 9 | | | CDK | `npx cdk deploy -e OnpremMigrationDns -c orders=new` | `probe.py` に「新しいサーバー」と出る | 名前を戻す |
| 10 | | | 新 | `sudo asagiri-ctl normal`（**停止の終わり**。リハーサルでは行わない） | 登録・更新・添付ができる | 09 章の基準で決める |
| 11 | | | 新 | `sudo asagiri-ctl batch-on`、手で 1 回動かす | CSV ができる | あとで直す |
| 12 | | | 社内 PC | `python3 /opt/office/traffic.py check` | 消えた注文 0 件 | 決める人に相談 |
| 13 | | | 決める人 | 関係する部署に、終わったことを知らせる | ― | ― |

★ 手順 10 のあとは、名前を戻すだけでは戻せません。新しいほうに入った注文を、古いほうに入れ直す必要があります。

## 中止するとき（手順 2〜8）

1. 古：`sudo asagiri-ctl normal`
2. 古：`sudo asagiri-ctl batch-on`
3. 手元：手順 8 まで進んで DMS を止めていたら、`python tools/dms.py start`

## 名前を戻すとき（手順 9。新しいほうの書き込みを始める前）

1. CDK：`npx cdk deploy -e OnpremMigrationDns -c orders=old`
2. 社内 PC：`probe.py` に「古いサーバー」と出るのを待つ
3. 古：`sudo asagiri-ctl normal`、`sudo asagiri-ctl batch-on`
4. 手元：DMS を止めていたら `python tools/dms.py start`

## 書き込みが始まったあとに戻すとき（手順 10 から）

1. 新：`sudo asagiri-ctl readonly`、`sudo asagiri-ctl batch-off`
2. 新：`sudo asagiri-changes | tee ~/changes.txt`（新しい注文・変わった注文・取り消された注文の一覧）
3. 決める人：件数を見て、どう写すか（入れ直す・スクリプト・あきらめる）を決める
4. 名前を古いほうに戻し、古いほうを再開する
5. 係の人が入れ直し、**別の人** が一覧と見くらべる

## 結果

- 停止の始まり：
- 停止の終わり：
- 止まっていた時間：
- 照合にかかった時間：
- 気付いたこと、次に直すこと：

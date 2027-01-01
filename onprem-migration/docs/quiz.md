# 確認問題

[← 11 発展課題とトラブルシューティング](11-next-steps.md) ｜ [目次](../README.md)

SAA 形式の 4 択です。全部で 10 問あります。

## 問 1

社内の MySQL データベースを AWS に移します。データは 800 GB あり、業務を止められるのは 15 分だけです。最も適した方法はどれですか。

- A. 業務を止めて書き出し、S3 経由で読み込む
- B. AWS DMS で、フルロードと CDC を組み合わせて移す
- C. AWS DMS のフルロードだけを、業務を止めて行う
- D. データベースのファイルを、DataSync で RDS にコピーする

<details>
<summary>解答</summary>

**正解：B**

CDC で変更を追いかけておけば、止めるのは最後の差分を待つ間だけです。A と C は、800 GB のコピーが終わるまで止まります。D のように、RDS のディスクへ直接ファイルを置くことはできません。
</details>

## 問 2

Oracle のデータベースを Aurora PostgreSQL に移します。表の定義やストアドプロシージャの変換に使うものはどれですか。

- A. AWS DMS の CDC
- B. AWS DataSync
- C. AWS DMS Schema Conversion
- D. AWS Transform MGN

<details>
<summary>解答</summary>

**正解：C**

種類の違うデータベースに移すときは、先に表の形やプログラムを変換します。それが Schema Conversion の役割です。CDC が運ぶのは、データの変更です。
</details>

## 問 3

コードを変えずに、社内のサーバー 60 台をできるだけ早く AWS に移します。最も適した方針とサービスはどれですか。

- A. Refactor と AWS Lambda
- B. Rehost と AWS Transform MGN（旧 Application Migration Service）
- C. Repurchase と AWS Marketplace
- D. Replatform と Amazon ECS

<details>
<summary>解答</summary>

**正解：B**

「変えずに早く」は Rehost です。サーバーをまるごと写す MGN が合います。ほかの方法は、作りかえや製品の乗りかえが必要です。
</details>

## 問 4

アプリはほとんど変えず、データベースのバックアップや更新の手間を減らします。社内の MariaDB を RDS for MariaDB に移すのは、7 つの R のどれですか。

- A. Retire
- B. Relocate
- C. Refactor
- D. Replatform

<details>
<summary>解答</summary>

**正解：D**

中身はほぼ同じで、土台だけを管理の楽なものに変えるのが Replatform です。
</details>

## 問 5

DMS で RDS に移したあと、新しい注文の登録だけが失敗します。一覧は見えます。原因として最も考えられるものはどれですか。

- A. 移行先の表に、自動で番号を増やす設定がない
- B. DMS のインスタンスが小さい
- C. S3 のバケットポリシーが厳しい
- D. 移行元のバイナリログが止まっている

<details>
<summary>解答</summary>

**正解：A**

DMS は AUTO_INCREMENT の設定を運びません。表の形は、先に自分で作っておきます。B と D は、移行の速さや CDC の問題で、登録だけが失敗する説明になりません。
</details>

## 問 6

DMS の CDC を始めようとすると、変更を読めないというエラーになりました。移行元は MariaDB です。最初に確かめるものはどれですか。

- A. RDS のマルチ AZ の設定
- B. 移行元の、行の形式のバイナリログが有効かどうか
- C. 移行先のストレージの種類
- D. CloudFront のキャッシュの設定

<details>
<summary>解答</summary>

**正解：B**

CDC は移行元のバイナリログを読みます。MySQL 系では、ログが有効で、形式が ROW であることが必要です。
</details>

## 問 7

社内と AWS の間で、毎日大量のデータを送ります。通信の速さを安定させ、インターネットを通さないことが条件です。用意に数週間かかってもかまいません。最も適したものはどれですか。

- A. AWS Direct Connect
- B. AWS Site-to-Site VPN
- C. VPC ピアリング
- D. NAT ゲートウェイ

<details>
<summary>解答</summary>

**正解：A**

Direct Connect は専用の線なので、速さが安定します。Site-to-Site VPN はインターネットの上を通ります。VPC ピアリングは VPC どうしをつなぐもので、社内とはつなげません。
</details>

## 問 8

切り替えの日に、社員の URL を変えずに、行き先だけを新しいサーバーに変えます。早く行きわたらせるために、前もってしておくことはどれですか。

- A. 新しいサーバーを大きくする
- B. DNS レコードの TTL を長くする
- C. DNS レコードの TTL を短くする
- D. セキュリティグループを全部開ける

<details>
<summary>解答</summary>

**正解：C**

TTL は、DNS の答えを覚えておく時間です。短くしておくと、変えた行き先が早く伝わります。切り替えの直前ではなく、もとの TTL より前に短くします。
</details>

## 問 9

社内のファイルサーバーから S3 へ、数十 TB のファイルを移します。回線は十分に速く、途中の変更分も続けて送り、正しく届いたかも確かめます。最も適したものはどれですか。

- A. AWS DMS
- B. Amazon EBS スナップショット
- C. AWS Secrets Manager
- D. AWS DataSync

<details>
<summary>解答</summary>

**正解：D**

DataSync は、ファイルを運ぶサービスです。差分だけを送ることと、届いたデータの確認ができます。DMS はデータベースのためのものです。
</details>

## 問 10

新しい環境への切り替えが終わり、注文が 100 件入りました。その後、重い不具合が見つかり、古い環境に戻すことになりました。正しい説明はどれですか。

- A. DNS を戻すだけで、100 件も古い環境に現れる
- B. CDC が自動で逆向きに動くので、何もしなくてよい
- C. 100 件は古い環境にないので、差分を写す手順が必要になる
- D. RDS を停止すると、100 件が古い環境に移る

<details>
<summary>解答</summary>

**正解：C**

移行元から移行先への CDC は、片方向です。新しいほうに入った書き込みは、古いほうに戻りません。差分を写すか、あらかじめ逆向きの複製を用意しておきます。
</details>

[← 11 発展課題とトラブルシューティング](11-next-steps.md) ｜ [目次](../README.md)

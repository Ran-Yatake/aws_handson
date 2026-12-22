# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [確認テストへ →](quiz.md)

## この章のゴール

- この教材の構成を、本番に近づけるための **次の一歩** を知る
- うまく動かないときに、**どこを見ればよいか** がわかる

---

## 1. 発展課題

> [!WARNING]
> 発展課題の多くは、**時間課金のリソース**（ALB・NAT ゲートウェイ・RDS Proxy・追加の RDS など）を使います。試したら、08 章と同じように **その日のうちに削除** してください。

### 1-1. Web 層を 2 台以上にする（ALB と Auto Scaling）

Web サーバーはデータを持たない（ステートレス）ので、台数を増やせます。**起動テンプレート** に今の設定（AMI・IAM ロール・SG・user data）を入れ、**Auto Scaling グループ** で 2 つの AZ に 2 台を置き、前に **ALB** を置きます。DB の SG は「Web の SG から」なので、**DB 側の設定は変えなくてよい** ことを確かめましょう。姉妹教材「ALB と Auto Scaling で落ちない Web サイトにしよう」で詳しく扱います。

### 1-2. Web サーバーもプライベートサブネットに入れる

ALB を置けば、Web サーバーにパブリック IP は要りません。そのときの課題は「部品をどこから取るか」です（03 章の図）。

- **Session Manager**：`ssm`・`ssmmessages`・`ec2messages` の **インターフェイス型エンドポイント**（時間課金）が必要です。
- **Secrets Manager**：`secretsmanager` のインターフェイス型エンドポイントが必要です。
- **dnf**：S3 ゲートウェイエンドポイントで届きます（エンドポイントポリシーで Amazon Linux のリポジトリのバケットを許可）。
- **pip と RDS の証明書**：インターネットの上なので届きません。**NAT ゲートウェイ** を置くか、**あらかじめ部品（wheel ファイル）と証明書を S3 に置き**、S3 ゲートウェイエンドポイント経由で取る、**AMI に焼き込む**（EC2 Image Builder）などの方法があります。

### 1-3. 名前の入れ替えで、アプリを変えずに切り替える

06 章では、アプリの設定（`DB_HOST`）を書き換えました。別の方法として、

1. 元の DB の識別子を `hoshizora-db` → `hoshizora-db-old` に **変更**（すぐに適用）
2. 復元した DB の識別子を `hoshizora-db-pitr` → `hoshizora-db` に **変更**

とすると、**エンドポイントが元と同じ名前** になり、アプリの設定を変えずに切り替えられます（変更の間、短い時間つながらなくなります）。Route 53 の **プライベートホストゾーン** に `db.hoshizora.internal` のような CNAME を作り、アプリはその名前を使う、という方法もあります。

### 1-4. アプリ専用の DB ユーザーを作る

今のアプリはマスターユーザー（`admin`）を使っています。本番では、アプリ用に **必要な権限だけ** を持つユーザーを作ります。

```sql
CREATE USER 'hoshizora_app'@'%' IDENTIFIED BY '...' REQUIRE SSL;
GRANT SELECT, INSERT ON hoshizora.reservations TO 'hoshizora_app'@'%';
```

パスワードは **Secrets Manager に自分でシークレットを作り**、ローテーションの Lambda（Secrets Manager のテンプレート）で回します。または **IAM データベース認証**（IAM の権限で、15 分だけ使えるトークンでログインする）を使うと、パスワードそのものを無くせます。

### 1-5. アラームとログ

- **CloudWatch アラーム**：`CPUUtilization` が 80% を超えたら、`FreeStorageSpace` が 2 GB を切ったら、SNS でメールする。
- **ログのエクスポート**：RDS の **変更** で、エラーログ・スロークエリログを **CloudWatch Logs** に送る（保持期間を決めておく）。パラメータグループで `slow_query_log=1`、`long_query_time=1` にし、`hoshizora-db -e "SELECT SLEEP(2)"` がスロークエリとして記録されるか試す。
- **RDS イベントの通知**：イベントサブスクリプションで、フェイルオーバーやバックアップの失敗を SNS に送る。

### 1-6. RDS Proxy を置く

RDS Proxy を作り、アプリの `DB_HOST` を Proxy のエンドポイントに変えます。Proxy は Secrets Manager のシークレットを使って DB にログインし、接続を使い回します。マルチ AZ のフェイルオーバーのときに、つながらない時間がどれくらい短くなるか比べてみましょう（時間課金に注意）。

### 1-7. ほかの DB を試す

- **RDS for PostgreSQL**：ポートは 5432、パラメータは `rds.force_ssl`（TLS の強制）・`timezone`。Python の部品は `psycopg`（`psycopg[binary]`）。
- **Aurora MySQL / Aurora Serverless v2**：クラスターとインスタンスの違い、**リーダーエンドポイント**、負荷に合わせて容量が増減するしくみ。
- **Blue/Green Deployments**：本番の DB をコピーした「グリーン環境」でバージョンアップを試し、短い時間で切り替える（執筆時点では、Secrets Manager の管理パスワードとは併用できない制限があります）。

### 1-8. 別リージョンにバックアップを持つ

手動スナップショットを **大阪リージョン（ap-northeast-3）にコピー** し、そこから復元できるか試しましょう。暗号化されたスナップショットのコピーには、コピー先のリージョンの KMS キーを指定します。**AWS Backup** を使うと、バックアップの計画・保持・リージョン間のコピーをまとめて管理できます（応用編「バックアップと災害復旧（DR）訓練」）。

## 2. トラブルシューティング

| 症状 | 原因の候補 | 確かめること・直し方 |
|---|---|---|
| ブラウザで予約ページが開かない | ブラウザが `https://` にしている | アドレス欄を `http://` で始める |
| 〃 | SG の「マイ IP」が今の IP と違う（場所を移動した・IP が変わった） | `hoshizora-web-sg` のインバウンドルールを編集し、ソースを **マイ IP** で選び直す |
| 〃 | セットアップがまだ終わっていない・失敗した | Session Manager で `sudo tail -n 50 /var/log/hoshizora-setup.log`。`SETUP DONE` が無ければ、最後のエラーを読む |
| ログに `ERROR: DB_HOST / DB_SECRET_ARN が未設定です` | user data の 2 行を書き換え忘れた | user data は初回しか動かないので、インスタンスを **終了して作り直す**（2 行を書き換えた user data で） |
| ログに `Unable to find a match: python3.12` | AMI が古い・パッケージ名が変わった | `dnf --releasever=latest install -y python3.12 python3.12-pip` を試す。それでもだめなら、`python3`（標準の Python）で venv を作るように書き換える |
| `pip install` が止まる・失敗する | インターネットに出られない | パブリック IP が付いているか、パブリックサブネット（IGW へのルートがある）に置いたかを確かめる |
| Session Manager で接続できない | IAM ロールが付いていない・SSM エージェントがまだ登録されていない | インスタンスの **セキュリティ** タブで IAM ロールを確かめる。付け忘れたら **アクション** → **セキュリティ** → **IAM ロールを変更** で付け、数分待つ |
| `/health` が `"error":"ClientError"` | Secrets Manager を読む権限がない | インラインポリシーの `Resource` が **マスター認証情報 ARN と完全に同じ** か（最後の 6 文字まで）。リージョンが違っていないか |
| `/health` が `"error":"OperationalError"` | DB に届かない（SG・サブネット）、DB がまだ作成中 | `hoshizora-db-sg` の 3306 のソースが `hoshizora-web-sg` か。RDS が **利用可能** か。`DB_HOST` の綴り（`/etc/hoshizora/app.env`） |
| 〃（`Access denied`・1045） | パスワードが違う（復元した DB で、ローテーション後のパスワードを使っている） | 06 章 8-4 節の手順で、復元した DB を Secrets Manager の管理にし、新しい ARN に切り替える |
| 〃（SSL・証明書のエラー） | CA 証明書のファイルが無い・古い | `ls -l /opt/hoshizora/global-bundle.pem`。無ければ user data の 4) の `curl` を `sudo` で実行し、`sudo systemctl restart hoshizora` |
| 復元した DB に `hoshizora-db --host` で入れない | 復元のときに SG が `default` のまま | 復元した DB を **変更** し、VPC セキュリティグループを `hoshizora-db-sg` にする |
| 復元した DB の時刻が UTC になる | 復元のときにパラメータグループが既定のまま | 復元した DB を **変更** し、パラメータグループを `hoshizora-mysql84` にする（反映に再起動が必要なことがある） |
| PITR の画面で、選びたい時刻が選べない | 最新の復元可能時刻より新しい | 数分待ってから、もう一度開く |
| VPC が削除できない | まだ使っているものがある | 08 章 6 節の TIP。EC2 の **ネットワークインターフェイス** の一覧で、`hoshizora-vpc` のものが残っていないか |
| リードレプリカの作成がエラーになる | Secrets Manager でマスターパスワードを管理している | 06 章 10 節の NOTE（執筆時点の制限） |

> [!TIP]
> アプリのログは `sudo journalctl -u hoshizora -n 50 --no-pager` で見られます。エラーの種類（`ClientError`・`OperationalError` など）と、その前後のメッセージがヒントになります。

---

## 📝 SAA 試験のポイント

- **IAM データベース認証**（MySQL・PostgreSQL）：パスワードの代わりに、IAM の権限で作る **15 分有効のトークン** でログインする。
- プライベートサブネットの EC2 から AWS のサービスを使うには、**VPC エンドポイント**（S3・DynamoDB はゲートウェイ型、ほかはインターフェイス型）か **NAT ゲートウェイ**。
- **Aurora Serverless v2**：負荷に応じて容量（ACU）が自動で増減する。負荷の波が大きい・予測しにくいときに向く。
- **RDS のスナップショットは別リージョン・別アカウントにコピーできる**（DR の基本）。自動化と一元管理は **AWS Backup**。
- **CloudWatch アラーム ＋ SNS** で、しきい値を超えたら通知する。RDS の **イベントサブスクリプション** で、RDS のイベントを SNS に送れる。

## ✅ チェックリスト

- [ ] 発展課題から 1 つ選び、何を作る必要があり、何に費用がかかるかを説明できる
- [ ] 予約ページが開かないとき、確かめる順番（URL → SG → セットアップのログ → `/health`）を言える
- [ ] 08 章の後片付けが終わっている

## 💡 考えてみよう

- 「ほしぞら珈琲」が人気になり、予約のページを見る人が 100 倍になりました。この構成のどこから困り始め、どう直していくでしょうか。

<details>
<summary>解答例</summary>

1. まず **Web サーバー 1 台** の CPU が足りなくなり、止まると予約を受けられません → **ALB ＋ Auto Scaling** で複数台・複数 AZ にする（1-1）。
2. 次に、DB への **読み取り**（予約の一覧）が増えます → よく読むデータを **ElastiCache** に置く、読み取りを **リードレプリカ**（パスワード管理の方法を見直す）や **Aurora のリーダー** に分ける。
3. Web サーバーが増えると **DB の接続数** が増えます → **RDS Proxy** で接続を使い回す（1-6）。
4. DB が止まると全部が止まるので → **マルチ AZ**（06 章）にする。
5. 画像などの静的なファイルは **S3 ＋ CloudFront** から配る（姉妹教材「S3 と CloudFront で静的サイトを世界に配信しよう」）。

一度に全部ではなく、**メトリクスを見て、困り始めたところから** 直していくのが基本です（05 章の監視）。

</details>

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [確認テストへ →](quiz.md)

# 04 RDS を作ろう

[← 03 ネットワークを作ろう](03-network.md) ｜ [目次](../README.md) ｜ [次へ：05 EC2 でアプリを動かそう →](05-deploy-app.md)

## この章のゴール

- **DB パラメータグループ** を作り、MySQL の設定（タイムゾーン・TLS の強制）を変えられる
- **RDS for MySQL 8.4** の DB インスタンスを、プライベートサブネットに作れる
- マスターパスワードを **RDS と Secrets Manager に管理させる** 設定ができ、そのしくみを説明できる
- **暗号化・自動バックアップ・Database Insights** の設定の意味を説明できる

---

## 1. パラメータグループを作る

**DB パラメータグループ** は、MySQL の設定ファイル（my.cnf）の代わりです。RDS では OS にログインできないので、設定はパラメータグループで変えます。既定のパラメータグループ（`default.mysql8.4`）は **変更できない** ので、自分用のものを作ります。

1. RDS コンソールの左メニュー **パラメータグループ（Parameter groups）** → **パラメータグループの作成** を押します。
2. 次のように入力して **作成** を押します。

| 項目 | 値 |
|---|---|
| パラメータグループ名 | `hoshizora-mysql84` |
| 説明 | `Hoshizora Coffee MySQL 8.4` |
| エンジンのタイプ | **MySQL Community** |
| パラメータグループファミリー | **mysql8.4** |
| タイプ | **DB Parameter Group** |

3. 一覧で `hoshizora-mysql84` を選び、**編集（Edit）** を押します。
4. 検索窓で次の 2 つを探し、値を変えて **変更の保存** を押します。

| パラメータ | 値 | 意味 |
|---|---|---|
| `time_zone` | `Asia/Tokyo` | `NOW()` などの時刻を日本時間にする（既定は UTC） |
| `require_secure_transport` | `1`（ON） | **TLS（暗号化）を使わない接続を拒否する** |

> [!NOTE]
> パラメータには、すぐに反映される **動的（dynamic）** なものと、**再起動しないと反映されない静的（static）** なものがあります。画面の **適用タイプ（Apply type）** の列で確かめられます。今回の 2 つは動的です。

## 2. DB インスタンスを作る

1. RDS コンソールの左メニュー **データベース（Databases）** → **データベースの作成（Create database）** を押します。
2. 上から順に、次のように設定します。

**作成方法とエンジン**

| 項目 | 値 |
|---|---|
| データベース作成方法 | **標準作成（Standard create）**（画面によっては **フル設定（Full configuration）**） |
| エンジンのタイプ | **MySQL** |
| エンジンバージョン | **MySQL 8.4.x**（8.4 の中でいちばん新しいもの） |
| RDS 延長サポートを有効にする | **チェックを外す**（表示された場合） |
| テンプレート | **無料利用枠（Free tier）**、無ければ **開発/テスト（Dev/Test）** |
| 可用性と耐久性 | **単一 AZ DB インスタンスデプロイ（1 インスタンス）** |

> [!WARNING]
> **MySQL 8.0 を選ばないでください**。8.0 は 2026 年 7 月 31 日に標準サポートが終わり、**延長サポート（追加料金）** の対象です（執筆時点）。**RDS 延長サポート** のチェックを外しておくと、標準サポートが終わったときに追加料金を払う代わりに、自動でアップグレードされます。学習用の DB では外しておくのが安全です。

**設定（Settings）**

| 項目 | 値 |
|---|---|
| DB インスタンス識別子 | `hoshizora-db` |
| マスターユーザー名 | `admin` |
| 認証情報管理（Credentials management） | **AWS Secrets Manager で管理 - 最も安全（Managed in AWS Secrets Manager - most secure）** |
| 暗号化キーを選択 | **aws/secretsmanager**（既定） |

> [!IMPORTANT]
> **「セルフマネージド」を選んで、自分でパスワードを決めないでください**。この教材では、パスワードを **だれも知らない** 状態にし、必要なプログラム（EC2 のアプリ）だけが、IAM の権限で取り出せるようにします。

**インスタンスの設定とストレージ**

| 項目 | 値 |
|---|---|
| DB インスタンスクラス | **バースト可能クラス（t クラスを含む）** → **db.t4g.micro** |
| ストレージタイプ | **汎用 SSD (gp3)** |
| ストレージ割り当て | **20** GiB |
| ストレージの自動スケーリング（追加ストレージ設定の中） | **チェックを外す** |

> [!NOTE]
> **db.t4g.micro** は、Arm 系の CPU（AWS Graviton）を使う、いちばん小さいクラスのひとつです。**バースト可能**（ふだんは CPU を少し使い、ためた「CPU クレジット」で一時的に速く動く）なので、小さなアプリ向きです。

**接続（Connectivity）**

| 項目 | 値 |
|---|---|
| コンピューティングリソース | **EC2 コンピューティングリソースに接続しない** |
| ネットワークタイプ | **IPv4** |
| Virtual Private Cloud (VPC) | `hoshizora-vpc` |
| DB サブネットグループ | `hoshizora-db-subnets` |
| パブリックアクセス | **なし（No）** |
| VPC セキュリティグループ | **既存の選択** → `default` を **×で外し**、`hoshizora-db-sg` を選ぶ |
| アベイラビリティーゾーン | **ap-northeast-1a**（05 章の Web サーバーと同じ AZ） |
| RDS Proxy | 作成しない |
| 認証機関（Certificate authority） | 既定（**rds-ca-rsa2048-g1**） |
| データベースポート（追加設定の中） | `3306` |

> [!TIP]
> 「EC2 コンピューティングリソースに接続」を選ぶと、RDS が SG を自動で作ってつないでくれます。便利ですが、この教材では **しくみを理解するため**、03 章で作った SG を自分で選びます。

> [!NOTE]
> Web サーバーと DB を **同じ AZ** に置くのは、**AZ をまたぐ通信には少しだけ料金がかかり、時間もわずかに長くなる** からです。マルチ AZ にすると、フェイルオーバーのあとは別の AZ との通信になります（06 章）。

**データベース認証とモニタリング**

| 項目 | 値 |
|---|---|
| データベース認証 | **パスワード認証** |
| モニタリング（Database Insights） | **Database Insights - スタンダード（Standard）** |
| Performance Insights を有効化 | **チェックを入れる**（保持期間 **7 日**） |
| 拡張モニタリングを有効化（Enhanced Monitoring） | **チェックを外す** |

> [!WARNING]
> **Database Insights の「アドバンスト（Advanced）」は有料です**。必ず **スタンダード** を選んでください。Performance Insights の画面は **CloudWatch Database Insights** に統合されつつあり、名前や既定の値が変わることがあります（執筆時点）。迷ったら「スタンダード」「保持期間 7 日（無料の範囲）」になっていることを確かめてください。

**追加設定（Additional configuration）**

| 項目 | 値 |
|---|---|
| 最初のデータベース名 | `hoshizora` |
| DB パラメータグループ | `hoshizora-mysql84` |
| オプショングループ | 既定（`default:mysql-8-4`） |
| 自動バックアップを有効化 | **チェックを入れる** |
| バックアップ保持期間 | **1 日** |
| バックアップウィンドウ | **ウィンドウを選択** → 開始時間 **18:00 UTC**、期間 **0.5 時間**（日本時間の 3:00〜3:30） |
| スナップショットにタグをコピー | チェックを入れる |
| 暗号化を有効化 | **チェックを入れる**（AWS KMS キーは **aws/rds**） |
| ログのエクスポート | どれもチェックしない |
| マイナーバージョン自動アップグレードの有効化 | チェックを入れる |
| メンテナンスウィンドウ | 設定なし（既定） |
| 削除保護の有効化 | **チェックを外す**（学習用） |

> [!IMPORTANT]
> **暗号化は、作るときにしか選べません**。暗号化していない DB を、あとから暗号化に変えることはできません（スナップショットを暗号化してコピーし、そこから復元し直す必要があります）。最初から暗号化しておきましょう。

> [!WARNING]
> **削除保護を外すのは学習用の簡略化です**。本番の DB では **削除保護を有効** にし、間違って消せないようにします。

3. 画面の下の **月別推定コスト** を見て、db.t4g.micro・20 GiB になっていることを確かめ、**データベースの作成** を押します。
4. 一覧で `hoshizora-db` の **ステータス** が **作成中** → **バックアップ中** → **利用可能（Available）** になるまで待ちます（**10〜20 分** ほど）。待っている間に、次の節を読みましょう。

> [!NOTE]
> 作成直後に「認証情報の詳細を表示」というボタンが出ることがありますが、Secrets Manager で管理している場合、**パスワードは表示されません**。それで正しい状態です。

## 3. パスワードはどこにある？

![パスワードを書かずに DB に接続するしくみ](../images/secrets-flow.svg)

「Secrets Manager で管理」を選ぶと、次のことが起きます。

1. RDS が、マスターユーザー `admin` の **パスワードを自動で作ります**（28 文字）。
2. そのユーザー名とパスワードを、**Secrets Manager のシークレット**（名前は `rds!db-` で始まる）に入れます。中身は `{"username": "admin", "password": "…"}` という JSON です。
3. **7 日ごとに自動でローテーション**（パスワードの取り替え）します。DB のパスワードとシークレットは、RDS が一緒に変えます。
4. DB インスタンスを削除すると、**シークレットも一緒に削除** されます。

アプリ（05 章）は、このシークレットを **IAM ロールの権限** で読み、ユーザー名とパスワードを手に入れて DB につなぎます。**パスワードがファイルやコードに書かれることはありません**。

> [!NOTE]
> シークレットの中身（JSON）には、**ホスト名（エンドポイント）は入っていません**。接続先は、アプリの設定ファイル（05 章の `app.env`）に別に書きます。

## 4. 作った DB を確かめる

1. ステータスが **利用可能** になったら、`hoshizora-db` を開きます。
2. **接続とセキュリティ（Connectivity & security）** タブで、次をメモします（05 章で使います）。

| 項目 | 例 |
|---|---|
| エンドポイント | `hoshizora-db.xxxxxxxxxxxx.ap-northeast-1.rds.amazonaws.com` |
| ポート | `3306` |
| パブリックアクセス | **いいえ** |
| VPC セキュリティグループ | `hoshizora-db-sg` |

3. **設定（Configuration）** タブで、次をメモ・確認します。

| 項目 | 確認すること |
|---|---|
| マスター認証情報 ARN（Master Credentials ARN） | `arn:aws:secretsmanager:ap-northeast-1:123456789012:secret:rds!db-…` の形（**05 章で使う。全部コピーする**） |
| 暗号化 | **有効** |
| DB インスタンスのパラメータグループ | `hoshizora-mysql84`（**同期中（In sync）**） |

4. **メンテナンスとバックアップ（Maintenance & backups）** タブで、**自動バックアップ：有効（1 日）** と、**最新の復元可能時刻** が表示されていることを確かめます。

5. **Secrets Manager** コンソールを開き、`rds!db-…` のシークレットを選びます。**ローテーション（Rotation）** タブで、**ローテーションが有効・7 日ごと** になっていることを確かめます。

> [!CAUTION]
> Secrets Manager の画面には **シークレットの値を取得する（Retrieve secret value）** というボタンがあり、権限があれば人もパスワードを見られます。**見る必要はありません**。もし見ても、**メモしたり、チャットや資料に貼ったりしないでください**。本番では、このボタンを押せる人を IAM で絞ります。

> [!TIP]
> RDS の **エンドポイント** は DNS の名前です。自分の PC から名前を引いてみると、**10.0.128.x などのプライベート IP** が返ってきます（パブリックアクセスが「なし」なので、外からはつながりません）。PowerShell なら `Resolve-DnsName <エンドポイント>`、bash なら `nslookup <エンドポイント>` で試せます。

## 5. CLI で確かめる（任意）

**PowerShell**

```powershell
aws rds describe-db-instances --db-instance-identifier hoshizora-db --query "DBInstances[0].{Status:DBInstanceStatus,Class:DBInstanceClass,Engine:EngineVersion,MultiAZ:MultiAZ,Public:PubliclyAccessible,Encrypted:StorageEncrypted,Backup:BackupRetentionPeriod,Endpoint:Endpoint.Address,Secret:MasterUserSecret.SecretArn}"
aws rds describe-db-parameters --db-parameter-group-name hoshizora-mysql84 --source user --query "Parameters[].[ParameterName,ParameterValue,ApplyType]" --output table
```

**bash**

```bash
aws rds describe-db-instances --db-instance-identifier hoshizora-db --query "DBInstances[0].{Status:DBInstanceStatus,Class:DBInstanceClass,Engine:EngineVersion,MultiAZ:MultiAZ,Public:PubliclyAccessible,Encrypted:StorageEncrypted,Backup:BackupRetentionPeriod,Endpoint:Endpoint.Address,Secret:MasterUserSecret.SecretArn}"
aws rds describe-db-parameters --db-parameter-group-name hoshizora-mysql84 --source user --query "Parameters[].[ParameterName,ParameterValue,ApplyType]" --output table
```

`Public` が `false`、`Encrypted` が `true`、`Secret` に `rds!db-` の ARN が入っていれば OK です。

---

## 📝 SAA 試験のポイント

- **RDS の暗号化（保管時）は作成時にしか有効にできない**。暗号化されていない DB を暗号化するには、**スナップショット → 暗号化してコピー → そこから復元**。暗号化した DB のスナップショット・リードレプリカ・バックアップも暗号化される。
- DB の認証情報は **Secrets Manager** で管理し、**自動ローテーション** する（RDS の管理機能なら設定だけで 7 日ごと）。設定値や、ローテーションのいらない値は **Systems Manager Parameter Store** でもよい。
- MySQL の設定は **DB パラメータグループ** で変える（既定のものは変更不可）。**静的パラメータは再起動が必要**。
- **転送時の暗号化**：RDS は TLS に対応。MySQL は `require_secure_transport`、PostgreSQL は `rds.force_ssl` で TLS を強制できる。
- **自動バックアップの保持期間は 0〜35 日**（0 は無効）。マルチ AZ ではスタンバイから取るので、プライマリの I/O が止まりにくい。

## ✅ チェックリスト

- [ ] パラメータグループ `hoshizora-mysql84` で `time_zone` と `require_secure_transport` を変えた
- [ ] `hoshizora-db` が **利用可能**、**MySQL 8.4**、**db.t4g.micro**、**シングル AZ**
- [ ] パブリックアクセスが **なし**、SG が `hoshizora-db-sg` だけ
- [ ] 暗号化が **有効**、自動バックアップが **1 日**
- [ ] Database Insights が **スタンダード**
- [ ] **エンドポイント** と **マスター認証情報 ARN** をメモした（パスワードはメモしていない）

## 💡 考えてみよう

- マスターパスワードを自分で決めて、アプリの設定ファイルに書いておく方法と比べて、Secrets Manager で管理するよさは何でしょうか。逆に、気をつけることは何でしょうか。
- 「CPU 使用率が 1 日中 100% に近い」という DB に、db.t4g.micro のような **バースト可能クラス** は向いているでしょうか。

<details>
<summary>解答例</summary>

- よいこと：パスワードが **ファイル・Git・チャットに残らない**、**だれが読んだか** が CloudTrail に記録される、IAM で **読める人・プログラムを絞れる**、**自動ローテーション** で、漏れても被害の期間が短い。気をつけること：アプリは **パスワードが変わること** を前提に作る必要があります（この教材のアプリは、ログインに失敗したらシークレットを取り直します）。また、シークレットを読む権限（`secretsmanager:GetSecretValue`）を持つ人は、パスワードを見られるので、その権限を広く配らないことが大切です。
- 向いていません。バースト可能クラスは、ふだんの使用率が低く、たまに忙しくなる使い方向けです。ずっと高い負荷が続くと **CPU クレジットを使い切り**、性能が落ちる（または無制限モードで追加料金がかかる）ことがあります。その場合は、**汎用（db.m 系）やメモリ最適化（db.r 系）** のクラスを選びます。

</details>

[← 03 ネットワークを作ろう](03-network.md) ｜ [目次](../README.md) ｜ [次へ：05 EC2 でアプリを動かそう →](05-deploy-app.md)

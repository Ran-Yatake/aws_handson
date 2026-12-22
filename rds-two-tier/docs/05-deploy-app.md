# 05 EC2 でアプリを動かそう

[← 04 RDS を作ろう](04-create-rds.md) ｜ [目次](../README.md) ｜ [次へ：06 バックアップから戻そう →](06-backup-restore.md)

## この章のゴール

- **IAM ロール** で、EC2 に「Session Manager で入る権限」と「DB のシークレットを 1 つだけ読む権限」を与えられる
- **user data** を使って、起動と同時に予約アプリを入れられる
- **Session Manager** で、SSH なしに Web サーバーに入れる
- アプリが **TLS で** DB につながっていることを確かめられる
- **CloudWatch のメトリクス** と **Database Insights** で DB の様子を見られる

---

## 1. IAM ロールを作る

EC2 の上のプログラムが AWS のサービスを使うときは、**アクセスキーを置かず**、EC2 に **IAM ロール** を付けます。ロールの一時的な認証情報は、EC2 の中から **インスタンスメタデータサービス（IMDS）** を通じて自動で受け取れます。

### 1-1. ロールを作る

1. コンソールで **IAM** を開き、左メニュー **ロール（Roles）** → **ロールを作成** を押します。
2. **信頼されたエンティティタイプ**：**AWS のサービス**、**ユースケース**：**EC2** を選び、**次へ**。
3. **許可ポリシー** の検索窓に `AmazonSSMManagedInstanceCore` と入れてチェックし、**次へ**。
4. **ロール名** に `hoshizora-web-role` と入れ、**ロールを作成** を押します。

`AmazonSSMManagedInstanceCore` は、**Session Manager でサーバーに入るため** に必要な権限です。

### 1-2. シークレットを読む権限を足す

1. 作った `hoshizora-web-role` を開き、**許可を追加（Add permissions）** → **インラインポリシーを作成（Create inline policy）** を押します。
2. **ポリシーエディタ** を **JSON** に切り替え、中身を次のものに置き換えます。`Resource` には、04 章でメモした **マスター認証情報 ARN を、そのまま全部** 貼ります。

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadHoshizoraDbSecret",
      "Effect": "Allow",
      "Action": "secretsmanager:GetSecretValue",
      "Resource": "arn:aws:secretsmanager:ap-northeast-1:123456789012:secret:rds!db-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx-AbCdEf"
    }
  ]
}
```

3. **次へ** → ポリシー名に `hoshizora-read-db-secret` と入れ、**ポリシーの作成** を押します。

> [!IMPORTANT]
> `Resource` を `*`（すべてのシークレット）にしないでください。**このアプリが読む 1 つのシークレットだけ** を許可します（**最小権限の原則**）。ARN の最後の `-AbCdEf` のような 6 文字も含めて、全部コピーしてください。

> [!NOTE]
> シークレットは RDS が管理し、既定の KMS キー（`aws/secretsmanager`）で暗号化されています。この **AWS 管理のキー** を使う場合、`kms:Decrypt` の権限を別に足す必要はありません（自分で作ったキー＝カスタマー管理キーを使う場合は必要です）。

## 2. user data を用意する

**user data** は、EC2 を **初めて起動したときに 1 回だけ** 実行されるスクリプトです。この教材の `app/user-data.sh` は、次のことを自動で行います。

![user data がしていること](../images/userdata-flow.svg)

1. エディタで `app/user-data.sh` を開き、**自分用のコピー**（例：`my-user-data.sh`）を作ります。
2. 先頭の 2 行を、04 章でメモした値に書き換えます。

```bash
DB_HOST="__DB_HOST__"
DB_SECRET_ARN="__DB_SECRET_ARN__"
```

↓（例）

```bash
DB_HOST="hoshizora-db.xxxxxxxxxxxx.ap-northeast-1.rds.amazonaws.com"
DB_SECRET_ARN="arn:aws:secretsmanager:ap-northeast-1:123456789012:secret:rds!db-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx-AbCdEf"
```

> [!NOTE]
> 書き込むのは **接続先（エンドポイント）** と **どのシークレットを読むか（ARN）** だけです。どちらも「秘密」ではありません。パスワードは、アプリが動くたびに Secrets Manager から取りに行きます。

### user data の中を少し読む

`user-data.sh` の中で、部品を入れているのは次の部分です。

```bash
# 1) OS のパッケージ（Amazon Linux のリポジトリ）
dnf install -y python3.12 python3.12-pip
...
# 3) Python のパッケージ（PyPI＝インターネット）
python3.12 -m venv /opt/hoshizora/venv
/opt/hoshizora/venv/bin/pip install --quiet "flask>=3.0,<4" "gunicorn>=23,<25" "pymysql>=1.1,<2" "boto3>=1.40"
...
# 4) RDS の CA 証明書（TLS 接続で相手を確かめる）
curl -fsSL -o /opt/hoshizora/global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
```

- `dnf` は **Amazon Linux のリポジトリ**（S3 の上にある）から、`pip` は **PyPI**（インターネットの上にある）から、`curl` は **RDS の証明書の配布元**（インターネットの上にある）から部品を取ります。
- Web サーバーは **パブリックサブネット** にあり、**パブリック IP** を持つので、どれにも **直接** 届きます。NAT ゲートウェイは要りません（03 章の図を思い出してください）。

アプリ本体は `app/app.py` と同じものです。DB につなぐ部分を見てみましょう。

```python
def get_credentials(force_refresh=False):
    """Secrets Manager から {username, password} を取る（キャッシュ付き）"""
    ...
    client = boto3.client("secretsmanager", region_name=APP_REGION)
    secret = json.loads(client.get_secret_value(SecretId=DB_SECRET_ARN)["SecretString"])

def _open(secret, host):
    tls = {"ssl_ca": CA_BUNDLE, "ssl_verify_identity": True} if os.path.exists(CA_BUNDLE) else {}
    return pymysql.connect(host=host, user=secret["username"], password=secret["password"], ..., **tls)

def connect(host=None):
    """DB に接続する。パスワードが変わっていたら（ローテーション）、シークレットを取り直して 1 回だけやり直す"""
```

- `boto3` は、**EC2 の IAM ロールの認証情報を自動で使います**（コードにアクセスキーは出てきません）。
- `ssl_ca` と `ssl_verify_identity` で、**通信を暗号化し、相手が本物の RDS かどうか**（証明書とホスト名）を確かめます。
- パスワードが **ローテーション** で変わったときは、ログインが失敗（エラー番号 1045）するので、シークレットを取り直して 1 回だけやり直します。

> [!WARNING]
> この予約アプリは **学習用の簡略化** をしています。**スタッフ用の一覧にだれでもアクセスできる**、**HTTPS ではなく HTTP**、**CSRF 対策（なりすましの送信を防ぐしくみ）がない** などです。本番では、ALB と ACM の証明書で HTTPS にし、スタッフ用のページには Cognito などの **ログイン** を付けます。フォームには **架空の名前** だけを入れてください。

## 3. EC2 を起動する

1. **EC2** コンソールで **インスタンスを起動（Launch instances）** を押し、次のように設定します。

| 項目 | 値 |
|---|---|
| 名前 | `hoshizora-web` |
| AMI | **Amazon Linux 2023 AMI** |
| アーキテクチャ | **64 ビット (Arm)** |
| インスタンスタイプ | **t4g.micro** |
| キーペア（ログイン） | **キーペアなしで続行（推奨されません）**（Proceed without a key pair） |

2. **ネットワーク設定** の **編集** を押し、次のように設定します。

| 項目 | 値 |
|---|---|
| VPC | `hoshizora-vpc` |
| サブネット | `hoshizora-subnet-public1-ap-northeast-1a`（10.0.0.0/20） |
| パブリック IP の自動割り当て | **有効化** |
| ファイアウォール（セキュリティグループ） | **既存のセキュリティグループを選択する** → `hoshizora-web-sg` |

3. **ストレージ** は既定（8 GiB・gp3）のままにします。
4. **高度な詳細（Advanced details）** を開き、次のように設定します。

| 項目 | 値 |
|---|---|
| IAM インスタンスプロフィール | `hoshizora-web-role` |
| メタデータのバージョン | **V2 のみ (トークンは必須)**（IMDSv2） |
| ユーザーデータ | 2 行を書き換えた `my-user-data.sh` の中身を **全部** 貼り付ける |

5. 右側の **概要** を確かめ、**インスタンスを起動** を押します。

> [!NOTE]
> **キーペアなし** で大丈夫です。この教材では SSH を使わず、Session Manager で入ります。**IMDSv2** は、メタデータ（ロールの認証情報など）を取り出すときにトークンを必須にする方式で、SSRF という攻撃から認証情報を守ります。

> [!WARNING]
> **パブリック IPv4 アドレス** には、EC2 が動いている間、**1 時間あたり 0.005 USD** の料金がかかります（執筆時点）。08 章でインスタンスを終了すると、パブリック IP も解放されます。

## 4. Session Manager で入って、セットアップを見守る

1. インスタンスの一覧で `hoshizora-web` の **ステータスチェック** が **2/2 のチェックに合格しました** になるまで待ちます（2〜3 分）。
2. `hoshizora-web` を選び、**接続（Connect）** → **Session Manager** タブ → **接続** を押します。ブラウザの中にターミナルが開きます。

> [!TIP]
> 「Session Manager に接続できません」と出る場合は、もう 2〜3 分待ってから画面を開き直してください。それでもだめなら、IAM ロールが付いているか（インスタンスの **セキュリティ** タブ）を確かめます（09 章）。

3. セットアップのログを見ます。

```bash
sudo tail -n 20 /var/log/hoshizora-setup.log
```

最後に `SETUP DONE` と出ていれば完了です（起動から 2〜4 分ほど）。まだなら、`sudo tail -f /var/log/hoshizora-setup.log` で流れるのを見守り、`Ctrl + C` で止めます。

4. アプリが動いているか確かめます。

```bash
systemctl status hoshizora --no-pager
curl -s localhost/health
```

期待される出力（例）：

```text
● hoshizora.service - Hoshizora Coffee reservation app (gunicorn)
     Active: active (running) since ...
{"db_host":"hoshizora-db.xxxxxxxxxxxx.ap-northeast-1.rds.amazonaws.com","db_time_zone":"Asia/Tokyo","reservations":0,"status":"ok"}
```

`"status":"ok"` と `"db_time_zone":"Asia/Tokyo"` が出れば、**アプリ → Secrets Manager → RDS** がつながっています。

## 5. ブラウザで予約してみる

1. EC2 コンソールで `hoshizora-web` の **パブリック IPv4 アドレス** をコピーします。
2. ブラウザで `http://<パブリック IPv4 アドレス>/` を開きます（**https ではなく http**）。
3. 「ほしぞら珈琲 ご予約受付」のページが出たら、**架空の名前** で 3 件ほど予約を入れます（例：「星野 ひかり」「月島 そら」「天野 すばる」）。
4. 「ご予約を受け付けました（予約番号 1）」と表示され、下の一覧に予約が並べば成功です。ページの一番下に **接続先 DB: hoshizora-db** と表示されていることも確かめます（06 章で、ここが変わります）。

> [!TIP]
> ページが開かない場合：ブラウザが自動で `https://` に変えていないか、`hoshizora-web-sg` の HTTP のソースが **今の自分の IP** になっているかを確かめます（09 章）。

## 6. SQL で中身を見る（hoshizora-db コマンド）

Session Manager のターミナルで、user data が入れた **`hoshizora-db`** コマンドを使います。アプリと同じように、Secrets Manager からパスワードを取ってつなぐので、**パスワードを入力する必要はありません**。

```bash
hoshizora-db -e "SELECT id, guest_name, visit_date, visit_time, party_size FROM reservations"
```

```text
接続しました: hoshizora-db.xxxxxxxxxxxx.ap-northeast-1.rds.amazonaws.com（データベース hoshizora）
id | guest_name | visit_date | visit_time | party_size
---+------------+------------+------------+-----------
1  | 星野 ひかり | 2026-12-24 | 15:00:00   | 2
...
(3 行)
```

TLS とタイムゾーンを確かめます。

```bash
hoshizora-db -e "SHOW SESSION STATUS LIKE 'Ssl_version'"
hoshizora-db -e "SELECT NOW() AS now_jst, @@time_zone AS tz, @@require_secure_transport AS tls_only"
```

`Ssl_version` に `TLSv1.3`（または `TLSv1.2`）、`tz` に `Asia/Tokyo`、`tls_only` に `1` と出れば OK です。

> [!NOTE]
> `hoshizora-db` だけを実行すると、`hoshizora>` というプロンプトが出て、続けて SQL を打てます（`exit` で終わります）。このツールの中身は `app/dbshell.py` です。

## 7. （やってみよう）パスワードをすぐにローテーションする

パスワードが変わってもアプリが動き続けることを確かめます。

1. RDS コンソールで `hoshizora-db` を選び、**変更（Modify）** を押します。
2. **設定** の **シークレットをすぐにローテーションする（Rotate secret immediately）** にチェックを入れ、**続行** → **すぐに適用** → **DB インスタンスを変更** を押します。
3. 1〜2 分待ってから、ブラウザで予約のページを再読み込みします。一覧が表示されれば、アプリは **新しいパスワード** を取り直して接続できています。

> [!NOTE]
> アプリはシークレットを 5 分だけ覚えています。ローテーションの直後は古いパスワードでログインに失敗しますが、そのときにシークレットを取り直すので、ページは表示されます。

## 8. 監視：DB の様子を見る

![RDS を見守る 3 つの道具](../images/monitoring.svg)

### 8-1. 少し負荷をかける

Session Manager のターミナルで、予約のページを 300 回読み込みます（1〜2 分かかります）。

```bash
for i in $(seq 1 300); do curl -s -o /dev/null localhost/; done; echo done
```

### 8-2. CloudWatch のメトリクス

1. RDS コンソールで `hoshizora-db` を開き、**モニタリング（Monitoring）** タブを見ます。
2. 次のグラフを探します（反映まで数分かかることがあります）。

| メトリクス | 見るところ |
|---|---|
| CPU 使用率（CPUUtilization） | 負荷をかけた時間に少し上がったか |
| DB 接続（DatabaseConnections） | アプリが接続した数 |
| 空きストレージ領域（FreeStorageSpace） | 20 GB のうち、どれくらい空いているか |
| CPU クレジット残高（CPUCreditBalance） | バースト可能クラスの「ためている CPU」 |

### 8-3. Database Insights

1. RDS コンソールの `hoshizora-db` の **モニタリング** タブ、または **CloudWatch** コンソールの **Insights** → **Database Insights** を開きます（画面の場所は変わることがあります）。
2. **DB 負荷（Database load）** のグラフで、負荷をかけた時間に山ができていることを確かめます。
3. **上位の SQL（Top SQL）** で、`SELECT id, guest_name, … FROM reservations …` が上位にあることを確かめます。

> [!NOTE]
> **DB 負荷** は「平均アクティブセッション数（AAS）」で表します。同時に何本の SQL が動いていた（または待っていた）か、という数です。**CPU の数（db.t4g.micro は 2）を大きく超える** と、待ちが発生しているサインです。

### 8-4. イベント

RDS コンソールの左メニュー **イベント（Events）** で、`hoshizora-db` の作成・バックアップ・（7 節をした人は）シークレットのローテーションなどの記録が見られます。

## 9. CLI で確かめる（任意）

**PowerShell**

```powershell
aws ec2 describe-instances --filters "Name=tag:Name,Values=hoshizora-web" "Name=instance-state-name,Values=running" --query "Reservations[].Instances[].{Id:InstanceId,PublicIp:PublicIpAddress,Imds:MetadataOptions.HttpTokens,Profile:IamInstanceProfile.Arn}"
aws ssm describe-instance-information --query "InstanceInformationList[].[InstanceId,PingStatus,PlatformName]" --output table
```

**bash**

```bash
aws ec2 describe-instances --filters "Name=tag:Name,Values=hoshizora-web" "Name=instance-state-name,Values=running" --query "Reservations[].Instances[].{Id:InstanceId,PublicIp:PublicIpAddress,Imds:MetadataOptions.HttpTokens,Profile:IamInstanceProfile.Arn}"
aws ssm describe-instance-information --query "InstanceInformationList[].[InstanceId,PingStatus,PlatformName]" --output table
```

`Imds` が `required`（IMDSv2 必須）、SSM の `PingStatus` が `Online` なら OK です。

---

## 📝 SAA 試験のポイント

- EC2 から AWS のサービスを使うときは **IAM ロール（インスタンスプロファイル）**。アクセスキーを EC2 に置くのは誤り。
- **IMDSv2**（トークン必須）で、メタデータの認証情報を SSRF などから守る。
- **Session Manager**：インバウンドのポート（22 番）を開けずにサーバーに入れる。操作の記録（ログ）も残せる。プライベートサブネットなら、SSM のインターフェイス型エンドポイントか NAT が必要。
- **user data** は初回起動時に root で実行される。起動のたびに動かしたいなら、cloud-init の設定や systemd を使う。
- RDS の監視：**CloudWatch メトリクス**（CPU・接続数・空き容量など）、**Database Insights / Performance Insights**（どの SQL・どの待機が負荷の原因か）、**拡張モニタリング**（OS のプロセスなど細かい値）、**RDS イベント**。

## ✅ チェックリスト

- [ ] `hoshizora-web-role` に `AmazonSSMManagedInstanceCore` と、**1 つのシークレットだけ** を読むインラインポリシーがある
- [ ] `hoshizora-web` が t4g.micro・パブリックサブネット・キーペアなし・IMDSv2 必須で動いている
- [ ] Session Manager で入り、`SETUP DONE` と `"status":"ok"` を確かめた
- [ ] ブラウザから予約を 3 件入れ、一覧に表示された
- [ ] `hoshizora-db` で `Ssl_version` と `Asia/Tokyo` を確かめた
- [ ] RDS のモニタリングと Database Insights で、負荷の山を見た

## 💡 考えてみよう

- 05 章の IAM ポリシーで、`Resource` を `*` にすると、どんな危険があるでしょうか。
- Web サーバーが乗っ取られた場合、攻撃者はこの構成で何ができてしまうでしょうか。被害を小さくするには、どうすればよいでしょうか。

<details>
<summary>解答例</summary>

- 同じアカウント・リージョンにある **ほかのシークレット（別のシステムの DB のパスワードや API キーなど）も読める** ようになります。Web サーバーが乗っ取られたとき、被害がほかのシステムに広がります。1 つの ARN に絞っておけば、読めるのはこのアプリの DB のパスワードだけです。
- IAM ロールの権限の範囲で、**この DB のシークレットを読み、予約のデータを読み書き・削除** できてしまいます（06 章の事故と同じことが、悪意で起こりえます）。被害を小さくするには、アプリ用に **権限を絞った DB ユーザー**（例：`reservations` テーブルの SELECT・INSERT だけ）を作ってマスターユーザーを使わない、**バックアップと復元の手順を練習しておく**（06 章）、**GuardDuty** などで怪しい動きを検知する、Web サーバーの OS とライブラリを **更新し続ける**、などの方法があります。

</details>

[← 04 RDS を作ろう](04-create-rds.md) ｜ [目次](../README.md) ｜ [次へ：06 バックアップから戻そう →](06-backup-restore.md)

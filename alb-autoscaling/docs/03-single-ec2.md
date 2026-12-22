# 03 まずは 1 台で公開しよう（起動テンプレート）

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 ALB で振り分けよう →](04-alb.md)

## この章のゴール

- 2 つの AZ に パブリックサブネット を持つ **VPC** を作った
- Web サーバー用の **セキュリティグループ** と、Session Manager 用の **IAM ロール** を作った
- **起動テンプレート**（ユーザーデータ・IMDSv2 付き）を作り、そこから **1 台** を起動して、ページを表示できた
- サーバーを止めると **サイト全体が止まる**（SPOF）ことを体験した

---

## 1. VPC を作る

**VPC**（Virtual Private Cloud）は、AWS の中に作る **自分専用のネットワーク** です。ウィザードを使うと、サブネット・インターネットゲートウェイ・ルートテーブルをまとめて作れます。

1. コンソールの検索ボックスで **VPC** を開き、**VPC を作成**（Create VPC）を押します。
2. 次のように入力します。

| 項目 | 値 |
|---|---|
| 作成するリソース | **VPC など**（VPC and more） |
| 名前タグの自動生成 | ✓ 自動生成 、名前は **`hikari`** |
| IPv4 CIDR ブロック | `10.0.0.0/16` |
| IPv6 CIDR ブロック | IPv6 CIDR ブロックなし |
| アベイラビリティーゾーン (AZ) の数 | **2** |
| AZ のカスタマイズ | 1 つ目 **ap-northeast-1a**、2 つ目 **ap-northeast-1c** |
| パブリックサブネットの数 | **2** |
| プライベートサブネットの数 | **0** |
| NAT ゲートウェイ | **なし**（None） |
| VPC エンドポイント | **なし**（None） |
| DNS オプション | DNS ホスト名を有効化・DNS 解決を有効化 の両方に ✓ |

3. 右側のプレビューに、サブネット 2 つ・ルートテーブル 1 つ・インターネットゲートウェイ 1 つが表示されることを確かめ、**VPC を作成** を押します。

> [!WARNING]
> **NAT ゲートウェイは「なし」** にしてください。NAT ゲートウェイは作っただけで時間課金がかかり、1 日放置すると数 USD になります（執筆時点）。

### パブリック IPv4 の自動割り当てを有効にする

パブリックサブネットに起動した EC2 に、パブリック IPv4 アドレスが自動で付くようにします（外にパッケージを取りに行ったり、Session Manager につないだりするのに必要です）。

1. VPC のコンソールの左のメニューの **サブネット**（Subnets）を開き、`hikari-subnet-public1-ap-northeast-1a` を選びます。
2. **アクション**（Actions）→ **サブネットの設定を編集**（Edit subnet settings）を押します。
3. **パブリック IPv4 アドレスの自動割り当てを有効化**（Enable auto-assign public IPv4 address）に ✓ を入れて **保存** します。
4. `hikari-subnet-public2-ap-northeast-1c` にも同じ設定をします。

> [!NOTE]
> **パブリック IPv4 アドレスは、1 つ 1 時間あたり 約 0.005 USD かかります**（執筆時点。EC2 に付いているものも含む）。この教材では EC2 が 2〜4 台・ALB が 2 つ使うので、後片付けを忘れないようにしましょう。

## 2. Web サーバー用のセキュリティグループを作る

**セキュリティグループ（SG）** は、インスタンスごとの **ファイアウォール** です。許可したい通信（インバウンド）だけをルールに書きます。

1. **EC2** のコンソールの左のメニューの **セキュリティグループ**（Security Groups）→ **セキュリティグループを作成**（Create security group）を押します。
2. 次のように入力します。

| 項目 | 値 |
|---|---|
| セキュリティグループ名 | **`hikari-web-sg`** |
| 説明 | `Web servers for Hikaridai Fes` |
| VPC | **`hikari-vpc`**（`default` ではないことに注意） |
| インバウンドルール | **ルールを追加**：タイプ **HTTP**、ソース **マイ IP**（My IP） |
| アウトバウンドルール | そのまま（すべてのトラフィック） |

3. **セキュリティグループを作成** を押します。

> [!IMPORTANT]
> **SSH（22 番）のルールは作りません**。サーバーへのログインは **Session Manager** を使います（このあと試します）。「マイ IP」からの HTTP は、この章で動作を確かめるための **一時的なルール** で、04 章で「ALB からだけ」に置き換えます。

## 3. Session Manager 用の IAM ロールを作る

**Session Manager**（AWS Systems Manager の機能）を使うと、**SSH の鍵もポートも使わずに**、ブラウザからサーバーに入れます。そのためには、EC2 に「Systems Manager と話してよい」という権限（**IAM ロール**）を付けます。

1. **IAM** のコンソールの **ロール**（Roles）→ **ロールを作成**（Create role）を押します。
2. **信頼されたエンティティタイプ**：**AWS のサービス**、**ユースケース**：**EC2** を選んで **次へ**。
3. 許可ポリシーの検索で **`AmazonSSMManagedInstanceCore`** を探して ✓ を入れ、**次へ**。
4. **ロール名** に **`hikari-web-ec2-role`** を入れて、**ロールを作成** を押します。

> [!NOTE]
> EC2 に権限を与えるときは、**アクセスキーをサーバーに置かず、IAM ロールを付けます**。ロールの認証情報は一時的なもので、自動で更新されます。

## 4. 起動テンプレートを作る

![起動テンプレート](../images/launch-template.svg)

**起動テンプレート**（Launch template）は、EC2 の「**設計図**」です。AMI・インスタンスタイプ・SG・IAM ロール・起動時に実行するスクリプトなどを 1 つにまとめておくと、同じ設定のサーバーを何台でも起動できます。05 章の **Auto Scaling も、このテンプレートを見てサーバーを増やします**。

### ユーザーデータの中身を確かめる

**ユーザーデータ**（User data）は、**インスタンスが最初に起動したときに 1 回だけ実行される** スクリプトです。この教材のスクリプトは [`userdata/web.sh`](../userdata/web.sh) です。開いて、中身をざっと読んでみましょう。

```bash
# --- インスタンスメタデータを IMDSv2（トークン必須）で読む ---
TOKEN=$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
md() {
  curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" \
    "http://169.254.169.254/latest/meta-data/$1"
}
INSTANCE_ID=$(md instance-id)
AZ=$(md placement/availability-zone)
```

- `dnf install -y httpd` で Web サーバー（Apache）を入れます。
- **インスタンスメタデータ**（`169.254.169.254`）から、自分の **インスタンス ID** と **AZ** を読み、トップページに書き込みます。AZ ごとに枠の色を変えます（1a は青、1c はオレンジ）。
- メタデータは **IMDSv2**（最初にトークンをもらい、そのトークンを付けて読む方式）で読みます。
- ALB のヘルスチェック用に `/health.html`（中身は `ok`）を作ります。
- 06 章（任意）で使う、**8080 番の `/info/` 用のサイト** も作っておきます。

### テンプレートを作る

1. **EC2** のコンソールの左のメニューの **起動テンプレート**（Launch Templates）→ **起動テンプレートを作成**（Create launch template）を押します。
2. 次のように入力します。

| 項目 | 値 |
|---|---|
| 起動テンプレート名 | **`hikari-web-lt`** |
| テンプレートバージョンの説明 | `v1` |
| Auto Scaling のガイダンス | ✓（EC2 Auto Scaling で使用できるテンプレートをセットアップするのに役立つガイダンスを提供） |
| アプリケーションおよび OS イメージ（AMI） | **クイックスタート** → **Amazon Linux** → **Amazon Linux 2023 AMI**（アーキテクチャ **64 ビット (x86)**） |
| インスタンスタイプ | **t3.micro** |
| キーペア（ログイン） | **起動テンプレートに含めない**（Don't include in launch template） |
| ネットワーク設定 → サブネット | **起動テンプレートに含めない** |
| ネットワーク設定 → ファイアウォール | **既存のセキュリティグループを選択** → **`hikari-web-sg`** |
| ストレージ | そのまま（8 GiB・gp3） |
| リソースタグ | キー `Name`、値 `hikari-web`、リソースタイプ **インスタンス** |

3. 一番下の **高度な詳細**（Advanced details）を開いて、次を設定します。

| 項目 | 値 |
|---|---|
| IAM インスタンスプロファイル | **`hikari-web-ec2-role`** |
| 詳細な CloudWatch モニタリング | **有効化**（Enable） |
| メタデータにアクセス可能 | **有効**（Enabled） |
| メタデータのバージョン | **V2 のみ (トークンは必須)**（V2 only (token required)） |
| ユーザーデータ | [`userdata/web.sh`](../userdata/web.sh) の中身を **全部コピーして貼り付け** |

4. **起動テンプレートを作成** を押します。

> [!NOTE]
> **詳細モニタリング** を有効にすると、CloudWatch の EC2 のメトリクス（CPU 使用率など）が **5 分ごと → 1 分ごと** になります。06 章の自動拡張が速く反応するようになります（わずかに費用がかかります）。

> [!TIP]
> **IMDSv2 のみ** にすると、トークンなしの古い読み方（IMDSv1）が使えなくなります。Web アプリの脆弱性を悪用して、メタデータから IAM ロールの認証情報を盗む攻撃（SSRF）への対策になります。

## 5. テンプレートから 1 台起動する

1. 起動テンプレートの一覧で **`hikari-web-lt`** を選び、**アクション**（Actions）→ **テンプレートからインスタンスを起動**（Launch instance from template）を押します。
2. **ネットワーク設定** の **サブネット** で **`hikari-subnet-public1-ap-northeast-1a`** を選びます。
3. **リソースタグ** の `Name` の値を **`hikari-web-single`** に変えます（なければ追加します）。
4. **インスタンスを起動**（Launch instance）を押します。
5. **インスタンス** の一覧で、`hikari-web-single` の **インスタンスの状態** が **実行中**、**ステータスチェック** が **3/3 のチェックに合格しました** になるまで待ちます（2〜3 分）。

### ページを表示する

1. インスタンスを選び、**詳細** タブの **パブリック IPv4 アドレス** をコピーします。
2. ブラウザで **`http://<パブリック IPv4 アドレス>/`** を開きます。

> [!IMPORTANT]
> **`http://`** と書いてください。ブラウザが自動で `https://` にすると、つながりません（この教材は HTTP だけです）。「オープンアドレス」のリンクは `https://` で開くことがあるので注意しましょう。

ひかり台フェスのページが表示され、「**このページを返したサーバー**」の枠に **`ap-northeast-1a`** と、インスタンス ID が出れば成功です。

> [!TIP]
> 表示されないときは、1〜2 分待ってから更新してください。ユーザーデータ（`dnf install` など）が終わるまで、少し時間がかかります。

CLI でも確かめられます（確認用）。

```powershell
# PowerShell
aws ec2 describe-instances --region ap-northeast-1 --filters "Name=tag:Name,Values=hikari-web-single" "Name=instance-state-name,Values=running" --query "Reservations[].Instances[].[InstanceId,Placement.AvailabilityZone,PublicIpAddress]" --output table
```

```bash
# bash
aws ec2 describe-instances --region ap-northeast-1 \
  --filters "Name=tag:Name,Values=hikari-web-single" "Name=instance-state-name,Values=running" \
  --query "Reservations[].Instances[].[InstanceId,Placement.AvailabilityZone,PublicIpAddress]" \
  --output table
```

### Session Manager で入ってみる

1. インスタンスを選び、**接続**（Connect）→ **Session Manager** タブ → **接続**（Connect）を押します。
2. ブラウザの中に黒い画面（シェル）が開きます。次のコマンドを実行します。

```bash
sudo systemctl status httpd --no-pager | head -n 5
curl -s http://localhost/health.html
sudo tail -n 5 /var/log/cloud-init-output.log
```

```text
● httpd.service - The Apache HTTP Server
     Loaded: loaded (/usr/lib/systemd/system/httpd.service; enabled; preset: disabled)
     Active: active (running) since ...
ok
Cloud-init v. 22.2.2 finished at ... Up 58.21 seconds
```

`ok` と表示され、cloud-init の最後に `finished` が出ていれば、ユーザーデータは最後まで動いています。**終了**（Terminate）ボタンでセッションを閉じます。

> [!NOTE]
> **Session Manager に「接続」できない** ときは、(1) IAM ロールが付いているか、(2) パブリック IP が付いているか（外の Systems Manager に通信できるか）、(3) 起動から数分たったか を確かめてください。

## 6. SPOF を体験する

いま、サイトは **1 台のサーバー** で動いています。このサーバーが止まると、どうなるでしょうか。

1. `hikari-web-single` を選び、**インスタンスの状態**（Instance state）→ **インスタンスを停止**（Stop instance）を押します。
2. 状態が **停止済み** になったら、ブラウザでページを更新します。→ **つながりません**。サイト全体が止まりました。
3. **インスタンスの状態** → **インスタンスを開始**（Start instance）で、もう一度動かします。
4. 動き出したら、**パブリック IPv4 アドレス** を見てください。**さっきと違うアドレス** になっているはずです。古いアドレスのままのブックマークでは、もう開けません。

> [!NOTE]
> 停止・開始で **パブリック IP アドレスが変わる** のは、EC2 の仕様です。固定したいときは **Elastic IP アドレス** を使いますが、この教材では使いません。ALB を前に置けば、利用者は **ALB の DNS 名** でアクセスするので、後ろのサーバーの IP が変わっても困らなくなります（04 章）。

新しいアドレスで、ページがまた表示されることを確かめてください。**このインスタンスは 04 章で使うので、動かしたまま** にしておきます。

---

## ✅ チェックリスト

- [ ] `hikari-vpc` に、1a・1c の パブリックサブネット が 1 つずつある（NAT ゲートウェイなし）
- [ ] `hikari-web-sg`（HTTP ← マイ IP）と、IAM ロール `hikari-web-ec2-role` を作った
- [ ] 起動テンプレート `hikari-web-lt` を、IMDSv2 のみ・詳細モニタリング有効・ユーザーデータ付きで作った
- [ ] `hikari-web-single` のページに `ap-northeast-1a` とインスタンス ID が表示された
- [ ] Session Manager で入れた（SSH のポートは開けていない）
- [ ] 停止するとサイトが止まり、開始するとパブリック IP が変わることを確かめた

## 💡 考えてみよう

- ユーザーデータに書いた処理は、**インスタンスを停止・開始** したときにも、もう一度実行されるでしょうか。
- サーバーの設定を少し変えたい（例：ページの文言を変える）とき、起動テンプレートはどうすればよいでしょうか。

<details>
<summary>解答例</summary>

- **既定では実行されません**。ユーザーデータ（cloud-init）は **最初の起動のときに 1 回だけ** 実行されます。そのため、停止・開始のあともページに書かれた「起動した時刻」は最初のときのままです。毎回実行したいときは、systemd のサービスにするなどの工夫が必要です。Auto Scaling では、サーバーを **直すより入れ替える** ので、「最初の 1 回で正しく作れる」ことが大切になります。
- 起動テンプレートは **バージョン** を持てます。**テンプレートを変更（新しいバージョンを作成）** して、ユーザーデータを書き換えた v2 を作ります。Auto Scaling グループが「最新（Latest）」のバージョンを使う設定なら、これから起動するインスタンスは v2 で作られます。すでに動いているインスタンスを入れ替えるには、**インスタンスの更新**（Instance refresh）を使います（09 章）。

</details>

## 📝 SAA 試験のポイント

- **起動テンプレート** と **起動設定**：起動設定（Launch Configuration）は古い方式で、新しい機能が追加されません（新しいアカウントでは作成もできません）。**新しく作るなら起動テンプレート**。バージョン管理・複数のインスタンスタイプの混在・スポットインスタンスも使える。
- **ユーザーデータ** は最初の起動時に root 権限で 1 回実行される。**インスタンスメタデータ**（`169.254.169.254`）で自分の ID・AZ・IP などがわかる。
- **IMDSv2** はトークンが必須の方式で、SSRF による認証情報の盗難を防ぐ。新しく作るインスタンスは IMDSv2 のみにするのが推奨。
- **SSH を開けずに管理する** なら **Session Manager**（ポート 22 不要・鍵不要・操作のログを残せる）。必要なのは SSM Agent・IAM ロール（`AmazonSSMManagedInstanceCore`）・Systems Manager への通信経路。
- 停止・開始で変わらない固定のパブリック IP が必要なら **Elastic IP**。ただし、ALB の後ろのサーバーには普通は不要。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 ALB で振り分けよう →](04-alb.md)

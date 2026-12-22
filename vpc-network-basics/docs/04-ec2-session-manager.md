# 04 EC2 を置いて Session Manager で入ろう

[← 03 CIDR を計算して VPC を作ろう](03-build-vpc.md) ｜ [目次](../README.md) ｜ [次へ：05 プライベートから外へ出よう →](05-endpoints-nat.md)

## この章のゴール

- **セキュリティグループ（SG）** を 3 つ作り、「**送信元に SG を指定する**」書き方ができる
- **インターフェイス型の VPC エンドポイント**（ssm・ssmmessages・ec2messages）を作り、その役割を説明できる
- パブリックサブネットに **Web 用 EC2**、プライベートサブネットに **社内用 EC2** を起動した（SSH なし・キーペアなし・IMDSv2 必須）
- **Session Manager** で、**プライベートサブネットの EC2 にも** ブラウザから入れた
- 蔵書検索ページはインターネットから見え、職員用ページは VPC の中からしか見えないことを確かめた

---

## 1. この章で作るもの

![Session Manager でプライベートの EC2 に入るしくみ](../images/session-manager.svg)

| 順番 | 作るもの | 名前 |
|---|---|---|
| 1 | セキュリティグループ × 3 | `midorino-web-sg`・`midorino-staff-sg`・`midorino-endpoint-sg` |
| 2 | EC2 用の IAM ロール | `midorino-ec2-ssm-role` |
| 3 | インターフェイス型エンドポイント × 3 | `midorino-vpce-ssm`・`midorino-vpce-ssmmessages`・`midorino-vpce-ec2messages` |
| 4 | Web 用 EC2 | `midorino-web`（public-a） |
| 5 | 社内用 EC2 | `midorino-staff`（private-a） |

> [!WARNING]
> この章から **時間課金** が始まります（執筆時点の概算）。
> - **EC2 t3.micro × 2 台**：1 時間あたり約 4 円（1 日で約 100 円）
> - **Web 用 EC2 のパブリック IPv4 アドレス**：1 時間あたり約 0.8 円
> - **インターフェイス型エンドポイント × 3**：**1 つ × 1 つの AZ ごと** に時間課金。3 つで 1 時間あたり約 6 円（1 日で約 150 円）。**2 つの AZ に置くと 2 倍** になるので、この教材では private-a（1a）**だけ** に置きます
>
> 実習が終わったら、その日のうちに [08 後片付け](08-cleanup.md) を実施してください。

## 2. セキュリティグループを作る

**セキュリティグループ（SG）** は、EC2 などに付ける **仮想のファイアウォール** です。「**どこから・どのポートへの通信を許可するか**」を書きます。書いていない通信は、すべて拒否されます。

| SG の名前 | 受信（インバウンド）ルール | 意味 |
|---|---|---|
| `midorino-web-sg` | HTTP（TCP 80）／ 送信元 `0.0.0.0/0` | 蔵書検索ページは、だれでも見られる |
| `midorino-staff-sg` | カスタム TCP 8080 ／ 送信元 **`midorino-web-sg`** | 職員用ページは、**Web 用の SG が付いた EC2 からだけ** |
| `midorino-endpoint-sg` | HTTPS（TCP 443）／ 送信元 `10.0.0.0/16` | エンドポイントは、VPC の中からだけ |

> [!IMPORTANT]
> **SSH（22 番）は、どの SG でも開けません。** サーバーへの接続は Session Manager を使います。

### 手順

1. VPC のコンソールの左のメニュー **［セキュリティグループ］** → **［セキュリティグループを作成］** を押します（EC2 のコンソールの［セキュリティグループ］からでも同じです）。
2. `midorino-web-sg` を次のように作ります。

   | 項目 | 値 |
   |---|---|
   | セキュリティグループ名 | `midorino-web-sg` |
   | 説明 | `Web server: HTTP from anywhere` |
   | VPC | `midorino-vpc` |
   | インバウンドルール | **［ルールを追加］** → タイプ **HTTP**、ソース **Anywhere-IPv4**（0.0.0.0/0） |
   | アウトバウンドルール | そのまま（すべてのトラフィック・0.0.0.0/0） |

3. **［セキュリティグループを作成］** を押します。
4. 同じように `midorino-staff-sg` を作ります。インバウンドルールは、タイプ **カスタム TCP**、ポート範囲 `8080`、ソース **カスタム** を選び、入力欄に `midorino` と入れて候補から **`midorino-web-sg`**（sg-…）を選びます。
5. 同じように `midorino-endpoint-sg` を作ります。インバウンドルールは、タイプ **HTTPS**、ソース **カスタム** → `10.0.0.0/16` です。

> [!TIP]
> **送信元に SG を指定する** と、「その SG が付いている EC2 からの通信だけ許可」という意味になります。IP アドレスで書くと、EC2 を作り直して IP が変わるたびに直す必要がありますが、SG で書けば **何台に増えても、IP が変わっても** そのまま使えます。

## 3. EC2 用の IAM ロールを作る

Session Manager で接続するには、EC2 の中の **SSM エージェント**（Amazon Linux 2023 には最初から入っている）が、Systems Manager と話すための **権限** が必要です。権限は **IAM ロール** で EC2 に渡します（EC2 の中にアクセスキーを置かない）。

1. コンソールで **IAM** を開き、左のメニュー **［ロール］** → **［ロールを作成］** を押します。
2. **信頼されたエンティティタイプ** に **［AWS のサービス］**、**ユースケース** に **［EC2］** を選んで **［次へ］** を押します。
3. 許可ポリシーの検索に `AmazonSSMManagedInstanceCore` と入れ、チェックを入れて **［次へ］** を押します。
4. ロール名に `midorino-ec2-ssm-role` と入れ、**［ロールを作成］** を押します。

コンソールで EC2 用のロールを作ると、EC2 に付けるための **インスタンスプロファイル**（同じ名前）も自動で作られます。

## 4. インターフェイス型の VPC エンドポイントを作る

社内用 EC2 は **プライベートサブネット** にあり、インターネットへ出る道がありません。このままでは、SSM エージェントが Systems Manager（`ssm.ap-northeast-1.amazonaws.com` など）に接続できず、Session Manager が使えません。

そこで、**インターフェイス型の VPC エンドポイント** を作ります。サブネットの中に **ENI（ネットワークの口・プライベート IP 付き）** が置かれ、そこから **インターネットを通らずに** AWS のサービスへつながります。

| エンドポイント（サービス名） | 役割 |
|---|---|
| `com.amazonaws.ap-northeast-1.ssm` | Systems Manager の本体（インスタンスの登録・設定） |
| `com.amazonaws.ap-northeast-1.ssmmessages` | Session Manager のセッションの通信 |
| `com.amazonaws.ap-northeast-1.ec2messages` | SSM エージェントとのメッセージのやり取り |

> [!NOTE]
> 執筆時点の公式ドキュメントでは、**SSM エージェント 3.3.40.0 以降** は ec2messages の代わりに ssmmessages を使うようになり、ec2messages のエンドポイントがなくても動くことがあります。この教材では、古いエージェントでも確実に動くように **3 つとも作ります**。

### 手順（1 つ目：ssm）

1. VPC のコンソールの左のメニュー **［エンドポイント］** → **［エンドポイントを作成］** を押します。
2. 次のように入力します。

   | 項目 | 値 |
   |---|---|
   | 名前タグ | `midorino-vpce-ssm` |
   | タイプ（サービスカテゴリ） | **AWS のサービス** |
   | サービス | 検索に `ssm` と入れ、**`com.amazonaws.ap-northeast-1.ssm`**（タイプが **Interface**）を選ぶ |
   | VPC | `midorino-vpc` |
   | 追加設定 → DNS 名を有効化 | **チェックを入れる**（プライベート DNS） |
   | サブネット | **ap-northeast-1a** だけにチェック → `midorino-private-a` を選ぶ（1c は **チェックしない**） |
   | IP アドレスタイプ | IPv4 |
   | セキュリティグループ | `midorino-endpoint-sg` だけを選ぶ（default は外す） |
   | ポリシー | フルアクセス |

3. **［エンドポイントを作成］** を押します。

### 手順（2 つ目・3 つ目）

同じように、次の 2 つを作ります（サブネット・SG・DNS 名の設定は 1 つ目と同じ）。

- 名前タグ `midorino-vpce-ssmmessages` ／ サービス `com.amazonaws.ap-northeast-1.ssmmessages`
- 名前タグ `midorino-vpce-ec2messages` ／ サービス `com.amazonaws.ap-northeast-1.ec2messages`

3 つとも、状態が **「保留中」（pending）から「使用可能」（Available）** になるまで、数分待ちます。

> [!NOTE]
> **プライベート DNS（DNS 名を有効化）** を有効にすると、VPC の中では `ssm.ap-northeast-1.amazonaws.com` という **いつもの名前** が、**エンドポイントの プライベート IP（10.0.2.x）** に変わって返ってきます。だから、SSM エージェントの設定を何も変えずに、エンドポイントを通るようになります。03 章で **DNS ホスト名を有効** にしたのは、このためです。

> [!IMPORTANT]
> エンドポイントの SG（`midorino-endpoint-sg`）は、送信元を **VPC 全体（10.0.0.0/16）** にしています。プライベート DNS は **VPC 全体** に効くので、**パブリックサブネットの Web 用 EC2 も、Systems Manager へはこのエンドポイントを通ります**。送信元を「社内用の SG だけ」にすると、Web 用 EC2 の Session Manager がつながらなくなります。

## 5. Web 用 EC2 を起動する

1. コンソールで **EC2** を開き、**［インスタンスを起動］**（Launch instances）を押します。
2. 次のように入力します。

   | 項目 | 値 |
   |---|---|
   | 名前 | `midorino-web` |
   | アプリケーションおよび OS イメージ | **Amazon Linux** → **Amazon Linux 2023 AMI**（64 ビット (x86)） |
   | インスタンスタイプ | **t3.micro** |
   | キーペア（ログイン） | **キーペアなしで続行**（Proceed without a key pair） |

3. **ネットワーク設定** の **［編集］** を押して、次のように設定します。

   | 項目 | 値 |
   |---|---|
   | VPC | `midorino-vpc` |
   | サブネット | `midorino-public-a` |
   | パブリック IP の自動割り当て | **有効化** |
   | ファイアウォール（セキュリティグループ） | **既存のセキュリティグループを選択する** → `midorino-web-sg` |

4. **ストレージ** はそのまま（8 GiB・gp3）です。
5. **高度な詳細**（Advanced details）を開き、次のように設定します。

   | 項目 | 値 |
   |---|---|
   | IAM インスタンスプロファイル | `midorino-ec2-ssm-role` |
   | メタデータのバージョン | **V2 のみ (トークンは必須)**（IMDSv2） |
   | ユーザーデータ | 教材の `userdata/web.sh` の中身を **全部コピーして貼り付ける** |

6. 右の **概要** を確かめて、**［インスタンスを起動］** を押します。

> [!NOTE]
> **user data（ユーザーデータ）** は、EC2 の **最初の起動のときに 1 回だけ** 実行されるスクリプトです。`web.sh` は、Web サーバーの Apache（httpd）をインストールし、蔵書検索のページを置きます。ページの下には、**IMDSv2**（トークンが必要なメタデータの取り方）で調べた、EC2 の AZ とプライベート IP を表示します。

> [!TIP]
> **IMDSv2 を必須にする理由**：EC2 の中から `169.254.169.254` にアクセスすると、IAM ロールの一時的な認証情報などの **メタデータ** が読めます。古い方式（IMDSv1）は 1 回の GET で読めてしまうため、Web アプリの脆弱性（SSRF）を使って盗まれる事故がありました。IMDSv2 は、先に PUT でトークンをもらう必要があるので、こうした攻撃を防ぎやすくなります。

## 6. 社内用 EC2 を起動する

もう一度 **［インスタンスを起動］** を押し、Web 用と **違うところだけ** 変えます。

| 項目 | 値 |
|---|---|
| 名前 | `midorino-staff` |
| AMI・インスタンスタイプ・キーペア | Web 用と同じ（Amazon Linux 2023・t3.micro・キーペアなし） |
| サブネット | **`midorino-private-a`** |
| パブリック IP の自動割り当て | **無効化** |
| セキュリティグループ | **`midorino-staff-sg`** |
| IAM インスタンスプロファイル | `midorino-ec2-ssm-role` |
| メタデータのバージョン | V2 のみ (トークンは必須) |
| ユーザーデータ | 教材の **`userdata/staff.sh`** の中身 |

`staff.sh` は、インターネットに出られなくても動くように、**何もインストールせず**、最初から入っている `python3` で 8080 番の職員用ページを動かします。

## 7. 蔵書検索ページを開く

1. EC2 の **［インスタンス］** の一覧で、2 台の **ステータスチェック** が **「2/2 のチェックに合格しました」** になるまで待ちます（数分）。
2. `midorino-web` を選び、下の **［詳細］** の **パブリック IPv4 アドレス** をコピーします。
3. ブラウザで **`http://<パブリック IPv4 アドレス>/`** を開きます（**https ではなく http**）。
4. 「**みどり野図書館 蔵書検索**」のページが表示され、検索ボックスに「星」と入れると本が絞り込まれれば成功です。ページの下に、**AZ `ap-northeast-1a`** と **プライベート IP `10.0.0.x`** が表示されます。

> [!NOTE]
> ページが表示されないとき：起動直後は user data の実行中のことがあります。2〜3 分待ってから再読み込みしてください。`https://` で開いていないかも確かめましょう（この教材の Web サーバーは 80 番の HTTP だけです）。

社内用 EC2 の **プライベート IPv4 アドレス**（`10.0.2.x`）もメモしておきます。ブラウザで `http://10.0.2.x:8080/` を開こうとしても、**つながりません**。10.0.2.x は VPC の中だけで使うアドレスで、インターネットからの道がないからです。

## 8. Session Manager で入る

1. EC2 の **［インスタンス］** で `midorino-staff` を選び、**［接続］**（Connect）を押します。
2. **［Session Manager］** タブを選び、**［接続］** を押します。
3. ブラウザの中に黒い画面（シェル）が開きます。次のコマンドを順に実行してみましょう。

```bash
# 自分はだれ？（Session Manager では ssm-user というユーザーになる）
whoami

# 職員用ページが動いているか（自分自身にアクセス）
curl -s http://localhost:8080/ | head -5

# Systems Manager の名前は、エンドポイントの IP（10.0.2.x）になっている？
getent hosts ssm.ap-northeast-1.amazonaws.com

# インターネットには出られない（10 秒でタイムアウトする）
curl -m 10 https://checkip.amazonaws.com
```

期待される結果の例：

```text
ssm-user
<!DOCTYPE html>
<html lang="ja">
<head><meta charset="UTF-8"><title>みどり野図書館 職員用ページ</title></head>
...
10.0.2.37       ssm.ap-northeast-1.amazonaws.com
curl: (28) Connection timed out after 10001 milliseconds
```

**SSH の 22 番を開けず、キーペアもなく、パブリック IP もない EC2 に入れました。** インターネットに出られないことも確かめられました（05 章で、この「出られない」を解決します）。

4. 画面右上の **［終了］**（Terminate）でセッションを閉じます。

### Web 用 EC2 から職員用ページを見る

1. 今度は `midorino-web` に Session Manager で接続します。
2. 社内用 EC2 のプライベート IP（`10.0.2.x`）に置き換えて、次を実行します。

```bash
curl -s http://10.0.2.x:8080/ | grep h1
```

```text
  <h1>みどり野図書館 職員用ページ（社内用）</h1>
```

`midorino-staff-sg` が **`midorino-web-sg` からの 8080 番だけ** を許可しているので、Web 用 EC2 からは見られます。インターネット（あなたの PC）からは見られません。**注文の 3 つがかないました。**

> [!NOTE]
> 「**接続**」ボタンが押せない・「SSM エージェントがオンラインではない」と出るとき：起動から 5 分ほど待ってください。それでもだめなときは、[09 章のトラブルシューティング](09-next-steps.md#2-トラブルシューティング) の「Session Manager がつながらない」を見てください（IAM ロール・エンドポイントの SG・DNS ホスト名の 3 つが多い原因です）。

### CLI で確認する（任意）

**PowerShell と bash で同じです。**

```bash
aws ec2 describe-instances --filters "Name=tag:Name,Values=midorino-*" "Name=instance-state-name,Values=running" --query "Reservations[].Instances[].{Name:Tags[?Key=='Name']|[0].Value,Id:InstanceId,Subnet:SubnetId,PrivateIp:PrivateIpAddress,PublicIp:PublicIpAddress,Imds:MetadataOptions.HttpTokens}" --output table
aws ssm describe-instance-information --query "InstanceInformationList[].{Id:InstanceId,Ping:PingStatus,Agent:AgentVersion}" --output table
```

2 台とも `Imds` が `required`、`midorino-staff` の `PublicIp` が空（None）、Systems Manager の `Ping` が `Online` なら OK です。

---

## ✅ チェックリスト

- [ ] SG を 3 つ作り、`midorino-staff-sg` の送信元に **SG（midorino-web-sg）** を指定した
- [ ] `midorino-ec2-ssm-role`（AmazonSSMManagedInstanceCore）を作った
- [ ] インターフェイス型エンドポイントを 3 つ、**private-a だけ** に作り、**プライベート DNS** を有効にした
- [ ] Web 用 EC2（public-a・パブリック IP あり）と社内用 EC2（private-a・パブリック IP なし）を、**キーペアなし・IMDSv2 必須** で起動した
- [ ] ブラウザで蔵書検索ページが見えた。職員用ページは PC からは見えなかった
- [ ] Session Manager で社内用 EC2 に入り、`getent hosts` でエンドポイントの IP を確かめた
- [ ] Web 用 EC2 から職員用ページ（8080 番）が見えた

## 💡 考えてみよう

- インターフェイス型エンドポイントを作らずに、社内用 EC2 に Session Manager で入る方法はあるでしょうか。それぞれの長所・短所は何でしょうか。
- `midorino-staff-sg` の送信元を `10.0.0.0/24`（public-a の CIDR）にした場合と、`midorino-web-sg` にした場合では、何が違うでしょうか。

<details>
<summary>解答例</summary>

- **NAT ゲートウェイ** を作れば、SSM エージェントは NAT を通ってインターネット経由で Systems Manager に接続できます（05 章）。NAT は Session Manager 以外の通信（OS の更新など）にも使えますが、**NAT 自体の時間課金が高め** で、通信が **インターネット側の経路** を通ります。エンドポイントは **AWS の中だけ** を通り、**SG で使える人を絞れます** が、**サービスごと × AZ ごと** に料金がかかります。ほかに、**踏み台サーバー（SSH）** を使う方法もありますが、22 番を開ける・鍵を管理する必要があり、この教材では使いません。
- `10.0.0.0/24` にすると、**public-a にある EC2 なら何でも**（今後作る別のサーバーや NAT 経由の通信も）8080 番に届きます。`midorino-web-sg` にすると、**その SG が付いた EC2 だけ** に絞れ、Web 用 EC2 を別のサブネットに作り直しても、台数を増やしても、設定を変える必要がありません。

</details>

## 📝 SAA 試験のポイント

- **セキュリティグループは許可ルールだけ**（拒否は書けない）。**ステートフル**（受信を許可すれば、その戻りの通信は自動で許可）。**送信元に別の SG を指定できる**（多層構成の定番：ALB の SG → Web の SG → DB の SG）。
- **SSH を開けずに EC2 を管理** → **Session Manager**（IAM で権限管理・操作のログを残せる・踏み台不要）。プライベートサブネットなら **ssm・ssmmessages（・ec2messages）のインターフェイスエンドポイント** か NAT が必要。
- **インターフェイス型エンドポイント**（AWS PrivateLink）は、サブネットに **ENI** を置き、**SG** で守り、**プライベート DNS** でいつもの名前のまま使える。**時間課金 × AZ の数**。
- EC2 に権限を渡すときは **IAM ロール（インスタンスプロファイル）**。アクセスキーを EC2 に置くのは誤りの選択肢。
- **IMDSv2** を必須にすると、SSRF などで認証情報を盗まれにくくなる。

[← 03 CIDR を計算して VPC を作ろう](03-build-vpc.md) ｜ [目次](../README.md) ｜ [次へ：05 プライベートから外へ出よう →](05-endpoints-nat.md)

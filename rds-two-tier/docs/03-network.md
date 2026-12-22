# 03 ネットワークを作ろう

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 RDS を作ろう →](04-create-rds.md)

## この章のゴール

- 2 つの AZ に、**パブリックサブネット ×2** と **プライベートサブネット ×2** を持つ VPC を作れる
- 「パブリック」「プライベート」の違いを、**ルートテーブル** を見て説明できる
- **NAT ゲートウェイを作らない** 理由と、**S3 ゲートウェイエンドポイント** の役割を説明できる
- **セキュリティグループの参照**（Web の SG からだけ 3306 番を許可）を設定できる
- **DB サブネットグループ** を作り、2 つの AZ が必要な理由を説明できる

---

## 1. この章で作るもの

![サブネットとルートテーブル](../images/subnets.svg)

| もの | 名前 | 中身 |
|---|---|---|
| VPC | `hoshizora-vpc` | 10.0.0.0/16 |
| パブリックサブネット | `hoshizora-subnet-public1-ap-northeast-1a` ほか 1 つ | 10.0.0.0/20（1a）・10.0.16.0/20（1c） |
| プライベートサブネット | `hoshizora-subnet-private1-ap-northeast-1a` ほか 1 つ | 10.0.128.0/20（1a）・10.0.144.0/20（1c） |
| インターネットゲートウェイ | `hoshizora-igw` | VPC とインターネットの出入り口 |
| S3 ゲートウェイエンドポイント | `hoshizora-vpce-s3` | プライベートサブネットから S3 に行く道（無料） |
| セキュリティグループ | `hoshizora-web-sg`・`hoshizora-db-sg` | Web 用・DB 用 |
| DB サブネットグループ | `hoshizora-db-subnets` | RDS を置いてよいプライベートサブネット 2 つ |

> [!NOTE]
> **用語：AZ（アベイラビリティーゾーン）** … 1 つのリージョンの中にある、電源やネットワークが独立したデータセンターのまとまりです。東京リージョンには複数の AZ があります。2 つの AZ を使うと、片方が止まっても、もう片方で動き続けられる構成にできます。

## 2. VPC を作る（「VPC など」で一度に作る）

1. コンソール上部の検索窓で **VPC** を開き、**VPC を作成（Create VPC）** を押します。
2. 次のように入力します。

| 項目 | 値 |
|---|---|
| 作成するリソース（Resources to create） | **VPC など（VPC and more）** |
| 名前タグの自動生成（Name tag auto-generation） | **自動生成** にチェック、`hoshizora` |
| IPv4 CIDR ブロック | `10.0.0.0/16` |
| IPv6 CIDR ブロック | **IPv6 CIDR ブロックなし** |
| テナンシー | デフォルト |
| アベイラビリティーゾーン (AZ) の数 | **2** |
| AZ のカスタマイズ | 1 つ目 **ap-northeast-1a**、2 つ目 **ap-northeast-1c** |
| パブリックサブネットの数 | **2** |
| プライベートサブネットの数 | **2** |
| サブネット CIDR ブロックのカスタマイズ | そのまま（10.0.0.0/20・10.0.16.0/20・10.0.128.0/20・10.0.144.0/20） |
| NAT ゲートウェイ ($) | **なし（None）** |
| VPC エンドポイント | **S3 ゲートウェイ（S3 Gateway）** |
| DNS オプション | **DNS ホスト名を有効化**・**DNS 解決を有効化** の両方にチェック |

3. 右側の **プレビュー** に、VPC・サブネット 4 つ・ルートテーブル 3 つ・ネットワーク接続（IGW と S3 エンドポイント）が表示されることを確かめ、**VPC を作成** を押します。
4. 「成功しました」と表示されたら、**VPC を表示** を押します。

> [!WARNING]
> **NAT ゲートウェイは「なし」にしてください**。NAT ゲートウェイは、プライベートサブネットからインターネットに出るための部品ですが、**置いておくだけで時間課金**（東京で 1 時間あたり約 0.06 USD・1 日で約 1.5 USD、執筆時点）と、通ったデータ量の課金がかかります。この教材では、インターネットに出る必要があるのは Web サーバー（パブリックサブネット）だけなので、NAT ゲートウェイは要りません。

> [!NOTE]
> **DNS ホスト名・DNS 解決** は、RDS の **エンドポイント（DNS の名前）** を VPC の中で引くために必要です。「VPC など」では既定でオンになっています。

## 3. ルートテーブルを見て「パブリック」と「プライベート」を確かめる

1. VPC コンソールの左メニュー **ルートテーブル（Route tables）** を開きます。
2. `hoshizora-rtb-public` を選び、下の **ルート（Routes）** タブを見ます。

| 送信先 | ターゲット | 意味 |
|---|---|---|
| 10.0.0.0/16 | local | VPC の中どうしは通信できる |
| 0.0.0.0/0 | igw-xxxxxxxx | それ以外（インターネット）はインターネットゲートウェイへ |

3. `hoshizora-rtb-private1-ap-northeast-1a` を選び、**ルート** タブを見ます。

| 送信先 | ターゲット | 意味 |
|---|---|---|
| 10.0.0.0/16 | local | VPC の中どうしは通信できる |
| pl-xxxxxxxx（com.amazonaws.ap-northeast-1.s3） | vpce-xxxxxxxx | **S3 あての通信だけ** は S3 ゲートウェイエンドポイントへ |

**0.0.0.0/0 の行がありません**。これが「プライベート」の正体です。このサブネットに置いたものは、インターネットに出ることも、インターネットから入られることもありません。

> [!TIP]
> サブネットの名前に「public」と付いていても、ルートテーブルに IGW への行が無ければ、インターネットには出られません。**名前ではなくルートテーブルで決まる** ことを覚えておきましょう。

### S3 ゲートウェイエンドポイントは何のため？

この教材の DB 層（RDS）は、S3 を直接使うわけではありません。それでも作っておくのは、次の理由です。

- **Amazon Linux の dnf のリポジトリ（OS の部品の置き場所）は S3 の上にあります**。プライベートサブネットに EC2 を置いても、S3 ゲートウェイエンドポイントがあれば、NAT ゲートウェイなしで OS の更新ができます（09 章の発展課題で使います）。
- S3 ゲートウェイエンドポイントは **無料** です（インターフェイス型のエンドポイントは時間課金）。

![アプリの部品はどこから届く？](../images/package-paths.svg)

ただし、**PyPI（Python の部品の置き場所）や RDS の証明書の配布元はインターネットの上** にあるので、S3 ゲートウェイエンドポイントでは届きません。そのため、この教材では **Web サーバーをパブリックサブネットに置き、パブリック IP を付けて** 部品を直接取りに行きます（05 章）。

## 4. セキュリティグループを作る

![セキュリティグループの参照](../images/sg-reference.svg)

**セキュリティグループ（SG）** は、EC2 や RDS に付ける **ファイアウォール** です。「だれから・何番のポートへの通信を受け入れるか（インバウンドルール）」を書きます。

### 4-1. Web 用の SG（hoshizora-web-sg）

1. **EC2** コンソールの左メニュー **ネットワーク & セキュリティ** → **セキュリティグループ（Security Groups）** を開き、**セキュリティグループを作成** を押します。
2. 次のように入力します。

| 項目 | 値 |
|---|---|
| セキュリティグループ名 | `hoshizora-web-sg` |
| 説明 | `Web tier for Hoshizora Coffee` |
| VPC | `hoshizora-vpc` |

3. **インバウンドルール** で **ルールを追加** を押し、次のように入力します。

| タイプ | ソース | 説明 |
|---|---|---|
| **HTTP**（TCP 80） | **マイ IP** | `HTTP from my PC` |

4. **アウトバウンドルール** は既定のまま（すべてのトラフィックを許可）にして、**セキュリティグループを作成** を押します。

> [!IMPORTANT]
> **SSH（22 番）のルールは作りません**。サーバーには 05 章で **Session Manager** を使って入ります。Session Manager は、EC2 の中のエージェントが **外向きに** AWS へつなぐしくみなので、インバウンドのポートを開ける必要がありません。

> [!NOTE]
> **マイ IP** にすると、今使っている PC（のネットワーク）からしか Web サイトを見られません。本物のお店のサイトなら「0.0.0.0/0（だれでも）」にしますが、学習中はアクセスを絞っておくと安心です。学校や自宅で外向きの IP が変わったら、このルールを直します（09 章）。

### 4-2. DB 用の SG（hoshizora-db-sg）

1. もう一度 **セキュリティグループを作成** を押し、次のように入力します。

| 項目 | 値 |
|---|---|
| セキュリティグループ名 | `hoshizora-db-sg` |
| 説明 | `DB tier for Hoshizora Coffee` |
| VPC | `hoshizora-vpc` |

2. **インバウンドルール** で **ルールを追加** を押し、次のように入力します。

| タイプ | ソース | 説明 |
|---|---|---|
| **MYSQL/Aurora**（TCP 3306） | **カスタム** → 検索窓に `hoshizora-web-sg` と入れて、表示された **sg-xxxxxxxx（hoshizora-web-sg）** を選ぶ | `MySQL from web tier` |

3. **セキュリティグループを作成** を押します。

これで、「**hoshizora-web-sg が付いているもの** から来た 3306 番の通信だけ」を受け入れる SG ができました。IP アドレスを書いていないので、Web サーバーを作り直して IP が変わっても、台数が増えても、**ルールを直す必要がありません**。

> [!TIP]
> DB 用の SG の **アウトバウンドルール** は既定で「すべて許可」です。SG は **ステートフル**（受け入れた通信の **戻り** は自動で通す）なので、アウトバウンドを消しても、Web サーバーへの応答は返ります。より厳しくしたい人は、アウトバウンドルールを削除してもかまいません（07 章の CDK 版は削除しています）。

## 5. DB サブネットグループを作る

**DB サブネットグループ** は、「RDS を置いてよいサブネットの一覧」です。RDS を作るときに、このグループを指定します。

1. コンソール上部の検索窓で **RDS** を開き、左メニュー **サブネットグループ（Subnet groups）** → **DB サブネットグループを作成** を押します。
2. 次のように入力します。

| 項目 | 値 |
|---|---|
| 名前 | `hoshizora-db-subnets` |
| 説明 | `Private subnets for Hoshizora DB` |
| VPC | `hoshizora-vpc` |
| アベイラビリティーゾーン | **ap-northeast-1a** と **ap-northeast-1c** |
| サブネット | **10.0.128.0/20** と **10.0.144.0/20**（プライベートの 2 つ） |

3. **作成** を押します。

> [!IMPORTANT]
> サブネットの選択画面には、サブネットの **ID と CIDR** が表示されます。**10.0.0.0/20 と 10.0.16.0/20（パブリック）を選ばない** ように注意してください。パブリックサブネットを入れてしまうと、DB がインターネットに近い場所に置かれるおそれがあります。

> [!NOTE]
> **シングル AZ の RDS でも、DB サブネットグループには 2 つ以上の AZ のサブネットが必要です**。あとでマルチ AZ に変えたとき（06 章）にスタンバイを置く場所や、AZ に障害が起きたときに別の AZ で復元する場所として使われるからです。

## 6. CLI で確かめる（任意）

VPC の ID は、VPC コンソールの **お使いの VPC** で確かめます（`vpc-` で始まる文字列）。

**PowerShell**

```powershell
$VPC_ID = "vpc-xxxxxxxxxxxxxxxxx"   # 自分の VPC の ID に置き換える
aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" --query "Subnets[].[CidrBlock,AvailabilityZone,Tags[?Key=='Name']|[0].Value]" --output table
aws ec2 describe-security-groups --filters "Name=group-name,Values=hoshizora-db-sg" --query "SecurityGroups[0].IpPermissions"
aws rds describe-db-subnet-groups --db-subnet-group-name hoshizora-db-subnets --query "DBSubnetGroups[0].Subnets[].[SubnetIdentifier,SubnetAvailabilityZone.Name]" --output table
```

**bash**

```bash
VPC_ID="vpc-xxxxxxxxxxxxxxxxx"   # 自分の VPC の ID に置き換える
aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC_ID" --query "Subnets[].[CidrBlock,AvailabilityZone,Tags[?Key=='Name']|[0].Value]" --output table
aws ec2 describe-security-groups --filters "Name=group-name,Values=hoshizora-db-sg" --query "SecurityGroups[0].IpPermissions"
aws rds describe-db-subnet-groups --db-subnet-group-name hoshizora-db-subnets --query "DBSubnetGroups[0].Subnets[].[SubnetIdentifier,SubnetAvailabilityZone.Name]" --output table
```

DB 用の SG のルールに `"UserIdGroupPairs": [{"GroupId": "sg-..."}]`（IP ではなく SG の ID）が入っていれば OK です。

---

## 📝 SAA 試験のポイント

- **パブリックサブネット＝ルートテーブルに 0.0.0.0/0 → IGW の行があるサブネット**。プライベートサブネットからインターネットに出るには **NAT ゲートウェイ**（パブリックサブネットに置く・時間課金・AZ ごとに置くのが高可用）が必要。
- **ゲートウェイ型の VPC エンドポイントは S3 と DynamoDB だけ・無料**。それ以外のサービスへのプライベートな接続は **インターフェイス型（PrivateLink）・時間課金**。
- **SG と ネットワーク ACL**：SG は ENI（インスタンス）単位・**許可ルールだけ**・**ステートフル**。NACL はサブネット単位・許可と **拒否** を書ける・**ステートレス**（戻りの通信も許可が必要）・番号の小さいルールから評価。
- SG のソースに **別の SG を指定** できる。「Web 層の SG からだけ DB に入れる」は定番の答え。
- **DB サブネットグループには 2 つ以上の AZ のサブネット** が必要（シングル AZ でも）。

## ✅ チェックリスト

- [ ] `hoshizora-vpc` に、パブリックサブネット 2 つとプライベートサブネット 2 つがある
- [ ] プライベート用のルートテーブルに 0.0.0.0/0 の行が **無い** ことを確かめた
- [ ] NAT ゲートウェイを **作っていない**
- [ ] `hoshizora-web-sg` は HTTP（マイ IP）だけ、SSH なし
- [ ] `hoshizora-db-sg` は 3306 番のソースが `hoshizora-web-sg`
- [ ] `hoshizora-db-subnets` に、プライベートサブネット 2 つ（1a と 1c）が入っている

## 💡 考えてみよう

- DB 用の SG のソースを、Web サーバーの **プライベート IP（例：10.0.5.23/32）** にした場合と比べて、SG を指定するよさは何でしょうか。
- 社内のネットワークから、メンテナンスのために DB に直接つなぎたい、と言われました。DB をパブリックサブネットに移す以外に、どんな方法があるでしょうか。

<details>
<summary>解答例</summary>

- Web サーバーを作り直したり、Auto Scaling で台数が増えたりすると、プライベート IP は変わります。IP を書いたルールは、そのたびに直す必要があり、直し忘れると「つながらない」「古い IP が許可されたまま」になります。SG を指定すると、**「Web 層の SG を付けたもの」という役割** で許可できるので、台数や IP が変わってもルールは同じです。
- たとえば、**Session Manager で Web サーバー（または専用の踏み台）に入り、そこから接続する**（この教材の 05 章の `hoshizora-db` がこの形）、**Session Manager のポートフォワーディング** で手元の PC から安全に中継する、**Site-to-Site VPN や Direct Connect** で社内ネットワークと VPC をつなぐ、などがあります。どの場合も、DB はプライベートサブネットのまま、**パブリックアクセスは「なし」** にしておきます。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 RDS を作ろう →](04-create-rds.md)

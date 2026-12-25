# 03 プライベートホストゾーンを作って dig で調べよう（A コース）

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 ルーティングポリシー →](04-routing-policies.md)

## この章のゴール

- `yamabiko.example.com` の **プライベートホストゾーン** を作り、VPC に関連付けた
- EC2 に Session Manager でつなぎ、**`dig`** で A・CNAME・TXT を調べた
- **TTL** が減っていく様子と、変更が遅れて届く様子を見た
- ゾーンの **頂点** には CNAME を作れず、**エイリアス** なら作れることを確かめた

---

> [!WARNING]
> ここから **料金がかかり始めます**（EC2 とパブリック IPv4 アドレスは時間課金、ホストゾーンは月額）。ホストゾーンは、**作ってから 12 時間以内に消せば月額がかかりません**。03・04・07 章を同じ日に行い、その日のうちに [08 後片付け](08-cleanup.md) まで済ませるのがおすすめです。

## 1. VPC を作る

1. **VPC** の画面で **VPC を作成**（Create VPC）を押します。
2. **VPC など**（VPC and more）を選び、次のように設定します。

   | 項目 | 値 |
   |---|---|
   | 名前タグの自動生成 | `yamabiko` |
   | IPv4 CIDR ブロック | `10.20.0.0/16` |
   | アベイラビリティーゾーン (AZ) の数 | **1** |
   | パブリックサブネットの数 | **1** |
   | プライベートサブネットの数 | **0** |
   | NAT ゲートウェイ | **なし**（None） |
   | VPC エンドポイント | **なし**（None） |
   | DNS オプション | **DNS ホスト名を有効化**・**DNS 解決を有効化** の **両方** にチェック |

3. **VPC を作成** を押します。`yamabiko-vpc` ができます。

> [!IMPORTANT]
> プライベートホストゾーンを使うには、VPC の **DNS 解決**（enableDnsSupport）と **DNS ホスト名**（enableDnsHostnames）が **どちらも有効** でなければなりません。試験でも、実際のトラブルでもよく出てくる条件です。

VPC の部品の意味は、「[VPC とネットワークの基本を作って学ぼう](../../vpc-network-basics/docs/03-build-vpc.md)」の 03 章で学べます。

## 2. 確認用の EC2 を作る

`dig` を打つ場所として、EC2 を 1 台作ります。

### 2-1. IAM ロール

1. **IAM** → **ロール** → **ロールを作成** → **AWS のサービス** → ユースケース **EC2** を選びます。
2. 許可ポリシーに `AmazonSSMManagedInstanceCore` を付けます。
3. ロール名を `yamabiko-client-role` にして作成します。

### 2-2. インスタンス

**EC2** → **インスタンスを起動** で、次のように設定します。

| 項目 | 値 |
|---|---|
| 名前 | `yamabiko-client` |
| AMI | **Amazon Linux 2023**（64 ビット x86） |
| インスタンスタイプ | **t3.micro** |
| キーペア | **キーペアなしで続行** |
| ネットワーク設定 → 編集 | VPC：`yamabiko-vpc`、パブリック IP の自動割り当て：**有効化** |
| セキュリティグループ | **新規作成**。名前と説明は `yamabiko-client-sg`。**インバウンドルールは全部削除** する |
| 高度な詳細 → IAM インスタンスプロフィール | `yamabiko-client-role` |
| 高度な詳細 → メタデータのバージョン | **V2 のみ**（トークンは必須） |
| 高度な詳細 → ユーザーデータ | [web/user-data.sh](../web/user-data.sh) の中身を貼り付ける |

> [!CAUTION]
> 新しいセキュリティグループには、最初から **SSH（22 番）を許可するルール** が入っていることがあります。必ず **削除** してください。接続には、ポートを開けなくてよい **Session Manager** を使います。

起動したら、詳細の画面の **プライベート IPv4 アドレス**（例：`10.20.5.123`）を控えます。以後 `<EC2 の IP>` と書きます。

### 2-3. つなぐ

1. 3〜5 分待ってから、インスタンスを選んで **接続** → **Session Manager** → **接続** を押します。
2. 黒い画面が開いたら、次を入力します。

```bash
bash
dig -v
curl -s http://localhost/ | grep h1
```

`DiG 9...` という版の表示と、`やまびこキャンプ場（VPC の中のサイト）` の行が出れば準備完了です。つながらないときは [09 章](09-next-steps.md) を見てください。

## 3. プライベートホストゾーンを作る

1. **Route 53** → **ホストゾーン**（Hosted zones）→ **ホストゾーンの作成**（Create hosted zone）を押します。
2. 次のように設定します。

   | 項目 | 値 |
   |---|---|
   | ドメイン名 | `yamabiko.example.com` |
   | 説明 | `Yamabiko private zone` |
   | タイプ | **プライベートホストゾーン**（Private hosted zone） |
   | ホストゾーンに関連付ける VPC | リージョン **ap-northeast-1**、VPC ID は `yamabiko-vpc` |
   | 階層（Tier）の選択がある場合 | **Standard** |

3. **ホストゾーンの作成** を押します。

> [!WARNING]
> ホストゾーンには **Standard**（既定）と、機能の多い **Advanced** の 2 つの階層があります（執筆時点）。Advanced は **月 5 USD 前後が追加でかかる** ので、この教材では選びません。

最初から **NS** と **SOA** の 2 つのレコードがあります。これは自動で作られるもので、**変更も削除もしません**。

> [!NOTE]
> `example.com` は自分のドメインではないのに、作れました。プライベートホストゾーンは **関連付けた VPC の中だけ** の話なので、ドメインの持ち主でなくても作れます。実際の会社では、混乱を避けるために **自分が持っているドメイン** の下の名前を使います。

## 4. レコードを作って調べる

### 4-1. A レコード

1. ホストゾーンの画面で **レコードを作成**（Create record）を押します。「ウィザード」の画面が出たら、**クイック作成に切り替える**（Switch to quick create）を押します。
2. 次のように入力して **レコードを作成** を押します。

   | レコード名 | レコードタイプ | 値 | TTL | ルーティングポリシー |
   |---|---|---|---|---|
   | `www` | A | `<EC2 の IP>` | `60` | シンプルルーティング |

> [!IMPORTANT]
> **先にレコードを作ってから dig する** 習慣を付けましょう。無い名前を調べると、「**無い**」という答えもキャッシュされます（**ネガティブキャッシュ**。Route 53 の既定では最大 15 分）。そのあとでレコードを作っても、しばらく「無い」と返ってきます。

1 分ほど待ってから、EC2 の画面で調べます。

```bash
dig www.yamabiko.example.com
```

```text
;; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 12345
...
;; ANSWER SECTION:
www.yamabiko.example.com. 60  IN  A  10.20.5.123

;; SERVER: 10.20.0.2#53(10.20.0.2) (UDP)
```

| 場所 | 意味 |
|---|---|
| `status: NOERROR` | 名前が見つかった。`NXDOMAIN` なら「その名前は無い」 |
| `60` | **残りの TTL**（秒） |
| `A 10.20.5.123` | 答え |
| `SERVER` | 答えたリゾルバー。**VPC の CIDR の先頭 + 2** の `10.20.0.2` が、VPC に最初からある **Route 53 Resolver**（`169.254.169.253` でも届く） |

答えだけを見たいときは `+short` を付けます。名前で Web サーバーにもつながります。

```bash
dig +short www.yamabiko.example.com
curl -s http://www.yamabiko.example.com/ | grep h1
```

### 4-2. VPC の外から調べる

**自分の PC** で同じ名前を調べてみましょう。

```powershell
nslookup www.yamabiko.example.com
```

見つからない（`Non-existent domain` など）はずです。**関連付けた VPC の中からだけ** 引けることが確かめられました。

### 4-3. CNAME と TXT

同じように 2 つ作ります。

| レコード名 | レコードタイプ | 値 | TTL |
|---|---|---|---|
| `reserve` | CNAME | `www.yamabiko.example.com` | `300` |
| `info` | TXT | `"Yamabiko campsite (fictional)"` | `300` |

```bash
dig +noall +answer reserve.yamabiko.example.com
dig +short info.yamabiko.example.com TXT
```

```text
reserve.yamabiko.example.com. 300 IN CNAME www.yamabiko.example.com.
www.yamabiko.example.com.      60 IN A     10.20.5.123
"Yamabiko campsite (fictional)"
```

CNAME は「**別の名前を見てください**」という答えなので、`reserve` → `www` → IP アドレスの 2 段になっています。

### 4-4. 無い名前

```bash
dig nothing.yamabiko.example.com | grep status
```

`status: NXDOMAIN` になります。**プライベートホストゾーンに名前が無いと、インターネット側の DNS には聞きに行かず**、「無い」と答えます（既定の動き）。

## 5. TTL の実験

1. A レコード `ttl-test`、値 `10.20.9.1`、TTL `60` を作り、1 分ほど待ちます。
2. EC2 で、5 秒ごとに調べます。

   ```bash
   for i in $(seq 20); do date +%T; dig +noall +answer ttl-test.yamabiko.example.com; sleep 5; done
   ```

3. 動いている間に、コンソールで `ttl-test` を選び、**レコードを編集** で値を `10.20.9.2` に変えて保存します。

```text
11:00:00
ttl-test.yamabiko.example.com. 60 IN A 10.20.9.1
11:00:05
ttl-test.yamabiko.example.com. 55 IN A 10.20.9.1     ← TTL が減っていく（キャッシュの答え）
...
11:01:00
ttl-test.yamabiko.example.com. 60 IN A 10.20.9.2     ← 切れたら聞き直し、新しい答えになる
```

**レコードを変えても、覚えている間は古い答えが返る** ことが見えました。

> [!NOTE]
> リゾルバーの裏側には複数のサーバーがあるため、TTL の数字がきれいに減らず、行ったり来たりすることがあります。

## 6. ゾーンの頂点とエイリアス

`yamabiko.example.com` **そのもの**（`www` などが付かない名前）を **ゾーンの頂点**（zone apex）と呼びます。

![エイリアスレコードと CNAME](../images/alias-vs-cname.svg)

### 6-1. CNAME は作れない

1. **レコードを作成** で、レコード名を **空欄** のまま、タイプ **CNAME**、値 `www.yamabiko.example.com` を入れて作成してみます。
2. **エラー** になります。頂点には NS と SOA が必ずあり、DNS の決まりで **CNAME はほかのレコードと同じ名前に置けない** からです。

### 6-2. エイリアスなら作れる

1. レコード名は **空欄**、タイプは **A** にします。
2. **エイリアス**（Alias）のスイッチをオンにします。
3. **トラフィックのルーティング先** で **このホストゾーン内の別のレコードへのエイリアス**（Alias to another record in this hosted zone）を選び、`www.yamabiko.example.com` を選びます。
4. **レコードを作成** を押します。

```bash
dig +noall +answer yamabiko.example.com
```

```text
yamabiko.example.com. 60 IN A 10.20.5.123
```

`dig` には **ふつうの A レコード** に見えます。エイリアスは **Route 53 の中だけのしくみ** で、行き先を Route 53 が調べて、答えの IP アドレスを返しているからです。

| | CNAME | エイリアス |
|---|---|---|
| ゾーンの頂点 | ✕ | ○ |
| 行き先 | どんな名前でも | 決まった AWS のリソース（CloudFront・ALB・API Gateway・S3 の静的サイトなど）、同じゾーンのレコード |
| TTL | 自分で決める | 行き先のもの |
| 問い合わせの料金（公開ゾーン） | かかる | AWS のリソース宛てなら **無料** |
| ほかの DNS サービス | 使える | Route 53 の機能 |

> [!NOTE]
> **CloudFront へのエイリアスは、公開ホストゾーンでだけ** 使えます。B コースの 06 章で作ります。

---

## ✅ チェックリスト

- [ ] VPC の DNS 解決と DNS ホスト名が両方有効になっている
- [ ] EC2 のセキュリティグループに、インバウンドルールが 1 つもない
- [ ] `dig` で A・CNAME・TXT の答えを見た
- [ ] 自分の PC からは引けないことを確かめた
- [ ] TTL が切れるまで、古い答えが返ることを見た
- [ ] 頂点に CNAME は作れず、エイリアスは作れることを確かめた

## 💡 考えてみよう

- 公開の `www.example.com` を持つ会社が、社内用に `example.com` の **プライベートホストゾーン** を作り、`db` だけを登録しました。すると、VPC の中の EC2 から `www.example.com` が開けなくなりました。なぜでしょうか。
- データベースの接続先を、IP アドレスではなく `db.yamabiko.example.com` にしておくと、何がうれしいでしょうか。

<details>
<summary>解答例</summary>

- VPC の中では **プライベートホストゾーンが優先** され、そこに `www` が無いと **NXDOMAIN** になり、公開の DNS には聞きに行かないためです。対処は、① プライベート側にも `www` を登録する、② 社内用のゾーンを `internal.example.com` のような別の名前にする、③ Advanced 階層の **Public DNS fallback** を使う（追加料金・執筆時点）、などです。
- データベースを作り直して IP アドレスが変わっても、**レコードを 1 つ変えるだけ** で済み、アプリの設定を変えなくてよくなります。TTL を短くしておけば、切り替えも速くなります。

</details>

## 📝 SAA 試験のポイント

- プライベートホストゾーンには、VPC の **enableDnsSupport と enableDnsHostnames の両方** が必要。
- VPC の DNS は **CIDR の先頭 + 2**（`10.20.0.0/16` なら `10.20.0.2`）と `169.254.169.253`。
- 「`example.com`（頂点）を ALB や CloudFront に向けたい」→ **エイリアスレコード**。CNAME は不可。
- 公開と非公開で同じ名前を使い、答えを変えるのが **スプリットビュー DNS**。VPC の中ではプライベートが優先。
- 1 つのプライベートホストゾーンに **複数の VPC**（別のアカウントの VPC も）を関連付けられる。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 ルーティングポリシー →](04-routing-policies.md)

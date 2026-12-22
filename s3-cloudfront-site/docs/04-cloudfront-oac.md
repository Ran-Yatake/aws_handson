# 04 CloudFront + OAC で非公開のまま配信しよう

[← 03 S3 の基本と静的ウェブサイトホスティング](03-s3-website.md) ｜ [目次](../README.md) ｜ [次へ：05 キャッシュを体験しよう →](05-cache.md)

## この章のゴール

- CloudFront の **ディストリビューション・オリジン・ビヘイビア・エッジロケーション** を説明できる
- **OAC** でバケットを **非公開のまま** HTTPS で配信した
- バケットへの直接アクセスが **403** になることを確かめた
- **デフォルトルートオブジェクト** と **カスタムエラーページ（404）** を設定した
- OAC で「無いファイル」が **404 ではなく 403** になる理由を説明できる

---

## 1. CloudFront の用語

| 用語 | 意味 |
|---|---|
| **ディストリビューション**（distribution） | CloudFront の配信の設定のまとまり。作ると `dxxxxxxxxxxxx.cloudfront.net` というドメイン名がもらえる |
| **オリジン**（origin） | 本物のファイルがある場所。この教材では S3 バケット |
| **ビヘイビア**（behavior） | 「どのパスのリクエストを、どのオリジンへ、どんなキャッシュの設定で送るか」のルール。`/assets/*` のようなパスのパターンごとに作れる。最後に **デフォルト（`*`）** が使われる |
| **エッジロケーション** | 世界中にある配信の拠点。利用者に近いエッジが応答する。間に **リージョナルエッジキャッシュ** という大きなキャッシュもある |
| **OAC**（Origin Access Control） | CloudFront が S3 に **署名（SigV4）付き** でリクエストするしくみ。バケットポリシーで「この CloudFront からだけ」を許可する |

## 2. OAC のしくみ

![OAC（オリジンアクセスコントロール）のしくみ](../images/oac-flow.svg)

1. ブラウザが `https://dxxxx.cloudfront.net/gallery/index.html` を要求する
2. エッジにキャッシュがなければ、オリジン（S3）に取りに行く
3. **OAC** がリクエストに **署名** を付ける
4. S3 は、**バケットポリシー** に「サービス `cloudfront.amazonaws.com` から、**このディストリビューション**（`AWS:SourceArn`）の `s3:GetObject` を許可」とあるのを確かめて、ファイルを返す

バケットの BPA は **ON のまま** です。BPA が止めるのは「**だれでも（`*`）**」への公開で、「特定の AWS サービスの、特定のリソースからだけ」の許可は止めません。

> [!NOTE]
> **OAI**（Origin Access Identity：オリジンアクセスアイデンティティ）は、OAC の前に使われていた **旧方式** です。OAI は、**SSE-KMS で暗号化したオブジェクト** や、**すべてのリージョン**（2022 年 12 月以降に開始したリージョン）、PUT などの書き込みに対応していません。AWS は **OAC を推奨** していて、新しく作るなら OAC を使います。

## 3. ディストリビューションを作る

1. コンソールの検索で **CloudFront** を開き、**ディストリビューションを作成**（Create distribution）を選びます。
2. 画面の流れ（ウィザード）に沿って、次のように選びます。

| 画面・項目 | 値 |
|---|---|
| 料金プランを選ぶ画面（出た場合） | **従量課金**（Pay as you go）。定額のプラン（Free・Pro など）は 06 章で説明します |
| ディストリビューション名（Distribution name） | `hidamari-gallery` |
| ディストリビューションの種類 | **単一のウェブサイトまたはアプリ**（Single website or app） |
| ドメイン（Domain） | **何もしない**（独自ドメインは 09 章・任意） |
| オリジンの種類（Origin type） | **Amazon S3** |
| S3 オリジン（S3 origin） | **S3 を参照**（Browse S3）で、03 章のバケット `<バケット名>` を選ぶ。**`.s3-website-` を含むウェブサイトエンドポイントは選ばない** |
| 設定（Settings） | **推奨のオリジン設定を使用**（Use recommended origin settings） |
| セキュリティ保護（Enable security protections） | **セキュリティ保護を有効にしない**（Do not enable security protections） |

3. 確認の画面で内容を見て、**ディストリビューションを作成** を選びます。

> [!WARNING]
> **セキュリティ保護（AWS WAF）を有効にすると、従量課金では Web ACL とルールに月額の料金がかかります**。この教材では有効にしません。本番のサイトでは、WAF でよくある攻撃や大量のアクセスを防ぐことを検討します（09 章）。

> [!IMPORTANT]
> オリジンに **ウェブサイトエンドポイント**（`〜.s3-website-ap-northeast-1.amazonaws.com`）を選ぶと、それは「ふつうの Web サーバー（カスタムオリジン）」として扱われ、**OAC を使えません**（バケットを公開する必要があります）。必ず **バケットそのもの**（`<バケット名>.s3.ap-northeast-1.amazonaws.com`）を選びます。

「推奨のオリジン設定」を選ぶと、CloudFront が次のように設定してくれます（執筆時点）。

| 設定 | 値 |
|---|---|
| オリジンアクセス | **OAC を作り、バケットポリシーを自動で追加** |
| ビューワープロトコルポリシー | **Redirect HTTP to HTTPS**（HTTP は HTTPS へリダイレクト） |
| 許可する HTTP メソッド | `GET, HEAD` |
| キャッシュポリシー | **CachingOptimized**（AWS の管理ポリシー。既定の TTL 24 時間） |
| オブジェクトを自動的に圧縮 | はい |

4. ディストリビューションの画面の **最終変更日時**（Last modified）が **デプロイ中**（Deploying）から日時に変わるまで待ちます（**数分〜10 分程度**）。待つ間に、この章の「SAA 試験のポイント」を読んでおきましょう。
5. **一般**（General）タブの **ディストリビューションドメイン名**（`dxxxxxxxxxxxx.cloudfront.net`）と、**ディストリビューション ID**（`E` で始まる英数字）を控えます。以後、`<ドメイン名>` と `<ディストリビューション ID>` と書きます。

## 4. バケットポリシーを確かめる

S3 のコンソールで、バケットの **アクセス許可** → **バケットポリシー** を見ます。CloudFront が次のようなポリシーを追加しています。

```json
{
  "Version": "2008-10-17",
  "Id": "PolicyForCloudFrontPrivateContent",
  "Statement": [
    {
      "Sid": "AllowCloudFrontServicePrincipal",
      "Effect": "Allow",
      "Principal": { "Service": "cloudfront.amazonaws.com" },
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::<バケット名>/*",
      "Condition": {
        "ArnLike": {
          "AWS:SourceArn": "arn:aws:cloudfront::123456789012:distribution/E1ABCDEFGHIJKL"
        }
      }
    }
  ]
}
```

- `Principal` が `*` ではなく **CloudFront のサービス** になっている
- `Condition` で **自分のディストリビューションだけ** に絞っている（ほかの人の CloudFront からは読めない）

ことを確かめましょう。BPA は **4 つとも ON のまま** です。

> [!TIP]
> ポリシーが追加されていない場合（画面の流れが変わった、権限が足りなかったなど）は、CloudFront の **オリジン**（Origins）タブ → オリジンを選んで **編集** → **オリジンアクセス** の **ポリシーをコピー**（Copy policy）でポリシーをコピーし、S3 のバケットポリシーに貼り付けます。

## 5. 表示を確かめる

ブラウザで `https://<ドメイン名>/index.html` を開きます。ひだまり写真部のトップページが表示されれば成功です。アドレスバーには **鍵のマーク**（HTTPS）が付いています。

次に、**`http://<ドメイン名>/index.html`** を開くと、自動で **`https://`** に切り替わります（ビューワープロトコルポリシーのリダイレクト）。

**バケットへの直接アクセスも試します**。`https://<バケット名>.s3.ap-northeast-1.amazonaws.com/index.html` を開くと、**AccessDenied** です。**CloudFront を通したときだけ** 見られることが確かめられました。

**確認用（CLI）**：

```powershell
# PowerShell
curl.exe -I http://<ドメイン名>/index.html
curl.exe -I https://<ドメイン名>/index.html
curl.exe -I https://<バケット名>.s3.ap-northeast-1.amazonaws.com/index.html
```

```bash
# bash
curl -I http://<ドメイン名>/index.html
curl -I https://<ドメイン名>/index.html
curl -I https://<バケット名>.s3.ap-northeast-1.amazonaws.com/index.html
```

```text
HTTP/1.1 301 Moved Permanently            ← http は https へ
Location: https://dxxxxxxxxxxxx.cloudfront.net/index.html
...
HTTP/2 200                                ← CloudFront 経由は OK
content-type: text/html
x-cache: Miss from cloudfront
...
HTTP/1.1 403 Forbidden                    ← バケットへの直接アクセスは拒否
```

## 6. デフォルトルートオブジェクトを設定する

`https://<ドメイン名>/`（最後が `/` だけ）を開いてみましょう。**AccessDenied**（403）の XML が表示されます。CloudFront は `/` というキーを S3 に取りに行き、そんなオブジェクトはないからです。

1. CloudFront のディストリビューションの **一般** タブ → **設定**（Settings）の **編集** を選びます。
2. **デフォルトルートオブジェクト**（Default root object）に `index.html` と入力します（先頭に `/` を **付けない**）。
3. **変更を保存** を選び、**デプロイ中** が終わるまで待ちます。

もう一度 `https://<ドメイン名>/` を開くと、トップページが表示されます。

> [!IMPORTANT]
> デフォルトルートオブジェクトは **ルート（`/`）にだけ** 効きます。`https://<ドメイン名>/gallery/` は、まだ 403 のままです（**ウェブサイトエンドポイントとの違い**）。これは 06 章で **CloudFront Functions** を使って直します。今は、作品一覧は `/gallery/index.html` と書けば見られます。

## 7. カスタムエラーページ（404）を設定する

`https://<ドメイン名>/nothing.html` のような **無いページ** を開いてみましょう。**404 ではなく、403 の AccessDenied** が返ります。

これは、OAC に **`s3:ListBucket`（一覧を見る権限）を許可していない** ため、S3 が「そのファイルが **無い** のか、**見る権限がない** のか」を教えないようにしているからです（ある・なしの情報も秘密にする、安全側の動き）。

そこで、CloudFront の **カスタムエラーレスポンス** で、**403 も 404 も「404.html を、ステータス 404 で返す」** ようにします。

1. ディストリビューションの **エラーページ**（Error pages）タブ → **カスタムエラーレスポンスを作成**（Create custom error response）を選びます。
2. 次のように設定して **カスタムエラーレスポンスを作成** を選びます。

| 項目 | 値 |
|---|---|
| HTTP エラーコード（HTTP error code） | `403: Forbidden` |
| エラーキャッシュ最小 TTL（Error caching minimum TTL） | `10`（秒） |
| エラーレスポンスをカスタマイズ（Customize error response） | **はい**（Yes） |
| レスポンスページのパス（Response page path） | `/404.html` |
| HTTP レスポンスコード（HTTP Response code） | `404: Not Found` |

3. 同じように、**HTTP エラーコード `404: Not Found`** でも、`/404.html`・`404: Not Found`・TTL `10` のカスタムエラーレスポンスを作ります。
4. デプロイが終わったら、`https://<ドメイン名>/nothing.html` を開きます。ひだまり写真部の **「ページが見つかりません」** が表示されれば成功です。

```bash
curl -I https://<ドメイン名>/nothing.html
```

```text
HTTP/2 404
content-type: text/html
...
```

> [!TIP]
> **エラーキャッシュ最小 TTL** は、「エラーの応答を、エッジにどれだけ覚えておくか」です。既定は 10 秒です。長くすると、あとからファイルを置いても、しばらく 404 のままになります。逆に、0 にするとエラーのたびにオリジンへ問い合わせが行きます。

> [!NOTE]
> **シングルページアプリケーション（SPA）** では、どのパスでも `index.html` を返すために「403・404 → `/index.html`、ステータス 200」とすることがあります。ふつうの静的サイトでは、この教材のように **404 は 404 として返す** ほうが、検索エンジンや利用者にとって正しい動きです。

---

## ✅ チェックリスト

- [ ] `https://<ドメイン名>/` でトップページが表示される
- [ ] `http://` が `https://` にリダイレクトされる
- [ ] バケットへの直接アクセスが 403 になる
- [ ] バケットポリシーの `Principal` と `Condition` の意味を説明できる
- [ ] 無いページで、カスタムの 404 ページが **ステータス 404** で返る

## 💡 考えてみよう

- 「CloudFront を作ったのに、03 章のように BPA を外してバケットポリシーで `"Principal": "*"` を許可しておけば、OAC はいらないのでは？」と言われました。どう答えますか。
- バケットのポリシーに `s3:ListBucket` も許可すれば、無いファイルで 404 が返るようになります。そうしない理由は何でしょうか。

<details>
<summary>解答例</summary>

- バケットが公開されていると、利用者が **CloudFront を通らずに直接 S3 にアクセス** できてしまいます。すると、CloudFront に付けた **HTTPS の強制・WAF・地域の制限・署名付き URL・セキュリティヘッダー** などが **すべて素通り** になります。S3 への直接のリクエストが増えて、キャッシュの効果も下がります。「入り口は CloudFront だけ」にするために OAC を使います。
- `s3:ListBucket` を許可すると、CloudFront 経由で「どのキーが **ある** か」を推測されやすくなります（例：存在する・しないで応答が変わる）。権限は **必要最小限**（`s3:GetObject` だけ）にして、見た目の 404 は CloudFront のカスタムエラーレスポンスで作るほうが安全です。

</details>

## 📝 SAA 試験のポイント

- S3 オリジンへのアクセスを CloudFront だけに絞る → **OAC**（推奨）。OAI は旧方式で、**SSE-KMS** や新しいリージョンに対応しない。
- OAC は **S3 の REST エンドポイント**（バケット）に使う。**ウェブサイトエンドポイント** はカスタムオリジン扱いで OAC は使えない（その場合はカスタムヘッダー＋バケットポリシーの条件などで制限する）。
- **ビューワープロトコルポリシー**（Redirect HTTP to HTTPS / HTTPS only）で、利用者との通信を HTTPS に強制できる。
- **デフォルトルートオブジェクト** はルートだけ。サブディレクトリの `index.html` は関数（CloudFront Functions / Lambda@Edge）で補う。
- **カスタムエラーレスポンス** で、エラーのページ・ステータスコード・エラーをキャッシュする時間を指定できる。

[← 03 S3 の基本と静的ウェブサイトホスティング](03-s3-website.md) ｜ [目次](../README.md) ｜ [次へ：05 キャッシュを体験しよう →](05-cache.md)

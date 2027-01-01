# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 最初のスタック →](03-first-stack.md)

## この章のゴール

- **ルートユーザー** に **MFA** を設定し、ふだんの作業には使わないことにした
- 作業用のユーザーでサインインでき、使いすぎを防ぐ **予算アラート** がある
- **AWS CLI**・**Node.js**・**Python** が使え、`aws sts get-caller-identity` が動く
- 教材のフォルダで `npm install` を 1 回行い、`npx cdk --version` が動いた
- CDK のコードを読むための **TypeScript の書き方** を、ひととおり見た

---

> [!NOTE]
> すでに姉妹教材（入門編）で 1〜4 を済ませている人は、**5 から** 始めれば OK です。くわしい画面の手順は、入門編「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/02-setup.md)」の 02 章にもあります。

## 1. 必要なもの

| もの | 説明 |
|---|---|
| AWS アカウント | **自分専用の学習用アカウント**（講師の指示に従う） |
| ブラウザ | Chrome・Edge・Firefox・Safari の新しいもの |
| スマートフォン | MFA のアプリ（認証アプリ）を入れる。パスキーやセキュリティキーでも可 |
| **AWS CLI v2** | 認証と確認に使う |
| **Node.js 22 以上** | CDK を動かす（執筆時点のおすすめは 24 の LTS 版） |
| **Python 3.11 以上** | `tools/` のスクリプトに使う |
| **コードを書くエディター** | **Visual Studio Code**（VS Code）がおすすめ。間違いに赤い線を引いてくれます |

> [!NOTE]
> **コンソールの画面は、ときどき変わります**。この教材のボタン名・メニュー名は **執筆時点の日本語の表示** です。名前や位置が少し違っていても、近い名前のものを探してください。

## 2. ルートユーザーを守る（MFA）

AWS アカウントを作ったときのメールアドレスとパスワードでサインインするユーザーを **ルートユーザー** と呼びます。**何でもできる** ので、盗まれると取り返しがつきません。

1. ルートユーザーでサインインし、右上のアカウント名 → **セキュリティ認証情報** を開きます。
2. **多要素認証 (MFA)** の **MFA デバイスの割り当て** を押します。
3. デバイスの名前（例：`root-phone`）を入れ、**認証アプリケーション** などを選び、画面の指示に従って登録します。
4. ルートユーザーの **アクセスキーは作りません**（あれば削除します）。

> [!CAUTION]
> ここから先の作業は、**ルートユーザーではなく、次の 3 で用意する作業用のユーザー** で行います。

## 3. 作業用のユーザーを用意する

講師の指示に従って、次のどちらかを用意してください。

- **A. IAM Identity Center のユーザー（おすすめ）**：**IAM Identity Center** を有効にし、ユーザーを追加 → **許可セット** で **AdministratorAccess** を作成 → 自分のアカウントにユーザーと許可セットを割り当て → 招待メールからパスワードと MFA を設定し、**AWS アクセスポータル** からサインインします。
- **B. IAM ユーザー**：**IAM** → **ユーザー** → **ユーザーの作成** で、コンソールへのアクセスを付けて作り、**AdministratorAccess** を直接アタッチします。作ったユーザーでサインインし直し、MFA を設定します。

> [!WARNING]
> **AdministratorAccess** は「ほぼ何でもできる」権限で、**学習用の簡略化** です。CDK は S3・IAM・Lambda など、いろいろなものを作るので、練習では広い権限を使います。本番では、人には「CDK が用意したロールを引き受ける」権限だけを渡し、CloudFormation が使うロールの権限も絞ります（03 章の bootstrap の節で説明します）。権限の設計は、入門編「[IAM で安全な権限設計を学ぼう](../../iam-basics/README.md)」でくわしく扱います。

## 4. 予算アラートを設定する（必須）

1. コンソールの検索欄で `Billing` と入力し、**Billing and Cost Management** を開きます。
2. 左のメニューの **予算** → **予算を作成** を押します。
3. **テンプレートを使用 (シンプル)** → **月次コスト予算** を選びます。
4. 予算名（例：`study-monthly`）、予算額に **5**（USD）などの小さな金額、**E メールの受信者** に自分のメールアドレスを入れて、**予算を作成** を押します。

> [!NOTE]
> 予算アラートは、使いすぎを **知らせる** しくみです。超えても、リソースは自動では止まりません。無料利用枠のしくみは変わることがあるので、[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。

## 5. AWS CLI とリージョン

[AWS CLI のインストール](https://docs.aws.amazon.com/ja_jp/cli/latest/userguide/getting-started-install.html) の手順で **AWS CLI v2** を入れ、講師の指示に従って認証情報を設定します。

- **IAM Identity Center を使う場合**：`aws configure sso`
- **コンソールのサインイン情報を使う場合**：`aws login`（AWS CLI 2.32.0 以上。`aws --version` で確かめます）

> [!TIP]
> `aws configure sso` で **プロファイル名** を付けた人は、**次のコマンドの前に**、使うプロファイルを指定します。ターミナルを開くたびに必要です（例：`study` という名前のとき）。
>
> - PowerShell：`$env:AWS_PROFILE = "study"`
> - Mac / Linux：`export AWS_PROFILE=study`

設定できたら、次のコマンドで確認します（PowerShell・bash 共通）。

```bash
aws sts get-caller-identity
aws configure set region ap-northeast-1
```

`Account`（12 桁のアカウント ID）と `Arn` が表示されれば OK です。`Arn` が `...:root` で終わっていたら、**ルートユーザー** です。作業用のユーザーに切り替えてください。

> [!IMPORTANT]
> この教材では、**アクセスキー（長期の認証情報）を作らずに進められます**。上の 2 つの方法は、どちらも **期限つきの一時的な認証情報** を使います。期限が切れたら、もう一度サインインしてください。CDK も、同じ認証情報を使います。

コンソールの右上のリージョンも、**アジアパシフィック (東京) ap-northeast-1** にしておきます。

## 6. Node.js と CDK の準備

[Node.js の公式サイト](https://nodejs.org/) から **LTS** 版を入れ、バージョンを確かめます。

```bash
node --version
```

`v22` 以上なら OK です。

> [!NOTE]
> CDK は、サポートが終わった古い Node.js では動かなくなったり、警告が出たりします。Node.js 20 は、2026 年に CDK のサポートの対象から外れました。

次に、教材の **いちばん上のフォルダ**（`package.json` のあるところ）で、必要な道具を入れます。

```bash
cd cdk-basics
npm install
npx cdk --version
```

| コマンド | 意味 |
|---|---|
| `npm install` | `package.json` に書いてある道具を、`node_modules/` に入れる。**1 回だけ** |
| `npx 〇〇` | そのフォルダ（または上のフォルダ）の `node_modules/` に入れた道具を使う |

`npx cdk --version` で、`2.` から始まる番号が出れば OK です。

> [!NOTE]
> **ふつうの CDK のプロジェクトとの違い**：`npx cdk init app --language typescript` で新しく作ると、`package.json` と `cdk.json` は **同じフォルダ** に入ります。この教材では、`work/`・`steps/`・`infra/`・`labs/` が同じ道具を使い回せるように、`package.json` を 1 つ上に置いています。どのフォルダからでも、`npx cdk` は上のフォルダの道具を見つけてくれます。

> [!NOTE]
> `npm warn deprecated …` や、`install scripts` についての `npm warn` が出ることがあります。教材の実習には影響しません。CDK のコマンドの最後に、`N feature flags are not configured. …` と出るのも、お知らせです（03 章で説明します）。

## 7. Python の仮想環境

本のデータを入れるスクリプトと、消し残りを調べるスクリプトに使います。**教材のいちばん上のフォルダ** で行います。

```bash
python -m venv .venv
```

仮想環境を **有効化** します。

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Mac / Linux**

```bash
source .venv/bin/activate
```

プロンプトの先頭に `(.venv)` と出たら、パッケージを入れて、動くことを確かめます。

```bash
pip install -r tools/requirements.txt
python tools/books.py --help
```

> [!NOTE]
> `tools/requirements.txt` の `boto3[crt]` は、`boto3`（Python から AWS を使う道具）に、`aws login` の認証情報を読むための部品（CRT）を足したものです。`[crt]` がないと、`aws login` を使う人のスクリプトは `MissingDependencyException` で止まります。

> [!TIP]
> PowerShell で「スクリプトの実行が無効」と出る場合は、`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` を実行してから、もう一度有効化してください。

## 8. TypeScript の読み方（必要なところだけ）

**TypeScript**（タイプスクリプト）は、JavaScript に **型**（値の種類の約束）を足した言語です。CDK のコードを読むのに必要な書き方は、多くありません。`samples/ts-basics.ts` に集めたので、まず動かしてみましょう。AWS にはつながりません。

```bash
npx ts-node samples/ts-basics.ts
```

```text
みかづき書店 には本が 6 冊あります
科学 20
moon-cafe 月の裏側の喫茶店（1650 円）おすすめの言葉は準備中
star-map はじめての星図（1980 円）夏の夜に
データも消す
infra
```

エディターでファイルを開き、下の表と見比べながら読んでください。

```typescript
// ① import：ほかのファイルやライブラリの道具を、名前を付けて使えるようにする
import * as path from 'path';

// ② const：名前を付ける。後から別のものに付け替えることはできない
const storeName = 'みかづき書店';
const bookCount = 6;

// ③ テンプレート文字列：` で囲むと、${ } の中に値を入れられる
console.log(`${storeName} には本が ${bookCount} 冊あります`);

// ④ オブジェクト：名前と値の組を { } でまとめたもの。CDK の設定は、ほとんどこの形
const shelf = { genre: '科学', maxBooks: 20 };
console.log(shelf.genre, shelf.maxBooks);

// ⑤ interface：オブジェクトの形（どんな名前の、どんな型の値が入るか）の約束
interface BookProps {
  readonly title: string; // readonly：後から書き換えられない
  readonly price: number;
  readonly comment?: string; // ?：なくてもよい
}

// ⑥ class：もの（部品）の設計図
class Item {
  constructor(public readonly id: string) {}
}

// ⑦ extends：ほかの設計図をもとにして、付け足す
class Book extends Item {
  public readonly label: string;

  // ⑧ constructor：new されたときに 1 回だけ動く
  constructor(id: string, props: BookProps) {
    super(id); // ⑨ super：もとの設計図の constructor を先に動かす
    // ⑩ ??：左が「ない」ときだけ、右を使う（省略されたときの既定の値）
    const comment = props.comment ?? 'おすすめの言葉は準備中';
    this.label = `${props.title}（${props.price} 円）${comment}`; // ⑪ this：この部品自身
  }
}

// ⑫ new：設計図から、実物を 1 つ作る
const moon = new Book('moon-cafe', { title: '月の裏側の喫茶店', price: 1650 });
const star = new Book('star-map', { title: 'はじめての星図', price: 1980, comment: '夏の夜に' });

// ⑬ for … of：並んでいるものを、1 つずつ取り出す
for (const book of [moon, star]) {
  console.log(book.id, book.label);
}

// ⑭ 条件 ? A : B ：条件が正しければ A、そうでなければ B
const isProd = false;
console.log(isProd ? 'データを残す' : 'データも消す');

// ⑮ path.join と __dirname：このファイルのある場所をもとにして、ほかの場所を表す
console.log(path.basename(path.join(__dirname, '../infra')));
```

| 番号 | 書き方 | CDK での使われ方 |
|---|---|---|
| ① | `import * as s3 from 'aws-cdk-lib/aws-s3'` | 「S3 の部品の箱」を、`s3` という名前で使う。`s3.Bucket` は「その箱の中の Bucket」 |
| ② | `const covers = …` | 作った部品に名前を付け、後で使う |
| ③ | `` `${project}-api` `` | 名前を組み立てる |
| ④ | `{ memorySize: 256, … }` | 部品の設定。**CDK の設定は、ほとんどこの形** |
| ⑤ | `interface 〇〇Props { … }` | 「この部品には、こういう設定を渡してください」という約束 |
| ⑥⑦ | `class BooksStack extends cdk.Stack` | 「CDK の Stack をもとにして、自分の Stack を作る」 |
| ⑧ | `constructor(scope, id, props)` | 部品が作られるときに動くところ。**リソースは、ここに書く** |
| ⑨ | `super(scope, id, props)` | もとの Stack の準備を先にする。決まり文句 |
| ⑩ | `props.memorySize ?? 256` | 省略されたときの既定の値 |
| ⑪ | `this` | この部品自身。`new s3.Bucket(this, …)` は「この Stack につなぐ」 |
| ⑫ | `new s3.Bucket(…)` | 部品を 1 つ作る |
| ⑬ | `for (const x of […])` | 同じような部品を、いくつも作る |
| ⑭ | `条件 ? A : B` | 本番なら A、開発なら B |
| ⑮ | `path.join(__dirname, '…')` | Lambda のコードなどの場所を表す |

### 型があると、何がうれしいか

⑫ の `price: 1650` を、`price: '1650'`（文字）に変えて保存してみましょう。VS Code なら、赤い線が出ます。実行すると、次のようなエラーになります。

```text
error TS2322: Type 'string' is not assignable to type 'number'.
```

「`number`（数）のところに、`string`（文字）が入っています」という意味です。**AWS に送る前に、手元で間違いに気づける** のが、型の良さです。確かめたら、`1650` に戻してください。

> [!TIP]
> VS Code では、`s3.` まで打つと候補が出ます。部品の名前にマウスを乗せると説明が出て、**F12** で定義に飛べます。CDK の設定は数が多いので、覚えるより、この機能で調べるのがおすすめです。

---

## ✅ チェックリスト

- [ ] ルートユーザーと作業用のユーザーに、MFA を設定した
- [ ] 予算アラート（月 5 USD など）を作った
- [ ] `aws sts get-caller-identity` で、作業用のユーザーが表示された
- [ ] `npx cdk --version` と `python tools/books.py --help` が動いた
- [ ] `samples/ts-basics.ts` を動かし、型の間違いのエラーを見て、元に戻した

## 💡 考えてみよう

- `interface` に `readonly comment?: string;` と書いてあります。`?` がなかったら、⑫ の `moon` の行はどうなるでしょうか。
- CDK のコードの中に、AWS のアクセスキーを書く場所はありません。CDK は、どうやって「だれとして」AWS に接続するのでしょうか。

<details>
<summary>解答例</summary>

- `moon` には `comment` を渡していないので、「`comment` が足りません」という型のエラーになります。`?` は「なくてもよい」という印です。
- AWS CLI と同じ認証情報（`aws configure sso` や `aws login` で得た、一時的なもの）を使います。コードに認証情報を書くと、ファイルを人に渡したり、公開したりしたときに漏れてしまいます。

</details>

## 📝 SAA 試験のポイント

- **ルートユーザー** は日常の作業に使わない。**MFA を設定** し、**アクセスキーは作らない**。
- 人のサインインは **IAM Identity Center**（一時的な認証情報）が推奨。プログラムには **IAM ロール** で権限を渡す。
- 権限は **最小権限の原則**。AdministratorAccess は学習用の簡略化。
- **AWS Budgets** は予算を超えそうなときに通知する。

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 最初のスタック →](03-first-stack.md)

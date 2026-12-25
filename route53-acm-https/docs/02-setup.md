# 02 事前準備

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 プライベートホストゾーン →](03-private-zone.md)

## この章のゴール

- **ルートユーザー** に **MFA** を設定し、ふだんの作業には使わないことにした
- 作業用のユーザーでサインインでき、**予算アラート** がある
- コンソールのリージョンを **東京** にした
- **CloudShell** で AWS CLI が動くことを確かめた

---

> [!NOTE]
> ほかの入門編で 1〜3 を済ませている人は、**4 から** 始めてください。くわしい画面の手順は、「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/02-setup.md)」の 02 章にあります。

## 1. ルートユーザーを守る

1. ルートユーザーでサインインし、右上のアカウント名 → **セキュリティ認証情報**（Security credentials）を開きます。
2. **多要素認証 (MFA)** → **MFA デバイスの割り当て**（Assign MFA device）で、認証アプリなどを登録します。
3. ルートユーザーの **アクセスキーは作りません**（あれば削除します）。

> [!CAUTION]
> ここから先は、**ルートユーザーではなく、次の 2 の作業用のユーザー** で行います。

## 2. 作業用のユーザーを用意する

講師の指示に従って、どちらかを用意します。

- **A. IAM Identity Center のユーザー（おすすめ）**：有効化 → ユーザーを追加 → 許可セット（**AdministratorAccess**）を作成 → アカウントに割り当て → **AWS アクセスポータル** からサインイン
- **B. IAM ユーザー**：コンソールへのアクセスを付けて作り、**AdministratorAccess** を付ける。MFA も設定する

> [!WARNING]
> **AdministratorAccess** は学習用の簡略化です。DNS は、書き換えられるとサイトもメールも乗っ取られる重要な場所です。本番では、ホストゾーンを変更できる人を **最小限** にします。権限の設計は「[IAM で安全な権限設計を学ぼう](../../iam-basics/README.md)」で学べます。

## 3. 予算アラートを設定する（必須）

1. **Billing and Cost Management** → **予算**（Budgets）→ **予算を作成** を開きます。
2. **テンプレートを使用** → **月次コスト予算**（Monthly cost budget）を選びます。
3. 予算額に **5**（USD）などの小さな金額、**E メールの受信者** に自分のアドレスを入れて作成します。

> [!NOTE]
> 無料利用枠は、2025 年 7 月から「無料プラン」と「有料プラン」のしくみに変わっています（執筆時点）。**ホストゾーンの月額には、決まった無料枠が公式の料金ページに見当たりません**。自分のアカウントの状態は、請求の画面と [AWS 無料利用枠](https://aws.amazon.com/free/) で確認してください。

## 4. コンソールとリージョン

- 右上の歯車（**設定**）から、言語を **日本語** にできます。この教材は日本語の表示で書き、英語の表示を括弧で併記します。
- 右上のリージョンを **アジアパシフィック (東京) ap-northeast-1** にします。
- **Route 53 と CloudFront はグローバル** なサービスなので、開くとリージョンの表示が **グローバル** に変わります。EC2 や CloudWatch に戻ったときは、**東京になっているか** を毎回確かめてください。

> [!NOTE]
> コンソールの画面は、**ときどき変わります**。ボタンや項目の名前が少し違うときは、近い名前のものを探してください。

## 5. CloudShell を開いてみる

この教材の確認用のコマンドは、ブラウザで使える **AWS CloudShell** で動きます。

1. コンソールの上のバーの **CloudShell**（`>_` のアイコン）を押します。
2. 次のコマンドを入力します。

```bash
aws sts get-caller-identity --query Arn
aws route53 list-hosted-zones --query 'HostedZones[].Name'
```

1 つ目で自分のユーザーの ARN（最後が `:root` でないこと）、2 つ目で今あるホストゾーンの一覧（なければ `[]`）が表示されれば OK です。

> [!TIP]
> 自分の PC で AWS CLI を使う人は、`aws configure sso` または `aws login` でサインインします。**アクセスキーは作らなくて構いません**。この教材の AWS CLI のコマンドは、PowerShell でもそのまま動きます。

## 6. 使うものの準備

| もの | 使う章 | 準備 |
|---|---|---|
| ブラウザ | 全部 | Chrome・Edge・Firefox・Safari の新しいもの |
| `dig` コマンド | 03・04 | **EC2 の中のもの** を使う。PC に入れる必要はない |
| Python 3.11 以上 | 06・08 | `tools/` のスクリプト用。CloudShell でも動く |
| Node.js 22 以上 | 07 | CDK 用。07 章の直前で構わない |
| 自分のドメイン | 05・06 | **B コースだけ** |

自分の PC で Python のスクリプトを使う人は、仮想環境を作っておきます。

```powershell
# Windows (PowerShell)
cd route53-acm-https/tools
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

```bash
# Mac / Linux
cd route53-acm-https/tools
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

| スクリプト | 何に使うか | どこで動かすか |
|---|---|---|
| `dig_count.sh` | 同じ名前を何度も調べて、答えを数える（04 章） | VPC の中の EC2 |
| `check_https.py` | リダイレクト・証明書・HTTPS を外から調べる（06 章） | PC または CloudShell |
| `leftovers.py` | 消し残りを調べる。読むだけ（08 章） | PC または CloudShell |

---

## ✅ チェックリスト

- [ ] ルートユーザーに MFA を設定した
- [ ] 作業用のユーザーでサインインした
- [ ] 予算アラートを作った
- [ ] CloudShell で `aws route53 list-hosted-zones` が動いた

## 💡 考えてみよう

- DNS の設定を変えられる権限を盗まれると、どんな被害が考えられるでしょうか。

<details>
<summary>解答例</summary>

- サイトの名前を **偽サイトに向けられる**、メールの届け先（MX）を変えられて **パスワード再設定のメールを盗まれる**、さらに DNS 検証で **正規の証明書まで発行されて** しまい、偽サイトに鍵のマークが付くことも考えられます。だから、ホストゾーンの変更の権限は絞り、CloudTrail で記録し、ルートユーザーと管理者には MFA を付けます。

</details>

## 📝 SAA 試験のポイント

- ルートユーザーは日常の作業に使わない。**MFA を設定** し、アクセスキーは作らない。
- Route 53・CloudFront・IAM は **グローバル**。ACM・ALB・EC2・CloudWatch アラームは **リージョン** ごと。
- **AWS Budgets** は通知のしくみ。リソースは自動では止まらない（予算アクションで一部の制御は可能）。

[← 01 全体像](01-overview.md) ｜ [目次](../README.md) ｜ [次へ：03 プライベートホストゾーン →](03-private-zone.md)

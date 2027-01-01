# 悪い例と、直した例

06 章で使う **読み物** です。このフォルダは `.github/workflows/` ではないので、GitHub に置いても動きません。

| ファイル | 何の例か |
|---|---|
| `bad-1-deploy.yml` | 長く使える鍵・固定していないアクション・広い権限 |
| `bad-2-title.yml` | プルリクエストの題名を、スクリプトに直接うめこむ |
| `bad-3-target.yml` | `pull_request_target` で、外の人のコードを動かす |
| `fixed-2-title.yml` | `bad-2` を直したもの |
| `fixed-3-target.yml` | `bad-3` を直したもの |
| `injection-demo.sh` | 題名の文字が命令に変わる様子を、手元で試すスクリプト |

> [!WARNING]
> `bad-` のファイルを `.github/workflows/` にコピーしないでください。

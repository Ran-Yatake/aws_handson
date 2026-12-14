# 08 後片付け（必ず実施）

[← 07 異常を見つける](07-detect.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- 課金が続くリソースを、**正しい順番で** すべて削除できる
- `cdk destroy` で消えるもの・消えないものを区別できる
- 削除できたことを、コマンドとコンソールで確認できる

> [!CAUTION]
> この章を飛ばすと、**シミュレーターや SageMaker のエンドポイント、SiteWise に貯めたデータの料金がかかり続けます**。実習が終わったら、その日のうちに必ず実施してください。

---

## 1. 削除の順番

![後片付けの順番](../images/cleanup.svg)

この教材のリソースは、**作り方によって消し方が違います**。

| 作り方 | リソース | 消し方 |
|---|---|---|
| 手元で動かしたもの | シミュレーター・3D ビュー | `Ctrl + C`・タブを閉じる |
| Python スクリプト（06 章） | SageMaker の **エンドポイント・エンドポイント設定・モデル** | `tools/delete_ml_resources.py` |
| Python スクリプト（04 章） | IoT の **証明書** | `device/unregister_device.py` |
| CDK（03 章） | それ以外のほぼすべて | `npx cdk destroy` |
| 自動で作られたもの | ログ・SiteWise のデータストリームなど | コンソールやコマンドで確認して削除 |

**上から順番に** 進めます。特に、証明書は `cdk destroy` の **前** に削除してください。証明書がモノやポリシーにつながったままだと、`cdk destroy` が失敗します。

## 2. シミュレーターと 3D ビューを止める

1. シミュレーターのターミナルで `Ctrl + C` を押します。`切断しました` と表示されれば OK です。
2. ブラウザの 3D ビューのタブを閉じます（開いたままだと、5 秒ごとに API が呼ばれ続けます）。

> [!IMPORTANT]
> データを送るのを止めた時点で、IoT Core・SiteWise への書き込み・Lambda・SageMaker の推論の料金は、ほぼ止まります。**この先の作業の途中で時間切れになっても、ここまでは必ずやってください。**

## 3. SageMaker のリソースを削除する

仮想環境を有効化したターミナルで、`tools` フォルダに移動して実行します。

```bash
cd tools
python delete_ml_resources.py
```

```text
1/3 エンドポイント factory-twin-rcf を削除しています...
    削除しました
2/3 エンドポイント設定を削除しています...
    factory-twin-rcf-config-20261208-141201
3/3 モデルを削除しています...
    factory-twin-rcf-model-20261208-141201

SageMaker の後片付けが完了しました。
学習中のジョブが残っていないかは、次のコマンドで確認できます:
  aws sagemaker list-training-jobs --name-contains factory-twin-rcf --status-equals InProgress
```

最後に表示されたコマンドを実行して、`TrainingJobSummaries` が空 (`[]`) なら OK です。

> [!NOTE]
> **学習ジョブの記録** は、AWS の仕様で削除できません。記録が残っていても **料金はかかりません**。学習済みモデルのファイル (`model.tar.gz`) は S3 バケットにあるので、次の `cdk destroy` でバケットごと消えます。

> [!WARNING]
> 09 章の発展課題で **インスタンス型のエンドポイント** を作った場合、それは **1 時間ごとに課金** されます。`aws sagemaker list-endpoints` で、`factory-twin` 以外の名前のエンドポイントも残っていないか確認し、残っていれば `aws sagemaker delete-endpoint --endpoint-name <名前>` で削除してください。

## 4. IoT の証明書を削除する

`device` フォルダに移動して実行します。

```bash
cd ../device
python unregister_device.py
```

```text
1/4 モノから証明書を外しています...
2/4 ポリシーを証明書から外しています...
3/4 証明書を無効化して削除しています...
4/4 ローカルの証明書ファイルを削除しています...
削除が完了しました。次は infra フォルダで `npx cdk destroy` を実行してください。
```

手元の `device/certs/factory-twin-gateway/` と `device/config.factory-twin-gateway.json` も削除されます。

## 5. cdk destroy

```bash
cd ../infra
npx cdk destroy
```

`Are you sure you want to delete: FactoryTwinStack (y/n)?` と聞かれたら `y` を入力します。SiteWise のアセットの削除に時間がかかるため、10〜20 分ほどかかります。

これで、次のリソースが削除されます。

| リソース | 補足 |
|---|---|
| SiteWise のアセットモデル（2 つ）・アセット（4 つ） | アセットを消すと、**アセットに結び付いたデータ（データストリーム）も一緒に削除** されます |
| IoT のモノ・ポリシー・ルール | ルールが先に消えるように順番を指定しています |
| Lambda（scorer / api）と、そのロググループ | `/aws/lambda/factory-twin-*` |
| IoT ルールのエラーログ | `/factory-twin/iot-rule-errors` |
| API Gateway (HTTP API) | 3D ビューの API は使えなくなります |
| S3 バケット | 学習データ・学習済みモデルごと削除 |
| SNS トピックとメールの購読・CloudWatch アラーム | 通知は届かなくなります |
| SageMaker 用の IAM ロール | |

> [!NOTE]
> SiteWise のアセットの削除には時間がかかります。`cdk destroy` が長く止まっているように見えても、そのまま待ってください。

## 6. cdk destroy で消えないものを確認する

### SiteWise のデータストリーム

アセットに結び付いていなかったデータ（たとえば、削除の途中に届いたデータや、エイリアスを打ち間違えて書き込んだデータ）は、**アセットを消しても残り、保存料金がかかります**。

```bash
aws iotsitewise list-time-series --alias-prefix /factory-twin/
```

`TimeSeriesSummaries` が空 (`[]`) なら OK です。残っていたら、表示された `alias` を指定して 1 つずつ削除します。

```bash
aws iotsitewise delete-time-series --alias /factory-twin/line-a/press-01/vibration
```

> [!TIP]
> Git Bash では、`/factory-twin/...` のような `/` で始まる引数が、Windows のパスに書き換えられてしまうことがあります。エラーになる場合は、コマンドの前に `MSYS_NO_PATHCONV=1` を付けて実行してください（例：`MSYS_NO_PATHCONV=1 aws iotsitewise list-time-series --alias-prefix /factory-twin/`）。

### CDK や SageMaker が自動で作ったロググループ

次のロググループは、CDK の管理外で自動的に作られるので、`cdk destroy` では消えません。保存量はわずかですが、気になる場合は CloudWatch のコンソール（**ロググループ**）で検索して削除します。

| ロググループ | 作ったもの |
|---|---|
| `/aws/sagemaker/TrainingJobs` | 学習ジョブ |
| `/aws/sagemaker/Endpoints/factory-twin-rcf` | サーバーレス推論のエンドポイント |
| `/aws/lambda/FactoryTwinStack-CustomS3AutoDeleteObje…` | S3 バケットを中身ごと消すための、CDK が作る Lambda |

```bash
aws logs delete-log-group --log-group-name /aws/sagemaker/Endpoints/factory-twin-rcf
```

> [!NOTE]
> `/aws/sagemaker/TrainingJobs` は、同じアカウントのほかの学習ジョブのログも入る共有のロググループです。ほかに SageMaker を使っている場合は、消さずに残してください。

### そのほか

| もの | 扱い |
|---|---|
| CloudWatch のカスタムメトリクス `FactoryTwin` | 削除の操作はできませんが、新しいデータが届かなければ一定期間（最大 15 か月）で自動的に消えます。保存の料金はかかりません |
| CDK のブートストラップ (`CDKToolkit` スタック) | ほかの CDK 教材でも使うので、残しておいて構いません。中の S3 バケットに少し保存料金がかかります |
| SNS のメール | 購読はスタックと一緒に削除されます。以降、通知は届きません |

## 7. コンソールで最終確認する

東京リージョンになっていることを確認してから、次の画面を見て回ります。

| コンソール | 確認する画面 | 期待する状態 |
|---|---|---|
| CloudFormation | スタック | `FactoryTwinStack` がない |
| Amazon SageMaker AI | 推論 → エンドポイント | `factory-twin-rcf` がない |
| Amazon SageMaker AI | トレーニング → トレーニングジョブ | 状態が「進行中」のジョブがない |
| IoT SiteWise | アセット・モデル | `factory-twin-*`・`line-a` がない |
| IoT Core | 管理 → すべてのデバイス → モノ／セキュリティ → 証明書 | `factory-twin-gateway` と、その証明書がない |
| S3 | バケット | `factorytwinstack-mlbucket…` がない |

最後に、**数日後に [請求とコスト管理] の画面** を開き、`IoT SiteWise`・`SageMaker` などの料金が増え続けていないことを確認しましょう。

## 8. 手元のファイルを片付ける（任意）

次のフォルダは、教材フォルダの中にできた作業用のファイルです。不要なら、エクスプローラーで削除して構いません（Git の管理対象外です）。

| フォルダ | 中身 |
|---|---|
| `.venv/` | Python の仮想環境 |
| `tools/data/` | 学習データ・評価データ (CSV) |
| `infra/node_modules/`・`infra/cdk.out/` | CDK の依存パッケージ・合成したテンプレート |

## 9. うまく削除できないとき

| 症状 | 原因 | 対処 |
|---|---|---|
| `cdk destroy` が `DELETE_FAILED`（モノやポリシー） | 証明書がまだつながっている | `python unregister_device.py` を実行してから、もう一度 `npx cdk destroy` |
| `unregister_device.py` が「config… が見つかりません」 | すでに削除済み、または別の PC で登録した | IoT Core のコンソール → **セキュリティ → 証明書** で、`factory-twin-gateway` につながった証明書を「無効化」→「削除」 |
| `delete_ml_resources.py` が「ありませんでした」 | すでに削除済み | 問題ありません |
| `cdk destroy` が SiteWise のアセットで失敗する | アセットの削除に時間がかかってタイムアウトした | 数分待ってから、もう一度 `npx cdk destroy` |
| `ExpiredToken` などの認証エラー | 認証情報の期限切れ | 02 章の 3. の手順で認証し直してから、もう一度実行 |
| `cdk destroy` が S3 バケットで失敗する | 手動でファイルを追加して、削除の途中でエラーになった | S3 のコンソールでバケットを空にしてから、もう一度 `npx cdk destroy` |

---

## ✅ チェックリスト

- [ ] シミュレーターを止め、3D ビューのタブを閉じた
- [ ] `delete_ml_resources.py` で SageMaker のエンドポイント・設定・モデルを削除した
- [ ] 学習中のジョブが残っていないことを確認した
- [ ] `unregister_device.py` で証明書を削除した
- [ ] `npx cdk destroy` が完了した
- [ ] `list-time-series --alias-prefix /factory-twin/` が空だった
- [ ] コンソールで、7. の表の画面をすべて確認した
- [ ] 数日後に請求の画面を確認する予定を立てた

## 💡 考えてみよう

- この教材では、SageMaker のエンドポイントを CDK ではなく Python スクリプトで作りました。そのために、後片付けで気をつけることが増えました。エンドポイントも CDK で作るとしたら、どんな良いこと・困ったことがあるでしょうか？
- 本物の工場で「設備を廃棄したので、SiteWise のアセットを削除したい」となったとき、アセットを消す前に考えておくべきことは何でしょうか？

<details>
<summary>解答例</summary>

- 良いこと：`cdk destroy` だけで消えるので、消し忘れが減ります。どのモデルを使っているかがコードに残ります。困ったこと：モデルは「学習が終わってから」でないと作れないので、`cdk deploy` を 2 回に分ける（学習の前と後）などの工夫が必要になります。モデルを学習し直すたびに CDK のデプロイが必要になります。実務では、「インフラは CDK、モデルの学習と公開は ML 用のパイプライン（SageMaker Pipelines など）」と分けることもよくあります。
- アセットを消すと、結び付いたデータも消えます。品質の記録や、故障の分析、法令で決められた保存期間のために、過去のデータが必要かもしれません。削除する前に、データを読み出して S3 などに保存しておく（SiteWise のコールド層ストレージ（S3）にデータを置く設定を使う、など）ことを検討します。

</details>

[← 07 異常を見つける](07-detect.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

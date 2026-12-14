"""戻したデータが「正しい状態（ベースライン）」と同じかを確かめる。

    python verify.py table                                   # 本番のテーブル（東京）をベースラインと比べる
    python verify.py table --name backup-dr-drill-reservations-restored-1215-103000
    python verify.py table --name backup-dr-drill-reservations-dr --region osaka
    python verify.py bucket                                  # サイトのバケット（東京）を比べる
    python verify.py bucket --region osaka                   # レプリカのバケット（大阪）を比べる
    python verify.py baseline                                # いまの本番の状態を、新しいベースラインにする

比べるもの: 件数・1 件ごとのハッシュ・全体のチェックサム（SHA-256 の先頭 16 文字）。
"""
import argparse
import sys

from common import (PRIMARY_REGION, bucket_fingerprint, load_record, out, region_of, save_record,
                    table_fingerprint)


def _baseline() -> dict:
    base = load_record("baseline")
    if not base:
        sys.exit("ベースラインがありません。先に python seed.py を実行してください。")
    return base


def _report(kind: str, base: dict, now: dict, key: str) -> bool:
    b, n = base[key], now[key]
    missing = sorted(k for k in b if k not in n)
    extra = sorted(k for k in n if k not in b)
    changed = sorted(k for k in b if k in n and b[k] != n[k])
    print(f"  {'':14}{'ベースライン':>12}{'いま':>12}")
    print(f"  {'件数':14}{base['count']:>12}{now['count']:>12}")
    print(f"  {'チェックサム':12}{base['checksum']:>18}{now['checksum']:>18}")
    print(f"  足りない: {len(missing)}  中身が違う: {len(changed)}  増えた: {len(extra)}")
    for label, keys in (("足りない", missing), ("中身が違う", changed), ("増えた", extra)):
        if keys:
            print(f"    {label}の例: {', '.join(keys[:6])}{' …' if len(keys) > 6 else ''}")
    same = not missing and not changed and not extra
    if same:
        print(f"  結果: [OK] 一致  {kind}はベースラインと同じです")
    elif not missing and not changed:
        print(f"  結果: [ほぼ一致]  ベースラインのあとに増えた分だけ違います（訓練中に作った予約など）")
    else:
        print(f"  結果: [NG] 不一致  {kind}はベースラインと違います")
    return same


def table(args) -> None:
    base = _baseline()["table"]
    region = region_of(args.region)
    name = args.name or out("primary", "TableName")
    print(f"■ テーブル {name}（{region}）")
    now = table_fingerprint(name, region)
    _report("テーブル", base, now, "items")


def bucket(args) -> None:
    base = _baseline()["bucket"]
    region = region_of(args.region)
    name = out("primary", "SiteBucketName" if region == PRIMARY_REGION else "ReplicaBucketName")
    print(f"■ バケット {name}（{region}）")
    now = bucket_fingerprint(name, region)
    _report("バケット", base, now, "objects")


def baseline(args) -> None:
    name = out("primary", "TableName")
    bucket_name = out("primary", "SiteBucketName")
    data = {"table": table_fingerprint(name, PRIMARY_REGION),
            "bucket": bucket_fingerprint(bucket_name, PRIMARY_REGION)}
    path = save_record("baseline", data)
    print(f"新しいベースラインを保存しました: テーブル {data['table']['count']} 件 / "
          f"バケット {data['bucket']['count']} 個（{path}）")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("table"); p.add_argument("--name"); p.add_argument("--region", default="tokyo")
    p = sub.add_parser("bucket"); p.add_argument("--region", default="tokyo")
    sub.add_parser("baseline")
    args = ap.parse_args()
    {"table": table, "bucket": bucket, "baseline": baseline}[args.cmd](args)


if __name__ == "__main__":
    main()

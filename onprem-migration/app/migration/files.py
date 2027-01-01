"""添付ファイルを S3 へ写し、中身が同じかを確かめる（古いサーバーで動かす）

  sudo asagiri-files copy       S3 にない・大きさが違うファイルだけを写す（何度動かしてもよい）
  sudo asagiri-files copy-all   全部のファイルを写し直す（check で「中身が違う」と出たとき）
  sudo asagiri-files check      全部のファイルを読み直して、チェックサム（SHA-256）で比べる

終了コード：0 = うまくいった・一致、1 = 違いがある
"""
import hashlib
import os
import sys

LOCAL = "/srv/asagiri/files"
BUCKET_FILE = "/etc/asagiri/files-bucket"
PREFIX = "files/"


def sha256(chunks):
    digest = hashlib.sha256()
    for chunk in chunks:
        digest.update(chunk)
    return digest.hexdigest()


def local_files(folder):
    return {e.name: e.stat().st_size for e in os.scandir(folder) if e.is_file()}


def remote_files(s3, bucket):
    found = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX):
        for o in page.get("Contents", []):
            if o["Key"] != PREFIX:
                found[o["Key"][len(PREFIX):]] = o["Size"]
    return found


def copy(s3, bucket, folder, everything=False):
    local, remote = local_files(folder), remote_files(s3, bucket)
    todo = [n for n, size in sorted(local.items()) if everything or remote.get(n) != size]
    for name in todo:
        with open(os.path.join(folder, name), "rb") as f:
            # S3 にも SHA-256 を計算してもらい、途中で壊れたら失敗するようにする
            s3.put_object(Bucket=bucket, Key=PREFIX + name, Body=f, ChecksumAlgorithm="SHA256")
    print(f"{len(todo)} 個を写しました（全部で {len(local)} 個）")
    return 0


def check(s3, bucket, folder):
    local, remote = local_files(folder), remote_files(s3, bucket)
    problems = [f"S3 にない: {n}" for n in sorted(local.keys() - remote.keys())]
    problems += [f"古いサーバーにない: {n}" for n in sorted(remote.keys() - local.keys())]
    for name in sorted(local.keys() & remote.keys()):
        with open(os.path.join(folder, name), "rb") as f:
            here = sha256(iter(lambda: f.read(1 << 20), b""))
        there = sha256(s3.get_object(Bucket=bucket, Key=PREFIX + name)["Body"].iter_chunks(1 << 20))
        if here != there:
            problems.append(f"中身が違う: {name}")
    for p in problems:
        print("  -", p)
    print(f"古いサーバー {len(local)} 個 / S3 {len(remote)} 個: {'違いがあります' if problems else '一致しました'}")
    return 1 if problems else 0


def main(argv):
    if argv not in (["copy"], ["copy-all"], ["check"]):
        raise SystemExit(__doc__)
    import boto3

    with open(BUCKET_FILE, encoding="utf-8") as f:
        bucket = f.read().strip()
    s3 = boto3.client("s3")
    if argv == ["check"]:
        return check(s3, bucket, LOCAL)
    return copy(s3, bucket, LOCAL, everything=argv == ["copy-all"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

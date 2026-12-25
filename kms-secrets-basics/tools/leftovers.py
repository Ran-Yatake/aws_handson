"""後片付けの確認：この教材で作ったものが残っていないかを調べる。

★ 読むだけです。何も削除しません。削除はコンソール（08 章の手順）か `npx cdk destroy` で行います。

  ★ … 残っている（削除が必要）
  ◇ … 削除待機中（そのまま待てばよい。待機中は料金がかからない）

使い方:
  python leftovers.py
"""
import argparse

import boto3

MARKS = ("aoba-dental", "aoba-", "kms-secrets-basics", "kmssecretsbasics")


def ours(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in MARKS)


def main() -> None:
    p = argparse.ArgumentParser(description="この教材のリソースの消し残りを調べる（読むだけ）")
    p.add_argument("--region", default="ap-northeast-1")
    args = p.parse_args()
    found = waiting = 0
    print(f"■ リージョン: {args.region}\n")

    # 1) KMS のカスタマーマネージドキー（別名・説明・タグで見分ける）
    kms = boto3.client("kms", region_name=args.region)
    aliases: dict[str, list[str]] = {}
    for page in kms.get_paginator("list_aliases").paginate():
        for a in page["Aliases"]:
            if a.get("TargetKeyId"):
                aliases.setdefault(a["TargetKeyId"], []).append(a["AliasName"])
    print("■ KMS のカスタマーマネージドキー（残っていると、無効でも毎月の料金がかかる）")
    for page in kms.get_paginator("list_keys").paginate():
        for k in page["Keys"]:
            names = aliases.get(k["KeyId"], [])
            if any(n.startswith("alias/aws/") for n in names):
                continue  # AWS マネージドキーは対象外（消せないし、月額もない）
            try:
                m = kms.describe_key(KeyId=k["KeyId"])["KeyMetadata"]
                if m["KeyManager"] != "CUSTOMER":
                    continue
                tags = kms.list_resource_tags(KeyId=k["KeyId"]).get("Tags", [])
            except kms.exceptions.ClientError:
                continue  # 見る権限のないキーは飛ばす
            text = " ".join([*names, m.get("Description", ""), *(t["TagValue"] for t in tags)])
            if not (ours(text) or "aoba dental" in text.lower()):
                continue
            label = ", ".join(names) or "別名なし"
            if m["KeyState"] == "PendingDeletion":
                waiting += 1
                print(f"  ◇ {k['KeyId']}（{label}） 削除待機中。{m['DeletionDate']:%Y-%m-%d} ごろに消えます")
            else:
                found += 1
                print(f"  ★ {k['KeyId']}（{label}） 状態={m['KeyState']}")
    print()

    # 2) Secrets Manager（削除予定のものも含めて見る）
    sm = boto3.client("secretsmanager", region_name=args.region)
    print("■ Secrets Manager のシークレット")
    for page in sm.get_paginator("list_secrets").paginate(IncludePlannedDeletion=True):
        for s in page["SecretList"]:
            if not ours(s["Name"]):
                continue
            if s.get("DeletedDate"):
                waiting += 1
                print(f"  ◇ {s['Name']} 削除予定（復旧期間中）")
            else:
                found += 1
                print(f"  ★ {s['Name']}")
    print()

    # 3) Parameter Store
    ssm = boto3.client("ssm", region_name=args.region)
    print("■ Parameter Store のパラメータ")
    for page in ssm.get_paginator("describe_parameters").paginate():
        for x in page["Parameters"]:
            if ours(x["Name"]):
                found += 1
                print(f"  ★ {x['Name']}（{x['Type']}）")
    print()

    # 4) S3 バケット
    print("■ S3 バケット")
    for b in boto3.client("s3", region_name=args.region).list_buckets()["Buckets"]:
        if ours(b["Name"]):
            found += 1
            print(f"  ★ {b['Name']}")
    print()

    # 5) Lambda 関数とロググループ
    print("■ Lambda 関数")
    for page in boto3.client("lambda", region_name=args.region).get_paginator("list_functions").paginate():
        for f in page["Functions"]:
            if ours(f["FunctionName"]):
                found += 1
                print(f"  ★ {f['FunctionName']}")
    print()
    logs = boto3.client("logs", region_name=args.region)
    print("■ CloudWatch Logs のロググループ")
    for prefix in ("/aws/lambda/aoba-", "/aws/lambda/kms-secrets-basics", "/aws/lambda/KmsSecretsBasics"):
        for page in logs.get_paginator("describe_log_groups").paginate(logGroupNamePrefix=prefix):
            for g in page["logGroups"]:
                found += 1
                print(f"  ★ {g['logGroupName']}")
    print()

    # 6) IAM ロール（課金はないが、やり直すときに名前がぶつかる）
    print("■ IAM ロール")
    for page in boto3.client("iam").get_paginator("list_roles").paginate():
        for r in page["Roles"]:
            if ours(r["RoleName"]):
                found += 1
                print(f"  ★ {r['RoleName']}")
    print()

    # 7) CloudFormation のスタック（CDK 版）
    cfn = boto3.client("cloudformation", region_name=args.region)
    print("■ CloudFormation スタック（CDK 版）")
    try:
        for s in cfn.describe_stacks(StackName="KmsSecretsBasicsStack")["Stacks"]:
            found += 1
            print(f"  ★ {s['StackName']}  {s['StackStatus']}")
    except cfn.exceptions.ClientError:
        pass
    print()

    if waiting:
        print(f"◇ {waiting} 個が削除待機中です。期限が来ると自動で消えます（取り消さなければ料金はかかりません）。")
    if found:
        print(f"★ {found} 個見つかりました。08 章の手順で削除してください。")
    else:
        print("削除が必要なリソースは見つかりませんでした。おつかれさまでした。")


if __name__ == "__main__":
    main()

"""途中で休むとき：時間ごとの料金がかかるサーバーとデータベースを止める・また動かす

  python pause.py stop     EC2 3 台と RDS を止める（DMS は止められないので、先にスタックを消す）
  python pause.py start    また動かす
"""
import common

SERVERS = (("Network", "OfficePcId"), ("OldServer", "OldServerId"), ("Aws", "NewServerId"))
DB = "onprem-migration-db"


def existing_outputs(sess, name):
    try:
        return common.outputs(sess, name)
    except SystemExit:
        return {}  # まだ作っていないスタックは飛ばす


def main():
    parser = common.parser(__doc__)
    parser.formatter_class = common.argparse.RawDescriptionHelpFormatter
    parser.add_argument("command", choices=["stop", "start"])
    args = parser.parse_args()
    sess = common.session(args.profile)
    if args.command == "stop" and existing_outputs(sess, "Dms"):
        raise SystemExit("DMS が残っています。DMS は「停止」ができず、料金がかかり続けます。\n"
                         "先に infra で npx cdk destroy -e OnpremMigrationDms を実行してください（次に来たとき、フルロードからやり直します）")
    ids = [value[key] for name, key in SERVERS if (value := existing_outputs(sess, name))]
    ec2, rds = sess.client("ec2"), sess.client("rds")
    if ids:
        (ec2.stop_instances if args.command == "stop" else ec2.start_instances)(InstanceIds=ids)
    print(f"EC2 {len(ids)} 台に、{args.command} の指示を出しました")
    if existing_outputs(sess, "Aws"):
        state = rds.describe_db_instances(DBInstanceIdentifier=DB)["DBInstances"][0]["DBInstanceStatus"]
        if args.command == "stop" and state == "available":
            rds.stop_db_instance(DBInstanceIdentifier=DB)
            print("RDS に、止める指示を出しました。★ 7 日たつと、自動でまた動き出します")
        elif args.command == "start" and state == "stopped":
            rds.start_db_instance(DBInstanceIdentifier=DB)
            print("RDS に、動かす指示を出しました（10 分ほどかかることがあります）")
        else:
            print(f"RDS は「{state}」なので、何もしませんでした")
    return 0


if __name__ == "__main__":
    common.guarded(main)

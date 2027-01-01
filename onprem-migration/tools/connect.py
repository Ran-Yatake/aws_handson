"""サーバーに入る・注文台帳をブラウザで開く（Session Manager を使う。鍵もポートの公開も要らない）

  python connect.py web          orders.asagiri.internal を http://localhost:8080 で開けるようにする
  python connect.py web-new      新しいサーバーを、名前を切り替える前に http://localhost:8081 で見る
  python connect.py web-old      古いサーバーを、名前を切り替えたあとに http://localhost:8082 で見る
  python connect.py old          古いサーバーに入る
  python connect.py new          新しいサーバーに入る
  python connect.py office       社内 PC に入る
"""
import shutil
import subprocess

import common

WEB = {"web": ("orders.asagiri.internal", 8080), "web-new": ("new-server.asagiri.internal", 8081),
       "web-old": ("old-server.asagiri.internal", 8082)}
SHELL = {"old": ("OldServer", "OldServerId"), "new": ("Aws", "NewServerId"), "office": ("Network", "OfficePcId")}


def command(action, instance_id, profile=None):
    """実行する AWS CLI の命令を、リストで作る"""
    args = ["aws", "ssm", "start-session", "--region", common.REGION, "--target", instance_id]
    if action in WEB:
        host, port = WEB[action]
        args += ["--document-name", "AWS-StartPortForwardingSessionToRemoteHost",
                 "--parameters", f"host={host},portNumber=80,localPortNumber={port}"]
    return args + (["--profile", profile] if profile else [])


def main():
    parser = common.parser(__doc__)
    parser.formatter_class = common.argparse.RawDescriptionHelpFormatter
    parser.add_argument("action", choices=[*WEB, *SHELL])
    args = parser.parse_args()
    for program in ("aws", "session-manager-plugin"):
        if not shutil.which(program):
            raise SystemExit(f"{program} が見つかりません。02 章の手順で入れてください")
    stack, key = SHELL.get(args.action, SHELL["office"])  # ブラウザの中継は、社内 PC が行う
    instance_id = common.outputs(common.session(args.profile), stack)[key]
    full = command(args.action, instance_id, args.profile)
    print("実行する命令:", " ".join(full))
    if args.action in WEB:
        print(f"ブラウザで http://localhost:{WEB[args.action][1]}/ を開いてください。終えるときは Ctrl+C")
    try:
        return subprocess.run([shutil.which("aws"), *full[1:]]).returncode
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    common.guarded(main)

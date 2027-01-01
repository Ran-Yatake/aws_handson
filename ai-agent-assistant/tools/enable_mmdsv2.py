"""05 章：エージェントの Runtime で「MMDSv2」が必須になっているかを調べ、なっていなければ直す。

  python tools/enable_mmdsv2.py         調べるだけ
  python tools/enable_mmdsv2.py --fix   必須にする（ほかの設定は、いまの値のまま）

MMDSv2 は、Runtime の中のプログラムが認証情報を受け取るしくみの、新しい版です。
必須になっていない Runtime は、2026 年 6 月 30 日から呼び出せません。
"""
import argparse

import common

# 更新の API は、送らなかった設定を既定に戻すことがあるので、いまの値をすべて送り直す
KEEP = ("agentRuntimeArtifact", "roleArn", "networkConfiguration", "description", "authorizerConfiguration",
        "requestHeaderConfiguration", "protocolConfiguration", "lifecycleConfiguration", "environmentVariables",
        "platformVersion", "cpuConfigurations", "resourceConfigurations", "hooksConfiguration", "filesystemConfigurations",
        "allowedPorts", "workloadIdentityTemplateArn")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--fix", action="store_true")
    args = p.parse_args()
    client = common.session().client("bedrock-agentcore-control")
    runtime_id = common.outputs()["RuntimeId"]
    now = client.get_agent_runtime(agentRuntimeId=runtime_id)
    ok = now.get("metadataConfiguration", {}).get("requireMMDSV2") is True
    print(f"状態: {now['status']} / MMDSv2 の必須化: {'済み' if ok else 'まだ'}")
    if ok or not args.fix:
        return
    client.update_agent_runtime(agentRuntimeId=runtime_id, metadataConfiguration={"requireMMDSV2": True},
                                **{k: now[k] for k in KEEP if now.get(k)})
    print("更新を始めました。数分後に、もう一度このプログラムを実行して、状態が READY になったことを確かめてください。")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        raise SystemExit(common.explain(e)) from None

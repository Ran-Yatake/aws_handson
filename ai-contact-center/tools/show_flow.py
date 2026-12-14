"""04 章：デプロイした問い合わせフロー（Flow language の JSON）を、ブロックの一覧として読む。

    python show_flow.py           # 着信のフロー
    python show_flow.py --json    # JSON をそのまま表示
"""
import argparse
import json

from stack_outputs import outputs, session

LABELS = {
    "UpdateFlowLoggingBehavior": "フローのログを設定",
    "UpdateContactTextToSpeechVoice": "音声を設定",
    "UpdateContactData": "問い合わせのデータ（言語）を設定",
    "UpdateContactEventHooks": "イベントのフロー（ささやき）を設定",
    "UpdateContactRecordingAndAnalyticsBehavior": "録音と分析の動作を設定",
    "InvokeLambdaFunction": "Lambda 関数を呼び出す",
    "MessageParticipant": "プロンプトの再生 / メッセージ",
    "ConnectParticipantWithLexBot": "顧客の入力を取得する（Lex）",
    "Compare": "問い合わせ属性を確認する",
    "UpdateContactAttributes": "問い合わせ属性を設定する",
    "CheckHoursOfOperation": "営業時間を確認する",
    "UpdateContactTargetQueue": "作業キューを設定する",
    "TransferContactToQueue": "キューへ転送する",
    "DisconnectParticipant": "切断",
    "EndFlowExecution": "フローを終了 / 再開",
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    out = outputs()
    flow = session().client("connect").describe_contact_flow(
        InstanceId=out["InstanceId"], ContactFlowId=out["InboundFlowArn"].split("/")[-1]
    )["ContactFlow"]
    content = json.loads(flow["Content"])
    if args.json:
        print(json.dumps(content, ensure_ascii=False, indent=2))
        return
    print(f"フロー「{flow['Name']}」（{flow['Type']}・{flow.get('State')}） 開始 → {content['StartAction']}\n")
    for a in content["Actions"]:
        t = a.get("Transitions", {})
        print(f"[{a['Identifier']}] {a['Type']}（{LABELS.get(a['Type'], '')}）")
        params = json.dumps(a.get("Parameters", {}), ensure_ascii=False)
        print(f"    パラメータ：{params[:160]}{'…' if len(params) > 160 else ''}")
        for c in t.get("Conditions", []):
            print(f"    もし {c['Condition']['Operator']} {c['Condition']['Operands']} → {c['NextAction']}")
        for e in t.get("Errors", []):
            print(f"    エラー {e['ErrorType']} → {e['NextAction']}")
        if t.get("NextAction"):
            print(f"    次へ → {t['NextAction']}")


if __name__ == "__main__":
    main()

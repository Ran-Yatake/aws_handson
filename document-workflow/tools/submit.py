"""書類を 1 つ申請する（画面の「申請する」と同じ）。

    python submit.py samples/01_receipt_ok.png --category supplies --purpose "文房具の補充"
    python submit.py samples/04_receipt_dinner.png --category entertainment --attendees 4 --pre-approved --purpose "取引先との会食"

申請者のメールアドレスは --email、環境変数 APPLICANT_EMAIL、infra/cdk.json の senderEmail の順に使います。
SES がサンドボックスの間は、検証済みのアドレスにしかメールが届きません（02 章）。
"""
import argparse
import os
import sys
from pathlib import Path

import api_client
import stack_outputs

CATEGORIES = ["transport", "supplies", "books", "entertainment", "communication"]


def default_email() -> str:
    return (os.environ.get("APPLICANT_EMAIL") or str(stack_outputs.context("senderEmail", "") or "")
            or "applicant@example.com")


def main():
    parser = argparse.ArgumentParser(description="書類を 1 つ申請する")
    parser.add_argument("file", type=Path)
    parser.add_argument("--category", choices=CATEGORIES, required=True, help="費用の種類")
    parser.add_argument("--purpose", required=True, help="目的（誰と、何のために）")
    parser.add_argument("--applicant", default="星野 まめ子", help="申請者の名前（架空の名前でよい）")
    parser.add_argument("--email", default=None, help="結果を受け取るメールアドレス")
    parser.add_argument("--attendees", type=int, default=0, help="交際費の参加人数")
    parser.add_argument("--pre-approved", action="store_true", help="事前承認・事前申請を受けている")
    parser.add_argument("--host-manager", action="store_true", help="部長以上が主催した（交際費の上限 8,000 円）")
    parser.add_argument("--no-wait", action="store_true", help="結果を待たない")
    args = parser.parse_args()
    if not args.file.exists():
        sys.exit(f"ファイルがありません: {args.file}（02 章の python make_samples.py を先に実行してください）")
    api_client.submit_file(args.file, args.applicant, args.email or default_email(), args.category, args.purpose,
                           args.attendees, args.pre_approved, args.host_manager, wait=not args.no_wait)


if __name__ == "__main__":
    main()
